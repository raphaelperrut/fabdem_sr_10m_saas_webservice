"""Rasterio adapters for real FABDEM/Sentinel-2 input alignment."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from importlib import import_module
from math import ceil, floor
from pathlib import Path
from types import MappingProxyType
from typing import Any

from dtm_sr.application.ports import BandAsset, SceneMetadata
from dtm_sr.application.processing import (
    GridAlignmentService,
    MaskGrid,
    NDVICalculator,
    NDVIResult,
    NumericGrid,
    TargetGrid,
)
from dtm_sr.application.processing.stack_builder import (
    AlignedBandData,
    InputStack,
    StackBuilder,
    StackBuilderRequest,
)
from dtm_sr.domain import AreaOfInterest, GridSpec, NodataPolicy, RasterSpec
from dtm_sr.domain.geospatial import Bounds
from dtm_sr.infrastructure.raster.crs_utils import (
    crs_equivalent,
    ensure_rasterio_proj_data,
    normalize_crs_for_rasterio,
)

SENTINEL2_MODEL_BANDS: tuple[str, ...] = ("B02", "B03", "B04", "B08")
FABDEM_INPUT_PRECISION_DECIMALS = 2
SENTINEL2_MODEL_CHANNEL_BY_BAND: Mapping[str, str] = MappingProxyType(
    {
        "B02": "blue",
        "B03": "green",
        "B04": "red",
        "B08": "nir",
    }
)


class RasterAlignmentStep(StrEnum):
    """Stable step identifiers for actionable raster alignment failures."""

    READ_FABDEM = "read_fabdem"
    OPEN_SENTINEL_ASSET = "open_sentinel_asset"
    ALIGN_INPUTS = "align_inputs"
    BUILD_INPUT_STACK = "build_input_stack"
    TRANSFORM_AOI_TO_WGS84 = "transform_aoi_to_wgs84"


class RasterAlignmentErrorCode(StrEnum):
    """Stable error codes emitted by real raster alignment adapters."""

    OPTIONAL_DEPENDENCY_MISSING = "REAL_RASTER_OPTIONAL_DEPENDENCY_MISSING"
    FABDEM_OPEN_FAILED = "REAL_RASTER_FABDEM_OPEN_FAILED"
    SENTINEL_ASSET_MISSING = "REAL_RASTER_SENTINEL_ASSET_MISSING"
    SENTINEL_ASSET_OPEN_FAILED = "REAL_RASTER_SENTINEL_ASSET_OPEN_FAILED"
    INVALID_RASTER_GEOMETRY = "REAL_RASTER_INVALID_GEOMETRY"
    FABDEM_CRS_MISSING = "REAL_RASTER_FABDEM_CRS_MISSING"
    AOI_TRANSFORM_FAILED = "REAL_RASTER_AOI_TRANSFORM_FAILED"
    STACK_BUILD_FAILED = "REAL_RASTER_STACK_BUILD_FAILED"


class RasterAlignmentError(RuntimeError):
    """Coded raster alignment failure suitable for CLI/worker propagation."""

    def __init__(
        self,
        code: RasterAlignmentErrorCode,
        step: RasterAlignmentStep,
        message: str,
        details: Mapping[str, Any] | None = None,
        *,
        retryable: bool,
    ) -> None:
        self.code = code
        self.step = step
        self.message = message
        self.details = MappingProxyType(dict(details or {}))
        self.retryable = retryable
        super().__init__(f"{code.value} at {step.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable failure payload."""
        return {
            "code": self.code.value,
            "step": self.step.value,
            "message": self.message,
            "details": dict(self.details),
            "retryable": self.retryable,
        }


@dataclass(frozen=True, slots=True)
class AlignedRasterBand:
    """One real raster band resampled/reprojected to the model target grid."""

    band_id: str
    channel_name: str
    grid: GridSpec
    values: NumericGrid
    invalid_mask: MaskGrid
    asset: BandAsset | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_stack_band(self) -> AlignedBandData:
        """Return the application-layer stack DTO for Sentinel-2 channels."""
        if self.asset is None:
            raise RasterAlignmentError(
                RasterAlignmentErrorCode.STACK_BUILD_FAILED,
                RasterAlignmentStep.BUILD_INPUT_STACK,
                "Sentinel-2 aligned band is missing its source asset metadata.",
                {"band_id": self.band_id, "channel_name": self.channel_name},
                retryable=False,
            )
        return AlignedBandData(
            asset=self.asset,
            values=self.values,
            invalid_mask=self.invalid_mask,
        )


