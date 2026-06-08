"""Contract tests for CI security scanning configuration."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "pull-request.yml"
PYPROJECT = ROOT / "pyproject.toml"
GITLEAKS_CONFIG = ROOT / ".gitleaks.toml"
BANDIT_BASELINE = ROOT / "security" / "bandit-baseline.json"
SECURITY_POLICY = ROOT / "docs" / "security" / "SECURITY_SCAN_POLICY.md"
ACCEPTED_FINDINGS = ROOT / "docs" / "security" / "accepted-findings.md"


def test_pull_request_workflow_runs_security_scans() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "  security:" in workflow
    assert "Install Gitleaks" in workflow
    assert "gitleaks detect" in workflow
    assert "--config .gitleaks.toml" in workflow
    assert "--redact" in workflow
    assert "python -m pip freeze --exclude-editable" in workflow
    assert "python -m pip_audit -r .pip-audit-requirements.txt" in workflow
    assert "--strict" in workflow
    assert "--progress-spinner off" in workflow
    assert "python -m bandit -r src scripts" in workflow
    assert "--baseline security/bandit-baseline.json" in workflow


def test_security_tools_are_available_in_dev_extra() -> None:
    pyproject = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    dev_dependencies = pyproject["project"]["optional-dependencies"]["dev"]

    assert any(dependency.startswith("bandit") for dependency in dev_dependencies)
    assert any(dependency.startswith("pip-audit") for dependency in dev_dependencies)


def test_gitleaks_extends_default_rules() -> None:
    config = GITLEAKS_CONFIG.read_text(encoding="utf-8")

    assert "[extend]" in config
    assert "useDefault = true" in config
    assert "dev-token" in config


def test_bandit_baseline_has_documented_accepted_findings() -> None:
    baseline = json.loads(BANDIT_BASELINE.read_text(encoding="utf-8"))
    accepted_findings = ACCEPTED_FINDINGS.read_text(encoding="utf-8")
    result_ids = {result["test_id"] for result in baseline["results"]}

    assert result_ids == {"B310", "B614"}
    assert "Bandit B310" in accepted_findings
    assert "Bandit B614" in accepted_findings
    assert "Gatilho de reavaliação" in accepted_findings


def test_security_policy_documents_severity_and_fake_secret_validation() -> None:
    policy = SECURITY_POLICY.read_text(encoding="utf-8")

    assert "Critical" in policy
    assert "High" in policy
    assert "Medium" in policy
    assert "Gitleaks" in policy
    assert "pip-audit" in policy
    assert "Bandit" in policy
    assert "secret fake" in policy
    assert "não deve ser mergeada" in policy
