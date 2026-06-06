"""Unit tests for pure geospatial domain value objects."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from dtm_sr.domain import AreaOfInterest, DomainError, DomainErrorCode, GridSpec, RasterSpec
from dtm_sr.domain.geospatial import NodataPolicy

VALID_CRS = "EPSG:31983"
VALID_TRANSFORM = (10.0, 0.0, 500_000.0, 0.0, -10.0, 7_400_000.0)
VALID_RESOLUTION = (10.0, 10.0)
VALID_BOUNDS = (500_000.0, 7_399_000.0, 501_000.0, 7_400_000.0)


def make_raster_spec() -> RasterSpec:
    return RasterSpec(
        crs=VALID_CRS,
        transform=VALID_TRANSFORM,
        width=100,
        height=100,
        resolution=VALID_RESOLUTION,
        bounds=VALID_BOUNDS,
    )


def assert_domain_error(exc_info: pytest.ExceptionInfo[DomainError], code: DomainErrorCode) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_raster_spec_requires_crs() -> None:
    with pytest.raises(DomainError) as exc_info:
        RasterSpec(
            crs=" ",
            transform=VALID_TRANSFORM,
            width=100,
            height=100,
            resolution=VALID_RESOLUTION,
            bounds=VALID_BOUNDS,
        )

    assert_domain_error(exc_info, DomainErrorCode.INVALID_CRS)


def test_raster_spec_rejects_invalid_dimensions() -> None:
    with pytest.raises(DomainError) as exc_info:
        RasterSpec(
            crs=VALID_CRS,
            transform=VALID_TRANSFORM,
            width=0,
            height=100,
            resolution=VALID_RESOLUTION,
            bounds=VALID_BOUNDS,
        )

    assert_domain_error(exc_info, DomainErrorCode.INVALID_DIMENSIONS)


def test_grid_spec_requires_positive_resolution() -> None:
    with pytest.raises(DomainError) as exc_info:
        GridSpec(
            crs=VALID_CRS,
            transform=VALID_TRANSFORM,
            width=100,
            height=100,
            resolution=(0.0, 10.0),
        )

    assert_domain_error(exc_info, DomainErrorCode.INVALID_RESOLUTION)


def test_area_of_interest_rejects_empty_geometry() -> None:
    with pytest.raises(DomainError) as exc_info:
        AreaOfInterest(bounds=(0.0, 0.0, 0.0, 1.0), crs=VALID_CRS)

    assert_domain_error(exc_info, DomainErrorCode.INVALID_BOUNDS)


def test_raster_spec_rejects_degenerate_transform() -> None:
    with pytest.raises(DomainError) as exc_info:
        RasterSpec(
            crs=VALID_CRS,
            transform=(0.0, 0.0, 500_000.0, 0.0, 0.0, 7_400_000.0),
            width=100,
            height=100,
            resolution=VALID_RESOLUTION,
            bounds=VALID_BOUNDS,
        )

    assert_domain_error(exc_info, DomainErrorCode.INVALID_TRANSFORM)


def test_raster_spec_exposes_grid_and_aoi() -> None:
    spec = make_raster_spec()

    assert spec.grid.pixel_count == 10_000
    assert spec.aoi.area == 1_000_000.0


def test_nodata_policy_validates_ratio() -> None:
    with pytest.raises(DomainError) as exc_info:
        NodataPolicy(nodata_value=-9999.0, nodata_ratio=1.2)

    assert_domain_error(exc_info, DomainErrorCode.INVALID_NODATA_POLICY)


def test_value_objects_are_immutable() -> None:
    spec = make_raster_spec()

    with pytest.raises(FrozenInstanceError):
        spec.width = 10  # type: ignore[misc]


def test_domain_package_does_not_import_heavy_runtime_dependencies() -> None:
    domain_dir = Path(__file__).parents[2] / "src" / "dtm_sr" / "domain"
    forbidden_imports = (
        "import fastapi",
        "from fastapi",
        "import rasterio",
        "from rasterio",
        "import torch",
        "from torch",
        "import sqlalchemy",
        "from sqlalchemy",
    )

    for module_path in domain_dir.glob("*.py"):
        module_text = module_path.read_text(encoding="utf-8")
        assert not any(forbidden in module_text for forbidden in forbidden_imports)
