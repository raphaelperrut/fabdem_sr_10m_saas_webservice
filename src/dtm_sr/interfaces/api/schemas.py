"""HTTP DTOs for the FastAPI interface."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    """Healthcheck response that does not touch external providers."""

    model_config = ConfigDict(frozen=True)

    status: str
    service: str
    environment: str