@dataclass(frozen=True, slots=True)
class FabdemReadResult:
    """FABDEM band aligned to the deterministic 10 m target model grid."""

    raster_spec: RasterSpec
    target_grid: GridSpec
    dem_base: AlignedRasterBand
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class Sentinel2AlignmentResult:
    """Sentinel-2 bands and NDVI aligned to the target model grid."""

    blue: AlignedRasterBand
    green: AlignedRasterBand
    red: AlignedRasterBand
    nir: AlignedRasterBand
    ndvi: NDVIResult
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    @property
    def bands_by_channel(self) -> Mapping[str, AlignedRasterBand]:
        """Return aligned Sentinel-2 bands keyed by model channel name."""
        return MappingProxyType(
            {
                "blue": self.blue,
                "green": self.green,
                "red": self.red,
                "nir": self.nir,
            }
        )


@dataclass(frozen=True, slots=True)
class RealInputStackResult:
    """Real aligned inputs plus final application input stack."""

    fabdem: FabdemReadResult
    sentinel2: Sentinel2AlignmentResult
    stack: InputStack
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class RasterioRealInputStackBuilder:
    """Build DeepDEM/FABDEM/Sentinel-2 input stacks from real raster assets."""

    def __init__(
        self,
        *,
        grid_alignment: GridAlignmentService | None = None,
        ndvi_calculator: NDVICalculator | None = None,
        stack_builder: StackBuilder | None = None,
    ) -> None:
        self._grid_alignment = grid_alignment or GridAlignmentService()
        self._ndvi_calculator = ndvi_calculator or NDVICalculator()
        self._stack_builder = stack_builder or StackBuilder()

    def read_fabdem(
        self,
        path: Path,
        *,
        processing_aoi: AreaOfInterest | None = None,
        vertical_scale: float = 1.0,
        zero_is_nodata: bool = False,
    ) -> FabdemReadResult:
        """Read a FABDEM GeoTIFF and resample it to a deterministic 10 m grid."""
        return read_fabdem(
            path,
            grid_alignment=self._grid_alignment,
            processing_aoi=processing_aoi,
            vertical_scale=vertical_scale,
            zero_is_nodata=zero_is_nodata,
        )

    def align_sentinel2(
        self,
        *,
        scene: SceneMetadata,
        target_grid: GridSpec,
    ) -> Sentinel2AlignmentResult:
        """Open Sentinel-2 assets and align B02/B03/B04/B08 to the target grid."""
        return align_sentinel2_scene(
            scene=scene,
            target_grid=target_grid,
            ndvi_calculator=self._ndvi_calculator,
        )

    def build(self, *, fabdem_path: Path, scene: SceneMetadata) -> RealInputStackResult:
        """Build the final 7-channel application input stack from real assets."""
        fabdem = self.read_fabdem(fabdem_path)
        sentinel2 = self.align_sentinel2(scene=scene, target_grid=fabdem.target_grid)
        return self.build_from_aligned(fabdem=fabdem, sentinel2=sentinel2)

    def build_from_aligned(
        self,
        *,
        fabdem: FabdemReadResult,
        sentinel2: Sentinel2AlignmentResult,
    ) -> RealInputStackResult:
        """Build the final 7-channel stack from already aligned real inputs."""
        try:
            stack = self._stack_builder.build(
                StackBuilderRequest(
                    raster_spec=fabdem.raster_spec,
                    target_grid=fabdem.target_grid,
                    dem_base=fabdem.dem_base.values,
                    dem_invalid_mask=fabdem.dem_base.invalid_mask,
                    red=sentinel2.red.as_stack_band(),
                    green=sentinel2.green.as_stack_band(),
                    blue=sentinel2.blue.as_stack_band(),
                    nir=sentinel2.nir.as_stack_band(),
                    ndvi=sentinel2.ndvi,
                )
            )
        except Exception as exc:
            raise RasterAlignmentError(
                RasterAlignmentErrorCode.STACK_BUILD_FAILED,
                RasterAlignmentStep.BUILD_INPUT_STACK,
                "Aligned real inputs could not be converted into the model input stack.",
                {"cause": exc.__class__.__name__},
                retryable=False,
            ) from exc

        return RealInputStackResult(
            fabdem=fabdem,
            sentinel2=sentinel2,
            stack=stack,
            metadata={
                "schema_channel_order": stack.channel_order,
                "target_grid_crs": stack.target_grid.crs,
                "target_grid_width": stack.target_grid.width,
                "target_grid_height": stack.target_grid.height,
            },
        )


