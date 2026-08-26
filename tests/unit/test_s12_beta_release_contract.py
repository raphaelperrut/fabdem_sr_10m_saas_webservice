"""Release documentation and beta go/no-go contract tests."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_documentation_smoke_commands() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/doc_commands_smoke.py"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Documented bootstrap commands are present." in result.stdout


def test_link_check_docs() -> None:
    index = read("docs/INDEX.md")
    makefile = read("Makefile")

    assert "scripts/check_markdown_links.py" in makefile
    assert "operations/INSTALLATION_LOCAL.md" in index
    assert "operations/API_UI_USER_GUIDE.md" in index
    assert "release/BETA_GO_NO_GO.md" in index


def test_release_check_claims_have_evidence() -> None:
    readme = read("README.md")
    model_card = read("docs/model_cards/deepdem-fabdem-s2-v0.md")
    benchmark = read("docs/science/SCIENTIFIC_BENCHMARK.md")
    domain_limits = read("docs/science/DOMAIN_LIMITATIONS.md")

    combined_claim_surface = "\n".join([readme, model_card, benchmark, domain_limits]).lower()

    assert "mdt-sr 10 m derivado" in combined_claim_surface
    assert "experimental" in combined_claim_surface
    assert "bilinear" in benchmark
    assert "bicubic" in benchmark
    assert "métrica" in combined_claim_surface or "metric" in combined_claim_surface
    assert "é um mdt verdadeiro de 10 m" not in readme.lower()
    assert "não é lidar" in readme.lower() or "equivalência a lidar" in combined_claim_surface
    assert "não é mdt oficial" in readme.lower()


def test_docs_include_dataset_sources() -> None:
    data_card = read("docs/data/DATA_CARD.md")
    license_doc = read("docs/15_LICENCAS_DADOS_E_COMPLIANCE.md")

    for snippet in ["FABDEM", "Sentinel-2", "Fixtures", "license_name", "source_url"]:
        assert snippet in data_card
    assert "Copernicus" in license_doc
    assert "checkpoint" in data_card.lower()


def test_release_check_requires_changelog_entry() -> None:
    changelog = read("CHANGELOG.md")
    contributing = read("CONTRIBUTING.md")
    template = read(".github/pull_request_template.md")
    release_policy = read("docs/release/RELEASE_POLICY.md")

    assert "## Unreleased" in changelog
    assert "### Breaking changes" in changelog
    assert "CHANGELOG.md atualizado" in template
    assert "No changelog needed" in template
    assert "Toda mudança de comportamento" in contributing
    assert "Breaking changes" in release_policy


def test_full_e2e_fake_pipeline() -> None:
    fake_worker_tests = read("tests/unit/test_fake_pipeline_worker_e2e.py")
    beta_decision = read("docs/release/BETA_GO_NO_GO.md")
    api_ui_guide = read("docs/operations/API_UI_USER_GUIDE.md")

    assert "e2e_fake_pipeline_succeeds" in fake_worker_tests
    assert "full_e2e_fake_pipeline" in beta_decision
    assert "qa_report.json" in api_ui_guide
    assert "<nome_do_arquivo_de_entrada>_sr_10m.tif" in api_ui_guide


def test_docker_compose_smoke() -> None:
    makefile = read("Makefile")
    compose_doc = read("docs/09_DOCKER_REPRODUTIBILIDADE.md")
    install_guide = read("docs/operations/INSTALLATION_LOCAL.md")
    beta_decision = read("docs/release/BETA_GO_NO_GO.md")

    assert "compose-smoke" in makefile
    assert "docker compose up --build" in compose_doc
    assert "make compose-smoke" in install_guide
    assert "docker_compose_smoke" in beta_decision


def test_security_scan_green_or_justified() -> None:
    security_policy = read("docs/security/SECURITY_SCAN_POLICY.md")
    accepted_findings = read("docs/security/accepted-findings.md")
    beta_decision = read("docs/release/BETA_GO_NO_GO.md")
    workflow = read(".github/workflows/pull-request.yml")

    assert "gitleaks detect" in workflow
    assert "pip_audit" in workflow
    assert "bandit" in workflow
    assert "severity" in security_policy.lower() or "severidade" in security_policy.lower()
    assert "accepted" in accepted_findings.lower() or "aceitos" in accepted_findings.lower()
    assert "security_scan_green_or_justified" in beta_decision


def test_release_governance_script() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/release_check.py"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release governance checks passed." in result.stdout
