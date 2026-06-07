"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from dtm_sr import __version__
from dtm_sr.interfaces.api.dependencies import AppContainer, build_container
from dtm_sr.interfaces.api.routes import router as api_router
from dtm_sr.interfaces.api.settings import AppSettings


def create_app(
    *,
    settings: AppSettings | None = None,
    container: AppContainer | None = None,
) -> FastAPI:
    """Create a FastAPI app with injectable dependencies for tests."""
    resolved_container = container or build_container(settings)
    resolved_settings = resolved_container.settings
    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        debug=not resolved_settings.is_production,
    )
    app.state.container = resolved_container
    app.include_router(api_router, prefix=resolved_settings.api_prefix)
    return app