def read_fabdem(
    path: Path,
    *,
    grid_alignment: GridAlignmentService | None = None,
    processing_aoi: AreaOfInterest | None = None,
    vertical_scale: float = 1.0,
    zero_is_nodata: bool = False,
) -> FabdemReadResult:
    """Read FABDEM and produce the `dem_base` channel on a 10 m target grid."""
    rasterio = _rasterio()
    try:
        with rasterio.open(path) as dataset:
            source_spec = _raster_spec_from_dataset(dataset)
            raster_spec = _raster_spec_for_processing_aoi(
                dataset=dataset,
                source_spec=source_spec,
                processing_aoi=processing_aoi,
            )

            alignment = grid_alignment or GridAlignmentService()

            # A grade 10 m é calculada UMA única vez a partir do FABDEM completo.
            full_target = alignment.build_target_grid(source_spec)

            # Quando houver chunk/AOI, usamos apenas uma janela da grade global.
            target = (
                full_target
                if processing_aoi is None
                else _target_grid_window_from_global_grid(
                    full_target=full_target,
                    processing_bounds=raster_spec.bounds,
                )
            )

            values, invalid_mask = _read_preprocessed_fabdem_band(
                dataset=dataset,
                target_grid=target.grid,
                vertical_scale=vertical_scale,
                zero_is_nodata=zero_is_nodata,
                precision_decimals=FABDEM_INPUT_PRECISION_DECIMALS,
            )
    except RasterAlignmentError:
        raise
    except Exception as exc:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.FABDEM_OPEN_FAILED,
            RasterAlignmentStep.READ_FABDEM,
            "FABDEM GeoTIFF could not be opened, read or aligned.",
            {"path": str(path), "cause": exc.__class__.__name__},
            retryable=False,
        ) from exc

    dem = AlignedRasterBand(
        band_id="FABDEM",
        channel_name="dem_base",
        grid=target.grid,
        values=values,
        invalid_mask=invalid_mask,
        metadata={
            "source_path": str(path),
            "source_crs": raster_spec.crs,
            "source_resolution": raster_spec.resolution,
            "target_resolution": target.grid.resolution,
            "resampling": "bilinear",
            "vertical_scale": vertical_scale,
            "zero_is_nodata": zero_is_nodata,
            "input_precision_decimals": FABDEM_INPUT_PRECISION_DECIMALS,
            "source_mask_policy": "rasterio_read_masks",
            "preprocessing_order": (
                "mask",
                "vertical_scale",
                "round",
                "resample",
            ),
        },
    )
    return FabdemReadResult(
        raster_spec=raster_spec,
        target_grid=target.grid,
        dem_base=dem,
        metadata={
            "covered_bounds": target.covered_bounds,
            "source_bounds": raster_spec.bounds,
            "processing_aoi": (
                {"bounds": processing_aoi.bounds, "crs": processing_aoi.crs}
                if processing_aoi is not None
                else None
            ),
            "nodata_value": raster_spec.nodata_policy.nodata_value,
        },
    )


