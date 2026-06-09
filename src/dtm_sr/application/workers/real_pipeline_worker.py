"""Real local pipeline worker composed from application ports."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import (
    ArtifactMetadata,
    ArtifactStorage,
    InputStackExporter,
    JobRepository,
    ModelInput,
    ModelOutputExporter,
    ProviderError,
    SatelliteImageryProvider,
    SceneMetadata,
    SceneQuery,
)
from dtm_sr.application.processing import InputStack, TiledSuperResolutionRunner
from dtm_sr.application.qa import QAReportBuilder, QAReportRequest
from dtm_sr.application.validation import OutputValidationRequest, OutputValidator
from dtm_sr.application.workers.fake_worker import WorkerEventSink, WorkerLogEvent
from dtm_sr.domain import AreaOfInterest, FailureReason, JobId, JobStatus, ProcessingStep

DEFAULT_REAL_OUTPUT_ARTIFACT_TYPE = "fabdem_sr_10m"
DEFAULT_REAL_METADATA_ARTIFACT_TYPE = "metadata"
DEFAULT_REAL_QA_REPORT_ARTIFACT_TYPE = "qa_report"
DEFAULT_REAL_INPUT_STACK_ARTIFACT_TYPE = "input_stack_10m"
INPUT_RASTER_ARTIFACT_TYPE = "input_raster"


class RealInputStackBuilder(Protocol):
    """Port-like protocol for real FABDEM/Sentinel-2 stack builders."""

    def read_fabdem(self, path: Path) -> Any:
        """Read FABDEM and return a result exposing raster_spec and target_grid."""

    def align_sentinel2(self, *, scene: SceneMetadata, target_grid: Any) -> Any:
        """Align Sentinel-2 assets to the target grid."""

    def build_from_aligned(self, *, fabdem: Any, sentinel2: Any) -> Any:
        """Build the final input stack from already aligned inputs."""


class AoiToWgs84Transformer(Protocol):
    """Port-like protocol for converting raster AOI bounds to STAC WGS84 bounds."""

    def transform(self, aoi: AreaOfInterest) -> AreaOfInterest:
        """Return the AOI in EPSG:4326/CRS84 lon-lat bounds."""


class _RequireWgs84AoiTransformer:
    """Safe fallback that prevents silently sending projected coordinates to STAC."""

    def transform(self, aoi: AreaOfInterest) -> AreaOfInterest:
        crs = aoi.crs.strip().lower()
        if crs in {"epsg:4326", "ogc:crs84", "crs84"}:
            return AreaOfInterest(bounds=aoi.bounds, crs="EPSG:4326")
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "RealPipelineWorker requires an AOI transformer before querying STAC with "
            "projected FABDEM bounds.",
            {"source_crs": aoi.crs, "source_bounds": aoi.bounds, "target_crs": "EPSG:4326"},
            retryable=False,
        )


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


class RealPipelineWorker:
    """Consume queued jobs and run the real local DTM-SR processing pipeline.

    The worker is intentionally composed from ports and lightweight protocols.
    Concrete adapters for Rasterio, STAC, PyTorch and COG export are provided by
    the interface composition root, not by this application service.
    """

    def __init__(
        self,
        *,
        repository: JobRepository,
        storage: ArtifactStorage,
        imagery_provider: SatelliteImageryProvider,
        input_stack_builder: RealInputStackBuilder,
        tiled_runner: TiledSuperResolutionRunner,
        output_exporter: ModelOutputExporter,
        output_validator: OutputValidator | None = None,
        qa_report_builder: QAReportBuilder | None = None,
        input_stack_exporter: InputStackExporter | None = None,
        aoi_transformer: AoiToWgs84Transformer | None = None,
        config: RealPipelineWorkerConfig,
        event_sink: WorkerEventSink | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._imagery_provider = imagery_provider
        self._input_stack_builder = input_stack_builder
        self._tiled_runner = tiled_runner
        self._output_exporter = output_exporter
        self._output_validator = output_validator or OutputValidator()
        self._qa_report_builder = qa_report_builder or QAReportBuilder()
        self._input_stack_exporter = input_stack_exporter
        self._aoi_transformer = aoi_transformer or _RequireWgs84AoiTransformer()
        self._config = config
        self._event_sink = event_sink
        self._logger = logger or logging.getLogger("dtm_sr.worker.real_pipeline")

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

                active_step = ProcessingStep.ACQUIRING_SENTINEL
                fabdem = self._input_stack_builder.read_fabdem(fabdem_path)
                scene = self._fetch_scene(fabdem)
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {
                        "scene_id": scene.scene_id,
                        "provider": scene.provider,
                        "input_artifact_id": input_artifact.artifact_id,
                    },
                )

                active_step = ProcessingStep.ALIGNING_INPUTS
                sentinel2 = self._input_stack_builder.align_sentinel2(
                    scene=scene,
                    target_grid=fabdem.target_grid,
                )
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {"scene_id": scene.scene_id},
                )

                active_step = ProcessingStep.BUILDING_INPUT_STACK
                stack_result = self._input_stack_builder.build_from_aligned(
                    fabdem=fabdem,
                    sentinel2=sentinel2,
                )
                stack = _stack_from_result(stack_result)
                input_stack_artifact = self._export_input_stack_if_requested(job_id, stack)
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {
                        "stack_shape": stack.shape,
                        "input_stack_artifact_id": (
                            input_stack_artifact.artifact_id
                            if input_stack_artifact is not None
                            else None
                        ),
                    },
                )

                active_step = ProcessingStep.INFERENCING
                tiled_result = self._tiled_runner.predict(
                    ModelInput.from_stack(stack),
                    job_id=str(job_id),
                    correlation_id=resolved_correlation_id,
                )
                model_output = tiled_result.output
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {"tile_count": tiled_result.plan.tile_count},
                )

                active_step = ProcessingStep.QUALITY_CHECK
                validation_report = self._output_validator.validate(
                    OutputValidationRequest.from_model_output(
                        model_output,
                        expected_grid=stack.target_grid,
                    )
                )
                validation_report.raise_for_errors()
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {
                        "warning_count": len(validation_report.warnings),
                        "statistics": dict(validation_report.statistics),
                    },
                )

                active_step = ProcessingStep.EXPORTING_ARTIFACTS
                output_export = self._output_exporter.export(model_output)
                output_artifact = self._save_artifact(
                    job_id=job_id,
                    artifact_type=self._config.final_artifact_type,
                    filename=output_export.filename,
                    content=output_export.content,
                    content_type=output_export.content_type,
                )
                report_artifacts = self._build_and_save_reports(
                    job_id=job_id,
                    output_artifact=output_artifact,
                    model_output=model_output,
                    model_metadata=dict(model_output.metadata),
                    output_metadata=dict(output_export.metadata),
                    input_specs=_input_specs(stack_result),
                    input_statistics=_input_statistics(stack, input_stack_artifact),
                    scene=scene,
                    warnings=tuple(validation_report.warnings),
                    related_artifacts=tuple(
                        artifact for artifact in (input_stack_artifact,) if artifact is not None
                    ),
                )
                self._advance(
                    job_id,
                    active_step,
                    resolved_correlation_id,
                    {
                        "artifact_id": output_artifact.artifact_id,
                        "metadata_artifact_id": report_artifacts[0].artifact_id,
                        "qa_report_artifact_id": report_artifacts[1].artifact_id,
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

    def _fetch_scene(self, fabdem: Any) -> SceneMetadata:
        raster_spec = fabdem.raster_spec
        stac_aoi = self._aoi_transformer.transform(raster_spec.aoi)
        return self._imagery_provider.fetch_sentinel2(
            SceneQuery(
                aoi=stac_aoi,
                temporal_start=self._config.temporal_start,
                temporal_end=self._config.temporal_end,
                max_cloud_cover_percent=self._config.max_cloud_cover_percent,
            )
        )

    def _export_input_stack_if_requested(
        self,
        job_id: JobId,
        stack: InputStack,
    ) -> ArtifactMetadata | None:
        if not self._config.export_input_stack or self._input_stack_exporter is None:
            return None
        export = self._input_stack_exporter.export(stack)
        return self._save_artifact(
            job_id=job_id,
            artifact_type=self._config.input_stack_artifact_type,
            filename=export.filename,
            content=export.content,
            content_type=export.content_type,
        )

    def _build_and_save_reports(
        self,
        *,
        job_id: JobId,
        output_artifact: ArtifactMetadata,
        model_output: Any,
        model_metadata: Mapping[str, Any],
        output_metadata: Mapping[str, Any],
        input_specs: Mapping[str, Any],
        input_statistics: Mapping[str, Any],
        scene: SceneMetadata,
        warnings: Sequence[Any],
        related_artifacts: Sequence[ArtifactMetadata],
    ) -> tuple[ArtifactMetadata, ArtifactMetadata]:
        reports = self._qa_report_builder.build(
            QAReportRequest(
                job_id=str(job_id),
                output_artifact=output_artifact,
                model_output=model_output,
                model_metadata=model_metadata,
                input_specs=input_specs,
                input_statistics=input_statistics,
                output_metadata=output_metadata,
                sentinel_scenes=(scene,),
                warnings=warnings,
                related_artifacts=related_artifacts,
            )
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
        return metadata_artifact, qa_artifact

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
            job.fail(_failure_reason(exc, active_step))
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
        self._logger.info(
            "real_pipeline_worker_event",
            extra={"worker_event": log_event.as_dict()},
        )


def _stack_from_result(stack_result: Any) -> InputStack:
    stack = stack_result.stack
    if not isinstance(stack, InputStack):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            message="Real input stack builder returned an invalid stack result.",
            details={"actual_type": type(stack).__name__},
            retryable=False,
        )
    return stack


def _input_specs(stack_result: Any) -> dict[str, Any]:
    fabdem = stack_result.fabdem
    stack = stack_result.stack
    return {
        "raster_spec": {
            "crs": fabdem.raster_spec.crs,
            "bounds": fabdem.raster_spec.bounds,
            "resolution": fabdem.raster_spec.resolution,
            "width": fabdem.raster_spec.width,
            "height": fabdem.raster_spec.height,
        },
        "target_grid": {
            "crs": stack.target_grid.crs,
            "transform": stack.target_grid.transform,
            "resolution": stack.target_grid.resolution,
            "width": stack.target_grid.width,
            "height": stack.target_grid.height,
        },
        "channel_order": stack.channel_order,
        "stack_shape": stack.shape,
        "alignment_metadata": dict(getattr(stack_result, "metadata", {})),
    }


def _input_statistics(
    stack: InputStack,
    input_stack_artifact: ArtifactMetadata | None,
) -> dict[str, Any]:
    total_pixels = stack.target_grid.width * stack.target_grid.height
    invalid_pixels = sum(sum(1 for value in row if value) for row in stack.invalid_mask)
    return {
        "total_pixels": total_pixels,
        "invalid_pixels": invalid_pixels,
        "valid_pixels": total_pixels - invalid_pixels,
        "channel_count": len(stack.channels),
        "input_stack_artifact_id": (
            input_stack_artifact.artifact_id if input_stack_artifact is not None else None
        ),
    }


def _failure_reason(exc: Exception, active_step: ProcessingStep | None) -> FailureReason:
    step_value = active_step.value if active_step is not None else None
    if isinstance(exc, ProviderError):
        return FailureReason(
            code=exc.code.value,
            message=exc.message,
            retryable=exc.retryable,
            details={"step": step_value, **dict(exc.details)},
        )
    if isinstance(exc, ApplicationError):
        return FailureReason(
            code=exc.code.value,
            message=exc.message,
            retryable=exc.retryable,
            details={"step": step_value, **dict(exc.details)},
        )

    coded = _coded_failure_payload(exc)
    if coded is not None:
        details = dict(coded["details"])
        adapter_step = coded.get("adapter_step")
        if adapter_step is not None:
            details["adapter_step"] = adapter_step
        return FailureReason(
            code=str(coded["code"]),
            message=str(coded["message"]),
            retryable=bool(coded["retryable"]),
            details={"step": step_value, **details},
        )

    return FailureReason(
        code="REAL_PIPELINE_FAILED",
        message=str(exc),
        retryable=True,
        details={"step": step_value},
    )


def _coded_failure_payload(exc: Exception) -> dict[str, Any] | None:
    code = getattr(exc, "code", None)
    message = getattr(exc, "message", None)
    retryable = getattr(exc, "retryable", None)
    if code is None or message is None or retryable is None:
        return None
    details = getattr(exc, "details", {})
    step = getattr(exc, "step", None)
    return {
        "code": _enum_or_text(code),
        "message": str(message),
        "retryable": bool(retryable),
        "details": dict(details) if isinstance(details, Mapping) else {},
        "adapter_step": _enum_or_text(step) if step is not None else None,
    }


def _enum_or_text(value: object) -> str:
    raw_value = getattr(value, "value", value)
    return str(raw_value)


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
