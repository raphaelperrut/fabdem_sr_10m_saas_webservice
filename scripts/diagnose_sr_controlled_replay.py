#!/usr/bin/env python3
"""Capture real current DeepDEM stages in bounded ROIs without scientific changes."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dtm_sr.infrastructure.raster.sr_controlled_replay_diagnostics import (  # noqa: E402
    diagnose_controlled_replay,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "source-dem-path",
        "historical-sr-path",
        "baseline-path",
        "checkpoint-path",
        "output-dir",
    ):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--source-dem-vertical-scale", type=float, required=True)
    parser.add_argument("--temporal-start", required=True)
    parser.add_argument("--temporal-end", required=True)
    parser.add_argument("--stac-api-url", required=True)
    parser.add_argument("--stac-collection-id", default="sentinel-2-l2a")
    parser.add_argument("--max-cloud-cover", type=float, default=30)
    parser.add_argument("--device", choices=("cpu",), default="cpu")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--roi-pixels", type=int, choices=(256, 512), default=256)
    parser.add_argument(
        "--terrain-reference-path",
        type=Path,
        default=Path("outputs/diagnostics/S01-I04-fathom/decomposition_diagnosis.json"),
    )
    parser.add_argument("--only-rois", nargs="+")
    parser.add_argument(
        "--finalize-captured-run",
        action="store_true",
        help="Validate saved successful stages and issue missing reports without another forward",
    )
    args = vars(parser.parse_args())
    if args["only_rois"] is not None:
        args["only_rois"] = tuple(args["only_rois"])
    try:
        report = diagnose_controlled_replay(**args, progress=lambda value: print(value, flush=True))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"Controlled replay failed: {error}\n")
    print("status=" + report["status"])
    print((args["output_dir"] / "controlled_replay.md").resolve())
    return 0 if report["status"] == "succeeded" else 2


if __name__ == "__main__":
    raise SystemExit(main())