def align_sentinel2_scene(
    *,
    scene: SceneMetadata,
    target_grid: GridSpec,
    ndvi_calculator: NDVICalculator | None = None,
) -> Sentinel2AlignmentResult:
    """Align Sentinel-2 B02/B03/B04/B08 assets and calculate NDVI."""
    bands_by_channel: dict[str, AlignedRasterBand] = {}
    metadata_by_band: dict[str, Mapping[str, Any]] = {}
    for band_id in SENTINEL2_MODEL_BANDS:
        asset = _resolve_scene_asset(scene, band_id)
        channel_name = SENTINEL2_MODEL_CHANNEL_BY_BAND[band_id]
        aligned = _align_sentinel_asset(
            asset=asset,
            channel_name=channel_name,
            target_grid=target_grid,
        )
        bands_by_channel[channel_name] = aligned
        metadata_by_band[band_id] = aligned.metadata

    calculator = ndvi_calculator or NDVICalculator()
    ndvi = calculator.calculate(
        red=bands_by_channel["red"].values,
        nir=bands_by_channel["nir"].values,
        red_nodata_mask=bands_by_channel["red"].invalid_mask,
        nir_nodata_mask=bands_by_channel["nir"].invalid_mask,
    )
    return Sentinel2AlignmentResult(
        blue=bands_by_channel["blue"],
        green=bands_by_channel["green"],
        red=bands_by_channel["red"],
        nir=bands_by_channel["nir"],
        ndvi=ndvi,
        metadata={
            "scene_id": scene.scene_id,
            "provider": scene.provider,
            "source_product": scene.source_product,
            "reflectance_scale_policy": (
                "Sentinel-2 assets are aligned as provider raw values; StackBuilder applies "
                "the input_schema.json sentinel2_reflectance_scale_factor exactly once."
            ),
            "bands": metadata_by_band,
        },
    )


def _raster_spec_for_processing_aoi(
    *,
    dataset: Any,
    source_spec: RasterSpec,
    processing_aoi: AreaOfInterest | None,
) -> RasterSpec:
    if processing_aoi is None:
        return source_spec

    rasterio_windows = import_module("rasterio.windows")
    target_bounds = _processing_aoi_bounds_in_source_crs(
        processing_aoi=processing_aoi,
        source_crs=source_spec.crs,
    )
    clipped_bounds = _intersect_bounds(target_bounds, source_spec.bounds)
    if clipped_bounds is None:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.INVALID_RASTER_GEOMETRY,
            RasterAlignmentStep.READ_FABDEM,
            "Processing bbox does not intersect the FABDEM raster bounds.",
            {
                "processing_aoi": {"bounds": processing_aoi.bounds, "crs": processing_aoi.crs},
                "fabdem_bounds": source_spec.bounds,
                "fabdem_crs": source_spec.crs,
                "processing_bounds_in_fabdem_crs": target_bounds,
            },
            retryable=False,
        )

    window = rasterio_windows.from_bounds(*clipped_bounds, transform=dataset.transform)
    window = window.round_offsets().round_lengths()
    if int(window.width) <= 0 or int(window.height) <= 0:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.INVALID_RASTER_GEOMETRY,
            RasterAlignmentStep.READ_FABDEM,
            "Processing bbox produced an empty FABDEM read window.",
            {"processing_bounds_in_fabdem_crs": clipped_bounds},
            retryable=False,
        )

    window_bounds = rasterio_windows.bounds(window, dataset.transform)
    window_transform = dataset.window_transform(window)
    return RasterSpec(
        crs=source_spec.crs,
        transform=(
            float(window_transform.a),
            float(window_transform.b),
            float(window_transform.c),
            float(window_transform.d),
            float(window_transform.e),
            float(window_transform.f),
        ),
        width=int(window.width),
        height=int(window.height),
        resolution=source_spec.resolution,
        bounds=(
            float(window_bounds[0]),
            float(window_bounds[1]),
            float(window_bounds[2]),
            float(window_bounds[3]),
        ),
        nodata_policy=source_spec.nodata_policy,
    )


