"""Pure job aggregate and state machine for asynchronous processing."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, ClassVar, Self
from uuid import uuid4

from dtm_sr.domain.errors import DomainError, DomainErrorCode


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_non_empty_text(value: str, field_name: str, code: DomainErrorCode) -> str:
    normalized = value.strip()
    if not normalized:
        raise DomainError(
            code,
            f"{field_name} must be a non-empty string.",
            {"field": field_name},
        )
    return normalized


class JobStatus(StrEnum):
    """Stable lifecycle states for asynchronous jobs."""

    CREATED = "created"
    VALIDATING = "validating"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class ProcessingStep(StrEnum):
    """Coarse processing steps exposed by the job domain."""

    VALIDATING_INPUT = "validating_input"
    WAITING_FOR_WORKER = "waiting_for_worker"
    ACQUIRING_SENTINEL = "acquiring_sentinel"
    ALIGNING_INPUTS = "aligning_inputs"
    PREPROCESSING = "preprocessing"
    BUILDING_INPUT_STACK = "building_input_stack"
    INFERENCING = "inferencing"
    QUALITY_CHECK = "quality_check"
    EXPORTING_ARTIFACTS = "exporting_artifacts"
    COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class JobId:
    """Stable job identifier value object."""

    value: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "value",
            _ensure_non_empty_text(self.value, "job_id", DomainErrorCode.INVALID_JOB_ID),
        )

    @classmethod
    def new(cls) -> Self:
        """Create a new opaque job identifier."""
        return cls(f"job_{uuid4().hex}")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class FailureReason:
    """Classified failure reason preserved by failed jobs."""

    code: str
    message: str
    retryable: bool = False
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "code",
            _ensure_non_empty_text(
                self.code,
                "failure_reason.code",
                DomainErrorCode.INVALID_FAILURE_REASON,
            ),
        )
        object.__setattr__(
            self,
            "message",
            _ensure_non_empty_text(
                self.message,
                "failure_reason.message",
                DomainErrorCode.INVALID_FAILURE_REASON,
            ),
        )
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for later interface mapping."""
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": dict(self.details),
        }


