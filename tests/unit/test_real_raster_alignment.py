"""Tests for real FABDEM/Sentinel-2 raster alignment adapters."""

from __future__ import annotations

import os
from datetime import date
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from dtm_sr.application.ports import BandAsset, SceneMetadata
from dtm_sr.domain import AreaOfInterest, GridSpec
from dtm_sr.infrastructure.raster import (
    RasterAlignmentError,
    RasterAlignmentErrorCode,
    RasterAlignmentStep,
    RasterioRealInputStackBuilder,
    align_sentinel2_scene,
    read_fabdem,
    transform_aoi_to_wgs84,
)
from dtm_sr.infrastructure.raster.crs_utils import ensure_rasterio_proj_data

rasterio = cast(Any, pytest.importorskip("rasterio"))
np = cast(Any, pytest.importorskip("numpy"))

VALID_CRS = "EPSG:31983"
WGS84_WKT = (
    'GEOGCS["WGS 84",DATUM["World Geodetic System 1984",'
    'SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
    'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
    'AXIS["Latitude",NORTH],AXIS["Longitude",EAST]]'
)
TARGET_GRID_2X2 = GridSpec(
    crs=VALID_CRS,
    transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
    width=2,
    height=2,
    resolution=(10.0, 10.0),
)


def _write_geotiff(
    path: Path,
    values: list[list[float]],
    *,
    pixel_size: float = 10.0,
    nodata: float | None = None,
) -> None:
    ensure_rasterio_proj_data(rasterio)
    data = np.array(values, dtype="float32")
    transform = rasterio.transform.from_origin(500_000.0, 7_500_000.0, pixel_size, pixel_size)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs=VALID_CRS,
        transform=transform,
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)


def _write_geotiff_with_mask(
    path: Path,
    values: list[list[float]],
    mask: list[list[int]],
    *,
    pixel_size: float = 10.0,
) -> None:
    ensure_rasterio_proj_data(rasterio)

    data = np.array(values, dtype="float32")
    mask_data = np.array(mask, dtype="uint8")

    transform = rasterio.transform.from_origin(
        500_000.0,
        7_500_000.0,
        pixel_size,
        pixel_size,
    )

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs=VALID_CRS,
        transform=transform,
        nodata=None,
    ) as dataset:
        dataset.write(data, 1)
        dataset.write_mask(mask_data)


def test_read_fabdem_preserves_internal_mask_during_resampling(
    tmp_path: Path,
) -> None:
    path = tmp_path / "fabdem_mask_20m.tif"

    _write_geotiff_with_mask(
        path,
        values=[
            [100.0, 101.0],
            [102.0, 103.0],
        ],
        mask=[
            [255, 0],
            [255, 255],
        ],
        pixel_size=20.0,
    )

    result = read_fabdem(path)

    assert result.target_grid.width == 4
    assert result.target_grid.height == 4

    invalid_count = sum(1 for row in result.dem_base.invalid_mask for invalid in row if invalid)

    # Um pixel 20 m mascarado deve ocupar aproximadamente
    # uma região 2x2 na grade de 10 m.
    assert invalid_count == 4

    assert result.dem_base.invalid_mask[0][2] is True
    assert result.dem_base.invalid_mask[0][3] is True
    assert result.dem_base.invalid_mask[1][2] is True
    assert result.dem_base.invalid_mask[1][3] is True


def _write_geographic_geotiff(
    path: Path,
    values: list[list[float]],
    *,
    pixel_size_degrees: float = 0.0002777777777777778,
    nodata: float | None = None,
    crs: str = "EPSG:4326",
) -> None:
    ensure_rasterio_proj_data(rasterio)
    data = np.array(values, dtype="float32")
    transform = rasterio.transform.from_origin(
        -55.9,
        -22.8,
        pixel_size_degrees,
        pixel_size_degrees,
    )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)


def _band_asset(band_id: str, path: Path) -> BandAsset:
    return BandAsset(
        band_id=band_id,
        uri=str(path),
        resolution_m=10.0,
        scale_factor=0.0001,
        nodata_value=0.0,
        metadata={"asset_key": band_id},
    )


