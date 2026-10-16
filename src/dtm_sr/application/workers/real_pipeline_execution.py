"""Shared real local pipeline execution service for CLI and worker adapters."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import (
    ArtifactMetadata,
    InputStackExporter,
    ModelInput,
    ModelOutput,
    ModelOutputExporter,
    ModelOutputExportResult,
    ProviderError,
    SceneMetadata,
    SceneQuery,
)
from dtm_sr.application.ports.input_stack_exporter import InputStackExportResult
from dtm_sr.application.ports.satellite_imagery import SatelliteImageryProvider
from dtm_sr.application.processing import (
    InputStack,
    TiledInferenceResult,
    TiledSuperResolutionRunner,
)
from dtm_sr.application.processing.residual_acceptance import (
    DEFAULT_MAX_ABS_RESIDUAL_M,
    accepts_residual_contribution,
    is_absolute_dem_output,
)
from dtm_sr.application.qa import GeneratedQAReports, QAReportBuilder, QAReportRequest
from dtm_sr.application.validation import (
    OutputValidationReport,
    OutputValidationRequest,
    OutputValidator,
)
from dtm_sr.domain import AreaOfInterest, FailureReason, ProcessingStep


class RealInputStackBuilder(Protocol):
    """Port-like protocol for real FABDEM/Sentinel-2 stack builders."""

    def read_fabdem(
        self,
        path: Path,
        *,
        processing_aoi: AreaOfInterest | None = None,
        vertical_scale: float = 1.0,
        zero_is_nodata: bool = False,
    ) -> Any:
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
            "Real pipeline execution requires an AOI transformer before querying STAC with "
            "projected FABDEM bounds.",
            {"source_crs": aoi.crs, "source_bounds": aoi.bounds, "target_crs": "EPSG:4326"},
            retryable=False,
        )


@dataclass(frozen=True, slots=True)
class RealPipelineCostEstimate:
    """Estimated resource cost for one real pipeline target grid."""

    target_grid_width: int
    target_grid_height: int
    target_pixel_count: int
    channel_count: int
    estimated_output_bytes: int
    estimated_input_stack_bytes: int
    export_input_stack: bool

    @property
    def estimated_total_bytes(self) -> int:
        """Return rough disk footprint before compression and temporary overhead."""
        return self.estimated_output_bytes + self.estimated_input_stack_bytes

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable estimate."""
        return {
            "target_grid_width": self.target_grid_width,
            "target_grid_height": self.target_grid_height,
            "target_pixel_count": self.target_pixel_count,
            "channel_count": self.channel_count,
            "estimated_output_bytes": self.estimated_output_bytes,
            "estimated_input_stack_bytes": self.estimated_input_stack_bytes,
            "estimated_total_bytes": self.estimated_total_bytes,
            "export_input_stack": self.export_input_stack,
        }


@dataclass(frozen=True, slots=True)
class RealPipelineExecutionConfig:
    """Configuration for shared real-pipeline execution."""

    temporal_start: Any
    temporal_end: Any
    max_cloud_cover_percent: float = 30.0
    export_input_stack: bool = False
    max_output_pixels: int | None = None
    dem_vertical_scale: float = 1.0
    dem_zero_is_nodata: bool = False
    output_precision_decimals: int = 2
    max_abs_residual_m: float = DEFAULT_MAX_ABS_RESIDUAL_M

    def __post_init__(self) -> None:
        if self.temporal_start > self.temporal_end:
            raise ValueError("temporal_start must be before or equal to temporal_end.")
        if not 0.0 <= float(self.max_cloud_cover_percent) <= 100.0:
            raise ValueError("max_cloud_cover_percent must be between 0 and 100.")
        if self.max_output_pixels is not None and self.max_output_pixels <= 0:
            raise ValueError("max_output_pixels must be greater than zero when configured.")
        if (
            not math.isfinite(float(self.dem_vertical_scale))
            or float(self.dem_vertical_scale) <= 0.0
        ):
            raise ValueError("dem_vertical_scale must be a finite value greater than zero.")
        if not 0 <= self.output_precision_decimals <= 6:
            raise ValueError("output_precision_decimals must be between zero and six.")
        if self.max_abs_residual_m <= 0:
            raise ValueError("max_abs_residual_m must be greater than zero.")


