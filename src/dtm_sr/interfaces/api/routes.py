"""FastAPI route declarations."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from dtm_sr.interfaces.api.dependencies import get_settings
from dtm_sr.interfaces.api.schemas import HealthResponse
from dtm_sr.interfaces.api.settings import AppSettings

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def healthcheck(settings: Annotated[AppSettings, Depends(get_settings)]) -> HealthResponse:
    """Return liveness information without provider, storage or model IO."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
    )
