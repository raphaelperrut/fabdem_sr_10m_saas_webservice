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

    auth_required: bool = Field(default=True, validation_alias="AUTH_REQUIRED")
    internal_auth_tokens: str = Field(
        default="dev-token:dev-user",
        validation_alias="INTERNAL_AUTH_TOKENS",
    )
    default_owner_id: str = Field(default="anonymous", validation_alias="DEFAULT_OWNER_ID")
    sentinel_provider: str = Field(default="fake", validation_alias="SENTINEL_PROVIDER")
    enable_real_sentinel_provider: bool = Field(
        default=False,
        validation_alias="ENABLE_REAL_SENTINEL_PROVIDER",
    )
    stac_api_url: str = Field(default="", validation_alias="STAC_API_URL")
    stac_collection_id: str = Field(
        default="sentinel-2-l2a",
        validation_alias="STAC_COLLECTION_ID",
    )
    stac_auth_token: str | None = Field(default=None, validation_alias="STAC_AUTH_TOKEN")
    stac_provider_name: str = Field(default="stac", validation_alias="STAC_PROVIDER_NAME")
    stac_max_items: int = Field(default=10, validation_alias="STAC_MAX_ITEMS")
    stac_timeout_seconds: float = Field(default=30.0, validation_alias="STAC_TIMEOUT_SECONDS")

    @property
    def is_production(self) -> bool:
        """Return True when the runtime environment is production."""
        return self.app_env.lower() == "production"