def _target_grid_window_from_global_grid(
    *,
    full_target: TargetGrid,
    processing_bounds: Bounds,
) -> TargetGrid:
    """Return a processing window snapped to the full FABDEM target-grid lattice."""
    windows = import_module("rasterio.windows")

    full_grid = full_target.grid
    full_transform = _affine_from_grid(full_grid)

    raw_window = windows.from_bounds(
        *processing_bounds,
        transform=full_transform,
    )

    col_start = max(
        0,
        floor(float(raw_window.col_off)),
    )
    row_start = max(
        0,
        floor(float(raw_window.row_off)),
    )

    col_end = min(
        full_grid.width,
        ceil(float(raw_window.col_off + raw_window.width)),
    )
    row_end = min(
        full_grid.height,
        ceil(float(raw_window.row_off + raw_window.height)),
    )

    if col_end <= col_start or row_end <= row_start:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.INVALID_RASTER_GEOMETRY,
            RasterAlignmentStep.READ_FABDEM,
            "Processing AOI produced an empty target-grid window.",
            {
                "processing_bounds": processing_bounds,
            },
            retryable=False,
        )

    window = windows.Window(
        col_start,
        row_start,
        col_end - col_start,
        row_end - row_start,
    )

    transform = windows.transform(
        window,
        full_transform,
    )

    grid = GridSpec(
        crs=full_grid.crs,
        transform=(
            float(transform.a),
            float(transform.b),
            float(transform.c),
            float(transform.d),
            float(transform.e),
            float(transform.f),
        ),
        width=int(window.width),
        height=int(window.height),
        resolution=full_grid.resolution,
    )

    covered_bounds = _grid_bounds(grid)

    return TargetGrid(
        grid=grid,
        aoi=AreaOfInterest(
            bounds=processing_bounds,
            crs=full_grid.crs,
        ),
        covered_bounds=covered_bounds,
    )


def _processing_aoi_bounds_in_source_crs(
    *,
    processing_aoi: AreaOfInterest,
    source_crs: str,
) -> Bounds:
    if _same_crs(processing_aoi.crs, source_crs):
        return processing_aoi.bounds
    try:
        transformed = _rasterio_warp().transform_bounds(
            normalize_crs_for_rasterio(processing_aoi.crs),
            normalize_crs_for_rasterio(source_crs),
            processing_aoi.min_x,
            processing_aoi.min_y,
            processing_aoi.max_x,
            processing_aoi.max_y,
            densify_pts=21,
        )
        return tuple(float(value) for value in transformed)  # type: ignore[return-value]
    except Exception as exc:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.AOI_TRANSFORM_FAILED,
            RasterAlignmentStep.TRANSFORM_AOI_TO_WGS84,
            "Processing AOI could not be transformed to the FABDEM CRS.",
            {
                "source_crs": processing_aoi.crs,
                "target_crs": source_crs,
                "bounds": processing_aoi.bounds,
                "cause": exc.__class__.__name__,
            },
            retryable=False,
        ) from exc


def _intersect_bounds(left: Bounds, right: Bounds) -> Bounds | None:
    min_x = max(left[0], right[0])
    min_y = max(left[1], right[1])
    max_x = min(left[2], right[2])
    max_y = min(left[3], right[3])
    if min_x >= max_x or min_y >= max_y:
        return None
    return (min_x, min_y, max_x, max_y)


def _same_crs(left: str, right: str) -> bool:
    return crs_equivalent(left, right)


def _align_sentinel_asset(
    *,
    asset: BandAsset,
    channel_name: str,
    target_grid: GridSpec,
) -> AlignedRasterBand:
    rasterio = _rasterio()
    try:
        with rasterio.open(asset.uri) as dataset:
            values, invalid_mask = _reproject_dataset_band(
                dataset=dataset,
                target_grid=target_grid,
                src_nodata=_asset_or_dataset_nodata(asset, dataset),
                resampling="bilinear",
                step=RasterAlignmentStep.OPEN_SENTINEL_ASSET,
                code=RasterAlignmentErrorCode.SENTINEL_ASSET_OPEN_FAILED,
            )
    except RasterAlignmentError:
        raise
    except Exception as exc:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.SENTINEL_ASSET_OPEN_FAILED,
            RasterAlignmentStep.OPEN_SENTINEL_ASSET,
            "Sentinel-2 band asset could not be opened, read or aligned.",
            {
                "band_id": asset.band_id,
                "channel_name": channel_name,
                "uri": asset.uri,
                "cause": exc.__class__.__name__,
            },
            retryable=True,
        ) from exc

    return AlignedRasterBand(
        band_id=asset.band_id,
        channel_name=channel_name,
        grid=target_grid,
        values=values,
        invalid_mask=invalid_mask,
        asset=asset,
        metadata={
            "uri": asset.uri,
            "resolution_m": asset.resolution_m,
            "scale_factor": asset.scale_factor,
            "unit": asset.unit,
            "resampling": "bilinear",
            "target_crs": target_grid.crs,
            **dict(asset.metadata),
        },
    )


