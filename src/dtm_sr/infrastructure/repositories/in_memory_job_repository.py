"""In-memory job repository adapter for tests and early MVP flows."""

from __future__ import annotations

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactMetadata, JobRepository
from dtm_sr.domain import FailureReason, Job, JobId


class InMemoryJobRepository(JobRepository):
    """Store job aggregate snapshots in memory.

    The adapter deliberately clones aggregates on save and get so tests and use
    cases cannot mutate repository state by holding references to returned jobs.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._artifacts: dict[str, tuple[ArtifactMetadata, ...]] = {}

    def save(self, job: Job) -> None:
        """Persist a defensive snapshot of a job aggregate."""
        job_key = str(job.job_id)
        self._jobs[job_key] = _clone_job(job)
        self._artifacts.setdefault(job_key, ())

    def get(self, job_id: JobId) -> Job:
        """Return a defensive job snapshot or raise JOB_NOT_FOUND."""
        job_key = str(job_id)
        try:
            job = self._jobs[job_key]
        except KeyError as exc:
            raise _job_not_found(job_key) from exc
        return _clone_job(job)

    def add_artifact(self, job_id: JobId, artifact: ArtifactMetadata) -> None:
        """Register artifact metadata for an existing job."""
        job_key = str(job_id)
        if job_key not in self._jobs:
            raise _job_not_found(job_key)
        self._artifacts[job_key] = (*self._artifacts.get(job_key, ()), artifact)

    def list_artifacts(self, job_id: JobId) -> tuple[ArtifactMetadata, ...]:
        """Return registered artifact metadata for an existing job."""
        job_key = str(job_id)
        if job_key not in self._jobs:
            raise _job_not_found(job_key)
        return tuple(self._artifacts.get(job_key, ()))


def _clone_job(job: Job) -> Job:
    return Job(
        job_id=JobId(str(job.job_id)),
        status=job.status,
        created_at=job.created_at,
        updated_at=job.updated_at,
        current_step=job.current_step,
        failure_reason=(
            FailureReason(
                code=job.failure_reason.code,
                message=job.failure_reason.message,
                retryable=job.failure_reason.retryable,
                details=dict(job.failure_reason.details),
            )
            if job.failure_reason is not None
            else None
        ),
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


def _job_not_found(job_id: str) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.JOB_NOT_FOUND,
        "Job was not found.",
        {"job_id": job_id},
        retryable=False,
    )
