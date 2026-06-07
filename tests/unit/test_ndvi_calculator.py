"""Tests for robust NDVI calculation and mask propagation."""

from __future__ import annotations

import math

import pytest

from dtm_sr.application import ApplicationError, ApplicationErrorCode, NDVICalculator


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_ndvi_handles_zero_denominator() -> None:
    calculator = NDVICalculator()

    result = calculator.calculate(
        red=((0.0, 0.2),),
        nir=((0.0, 0.6),),
    )

    assert result.values[0][0] == 0.0
    assert math.isfinite(result.values[0][0])
    assert result.mask[0][0] is False
    assert result.values[0][1] == pytest.approx(0.5)
    assert result.statistics.valid_pixel_count == 2


def test_ndvi_masks_nodata() -> None:
    calculator = NDVICalculator()

    result = calculator.calculate(
        red=((0.2, 0.3), (0.1, 0.4)),
        nir=((0.6, 0.7), (0.5, 0.8)),
        red_nodata_mask=((False, True), (False, False)),
        nir_nodata_mask=((False, False), (True, False)),
        cloud_mask=((False, False), (False, True)),
    )

    assert result.mask == ((False, True), (True, True))
    assert result.values[0][1] == 0.0
    assert result.values[1][0] == 0.0
    assert result.values[1][1] == 0.0
    assert result.statistics.valid_pixel_count == 1
    assert result.statistics.masked_pixel_count == 3
    assert result.statistics.total_pixel_count == 4


def test_ndvi_output_range_is_reasonable() -> None:
    calculator = NDVICalculator()

    result = calculator.calculate(
        red=((0.0, 1.0, 0.2),),
        nir=((1.0, 0.0, 0.6),),
    )

    values = [value for row in result.values for value in row]
    assert all(-1.0 <= value <= 1.0 for value in values)
    assert result.statistics.min_value == pytest.approx(-1.0)
    assert result.statistics.max_value == pytest.approx(1.0)


def test_ndvi_masks_non_finite_inputs() -> None:
    calculator = NDVICalculator()

    result = calculator.calculate(
        red=((math.nan, 0.2),),
        nir=((0.6, math.inf),),
    )

    assert result.mask == ((True, True),)
    assert result.values == ((0.0, 0.0),)
    assert result.statistics.valid_pixel_count == 0
    assert result.statistics.min_value is None
    assert result.statistics.max_value is None
    assert result.statistics.mean_value is None


def test_ndvi_rejects_shape_mismatch() -> None:
    calculator = NDVICalculator()

    with pytest.raises(ApplicationError) as exc_info:
        calculator.calculate(
            red=((0.2, 0.3),),
            nir=((0.6,),),
        )

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_NDVI_INPUT)


def test_ndvi_rejects_invalid_epsilon() -> None:
    with pytest.raises(ApplicationError) as exc_info:
        NDVICalculator(epsilon=0.0)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_NDVI_INPUT)
