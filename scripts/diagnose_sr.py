#!/usr/bin/env python3
"""Compare SR with a user-supplied external interpolation; never resample."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow the requested invocation from an uninstalled repository checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dtm_sr.infrastructure.raster.sr_diagnostics import (  # noqa: E402
    compare_surfaces,
    write_reports,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sr-path", type=Path, required=True)
    parser.add_argument("--baseline-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--block-size", type=int, default=512)
    parser.add_argument("--sample-size", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    try:
        report = compare_surfaces(
            args.sr_path,
            args.baseline_path,
            block_size=args.block_size,
            sample_size=args.sample_size,
            seed=args.seed,
        )
        paths = write_reports(report, args.output_dir)
    except (ValueError, OSError, FloatingPointError) as exc:
        parser.exit(2, f"Diagnosis failed: {exc}\n")
    print("\n".join(str(path.resolve()) for path in paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
