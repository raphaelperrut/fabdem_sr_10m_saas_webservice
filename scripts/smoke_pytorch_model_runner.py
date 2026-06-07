#!/usr/bin/env python3
"""Manual smoke utility for the real PyTorch checkpoint runner."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dtm_sr.application import ApplicationError
from dtm_sr.ml import PyTorchModelRunner, PyTorchModelRunnerConfig


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect a real PyTorch checkpoint for DTM-SR.")
    parser.add_argument("--checkpoint", default="models/deepdem_model.ckpt")
    parser.add_argument("--device", default="cpu")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=Path(args.checkpoint),
            device=args.device,
        )
    )
    try:
        inspection = runner.inspect_checkpoint()
    except ApplicationError as exc:
        print(json.dumps(exc.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 1

    print(json.dumps(inspection.as_metadata(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
