"""Contract tests for Docker image definitions and CI build gates."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
WORKFLOW = ROOT / ".github" / "workflows" / "pull-request.yml"
MAKEFILE = ROOT / "Makefile"
WORKER_ENTRYPOINT = ROOT / "src" / "dtm_sr" / "interfaces" / "worker" / "__main__.py"


def test_docker_build_api() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")

    assert "FROM runtime AS api" in dockerfile
    assert 'CMD ["python", "-m", "uvicorn"' in dockerfile
    assert "dtm_sr.interfaces.api.app:create_app" in dockerfile
    assert "docker build --target api -t dtm-sr-api:ci ." in workflow
    assert "docker-build-api:" in makefile


def test_docker_build_worker() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")

    assert "FROM runtime AS worker" in dockerfile
    assert 'CMD ["python", "-m", "dtm_sr.interfaces.worker"]' in dockerfile
    assert "docker build --target worker -t dtm-sr-worker:ci ." in workflow
    assert "docker-build-worker:" in makefile
    assert WORKER_ENTRYPOINT.exists()


def test_container_healthcheck_api() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")

    assert "HEALTHCHECK" in dockerfile
    assert "http://127.0.0.1:8000/api/v1/health" in dockerfile
    assert "Container healthcheck API" in workflow
    assert "curl -fsS http://127.0.0.1:8000/api/v1/health" in workflow
    assert "docker-healthcheck-api:" in makefile


def test_docker_runtime_uses_non_root_user() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "useradd --system --uid 10001" in dockerfile
    assert "USER dtmsr" in dockerfile
    assert "Assert containers do not run as root" in workflow
    assert "id dtm-sr-api:ci -u" in workflow
    assert "id dtm-sr-worker:ci -u" in workflow


def test_docker_context_excludes_large_and_sensitive_files() -> None:
    dockerignore = DOCKERIGNORE.read_text(encoding="utf-8")

    assert ".env" in dockerignore
    assert "models/*.ckpt" in dockerignore
    assert "frontend/node_modules" in dockerignore
    assert ".git" in dockerignore