def test_read_fabdem_preserves_internal_dataset_mask(
    tmp_path: Path,
) -> None:
    path = tmp_path / "fabdem_with_water_mask.tif"

    _write_geotiff_with_mask(
        path,
        values=[
            [100.0, 101.0],
            [102.0, 103.0],
        ],
        mask=[
            [255, 0],
            [255, 255],
        ],
    )

    result = read_fabdem(path)

    assert result.dem_base.invalid_mask == (
        (False, True),
        (False, False),
    )

    assert result.dem_base.metadata["source_mask_policy"] == "rasterio_read_masks"


def test_read_fabdem_applies_centimeter_scale_and_zero_nodata(
    tmp_path: Path,
) -> None:
    path = tmp_path / "dem_cm.tif"

    _write_geotiff(
        path,
        [
            [0.0, 10_000.0],
            [20_000.0, 30_000.0],
        ],
        nodata=-32768.0,
    )

    result = read_fabdem(
        path,
        vertical_scale=0.01,
        zero_is_nodata=True,
    )

    assert result.dem_base.invalid_mask == (
        (True, False),
        (False, False),
    )

    assert result.dem_base.values[0][1] == pytest.approx(100.0)
    assert result.dem_base.values[1][0] == pytest.approx(200.0)
    assert result.dem_base.values[1][1] == pytest.approx(300.0)

    assert result.dem_base.metadata["vertical_scale"] == 0.01
    assert result.dem_base.metadata["zero_is_nodata"] is True

    assert result.dem_base.metadata["preprocessing_order"] == (
        "mask",
        "vertical_scale",
        "round",
        "resample",
    )


def test_read_fabdem_rounds_after_vertical_scale(
    tmp_path: Path,
) -> None:
    path = tmp_path / "dem_precision.tif"

    _write_geotiff(
        path,
        [
            [10_000.49, 10_001.51],
            [10_002.49, 10_003.51],
        ],
        pixel_size=10.0,
        nodata=-9999.0,
    )

    result = read_fabdem(
        path,
        vertical_scale=0.01,
    )

    assert result.dem_base.values[0][0] == pytest.approx(
        100.00,
        abs=1.0e-4,
    )

    assert result.dem_base.values[0][1] == pytest.approx(
        100.02,
        abs=1.0e-4,
    )

    assert result.dem_base.values[1][0] == pytest.approx(
        100.02,
        abs=1.0e-4,
    )

    assert result.dem_base.values[1][1] == pytest.approx(
        100.04,
        abs=1.0e-4,
    )

    assert result.dem_base.metadata["input_precision_decimals"] == 2


def test_read_fabdem_accepts_vertical_scale_greater_than_one(
    tmp_path: Path,
) -> None:
    path = tmp_path / "dem_scaled_up.tif"

    _write_geotiff(
        path,
        [
            [10.0, 20.0],
            [30.0, 40.0],
        ],
        nodata=-9999.0,
    )

    result = read_fabdem(
        path,
        vertical_scale=100.0,
    )

    assert result.dem_base.values == (
        (1000.0, 2000.0),
        (3000.0, 4000.0),
    )

    assert result.dem_base.metadata["vertical_scale"] == 100.0


def test_processing_aoi_uses_full_fabdem_target_grid_lattice(
    tmp_path: Path,
) -> None:
    path = tmp_path / "fabdem_chunk_grid.tif"

    values = [[100.0 for _ in range(40)] for _ in range(40)]

    _write_geographic_geotiff(
        path,
        values,
        nodata=-9999.0,
    )

    full = read_fabdem(path)

    min_x, min_y, max_x, max_y = full.metadata["source_bounds"]
    middle_x = (min_x + max_x) / 2.0

    left = read_fabdem(
        path,
        processing_aoi=AreaOfInterest(
            bounds=(
                min_x,
                min_y,
                middle_x,
                max_y,
            ),
            crs="EPSG:4326",
        ),
    )

    right = read_fabdem(
        path,
        processing_aoi=AreaOfInterest(
            bounds=(
                middle_x,
                min_y,
                max_x,
                max_y,
            ),
            crs="EPSG:4326",
        ),
    )

    assert left.target_grid.resolution == full.target_grid.resolution
    assert right.target_grid.resolution == full.target_grid.resolution

    pixel_width, pixel_height = full.target_grid.resolution

    for chunk in (left, right):
        col_offset = (chunk.target_grid.transform[2] - full.target_grid.transform[2]) / pixel_width

        row_offset = (full.target_grid.transform[5] - chunk.target_grid.transform[5]) / pixel_height

        assert col_offset == pytest.approx(
            round(col_offset),
            abs=1.0e-6,
        )

        assert row_offset == pytest.approx(
            round(row_offset),
            abs=1.0e-6,
        )


