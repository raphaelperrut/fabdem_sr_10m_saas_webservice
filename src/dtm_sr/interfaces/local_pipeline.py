"""Local real-pipeline CLI orchestration without API, worker or UI coupling."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any
from urllib.parse import urlparse

from dtm_sr.application.artifacts import (
    DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
    build_sr_output_filename,
)
from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.application.processing import (
    DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
    DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
    MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
    TilePlanner,
    TilePlannerConfig,
)
from dtm_sr.application.workers.real_pipeline_execution import (
    RealPipelineExecutionConfig,
    RealPipelineExecutionRequest,
    RealPipelineExecutor,
    build_real_pipeline_reports,
    failure_reason_from_exception,
)
from dtm_sr.domain import AreaOfInterest, FailureReason, ProcessingStep
from dtm_sr.ml import DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE

RUN_CONFIG_FILENAME = "run_config.json"
FAILURE_REPORT_FILENAME = "failure_report.json"
REAL_LOCAL_PIPELINE_SCHEMA_VERSION = "real-local-pipeline.v1"
LOCAL_PIPELINE_JOB_ID = "local_real_pipeline"


class RealLocalPipelineStep(StrEnum):
    """Coarse-grained local pipeline steps for actionable failures."""

    VALIDATE_CONFIG = "validate_config"
    ACQUIRE_SENTINEL = "acquire_sentinel"
    READ_FABDEM = "read_fabdem"
    ALIGN_INPUTS = "align_inputs"
    BUILD_INPUT_STACK = "build_input_stack"
    RUN_MODEL = "run_model"
    EXPORT_OUTPUTS = "export_outputs"
    BUILD_QA_REPORTS = "build_qa_reports"


class RealLocalPipelineErrorCode(StrEnum):
    """Stable local-pipeline error codes for CLI and future worker mapping."""

    INVALID_CONFIG = "REAL_LOCAL_PIPELINE_INVALID_CONFIG"
    FABDEM_NOT_FOUND = "REAL_LOCAL_PIPELINE_FABDEM_NOT_FOUND"
    FABDEM_NOT_FILE = "REAL_LOCAL_PIPELINE_FABDEM_NOT_FILE"
    CHECKPOINT_NOT_FOUND = "REAL_LOCAL_PIPELINE_CHECKPOINT_NOT_FOUND"
    CHECKPOINT_NOT_FILE = "REAL_LOCAL_PIPELINE_CHECKPOINT_NOT_FILE"
    PIPELINE_FAILED = "REAL_LOCAL_PIPELINE_FAILED"
    REPORT_WRITE_FAILED = "REAL_LOCAL_PIPELINE_REPORT_WRITE_FAILED"


class RealLocalPipelineError(RuntimeError):
    """Coded local-pipeline failure with step, retryability and safe details."""

    def __init__(
        self,
        code: RealLocalPipelineErrorCode | str,
        step: RealLocalPipelineStep,
        message: str,
        details: Mapping[str, Any] | None = None,
        *,
        retryable: bool = False,
    ) -> None:
        self.code = code
        self.step = step
        self.message = message
        self.details = MappingProxyType(dict(details or {}))
        self.retryable = retryable
        code_value = code.value if isinstance(code, RealLocalPipelineErrorCode) else str(code)
        super().__init__(f"{code_value} at {step.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable error payload."""
        code_value = (
            self.code.value if isinstance(self.code, RealLocalPipelineErrorCode) else str(self.code)
        )
        return {
            "code": code_value,
            "step": self.step.value,
            "message": self.message,
            "details": dict(self.details),
            "retryable": self.retryable,
        }