def _resolve_scene_asset(scene: SceneMetadata, band_id: str) -> BandAsset:
    asset = scene.bands.get(band_id)
    if asset is not None:
        return asset

    channel_name = SENTINEL2_MODEL_CHANNEL_BY_BAND[band_id]
    alias_asset = scene.bands.get(channel_name)
    if alias_asset is not None:
        return alias_asset

    raise RasterAlignmentError(
        RasterAlignmentErrorCode.SENTINEL_ASSET_MISSING,
        RasterAlignmentStep.OPEN_SENTINEL_ASSET,
        "Sentinel-2 scene is missing a required model band asset.",
        {
            "scene_id": scene.scene_id,
            "band_id": band_id,
            "accepted_asset_keys": (band_id, channel_name),
            "available_asset_keys": tuple(sorted(scene.bands)),
        },
        retryable=True,
    )


def _read_preprocessed_fabdem_band(
    *,
    dataset: Any,
    target_grid: GridSpec,
    vertical_scale: float,
    zero_is_nodata: bool,
    precision_decimals: int = FABDEM_INPUT_PRECISION_DECIMALS,
) -> tuple[NumericGrid, MaskGrid]:
    """Read, mask, scale and round FABDEM before target-grid resampling."""
    np = _numpy()
    windows = import_module("rasterio.windows")
    warp = _rasterio_warp()

    target_bounds = _grid_bounds(target_grid)
    raw_window = windows.from_bounds(
        *target_bounds,
        transform=dataset.transform,
    )

    # Acrescenta 1 pixel nativo em volta da área necessária.
    # Isso fornece contexto para o resampling bilinear nas bordas.
    col_start = int(np.floor(raw_window.col_off)) - 1
    row_start = int(np.floor(raw_window.row_off)) - 1
    col_stop = int(np.ceil(raw_window.col_off + raw_window.width)) + 1
    row_stop = int(np.ceil(raw_window.row_off + raw_window.height)) + 1

    source_window = windows.Window(
        col_off=col_start,
        row_off=row_start,
        width=col_stop - col_start,
        height=row_stop - row_start,
    )

    source = dataset.read(
        1,
        window=source_window,
        boundless=True,
        fill_value=np.nan,
        out_dtype="float32",
    )

    # Máscara GDAL/Rasterio:
    # 0 = inválido
    # > 0 = válido
    #
    # Isto preserva máscaras internas do GeoTIFF, inclusive a máscara
    # de massas d'água, mesmo quando dataset.nodata é None.
    valid = (
        dataset.read_masks(
            1,
            window=source_window,
            boundless=True,
        )
        > 0
    )

    valid &= np.isfinite(source)

    source_nodata = _dataset_nodata(dataset)
    if source_nodata is not None and np.isfinite(source_nodata):
        valid &= source != source_nodata

    if zero_is_nodata:
        valid &= source != 0.0

    # Ordem obrigatória:
    #
    # 1. converte unidade;
    # 2. arredonda para precisão centimétrica;
    # 3. somente depois faz resampling.
    source = source * float(vertical_scale)
    source = np.round(
        source,
        decimals=precision_decimals,
    )

    warp_nodata = np.float32(-3.4028235e38)

    prepared = np.where(
        valid,
        source,
        warp_nodata,
    ).astype("float32")

    source_transform = dataset.window_transform(source_window)

    destination = np.full(
        (target_grid.height, target_grid.width),
        warp_nodata,
        dtype="float32",
    )

    warp.reproject(
        source=prepared,
        destination=destination,
        src_transform=source_transform,
        src_crs=_dataset_crs_for_warp(dataset),
        src_nodata=float(warp_nodata),
        dst_transform=_affine_from_grid(target_grid),
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=float(warp_nodata),
        resampling=_resampling("bilinear"),
    )

    # A máscara é reprojetada separadamente com nearest.
    # Não use bilinear para máscara.
    source_valid = valid.astype("uint8")

    target_valid = np.zeros(
        (target_grid.height, target_grid.width),
        dtype="uint8",
    )

    warp.reproject(
        source=source_valid,
        destination=target_valid,
        src_transform=source_transform,
        src_crs=_dataset_crs_for_warp(dataset),
        src_nodata=0,
        dst_transform=_affine_from_grid(target_grid),
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=0,
        resampling=_resampling("nearest"),
    )

    invalid = (target_valid == 0) | (destination == warp_nodata)
    invalid |= np.logical_not(np.isfinite(destination))

    destination = np.where(
        invalid,
        np.nan,
        destination,
    ).astype("float32")

    return (
        _array_to_numeric_grid(destination),
        _array_to_mask_grid(invalid),
    )


