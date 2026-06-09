"""Job repository port used by application use cases."""

from __future__ import annotations

from typing import Protocol

from dtm_sr.application.ports.artifact_storage import ArtifactMetadata
from dtm_sr.domain import Job, JobId, JobStatus


class JobRepository(Protocol):
    """Application port for persisting jobs independently from storage backend."""

    def save(self, job: Job, *, owner_id: str | None = None) -> None:
        """Persist a job aggregate snapshot and optional owner association."""

    def get(self, job_id: JobId) -> Job:
        """Return a detached job aggregate snapshot or raise JOB_NOT_FOUND."""

    def get_owner(self, job_id: JobId) -> str | None:
        """Return the owner associated with a job, if one was recorded."""

    def list_by_owner(self, owner_id: str) -> tuple[Job, ...]:
        """Return detached job snapshots associated with one owner."""

    def list_by_status(self, status: JobStatus, *, limit: int | None = None) -> tuple[Job, ...]:
        """Return detached job snapshots matching one lifecycle status."""

    def add_artifact(self, job_id: JobId, artifact: ArtifactMetadata) -> None:
        """Register an artifact as belonging to a job."""

    def list_artifacts(self, job_id: JobId) -> tuple[ArtifactMetadata, ...]:
        """List artifacts associated with a job."""
