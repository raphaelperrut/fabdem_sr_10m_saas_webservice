"""HTTP DTOs for the FastAPI interface."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from dtm_sr.application import (
    ArtifactDTO,
    FailureReasonDTO,
    JobCreationDTO,
    JobDTO,
    ValidationIssueDTO,
)
from dtm_sr.domain import JobStatus, ProcessingStep

JOB_STATUS_SCHEMA_VERSION = "job-status.v1"
JOB_ARTIFACTS_SCHEMA_VERSION = "job-artifacts.v1"
CLEANUP_RESPONSE_SCHEMA_VERSION = "temporary-cleanup.v1"


class HealthResponse(BaseModel):
    """Healthcheck response that does not touch external providers."""

    model_config = ConfigDict(frozen=True)

    status: str
    service: str
    environment: str


class ValidationIssueResponse(BaseModel):
    """Validation warning or error serialized for HTTP clients."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: str
    message: str
    details: dict[str, Any]

    @classmethod
    def from_dto(cls, issue: ValidationIssueDTO) -> ValidationIssueResponse:
        """Build a response schema from an application validation issue DTO."""
        return cls(
            code=issue.code,
            severity=issue.severity,
            message=issue.message,
            details=dict(issue.details),
        )


class JobCreateLinksResponse(BaseModel):
    """Links returned after a job is accepted."""

    model_config = ConfigDict(frozen=True)

    self: str
    status: str
    artifacts: str


class JobCreateResponse(BaseModel):
    """Response returned by POST /jobs when work is accepted."""

    model_config = ConfigDict(frozen=True)

    job_id: str
    status: str
    status_url: str
    warnings: list[ValidationIssueResponse]
    links: JobCreateLinksResponse

    @classmethod
    def from_dto(
        cls,
        dto: JobCreationDTO,
        *,
        api_prefix: str,
    ) -> JobCreateResponse:
        """Build a response schema from the application job creation DTO."""
        job_url = f"{api_prefix}/jobs/{dto.job.job_id}"
        return cls(
            job_id=dto.job.job_id,
            status=dto.job.status.value,
            status_url=job_url,
            warnings=[ValidationIssueResponse.from_dto(issue) for issue in dto.warnings],
            links=JobCreateLinksResponse(
                self=job_url,
                status=job_url,
                artifacts=f"{job_url}/artifacts",
            ),
        )


class FailureReasonResponse(BaseModel):
    """Failure reason serialized for job status responses."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    retryable: bool
    details: dict[str, Any]

    @classmethod
    def from_dto(cls, reason: FailureReasonDTO) -> FailureReasonResponse:
        """Build a response schema from an application failure reason DTO."""
        return cls(
            code=reason.code,
            message=reason.message,
            retryable=reason.retryable,
            details=dict(reason.details),
        )


class JobProgressResponse(BaseModel):
    """Coarse progress exposed to API clients without leaking worker internals."""

    model_config = ConfigDict(frozen=True)

    current_step: str | None
    percent: int = Field(ge=0, le=100)
    completed_units: int | None = Field(default=None, ge=0)
    total_units: int | None = Field(default=None, gt=0)
    stage_percent: int | None = Field(default=None, ge=0, le=100)
    eta_seconds: float | None = Field(default=None, ge=0)
    estimated_completion_at: datetime | None = None
    message: str | None = None


class JobStatusLinksResponse(BaseModel):
    """Links related to a job status resource."""

    model_config = ConfigDict(frozen=True)

    self: str
    artifacts: str


class JobStatusResponse(BaseModel):
    """Versioned response returned by GET /jobs/{job_id}."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = JOB_STATUS_SCHEMA_VERSION
    job_id: str
    status: str
    progress: JobProgressResponse
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_reason: FailureReasonResponse | None
    links: JobStatusLinksResponse

    @classmethod
    def from_dto(cls, dto: JobDTO, *, api_prefix: str) -> JobStatusResponse:
        """Build a versioned HTTP status response from an application DTO."""
        job_url = f"{api_prefix}/jobs/{dto.job_id}"
        return cls(
            job_id=dto.job_id,
            status=dto.status.value,
            progress=JobProgressResponse(
                current_step=(dto.current_step.value if dto.current_step is not None else None),
                percent=(
                    dto.progress_percent
                    if dto.progress_percent is not None
                    else _progress_percent(dto.status, dto.current_step)
                ),
                completed_units=dto.progress_completed_units,
                total_units=dto.progress_total_units,
                stage_percent=_stage_percent(
                    dto.progress_completed_units,
                    dto.progress_total_units,
                ),
                eta_seconds=dto.eta_seconds,
                estimated_completion_at=_estimated_completion_at(dto.updated_at, dto.eta_seconds),
                message=dto.progress_message,
            ),
            created_at=dto.created_at,
            updated_at=dto.updated_at,
            started_at=dto.started_at,
            completed_at=dto.completed_at,
            failure_reason=(
                FailureReasonResponse.from_dto(dto.failure_reason)
                if dto.failure_reason is not None
                else None
            ),
            links=JobStatusLinksResponse(
                self=job_url,
                artifacts=f"{job_url}/artifacts",
            ),
        )


