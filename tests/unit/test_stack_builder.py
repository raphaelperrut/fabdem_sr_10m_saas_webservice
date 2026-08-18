"""Tests for the 7-channel model input stack builder."""

from __future__ import annotations

import math

import pytest

from dtm_sr.application import (
    AlignedBandData,
    ApplicationError,
    ApplicationErrorCode,
    NDVIResult,
    NDVIStatistics,
    StackBuilder,
    StackBuilderRequest,
)
from dtm_sr.application.ports import BandAsset
from dtm_sr.domain import GridSpec, RasterSpec

VALID_CRS = "EPSG:31983"
TARGET_GRID = GridSpec(
    crs=VALID_CRS,
    transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
    width=2,
    height=2,
    resolution=(10.0, 10.0),
)
RASTER_SPEC = RasterSpec(
    crs=VALID_CRS,
    transform=(30.0, 0.0, 500_000.0, 0.0, -30.0, 7_500_000.0),
    width=1,
    height=1,
    resolution=(30.0, 30.0),
    bounds=(500_000.0, 7_499_980.0, 500_020.0, 7_500_000.0),
)


def make_band(
    band_id: str,
    values: list[list[float]],
    invalid_mask: tuple[tuple[bool, ...], ...] | None = None,
) -> AlignedBandData:
    return AlignedBandData(
        asset=BandAsset(
            band_id=band_id,
            uri=f"memory://{band_id}",
            resolution_m=10.0,
            scale_factor=0.0001,
        ),
        values=values,
        invalid_mask=invalid_mask,
    )


def make_ndvi(mask: tuple[tuple[bool, ...], ...] | None = None) -> NDVIResult:
    return NDVIResult(
        values=((0.2, 0.3), (-0.1, 0.8)),
        mask=mask or ((False, False), (False, False)),
        statistics=NDVIStatistics(
            min_value=-0.1,
            max_value=0.8,
            mean_value=0.3,
            valid_pixel_count=4,
            masked_pixel_count=0,
            total_pixel_count=4,
        ),
    )


def make_request(
    *,
    dem_base: list[list[float]] | None = None,
    dem_invalid_mask: tuple[tuple[bool, ...], ...] | None = None,
    ndvi_mask: tuple[tuple[bool, ...], ...] | None = None,
) -> StackBuilderRequest:
    return StackBuilderRequest(
        raster_spec=RASTER_SPEC,
        target_grid=TARGET_GRID,
        dem_base=dem_base or [[100.0, 101.0], [102.0, 103.0]],
        dem_invalid_mask=dem_invalid_mask,
        red=make_band("B04", [[1000.0, 2000.0], [3000.0, 4000.0]]),
        green=make_band("B03", [[1100.0, 2100.0], [3100.0, 4100.0]]),
        blue=make_band("B02", [[1200.0, 2200.0], [3200.0, 4200.0]]),
        nir=make_band("B08", [[1300.0, 2300.0], [3300.0, 4300.0]]),
        ndvi=make_ndvi(ndvi_mask),
    )


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_stack_has_7_channels() -> None:
    stack = StackBuilder().build(make_request())

    assert stack.shape == (7, 2, 2)
    assert stack.channel_order == (
        "dem_base",
        "red",
        "green",
        "blue",
        "nir",
        "ndvi",
        "nodata_mask",
    )
    assert stack.values[1] == ((0.1, 0.2), (0.3, 0.4))
    assert stack.values[6] == ((1.0, 1.0), (1.0, 1.0))


def test_sentinel_invalid_pixel_does_not_mark_dem_nodata_channel() -> None:
    request = make_request()
    request = StackBuilderRequest(
        raster_spec=request.raster_spec,
        target_grid=request.target_grid,
        dem_base=request.dem_base,
        dem_invalid_mask=request.dem_invalid_mask,
        red=make_band(
            "B04",
            [[1000.0, 2000.0], [3000.0, 4000.0]],
            ((True, False), (False, False)),
        ),
        green=request.green,
        blue=request.blue,
        nir=request.nir,
        ndvi=request.ndvi,
    )

    stack = StackBuilder().build(request)

    assert stack.values[1][0][0] == 0.0
    assert stack.values[6][0][0] == 1.0
    assert stack.invalid_mask[0][0] is False


def test_stack_rejects_nan_outside_mask() -> None:
    request = make_request(dem_base=[[math.nan, 101.0], [102.0, 103.0]])

    with pytest.raises(ApplicationError) as exc_info:
        StackBuilder().build(request)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_INPUT_STACK)
    assert exc_info.value.as_dict()["details"]["channel"] == "dem_base"


def test_stack_allows_nan_inside_mask_and_sets_invalid_channel() -> None:
    request = make_request(
        dem_base=[[math.nan, 101.0], [102.0, 103.0]],
        dem_invalid_mask=((True, False), (False, False)),
    )

    stack = StackBuilder().build(request)

    assert stack.values[0][0][0] == 0.0
    assert stack.values[6][0][0] == 0.0
    assert stack.invalid_mask[0][0] is True


def test_stack_builder_does_not_mutate_inputs() -> None:
    dem = [[100.0, 101.0], [102.0, 103.0]]
    request = make_request(dem_base=dem)

    stack = StackBuilder().build(request)
    dem[0][0] = 999.0

    assert stack.values[0][0][0] == 100.0


def test_stack_rejects_wrong_band_asset_for_channel() -> None:
    request = StackBuilderRequest(
        raster_spec=RASTER_SPEC,
        target_grid=TARGET_GRID,
        dem_base=[[100.0, 101.0], [102.0, 103.0]],
        red=make_band("B08", [[1000.0, 2000.0], [3000.0, 4000.0]]),
        green=make_band("B03", [[1100.0, 2100.0], [3100.0, 4100.0]]),
        blue=make_band("B02", [[1200.0, 2200.0], [3200.0, 4200.0]]),
        nir=make_band("B08", [[1300.0, 2300.0], [3300.0, 4300.0]]),
        ndvi=make_ndvi(),
    )

    with pytest.raises(ApplicationError) as exc_info:
        StackBuilder().build(request)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_INPUT_STACK)
    assert exc_info.value.as_dict()["details"]["channel"] == "red"
