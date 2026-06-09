"""Tests for FastAPI app factory and dependency composition."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.validation import FabdemInputValidator, InputValidationPolicy
from dtm_sr.infrastructure.raster import RasterioRasterInspector
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app


def test_healthcheck_ok(tmp_path: Path) -> None:
    settings = AppSettings(
        app_env="test",
        job_repository_backend="memory",
        local_storage_root=tmp_path / "artifacts",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "DTM-SR SaaS Web Service",
        "environment": "test",
    }


def test_app_factory_uses_test_dependencies(tmp_path: Path) -> None:
    settings = AppSettings(
        app_env="test",
        api_prefix="/test-api",
        job_repository_backend="memory",
        local_storage_root=tmp_path / "artifacts",
    )
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "custom-artifacts")
    validator = FabdemInputValidator(
        RasterioRasterInspector(),
        InputValidationPolicy(max_area_square_units=123.0),
    )
    container = AppContainer(
        settings=settings,
        job_repository=repository,
        artifact_storage=storage,
        input_validator=validator,
    )

    app = create_app(container=container)
    client = TestClient(app)

    response = client.get("/test-api/health")

    assert response.status_code == 200
    assert app.state.container is container
    assert app.state.container.job_repository is repository
    assert app.state.container.artifact_storage is storage
    assert app.state.container.input_validator is validator


def test_app_factory_configures_local_cors_origins(tmp_path: Path) -> None:
    settings = AppSettings(
        app_env="test",
        job_repository_backend="memory",
        local_storage_root=tmp_path / "artifacts",
        cors_allowed_origins="http://127.0.0.1:4173,http://localhost:4173",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    response = client.options(
        "/api/v1/jobs",
        headers={
            "Origin": "http://127.0.0.1:4173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:4173"
    assert "Authorization" in response.headers["access-control-allow-headers"]
