"""Cloud Optimized GeoTIFF exporter for super-resolution model outputs."""

from __future__ import annotations

import math
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from dtm_sr.application.artifacts import (
    DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
    DEFAULT_SR_OUTPUT_FILENAME,
)
from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelOutput, ModelOutputExportResult
from dtm_sr.domain import GridSpec
from dtm_sr.infrastructure.raster.crs_utils import ensure_rasterio_proj_data

DEFAULT_COG_OUTPUT_FILENAME = DEFAULT_SR_OUTPUT_FILENAME
DEFAULT_COG_OUTPUT_CONTENT_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
DEFAULT_COG_NODATA_VALUE = -9999.0


@dataclass(frozen=True, slots=True)
class CogExportOptions:
    """Options used to export the final super-resolution raster artifact."""

    filename: str = DEFAULT_COG_OUTPUT_FILENAME
    content_type: str = DEFAULT_COG_OUTPUT_CONTENT_TYPE
    dtype: str = "float32"
    nodata_value: float = DEFAULT_COG_NODATA_VALUE
    compress: str = "DEFLATE"
    predictor: int = 3
    tiled: bool = True
    block_size: int = 512
    overview_levels: tuple[int, ...] = (2, 4, 8, 16)
    overview_resampling: str = "nearest"
    band_description: str = DEFAULT_SR_OUTPUT_ARTIFACT_TYPE
    validate_after_write: bool = True

    def __post_init__(self) -> None:
        if not self.filename.strip():
            raise _cog_export_error(
                "COG output filename must not be empty.",
                {"field": "filename"},
            )
        if self.nodata_value is not None and not math.isfinite(self.nodata_value):
            raise _cog_export_error(
                "COG nodata value must be finite.",
                {"field": "nodata_value", "value": self.nodata_value},
            )
        if self.block_size <= 0:
            raise _cog_export_error(
                "COG block_size must be greater than zero.",
                {"field": "block_size", "value": self.block_size},
            )
        if any(level <= 1 for level in self.overview_levels):
            raise _cog_export_error(
                "COG overview levels must be greater than one.",
                {"overview_levels": self.overview_levels},
            )


