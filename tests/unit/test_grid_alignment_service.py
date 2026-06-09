"""Tests for deterministic 10 m target grid alignment."""

from __future__ import annotations

import pytest

from dtm_sr.application import (
    ApplicationError,
    ApplicationErrorCode,
    GridAlignmentPolicy,
    GridAlignmentService,
    RasterDataKind,
    ResamplingMethod,
)
from dtm_sr.domain import GridSpec, RasterSpec

VALID_CRS = "EPSG:31983"
FABDEM_TRANSFORM = (30.0, 0.0, 500_000.0, 0.0, -30.0, 7_500_000.0)
FABDEM_RESOLUTION = (30.0, 30.0)
FABDEM_BOUNDS = (500_000.0, 7_499_400.0, 500_600.0, 7_500_000.0)


def make_fabdem_spec() -> RasterSpec:
    return RasterSpec(
        crs=VALID_CRS,
        transform=FABDEM_TRANSFORM,
        width=20,
        height=20,
        resolution=FABDEM_RESOLUTION,
        bounds=FABDEM_BOUNDS,
    )


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_target_grid_is_deterministic() -> None:
    service = GridAlignmentService()
    source = make_fabdem_spec()

    first = service.build_target_grid(source)
    second = service.build_target_grid(source)

    assert first == second
    assert first.grid.crs == VALID_CRS
    assert first.grid.resolution == (10.0, 10.0)
    assert first.grid.transform == (10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0)
    assert first.grid.width == 60
    assert first.grid.height == 60
    assert first.covered_bounds == FABDEM_BOUNDS


def test_target_grid_covers_non_multiple_aoi_with_ceiling_dimensions() -> None:
    source = RasterSpec(
        crs=VALID_CRS,
        transform=FABDEM_TRANSFORM,
        width=20,
        height=20,
        resolution=FABDEM_RESOLUTION,
        bounds=(500_000.0, 7_499_395.0, 500_605.0, 7_500_000.0),
    )

    target = GridAlignmentService().build_target_grid(source)

    assert target.grid.width == 61
    assert target.grid.height == 61
    assert target.covered_bounds[0] <= source.bounds[0]
    assert target.covered_bounds[1] <= source.bounds[1]
    assert target.covered_bounds[2] >= source.bounds[2]
    assert target.covered_bounds[3] >= source.bounds[3]


def test_geographic_target_grid_uses_degree_pixel_size_and_preserves_extent() -> None:
    source = RasterSpec(
        crs="EPSG:4326",
        transform=(0.0002777777777777778, 0.0, -55.9, 0.0, -0.0002777777777777778, -22.8),
        width=2,
        height=2,
        resolution=(0.0002777777777777778, 0.0002777777777777778),
        bounds=(-55.9, -22.800555555555555, -55.89944444444444, -22.8),
    )

    target = GridAlignmentService().build_target_grid(source)

    assert target.grid.crs == "EPSG:4326"
    assert target.grid.width > 1
    assert target.grid.height > 1
    assert 0.0 < target.grid.transform[0] < 0.001
    assert -0.001 < target.grid.transform[4] < 0.0
    assert target.covered_bounds[0] == source.bounds[0]
    assert target.covered_bounds[3] == source.bounds[3]
    assert target.covered_bounds[2] >= source.bounds[2]
    assert target.covered_bounds[1] <= source.bounds[1]
    assert target.covered_bounds[2] - source.bounds[0] < 0.002
    assert source.bounds[3] - target.covered_bounds[1] < 0.002


def test_mask_resampling_uses_nearest() -> None:
    service = GridAlignmentService(
        GridAlignmentPolicy(
            continuous_resampling=ResamplingMethod.CUBIC,
            mask_resampling=ResamplingMethod.NEAREST,
        )
    )

    assert service.resampling_method_for(RasterDataKind.MASK) is ResamplingMethod.NEAREST


def test_continuous_resampling_uses_configured_method() -> None:
    service = GridAlignmentService(
        GridAlignmentPolicy(continuous_resampling=ResamplingMethod.CUBIC)
    )

    assert service.resampling_method_for(RasterDataKind.CONTINUOUS) is ResamplingMethod.CUBIC


def test_alignment_report_accepts_matching_target_grid() -> None:
    service = GridAlignmentService()
    target = service.build_target_grid(make_fabdem_spec()).grid

    report = service.ensure_aligned(candidate_grid=target, target_grid=target)

    assert report.is_aligned
    assert report.violations == ()


def test_alignment_above_tolerance_fails_before_inference() -> None:
    service = GridAlignmentService(GridAlignmentPolicy(alignment_tolerance_m=0.001))
    target = service.build_target_grid(make_fabdem_spec()).grid
    shifted = GridSpec(
        crs=target.crs,
        transform=(10.0, 0.0, 500_000.01, 0.0, -10.0, 7_500_000.0),
        width=target.width,
        height=target.height,
        resolution=target.resolution,
    )

    with pytest.raises(ApplicationError) as exc_info:
        service.ensure_aligned(candidate_grid=shifted, target_grid=target)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_GRID_ALIGNMENT)
    assert exc_info.value.as_dict()["details"]["violations"][0]["field"] == "transform"


def test_alignment_plan_records_reprojection_resampling_and_crop_needs() -> None:
    service = GridAlignmentService()
    target = service.build_target_grid(make_fabdem_spec()).grid
    source = GridSpec(
        crs="EPSG:4326",
        transform=(30.0, 0.0, 500_000.0, 0.0, -30.0, 7_500_000.0),
        width=20,
        height=20,
        resolution=(30.0, 30.0),
    )

    plan = service.plan_alignment(
        source_grid=source,
        target_grid=target,
        data_kind=RasterDataKind.CONTINUOUS,
    )

    assert plan.requires_reprojection is True
    assert plan.requires_resampling is True
    assert plan.requires_crop_or_pad is True
    assert plan.requires_processing is True
    assert plan.resampling_method is ResamplingMethod.BILINEAR


def test_policy_rejects_invalid_target_resolution() -> None:
    with pytest.raises(ApplicationError) as exc_info:
        GridAlignmentPolicy(target_resolution_m=0.0)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_GRID_ALIGNMENT)
