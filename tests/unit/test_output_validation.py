"""Tests for final output integrity validation."""

from __future__ import annotations

import math

from dtm_sr.application import (
    OutputValidationIssueCode,
    OutputValidationPolicy,
    OutputValidationRequest,
    OutputValidationSeverity,
    OutputValidator,
)
from dtm_sr.domain import GridSpec


def test_reject_output_with_nan_outside_mask() -> None:
    report = OutputValidator().validate(
        OutputValidationRequest(
            target_grid=_grid(),
            values=((100.0, math.nan), (102.0, 103.0)),
            invalid_mask=((False, False), (False, False)),
        )
    )

    assert not report.is_valid
    assert report.errors[0].code is OutputValidationIssueCode.NON_FINITE_VALUE
    assert report.errors[0].severity is OutputValidationSeverity.ERROR
    assert report.statistics["non_finite_pixel_count"] == 1


def test_reject_output_wrong_resolution() -> None:
    report = OutputValidator().validate(
        OutputValidationRequest(
            target_grid=_grid(resolution=(20.0, 20.0)),
            values=((100.0, 101.0), (102.0, 103.0)),
        )
    )

    assert not report.is_valid
    assert {issue.code for issue in report.errors} == {OutputValidationIssueCode.INVALID_RESOLUTION}


def test_warn_on_extreme_value_range() -> None:
    validator = OutputValidator(OutputValidationPolicy(max_value_range=100.0))

    report = validator.validate(
        OutputValidationRequest(
            target_grid=_grid(),
            values=((100.0, 101.0), (102.0, 500.0)),
        )
    )

    assert report.is_valid
    assert {issue.code for issue in report.warnings} == {
        OutputValidationIssueCode.EXTREME_VALUE_RANGE
    }
    assert report.warnings[0].severity is OutputValidationSeverity.WARNING


def test_output_validation_allows_non_finite_inside_mask() -> None:
    report = OutputValidator().validate(
        OutputValidationRequest(
            target_grid=_grid(),
            values=((100.0, math.nan), (102.0, 103.0)),
            invalid_mask=((False, True), (False, False)),
        )
    )

    assert report.is_valid
    assert report.statistics["valid_pixel_count"] == 3
    assert report.statistics["nodata_pixel_count"] == 1


def test_output_validation_report_distinguishes_errors_and_warnings() -> None:
    validator = OutputValidator(OutputValidationPolicy(max_value_range=100.0))

    report = validator.validate(
        OutputValidationRequest(
            target_grid=_grid(resolution=(20.0, 20.0)),
            values=((100.0, 101.0), (102.0, 500.0)),
        )
    )

    assert not report.is_valid
    assert report.errors[0].severity is OutputValidationSeverity.ERROR
    assert report.warnings[0].severity is OutputValidationSeverity.WARNING
    assert report.as_dict()["is_valid"] is False


def _grid(resolution: tuple[float, float] = (10.0, 10.0)) -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(resolution[0], 0.0, 500000.0, 0.0, -resolution[1], 7500000.0),
        width=2,
        height=2,
        resolution=resolution,
    )