@dataclass(frozen=True, slots=True)
class RealPipelineExecutionRequest:
    """Inputs for one shared real-pipeline execution."""

    fabdem_path: Path
    job_id: str
    correlation_id: str
    stac_aoi_override: AreaOfInterest | None = None
    processing_aoi_override: AreaOfInterest | None = None
    execution_config_override: RealPipelineExecutionConfig | None = None
    reference_dem_path: Path | None = None
    output_filename: str | None = None


@dataclass(frozen=True, slots=True)
class RealPipelineExecutionResult:
    """Computed and exported artifacts before persistence to storage/filesystem."""

    scene: SceneMetadata
    fabdem: Any
    sentinel2: Any
    stack_result: Any
    stack: InputStack
    tiled_result: TiledInferenceResult
    model_output: ModelOutput
    validation_report: OutputValidationReport
    output_export: ModelOutputExportResult
    input_stack_export: InputStackExportResult | None
    stac_aoi: AreaOfInterest
    processing_aoi: AreaOfInterest | None
    cost_estimate: RealPipelineCostEstimate


RealPipelineStepCallback = Callable[[ProcessingStep, Mapping[str, Any]], None]
RealPipelineProgressCallback = Callable[[ProcessingStep, int, int, Mapping[str, Any]], None]
CancellationCheck = Callable[[], bool]
RealPipelineDiagnosticObserver = Callable[[str, Mapping[str, Any]], None]


