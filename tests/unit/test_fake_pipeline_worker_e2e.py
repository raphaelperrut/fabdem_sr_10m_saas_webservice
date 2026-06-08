"""Tests for the fake end-to-end pipeline worker."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from dtm_sr.application import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel
from dtm_sr.application.processing import NDVICalculator, StackBuilder
from dtm_sr.application.validation import OutputValidator
from dtm_sr.application.workers import FakePipelineWorker, FakePipelineWorkerInput, WorkerLogEvent
from dtm_sr.domain import AreaOfInterest, GridSpec, Job, JobId, JobStatus, NodataPolicy, RasterSpec
from dtm_sr.infrastructure.providers import FakeSentinelProvider
from dtm_sr.infrastructure.raster import AsciiGridModelOutputExporter
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.ml import FakeSuperResolutionModel


class WrongResolutionModel(SuperResolutionModel):
    """Model stub that emits an output on an inconsistent target grid."""

    def predict(self, model_input: ModelInput) -> ModelOutput:
        grid = model_input.target_grid
        wrong_grid = GridSpec(
            crs=grid.crs,
            transform=(20.0, 0.0, grid.transform[2], 0.0, -20.0, grid.transform[5]),
            width=grid.width,
            height=grid.height,
            resolution=(20.0, 20.0),
        )
        return ModelOutput(
            model_id="wrong-resolution-model",
            model_version="0.1.0",
            target_grid=wrong_grid,
            values=tuple(tuple(1.0 for _ in range(grid.width)) for _ in range(grid.height)),
        )


class FailingSuperResolutionModel(SuperResolutionModel):
    """Model stub that fails deterministically at inference time."""

    def predict(self, model_input: ModelInput) -> ModelOutput:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_MODEL_INPUT,
            "Fake model rejected the prepared stack.",
            {"shape": model_input.shape},
            retryable=False,
        )


def e2e_fake_pipeline_succeeds(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_fake_pipeline_success")
    job = Job.create(job_id)
    job.mark_validating()
    job.enqueue()
    repository.save(job)
    logs: list[WorkerLogEvent] = []
    worker = FakePipelineWorker(
        repository=repository,
        imagery_provider=FakeSentinelProvider.success(),
        stack_builder=StackBuilder(),
        ndvi_calculator=NDVICalculator(),
        model=FakeSuperResolutionModel(),
        output_exporter=AsciiGridModelOutputExporter(),
        storage=LocalArtifactStorage(tmp_path),
        event_sink=logs.append,
    )

    worker.process(_pipeline_input(job_id), correlation_id="corr_success")

    completed = repository.get(job_id)
    artifacts = repository.list_artifacts(job_id)

    assert completed.status is JobStatus.SUCCEEDED
    assert completed.failure_reason is None
    assert len(artifacts) == 1
    assert artifacts[0].artifact_type == "fake_super_resolution_output"
    assert artifacts[0].filename == "fabdem_sr_10m_fake.asc"
    assert (
        LocalArtifactStorage(tmp_path)
        .load_bytes(
            job_id=str(job_id),
            artifact_id=artifacts[0].artifact_id,
        )
        .startswith(b"ncols 4\nnrows 4\n")
    )
    assert {event.correlation_id for event in logs} == {"corr_success"}
    assert any(event.event == "job_succeeded" for event in logs)


def e2e_fake_pipeline_failure_marks_job_failed(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_fake_pipeline_failure")
    job = Job.create(job_id)
    job.mark_validating()
    job.enqueue()
    repository.save(job)
    worker = FakePipelineWorker(
        repository=repository,
        imagery_provider=FakeSentinelProvider.success(),
        stack_builder=StackBuilder(),
        ndvi_calculator=NDVICalculator(),
        model=FailingSuperResolutionModel(),
        output_exporter=AsciiGridModelOutputExporter(),
        storage=LocalArtifactStorage(tmp_path),
    )

    worker.process(_pipeline_input(job_id), correlation_id="corr_failure")

    failed = repository.get(job_id)

    assert failed.status is JobStatus.FAILED
    assert failed.failure_reason is not None
    assert failed.failure_reason.code == ApplicationErrorCode.INVALID_MODEL_INPUT.value
    assert failed.failure_reason.details["step"] == "inferencing"
    assert repository.list_artifacts(job_id) == ()


def test_e2e_fake_pipeline_succeeds(tmp_path: Path) -> None:
    e2e_fake_pipeline_succeeds(tmp_path)


def test_e2e_fake_pipeline_failure_marks_job_failed(tmp_path: Path) -> None:
    e2e_fake_pipeline_failure_marks_job_failed(tmp_path)


def test_e2e_fake_pipeline_invalid_output_marks_job_failed(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    job_id = JobId("job_fake_pipeline_invalid_output")
    job = Job.create(job_id)
    job.mark_validating()
    job.enqueue()
    repository.save(job)
    worker = FakePipelineWorker(
        repository=repository,
        imagery_provider=FakeSentinelProvider.success(),
        stack_builder=StackBuilder(),
        ndvi_calculator=NDVICalculator(),
        model=WrongResolutionModel(),
        output_exporter=AsciiGridModelOutputExporter(),
        storage=LocalArtifactStorage(tmp_path),
        output_validator=OutputValidator(),
    )

    worker.process(_pipeline_input(job_id), correlation_id="corr_invalid_output")

    failed = repository.get(job_id)

    assert failed.status is JobStatus.FAILED
    assert failed.failure_reason is not None
    assert failed.failure_reason.code == ApplicationErrorCode.INVALID_OUTPUT_RASTER.value
    assert failed.failure_reason.details["step"] == "quality_check"
    assert repository.list_artifacts(job_id) == ()


def _pipeline_input(job_id: JobId) -> FakePipelineWorkerInput:
    grid = _grid()
    return FakePipelineWorkerInput(
        job_id=job_id,
        raster_spec=RasterSpec(
            crs=grid.crs,
            transform=grid.transform,
            width=grid.width,
            height=grid.height,
            resolution=grid.resolution,
            bounds=(500000.0, 7499960.0, 500040.0, 7500000.0),
            nodata_policy=NodataPolicy(nodata_value=-9999.0, nodata_ratio=0.0),
        ),
        target_grid=grid,
        dem_base=(
            (100.0, 101.0, 102.0, 103.0),
            (104.0, 105.0, 106.0, 107.0),
            (108.0, 109.0, 110.0, 111.0),
            (112.0, 113.0, 114.0, 115.0),
        ),
        aoi=AreaOfInterest(
            bounds=(500000.0, 7499960.0, 500040.0, 7500000.0),
            crs="EPSG:31983",
        ),
        temporal_start=date(2024, 1, 1),
        temporal_end=date(2024, 1, 31),
    )


def _grid() -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 500000.0, 0.0, -10.0, 7500000.0),
        width=4,
        height=4,
        resolution=(10.0, 10.0),
    )
