"""Real local pipeline worker composed from application ports."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from dtm_sr.application.artifacts import (
    DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
    build_sr_output_filename,
    build_sr_report_filenames,
)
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

DEFAULT_REAL_OUTPUT_ARTIFACT_TYPE = DEFAULT_SR_OUTPUT_ARTIFACT_TYPE
DEFAULT_REAL_METADATA_ARTIFACT_TYPE = "metadata"
DEFAULT_REAL_QA_REPORT_ARTIFACT_TYPE = "qa_report"
DEFAULT_REAL_INPUT_STACK_ARTIFACT_TYPE = "input_stack_10m"
INPUT_RASTER_ARTIFACT_TYPE = "input_raster"
REFERENCE_DEM_ARTIFACT_TYPE = "reference_dem"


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
    reference_dem_artifact_type: str = REFERENCE_DEM_ARTIFACT_TYPE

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
        executor: Any | None = None,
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
            reference_artifact = self._find_reference_dem_artifact(job_id)
            with tempfile.TemporaryDirectory(prefix="dtm_sr_real_worker_") as temp_dir:
                fabdem_path = self._materialize_input_artifact(
                    job_id=job_id,
                    artifact=input_artifact,
                    temp_dir=Path(temp_dir),
                )
                reference_dem_path = (
                    self._materialize_reference_artifact(
                        job_id=job_id,
                        artifact=reference_artifact,
                        temp_dir=Path(temp_dir),
                    )
                    if reference_artifact is not None
                    else None
                )
                execution_config = _execution_config_for_job(
                    default_config=self._config.execution_config(),
                    input_artifact=input_artifact,
                )

                def on_step_completed(step: ProcessingStep, details: Mapping[str, Any]) -> None:
                    nonlocal active_step
                    active_step = step
                    self._advance(job_id, step, resolved_correlation_id, details)

                def on_progress(
                    step: ProcessingStep,
                    completed_units: int,
                    total_units: int,
                    details: Mapping[str, Any],
                ) -> None:
                    self._update_progress(
                        job_id,
                        step,
                        completed_units,
                        total_units,
                        resolved_correlation_id,
                        details,
                    )

                result = self._executor.execute(
                    RealPipelineExecutionRequest(
                        fabdem_path=fabdem_path,
                        job_id=str(job_id),
                        correlation_id=resolved_correlation_id,
                        execution_config_override=execution_config,
                        reference_dem_path=reference_dem_path,
                        output_filename=build_sr_output_filename(input_artifact.filename),
                    ),
                    on_step_completed=on_step_completed,
                    on_progress=on_progress,
                    should_cancel=lambda: self._is_canceled(job_id),
                )
                self._raise_if_canceled(job_id, resolved_correlation_id)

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
                    metadata_filename=build_sr_report_filenames(input_artifact.filename)[0],
                    qa_report_filename=build_sr_report_filenames(input_artifact.filename)[1],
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
        except ApplicationError as exc:
            if exc.code is ApplicationErrorCode.JOB_CANCELED:
                self._mark_canceled(job_id, resolved_correlation_id, active_step)
                return
            self._mark_failed(job_id, resolved_correlation_id, active_step, exc)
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
            message="Queued job does not have an input MDT raster artifact.",
            details={
                "job_id": str(job_id),
                "expected_artifact_type": self._config.input_artifact_type,
                "available_artifact_types": [artifact.artifact_type for artifact in artifacts],
            },
            retryable=False,
        )

    def _find_reference_dem_artifact(self, job_id: JobId) -> ArtifactMetadata | None:
        for artifact in self._repository.list_artifacts(job_id):
            if artifact.artifact_type == self._config.reference_dem_artifact_type:
                return artifact
        return None

    def _materialize_input_artifact(
        self,
        *,
        job_id: JobId,
        artifact: ArtifactMetadata,
        temp_dir: Path,
    ) -> Path:
        suffix = Path(artifact.filename).suffix or ".tif"
        path = temp_dir / f"input_mdt{suffix}"
        content = self._storage.load_bytes(job_id=str(job_id), artifact_id=artifact.artifact_id)
        path.write_bytes(content)
        return path

    def _materialize_reference_artifact(
        self,
        *,
        job_id: JobId,
        artifact: ArtifactMetadata,
        temp_dir: Path,
    ) -> Path:
        suffix = Path(artifact.filename).suffix or ".tif"
        path = temp_dir / f"reference_dem{suffix}"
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
        if job.status is JobStatus.CANCELED:
            raise ApplicationError(
                ApplicationErrorCode.JOB_CANCELED,
                "Job cancellation was requested.",
                {"job_id": str(job_id), "step": step.value},
                retryable=False,
            )
        if job.current_step is not step:
            job.advance_step(step)
        percent = max(job.progress_percent or 0, _progress_percent_for_step(step))
        job.update_progress(
            percent=percent,
            completed_units=_chunk_number(details),
            total_units=_chunk_count(details),
            message=_progress_message_for_step(step, details),
        )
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

    def _update_progress(
        self,
        job_id: JobId,
        step: ProcessingStep,
        completed_units: int,
        total_units: int,
        correlation_id: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        job = self._repository.get(job_id)
        if job.status is JobStatus.CANCELED:
            raise ApplicationError(
                ApplicationErrorCode.JOB_CANCELED,
                "Job cancellation was requested.",
                {"job_id": str(job_id), "step": step.value},
                retryable=False,
            )
        if job.status is not JobStatus.RUNNING:
            return
        operation = str((details or {}).get("progress_kind") or "tile")
        chunk_index = _optional_positive_int((details or {}).get("spatial_chunk_index"))
        chunk_count = _optional_positive_int((details or {}).get("spatial_chunk_count"))
        if operation == "spatial_chunk":
            percent = _inferencing_percent(completed_units, total_units)
            eta_completed_units = completed_units
            eta_total_units = total_units
            message = f"Pedaco {completed_units}/{total_units} concluido"
        elif chunk_index is not None and chunk_count is not None:
            global_completed_units = chunk_index * max(total_units, 1) + completed_units
            global_total_units = chunk_count * max(total_units, 1)
            percent = _inferencing_percent(global_completed_units, global_total_units)
            eta_completed_units = global_completed_units
            eta_total_units = global_total_units
            message = (
                f"Pedaco {chunk_index + 1}/{chunk_count} - "
                f"inferencia tile {completed_units}/{total_units}"
            )
        else:
            percent = _inferencing_percent(completed_units, total_units)
            eta_completed_units = completed_units
            eta_total_units = total_units
            message = f"Inferencia tile {completed_units}/{total_units}"
        percent = max(job.progress_percent or 0, percent)
        job.update_progress(
            percent=percent,
            completed_units=completed_units,
            total_units=total_units,
            eta_seconds=_eta_seconds(job.started_at, eta_completed_units, eta_total_units),
            message=message,
        )
        self._repository.save(job)
        self._emit(
            "job_progress_updated",
            job_id,
            correlation_id,
            job.status,
            step,
            "Real local pipeline updated progress.",
            {
                "completed_units": completed_units,
                "total_units": total_units,
                "percent": percent,
                **dict(details or {}),
            },
        )

    def _is_canceled(self, job_id: JobId) -> bool:
        try:
            return self._repository.get(job_id).status is JobStatus.CANCELED
        except Exception:
            return False

    def _raise_if_canceled(self, job_id: JobId, correlation_id: str) -> None:
        if not self._is_canceled(job_id):
            return
        raise ApplicationError(
            ApplicationErrorCode.JOB_CANCELED,
            "Job cancellation was requested.",
            {"job_id": str(job_id), "correlation_id": correlation_id},
            retryable=False,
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

    def _mark_canceled(
        self,
        job_id: JobId,
        correlation_id: str,
        active_step: ProcessingStep | None,
    ) -> None:
        job = self._repository.get(job_id)
        if not job.is_terminal:
            job.cancel()
            self._repository.save(job)
        self._emit(
            "job_canceled",
            job_id,
            correlation_id,
            JobStatus.CANCELED,
            active_step,
            "Real local pipeline stopped after cancellation request.",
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


def _progress_percent_for_step(step: ProcessingStep) -> int:
    return {
        ProcessingStep.VALIDATING_INPUT: 5,
        ProcessingStep.WAITING_FOR_WORKER: 10,
        ProcessingStep.ACQUIRING_SENTINEL: 25,
        ProcessingStep.ALIGNING_INPUTS: 40,
        ProcessingStep.PREPROCESSING: 40,
        ProcessingStep.BUILDING_INPUT_STACK: 55,
        ProcessingStep.INFERENCING: 70,
        ProcessingStep.QUALITY_CHECK: 85,
        ProcessingStep.EXPORTING_ARTIFACTS: 95,
        ProcessingStep.COMPLETED: 100,
    }.get(step, 15)


def _progress_message_for_step(
    step: ProcessingStep,
    details: Mapping[str, Any] | None = None,
) -> str:
    chunk_number = _chunk_number(details)
    chunk_count = _chunk_count(details)
    if chunk_number is not None and chunk_count is not None:
        return f"Pedaco {chunk_number}/{chunk_count}: {step.value.replace('_', ' ')}"
    return step.value.replace("_", " ")


def _inferencing_percent(completed_units: int, total_units: int) -> int:
    if total_units <= 0:
        return 70
    progress = max(0.0, min(1.0, completed_units / total_units))
    return min(85, 55 + round(progress * 30))


def _eta_seconds(
    started_at: datetime | None,
    completed_units: int,
    total_units: int,
) -> float | None:
    if completed_units <= 0:
        return None
    if total_units <= completed_units:
        return 0.0
    if started_at is None:
        return None
    elapsed = (datetime.now(UTC) - started_at).total_seconds()
    if elapsed <= 0:
        return None
    return max(0.0, (elapsed / completed_units) * (total_units - completed_units))


def _chunk_number(details: Mapping[str, Any] | None) -> int | None:
    if not details:
        return None
    explicit = _optional_positive_int(details.get("spatial_chunk_number"))
    if explicit is not None:
        return explicit
    index = _optional_positive_int(details.get("spatial_chunk_index"))
    if index is None:
        return None
    return index + 1


def _chunk_count(details: Mapping[str, Any] | None) -> int | None:
    if not details:
        return None
    return _optional_positive_int(details.get("spatial_chunk_count"))


def _optional_positive_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, float | str):
        try:
            parsed = int(value)
        except ValueError:
            return None
    else:
        return None
    return parsed if parsed >= 0 else None


def _execution_config_for_job(
    *,
    default_config: RealPipelineExecutionConfig,
    input_artifact: ArtifactMetadata,
) -> RealPipelineExecutionConfig:
    metadata = dict(input_artifact.metadata or {})
    sentinel = metadata.get("sentinel")
    sentinel = sentinel if isinstance(sentinel, Mapping) else {}
    dem = metadata.get("dem")
    dem = dem if isinstance(dem, Mapping) else {}

    temporal_start = _date_option(sentinel.get("temporal_start"), default_config.temporal_start)
    temporal_end = _date_option(sentinel.get("temporal_end"), default_config.temporal_end)
    max_cloud_cover = _float_option(
        sentinel.get("max_cloud_cover_percent"),
        default_config.max_cloud_cover_percent,
    )
    return RealPipelineExecutionConfig(
        temporal_start=temporal_start,
        temporal_end=temporal_end,
        max_cloud_cover_percent=max_cloud_cover,
        export_input_stack=default_config.export_input_stack,
        max_output_pixels=default_config.max_output_pixels,
        dem_vertical_scale=_float_option(
            dem.get("vertical_scale"), default_config.dem_vertical_scale
        ),
        dem_zero_is_nodata=bool(dem.get("zero_is_nodata", default_config.dem_zero_is_nodata)),
        output_precision_decimals=int(
            dem.get("output_precision_decimals", default_config.output_precision_decimals)
        ),
        max_abs_residual_m=_float_option(
            dem.get("max_abs_residual_m"), default_config.max_abs_residual_m
        ),
    )


def _date_option(value: object, fallback: date) -> date:
    if value is None:
        return fallback
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    return fallback


def _float_option(value: object, fallback: float) -> float:
    if value is None:
        return fallback
    if isinstance(value, int | float | str):
        return float(value)
    return fallback
