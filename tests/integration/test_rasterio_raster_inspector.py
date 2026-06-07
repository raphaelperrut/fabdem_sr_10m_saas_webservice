from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.domain import DomainError, DomainErrorCode, RasterSpec
from dtm_sr.infrastructure.raster import RasterioRasterInspector

rasterio = cast(Any, pytest.importorskip("rasterio"))
np = cast(Any, pytest.importorskip("numpy"))


@pytest.fixture
def valid_geotiff_path(tmp_path: Path) -> Path:
    path = tmp_path / "valid_fabdem_like.tif"
    transform = rasterio.transform.from_origin(500000.0, 7200000.0, 30.0, 30.0)
    data = np.array(
        [
            [100.0, 101.0, 102.0],
            [103.0, -9999.0, 105.0],
        ],
        dtype="float32",
    )

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs="EPSG:31983",
        transform=transform,
        nodata=-9999.0,
    ) as dataset:
        dataset.write(data, 1)

    return path


def _write_geotiff_without_crs(path: Path) -> None:
    transform = rasterio.transform.from_origin(500000.0, 7200000.0, 30.0, 30.0)
    data = np.array([[1.0, 2.0], [3.0, 4.0]], dtype="float32")

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        transform=transform,
    ) as dataset:
        dataset.write(data, 1)


def test_valid_geotiff_fixture_yields_raster_spec(valid_geotiff_path: Path) -> None:
    inspection = RasterioRasterInspector().inspect(valid_geotiff_path)

    assert isinstance(inspection.spec, RasterSpec)
    assert inspection.spec.crs == "EPSG:31983"
    assert inspection.spec.width == 3
    assert inspection.spec.height == 2
    assert inspection.spec.resolution == (30.0, 30.0)
    assert inspection.spec.nodata_policy.nodata_value == -9999.0
    assert inspection.spec.nodata_policy.nodata_ratio == pytest.approx(1 / 6)
    assert inspection.dtype == "float32"
    assert inspection.band_count == 1
    assert inspection.statistics.min_value == 100.0
    assert inspection.statistics.max_value == 105.0
    assert inspection.statistics.valid_pixel_count == 5
    assert inspection.statistics.nodata_pixel_count == 1


def test_corrupted_geotiff_returns_invalid_raster_error(tmp_path: Path) -> None:
    corrupted_path = tmp_path / "corrupted.tif"
    corrupted_path.write_bytes(b"this is not a geotiff")

    with pytest.raises(ApplicationError) as exc_info:
        RasterioRasterInspector().inspect(corrupted_path)

    assert exc_info.value.code is ApplicationErrorCode.INVALID_RASTER
    assert exc_info.value.retryable is False
    assert exc_info.value.details["path"] == str(corrupted_path)


def test_raster_without_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "without_crs.tif"
    _write_geotiff_without_crs(path)

    with pytest.raises(DomainError) as exc_info:
        RasterioRasterInspector().inspect(path)

    assert exc_info.value.code is DomainErrorCode.INVALID_CRS
