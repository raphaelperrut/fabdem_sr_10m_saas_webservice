#!/usr/bin/env python3
"""Manual smoke utility for the real PyTorch checkpoint runner."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dtm_sr.application import ApplicationError, ModelInput
from dtm_sr.application.model_contracts import EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
from dtm_sr.domain import GridSpec
from dtm_sr.ml import (
    DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
    PyTorchModelRunner,
    PyTorchModelRunnerConfig,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Load the accepted DeepDEM checkpoint and run a CPU-safe inference smoke."
    )
    parser.add_argument(
        "--checkpoint",
        default=os.environ.get("MODEL_PATH", "models/deepdem_model.ckpt"),
    )
    parser.add_argument("--device", default="cpu")
    parser.add_argument(
        "--architecture",
        default=DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
        help=(
            "Architecture selector. Use deepdem-smp-unet-resnet34 for the Lightning "
            "state_dict checkpoint, or another value to exercise the legacy executable fallback."
        ),
    )
    parser.add_argument("--height", type=int, default=64)
    parser.add_argument("--width", type=int, default=64)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=Path(args.checkpoint),
            device=args.device,
            architecture=args.architecture,
        )
    )
    try:
        inspection = runner.inspect_checkpoint()
        output = runner.predict(_make_model_input(height=args.height, width=args.width))
    except ApplicationError as exc:
        print(json.dumps(exc.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1

    report = {
        "checkpoint": inspection.as_metadata(),
        "inference": {
            "model_output_shape": output.shape,
            "metadata": dict(output.metadata),
        },
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def _make_model_input(*, height: int, width: int) -> ModelInput:
    target_grid = GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
        width=width,
        height=height,
        resolution=(10.0, 10.0),
    )
    values = tuple(
        tuple(tuple(0.0 for _ in range(width)) for _ in range(height))
        for _ in EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
    )
    return ModelInput(
        schema_version="1.0.0",
        model_id="deepdem-fabdem-s2-v0",
        model_version="0.1.0-experimental",
        target_grid=target_grid,
        values=values,
        channel_order=EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
    )


if __name__ == "__main__":
    sys.exit(main())
