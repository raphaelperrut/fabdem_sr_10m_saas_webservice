"""Contract tests for the manual scientific benchmark workflow."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "scientific-benchmark.yml"
SCRIPT = ROOT / "scripts" / "run_scientific_benchmark.py"


def test_scientific_benchmark_workflow_yaml_lint() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "workflow_dispatch:" in workflow
    assert "benchmark_config:" in workflow
    assert "dry_run:" in workflow
    assert "seed:" in workflow
    assert "scripts/run_scientific_benchmark.py" in workflow
    assert "upload-artifact" in workflow
    assert "pull_request" not in workflow


def test_scientific_benchmark_dry_run_with_small_fixture(tmp_path: Path) -> None:
    output_dir = tmp_path / "benchmark-artifacts"

    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--config",
            "fixture-small",
            "--output-dir",
            str(output_dir),
            "--dry-run",
            "--seed",
            "7",
        ],
        check=True,
        cwd=ROOT,
    )

    config = json.loads((output_dir / "benchmark_config.json").read_text(encoding="utf-8"))
    metrics = json.loads((output_dir / "metrics.json").read_text(encoding="utf-8"))

    assert config["seed"] == 7
    assert metrics["elevation"]["rmse"] == 0.0
    assert (output_dir / "metrics.csv").exists()
    assert (output_dir / "hydrology.json").exists()
