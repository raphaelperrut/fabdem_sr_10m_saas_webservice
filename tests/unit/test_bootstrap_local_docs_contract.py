"""Contract tests for local bootstrap documentation and smoke scripts."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = ROOT / "scripts" / "bootstrap_local.sh"
DOC_SMOKE = ROOT / "scripts" / "doc_commands_smoke.py"
README = ROOT / "README.md"
DOCKER_DOC = ROOT / "docs" / "09_DOCKER_REPRODUTIBILIDADE.md"


def test_doc_commands_smoke_script_is_versioned_and_passes() -> None:
    result = subprocess.run(
        [sys.executable, str(DOC_SMOKE)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Documented bootstrap commands are present." in result.stdout


def test_bootstrap_local_script_documents_fake_provider_and_model() -> None:
    text = BOOTSTRAP.read_text(encoding="utf-8")
    docker_doc = DOCKER_DOC.read_text(encoding="utf-8")

    assert "docker compose up --build" in text
    assert "models/deepdem_model.ckpt" in text
    assert "fake provider" in docker_doc
    assert "fake model" in docker_doc


def test_readme_contains_copyable_docker_commands() -> None:
    readme = README.read_text(encoding="utf-8")

    assert "make compose-config" in readme
    assert "docker compose up --build" in readme
    assert "make compose-smoke" in readme
    assert "bash scripts/bootstrap_local.sh --check" in readme
