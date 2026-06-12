"""Application DTOs returned by use cases."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.application.validation import InputValidationIssue
from dtm_sr.domain import FailureReason, Job, JobStatus, ProcessingStep


@dataclass(frozen=True, slots=True)
class FailureReasonDTO:
    """Serializable failure reason exposed by application use cases."""

    code: str
    message: str
    retryable: bool
    details: dict[str, Any]

    @classmethod
    def from_domain(cls, reason: FailureReason) -> FailureReasonDTO:
        """Build a DTO from the domain failure reason value object."""
        return cls(
            code=reason.code,
            message=reason.message,
            retryable=reason.retryable,
            details=dict(reason.details),
        )


@dataclass(frozen=True, slots=True)
class JobDTO:
    """Application representation of a job, independent from API schemas."""

    job_id: str
    status: JobStatus
    current_step: ProcessingStep | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_reason: FailureReasonDTO | None
    progress_percent: int | None = None
    progress_completed_units: int | None = None
    progress_total_units: int | None = None
    eta_seconds: float | None = None
    progress_message: str | None = None

    @classmethod
    def from_domain(cls, job: Job) -> JobDTO:
        """Build an immutable DTO from a domain aggregate."""
        return cls(
            job_id=str(job.job_id),
            status=job.status,
            current_step=job.current_step,
            created_at=job.created_at,
            updated_at=job.updated_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            failure_reason=(
                FailureReasonDTO.from_domain(job.failure_reason)
                if job.failure_reason is not None
                else None
            ),
            progress_percent=job.progress_percent,
            progress_completed_units=job.progress_completed_units,
            progress_total_units=job.progress_total_units,
            eta_seconds=job.eta_seconds,
            progress_message=job.progress_message,
        )


@dataclass(frozen=True, slots=True)
class ArtifactDTO:
    """Application representation of stored artifact metadata."""

    artifact_id: str
    job_id: str
    artifact_type: str
    filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    uri: str

    @classmethod
    def from_metadata(cls, metadata: ArtifactMetadata) -> ArtifactDTO:
        """Build an immutable DTO from artifact storage metadata."""
        return cls(
            artifact_id=metadata.artifact_id,
            job_id=metadata.job_id,
            artifact_type=metadata.artifact_type,
            filename=metadata.filename,
            content_type=metadata.content_type,
            size_bytes=metadata.size_bytes,
            checksum_sha256=metadata.checksum_sha256,
            uri=metadata.uri,
        )


@dataclass(frozen=True, slots=True)
class ValidationIssueDTO:
    """Application representation of an input validation warning or error."""

    code: str
    severity: str
    message: str
    details: dict[str, Any]

    @classmethod
    def from_validation_issue(cls, issue: InputValidationIssue) -> ValidationIssueDTO:
        """Build an immutable DTO from a validation issue."""
        return cls(
            code=issue.code.value,
            severity=issue.severity.value,
            message=issue.message,
            details=dict(issue.details),
        )


@dataclass(frozen=True, slots=True)
class JobCreationDTO:
    """Application result returned when a job is accepted for processing."""

    job: JobDTO
    warnings: tuple[ValidationIssueDTO, ...]
    input_artifact: ArtifactDTO


@dataclass(frozen=True, slots=True)
class ArtifactDownloadDTO:
    """Application result returned when an artifact is authorized for download."""

    artifact: ArtifactDTO
    content: bytes
