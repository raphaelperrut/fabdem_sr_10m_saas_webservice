"""Tests for real FABDEM/Sentinel-2 raster alignment adapters."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from dtm_sr.application.ports import BandAsset, SceneMetadata
from dtm_sr.domain import GridSpec
from dtm_sr.infrastructure.raster import (
    RasterioRealInputStackBuilder,
    align_sentinel2_scene,
    read_fabdem,
)

rasterio = cast(Any, pytest.importorskip("rasterio"))
np = cast(Any, pytest.importorskip("numpy"))

VALID_CRS = "EPSG:31983"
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


def _band_asset(band_id: str, path: Path) -> BandAsset:
    return BandAsset(
        band_id=band_id,
        uri=str(path),
        resolution_m=10.0,
        scale_factor=0.0001,
        nodata_value=0.0,
        metadata={"asset_key": band_id},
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
