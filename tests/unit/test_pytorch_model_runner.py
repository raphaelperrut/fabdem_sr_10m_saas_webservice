"""Tests for the real PyTorch model runner boundary."""

from __future__ import annotations

from pathlib import Path

import pytest

from dtm_sr.application import ApplicationError, ApplicationErrorCode, ModelInput
from dtm_sr.application.model_contracts import EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
from dtm_sr.domain import GridSpec
from dtm_sr.ml import PyTorchModelRunner, PyTorchModelRunnerConfig

TARGET_GRID = GridSpec(
    crs="EPSG:31983",
    transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
    width=2,
    height=2,
    resolution=(10.0, 10.0),
)


def make_model_input(*, channel_count: int = 7) -> ModelInput:
    channel_order = EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER[:channel_count]
    return ModelInput(
        schema_version="1.0.0",
        model_id="deepdem-fabdem-s2-v0",
        model_version="0.1.0-experimental",
        target_grid=TARGET_GRID,
        values=tuple(
            ((float(index), float(index + 1)), (float(index + 2), float(index + 3)))
            for index in range(channel_count)
        ),
        channel_order=channel_order,
    )


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_missing_checkpoint_returns_model_not_found(tmp_path: Path) -> None:
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=tmp_path / "missing.ckpt",
            device="cpu",
        )
    )

    with pytest.raises(ApplicationError) as exc_info:
        runner.predict(make_model_input())

    assert_application_error(exc_info, ApplicationErrorCode.MODEL_NOT_FOUND)
    assert "checkpoint_path" in exc_info.value.as_dict()["details"]


def test_runner_rejects_invalid_shape(tmp_path: Path) -> None:
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=tmp_path / "missing.ckpt",
            device="cpu",
        )
    )

    with pytest.raises(ApplicationError) as exc_info:
        runner.predict(make_model_input(channel_count=6))

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT)
    assert exc_info.value.as_dict()["details"] == {
        "expected_channel_count": 7,
        "actual_channel_count": 6,
    }


def test_runner_can_inspect_missing_checkpoint_without_torch(tmp_path: Path) -> None:
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=tmp_path / "missing.ckpt",
            device="cpu",
        )
    )

    with pytest.raises(ApplicationError) as exc_info:
        runner.inspect_checkpoint()

    assert_application_error(exc_info, ApplicationErrorCode.MODEL_NOT_FOUND)
