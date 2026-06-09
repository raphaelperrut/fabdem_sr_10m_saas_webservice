"""Local real-pipeline CLI orchestration without API, worker or UI coupling."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any
from urllib.parse import urlparse

from dtm_sr.ml import DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE

RUN_CONFIG_FILENAME = "run_config.json"
FAILURE_REPORT_FILENAME = "failure_report.json"
REAL_LOCAL_PIPELINE_SCHEMA_VERSION = "real-local-pipeline.v1"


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
    STEP_NOT_AVAILABLE = "REAL_LOCAL_PIPELINE_STEP_NOT_AVAILABLE"
    REPORT_WRITE_FAILED = "REAL_LOCAL_PIPELINE_REPORT_WRITE_FAILED"


class RealLocalPipelineError(RuntimeError):
    """Coded local-pipeline failure with step, retryability and safe details."""

    def __init__(
        self,
        code: RealLocalPipelineErrorCode,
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
        super().__init__(f"{code.value} at {step.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable error payload."""
        return {
            "code": self.code.value,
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
        }


@dataclass(frozen=True, slots=True)
class RealLocalPipelineResult:
    """Serializable outcome for a local pipeline invocation."""

    status: str
    run_config_path: Path
    planned_steps: tuple[str, ...]
    output_dir: Path
    message: str

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable result payload."""
        return {
            "status": self.status,
            "run_config_path": str(self.run_config_path),
            "planned_steps": list(self.planned_steps),
            "output_dir": str(self.output_dir),
            "message": self.message,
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


def run_real_local_pipeline(config: RealLocalPipelineConfig) -> RealLocalPipelineResult:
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

    failure = RealLocalPipelineError(
        RealLocalPipelineErrorCode.STEP_NOT_AVAILABLE,
        RealLocalPipelineStep.RUN_MODEL,
        (
            "Real raster alignment is available, but the standalone CLI full execution "
            "is not wired to Sentinel acquisition, model inference and artifact export yet. "
            "Use --dry-run for configuration checks or call RasterioRealInputStackBuilder "
            "from tests/manual harnesses until the worker/pipeline composition is connected."
        ),
        {
            "next_issue": "S13-I04",
            "run_config_path": str(run_config_path),
            "available_adapter": "dtm_sr.infrastructure.raster.RasterioRealInputStackBuilder",
            "blocked_steps": [
                RealLocalPipelineStep.ACQUIRE_SENTINEL.value,
                RealLocalPipelineStep.RUN_MODEL.value,
                RealLocalPipelineStep.EXPORT_OUTPUTS.value,
            ],
        },
        retryable=False,
    )
    _write_failure_report(config.output_dir, failure)
    raise failure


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
            bbox = (
                float(parts[0]),
                float(parts[1]),
                float(parts[2]),
                float(parts[3]),
            )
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
        "status": "dry_run" if config.dry_run else "validated",
        "config": config.as_dict(),
        "planned_steps": [step.value for step in PLANNED_REAL_PIPELINE_STEPS],
        "notes": [
            "Dry-run mode validates configuration and writes this file without network calls.",
            "Full real execution depends on S13-I03 FABDEM/Sentinel-2 alignment adapters.",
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