@dataclass(frozen=True, slots=True)
class RealLocalPipelineConfig:
    """Configuration for one local real-pipeline execution."""

    fabdem_path: Path
    checkpoint_path: Path
    output_dir: Path
    device: str
    temporal_start: date
    temporal_end: date
    max_cloud_cover_percent: float
    stac_api_url: str
    stac_collection_id: str
    bbox: tuple[float, float, float, float] | None = None
    export_input_stack: bool = False
    dry_run: bool = False
    tile_size: int = 128
    tile_overlap: int = 16
    max_output_pixels: int | None = 25_000_000
    chunk_size_arc_minutes: float = DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES
    chunk_overlap_arc_seconds: float = DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS
    reference_dem_path: Path | None = None
    architecture: str = DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE

    @classmethod
    def from_values(
        cls,
        *,
        fabdem_path: str | Path,
        checkpoint_path: str | Path,
        output_dir: str | Path,
        device: str,
        temporal_start: str | date,
        temporal_end: str | date,
        max_cloud_cover_percent: float,
        stac_api_url: str,
        stac_collection_id: str,
        bbox: str | Sequence[float] | None = None,
        export_input_stack: bool = False,
        dry_run: bool = False,
        architecture: str = DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
        tile_size: int = 128,
        tile_overlap: int = 16,
        max_output_pixels: int | None = 25_000_000,
        chunk_size_arc_minutes: float = DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
        chunk_overlap_arc_seconds: float = DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
        reference_dem_path: str | Path | None = None,
    ) -> RealLocalPipelineConfig:
        """Build config while normalizing CLI primitive values."""
        return cls(
            fabdem_path=Path(fabdem_path),
            checkpoint_path=Path(checkpoint_path),
            output_dir=Path(output_dir),
            device=device,
            temporal_start=_parse_date(temporal_start, "temporal_start"),
            temporal_end=_parse_date(temporal_end, "temporal_end"),
            max_cloud_cover_percent=float(max_cloud_cover_percent),
            stac_api_url=stac_api_url,
            stac_collection_id=stac_collection_id,
            bbox=_parse_bbox(bbox),
            export_input_stack=export_input_stack,
            dry_run=dry_run,
            architecture=architecture,
            tile_size=int(tile_size),
            tile_overlap=int(tile_overlap),
            max_output_pixels=max_output_pixels,
            chunk_size_arc_minutes=float(chunk_size_arc_minutes),
            chunk_overlap_arc_seconds=float(chunk_overlap_arc_seconds),
            reference_dem_path=(
                Path(reference_dem_path) if reference_dem_path is not None else None
            ),
        )

    def as_dict(self) -> dict[str, Any]:
        """Return effective configuration as a stable JSON payload."""
        return {
            "schema_version": REAL_LOCAL_PIPELINE_SCHEMA_VERSION,
            "fabdem_path": str(self.fabdem_path),
            "checkpoint": str(self.checkpoint_path),
            "output_dir": str(self.output_dir),
            "device": self.device,
            "temporal_start": self.temporal_start.isoformat(),
            "temporal_end": self.temporal_end.isoformat(),
            "max_cloud_cover": self.max_cloud_cover_percent,
            "stac_api_url": self.stac_api_url,
            "stac_collection_id": self.stac_collection_id,
            "bbox": list(self.bbox) if self.bbox is not None else None,
            "export_input_stack": self.export_input_stack,
            "dry_run": self.dry_run,
            "architecture": self.architecture,
            "tile_size": self.tile_size,
            "tile_overlap": self.tile_overlap,
            "max_output_pixels": self.max_output_pixels,
            "chunk_size_arc_minutes": self.chunk_size_arc_minutes,
            "chunk_overlap_arc_seconds": self.chunk_overlap_arc_seconds,
            "reference_dem_path": (
                str(self.reference_dem_path) if self.reference_dem_path is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class RealLocalPipelineResult:
    """Serializable outcome for a local pipeline invocation."""

    status: str
    run_config_path: Path
    planned_steps: tuple[str, ...]
    output_dir: Path
    message: str
    artifacts: Mapping[str, str] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifacts", MappingProxyType(dict(self.artifacts)))
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable result payload."""
        return {
            "status": self.status,
            "run_config_path": str(self.run_config_path),
            "planned_steps": list(self.planned_steps),
            "output_dir": str(self.output_dir),
            "message": self.message,
            "artifacts": dict(self.artifacts),
            "metadata": dict(self.metadata),
        }


PLANNED_REAL_PIPELINE_STEPS: tuple[RealLocalPipelineStep, ...] = (
    RealLocalPipelineStep.VALIDATE_CONFIG,
    RealLocalPipelineStep.ACQUIRE_SENTINEL,
    RealLocalPipelineStep.READ_FABDEM,
    RealLocalPipelineStep.ALIGN_INPUTS,
    RealLocalPipelineStep.BUILD_INPUT_STACK,
    RealLocalPipelineStep.RUN_MODEL,
    RealLocalPipelineStep.EXPORT_OUTPUTS,
    RealLocalPipelineStep.BUILD_QA_REPORTS,
)


def run_real_local_pipeline(
    config: RealLocalPipelineConfig,
    *,
    executor: Any | None = None,
) -> RealLocalPipelineResult:
    """Validate and run, or dry-run, the local real-pipeline workflow."""
    _validate_config(config, require_existing_inputs=not config.dry_run)
    _ensure_output_dir(config.output_dir)
    run_config_path = _write_run_config(config)
    planned_steps = tuple(step.value for step in PLANNED_REAL_PIPELINE_STEPS)

    if config.dry_run:
        return RealLocalPipelineResult(
            status="dry_run",
            run_config_path=run_config_path,
            planned_steps=planned_steps,
            output_dir=config.output_dir,
            message=(
                "Configuration is valid for a dry run. Sentinel acquisition and model "
                "inference were intentionally skipped."
            ),
        )

    active_step: ProcessingStep | None = None
    try:
        active_executor = executor or _build_default_executor(config)

        def on_step_completed(step: ProcessingStep, _details: Mapping[str, Any]) -> None:
            nonlocal active_step
            active_step = step

        result = active_executor.execute(
            RealPipelineExecutionRequest(
                fabdem_path=config.fabdem_path,
                job_id=LOCAL_PIPELINE_JOB_ID,
                correlation_id="local-cli",
                stac_aoi_override=_bbox_override_aoi(config),
                processing_aoi_override=_bbox_override_aoi(config),
                reference_dem_path=config.reference_dem_path,
                output_filename=build_sr_output_filename(config.fabdem_path.name),
            ),
            on_step_completed=on_step_completed,
        )
        artifacts = _write_success_artifacts(config.output_dir, result)
    except Exception as exc:
        error = _local_pipeline_error_from_exception(exc, active_step)
        _write_failure_report(config.output_dir, error)
        raise error from exc

    return RealLocalPipelineResult(
        status="succeeded",
        run_config_path=run_config_path,
        planned_steps=planned_steps,
        output_dir=config.output_dir,
        message="Real local pipeline completed successfully without API, UI or worker.",
        artifacts={artifact_type: str(path) for artifact_type, path in artifacts.items()},
        metadata={
            "scene_id": result.scene.scene_id,
            "provider": result.scene.provider,
            "stac_aoi": list(result.stac_aoi.bounds),
            "stac_aoi_crs": result.stac_aoi.crs,
            "target_grid_crs": result.stack.target_grid.crs,
            "output_shape": result.model_output.shape,
            "processing_aoi": (
                list(result.processing_aoi.bounds) if result.processing_aoi is not None else None
            ),
            "cost_estimate": result.cost_estimate.as_dict(),
        },
    )


def _build_default_executor(config: RealLocalPipelineConfig) -> Any:
    from dtm_sr.application.processing import TiledSuperResolutionRunner
    from dtm_sr.application.processing.spatial_chunking import SpatialChunkPlannerConfig
    from dtm_sr.application.validation import OutputValidator
    from dtm_sr.infrastructure.providers import StacSentinelProvider, StacSentinelProviderConfig
    from dtm_sr.infrastructure.raster import (
        CogExporter,
        RasterioAoiToWgs84Transformer,
        RasterioChunkedRealPipelineExecutor,
        RasterioInputStackGeoTiffExporter,
        RasterioRealInputStackBuilder,
    )
    from dtm_sr.ml import PyTorchModelRunner
    from dtm_sr.ml.pytorch_model_runner import PyTorchModelRunnerConfig

    model = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=config.checkpoint_path,
            device=config.device,
            architecture=config.architecture,
        )
    )
    imagery_provider = StacSentinelProvider(
        StacSentinelProviderConfig(
            api_url=config.stac_api_url,
            collection_id=config.stac_collection_id,
            auth_token=os.getenv("STAC_AUTH_TOKEN") or None,
            provider_name=os.getenv("STAC_PROVIDER_NAME", "stac"),
            max_items=_positive_int_env("STAC_MAX_ITEMS", 5),
            timeout_seconds=_positive_float_env("STAC_TIMEOUT_SECONDS", 60.0),
        )
    )
    executor = RealPipelineExecutor(
        imagery_provider=imagery_provider,
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(
            model,
            planner=TilePlanner(
                TilePlannerConfig(tile_size=config.tile_size, overlap=config.tile_overlap)
            ),
        ),
        output_exporter=CogExporter(),
        output_validator=OutputValidator(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=RealPipelineExecutionConfig(
            temporal_start=config.temporal_start,
            temporal_end=config.temporal_end,
            max_cloud_cover_percent=config.max_cloud_cover_percent,
            export_input_stack=config.export_input_stack,
            max_output_pixels=config.max_output_pixels,
        ),
    )
    return RasterioChunkedRealPipelineExecutor(
        executor,
        planner_config=SpatialChunkPlannerConfig(
            chunk_size_arc_minutes=config.chunk_size_arc_minutes,
            overlap_arc_seconds=config.chunk_overlap_arc_seconds,
        ),
    )


def _write_success_artifacts(output_dir: Path, result: Any) -> dict[str, Path]:
    artifacts: dict[str, Path] = {}
    output_artifact = _write_local_artifact(
        output_dir=output_dir,
        artifact_type=DEFAULT_SR_OUTPUT_ARTIFACT_TYPE,
        filename=result.output_export.filename,
        content=result.output_export.content,
        content_type=result.output_export.content_type,
    )
    artifacts[DEFAULT_SR_OUTPUT_ARTIFACT_TYPE] = output_dir / result.output_export.filename

    input_stack_artifact: ArtifactMetadata | None = None
    if result.input_stack_export is not None:
        input_stack_artifact = _write_local_artifact(
            output_dir=output_dir,
            artifact_type="input_stack_10m",
            filename=result.input_stack_export.filename,
            content=result.input_stack_export.content,
            content_type=result.input_stack_export.content_type,
        )
        artifacts["input_stack_10m"] = output_dir / result.input_stack_export.filename

    reports = build_real_pipeline_reports(
        job_id=LOCAL_PIPELINE_JOB_ID,
        output_artifact=output_artifact,
        result=result,
        input_stack_artifact=input_stack_artifact,
        metadata_filename=f"{Path(result.output_export.filename).stem}_metadata.json",
        qa_report_filename=f"{Path(result.output_export.filename).stem}_qa_report.json",
    )
    metadata_path = output_dir / reports.metadata.filename
    metadata_path.write_bytes(reports.metadata.content)
    artifacts["metadata"] = metadata_path
    qa_path = output_dir / reports.qa_report.filename
    qa_path.write_bytes(reports.qa_report.content)
    artifacts["qa_report"] = qa_path
    return artifacts


def _write_local_artifact(
    *,
    output_dir: Path,
    artifact_type: str,
    filename: str,
    content: bytes,
    content_type: str,
) -> ArtifactMetadata:
    path = output_dir / filename
    path.write_bytes(content)
    return ArtifactMetadata(
        artifact_id=f"local_{artifact_type}",
        job_id=LOCAL_PIPELINE_JOB_ID,
        artifact_type=artifact_type,
        filename=filename,
        content_type=content_type,
        size_bytes=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        uri=path.resolve().as_uri(),
    )


def _bbox_override_aoi(config: RealLocalPipelineConfig) -> AreaOfInterest | None:
    if config.bbox is None:
        return None
    return AreaOfInterest(bounds=config.bbox, crs="EPSG:4326")


def _local_pipeline_error_from_exception(
    exc: Exception,
    active_step: ProcessingStep | None,
) -> RealLocalPipelineError:
    failure = failure_reason_from_exception(exc, active_step)
    step = _real_local_step_from_failure(failure, active_step)
    return RealLocalPipelineError(
        failure.code or RealLocalPipelineErrorCode.PIPELINE_FAILED,
        step,
        failure.message,
        failure.details,
        retryable=failure.retryable,
    )


def _real_local_step_from_failure(
    failure: FailureReason,
    active_step: ProcessingStep | None,
) -> RealLocalPipelineStep:
    raw_step = str(failure.details.get("step") or "")
    if active_step is not None:
        raw_step = active_step.value
    return _PROCESSING_TO_LOCAL_STEP.get(raw_step, RealLocalPipelineStep.RUN_MODEL)


_PROCESSING_TO_LOCAL_STEP: Mapping[str, RealLocalPipelineStep] = MappingProxyType(
    {
        ProcessingStep.ACQUIRING_SENTINEL.value: RealLocalPipelineStep.ACQUIRE_SENTINEL,
        ProcessingStep.ALIGNING_INPUTS.value: RealLocalPipelineStep.ALIGN_INPUTS,
        ProcessingStep.BUILDING_INPUT_STACK.value: RealLocalPipelineStep.BUILD_INPUT_STACK,
        ProcessingStep.INFERENCING.value: RealLocalPipelineStep.RUN_MODEL,
        ProcessingStep.QUALITY_CHECK.value: RealLocalPipelineStep.BUILD_QA_REPORTS,
        ProcessingStep.EXPORTING_ARTIFACTS.value: RealLocalPipelineStep.EXPORT_OUTPUTS,
    }
)


def _validate_config(
    config: RealLocalPipelineConfig,
    *,
    require_existing_inputs: bool,
) -> None:
    if not str(config.fabdem_path).strip():
        raise _invalid_config("FABDEM path must not be empty.", {"field": "fabdem_path"})
    if config.fabdem_path.suffix.lower() not in {".tif", ".tiff"}:
        raise _invalid_config(
            "FABDEM path must point to a GeoTIFF file.",
            {
                "field": "fabdem_path",
                "path": str(config.fabdem_path),
                "allowed_extensions": [".tif", ".tiff"],
            },
        )
    if not str(config.checkpoint_path).strip():
        raise _invalid_config("Checkpoint path must not be empty.", {"field": "checkpoint"})
    if not str(config.output_dir).strip():
        raise _invalid_config("Output directory must not be empty.", {"field": "output_dir"})
    if not config.device.strip():
        raise _invalid_config("Device must not be empty.", {"field": "device"})
    if config.tile_size <= 0:
        raise _invalid_config(
            "Tile size must be greater than zero.",
            {"field": "tile_size", "value": config.tile_size},
        )
    if config.tile_overlap < 0 or config.tile_overlap >= config.tile_size:
        raise _invalid_config(
            "Tile overlap must be non-negative and lower than tile size.",
            {
                "field": "tile_overlap",
                "tile_overlap": config.tile_overlap,
                "tile_size": config.tile_size,
            },
        )
    if config.max_output_pixels is not None and config.max_output_pixels <= 0:
        raise _invalid_config(
            "Max output pixels must be greater than zero or disabled with --allow-large-run.",
            {"field": "max_output_pixels", "value": config.max_output_pixels},
        )
    if config.chunk_size_arc_minutes <= 0:
        raise _invalid_config(
            "Spatial chunk size must be greater than zero.",
            {
                "field": "chunk_size_arc_minutes",
                "value": config.chunk_size_arc_minutes,
            },
        )
    if config.chunk_size_arc_minutes > MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES:
        raise _invalid_config(
            "Spatial chunk size must be at most 15 arc-minutes.",
            {
                "field": "chunk_size_arc_minutes",
                "value": config.chunk_size_arc_minutes,
                "max_chunk_size_arc_minutes": MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
            },
        )
    if config.chunk_overlap_arc_seconds < 0:
        raise _invalid_config(
            "Spatial chunk overlap must not be negative.",
            {
                "field": "chunk_overlap_arc_seconds",
                "value": config.chunk_overlap_arc_seconds,
            },
        )
    if config.temporal_start > config.temporal_end:
        raise _invalid_config(
            "Temporal start must be before or equal to temporal end.",
            {
                "temporal_start": config.temporal_start.isoformat(),
                "temporal_end": config.temporal_end.isoformat(),
            },
        )
    if not 0.0 <= config.max_cloud_cover_percent <= 100.0:
        raise _invalid_config(
            "Maximum cloud cover must be between 0 and 100 percent.",
            {"max_cloud_cover": config.max_cloud_cover_percent},
        )
    _validate_stac_settings(config)

    if require_existing_inputs:
        _validate_existing_file(
            config.checkpoint_path,
            missing_code=RealLocalPipelineErrorCode.CHECKPOINT_NOT_FOUND,
            not_file_code=RealLocalPipelineErrorCode.CHECKPOINT_NOT_FILE,
            path_label="checkpoint",
        )
        _validate_existing_file(
            config.fabdem_path,
            missing_code=RealLocalPipelineErrorCode.FABDEM_NOT_FOUND,
            not_file_code=RealLocalPipelineErrorCode.FABDEM_NOT_FILE,
            path_label="fabdem_path",
        )
        if config.reference_dem_path is not None:
            _validate_existing_file(
                config.reference_dem_path,
                missing_code=RealLocalPipelineErrorCode.FABDEM_NOT_FOUND,
                not_file_code=RealLocalPipelineErrorCode.FABDEM_NOT_FILE,
                path_label="reference_dem_path",
            )


def _validate_stac_settings(config: RealLocalPipelineConfig) -> None:
    parsed = urlparse(config.stac_api_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise _invalid_config(
            "STAC API URL must be an absolute HTTP(S) URL.",
            {"field": "stac_api_url", "value": config.stac_api_url},
        )
    if not config.stac_collection_id.strip():
        raise _invalid_config(
            "STAC collection id must not be empty.",
            {"field": "stac_collection_id"},
        )


def _validate_existing_file(
    path: Path,
    *,
    missing_code: RealLocalPipelineErrorCode,
    not_file_code: RealLocalPipelineErrorCode,
    path_label: str,
) -> None:
    resolved = path.expanduser().resolve()
    if not resolved.exists():
        raise RealLocalPipelineError(
            missing_code,
            RealLocalPipelineStep.VALIDATE_CONFIG,
            f"Required {path_label} file was not found.",
            {path_label: str(resolved)},
            retryable=False,
        )
    if not resolved.is_file():
        raise RealLocalPipelineError(
            not_file_code,
            RealLocalPipelineStep.VALIDATE_CONFIG,
            f"Configured {path_label} path is not a file.",
            {path_label: str(resolved)},
            retryable=False,
        )


def _parse_date(value: str | date, field_name: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise _invalid_config(
            "Date values must use YYYY-MM-DD format.",
            {"field": field_name, "value": value},
        ) from exc


def _parse_bbox(value: str | Sequence[float] | None) -> tuple[float, float, float, float] | None:
    if value is None:
        return None
    if isinstance(value, str):
        parts = [part.strip() for part in value.split(",")]
        if len(parts) != 4:
            raise _invalid_config(
                "Bounding box must contain four comma-separated numbers.",
                {"field": "bbox", "value": value},
            )
        try:
            bbox = (float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]))
        except ValueError as exc:
            raise _invalid_config(
                "Bounding box values must be numeric.",
                {"field": "bbox", "value": value},
            ) from exc
    else:
        if len(value) != 4:
            raise _invalid_config(
                "Bounding box must contain four numeric values.",
                {"field": "bbox", "value": list(value)},
            )
        bbox_values = tuple(value)
        bbox = (
            float(bbox_values[0]),
            float(bbox_values[1]),
            float(bbox_values[2]),
            float(bbox_values[3]),
        )

    min_x, min_y, max_x, max_y = bbox
    if min_x >= max_x or min_y >= max_y:
        raise _invalid_config(
            "Bounding box min coordinates must be lower than max coordinates.",
            {"field": "bbox", "value": list(bbox)},
        )
    if not (-180.0 <= min_x <= 180.0 and -180.0 <= max_x <= 180.0):
        raise _invalid_config(
            "Bounding box longitude values must be between -180 and 180.",
            {"field": "bbox", "value": list(bbox)},
        )
    if not (-90.0 <= min_y <= 90.0 and -90.0 <= max_y <= 90.0):
        raise _invalid_config(
            "Bounding box latitude values must be between -90 and 90.",
            {"field": "bbox", "value": list(bbox)},
        )
    return (min_x, min_y, max_x, max_y)


def _invalid_config(message: str, details: Mapping[str, Any]) -> RealLocalPipelineError:
    return RealLocalPipelineError(
        RealLocalPipelineErrorCode.INVALID_CONFIG,
        RealLocalPipelineStep.VALIDATE_CONFIG,
        message,
        details,
        retryable=False,
    )


def _ensure_output_dir(output_dir: Path) -> None:
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RealLocalPipelineError(
            RealLocalPipelineErrorCode.REPORT_WRITE_FAILED,
            RealLocalPipelineStep.VALIDATE_CONFIG,
            "Unable to create output directory.",
            {"output_dir": str(output_dir)},
            retryable=False,
        ) from exc


def _write_run_config(config: RealLocalPipelineConfig) -> Path:
    run_config_path = config.output_dir / RUN_CONFIG_FILENAME
    payload = {
        "schema_version": REAL_LOCAL_PIPELINE_SCHEMA_VERSION,
        "status": "dry_run" if config.dry_run else "running",
        "config": config.as_dict(),
        "planned_steps": [step.value for step in PLANNED_REAL_PIPELINE_STEPS],
        "notes": [
            "Dry-run mode validates configuration and writes this file without network calls.",
            "Full mode executes the shared real pipeline executor used by the local worker.",
        ],
    }
    _write_json(run_config_path, payload)
    return run_config_path


def _write_failure_report(output_dir: Path, error: RealLocalPipelineError) -> Path:
    failure_path = output_dir / FAILURE_REPORT_FILENAME
    _write_json(
        failure_path,
        {
            "schema_version": REAL_LOCAL_PIPELINE_SCHEMA_VERSION,
            "status": "failed",
            "failure": error.as_dict(),
        },
    )
    return failure_path


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    try:
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError as exc:
        raise RealLocalPipelineError(
            RealLocalPipelineErrorCode.REPORT_WRITE_FAILED,
            RealLocalPipelineStep.VALIDATE_CONFIG,
            "Unable to write local pipeline report.",
            {"path": str(path)},
            retryable=False,
        ) from exc


def _positive_int_env(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return default
    return value if value > 0 else default


def _positive_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = float(raw_value)
    except ValueError:
        return default
    return value if value > 0 else default


__all__ = [
    "FAILURE_REPORT_FILENAME",
    "PLANNED_REAL_PIPELINE_STEPS",
    "REAL_LOCAL_PIPELINE_SCHEMA_VERSION",
    "RUN_CONFIG_FILENAME",
    "RealLocalPipelineConfig",
    "RealLocalPipelineError",
    "RealLocalPipelineErrorCode",
    "RealLocalPipelineResult",
    "RealLocalPipelineStep",
    "run_real_local_pipeline",
]
