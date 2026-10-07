#!/usr/bin/env python3
"""Audit historical B and quantify bounded base uncertainty without inference."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dtm_sr.infrastructure.raster.sr_base_sensitivity_diagnostics import (  # noqa: E402
    EPSILONS,
    diagnose_base_sensitivity,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "sr-path",
        "baseline-path",
        "source-dem-path",
        "output-dir",
        "reference-diagnosis-path",
    ):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--source-dem-vertical-scale", type=float, required=True)
    parser.add_argument("--block-size", type=int, default=512)
    parser.add_argument("--sample-size", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tolerance", type=float, default=0.01)
    parser.add_argument("--epsilons", type=float, nargs="+", default=list(EPSILONS))
    parser.add_argument("--test-legacy-base", action="store_true")
    parser.add_argument("--search-root", type=Path, action="append")
    args = vars(parser.parse_args())
    args["epsilons"] = tuple(args["epsilons"])
    search_roots = args.pop("search_root")
    if search_roots is not None:
        args["search_roots"] = tuple(search_roots)

    def progress(completed: int, total: int) -> None:
        if completed % 128 == 0 or completed == total:
            print(f"Blocks {completed}/{total}", flush=True)

    try:
        report = diagnose_base_sensitivity(**args, progress=progress)
    except (ValueError, OSError, FloatingPointError) as exc:
        parser.exit(2, f"Base sensitivity failed: {exc}\n")
    print("provenance_status=" + report["historical_base_provenance"]["status"])
    for name in report["generated_products"]:
        print((args["output_dir"] / name).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
