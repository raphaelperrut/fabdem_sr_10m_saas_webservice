"""Tests for fake worker lifecycle and inline queue execution."""

from __future__ import annotations

import inspect

from dtm_sr.application.workers import FakeJobWorker, WorkerLogEvent
from dtm_sr.domain import Job, JobId, JobStatus, ProcessingStep
from dtm_sr.infrastructure.queue import InlineJobQueue, InMemoryJobQueue
from dtm_sr.infrastructure.repositories import InMemoryJobRepository


def queued_job(job_id: str) -> Job:
    job = Job.create(JobId(job_id))
    job.mark_validating()
    job.enqueue()
    return job


def test_worker_fake_completes_job() -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_worker_success")
    repository.save(queued_job(str(job_id)))
    events: list[WorkerLogEvent] = []

    result = FakeJobWorker(repository, event_sink=events.append).process(
        job_id,
        correlation_id="corr-success",
    )

    persisted = repository.get(job_id)
    assert result.status is JobStatus.SUCCEEDED
    assert persisted.status is JobStatus.SUCCEEDED
    assert persisted.current_step is ProcessingStep.COMPLETED
    assert persisted.started_at is not None
    assert persisted.completed_at is not None
    assert [event.event for event in events][0] == "job_started"
    assert events[-1].event == "job_succeeded"
    assert {event.correlation_id for event in events} == {"corr-success"}
    assert {event.job_id for event in events} == {str(job_id)}


def test_worker_fake_records_steps() -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_worker_steps")
    repository.save(queued_job(str(job_id)))
    events: list[WorkerLogEvent] = []
    steps = (ProcessingStep.PREPROCESSING, ProcessingStep.QUALITY_CHECK)

    FakeJobWorker(repository, steps=steps, event_sink=events.append).process(
        job_id,
        correlation_id="corr-steps",
    )

    step_events = [event for event in events if event.event == "job_step_completed"]
    assert [event.step for event in step_events] == [
        ProcessingStep.PREPROCESSING.value,
        ProcessingStep.QUALITY_CHECK.value,
    ]
    assert all(event.as_dict()["correlation_id"] == "corr-steps" for event in step_events)


def test_worker_failure_sets_failed_status() -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_worker_failure")
    repository.save(queued_job(str(job_id)))
    events: list[WorkerLogEvent] = []

    result = FakeJobWorker(repository, event_sink=events.append).process(
        job_id,
        correlation_id="corr-failure",
        fail_at=ProcessingStep.BUILDING_INPUT_STACK,
    )

    persisted = repository.get(job_id)
    assert result.status is JobStatus.FAILED
    assert persisted.status is JobStatus.FAILED
    assert persisted.failure_reason is not None
    assert persisted.failure_reason.code == "FAKE_WORKER_FAILED"
    assert persisted.failure_reason.retryable is True
    assert persisted.failure_reason.details["step"] == ProcessingStep.BUILDING_INPUT_STACK.value
    assert events[-1].event == "job_failed"
    assert events[-1].correlation_id == "corr-failure"


def test_inline_queue_runs_fake_worker_synchronously() -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_inline_queue")
    repository.save(queued_job(str(job_id)))
    events: list[WorkerLogEvent] = []
    queue = InlineJobQueue(FakeJobWorker(repository, event_sink=events.append))

    queue.enqueue(job_id, correlation_id="corr-inline")

    persisted = repository.get(job_id)
    assert persisted.status is JobStatus.SUCCEEDED
    assert events[-1].event == "job_succeeded"
    assert events[-1].correlation_id == "corr-inline"


def test_in_memory_queue_records_messages_without_running_worker() -> None:
    queue = InMemoryJobQueue()

    queue.enqueue(JobId("job_queue_record"), correlation_id="corr-record")

    assert queue.messages()[0].job_id == "job_queue_record"
    assert queue.messages()[0].correlation_id == "corr-record"


def test_fake_worker_has_no_heavy_geospatial_or_ml_imports() -> None:
    source = inspect.getsource(FakeJobWorker)

    assert "rasterio" not in source.lower()
    assert "torch" not in source.lower()
    assert "sentinel" not in source.lower()
