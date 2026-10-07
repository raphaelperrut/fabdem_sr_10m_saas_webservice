#!/usr/bin/env python3
"""Diagnose T=I+R using the production DEM preparation helper, never resample C/Q."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dtm_sr.infrastructure.raster.sr_decomposition_diagnostics import (
    diagnose_decomposition,  # noqa: E402
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("sr-path", "baseline-path", "source-dem-path", "output-dir"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--source-dem-vertical-scale", type=float, required=True)
    parser.add_argument("--block-size", type=int, default=512)
    parser.add_argument("--sample-size", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--decomposition-equality-tolerance", type=float, default=0.01)
    parser.add_argument("--ratio-epsilon", type=float, default=1e-12)
    parser.add_argument(
        "--base-zero-is-nodata",
        action="store_true",
        help="Explicit reconstruction assumption, not recovered historical metadata.",
    )
    parser.add_argument(
        "--require-exact-production-base",
        action="store_true",
        help="Fail safely if historical production equivalence cannot be proved.",
    )
    for key in ("bilinear-base", "effective-residual", "interpolation-component"):
        parser.add_argument(f"--write-{key}-raster", action="store_true")
    args = vars(parser.parse_args())
    try:
        report = diagnose_decomposition(**args)
    except (ValueError, OSError, FloatingPointError) as exc:
        parser.exit(2, f"Decomposition failed: {exc}\n")
    print(f"base_reconstruction.status={report['base_reconstruction']['status']}")
    print((args["output_dir"] / "decomposition_diagnosis.json").resolve())
    print((args["output_dir"] / "decomposition_diagnosis.md").resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
