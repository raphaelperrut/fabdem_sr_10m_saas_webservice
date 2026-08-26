"""Regression tests for memory-efficient final mosaic handling."""

from importlib import import_module
from importlib.util import find_spec
from typing import Any

import pytest

from dtm_sr.application.ports import ModelOutput
from dtm_sr.application.processing.stack_builder import InputStack, StackChannel
from dtm_sr.application.workers.real_pipeline_execution import (
    failure_reason_from_exception,
    finalize_residual_model_output,
)
from dtm_sr.domain import GridSpec, ProcessingStep

if find_spec("numpy") is None:
    pytest.skip("numpy is required for this regression test", allow_module_level=True)

np: Any = import_module("numpy")


def test_validated_numpy_model_output_is_not_expanded_to_python_floats() -> None:
    values = np.zeros((2, 3), dtype="float32")
    values.setflags(write=False)
    output = ModelOutput(
        model_id="model",
        model_version="1",
        target_grid=GridSpec(
            width=3,
            height=2,
            crs="EPSG:4326",
            transform=(1.0, 0.0, 0.0, 0.0, -1.0, 2.0),
            resolution=(1.0, 1.0),
        ),
        values=values,
        values_already_validated=True,
    )

    assert output.values is values


def test_memory_error_produces_a_non_empty_retryable_failure() -> None:
    failure = failure_reason_from_exception(MemoryError(), ProcessingStep.EXPORTING_ARTIFACTS)

    assert failure.code == "REAL_PIPELINE_FAILED"
    assert failure.message == "MemoryError"
    assert failure.retryable is True
    assert failure.details["exception_type"] == "MemoryError"


def test_residual_output_is_rounded_masked_and_rejects_extreme_correction() -> None:
    grid = GridSpec(
        width=3,
        height=1,
        crs="EPSG:4326",
        transform=(1.0, 0.0, 0.0, 0.0, -1.0, 1.0),
        resolution=(1.0, 1.0),
    )
    stack = InputStack(
        schema_version="1",
        model_id="model",
        model_version="1",
        target_grid=grid,
        channels=(StackChannel(1, "dem_base", "float32", ((100.0, 200.0, 300.0),)),),
        invalid_mask=((False, False, True),),
    )
    raw = ModelOutput(
        model_id="model",
        model_version="1",
        target_grid=grid,
        values=((0.126, 500.0, 1.0),),
        metadata={"output_semantics": "residual_dem_meters"},
    )

    output = finalize_residual_model_output(stack=stack, raw_output=raw)

    assert output.values == ((100.13, 200.0, -9999.0),)
    assert output.metadata["postprocessing"]["rejected_residual_pixel_count"] == 1
    assert output.metadata["postprocessing"]["nodata_pixel_count"] == 1
