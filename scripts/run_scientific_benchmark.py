#!/usr/bin/env python3
"""Run a small deterministic scientific benchmark fixture or dry-run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dtm_sr.application.science import (
    BaselineConfig,
    BaselineMethod,
    DEMBaselineBuilder,
    HydrologyEvaluator,
    MetricsCalculator,
    MetricsExport,
)
from dtm_sr.domain import GridSpec


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run scientific benchmark fixture.")
    parser.add_argument("--config", default="fixture-small", help="Dataset/config identifier.")
    parser.add_argument(
        "--output-dir",
        default="benchmark-artifacts",
        help="Report output directory.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run the tiny deterministic fixture.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Reproducibility seed recorded in reports.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    source_grid = GridSpec(
        crs="EPSG:31983",
        transform=(30.0, 0.0, 0.0, 0.0, -30.0, 0.0),
        width=2,
        height=2,
        resolution=(30.0, 30.0),
    )
    target_grid = GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 0.0, 0.0, -10.0, 0.0),
        width=6,
        height=6,
        resolution=(10.0, 10.0),
    )
    baseline = DEMBaselineBuilder().run(
        source_values=((100.0, 110.0), (120.0, 130.0)),
        source_grid=source_grid,
        target_grid=target_grid,
        config=BaselineConfig(method=BaselineMethod.BILINEAR, seed=args.seed),
    )
    metrics = MetricsCalculator().compare(
        candidate=baseline.output,
        reference=baseline.output,
        grid=target_grid,
        metadata={"benchmark_config": args.config, "seed": args.seed},
    )
    hydrology = HydrologyEvaluator().evaluate(
        predicted_network=((0, 1, 0), (0, 1, 0), (0, 1, 0)),
        reference_network=((0, 1, 0), (0, 1, 0), (0, 1, 0)),
        geomorphic_domain="fixture",
        reference_uncertainty="synthetic fixture",
    )
    config = {
        "schema_version": "scientific-benchmark-config.v1",
        "benchmark_config": args.config,
        "dry_run": args.dry_run,
        "seed": args.seed,
        "versions": {
            "baseline_schema": "baseline.v1",
            "metrics_schema": metrics.schema_version,
            "hydrology_schema": hydrology.schema_version,
        },
    }
    (output_dir / "benchmark_config.json").write_text(
        json.dumps(config, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    (output_dir / "metrics.json").write_text(MetricsExport().to_json(metrics), encoding="utf-8")
    (output_dir / "metrics.csv").write_text(MetricsExport().to_csv(metrics), encoding="utf-8")
    (output_dir / "hydrology.json").write_text(
        json.dumps(hydrology.as_dict(), sort_keys=True, indent=2),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