class RealPipelineExecutor:
    """Run the shared real local pipeline without knowing persistence concerns.

    Worker and CLI adapters use this service to avoid divergent implementations
    of FABDEM reading, STAC querying, raster alignment, stack building, inference,
    validation and export.
    """

    def __init__(
        self,
        *,
        imagery_provider: SatelliteImageryProvider,
        input_stack_builder: RealInputStackBuilder,
        tiled_runner: TiledSuperResolutionRunner,
        output_exporter: ModelOutputExporter,
        output_validator: OutputValidator | None = None,
        input_stack_exporter: InputStackExporter | None = None,
        aoi_transformer: AoiToWgs84Transformer | None = None,
        config: RealPipelineExecutionConfig,
        diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
    ) -> None:
        self._imagery_provider = imagery_provider
        self._input_stack_builder = input_stack_builder
        self._tiled_runner = tiled_runner
        self._output_exporter = output_exporter
        self._output_validator = output_validator or OutputValidator()
        self._input_stack_exporter = input_stack_exporter
        self._aoi_transformer = aoi_transformer or _RequireWgs84AoiTransformer()
        self._config = config
        self._diagnostic_observer = diagnostic_observer

    def execute(
        self,
        request: RealPipelineExecutionRequest,
        *,
        on_step_completed: RealPipelineStepCallback | None = None,
        on_progress: RealPipelineProgressCallback | None = None,
        should_cancel: CancellationCheck | None = None,
    ) -> RealPipelineExecutionResult:
        """Execute the real pipeline and return generated artifacts in memory."""
        execution_config = request.execution_config_override or self._config
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        fabdem = self._input_stack_builder.read_fabdem(
            request.fabdem_path,
            processing_aoi=request.processing_aoi_override,
            vertical_scale=execution_config.dem_vertical_scale,
            zero_is_nodata=execution_config.dem_zero_is_nodata,
        )
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        cost_estimate = _estimate_cost(
            fabdem.target_grid,
            export_input_stack=execution_config.export_input_stack,
        )
        self._ensure_within_cost_limits(cost_estimate, execution_config)
        stac_aoi = self._resolve_stac_aoi(fabdem=fabdem, override=request.stac_aoi_override)
        self._notify(
            on_step_completed,
            ProcessingStep.ACQUIRING_SENTINEL,
            {"stac_aoi": stac_aoi.bounds, "stac_aoi_crs": stac_aoi.crs},
        )
        scene = self._imagery_provider.fetch_sentinel2(
            SceneQuery(
                aoi=stac_aoi,
                temporal_start=execution_config.temporal_start,
                temporal_end=execution_config.temporal_end,
                max_cloud_cover_percent=execution_config.max_cloud_cover_percent,
            )
        )
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        self._notify(
            on_step_completed,
            ProcessingStep.ACQUIRING_SENTINEL,
            {"scene_id": scene.scene_id, "provider": scene.provider, "stac_aoi": stac_aoi.bounds},
        )

        sentinel2 = self._input_stack_builder.align_sentinel2(
            scene=scene,
            target_grid=fabdem.target_grid,
        )
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        self._notify(
            on_step_completed,
            ProcessingStep.ALIGNING_INPUTS,
            {"scene_id": scene.scene_id},
        )

        stack_result = self._input_stack_builder.build_from_aligned(
            fabdem=fabdem,
            sentinel2=sentinel2,
        )
        stack = stack_from_result(stack_result)
        if self._diagnostic_observer is not None:
            self._diagnostic_observer(
                "input_stack",
                {"request": request, "scene": scene, "stack_result": stack_result},
            )
        input_stack_export = self._export_input_stack_if_requested(stack, execution_config)
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        self._notify(
            on_step_completed,
            ProcessingStep.BUILDING_INPUT_STACK,
            {
                "stack_shape": stack.shape,
                "input_stack_exported": input_stack_export is not None,
                "cost_estimate": cost_estimate.as_dict(),
            },
        )

        tiled_result = self._tiled_runner.predict(
            ModelInput.from_stack(stack),
            max_abs_residual_m=execution_config.max_abs_residual_m,
            job_id=request.job_id,
            correlation_id=request.correlation_id,
            on_tile_completed=(
                lambda completed, total, window: self._notify_progress(
                    on_progress,
                    ProcessingStep.INFERENCING,
                    completed,
                    total,
                    {
                        "tile_index": window.index,
                        "tile_count": total,
                        "estimated_tile_memory_bytes": window.estimated_memory_bytes,
                    },
                )
            ),
            should_cancel=should_cancel,
        )
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        raw_model_output = tiled_result.output
        model_output = finalize_residual_model_output(
            stack=stack,
            raw_output=raw_model_output,
            output_precision_decimals=execution_config.output_precision_decimals,
            max_abs_residual_m=execution_config.max_abs_residual_m,
            diagnostic_observer=self._diagnostic_observer,
        )
        if self._diagnostic_observer is not None:
            self._diagnostic_observer("tiled_result", {"result": tiled_result})
        self._notify(
            on_step_completed,
            ProcessingStep.INFERENCING,
            {
                "tile_count": tiled_result.plan.tile_count,
                "output_semantics": model_output.metadata.get("output_semantics"),
            },
        )

        validation_report = self._output_validator.validate(
            OutputValidationRequest.from_model_output(
                model_output,
                expected_grid=stack.target_grid,
                invalid_mask=stack.invalid_mask,
                nodata_value=-9999.0,
            )
        )
        validation_report.raise_for_errors()
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        self._notify(
            on_step_completed,
            ProcessingStep.QUALITY_CHECK,
            {
                "warning_count": len(validation_report.warnings),
                "statistics": dict(validation_report.statistics),
            },
        )

        output_export = self._output_exporter.export(
            model_output,
            filename=request.output_filename,
        )
        if self._diagnostic_observer is not None:
            self._diagnostic_observer(
                "local_export", {"output": model_output, "export": output_export}
            )
        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        self._notify(
            on_step_completed,
            ProcessingStep.EXPORTING_ARTIFACTS,
            {"filename": output_export.filename},
        )

        return RealPipelineExecutionResult(
            scene=scene,
            fabdem=fabdem,
            sentinel2=sentinel2,
            stack_result=stack_result,
            stack=stack,
            tiled_result=tiled_result,
            model_output=model_output,
            validation_report=validation_report,
            output_export=output_export,
            input_stack_export=input_stack_export,
            stac_aoi=stac_aoi,
            processing_aoi=request.processing_aoi_override,
            cost_estimate=cost_estimate,
        )

    def _ensure_within_cost_limits(
        self,
        estimate: RealPipelineCostEstimate,
        execution_config: RealPipelineExecutionConfig,
    ) -> None:
        max_output_pixels = execution_config.max_output_pixels
        if max_output_pixels is None or estimate.target_pixel_count <= max_output_pixels:
            return
        raise ApplicationError(
            ApplicationErrorCode.QUOTA_EXCEEDED,
            "Estimated output grid exceeds the configured local processing pixel limit.",
            {
                "target_pixel_count": estimate.target_pixel_count,
                "max_output_pixels": max_output_pixels,
                "target_grid_width": estimate.target_grid_width,
                "target_grid_height": estimate.target_grid_height,
                "estimated_total_bytes": estimate.estimated_total_bytes,
                "hint": (
                    "Use --bbox to process a smaller AOI or --allow-large-run "
                    "for an explicit full-tile run."
                ),
            },
            retryable=False,
        )

    def _resolve_stac_aoi(
        self,
        *,
        fabdem: Any,
        override: AreaOfInterest | None,
    ) -> AreaOfInterest:
        if override is not None:
            if override.crs.strip().lower() not in {"epsg:4326", "ogc:crs84", "crs84"}:
                raise ApplicationError(
                    ApplicationErrorCode.INVALID_REQUEST,
                    (
                        "Real pipeline bbox override must be provided in EPSG:4326/CRS84 "
                        "lon-lat order."
                    ),
                    {"aoi_crs": override.crs, "bounds": override.bounds},
                    retryable=False,
                )
            return AreaOfInterest(bounds=override.bounds, crs="EPSG:4326")
        raster_spec = fabdem.raster_spec
        return self._aoi_transformer.transform(raster_spec.aoi)

    def _export_input_stack_if_requested(
        self,
        stack: InputStack,
        execution_config: RealPipelineExecutionConfig,
    ) -> InputStackExportResult | None:
        if not execution_config.export_input_stack or self._input_stack_exporter is None:
            return None
        return self._input_stack_exporter.export(stack)

    @staticmethod
    def _notify(
        callback: RealPipelineStepCallback | None,
        step: ProcessingStep,
        details: Mapping[str, Any],
    ) -> None:
        if callback is not None:
            callback(step, details)

    @staticmethod
    def _notify_progress(
        callback: RealPipelineProgressCallback | None,
        step: ProcessingStep,
        completed_units: int,
        total_units: int,
        details: Mapping[str, Any],
    ) -> None:
        if callback is not None:
            callback(step, completed_units, total_units, details)