def _scene(tmp_path: Path) -> SceneMetadata:
    values_by_band = {
        "B02": [[1200.0, 2200.0], [3200.0, 4200.0]],
        "B03": [[1100.0, 2100.0], [3100.0, 4100.0]],
        "B04": [[1000.0, 2000.0], [3000.0, 4000.0]],
        "B08": [[1300.0, 2300.0], [3300.0, 4300.0]],
    }
    bands: dict[str, BandAsset] = {}
    for band_id, values in values_by_band.items():
        path = tmp_path / f"{band_id}.tif"
        _write_geotiff(path, values, nodata=0.0)
        bands[band_id] = _band_asset(band_id, path)
    return SceneMetadata(
        provider="fixture",
        scene_id="S2_FIXTURE",
        acquired_at=date(2024, 8, 1),
        cloud_cover_percent=2.0,
        bands=bands,
    )


def test_fabdem_reader_produces_dem_base_channel(tmp_path: Path) -> None:
    fabdem_path = tmp_path / "fabdem_20m.tif"
    _write_geotiff(
        fabdem_path,
        [[100.0, 101.0], [102.0, -9999.0]],
        pixel_size=20.0,
        nodata=-9999.0,
    )

    result = read_fabdem(fabdem_path)

    assert result.dem_base.channel_name == "dem_base"
    assert result.dem_base.band_id == "FABDEM"
    assert result.raster_spec.crs == VALID_CRS
    assert result.target_grid.resolution == (10.0, 10.0)
    assert result.target_grid.width == 4
    assert result.target_grid.height == 4
    assert len(result.dem_base.values) == 4
    assert len(result.dem_base.values[0]) == 4
    assert any(any(row) for row in result.dem_base.invalid_mask)


def test_rasterio_proj_data_is_forced_to_bundled_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PROJ_DATA", "C:/invalid/proj_data")
    monkeypatch.setenv("PROJ_LIB", "C:/invalid/proj_lib")
    expected = Path(rasterio.__file__).resolve().parent / "proj_data"

    ensure_rasterio_proj_data(rasterio)

    assert expected.joinpath("proj.db").exists()
    assert str(expected) == os.environ["PROJ_DATA"]
    assert str(expected) == os.environ["PROJ_LIB"]


def test_geographic_fabdem_reader_uses_degree_target_pixels_without_huge_extent(
    tmp_path: Path,
) -> None:
    fabdem_path = tmp_path / "fabdem_wgs84.tif"
    _write_geographic_geotiff(
        fabdem_path,
        [[100.0, 101.0], [102.0, 103.0]],
        nodata=-9999.0,
    )

    result = read_fabdem(fabdem_path)

    assert result.raster_spec.crs == "EPSG:4326"
    assert result.target_grid.crs == "EPSG:4326"
    assert result.target_grid.width > 1
    assert result.target_grid.height > 1
    assert result.target_grid.width < 20
    assert result.target_grid.height < 20
    assert 0.0 < result.target_grid.transform[0] < 0.001
    assert -0.001 < result.target_grid.transform[4] < 0.0
    covered_bounds = result.metadata["covered_bounds"]
    source_bounds = result.metadata["source_bounds"]
    assert covered_bounds[0] == source_bounds[0]
    assert covered_bounds[3] == source_bounds[3]
    assert covered_bounds[2] - source_bounds[0] < 0.002
    assert source_bounds[3] - covered_bounds[1] < 0.002


def test_wgs84_wkt_fabdem_reader_normalizes_target_grid_crs(tmp_path: Path) -> None:
    fabdem_path = tmp_path / "fabdem_wgs84_wkt.tif"
    _write_geographic_geotiff(
        fabdem_path,
        [[100.0]],
        nodata=-9999.0,
        crs=WGS84_WKT,
    )

    result = read_fabdem(fabdem_path)

    assert result.raster_spec.crs == "EPSG:4326"
    assert result.target_grid.crs == "EPSG:4326"


