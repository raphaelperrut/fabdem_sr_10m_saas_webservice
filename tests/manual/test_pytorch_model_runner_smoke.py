"""Manual smoke marker for the real PyTorch checkpoint runner.

Run explicitly with:
    pytest tests/manual/test_pytorch_model_runner_smoke.py
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from dtm_sr.ml import PyTorchModelRunner, PyTorchModelRunnerConfig

pytestmark = [pytest.mark.slow, pytest.mark.manual]


def test_smoke_real_checkpoint_inspection() -> None:
    if os.environ.get("RUN_MANUAL_MODEL_SMOKE") != "1":
        pytest.skip("Set RUN_MANUAL_MODEL_SMOKE=1 to execute the real checkpoint smoke test")

    checkpoint_path = Path("models/deepdem_model.ckpt")
    if not checkpoint_path.exists():
        pytest.skip("Real checkpoint is not available in models/deepdem_model.ckpt")

    inspection = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(checkpoint_path=checkpoint_path)
    ).inspect_checkpoint()

    assert inspection.checkpoint_sha256
    assert inspection.checkpoint_size_bytes > 0
