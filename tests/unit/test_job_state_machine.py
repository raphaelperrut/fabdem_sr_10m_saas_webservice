"""Unit tests for the pure job aggregate state machine."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from dtm_sr.domain import (
    DomainError,
    DomainErrorCode,
    FailureReason,
    Job,
    JobId,
    JobStatus,
    ProcessingStep,
)


def assert_domain_error(exc_info: pytest.ExceptionInfo[DomainError], code: DomainErrorCode) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def test_job_valid_state_transitions() -> None:
    created_at = datetime(2026, 1, 1, tzinfo=UTC)
    job = Job.create(JobId("job_valid"), now=created_at)

    job.mark_validating(now=created_at + timedelta(seconds=1))
    job.enqueue(now=created_at + timedelta(seconds=2))
    job.start(ProcessingStep.ACQUIRING_SENTINEL, now=created_at + timedelta(seconds=3))
    job.advance_step(ProcessingStep.INFERENCING, now=created_at + timedelta(seconds=4))
    job.succeed(now=created_at + timedelta(seconds=5))

    assert job.status is JobStatus.SUCCEEDED
    assert job.current_step is ProcessingStep.COMPLETED
    assert job.started_at == created_at + timedelta(seconds=3)
    assert job.completed_at == created_at + timedelta(seconds=5)
    assert job.updated_at == created_at + timedelta(seconds=5)
    assert job.is_terminal


def test_job_rejects_invalid_transition() -> None:
    job = Job.create(JobId("job_invalid_transition"))

    with pytest.raises(DomainError) as exc_info:
        job.start(ProcessingStep.INFERENCING)

    assert_domain_error(exc_info, DomainErrorCode.INVALID_JOB_STATE_TRANSITION)
    assert job.status is JobStatus.CREATED


def test_failed_job_requires_reason() -> None:
    job = Job.create(JobId("job_missing_failure_reason"))
    job.mark_validating()

    with pytest.raises(DomainError) as exc_info:
        job.fail(None)

    assert_domain_error(exc_info, DomainErrorCode.MISSING_FAILURE_REASON)
    assert job.status is JobStatus.VALIDATING


def test_completed_job_cannot_return_to_running() -> None:
    job = Job.create(JobId("job_completed"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.PREPROCESSING)
    job.succeed()

    with pytest.raises(DomainError) as exc_info:
        job.start(ProcessingStep.INFERENCING)

    assert_domain_error(exc_info, DomainErrorCode.INVALID_JOB_STATE_TRANSITION)
    assert job.status is JobStatus.SUCCEEDED


def test_failed_job_preserves_failure_code_and_message() -> None:
    reason = FailureReason(
        code="NO_VALID_SENTINEL_SCENE",
        message="No acceptable Sentinel-2 scene was found for the requested window.",
        retryable=True,
        details={"window_days": 365},
    )
    job = Job.create(JobId("job_failed"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.ACQUIRING_SENTINEL)
    job.fail(reason)

    assert job.status is JobStatus.FAILED
    assert job.failure_reason is reason
    assert job.failure_reason.as_dict() == {
        "code": "NO_VALID_SENTINEL_SCENE",
        "message": "No acceptable Sentinel-2 scene was found for the requested window.",
        "retryable": True,
        "details": {"window_days": 365},
    }
    assert job.completed_at is not None


def test_running_job_records_progress_and_eta() -> None:
    job = Job.create(JobId("job_progress"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.INFERENCING)

    job.update_progress(
        percent=70,
        completed_units=3,
        total_units=10,
        eta_seconds=42.5,
        message="Inferência tile 3/10",
    )

    assert job.progress_percent == 70
    assert job.progress_completed_units == 3
    assert job.progress_total_units == 10
    assert job.eta_seconds == 42.5
    assert job.progress_message == "Inferência tile 3/10"


def test_failure_reason_rejects_empty_code() -> None:
    with pytest.raises(DomainError) as exc_info:
        FailureReason(code=" ", message="A classified error is required.")

    assert_domain_error(exc_info, DomainErrorCode.INVALID_FAILURE_REASON)


def test_job_id_rejects_empty_value() -> None:
    with pytest.raises(DomainError) as exc_info:
        JobId(" ")

    assert_domain_error(exc_info, DomainErrorCode.INVALID_JOB_ID)


def test_domain_package_does_not_import_heavy_runtime_dependencies_for_jobs() -> None:
    domain_dir = Path(__file__).parents[2] / "src" / "dtm_sr" / "domain"
    forbidden_imports = (
        "import fastapi",
        "from fastapi",
        "import rasterio",
        "from rasterio",
        "import torch",
        "from torch",
        "import sqlalchemy",
        "from sqlalchemy",
        "import boto3",
        "from boto3",
        "import redis",
        "from redis",
    )

    for module_path in domain_dir.glob("*.py"):
        module_text = module_path.read_text(encoding="utf-8")
        assert not any(forbidden in module_text for forbidden in forbidden_imports)


def test_retryable_failed_job_can_return_to_queue() -> None:
    job = Job.create(JobId("job_retry"))
    job.mark_validating()
    job.enqueue()
    job.start(ProcessingStep.ACQUIRING_SENTINEL)
    job.fail(
        FailureReason(
            code="PROVIDER_UNAVAILABLE",
            message="temporary failure",
            retryable=True,
        )
    )

    job.retry()

    assert job.status is JobStatus.QUEUED
    assert job.failure_reason is None
    assert job.current_step is ProcessingStep.WAITING_FOR_WORKER
    assert job.completed_at is None
