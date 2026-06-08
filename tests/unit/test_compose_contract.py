"""Contract tests for Docker Compose reproducibility."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
MAKEFILE = ROOT / "Makefile"
ENV_EXAMPLE = ROOT / ".env.example"
WORKFLOW = ROOT / ".github" / "workflows" / "pull-request.yml"


def test_compose_smoke_healthcheck() -> None:
    compose = COMPOSE.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "api:" in compose
    assert "worker:" in compose
    assert "postgres:" in compose
    assert "redis:" in compose
    assert "minio:" in compose
    assert "healthcheck:" in compose
    assert "http://127.0.0.1:8000/api/v1/health" in compose
    assert "compose-smoke:" in makefile
    assert "docker compose -f docker-compose.yml config" in workflow


def test_worker_processes_fake_fixture_in_compose() -> None:
    compose = COMPOSE.read_text(encoding="utf-8")

    assert "SENTINEL_PROVIDER: fake" in compose
    assert 'ENABLE_REAL_SENTINEL_PROVIDER: "false"' in compose
    assert "target: worker" in compose
    assert "dtm-sr-worker:local" in compose
    assert "DATABASE_URL: postgresql://dtmsr:" in compose


def test_compose_uses_named_volumes_and_local_only_credentials() -> None:
    compose = COMPOSE.read_text(encoding="utf-8")
    env_example = ENV_EXAMPLE.read_text(encoding="utf-8")

    for volume in ("api-artifacts", "postgres-data", "redis-data", "minio-data"):
        assert f"{volume}:" in compose

    assert "POSTGRES_PASSWORD: dtmsr-local-password" in compose
    assert "MINIO_ROOT_PASSWORD: dtmsr-local-password" in compose
    assert "dtmsr-local-password" in env_example
    assert "for local development only" in env_example or "local" in env_example.lower()
