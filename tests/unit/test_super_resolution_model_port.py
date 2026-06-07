"""Tests for super-resolution model port and deterministic fake model."""

from __future__ import annotations

import pytest

from dtm_sr.application import (
    AlignedBandData,
    ApplicationError,
    ApplicationErrorCode,
    InputStack,
    ModelInput,
    NDVIResult,
    NDVIStatistics,
    RunSuperResolution,
    RunSuperResolutionCommand,
    StackBuilder,
    StackBuilderRequest,
)
from dtm_sr.application.ports import BandAsset
from dtm_sr.domain import GridSpec, RasterSpec
from dtm_sr.ml import FakeSuperResolutionModel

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


def make_band(band_id: str, values: list[list[float]]) -> AlignedBandData:
    return AlignedBandData(
        asset=BandAsset(
            band_id=band_id,
            uri=f"memory://{band_id}",
            resolution_m=10.0,
            scale_factor=0.0001,
        ),
        values=values,
    )


def make_stack() -> InputStack:
    request = StackBuilderRequest(
        raster_spec=RASTER_SPEC,
        target_grid=TARGET_GRID,
        dem_base=[[100.0, 101.0], [102.0, 103.0]],
        red=make_band("B04", [[1000.0, 2000.0], [3000.0, 4000.0]]),
        green=make_band("B03", [[1100.0, 2100.0], [3100.0, 4100.0]]),
        blue=make_band("B02", [[1200.0, 2200.0], [3200.0, 4200.0]]),
        nir=make_band("B08", [[1300.0, 2300.0], [3300.0, 4300.0]]),
        ndvi=NDVIResult(
            values=((0.2, 0.3), (-0.1, 0.8)),
            mask=((False, False), (False, False)),
            statistics=NDVIStatistics(
                min_value=-0.1,
                max_value=0.8,
                mean_value=0.3,
                valid_pixel_count=4,
                masked_pixel_count=0,
                total_pixel_count=4,
            ),
        ),
    )
    return StackBuilder().build(request)


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_fake_model_output_shape_matches_input() -> None:
    stack = make_stack()
    model_input = ModelInput.from_stack(stack)

    output = FakeSuperResolutionModel().predict(model_input)

    assert output.shape == (TARGET_GRID.height, TARGET_GRID.width)
    assert output.target_grid == TARGET_GRID
    assert output.values == stack.values[0]
    assert output.metadata["runner"] == "fake"


def test_model_rejects_wrong_channel_count() -> None:
    stack = make_stack()
    model_input = ModelInput(
        schema_version=stack.schema_version,
        model_id=stack.model_id,
        model_version=stack.model_version,
        target_grid=stack.target_grid,
        values=stack.values[:6],
        channel_order=stack.channel_order[:6],
    )

    with pytest.raises(ApplicationError) as exc_info:
        FakeSuperResolutionModel().predict(model_input)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT)
    assert exc_info.value.as_dict()["details"] == {
        "expected_channel_count": 7,
        "actual_channel_count": 6,
    }


def test_run_super_resolution_use_case_uses_model_port() -> None:
    stack = make_stack()

    output = RunSuperResolution(FakeSuperResolutionModel()).execute(
        RunSuperResolutionCommand(stack=stack)
    )

    assert output.shape == (2, 2)
    assert output.values == stack.values[0]


def test_fake_model_rejects_wrong_channel_order() -> None:
    stack = make_stack()
    model_input = ModelInput(
        schema_version=stack.schema_version,
        model_id=stack.model_id,
        model_version=stack.model_version,
        target_grid=stack.target_grid,
        values=stack.values,
        channel_order=tuple(reversed(stack.channel_order)),
    )

    with pytest.raises(ApplicationError) as exc_info:
        FakeSuperResolutionModel().predict(model_input)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT)
    assert "expected_channel_order" in exc_info.value.as_dict()["details"]


def test_fake_model_has_no_torch_dependency() -> None:
    import dtm_sr.ml.fake_super_resolution_model as fake_model_module

    module_names = set(fake_model_module.__dict__)

    assert "torch" not in module_names
    assert "rasterio" not in module_names
