"""Tests for job repository port, in-memory adapter and job use cases."""

from __future__ import annotations

import pytest

from dtm_sr.application import (
    ApplicationError,
    ApplicationErrorCode,
    CancelJob,
    CancelJobCommand,
    CreateJob,
    CreateJobCommand,
    GetJob,
    GetJobQuery,
    JobDTO,
    ListArtifacts,
    ListArtifactsQuery,
    RetryJob,
    RetryJobCommand,
)
from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.domain import FailureReason, Job, JobId, JobStatus, ProcessingStep
from dtm_sr.infrastructure.queue import InMemoryJobQueue
from dtm_sr.infrastructure.repositories import InMemoryJobRepository


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_create_job_persists_initial_state() -> None:
    repository = InMemoryJobRepository()
    create_job = CreateJob(repository)

    created = create_job.execute(CreateJobCommand(job_id="job_s02_i04"))
    persisted = repository.get(JobId("job_s02_i04"))

    assert created.job_id == "job_s02_i04"
    assert created.status is JobStatus.CREATED
    assert created.current_step is None
    assert persisted.status is JobStatus.CREATED
    assert persisted.failure_reason is None


def test_get_missing_job_returns_not_found() -> None:
    repository = InMemoryJobRepository()
    get_job = GetJob(repository)

    with pytest.raises(ApplicationError) as exc_info:
        get_job.execute(GetJobQuery(job_id="job_missing"))

    assert_application_error(exc_info, ApplicationErrorCode.JOB_NOT_FOUND)
    assert exc_info.value.as_dict()["details"] == {"job_id": "job_missing"}


def test_repository_does_not_expose_mutable_internal_state() -> None:
    repository = InMemoryJobRepository()
    original = Job.create(JobId("job_isolated"))
    repository.save(original)

    original.mark_validating()
    first_read = repository.get(JobId("job_isolated"))
    first_read.mark_validating()

    second_read = repository.get(JobId("job_isolated"))

    assert second_read.status is JobStatus.CREATED
    assert second_read.current_step is None


def test_get_job_returns_application_dto_not_domain_aggregate() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_get_dto"))
    job.mark_validating()
    repository.save(job)

    result = GetJob(repository).execute(GetJobQuery(job_id="job_get_dto"))

    assert result.job_id == "job_get_dto"
    assert result.status is JobStatus.VALIDATING
    assert result.current_step is ProcessingStep.VALIDATING_INPUT
    assert isinstance(result, JobDTO)


def test_list_artifacts_returns_registered_application_dtos() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_with_artifacts"))
    repository.save(job)
    metadata = ArtifactMetadata(
        artifact_id="art_metadata",
        job_id="job_with_artifacts",
        artifact_type="metadata",
        filename="metadata.json",
        content_type="application/json",
        size_bytes=17,
        checksum_sha256="a" * 64,
        uri="local://job_with_artifacts/art_metadata",
    )
    repository.add_artifact(JobId("job_with_artifacts"), metadata)

    artifacts = ListArtifacts(repository).execute(ListArtifactsQuery(job_id="job_with_artifacts"))

    assert len(artifacts) == 1
    assert artifacts[0].artifact_id == "art_metadata"
    assert artifacts[0].uri == "local://job_with_artifacts/art_metadata"


def test_list_artifacts_for_missing_job_returns_not_found() -> None:
    repository = InMemoryJobRepository()

    with pytest.raises(ApplicationError) as exc_info:
        ListArtifacts(repository).execute(ListArtifactsQuery(job_id="job_missing"))

    assert_application_error(exc_info, ApplicationErrorCode.JOB_NOT_FOUND)


def test_cancel_job_use_case_cancels_queued_job() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_cancel_use_case"))
    job.mark_validating()
    job.enqueue()
    repository.save(job, owner_id="owner-a")

    result = CancelJob(repository).execute(
        CancelJobCommand(job_id="job_cancel_use_case", owner_id="owner-a")
    )

    assert result.status is JobStatus.CANCELED
    assert repository.get(JobId("job_cancel_use_case")).status is JobStatus.CANCELED


def test_retry_job_use_case_requeues_retryable_failure() -> None:
    repository = InMemoryJobRepository()
    queue = InMemoryJobQueue()
    job = Job.create(JobId("job_retry_use_case"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.ACQUIRING_SENTINEL)
    job.fail(
        FailureReason(
            code="PROVIDER_UNAVAILABLE",
            message="temporary TLS failure",
            retryable=True,
        )
    )
    repository.save(job, owner_id="owner-a")

    result = RetryJob(repository, queue).execute(
        RetryJobCommand(job_id="job_retry_use_case", owner_id="owner-a")
    )

    assert result.status is JobStatus.QUEUED
    assert repository.get(JobId("job_retry_use_case")).failure_reason is None
    assert queue.messages()[0].job_id == "job_retry_use_case"


def test_retry_job_requeues_historical_empty_dem_chunk_failure() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_retry_empty_chunk"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.INFERENCING)
    job.fail(
        FailureReason(
            code="INVALID_OUTPUT_RASTER",
            message="Final output raster failed validation.",
            retryable=False,
            details={"errors": [{"code": "NO_VALID_PIXELS"}]},
        )
    )
    repository.save(job, owner_id="owner-a")

    result = RetryJob(repository).execute(
        RetryJobCommand(job_id=str(job.job_id), owner_id="owner-a")
    )

    assert result.status is JobStatus.QUEUED


def test_retry_job_can_relax_cloud_cover_for_missing_chunks() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_retry_cloud"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.ACQUIRING_SENTINEL)
    job.fail(FailureReason(code="NO_VALID_SENTINEL_SCENE", message="no scene", retryable=True))
    repository.save(job, owner_id="owner-a")
    repository.add_artifact(
        job.job_id,
        ArtifactMetadata(
            artifact_id="art_input",
            job_id=str(job.job_id),
            artifact_type="input_raster",
            filename="input.tif",
            content_type="image/tiff",
            size_bytes=1,
            checksum_sha256="a" * 64,
            uri="local://input",
            metadata={"sentinel": {"max_cloud_cover_percent": 2.0}},
        ),
    )

    RetryJob(repository).execute(
        RetryJobCommand(
            job_id=str(job.job_id),
            owner_id="owner-a",
            sentinel_max_cloud_cover_percent=5.0,
        )
    )

    artifact = repository.list_artifacts(job.job_id)[0]
    assert artifact.metadata["sentinel"]["max_cloud_cover_percent"] == 5.0


def test_retry_job_can_recover_an_orphaned_running_job() -> None:
    repository = InMemoryJobRepository()
    job = Job.create(JobId("job_orphaned"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.EXPORTING_ARTIFACTS)
    repository.save(job, owner_id="owner-a")

    result = RetryJob(repository).execute(
        RetryJobCommand(job_id=str(job.job_id), owner_id="owner-a", recover_running=True)
    )

    assert result.status is JobStatus.QUEUED
    assert repository.get(job.job_id).failure_reason is None
