"""Repository contract tests for in-memory and persistent adapters."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dtm_sr.application.ports import ArtifactMetadata, JobRepository
from dtm_sr.domain import FailureReason, Job, JobId, JobStatus, ProcessingStep
from dtm_sr.infrastructure.repositories import InMemoryJobRepository, PostgresJobRepository


def _repository_factories() -> tuple[tuple[str, Callable[[], JobRepository]], ...]:
    return (
        ("memory", InMemoryJobRepository),
        ("postgres", PostgresJobRepository.for_sqlite_memory),
    )


def test_postgres_repository_persists_job() -> None:
    repository = PostgresJobRepository.for_sqlite_memory()
    job = Job.create(JobId("job_postgres_persisted"))
    job.mark_validating()
    job.enqueue()

    repository.save(job, owner_id="owner-a")
    loaded = repository.get(JobId("job_postgres_persisted"))

    assert loaded.status is JobStatus.QUEUED
    assert loaded.current_step is ProcessingStep.WAITING_FOR_WORKER
    assert repository.get_owner(JobId("job_postgres_persisted")) == "owner-a"


@pytest.mark.parametrize(("repository_name", "factory"), _repository_factories())
def test_repository_contract_tests_run_for_memory_and_postgres(
    repository_name: str,
    factory: Callable[[], JobRepository],
) -> None:
    repository = factory()
    assert isinstance(repository_name, str)
    _assert_repository_contract(repository)


def test_postgres_repository_preserves_failed_job_reason() -> None:
    repository = PostgresJobRepository.for_sqlite_memory()
    job = Job.create(JobId("job_failed_persisted"))
    job.mark_validating()
    job.fail(
        FailureReason(
            code="MODEL_INFERENCE_ERROR",
            message="Fake failure persisted for contract testing.",
            retryable=True,
            details={"step": "inferencing"},
        )
    )

    repository.save(job, owner_id="owner-failure")
    loaded = repository.get(JobId("job_failed_persisted"))

    assert loaded.status is JobStatus.FAILED
    assert loaded.failure_reason is not None
    assert loaded.failure_reason.code == "MODEL_INFERENCE_ERROR"
    assert loaded.failure_reason.details["step"] == "inferencing"


def _assert_repository_contract(repository: JobRepository) -> None:
    job = Job.create(JobId("job_repository_contract"))
    repository.save(job, owner_id="owner-contract")
    artifact = ArtifactMetadata(
        artifact_id="art_contract",
        job_id="job_repository_contract",
        artifact_type="metadata",
        filename="metadata.json",
        content_type="application/json",
        size_bytes=2,
        checksum_sha256="a" * 64,
        uri="local://job_repository_contract/art_contract",
        metadata={"sentinel": {"temporal_start": "2024-01-01"}},
    )
    repository.add_artifact(JobId("job_repository_contract"), artifact)

    loaded = repository.get(JobId("job_repository_contract"))
    owner_jobs = repository.list_by_owner("owner-contract")
    created_jobs = repository.list_by_status(JobStatus.CREATED)
    artifacts = repository.list_artifacts(JobId("job_repository_contract"))

    assert loaded.status is JobStatus.CREATED
    assert tuple(str(item.job_id) for item in owner_jobs) == ("job_repository_contract",)
    assert tuple(str(item.job_id) for item in created_jobs) == ("job_repository_contract",)
    assert artifacts == (artifact,)
    assert artifacts[0].metadata["sentinel"]["temporal_start"] == "2024-01-01"
