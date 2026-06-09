"""Real local pipeline worker composed from application ports."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactMetadata, ArtifactStorage, JobRepository
from dtm_sr.application.qa import QAReportBuilder
from dtm_sr.application.workers.fake_worker import WorkerEventSink, WorkerLogEvent
from dtm_sr.application.workers.real_pipeline_execution import (
    AoiToWgs84Transformer,
    RealInputStackBuilder,
    RealPipelineExecutionConfig,
    RealPipelineExecutionRequest,
    RealPipelineExecutor,
    build_real_pipeline_reports,
    failure_reason_from_exception,
)
from dtm_sr.domain import JobId, JobStatus, ProcessingStep

DEFAULT_REAL_OUTPUT_ARTIFACT_TYPE = "fabdem_sr_10m"
DEFAULT_REAL_METADATA_ARTIFACT_TYPE = "metadata"
DEFAULT_REAL_QA_REPORT_ARTIFACT_TYPE = "qa_report"
DEFAULT_REAL_INPUT_STACK_ARTIFACT_TYPE = "input_stack_10m"
INPUT_RASTER_ARTIFACT_TYPE = "input_raster"


@dataclass(frozen=True, slots=True)
class RealPipelineWorkerConfig:
    """Configuration for one real local worker execution."""

    temporal_start: date
    temporal_end: date
    max_cloud_cover_percent: float = 30.0
    export_input_stack: bool = False
    final_artifact_type: str = DEFAULT_REAL_OUTPUT_ARTIFACT_TYPE
    metadata_artifact_type: str = DEFAULT_REAL_METADATA_ARTIFACT_TYPE
    qa_report_artifact_type: str = DEFAULT_REAL_QA_REPORT_ARTIFACT_TYPE
    input_stack_artifact_type: str = DEFAULT_REAL_INPUT_STACK_ARTIFACT_TYPE
    input_artifact_type: str = INPUT_RASTER_ARTIFACT_TYPE

    def __post_init__(self) -> None:
        if self.temporal_start > self.temporal_end:
            raise ValueError("temporal_start must be before or equal to temporal_end.")
        if not 0.0 <= float(self.max_cloud_cover_percent) <= 100.0:
            raise ValueError("max_cloud_cover_percent must be between 0 and 100.")

    def execution_config(self) -> RealPipelineExecutionConfig:
        """Return the shared real-pipeline execution config."""
        return RealPipelineExecutionConfig(
            temporal_start=self.temporal_start,
            temporal_end=self.temporal_end,
            max_cloud_cover_percent=self.max_cloud_cover_percent,
            export_input_stack=self.export_input_stack,
        )


class RealPipelineWorker:
    """Consume queued jobs and run the real local DTM-SR processing pipeline.

    The worker owns job lifecycle and artifact storage only. The geospatial,
    STAC, inference, validation and export sequence is delegated to
    RealPipelineExecutor so CLI and worker cannot diverge.
    """

    def __init__(
        self,
        *,
        repository: JobRepository,
        storage: ArtifactStorage,
        imagery_provider: Any,
        input_stack_builder: RealInputStackBuilder,
        tiled_runner: Any,
        output_exporter: Any,
        output_validator: Any | None = None,
        qa_report_builder: QAReportBuilder | None = None,
        input_stack_exporter: Any | None = None,
        aoi_transformer: AoiToWgs84Transformer | None = None,
        executor: RealPipelineExecutor | None = None,
        config: RealPipelineWorkerConfig,
        event_sink: WorkerEventSink | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._config = config
        self._event_sink = event_sink
        self._logger = logger or logging.getLogger("dtm_sr.worker.real_pipeline")
        self._qa_report_builder = qa_report_builder or QAReportBuilder()
        self._executor = executor or RealPipelineExecutor(
            imagery_provider=imagery_provider,
            input_stack_builder=input_stack_builder,
            tiled_runner=tiled_runner,
            output_exporter=output_exporter,
            output_validator=output_validator,
            input_stack_exporter=input_stack_exporter,
            aoi_transformer=aoi_transformer,
            config=config.execution_config(),
        )

    def poll_once(self, *, limit: int = 1) -> tuple[JobId, ...]:
        """Process queued jobs from the repository once and return attempted ids."""
        jobs = self._repository.list_by_status(JobStatus.QUEUED, limit=limit)
        processed: list[JobId] = []
        for job in jobs:
            self.process(job.job_id, correlation_id=str(job.job_id))
            processed.append(job.job_id)
        return tuple(processed)

    def process(self, job_id: JobId, *, correlation_id: str | None = None) -> None:
        """Run one queued job through the real local pipeline."""
        resolved_correlation_id = correlation_id or f"corr_{uuid4().hex}"
        active_step: ProcessingStep | None = None

        try:
            self._ensure_running_job(job_id, resolved_correlation_id)
            input_artifact = self._find_input_raster_artifact(job_id)
            with tempfile.TemporaryDirectory(prefix="dtm_sr_real_worker_") as temp_dir:
                fabdem_path = self._materialize_input_artifact(
                    job_id=job_id,
                    artifact=input_artifact,
                    temp_dir=Path(temp_dir),
                )

                def on_step_completed(step: ProcessingStep, details: Mapping[str, Any]) -> None:
                    nonlocal active_step
                    active_step = step
                    self._advance(job_id, step, resolved_correlation_id, details)

                result = self._executor.execute(
                    RealPipelineExecutionRequest(
                        fabdem_path=fabdem_path,
                        job_id=str(job_id),
                        correlation_id=resolved_correlation_id,
                    ),
                    on_step_completed=on_step_completed,
                )

                output_artifact = self._save_artifact(
                    job_id=job_id,
                    artifact_type=self._config.final_artifact_type,
                    filename=result.output_export.filename,
                    content=result.output_export.content,
                    content_type=result.output_export.content_type,
                )
                input_stack_artifact = self._save_input_stack_if_present(job_id, result)
                reports = build_real_pipeline_reports(
                    job_id=str(job_id),
                    output_artifact=output_artifact,
                    result=result,
                    input_stack_artifact=input_stack_artifact,
                    qa_report_builder=self._qa_report_builder,
                )
                metadata_artifact = self._save_artifact(
                    job_id=job_id,
                    artifact_type=self._config.metadata_artifact_type,
                    filename=reports.metadata.filename,
                    content=reports.metadata.content,
                    content_type=reports.metadata.content_type,
                )
                qa_artifact = self._save_artifact(
                    job_id=job_id,
                    artifact_type=self._config.qa_report_artifact_type,
                    filename=reports.qa_report.filename,
                    content=reports.qa_report.content,
                    content_type=reports.qa_report.content_type,
                )
                self._advance(
                    job_id,
                    ProcessingStep.EXPORTING_ARTIFACTS,
                    resolved_correlation_id,
                    {
                        "artifact_id": output_artifact.artifact_id,
                        "metadata_artifact_id": metadata_artifact.artifact_id,
                        "qa_report_artifact_id": qa_artifact.artifact_id,
                    },
                )

            job = self._repository.get(job_id)
            job.succeed()
            self._repository.save(job)
            self._emit(
                "job_succeeded",
                job_id,
                resolved_correlation_id,
                job.status,
                job.current_step,
                "Real local pipeline completed successfully.",
            )
        except Exception as exc:
            self._mark_failed(job_id, resolved_correlation_id, active_step, exc)

    def _ensure_running_job(self, job_id: JobId, correlation_id: str) -> None:
        job = self._repository.get(job_id)
        if job.status is JobStatus.CREATED:
            job.mark_validating()
            self._repository.save(job)
            job = self._repository.get(job_id)
            job.enqueue()
            self._repository.save(job)
        elif job.status is JobStatus.VALIDATING:
            job.enqueue()
            self._repository.save(job)

        job = self._repository.get(job_id)
        if job.status is JobStatus.QUEUED:
            job.start(ProcessingStep.ACQUIRING_SENTINEL)
            self._repository.save(job)
            self._emit(
                "job_started",
                job_id,
                correlation_id,
                job.status,
                job.current_step,
                "Real local pipeline started queued job.",
            )
            return

        if job.status is not JobStatus.RUNNING:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                message="Real local pipeline can process only non-terminal queued jobs.",
                details={"job_id": str(job_id), "status": job.status.value},
                retryable=False,
            )

    def _find_input_raster_artifact(self, job_id: JobId) -> ArtifactMetadata:
        artifacts = self._repository.list_artifacts(job_id)
        for artifact in artifacts:
            if artifact.artifact_type == self._config.input_artifact_type:
                return artifact
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            message="Queued job does not have an input FABDEM raster artifact.",
            details={
                "job_id": str(job_id),
                "expected_artifact_type": self._config.input_artifact_type,
                "available_artifact_types": [artifact.artifact_type for artifact in artifacts],
            },
            retryable=False,
        )

    def _materialize_input_artifact(
        self,
        *,
        job_id: JobId,
        artifact: ArtifactMetadata,
        temp_dir: Path,
    ) -> Path:
        suffix = Path(artifact.filename).suffix or ".tif"
        path = temp_dir / f"input_fabdem{suffix}"
        content = self._storage.load_bytes(job_id=str(job_id), artifact_id=artifact.artifact_id)
        path.write_bytes(content)
        return path

    def _save_input_stack_if_present(self, job_id: JobId, result: Any) -> ArtifactMetadata | None:
        export = result.input_stack_export
        if export is None:
            return None
        return self._save_artifact(
            job_id=job_id,
            artifact_type=self._config.input_stack_artifact_type,
            filename=export.filename,
            content=export.content,
            content_type=export.content_type,
        )

    def _save_artifact(
        self,
        *,
        job_id: JobId,
        artifact_type: str,
        filename: str,
        content: bytes,
        content_type: str,
    ) -> ArtifactMetadata:
        artifact = self._storage.save_bytes(
            job_id=str(job_id),
            artifact_type=artifact_type,
            filename=filename,
            content=content,
            content_type=content_type,
        )
        self._repository.add_artifact(job_id, artifact)
        return artifact

    def _advance(
        self,
        job_id: JobId,
        step: ProcessingStep,
        correlation_id: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        job = self._repository.get(job_id)
        if job.current_step is not step:
            job.advance_step(step)
            self._repository.save(job)
        self._emit(
            "job_step_completed",
            job_id,
            correlation_id,
            job.status,
            step,
            "Real local pipeline completed step.",
            details,
        )

    def _mark_failed(
        self,
        job_id: JobId,
        correlation_id: str,
        active_step: ProcessingStep | None,
        exc: Exception,
    ) -> None:
        job = self._repository.get(job_id)
        if not job.is_terminal:
            job.fail(failure_reason_from_exception(exc, active_step))
            self._repository.save(job)
        self._emit(
            "job_failed",
            job_id,
            correlation_id,
            JobStatus.FAILED,
            active_step,
            "Real local pipeline marked job as failed.",
            {"error_type": type(exc).__name__, "error": str(exc)},
        )

    def _emit(
        self,
        event: str,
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
        self._logger.info("real_pipeline_worker_event", extra={"worker_event": log_event.as_dict()})


__all__ = [
    "AoiToWgs84Transformer",
    "DEFAULT_REAL_INPUT_STACK_ARTIFACT_TYPE",
    "DEFAULT_REAL_METADATA_ARTIFACT_TYPE",
    "DEFAULT_REAL_OUTPUT_ARTIFACT_TYPE",
    "DEFAULT_REAL_QA_REPORT_ARTIFACT_TYPE",
    "INPUT_RASTER_ARTIFACT_TYPE",
    "RealInputStackBuilder",
    "RealPipelineWorker",
    "RealPipelineWorkerConfig",
]
