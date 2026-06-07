"""In-memory queue adapters for local and test execution."""

from __future__ import annotations

from dataclasses import dataclass

from dtm_sr.application.ports import JobQueue
from dtm_sr.application.workers import FakeJobWorker
from dtm_sr.domain import JobId


@dataclass(frozen=True, slots=True)
class QueuedJobMessage:
    """Recorded queue message for tests and local inspection."""

    job_id: str
    correlation_id: str


class InMemoryJobQueue(JobQueue):
    """Queue adapter that records messages without executing them."""

    def __init__(self) -> None:
        self._messages: list[QueuedJobMessage] = []

    def enqueue(self, job_id: JobId, *, correlation_id: str) -> None:
        """Record a queued job message."""
        self._messages.append(
            QueuedJobMessage(
                job_id=str(job_id),
                correlation_id=correlation_id,
            )
        )

    def messages(self) -> tuple[QueuedJobMessage, ...]:
        """Return queued messages without exposing mutable internals."""
        return tuple(self._messages)


class InlineJobQueue(JobQueue):
    """Queue adapter that runs the fake worker immediately for tests."""

    def __init__(self, worker: FakeJobWorker) -> None:
        self._worker = worker

    def enqueue(self, job_id: JobId, *, correlation_id: str) -> None:
        """Execute the fake worker synchronously."""
        self._worker.process(job_id, correlation_id=correlation_id)
