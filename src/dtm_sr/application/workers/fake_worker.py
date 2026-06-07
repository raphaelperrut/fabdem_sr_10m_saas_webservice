"""Deterministic fake worker used to prove the asynchronous lifecycle."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from dtm_sr.application.dtos import JobDTO
from dtm_sr.application.ports import JobRepository
from dtm_sr.domain import FailureReason, JobId, JobStatus, ProcessingStep

DEFAULT_FAKE_WORKER_STEPS: tuple[ProcessingStep, ...] = (
    ProcessingStep.PREPROCESSING,
    ProcessingStep.BUILDING_INPUT_STACK,
    ProcessingStep.INFERENCING,
    ProcessingStep.QUALITY_CHECK,
    ProcessingStep.EXPORTING_ARTIFACTS,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class WorkerLogEvent:
    """Structured lifecycle event emitted by workers."""

    event: str
    job_id: str
    correlation_id: str
    status: str
    step: str | None
    message: str
    timestamp: datetime = field(default_factory=_utcnow)
    details: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable log payload."""
        return {
            "event": self.event,
            "job_id": self.job_id,
            "correlation_id": self.correlation_id,
            "status": self.status,
            "step": self.step,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "details": dict(self.details),
        }


WorkerEventSink = Callable[[WorkerLogEvent], None]


class FakeJobWorker:
    """Small deterministic worker that simulates the future processing pipeline.

    The worker depends only on application ports and pure domain objects. It does
    not acquire satellite data, inspect rasters or run ML inference.
    """

    def __init__(
        self,
        repository: JobRepository,
        *,
        steps: Iterable[ProcessingStep] = DEFAULT_FAKE_WORKER_STEPS,
        event_sink: WorkerEventSink | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._repository = repository
        self._steps = tuple(steps)
        self._event_sink = event_sink
        self._logger = logger or logging.getLogger("dtm_sr.worker.fake")

    def process(
        self,
        job_id: JobId,
        *,
        correlation_id: str | None = None,
        fail_at: ProcessingStep | None = None,
    ) -> JobDTO:
        """Process a queued job through deterministic fake steps."""
        resolved_correlation_id = correlation_id or f"corr_{uuid4().hex}"
        active_step: ProcessingStep | None = None

        try:
            job = self._repository.get(job_id)
            if job.status is JobStatus.QUEUED:
                first_step = self._steps[0] if self._steps else ProcessingStep.QUALITY_CHECK
                job.start(first_step)
                active_step = first_step
                self._repository.save(job)
                self._emit(
                    "job_started",
                    job_id=job_id,
                    correlation_id=resolved_correlation_id,
                    status=job.status,
                    step=job.current_step,
                    message="Fake worker started job.",
                )

            for index, step in enumerate(self._steps):
                active_step = step
                job = self._repository.get(job_id)
                if index > 0:
                    job.advance_step(step)
                    self._repository.save(job)
                self._emit(
                    "job_step_completed",
                    job_id=job_id,
                    correlation_id=resolved_correlation_id,
                    status=job.status,
                    step=step,
                    message="Fake worker completed simulated step.",
                )
                if fail_at is step:
                    raise RuntimeError(f"Fake worker failed at step {step.value}.")

            job = self._repository.get(job_id)
            job.succeed()
            self._repository.save(job)
            self._emit(
                "job_succeeded",
                job_id=job_id,
                correlation_id=resolved_correlation_id,
                status=job.status,
                step=job.current_step,
                message="Fake worker completed job successfully.",
            )
        except Exception as exc:
            self._mark_failed(
                job_id,
                correlation_id=resolved_correlation_id,
                active_step=active_step,
                exc=exc,
            )

        return JobDTO.from_domain(self._repository.get(job_id))

    def _mark_failed(
        self,
        job_id: JobId,
        *,
        correlation_id: str,
        active_step: ProcessingStep | None,
        exc: Exception,
    ) -> None:
        job = self._repository.get(job_id)
        if not job.is_terminal:
            job.fail(
                FailureReason(
                    code="FAKE_WORKER_FAILED",
                    message=str(exc),
                    retryable=True,
                    details={"step": active_step.value if active_step is not None else None},
                )
            )
            self._repository.save(job)
        self._emit(
            "job_failed",
            job_id=job_id,
            correlation_id=correlation_id,
            status=JobStatus.FAILED,
            step=active_step,
            message="Fake worker marked job as failed.",
            details={"error": str(exc)},
        )

    def _emit(
        self,
        event: str,
        *,
        job_id: JobId,
        correlation_id: str,
        status: JobStatus,
        step: ProcessingStep | None,
        message: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        log_event = WorkerLogEvent(
            event=event,
            job_id=str(job_id),
            correlation_id=correlation_id,
            status=status.value,
            step=step.value if step is not None else None,
            message=message,
            details=details or {},
        )
        if self._event_sink is not None:
            self._event_sink(log_event)
        self._logger.info("fake_worker_event", extra={"worker_event": log_event.as_dict()})
