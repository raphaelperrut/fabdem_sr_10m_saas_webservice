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
    parser.add_argument("--extreme-count", type=int, default=100)
    parser.add_argument("--extreme-neighborhood-radius", type=int, default=5)
    parser.add_argument(
        "--extreme-threshold",
        type=float,
        default=50.0,
        help="Absolute delta threshold in meters for local clustering (default 50).",
    )
    parser.add_argument("--write-delta-raster", action="store_true")
    parser.add_argument("--write-outlier-mask", action="store_true")
    parser.add_argument(
        "--geomorphic-diagnostics",
        action="store_true",
        help="Run S01-I03c without recreating the S01-I03b products.",
    )
    parser.add_argument("--source-dem-path", type=Path)
    parser.add_argument("--source-dem-vertical-scale", type=float, default=1.0)
    parser.add_argument("--source-near-zero-tolerance", type=float, default=0.1)
    parser.add_argument("--pipeline-metadata-path", type=Path)
    parser.add_argument("--reference-drainage-path", type=Path)
    parser.add_argument("--write-terrain-classes", action="store_true")
    parser.add_argument("--write-seam-classes", action="store_true")
    parser.add_argument("--terrain-local-radius-m", type=float, default=90.0)
    parser.add_argument("--terrain-intermediate-radius-m", type=float, default=300.0)
    args = parser.parse_args()
    try:
        if (
            args.geomorphic_diagnostics
            or args.source_dem_path
            or args.pipeline_metadata_path
            or args.reference_drainage_path
            or args.write_terrain_classes
            or args.write_seam_classes
        ):
            if args.write_delta_raster or args.write_outlier_mask:
                parser.error(
                    "Geomorphic mode does not recreate delta/outlier rasters; use existing "
                    "products."
                )
            from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import (
                diagnose_geomorphology,
            )

            diagnose_geomorphology(
                args.sr_path,
                args.baseline_path,
                args.output_dir,
                source_dem_path=args.source_dem_path,
                source_dem_vertical_scale=args.source_dem_vertical_scale,
                source_near_zero_tolerance=args.source_near_zero_tolerance,
                pipeline_metadata_path=args.pipeline_metadata_path,
                reference_drainage_path=args.reference_drainage_path,
                block_size=args.block_size,
                sample_size=args.sample_size,
                seed=args.seed,
                write_terrain_classes=args.write_terrain_classes,
                write_seam_classes=args.write_seam_classes,
                terrain_radii_m=(args.terrain_local_radius_m, args.terrain_intermediate_radius_m),
            )
            print((args.output_dir / "geomorphic_diagnosis.json").resolve())
            print((args.output_dir / "geomorphic_diagnosis.md").resolve())
            return 0
        report = compare_surfaces(
            args.sr_path,
            args.baseline_path,
            block_size=args.block_size,
            sample_size=args.sample_size,
            seed=args.seed,
            extreme_count=args.extreme_count,
            extreme_neighborhood_radius=args.extreme_neighborhood_radius,
            extreme_threshold=args.extreme_threshold,
            output_dir=args.output_dir,
            write_delta_raster=args.write_delta_raster,
            write_outlier_mask=args.write_outlier_mask,
        )
        paths = write_reports(report, args.output_dir)
    except (ValueError, OSError, FloatingPointError) as exc:
        parser.exit(2, f"Diagnosis failed: {exc}\n")
    print("\n".join(str(path.resolve()) for path in paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
