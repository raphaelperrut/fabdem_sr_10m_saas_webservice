"""Quota enforcement before expensive geospatial processing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import JobRepository
from dtm_sr.domain import JobStatus

DEFAULT_QUOTA_PERIOD_SECONDS = 24 * 60 * 60
DEFAULT_MAX_CONCURRENT_JOBS_PER_OWNER = 2
DEFAULT_MAX_JOBS_PER_PERIOD_PER_OWNER = 25


class QuotaLimitCode(StrEnum):
    """Stable machine-readable quota limit identifiers."""

    UPLOAD_SIZE_BYTES = "UPLOAD_SIZE_BYTES"
    AREA_SQUARE_UNITS = "AREA_SQUARE_UNITS"
    CONCURRENT_JOBS = "CONCURRENT_JOBS"
    JOBS_PER_PERIOD = "JOBS_PER_PERIOD"


@dataclass(frozen=True, slots=True)
class QuotaPolicy:
    """Configurable limits enforced before queueing expensive work."""

    max_upload_size_bytes: int = 500 * 1024 * 1024
    max_area_square_units: float = 100_000_000.0
    max_concurrent_jobs_per_owner: int = DEFAULT_MAX_CONCURRENT_JOBS_PER_OWNER
    max_jobs_per_period_per_owner: int = DEFAULT_MAX_JOBS_PER_PERIOD_PER_OWNER
    period_seconds: int = DEFAULT_QUOTA_PERIOD_SECONDS

    def __post_init__(self) -> None:
        if self.max_upload_size_bytes <= 0:
            raise ValueError("max_upload_size_bytes must be greater than zero.")
        if self.max_area_square_units <= 0:
            raise ValueError("max_area_square_units must be greater than zero.")
        if self.max_concurrent_jobs_per_owner <= 0:
            raise ValueError("max_concurrent_jobs_per_owner must be greater than zero.")
        if self.max_jobs_per_period_per_owner <= 0:
            raise ValueError("max_jobs_per_period_per_owner must be greater than zero.")
        if self.period_seconds <= 0:
            raise ValueError("period_seconds must be greater than zero.")


@dataclass(frozen=True, slots=True)
class QuotaCheckRequest:
    """Quota inputs known before creating a queued processing job."""

    owner_id: str
    upload_size_bytes: int
    area_square_units: float | None = None


@dataclass(frozen=True, slots=True)
class QuotaUsage:
    """Current quota usage snapshot for one owner."""

    owner_id: str
    active_jobs: int
    jobs_in_period: int
    period_seconds: int


class QuotaService:
    """Application service that enforces per-owner processing quotas."""

    # Queued jobs do not consume inference RAM. Only work that is actually
    # running counts against the concurrency limit, allowing a serial backlog.
    _ACTIVE_STATUSES = {JobStatus.RUNNING}

    def __init__(
        self,
        repository: JobRepository,
        policy: QuotaPolicy | None = None,
    ) -> None:
        self._repository = repository
        self._policy = policy or QuotaPolicy()

    @property
    def policy(self) -> QuotaPolicy:
        """Return the configured quota policy."""
        return self._policy

    def ensure_upload_size(self, request: QuotaCheckRequest) -> None:
        """Reject oversized uploads before raster inspection or queueing."""
        if request.upload_size_bytes > self._policy.max_upload_size_bytes:
            raise _quota_exceeded(
                QuotaLimitCode.UPLOAD_SIZE_BYTES,
                "Upload size exceeds the configured quota.",
                actual=request.upload_size_bytes,
                maximum=self._policy.max_upload_size_bytes,
                owner_id=request.owner_id,
            )

    def ensure_can_submit(self, request: QuotaCheckRequest) -> QuotaUsage:
        """Reject requests that exceed area or per-owner job quotas."""
        self.ensure_upload_size(request)
        if (
            request.area_square_units is not None
            and request.area_square_units > self._policy.max_area_square_units
        ):
            raise _quota_exceeded(
                QuotaLimitCode.AREA_SQUARE_UNITS,
                "Requested raster area exceeds the configured quota.",
                actual=request.area_square_units,
                maximum=self._policy.max_area_square_units,
                owner_id=request.owner_id,
            )

        usage = self.usage_for_owner(request.owner_id)
        if usage.active_jobs >= self._policy.max_concurrent_jobs_per_owner:
            raise _quota_exceeded(
                QuotaLimitCode.CONCURRENT_JOBS,
                "Concurrent job quota exceeded for this user.",
                actual=usage.active_jobs,
                maximum=self._policy.max_concurrent_jobs_per_owner,
                owner_id=request.owner_id,
            )
        if usage.jobs_in_period >= self._policy.max_jobs_per_period_per_owner:
            raise _quota_exceeded(
                QuotaLimitCode.JOBS_PER_PERIOD,
                "Job submission quota exceeded for this user and period.",
                actual=usage.jobs_in_period,
                maximum=self._policy.max_jobs_per_period_per_owner,
                owner_id=request.owner_id,
                extra_details={"period_seconds": self._policy.period_seconds},
            )
        return usage

    def usage_for_owner(self, owner_id: str, now: datetime | None = None) -> QuotaUsage:
        """Return current usage for one owner without exposing repository internals."""
        normalized_owner_id = _normalize_owner_id(owner_id)
        timestamp = now or datetime.now(UTC)
        period_start = timestamp - timedelta(seconds=self._policy.period_seconds)
        jobs = self._repository.list_by_owner(normalized_owner_id)
        active_jobs = sum(1 for job in jobs if job.status in self._ACTIVE_STATUSES)
        jobs_in_period = sum(1 for job in jobs if job.created_at >= period_start)
        return QuotaUsage(
            owner_id=normalized_owner_id,
            active_jobs=active_jobs,
            jobs_in_period=jobs_in_period,
            period_seconds=self._policy.period_seconds,
        )


def _normalize_owner_id(owner_id: str) -> str:
    normalized = owner_id.strip()
    if not normalized:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Owner id is required for quota enforcement.",
            {"field": "owner_id"},
            retryable=False,
        )
    return normalized


def _quota_exceeded(
    limit_code: QuotaLimitCode,
    message: str,
    *,
    actual: int | float,
    maximum: int | float,
    owner_id: str,
    extra_details: dict[str, object] | None = None,
) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.QUOTA_EXCEEDED,
        message,
        {
            "limit": limit_code.value,
            "actual": actual,
            "maximum": maximum,
            "owner_id": _normalize_owner_id(owner_id),
            **dict(extra_details or {}),
        },
        retryable=True,
    )


__all__ = [
    "DEFAULT_MAX_CONCURRENT_JOBS_PER_OWNER",
    "DEFAULT_MAX_JOBS_PER_PERIOD_PER_OWNER",
    "DEFAULT_QUOTA_PERIOD_SECONDS",
    "QuotaCheckRequest",
    "QuotaLimitCode",
    "QuotaPolicy",
    "QuotaService",
    "QuotaUsage",
]