def _reproject_dataset_band(
    *,
    dataset: Any,
    target_grid: GridSpec,
    src_nodata: float | None,
    resampling: str,
    step: RasterAlignmentStep,
    code: RasterAlignmentErrorCode,
) -> tuple[NumericGrid, MaskGrid]:
    np = _numpy()
    if dataset.crs is not None and crs_equivalent(str(dataset.crs), target_grid.crs):
        destination = _read_dataset_band_same_crs(
            dataset=dataset,
            target_grid=target_grid,
            src_nodata=src_nodata,
            resampling=resampling,
            np=np,
        )
        invalid = np.logical_not(np.isfinite(destination))
        return _array_to_numeric_grid(destination), _array_to_mask_grid(invalid)

    warp = _rasterio_warp()
    destination = np.full((target_grid.height, target_grid.width), np.nan, dtype="float32")
    try:
        warp.reproject(
            source=_rasterio().band(dataset, 1),
            destination=destination,
            src_transform=dataset.transform,
            src_crs=_dataset_crs_for_warp(dataset),
            src_nodata=src_nodata,
            dst_transform=_affine_from_grid(target_grid),
            dst_crs=normalize_crs_for_rasterio(target_grid.crs),
            dst_nodata=np.nan,
            resampling=_resampling(resampling),
        )
    except Exception as exc:
        raise RasterAlignmentError(
            code,
            step,
            "Raster band could not be reprojected/resampled to the target grid.",
            {
                "target_crs": target_grid.crs,
                "target_width": target_grid.width,
                "target_height": target_grid.height,
                "cause": exc.__class__.__name__,
            },
            retryable=step is RasterAlignmentStep.OPEN_SENTINEL_ASSET,
        ) from exc

    invalid = np.logical_not(np.isfinite(destination))
    values = _array_to_numeric_grid(destination)
    mask = _array_to_mask_grid(invalid)
    return values, mask


def _read_dataset_band_same_crs(
    *,
    dataset: Any,
    target_grid: GridSpec,
    src_nodata: float | None,
    resampling: str,
    np: Any,
) -> Any:
    windows = import_module("rasterio.windows")
    bounds = _grid_bounds(target_grid)
    window = windows.from_bounds(*bounds, transform=dataset.transform)
    fill_value = src_nodata if src_nodata is not None else np.nan
    values = dataset.read(
        1,
        window=window,
        out_shape=(int(target_grid.height), int(target_grid.width)),
        boundless=True,
        fill_value=fill_value,
        out_dtype="float32",
        resampling=_resampling(resampling),
    )
    if src_nodata is not None:
        values = np.where(values == src_nodata, np.nan, values).astype("float32")
    return values


def _grid_bounds(grid: GridSpec) -> tuple[float, float, float, float]:
    pixel_width, _, origin_x, _, pixel_height, origin_y = grid.transform
    x2 = float(origin_x) + (float(pixel_width) * int(grid.width))
    y2 = float(origin_y) + (float(pixel_height) * int(grid.height))
    return (
        min(float(origin_x), x2),
        min(float(origin_y), y2),
        max(float(origin_x), x2),
        max(float(origin_y), y2),
    )