def test_wgs84_wkt_fabdem_reader_resamples_after_preprocessing(
    tmp_path: Path,
) -> None:
    fabdem_path = tmp_path / "fabdem_wgs84_wkt_preprocessed.tif"

    _write_geographic_geotiff(
        fabdem_path,
        [
            [10_000.0, 20_000.0],
            [30_000.0, 40_000.0],
        ],
        nodata=-9999.0,
        crs=WGS84_WKT,
    )

    result = read_fabdem(
        fabdem_path,
        vertical_scale=0.01,
    )

    valid_values = [
        value
        for row, mask_row in zip(
            result.dem_base.values,
            result.dem_base.invalid_mask,
            strict=True,
        )
        for value, invalid in zip(
            row,
            mask_row,
            strict=True,
        )
        if not invalid
    ]

    assert valid_values
    assert min(valid_values) >= 100.0
    assert max(valid_values) <= 400.0
    assert result.dem_base.metadata["vertical_scale"] == 0.01
    assert result.dem_base.metadata["input_precision_decimals"] == 2
    assert result.dem_base.metadata["preprocessing_order"] == (
        "mask",
        "vertical_scale",
        "round",
        "resample",
    )


def test_aligned_sentinel_bands_match_target_grid(tmp_path: Path) -> None:
    scene = _scene(tmp_path)

    result = align_sentinel2_scene(scene=scene, target_grid=TARGET_GRID_2X2)

    for band in result.bands_by_channel.values():
        assert band.grid == TARGET_GRID_2X2
        assert len(band.values) == TARGET_GRID_2X2.height
        assert len(band.values[0]) == TARGET_GRID_2X2.width
        assert len(band.invalid_mask) == TARGET_GRID_2X2.height
        assert len(band.invalid_mask[0]) == TARGET_GRID_2X2.width
    assert result.ndvi.values[0][0] == pytest.approx((1300.0 - 1000.0) / (1300.0 + 1000.0))
    assert result.ndvi.mask == ((False, False), (False, False))


def test_aligned_sentinel_bands_accept_wgs84_wkt_target_grid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_input_alignment = import_module("dtm_sr.infrastructure.raster.real_input_alignment")
    bands: dict[str, BandAsset] = {}
    for band_id in ("B02", "B03", "B04", "B08"):
        path = tmp_path / f"wgs84_{band_id}.tif"
        _write_geographic_geotiff(path, [[1200.0]], nodata=0.0)
        bands[band_id] = _band_asset(band_id, path)
    scene = SceneMetadata(
        provider="fixture",
        scene_id="S2_WGS84_FIXTURE",
        acquired_at=date(2024, 8, 1),
        cloud_cover_percent=2.0,
        bands=bands,
    )
    target_grid = GridSpec(
        crs=WGS84_WKT,
        transform=(0.0002777777777777778, 0.0, -55.9, 0.0, -0.0002777777777777778, -22.8),
        width=1,
        height=1,
        resolution=(0.0002777777777777778, 0.0002777777777777778),
    )

    def fail_if_warp_is_requested() -> Any:
        raise RuntimeError("warp should not be needed for equivalent CRS resampling")

    monkeypatch.setattr(real_input_alignment, "_rasterio_warp", fail_if_warp_is_requested)

    result = align_sentinel2_scene(scene=scene, target_grid=target_grid)

    assert result.blue.grid == target_grid
    assert len(result.blue.values) == 1
    assert len(result.blue.values[0]) == 1


def test_real_stack_builder_receives_7_aligned_channels(tmp_path: Path) -> None:
    fabdem_path = tmp_path / "fabdem_10m.tif"
    _write_geotiff(fabdem_path, [[100.0, 101.0], [102.0, 103.0]], nodata=-9999.0)

    result = RasterioRealInputStackBuilder().build(fabdem_path=fabdem_path, scene=_scene(tmp_path))

    assert result.stack.shape == (7, 2, 2)
    assert result.stack.channel_order == (
        "dem_base",
        "red",
        "green",
        "blue",
        "nir",
        "ndvi",
        "nodata_mask",
    )
    assert result.stack.values[1][0][0] == pytest.approx(0.1)
    assert result.stack.values[4][0][0] == pytest.approx(0.13)
    assert result.stack.values[6] == ((1.0, 1.0), (1.0, 1.0))