def finalize_residual_model_output(
    *,
    stack: InputStack,
    raw_output: ModelOutput,
    output_precision_decimals: int = 2,
    max_abs_residual_m: float = DEFAULT_MAX_ABS_RESIDUAL_M,
    diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
) -> ModelOutput:
    """Convert model residual output into a final DEM in meters.

    The DeepDEM/FABDEM/Sentinel-2 v0 contract declares a single residual output
    channel. Real model runners therefore emit a residual correction grid, while
    the final user artifact must be an absolute DEM/DTM grid in meters. The CI
    fake model already emits an absolute DEM and is kept as a pass-through to
    preserve deterministic legacy tests.
    """
    if _is_absolute_dem_output(raw_output):
        return raw_output

    dem_base = _stack_channel_values(stack, "dem_base")
    residual = raw_output.values
    rejected_residual_count = 0
    nodata_count = 0
    rows: list[tuple[float, ...]] = []
    applied_rows: list[tuple[float, ...]] = []
    unrounded_rows: list[tuple[float, ...]] = []
    accepted_rows: list[tuple[bool, ...]] = []
    rejected_rows: list[tuple[bool, ...]] = []
    for row_index, (base_row, residual_row) in enumerate(zip(dem_base, residual, strict=True)):
        output_row: list[float] = []
        applied_row: list[float] = []
        unrounded_row: list[float] = []
        accepted_row: list[bool] = []
        rejected_row: list[bool] = []
        for col_index, (base_value, residual_value) in enumerate(
            zip(base_row, residual_row, strict=True)
        ):
            if stack.invalid_mask[row_index][col_index]:
                output_row.append(-9999.0)
                nodata_count += 1
                if diagnostic_observer is not None:
                    applied_row.append(0.0)
                    unrounded_row.append(float("nan"))
                    accepted_row.append(False)
                    rejected_row.append(False)
                continue
            correction = float(residual_value)
            rejected = False
            if not accepts_residual_contribution(correction, max_abs_residual_m):
                correction = 0.0
                rejected_residual_count += 1
                rejected = True
            composed = float(base_value) + correction
            output_row.append(round(composed, output_precision_decimals))
            if diagnostic_observer is not None:
                applied_row.append(correction)
                unrounded_row.append(composed)
                accepted_row.append(not rejected)
                rejected_row.append(rejected)
        rows.append(tuple(output_row))
        if diagnostic_observer is not None:
            applied_rows.append(tuple(applied_row))
            unrounded_rows.append(tuple(unrounded_row))
            accepted_rows.append(tuple(accepted_row))
            rejected_rows.append(tuple(rejected_row))
    values = tuple(rows)
    if diagnostic_observer is not None:
        diagnostic_observer(
            "local_composition",
            {
                "grid": stack.target_grid,
                "B_current": dem_base,
                "P_candidate": residual,
                "A_local": tuple(applied_rows),
                "U": tuple(unrounded_rows),
                "C_rounded": values,
                "accepted": tuple(accepted_rows),
                "rejected": tuple(rejected_rows),
                "source_invalid": stack.invalid_mask,
                "threshold_m": max_abs_residual_m,
                "rounding_decimals": output_precision_decimals,
                "rounding_dtype": "Python float",
            },
        )
    raw_stats = _grid_statistics(residual)
    final_stats = _grid_statistics(values)
    metadata = {
        **dict(raw_output.metadata),
        "raw_model_output_semantics": raw_output.metadata.get(
            "output_semantics",
            "residual_dem_meters",
        ),
        "output_semantics": "absolute_dem_meters",
        "postprocessing": {
            "operation": "dem_base_plus_model_residual",
            "base_channel": "dem_base",
            "residual_unit": "meter",
            "output_unit": "meter",
            "output_precision_decimals": output_precision_decimals,
            "max_abs_residual_m": max_abs_residual_m,
            "rejected_residual_pixel_count": rejected_residual_count,
            "nodata_pixel_count": nodata_count,
        },
        "raw_model_output_statistics": raw_stats,
        "final_model_output_statistics": final_stats,
    }
    return ModelOutput(
        model_id=raw_output.model_id,
        model_version=raw_output.model_version,
        target_grid=raw_output.target_grid,
        values=values,
        metadata=metadata,
    )


