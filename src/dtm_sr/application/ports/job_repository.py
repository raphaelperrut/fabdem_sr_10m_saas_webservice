"""Job repository port used by application use cases."""

from __future__ import annotations

from typing import Protocol

from dtm_sr.application.ports.artifact_storage import ArtifactMetadata
from dtm_sr.domain import Job, JobId


class JobRepository(Protocol):
    """Application port for persisting jobs and their artifact metadata."""

    def save(self, job: Job) -> None:
        """Persist a job aggregate snapshot."""

    def get(self, job_id: JobId) -> Job:
        """Return a job aggregate snapshot or raise a stable not-found error."""

    def add_artifact(self, job_id: JobId, artifact: ArtifactMetadata) -> None:
        """Register artifact metadata for a job."""

    def list_artifacts(self, job_id: JobId) -> tuple[ArtifactMetadata, ...]:
        """Return artifact metadata for a job without exposing storage internals."""
