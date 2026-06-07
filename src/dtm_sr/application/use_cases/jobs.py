"""Job use cases that are independent from HTTP, queue and database adapters."""

from __future__ import annotations

from dataclasses import dataclass

from dtm_sr.application.dtos import ArtifactDTO, JobDTO
from dtm_sr.application.ports import JobRepository
from dtm_sr.domain import Job, JobId


@dataclass(frozen=True, slots=True)
class CreateJobCommand:
    """Command for creating a job.

    The optional job_id exists for deterministic tests and future idempotent flows.
    Interfaces normally omit it and let the domain generate an opaque id.
    """

    job_id: str | None = None


class CreateJob:
    """Create and persist a new job aggregate in its initial state."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, command: CreateJobCommand | None = None) -> JobDTO:
        """Create a job and return an immutable application DTO."""
        command = command or CreateJobCommand()
        job_id = JobId(command.job_id) if command.job_id is not None else None
        job = Job.create(job_id)
        self._repository.save(job)
        return JobDTO.from_domain(job)


@dataclass(frozen=True, slots=True)
class GetJobQuery:
    """Query for retrieving a job by its public id."""

    job_id: str


class GetJob:
    """Retrieve a job from the configured repository."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, query: GetJobQuery) -> JobDTO:
        """Return the job DTO or raise a stable application error."""
        job = self._repository.get(JobId(query.job_id))
        return JobDTO.from_domain(job)


@dataclass(frozen=True, slots=True)
class ListArtifactsQuery:
    """Query for listing artifact metadata by job id."""

    job_id: str


class ListArtifacts:
    """List artifacts already registered for a job."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, query: ListArtifactsQuery) -> tuple[ArtifactDTO, ...]:
        """Return immutable artifact DTOs or raise a stable application error."""
        artifacts = self._repository.list_artifacts(JobId(query.job_id))
        return tuple(ArtifactDTO.from_metadata(artifact) for artifact in artifacts)