def test_fabdem_projected_aoi_transforms_to_wgs84_for_stac_query() -> None:
    aoi = AreaOfInterest(
        bounds=(500_000.0, 7_499_980.0, 500_020.0, 7_500_000.0),
        crs=VALID_CRS,
    )

    transformed = transform_aoi_to_wgs84(aoi)

    min_lon, min_lat, max_lon, max_lat = transformed.bounds
    assert transformed.crs == "EPSG:4326"
    assert min_lon < max_lon
    assert min_lat < max_lat
    assert -60.0 < min_lon < -40.0
    assert -25.0 < min_lat < -5.0
    assert -60.0 < max_lon < -40.0
    assert -25.0 < max_lat < -5.0


def test_wgs84_wkt_aoi_is_accepted_without_reprojection() -> None:
    wgs84_wkt = (
        'GEOGCS["WGS 84",DATUM["World Geodetic System 1984",'
        'SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
        'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
        'AXIS["Latitude",NORTH],AXIS["Longitude",EAST]]'
    )
    aoi = AreaOfInterest(
        bounds=(-55.92, -22.811944444444443, -55.475833333333334, -22.265833333333333),
        crs=wgs84_wkt,
    )

    transformed = transform_aoi_to_wgs84(aoi)

    assert transformed.crs == "EPSG:4326"
    assert transformed.bounds == pytest.approx(aoi.bounds)


def test_wgs84_wkt_aoi_is_accepted_when_crs_parser_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    crs_utils = import_module("dtm_sr.infrastructure.raster.crs_utils")
    real_import_module = crs_utils.import_module

    def fail_for_rasterio_crs(module_name: str) -> Any:
        if module_name == "rasterio.crs":
            raise RuntimeError("proj database unavailable")
        return real_import_module(module_name)

    monkeypatch.setattr(crs_utils, "import_module", fail_for_rasterio_crs)
    wgs84_wkt = (
        'GEOGCS["WGS 84",DATUM["World Geodetic System 1984",'
        'SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
        'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
        'AXIS["Latitude",NORTH],AXIS["Longitude",EAST]]'
    )
    aoi = AreaOfInterest(
        bounds=(-55.92, -22.811944444444443, -55.475833333333334, -22.265833333333333),
        crs=wgs84_wkt,
    )

    transformed = transform_aoi_to_wgs84(aoi)

    assert transformed.crs == "EPSG:4326"
    assert transformed.bounds == pytest.approx(aoi.bounds)


def test_processing_aoi_accepts_equivalent_wgs84_wkt_source_crs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crs_utils = import_module("dtm_sr.infrastructure.raster.crs_utils")
    real_input_alignment = import_module("dtm_sr.infrastructure.raster.real_input_alignment")
    real_import_module = crs_utils.import_module

    def fail_for_rasterio_crs(module_name: str) -> Any:
        if module_name == "rasterio.crs":
            raise RuntimeError("proj database unavailable")
        return real_import_module(module_name)

    monkeypatch.setattr(crs_utils, "import_module", fail_for_rasterio_crs)
    wgs84_wkt = (
        'GEOGCS["WGS 84",DATUM["World Geodetic System 1984",'
        'SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
        'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
        'AXIS["Latitude",NORTH],AXIS["Longitude",EAST]]'
    )
    aoi = AreaOfInterest(
        bounds=(-55.92, -22.445, -55.740833333333335, -22.265833333333333),
        crs="EPSG:4326",
    )

    transformed = real_input_alignment._processing_aoi_bounds_in_source_crs(
        processing_aoi=aoi,
        source_crs=wgs84_wkt,
    )

    assert transformed == pytest.approx(aoi.bounds)


def test_missing_fabdem_crs_fails_with_actionable_error() -> None:
    raw_aoi = cast(
        AreaOfInterest,
        SimpleNamespace(bounds=(500_000.0, 7_499_980.0, 500_020.0, 7_500_000.0), crs=""),
    )

    with pytest.raises(RasterAlignmentError) as exc_info:
        transform_aoi_to_wgs84(raw_aoi)

    error = exc_info.value
    assert error.code is RasterAlignmentErrorCode.FABDEM_CRS_MISSING
    assert error.step is RasterAlignmentStep.TRANSFORM_AOI_TO_WGS84
    assert error.retryable is False
    assert "FABDEM CRS" in error.message
    assert error.details["target_crs"] == "EPSG:4326"
