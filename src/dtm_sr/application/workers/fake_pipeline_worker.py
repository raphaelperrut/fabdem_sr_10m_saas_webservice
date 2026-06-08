"""End-to-end fake worker pipeline for deterministic smoke inference."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import uuid4

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import (
    ArtifactStorage,
    BandAsset,
    JobRepository,
    ModelInput,
    ModelOutputExporter,
    ProviderError,
    SatelliteImageryProvider,
    SceneMetadata,
    SceneQuery,
    SuperResolutionModel,
)
from dtm_sr.application.processing import (
    AlignedBandData,
    NDVICalculator,
    StackBuilder,
    StackBuilderRequest,
)
from dtm_sr.application.validation import OutputValidationRequest, OutputValidator
from dtm_sr.application.workers.fake_worker import WorkerEventSink, WorkerLogEvent
from dtm_sr.domain import (
    AreaOfInterest,
    FailureReason,
    GridSpec,
    JobId,
    JobStatus,
    ProcessingStep,
    RasterSpec,
)

Number = int | float
NumericRowInput = Sequence[Number]
NumericGridInput = Sequence[NumericRowInput]
BoolGrid = tuple[tuple[bool, ...], ...]

DEFAULT_FAKE_OUTPUT_ARTIFACT_TYPE = "fake_super_resolution_output"
DEFAULT_FAKE_OUTPUT_FILENAME = "fabdem_sr_10m_fake.asc"


@dataclass(frozen=True, slots=True)
class FakePipelineWorkerInput:
    """Inputs required to run the deterministic fake end-to-end pipeline."""

    job_id: JobId
    raster_spec: RasterSpec
    target_grid: GridSpec
    dem_base: NumericGridInput
    aoi: AreaOfInterest
    temporal_start: date
    temporal_end: date
    max_cloud_cover_percent: float = 10.0


@dataclass(frozen=True, slots=True)
class FakePipelineWorkerConfig:
    """Configuration for fake pipeline artifact registration."""

    output_artifact_type: str = DEFAULT_FAKE_OUTPUT_ARTIFACT_TYPE
    output_filename: str = DEFAULT_FAKE_OUTPUT_FILENAME


class FakePipelineWorker:
    """Run the MVP E2E flow with fake imagery/model and deterministic artifacts.

    This worker is intentionally composed from application ports. It does not
    know FastAPI, databases, PyTorch or external satellite APIs. It proves that
    a queued job can pass through provider, stack, model and artifact stages
    before the real heavy adapters are introduced.
    """

    def __init__(
        self,
        *,
        repository: JobRepository,
        imagery_provider: SatelliteImageryProvider,
        stack_builder: StackBuilder,
        ndvi_calculator: NDVICalculator,
        model: SuperResolutionModel,
        output_exporter: ModelOutputExporter,
        storage: ArtifactStorage,
        output_validator: OutputValidator | None = None,
        config: FakePipelineWorkerConfig | None = None,
        event_sink: WorkerEventSink | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._repository = repository
        self._imagery_provider = imagery_provider
        self._stack_builder = stack_builder
        self._ndvi_calculator = ndvi_calculator
        self._model = model
        self._output_exporter = output_exporter
        self._storage = storage
        self._output_validator = output_validator or OutputValidator()
        self._config = config or FakePipelineWorkerConfig()
        self._event_sink = event_sink
        self._logger = logger or logging.getLogger("dtm_sr.worker.fake_pipeline")

    def process(
        self,
        command: FakePipelineWorkerInput,
        *,
        correlation_id: str | None = None,
    ) -> None:
        """Run the fake pipeline and persist status/artifact side effects."""
        resolved_correlation_id = correlation_id or f"corr_{uuid4().hex}"
        active_step: ProcessingStep | None = None

        try:
            self._ensure_running_job(command.job_id, resolved_correlation_id)

            active_step = ProcessingStep.ACQUIRING_SENTINEL
            scene = self._fetch_scene(command)
            self._advance(command.job_id, active_step, resolved_correlation_id)

            active_step = ProcessingStep.PREPROCESSING
            red = _aligned_band(scene.bands["B04"])
            green = _aligned_band(scene.bands["B03"])
            blue = _aligned_band(scene.bands["B02"])
            nir = _aligned_band(scene.bands["B08"])
            ndvi = self._ndvi_calculator.calculate(
                red=red.values,
                nir=nir.values,
                red_nodata_mask=red.invalid_mask,
                nir_nodata_mask=nir.invalid_mask,
            )
            self._advance(command.job_id, active_step, resolved_correlation_id)

            active_step = ProcessingStep.BUILDING_INPUT_STACK
            stack = self._stack_builder.build(
                StackBuilderRequest(
                    raster_spec=command.raster_spec,
                    target_grid=command.target_grid,
                    dem_base=command.dem_base,
                    red=red,
                    green=green,
                    blue=blue,
                    nir=nir,
                    ndvi=ndvi,
                )
            )
            self._advance(command.job_id, active_step, resolved_correlation_id)

            active_step = ProcessingStep.INFERENCING
            model_output = self._model.predict(ModelInput.from_stack(stack))
            self._advance(command.job_id, active_step, resolved_correlation_id)

            active_step = ProcessingStep.QUALITY_CHECK
            validation_report = self._output_validator.validate(
                OutputValidationRequest.from_model_output(
                    model_output,
                    expected_grid=command.target_grid,
                )
            )
            validation_report.raise_for_errors()
            self._advance(
                command.job_id,
                active_step,
                resolved_correlation_id,
                {
                    "warning_count": len(validation_report.warnings),
                    "statistics": dict(validation_report.statistics),
                },
            )

            active_step = ProcessingStep.EXPORTING_ARTIFACTS
            export = self._output_exporter.export(model_output)
            artifact = self._storage.save_bytes(
                job_id=str(command.job_id),
                artifact_type=self._config.output_artifact_type,
                filename=self._config.output_filename or export.filename,
                content=export.content,
                content_type=export.content_type,
            )
            self._repository.add_artifact(command.job_id, artifact)
            self._advance(
                command.job_id,
                active_step,
                resolved_correlation_id,
                {"artifact_id": artifact.artifact_id, "artifact_type": artifact.artifact_type},
            )

            job = self._repository.get(command.job_id)
            job.succeed()
            self._repository.save(job)
            self._emit(
                "job_succeeded",
                command.job_id,
                resolved_correlation_id,
                job.status,
                job.current_step,
                "Fake E2E pipeline completed successfully.",
            )
        except Exception as exc:
            self._mark_failed(command.job_id, resolved_correlation_id, active_step, exc)

    def _fetch_scene(self, command: FakePipelineWorkerInput) -> SceneMetadata:
        return self._imagery_provider.fetch_sentinel2(
            SceneQuery(
                aoi=command.aoi,
                temporal_start=command.temporal_start,
                temporal_end=command.temporal_end,
                max_cloud_cover_percent=command.max_cloud_cover_percent,
            )
        )

    def _ensure_running_job(self, job_id: JobId, correlation_id: str) -> None:
        job = self._repository.get(job_id)
        if job.status is JobStatus.CREATED:
            job.mark_validating()
            self._repository.save(job)
            self._emit(
                "job_validated",
                job_id,
                correlation_id,
                job.status,
                job.current_step,
                "Fake E2E pipeline validated initial job state.",
            )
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
                "Fake E2E pipeline started queued job.",
            )
            return

        if job.status is not JobStatus.RUNNING:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "Fake E2E pipeline can process only non-terminal queued jobs.",
                {"job_id": str(job_id), "status": job.status.value},
                retryable=False,
            )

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
            "Fake E2E pipeline completed step.",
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
            "Fake E2E pipeline marked job as failed.",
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
        self._logger.info("fake_pipeline_worker_event", extra={"worker_event": log_event.as_dict()})


def _aligned_band(asset: BandAsset) -> AlignedBandData:
    values = _grid_from_metadata(asset.metadata, asset.band_id)
    return AlignedBandData(
        asset=asset,
        values=values,
        invalid_mask=_nodata_mask(values, asset.nodata_value),
    )


def _grid_from_metadata(metadata: Mapping[str, Any], band_id: str) -> tuple[tuple[float, ...], ...]:
    raw_data = metadata.get("data")
    if not isinstance(raw_data, Sequence) or isinstance(raw_data, str | bytes):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Fake Sentinel fixture band metadata must include a numeric data grid.",
            {"band_id": band_id, "field": "metadata.data"},
            retryable=False,
        )

    rows: list[tuple[float, ...]] = []
    expected_width: int | None = None
    for row_index, raw_row in enumerate(raw_data):
        if not isinstance(raw_row, Sequence) or isinstance(raw_row, str | bytes):
            raise ApplicationError(
                ApplicationErrorCode.INVALID_INPUT_STACK,
                "Fake Sentinel fixture band data must be a rectangular numeric grid.",
                {"band_id": band_id, "row_index": row_index},
                retryable=False,
            )
        row = tuple(
            _as_float(value, band_id, row_index, col_index)
            for col_index, value in enumerate(raw_row)
        )
        if expected_width is None:
            expected_width = len(row)
        elif len(row) != expected_width:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_INPUT_STACK,
                "Fake Sentinel fixture band data must be rectangular.",
                {"band_id": band_id, "row_index": row_index},
                retryable=False,
            )
        rows.append(row)
    return tuple(rows)


def _as_float(value: object, band_id: str, row_index: int, col_index: int) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Fake Sentinel fixture band data must contain numeric values.",
            {"band_id": band_id, "row": row_index, "col": col_index},
            retryable=False,
        )
    return float(value)


def _nodata_mask(
    values: tuple[tuple[float, ...], ...],
    nodata_value: float | None,
) -> BoolGrid:
    if nodata_value is None:
        return tuple(tuple(False for _ in row) for row in values)
    return tuple(tuple(value == nodata_value for value in row) for row in values)


def _failure_reason(exc: Exception, active_step: ProcessingStep | None) -> FailureReason:
    if isinstance(exc, ProviderError):
        return FailureReason(
            code=exc.code.value,
            message=exc.message,
            retryable=exc.retryable,
            details={
                "step": active_step.value if active_step is not None else None,
                **dict(exc.details),
            },
        )
    if isinstance(exc, ApplicationError):
        return FailureReason(
            code=exc.code.value,
            message=exc.message,
            retryable=exc.retryable,
            details={
                "step": active_step.value if active_step is not None else None,
                **dict(exc.details),
            },
        )
    return FailureReason(
        code="FAKE_PIPELINE_FAILED",
        message=str(exc),
        retryable=True,
        details={"step": active_step.value if active_step is not None else None},
    )


__all__ = [
    "DEFAULT_FAKE_OUTPUT_ARTIFACT_TYPE",
    "DEFAULT_FAKE_OUTPUT_FILENAME",
    "FakePipelineWorker",
    "FakePipelineWorkerConfig",
    "FakePipelineWorkerInput",
]