class ArtifactLinksResponse(BaseModel):
    """Public links associated with an artifact."""

    model_config = ConfigDict(frozen=True)

    download: str


class ArtifactResponse(BaseModel):
    """Artifact metadata listed for API clients."""

    model_config = ConfigDict(frozen=True)

    artifact_id: str
    type: str
    filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    links: ArtifactLinksResponse

    @classmethod
    def from_dto(
        cls,
        dto: ArtifactDTO,
        *,
        api_prefix: str,
    ) -> ArtifactResponse:
        """Build a response schema without exposing storage internals."""
        return cls(
            artifact_id=dto.artifact_id,
            type=dto.artifact_type,
            filename=dto.filename,
            content_type=dto.content_type,
            size_bytes=dto.size_bytes,
            checksum_sha256=dto.checksum_sha256,
            links=ArtifactLinksResponse(
                download=(f"{api_prefix}/jobs/{dto.job_id}/artifacts/{dto.artifact_id}/download"),
            ),
        )


class JobArtifactsResponse(BaseModel):
    """Versioned response returned by GET /jobs/{job_id}/artifacts."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = JOB_ARTIFACTS_SCHEMA_VERSION
    job_id: str
    artifacts: list[ArtifactResponse]

    @classmethod
    def from_dtos(
        cls,
        job_id: str,
        artifacts: tuple[ArtifactDTO, ...],
        *,
        api_prefix: str,
    ) -> JobArtifactsResponse:
        """Build a response schema from application artifact DTOs."""
        return cls(
            job_id=job_id,
            artifacts=[
                ArtifactResponse.from_dto(artifact, api_prefix=api_prefix) for artifact in artifacts
            ],
        )


class TemporaryCleanupResponse(BaseModel):
    """Response returned after explicit local temporary-file cleanup."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = CLEANUP_RESPONSE_SCHEMA_VERSION
    status: str
    deleted_file_count: int
    deleted_dir_count: int
    deleted_paths: list[str]
    skipped_paths: list[str]
    errors: list[dict[str, Any]]

    @classmethod
    def from_result(cls, result: Any) -> TemporaryCleanupResponse:
        """Build cleanup response from infrastructure cleanup result."""
        payload = result.as_dict()
        return cls(
            status="completed" if not payload["errors"] else "completed_with_errors",
            deleted_file_count=int(payload["deleted_file_count"]),
            deleted_dir_count=int(payload["deleted_dir_count"]),
            deleted_paths=list(payload["deleted_paths"]),
            skipped_paths=list(payload["skipped_paths"]),
            errors=list(payload["errors"]),
        )


class ApiErrorBody(BaseModel):
    """Machine-readable API error payload."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: dict[str, Any]
    retryable: bool


class ApiErrorResponse(BaseModel):
    """Standard API error envelope."""

    model_config = ConfigDict(frozen=True)

    error: ApiErrorBody


def _progress_percent(status: JobStatus, current_step: ProcessingStep | None) -> int:
    if status is JobStatus.CREATED:
        return 0
    if status is JobStatus.VALIDATING:
        return 5
    if status is JobStatus.QUEUED:
        return 10
    if status is JobStatus.SUCCEEDED:
        return 100
    if status in {JobStatus.FAILED, JobStatus.CANCELED}:
        return _RUNNING_STEP_PROGRESS.get(current_step, 0) if current_step is not None else 0
    if current_step is None:
        return 15
    return _RUNNING_STEP_PROGRESS.get(current_step, 15)


_RUNNING_STEP_PROGRESS: dict[ProcessingStep, int] = {
    ProcessingStep.WAITING_FOR_WORKER: 10,
    ProcessingStep.ACQUIRING_SENTINEL: 25,
    ProcessingStep.ALIGNING_INPUTS: 40,
    ProcessingStep.PREPROCESSING: 40,
    ProcessingStep.BUILDING_INPUT_STACK: 55,
    ProcessingStep.INFERENCING: 70,
    ProcessingStep.QUALITY_CHECK: 85,
    ProcessingStep.EXPORTING_ARTIFACTS: 95,
    ProcessingStep.COMPLETED: 100,
}


def _estimated_completion_at(updated_at: datetime, eta_seconds: float | None) -> datetime | None:
    if eta_seconds is None:
        return None
    return updated_at + timedelta(seconds=eta_seconds)


def _stage_percent(completed_units: int | None, total_units: int | None) -> int | None:
    if completed_units is None or total_units is None or total_units <= 0:
        return None
    progress = max(0.0, min(1.0, completed_units / total_units))
    return round(progress * 100)