class CogExporter:
    """Export a single-band super-resolution output as a COG-ready GeoTIFF."""

    def __init__(self, options: CogExportOptions | None = None) -> None:
        self._options = options or CogExportOptions()

    def export(
        self,
        output: ModelOutput,
        *,
        filename: str | None = None,
    ) -> ModelOutputExportResult:
        """Serialize the model output into a GeoTIFF/COG artifact."""
        rasterio_module, transform_module, numpy_module = _load_raster_dependencies()
        array = numpy_module.asarray(output.values, dtype=self._options.dtype)
        profile = self._base_profile(output.target_grid, transform_module)

        resolved_filename = filename.strip() if filename is not None else self._options.filename

        if not resolved_filename:
            raise _cog_export_error(
                "COG output filename must not be empty.",
                {"field": "filename"},
            )

        try:
            content, actual_driver = self._write_geotiff_bytes(
                output=output,
                array=array,
                profile=profile,
                rasterio_module=rasterio_module,
            )
            validation = (
                self._validate_written_raster(content, output.target_grid, rasterio_module)
                if self._options.validate_after_write
                else {"validated": False}
            )
        except ApplicationError:
            raise
        except Exception as exc:  # pragma: no cover - adapter boundary safety net.
            raise _cog_export_error(
                "Could not export super-resolution output as GeoTIFF.",
                {"filename": resolved_filename, "shape": output.shape},
            ) from exc

        return ModelOutputExportResult(
            content=content,
            filename=resolved_filename,
            content_type=self._options.content_type,
            metadata={
                "profile": "cloud_optimized_geotiff",
                "driver": actual_driver,
                "filename": resolved_filename,
                "dtype": self._options.dtype,
                "nodata_value": self._options.nodata_value,
                "compress": self._options.compress,
                "predictor": self._options.predictor,
                "tiled": self._options.tiled,
                "block_size": self._options.block_size,
                "overview_levels": _usable_overview_levels(
                    output.target_grid.height,
                    output.target_grid.width,
                    self._options.overview_levels,
                ),
                "overview_resampling": self._options.overview_resampling,
                "band_count": 1,
                "band_description": self._options.band_description,
                "crs": output.target_grid.crs,
                "transform": output.target_grid.transform,
                "width": output.target_grid.width,
                "height": output.target_grid.height,
                "model_id": output.model_id,
                "model_version": output.model_version,
                "source_metadata": dict(output.metadata),
                "validation": validation,
            },
        )

    def _base_profile(self, grid: GridSpec, transform_module: Any) -> dict[str, Any]:
        return {
            "driver": "GTiff",
            "height": grid.height,
            "width": grid.width,
            "count": 1,
            "dtype": self._options.dtype,
            "crs": grid.crs,
            "transform": transform_module.Affine(*grid.transform),
            "nodata": self._options.nodata_value,
            "compress": self._options.compress,
            "predictor": self._options.predictor,
            "tiled": self._options.tiled,
            "blockxsize": self._options.block_size,
            "blockysize": self._options.block_size,
        }

    def _write_geotiff_bytes(
        self,
        *,
        output: ModelOutput,
        array: Any,
        profile: dict[str, Any],
        rasterio_module: Any,
    ) -> tuple[bytes, str]:
        with rasterio_module.MemoryFile() as memory_file:
            with memory_file.open(**profile) as dataset:
                dataset.write(array, 1)
                dataset.set_band_description(1, self._options.band_description)
                dataset.update_tags(
                    1,
                    name=DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
                    dtype=self._options.dtype,
                    nodata=str(self._options.nodata_value),
                    unit="meter",
                    role="super_resolution_output",
                    source="model_output",
                )
                dataset.update_tags(
                    artifact_type=DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
                    model_id=output.model_id,
                    model_version=output.model_version,
                    crs=output.target_grid.crs,
                    width=str(output.target_grid.width),
                    height=str(output.target_grid.height),
                    transform=",".join(str(value) for value in output.target_grid.transform),
                    cog_profile="internal_tiled_geotiff",
                )
                overviews = _usable_overview_levels(
                    output.target_grid.height,
                    output.target_grid.width,
                    self._options.overview_levels,
                )
                if overviews:
                    dataset.build_overviews(
                        list(overviews),
                        _overview_resampling(rasterio_module, self._options.overview_resampling),
                    )
                    dataset.update_tags(
                        ns="rio_overview",
                        resampling=self._options.overview_resampling,
                    )
            try:
                shutil_module: Any = import_module("rasterio.shutil")
                with rasterio_module.MemoryFile() as cog_memory_file:
                    shutil_module.copy(
                        memory_file.name,
                        cog_memory_file.name,
                        driver="COG",
                        COMPRESS=self._options.compress,
                        BLOCKSIZE=self._options.block_size,
                        OVERVIEW_RESAMPLING=self._options.overview_resampling,
                    )
                    return cog_memory_file.read(), "COG"
            except Exception:  # pragma: no cover - depends on local GDAL COG support.
                content = memory_file.read()
        return content, "GTiff"

    def _validate_written_raster(
        self,
        content: bytes,
        grid: GridSpec,
        rasterio_module: Any,
    ) -> dict[str, Any]:
        with (
            rasterio_module.MemoryFile(content) as memory_file,
            memory_file.open() as dataset,
        ):
            transform = tuple(dataset.transform)[:6]
            expected_transform = tuple(float(value) for value in grid.transform)
            actual_transform = tuple(float(value) for value in transform)
            checks = {
                "validated": True,
                "driver": str(dataset.driver),
                "width": int(dataset.width),
                "height": int(dataset.height),
                "count": int(dataset.count),
                "crs": str(dataset.crs),
                "transform": actual_transform,
                "dtype": str(dataset.dtypes[0]),
                "nodata": float(dataset.nodata),
            }
            if dataset.width != grid.width or dataset.height != grid.height:
                raise _cog_export_error(
                    "Exported GeoTIFF dimensions do not match the target grid.",
                    {
                        "expected": (grid.width, grid.height),
                        "actual": (dataset.width, dataset.height),
                    },
                )
            if dataset.count != 1:
                raise _cog_export_error(
                    "Exported GeoTIFF must contain exactly one band.",
                    {"actual_band_count": dataset.count},
                )
            if str(dataset.crs) != grid.crs:
                raise _cog_export_error(
                    "Exported GeoTIFF CRS does not match the target grid.",
                    {"expected": grid.crs, "actual": str(dataset.crs)},
                )
            if actual_transform != expected_transform:
                raise _cog_export_error(
                    "Exported GeoTIFF transform does not match the target grid.",
                    {"expected": expected_transform, "actual": actual_transform},
                )
            return checks


def _load_raster_dependencies() -> tuple[Any, Any, Any]:
    try:
        rasterio_module: Any = import_module("rasterio")
        ensure_rasterio_proj_data(rasterio_module)
        transform_module: Any = import_module("rasterio.transform")
        numpy_module: Any = import_module("numpy")
    except ImportError as exc:  # pragma: no cover - exercised without geo extras installed.
        raise _cog_export_error(
            "Rasterio and NumPy are required to export COG artifacts.",
            {"extras": "geo", "package": exc.name},
        ) from exc
    return rasterio_module, transform_module, numpy_module


def _overview_resampling(rasterio_module: Any, name: str) -> Any:
    return getattr(rasterio_module.enums.Resampling, name)


def _usable_overview_levels(
    height: int,
    width: int,
    configured_levels: tuple[int, ...],
) -> tuple[int, ...]:
    min_dimension = min(height, width)
    return tuple(level for level in configured_levels if min_dimension // level >= 1)


def _cog_export_error(message: str, details: dict[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.COG_EXPORT_ERROR,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "CogExportOptions",
    "CogExporter",
    "DEFAULT_COG_NODATA_VALUE",
    "DEFAULT_COG_OUTPUT_CONTENT_TYPE",
    "DEFAULT_COG_OUTPUT_FILENAME",
]