def _is_absolute_dem_output(output: ModelOutput) -> bool:
    return is_absolute_dem_output(output)


def _stack_channel_values(stack: InputStack, channel_name: str) -> tuple[tuple[float, ...], ...]:
    try:
        channel_index = stack.channel_order.index(channel_name)
    except ValueError as exc:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Required stack channel for model output post-processing is missing.",
            {"channel": channel_name, "channel_order": stack.channel_order},
            retryable=False,
        ) from exc
    return tuple(tuple(float(value) for value in row) for row in stack.values[channel_index])


def _grid_statistics(values: Any) -> dict[str, float | int]:
    count = 0
    mean = 0.0
    m2 = 0.0
    min_value: float | None = None
    max_value: float | None = None
    for row in values:
        for raw_value in row:
            value = float(raw_value)
            count += 1
            min_value = value if min_value is None else min(min_value, value)
            max_value = value if max_value is None else max(max_value, value)
            delta = value - mean
            mean += delta / count
            m2 += delta * (value - mean)
    variance = m2 / count if count else 0.0
    return {
        "count": count,
        "min": float(min_value if min_value is not None else 0.0),
        "max": float(max_value if max_value is not None else 0.0),
        "mean": mean,
        "std": variance**0.5,
    }


def stack_from_result(stack_result: Any) -> InputStack:
    """Extract and validate the InputStack returned by the real stack builder."""
    stack = stack_result.stack
    if not isinstance(stack, InputStack):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            message="Real input stack builder returned an invalid stack result.",
            details={"actual_type": type(stack).__name__},
            retryable=False,
        )
    return stack


