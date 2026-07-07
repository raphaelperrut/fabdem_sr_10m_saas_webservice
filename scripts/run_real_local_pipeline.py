#!/usr/bin/env python3
"""Run the real local DTM-SR pipeline without API, worker or UI."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dtm_sr.application.processing import (
    DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
    DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
)
from dtm_sr.interfaces.local_pipeline import (
    RealLocalPipelineConfig,
    RealLocalPipelineError,
    run_real_local_pipeline,
)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for a local real-pipeline execution."""
    parser = argparse.ArgumentParser(
        description=(
            "Validate and run the local real DTM-SR pipeline. Use --dry-run in CI "
            "or before spending network/model resources."
        )
    )
    parser.add_argument("--fabdem-path", required=True, help="Input FABDEM GeoTIFF path.")
    parser.add_argument(
        "--reference-dem-path",
        default=os.environ.get("REFERENCE_DEM_PATH"),
        help=(
            "Optional independent reference DEM/MDT GeoTIFF for QA benchmark against SR, "
            "bilinear and bicubic outputs."
        ),
    )
    parser.add_argument(
        "--checkpoint",
        default=os.environ.get("MODEL_CHECKPOINT_PATH") or os.environ.get("MODEL_PATH"),
        required=(os.environ.get("MODEL_CHECKPOINT_PATH") or os.environ.get("MODEL_PATH")) is None,
        help="DeepDEM checkpoint path. Defaults to MODEL_CHECKPOINT_PATH or MODEL_PATH.",
    )
    parser.add_argument("--output-dir", required=True, help="Directory for run_config and outputs.")
    parser.add_argument(
        "--device",
        default=os.environ.get("MODEL_DEVICE", "cpu"),
        help="Model device, for example cpu or cuda.",
    )
    parser.add_argument(
        "--temporal-start",
        required=True,
        help="Sentinel window start date YYYY-MM-DD.",
    )
    parser.add_argument(
        "--temporal-end",
        required=True,
        help="Sentinel window end date YYYY-MM-DD.",
    )
    parser.add_argument(
        "--max-cloud-cover",
        type=float,
        required=True,
        help="Maximum Sentinel-2 cloud cover percentage, from 0 to 100.",
    )
    parser.add_argument(
        "--stac-api-url",
        default=os.environ.get("STAC_API_URL", ""),
        help="STAC API base URL. Defaults to STAC_API_URL.",
    )
    parser.add_argument(
        "--stac-collection-id",
        default=os.environ.get("STAC_COLLECTION_ID", "sentinel-2-l2a"),
        help="STAC collection id. Defaults to STAC_COLLECTION_ID or sentinel-2-l2a.",
    )
    parser.add_argument(
        "--bbox",
        default=None,
        help="Optional WGS84 bbox as min_lon,min_lat,max_lon,max_lat.",
    )
    parser.add_argument(
        "--export-input-stack",
        action="store_true",
        help="Persist input_stack_10m.tif during full execution. Off by default to save disk.",
    )
    parser.add_argument(
        "--tile-size",
        type=int,
        default=int(os.environ.get("REAL_PIPELINE_TILE_SIZE", "128")),
        help=(
            "Tiled inference core tile size in pixels. Defaults to REAL_PIPELINE_TILE_SIZE or 128."
        ),
    )
    parser.add_argument(
        "--tile-overlap",
        type=int,
        default=int(os.environ.get("REAL_PIPELINE_TILE_OVERLAP", "16")),
        help="Tiled inference overlap in pixels. Defaults to REAL_PIPELINE_TILE_OVERLAP or 16.",
    )
    parser.add_argument(
        "--max-output-pixels",
        type=int,
        default=int(os.environ.get("REAL_PIPELINE_MAX_OUTPUT_PIXELS", "25000000")),
        help="Safety limit for estimated output pixels. Defaults to 25,000,000.",
    )
    parser.add_argument(
        "--chunk-size-arc-minutes",
        type=float,
        default=float(
            os.environ.get(
                "REAL_PIPELINE_CHUNK_SIZE_ARC_MINUTES",
                str(DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES),
            )
        ),
        help="Maximum WGS84 spatial chunk size. Defaults to 10 arc-minutes.",
    )
    parser.add_argument(
        "--chunk-overlap-arc-seconds",
        type=float,
        default=float(
            os.environ.get(
                "REAL_PIPELINE_CHUNK_OVERLAP_ARC_SECONDS",
                str(DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS),
            )
        ),
        help="Extra WGS84 overlap around each spatial chunk. Defaults to 45 arc-seconds.",
    )
    parser.add_argument(
        "--allow-large-run",
        action="store_true",
        help="Disable the output-pixel safety limit for an explicit full-tile run.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate config and write run_config.json without network calls or model inference.",
    )
    return parser.parse_args()


def main() -> int:
    """Run the CLI and return a process exit code."""
    args = parse_args()
    try:
        config = RealLocalPipelineConfig.from_values(
            fabdem_path=Path(args.fabdem_path),
            checkpoint_path=Path(args.checkpoint),
            reference_dem_path=(Path(args.reference_dem_path) if args.reference_dem_path else None),
            output_dir=Path(args.output_dir),
            device=str(args.device),
            temporal_start=str(args.temporal_start),
            temporal_end=str(args.temporal_end),
            max_cloud_cover_percent=float(args.max_cloud_cover),
            stac_api_url=str(args.stac_api_url),
            stac_collection_id=str(args.stac_collection_id),
            bbox=args.bbox,
            export_input_stack=bool(args.export_input_stack),
            dry_run=bool(args.dry_run),
            tile_size=int(args.tile_size),
            tile_overlap=int(args.tile_overlap),
            max_output_pixels=(None if args.allow_large_run else int(args.max_output_pixels)),
            chunk_size_arc_minutes=float(args.chunk_size_arc_minutes),
            chunk_overlap_arc_seconds=float(args.chunk_overlap_arc_seconds),
        )
        result = run_real_local_pipeline(config)
    except RealLocalPipelineError as exc:
        print(json.dumps(exc.as_dict(), indent=2, sort_keys=True), file=sys.stderr)
        return 2

    print(json.dumps(result.as_dict(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