def _raster_spec_from_dataset(dataset: Any) -> RasterSpec:
    crs = "" if dataset.crs is None else normalize_crs_for_rasterio(str(dataset.crs))
    transform = dataset.transform
    bounds = dataset.bounds
    nodata_value = _dataset_nodata(dataset)
    return RasterSpec(
        crs=crs,
        transform=(
            float(transform.a),
            float(transform.b),
            float(transform.c),
            float(transform.d),
            float(transform.e),
            float(transform.f),
        ),
        width=int(dataset.width),
        height=int(dataset.height),
        resolution=(abs(float(dataset.res[0])), abs(float(dataset.res[1]))),
        bounds=(
            float(bounds.left),
            float(bounds.bottom),
            float(bounds.right),
            float(bounds.top),
        ),
        nodata_policy=NodataPolicy(nodata_value=nodata_value, nodata_ratio=0.0),
    )


def _array_to_numeric_grid(array: Any) -> NumericGrid:
    rows: list[tuple[float, ...]] = []
    for row in array.tolist():
        rows.append(tuple(float(value) for value in row))
    return tuple(rows)


def _array_to_mask_grid(array: Any) -> MaskGrid:
    rows: list[tuple[bool, ...]] = []
    for row in array.tolist():
        rows.append(tuple(bool(value) for value in row))
    return tuple(rows)


def _dataset_nodata(dataset: Any) -> float | None:
    nodata = getattr(dataset, "nodata", None)
    return float(nodata) if nodata is not None else None


def _dataset_crs_for_warp(dataset: Any) -> str:
    if dataset.crs is None:
        return ""
    return normalize_crs_for_rasterio(str(dataset.crs))


def _asset_or_dataset_nodata(asset: BandAsset, dataset: Any) -> float | None:
    if asset.nodata_value is not None:
        return float(asset.nodata_value)
    return _dataset_nodata(dataset)


def _affine_from_grid(grid: GridSpec) -> Any:
    affine_module = import_module("affine")
    return affine_module.Affine(*grid.transform)


def _resampling(name: str) -> Any:
    enums = import_module("rasterio.enums")
    return getattr(enums.Resampling, name)


def _rasterio() -> Any:
    try:
        rasterio = import_module("rasterio")
        ensure_rasterio_proj_data(rasterio)
        return rasterio
    except ImportError as exc:  # pragma: no cover - depends on optional environment
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.OPTIONAL_DEPENDENCY_MISSING,
            RasterAlignmentStep.ALIGN_INPUTS,
            "Rasterio optional dependency is required for real FABDEM/Sentinel-2 alignment.",
            {"extra": "geo"},
            retryable=False,
        ) from exc


def _rasterio_warp() -> Any:
    try:
        ensure_rasterio_proj_data()
        return import_module("rasterio.warp")
    except ImportError as exc:  # pragma: no cover - depends on optional environment
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.OPTIONAL_DEPENDENCY_MISSING,
            RasterAlignmentStep.ALIGN_INPUTS,
            "Rasterio warp support is required for real raster alignment.",
            {"extra": "geo"},
            retryable=False,
        ) from exc


def _numpy() -> Any:
    try:
        return import_module("numpy")
    except ImportError as exc:  # pragma: no cover - depends on optional environment
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.OPTIONAL_DEPENDENCY_MISSING,
            RasterAlignmentStep.ALIGN_INPUTS,
            "NumPy optional dependency is required for real raster alignment.",
            {"extra": "geo"},
            retryable=False,
        ) from exc


__all__ = [
    "AlignedRasterBand",
    "FabdemReadResult",
    "RasterAlignmentError",
    "RasterAlignmentErrorCode",
    "RasterAlignmentStep",
    "RasterioRealInputStackBuilder",
    "RealInputStackResult",
    "Sentinel2AlignmentResult",
    "align_sentinel2_scene",
    "read_fabdem",
]
