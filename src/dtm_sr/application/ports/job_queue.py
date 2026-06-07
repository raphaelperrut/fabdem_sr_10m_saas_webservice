"""Job queue port used to decouple HTTP requests from worker execution."""

from __future__ import annotations

from typing import Protocol

from dtm_sr.domain import JobId


class JobQueue(Protocol):
    """Application port for enqueueing asynchronous job work."""

    def enqueue(self, job_id: JobId, *, correlation_id: str) -> None:
        """Enqueue a job for later worker execution."""
