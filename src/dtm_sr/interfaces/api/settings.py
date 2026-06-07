"""Runtime settings for the HTTP interface composition root."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Application settings loaded at the interface boundary.

    Settings live outside the domain so secrets and environment-specific values
    never leak into domain objects or invariants.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "DTM-SR SaaS Web Service"
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    api_prefix: str = "/api/v1"
    local_storage_root: Path = Path("var/artifacts")
    max_file_size_bytes: int = 500 * 1024 * 1024
    max_job_area_square_units: float = 100_000_000.0
    expected_fabdem_resolution: tuple[float, float] = (30.0, 30.0)
    resolution_tolerance: tuple[float, float] = (3.0, 3.0)
    max_nodata_ratio: float = 0.50

    @property
    def is_production(self) -> bool:
        """Return True when the runtime environment is production."""
        return self.app_env.lower() == "production"