def input_specs(stack_result: Any) -> dict[str, Any]:
    """Build deterministic input specs for metadata/QA reports."""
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


def input_statistics(
    stack: InputStack,
    input_stack_artifact: ArtifactMetadata | None,
) -> dict[str, Any]:
    """Build deterministic input statistics for metadata/QA reports."""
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


def build_real_pipeline_reports(
    *,
    job_id: str,
    output_artifact: ArtifactMetadata,
    result: RealPipelineExecutionResult,
    input_stack_artifact: ArtifactMetadata | None,
    qa_report_builder: QAReportBuilder | None = None,
    metadata_filename: str = "metadata.json",
    qa_report_filename: str = "qa_report.json",
) -> GeneratedQAReports:
    """Build metadata.json and qa_report.json for a real pipeline execution result."""
    builder = qa_report_builder or QAReportBuilder()
    return builder.build(
        QAReportRequest(
            job_id=job_id,
            output_artifact=output_artifact,
            model_output=result.model_output,
            model_metadata=dict(result.model_output.metadata),
            input_specs=input_specs(result.stack_result),
            input_statistics=input_statistics(result.stack, input_stack_artifact),
            output_metadata={
                **dict(result.output_export.metadata),
                "processing_aoi": (
                    {"bounds": result.processing_aoi.bounds, "crs": result.processing_aoi.crs}
                    if result.processing_aoi is not None
                    else None
                ),
                "cost_estimate": result.cost_estimate.as_dict(),
            },
            sentinel_scenes=(result.scene,),
            warnings=tuple(result.validation_report.warnings),
            related_artifacts=tuple(
                artifact for artifact in (input_stack_artifact,) if artifact is not None
            ),
            metadata_filename=metadata_filename,
            qa_report_filename=qa_report_filename,
        )
    )


def _estimate_cost(
    grid: Any,
    *,
    export_input_stack: bool,
    channel_count: int = 7,
    bytes_per_value: int = 4,
) -> RealPipelineCostEstimate:
    pixel_count = int(grid.width) * int(grid.height)
    output_bytes = pixel_count * bytes_per_value
    stack_bytes = pixel_count * channel_count * bytes_per_value if export_input_stack else 0
    return RealPipelineCostEstimate(
        target_grid_width=int(grid.width),
        target_grid_height=int(grid.height),
        target_pixel_count=pixel_count,
        channel_count=channel_count,
        estimated_output_bytes=output_bytes,
        estimated_input_stack_bytes=stack_bytes,
        export_input_stack=export_input_stack,
    )


def failure_reason_from_exception(
    exc: Exception,
    active_step: ProcessingStep | None,
) -> FailureReason:
    """Map real-pipeline exceptions to a classified failure reason."""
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
        message=str(exc).strip() or type(exc).__name__,
        retryable=True,
        details={"step": step_value, "exception_type": type(exc).__name__},
    )


def _raise_if_canceled(
    should_cancel: CancellationCheck | None,
    job_id: str,
    correlation_id: str,
) -> None:
    if should_cancel is None or not should_cancel():
        return
    raise ApplicationError(
        ApplicationErrorCode.JOB_CANCELED,
        "Job cancellation was requested.",
        {"job_id": job_id, "correlation_id": correlation_id},
        retryable=False,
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
    "RealInputStackBuilder",
    "RealPipelineCostEstimate",
    "RealPipelineExecutionConfig",
    "RealPipelineExecutionRequest",
    "RealPipelineExecutionResult",
    "RealPipelineExecutor",
    "RealPipelineProgressCallback",
    "RealPipelineStepCallback",
    "build_real_pipeline_reports",
    "failure_reason_from_exception",
    "finalize_residual_model_output",
    "input_specs",
    "input_statistics",
    "stack_from_result",
]
