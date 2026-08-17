"""Regression tests for memory-efficient final mosaic handling."""

import numpy as np

from dtm_sr.application.ports import ModelOutput
from dtm_sr.application.workers.real_pipeline_execution import failure_reason_from_exception
from dtm_sr.domain import GridSpec, ProcessingStep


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
