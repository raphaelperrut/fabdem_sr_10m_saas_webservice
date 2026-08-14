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
    upload_max_size_bytes: int = Field(
        default=500 * 1024 * 1024,
        validation_alias="UPLOAD_MAX_SIZE_BYTES",
    )
    upload_temp_root: Path | None = Field(default=None, validation_alias="UPLOAD_TEMP_ROOT")
    cleanup_temp_roots: str = Field(
        default="var/tmp,var/cache/tmp",
        validation_alias="CLEANUP_TEMP_ROOTS",
    )
    max_job_area_square_units: float = 100_000_000.0
    expected_fabdem_resolution: tuple[float, float] = (30.0, 30.0)
    resolution_tolerance: tuple[float, float] = (3.0, 3.0)
    max_nodata_ratio: float = 0.50

    quota_max_upload_size_bytes: int = Field(
        default=500 * 1024 * 1024,
        validation_alias="QUOTA_MAX_UPLOAD_SIZE_BYTES",
    )
    quota_max_area_square_units: float = Field(
        default=100_000_000.0,
        validation_alias="QUOTA_MAX_AREA_SQUARE_UNITS",
    )
    quota_max_concurrent_jobs_per_owner: int = Field(
        default=2,
        validation_alias="QUOTA_MAX_CONCURRENT_JOBS_PER_OWNER",
    )
    quota_max_jobs_per_period_per_owner: int = Field(
        default=25,
        validation_alias="QUOTA_MAX_JOBS_PER_PERIOD_PER_OWNER",
    )
    quota_period_seconds: int = Field(
        default=86_400,
        validation_alias="QUOTA_PERIOD_SECONDS",
    )

    auth_required: bool = Field(default=True, validation_alias="AUTH_REQUIRED")
    internal_auth_tokens: str = Field(
        default="dev-token:dev-user",
        validation_alias="INTERNAL_AUTH_TOKENS",
    )
    default_owner_id: str = Field(default="anonymous", validation_alias="DEFAULT_OWNER_ID")
    cors_allowed_origins: str = Field(
        default="",
        validation_alias="CORS_ALLOWED_ORIGINS",
    )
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
    stac_retry_max_attempts: int = Field(default=4, validation_alias="STAC_RETRY_MAX_ATTEMPTS")
    stac_retry_initial_delay_seconds: float = Field(
        default=2.0,
        validation_alias="STAC_RETRY_INITIAL_DELAY_SECONDS",
    )
    stac_retry_max_delay_seconds: float = Field(
        default=20.0,
        validation_alias="STAC_RETRY_MAX_DELAY_SECONDS",
    )

    job_repository_backend: str = Field(default="memory", validation_alias="JOB_REPOSITORY_BACKEND")
    database_url: str = Field(
        default="sqlite:///var/dtm_sr/jobs.db",
        validation_alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://redis:6379/0", validation_alias="REDIS_URL")
    minio_endpoint_url: str = Field(
        default="http://minio:9000",
        validation_alias="MINIO_ENDPOINT_URL",
    )
    minio_bucket_name: str = Field(default="dtm-sr-artifacts", validation_alias="MINIO_BUCKET_NAME")
    minio_access_key: str = Field(default="dtmsr-local", validation_alias="MINIO_ROOT_USER")
    minio_secret_key: str = Field(
        default="dtmsr-local-password",
        validation_alias="MINIO_ROOT_PASSWORD",
    )

    @property
    def cleanup_roots(self) -> tuple[Path, ...]:
        """Return temp roots eligible for explicit local cleanup."""
        roots: list[Path] = []
        if self.upload_temp_root is not None:
            roots.append(self.upload_temp_root)
        roots.extend(
            Path(root.strip()) for root in self.cleanup_temp_roots.split(",") if root.strip()
        )
        return tuple(roots)

    @property
    def is_production(self) -> bool:
        """Return True when the runtime environment is production."""
        return self.app_env.lower() == "production"

    @property
    def cors_origins(self) -> tuple[str, ...]:
        """Return normalized CORS origins configured at the interface boundary."""
        return tuple(
            origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()
        )
