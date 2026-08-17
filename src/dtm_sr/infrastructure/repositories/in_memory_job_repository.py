"""In-memory job repository adapter."""

from __future__ import annotations

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.domain import FailureReason, Job, JobId, JobStatus


class InMemoryJobRepository:
    """Small repository adapter for tests and local MVP execution.

    The adapter stores defensive snapshots so callers cannot mutate repository
    state by keeping references to returned domain objects.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._owners: dict[str, str] = {}
        self._artifacts: dict[str, tuple[ArtifactMetadata, ...]] = {}

    def save(self, job: Job, *, owner_id: str | None = None) -> None:
        """Persist a detached job snapshot and optional owner id."""
        job_id = str(job.job_id)
        self._jobs[job_id] = _copy_job(job)
        if owner_id is not None:
            self._owners[job_id] = _normalize_owner_id(owner_id)

    def get(self, job_id: JobId) -> Job:
        """Return a detached job snapshot or raise JOB_NOT_FOUND."""
        key = str(job_id)
        try:
            return _copy_job(self._jobs[key])
        except KeyError as exc:
            raise _job_not_found(key) from exc

    def get_owner(self, job_id: JobId) -> str | None:
        """Return the recorded job owner, if available."""
        key = str(job_id)
        if key not in self._jobs:
            raise _job_not_found(key)
        return self._owners.get(key)

    def list_by_owner(self, owner_id: str) -> tuple[Job, ...]:
        """Return detached job snapshots for the normalized owner id."""
        normalized_owner_id = _normalize_owner_id(owner_id)
        return tuple(
            _copy_job(self._jobs[job_id])
            for job_id, recorded_owner in self._owners.items()
            if recorded_owner == normalized_owner_id and job_id in self._jobs
        )

    def list_by_status(self, status: JobStatus, *, limit: int | None = None) -> tuple[Job, ...]:
        """Return detached job snapshots matching one lifecycle status."""
        matches = [_copy_job(job) for job in self._jobs.values() if job.status is status]
        if limit is not None:
            return tuple(matches[: max(0, limit)])
        return tuple(matches)

    def add_artifact(self, job_id: JobId, artifact: ArtifactMetadata) -> None:
        """Register artifact metadata for an existing job."""
        key = str(job_id)
        if key not in self._jobs:
            raise _job_not_found(key)
        existing = tuple(
            item
            for item in self._artifacts.get(key, ())
            if item.artifact_id != artifact.artifact_id
        )
        self._artifacts[key] = (*existing, artifact)

    def list_artifacts(self, job_id: JobId) -> tuple[ArtifactMetadata, ...]:
        """List artifact metadata for an existing job."""
        key = str(job_id)
        if key not in self._jobs:
            raise _job_not_found(key)
        return tuple(self._artifacts.get(key, ()))


def _copy_job(job: Job) -> Job:
    failure_reason: FailureReason | None = None
    if job.failure_reason is not None:
        failure_reason = FailureReason(
            code=job.failure_reason.code,
            message=job.failure_reason.message,
            retryable=job.failure_reason.retryable,
            details=dict(job.failure_reason.details),
        )
    return Job(
        job_id=JobId(str(job.job_id)),
        status=job.status,
        created_at=job.created_at,
        updated_at=job.updated_at,
        current_step=job.current_step,
        failure_reason=failure_reason,
        started_at=job.started_at,
        completed_at=job.completed_at,
        progress_percent=job.progress_percent,
        progress_completed_units=job.progress_completed_units,
        progress_total_units=job.progress_total_units,
        eta_seconds=job.eta_seconds,
        progress_message=job.progress_message,
    )


def _normalize_owner_id(owner_id: str) -> str:
    normalized = owner_id.strip()
    if not normalized:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Job owner id must not be empty.",
            {"field": "owner_id"},
            retryable=False,
        )
    return normalized


def _job_not_found(job_id: str) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.JOB_NOT_FOUND,
        "Job was not found.",
        {"job_id": job_id},
        retryable=False,
    )


__all__ = ["InMemoryJobRepository"]