@dataclass(slots=True)
class Job:
    """Aggregate root that protects the job lifecycle state machine."""

    job_id: JobId
    status: JobStatus = JobStatus.CREATED
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    current_step: ProcessingStep | None = None
    failure_reason: FailureReason | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    progress_percent: int | None = None
    progress_completed_units: int | None = None
    progress_total_units: int | None = None
    eta_seconds: float | None = None
    progress_message: str | None = None

    _ALLOWED_TRANSITIONS: ClassVar[dict[JobStatus, frozenset[JobStatus]]] = {
        JobStatus.CREATED: frozenset({JobStatus.VALIDATING, JobStatus.CANCELED}),
        JobStatus.VALIDATING: frozenset({JobStatus.QUEUED, JobStatus.FAILED, JobStatus.CANCELED}),
        JobStatus.QUEUED: frozenset({JobStatus.RUNNING, JobStatus.FAILED, JobStatus.CANCELED}),
        JobStatus.RUNNING: frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELED}),
        JobStatus.SUCCEEDED: frozenset(),
        JobStatus.FAILED: frozenset(),
        JobStatus.CANCELED: frozenset(),
    }

    def __post_init__(self) -> None:
        if self.status is JobStatus.FAILED and self.failure_reason is None:
            raise DomainError(
                DomainErrorCode.MISSING_FAILURE_REASON,
                "Failed job must preserve a classified failure reason.",
                {"field": "failure_reason", "status": self.status.value},
            )
        if self.status is not JobStatus.FAILED and self.failure_reason is not None:
            raise DomainError(
                DomainErrorCode.INVALID_FAILURE_REASON,
                "failure_reason is only valid for failed jobs.",
                {"field": "failure_reason", "status": self.status.value},
            )

    @classmethod
    def create(cls, job_id: JobId | None = None, now: datetime | None = None) -> Self:
        """Create a new job in the initial state."""
        timestamp = now or _utcnow()
        return cls(
            job_id=job_id or JobId.new(),
            status=JobStatus.CREATED,
            created_at=timestamp,
            updated_at=timestamp,
        )

    @property
    def is_terminal(self) -> bool:
        return self.status in {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELED}

    def mark_validating(self, now: datetime | None = None) -> None:
        self._transition_to(
            JobStatus.VALIDATING,
            now=now,
            step=ProcessingStep.VALIDATING_INPUT,
        )

    def enqueue(self, now: datetime | None = None) -> None:
        self._transition_to(
            JobStatus.QUEUED,
            now=now,
            step=ProcessingStep.WAITING_FOR_WORKER,
        )

    def start(self, step: ProcessingStep, now: datetime | None = None) -> None:
        self._transition_to(JobStatus.RUNNING, now=now, step=step)

    def advance_step(self, step: ProcessingStep, now: datetime | None = None) -> None:
        if self.status is not JobStatus.RUNNING:
            raise self._invalid_transition_error(self.status, self.status)
        self.current_step = step
        self.updated_at = now or _utcnow()

    def update_progress(
        self,
        *,
        percent: int | None = None,
        completed_units: int | None = None,
        total_units: int | None = None,
        eta_seconds: float | None = None,
        message: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Record coarse job progress while preserving lifecycle invariants."""
        if self.is_terminal:
            raise self._invalid_transition_error(self.status, self.status)

        if percent is not None and not 0 <= percent <= 100:
            raise DomainError(
                DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
                "Job progress percent must be between 0 and 100.",
                {"job_id": str(self.job_id), "percent": percent},
            )
        if completed_units is not None and completed_units < 0:
            raise DomainError(
                DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
                "Job progress completed units must not be negative.",
                {"job_id": str(self.job_id), "completed_units": completed_units},
            )
        if total_units is not None and total_units <= 0:
            raise DomainError(
                DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
                "Job progress total units must be greater than zero.",
                {"job_id": str(self.job_id), "total_units": total_units},
            )
        if (
            completed_units is not None
            and total_units is not None
            and completed_units > total_units
        ):
            raise DomainError(
                DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
                "Job progress completed units cannot exceed total units.",
                {
                    "job_id": str(self.job_id),
                    "completed_units": completed_units,
                    "total_units": total_units,
                },
            )
        if eta_seconds is not None and eta_seconds < 0:
            raise DomainError(
                DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
                "Job ETA seconds must not be negative.",
                {"job_id": str(self.job_id), "eta_seconds": eta_seconds},
            )

        self.progress_percent = percent if percent is not None else self.progress_percent
        self.progress_completed_units = (
            completed_units if completed_units is not None else self.progress_completed_units
        )
        self.progress_total_units = (
            total_units if total_units is not None else self.progress_total_units
        )
        self.eta_seconds = eta_seconds
        self.progress_message = message if message is not None else self.progress_message
        self.updated_at = now or _utcnow()

    def succeed(self, now: datetime | None = None) -> None:
        self._transition_to(
            JobStatus.SUCCEEDED,
            now=now,
            step=ProcessingStep.COMPLETED,
        )

    def fail(self, reason: FailureReason | None, now: datetime | None = None) -> None:
        if reason is None:
            raise DomainError(
                DomainErrorCode.MISSING_FAILURE_REASON,
                "Failed job must preserve a classified failure reason.",
                {"field": "failure_reason", "status": JobStatus.FAILED.value},
            )
        self._transition_to(JobStatus.FAILED, now=now, failure_reason=reason)

    def cancel(self, now: datetime | None = None) -> None:
        self._transition_to(JobStatus.CANCELED, now=now)

    def retry(self, now: datetime | None = None) -> None:
        """Return a retryable failed job to the worker queue."""
        if (
            self.status is not JobStatus.FAILED
            or self.failure_reason is None
            or not self.failure_reason.retryable
        ):
            raise self._invalid_transition_error(self.status, JobStatus.QUEUED)
        timestamp = now or _utcnow()
        self.status = JobStatus.QUEUED
        self.updated_at = timestamp
        self.current_step = ProcessingStep.WAITING_FOR_WORKER
        self.failure_reason = None
        self.started_at = None
        self.completed_at = None
        self.progress_percent = 10
        self.progress_completed_units = None
        self.progress_total_units = None
        self.eta_seconds = None
        self.progress_message = "Retry queued; cached chunks will be reused."

    def _transition_to(
        self,
        next_status: JobStatus,
        *,
        now: datetime | None = None,
        step: ProcessingStep | None = None,
        failure_reason: FailureReason | None = None,
    ) -> None:
        if next_status not in self._ALLOWED_TRANSITIONS[self.status]:
            raise self._invalid_transition_error(self.status, next_status)

        if next_status is JobStatus.FAILED and failure_reason is None:
            raise DomainError(
                DomainErrorCode.MISSING_FAILURE_REASON,
                "Failed job must preserve a classified failure reason.",
                {"field": "failure_reason", "status": next_status.value},
            )
        if next_status is not JobStatus.FAILED and failure_reason is not None:
            raise DomainError(
                DomainErrorCode.INVALID_FAILURE_REASON,
                "failure_reason is only valid for failed jobs.",
                {"field": "failure_reason", "status": next_status.value},
            )

        timestamp = now or _utcnow()
        self.status = next_status
        self.updated_at = timestamp
        self.current_step = step or self.current_step
        self.failure_reason = failure_reason

        if next_status is JobStatus.RUNNING and self.started_at is None:
            self.started_at = timestamp
        if next_status in {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELED}:
            self.completed_at = timestamp
            if next_status is JobStatus.SUCCEEDED:
                self.progress_percent = 100
                self.eta_seconds = 0.0
            elif next_status is JobStatus.CANCELED:
                self.eta_seconds = None

    def _invalid_transition_error(
        self,
        current_status: JobStatus,
        next_status: JobStatus,
    ) -> DomainError:
        return DomainError(
            DomainErrorCode.INVALID_JOB_STATE_TRANSITION,
            f"Cannot transition job from {current_status.value} to {next_status.value}.",
            {
                "job_id": str(self.job_id),
                "current_status": current_status.value,
                "next_status": next_status.value,
            },
        )
