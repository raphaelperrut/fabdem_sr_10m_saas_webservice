"""Builders for versioned technical metadata and interpretable QA reports."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import UTC, date, datetime
from enum import Enum
from types import MappingProxyType
from typing import Any

from dtm_sr.application.dtos import ValidationIssueDTO
from dtm_sr.application.ports import ArtifactMetadata, ModelOutput, SceneMetadata
from dtm_sr.application.validation import InputValidationIssue, OutputValidationIssue
from dtm_sr.domain import RasterSpec

TECHNICAL_METADATA_SCHEMA_VERSION = "metadata.v1"
QA_REPORT_SCHEMA_VERSION = "qa-report.v1"
DEFAULT_METADATA_FILENAME = "metadata.json"
DEFAULT_QA_REPORT_FILENAME = "qa_report.json"
JSON_ARTIFACT_CONTENT_TYPE = "application/json"
_MODEL_HASH_KEYS = (
    "checkpoint_sha256",
    "checkpoint_hash_sha256",
    "model_sha256",
    "model_hash_sha256",
    "sha256",
)

JsonPrimitive = str | int | float | bool | None
JsonValue = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


@dataclass(frozen=True, slots=True)
class ReportArtifact:
    """One generated JSON report artifact."""

    filename: str
    content_type: str
    content: bytes
    payload: Mapping[str, JsonValue]

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True, slots=True)
class GeneratedQAReports:
    """Pair of technical metadata and QA report artifacts."""

    metadata: ReportArtifact
    qa_report: ReportArtifact


@dataclass(frozen=True, slots=True)
class QAReportRequest:
    """Inputs required to build report artifacts for one final raster output."""

    job_id: str
    output_artifact: ArtifactMetadata
    model_output: ModelOutput
    model_metadata: Mapping[str, Any]
    input_specs: Mapping[str, Any]
    input_statistics: Mapping[str, Any]
    output_metadata: Mapping[str, Any] = field(default_factory=dict)
    scientific_validation: Mapping[str, Any] = field(default_factory=dict)
    sentinel_scenes: Sequence[SceneMetadata] = ()
    warnings: Sequence[
        InputValidationIssue | OutputValidationIssue | ValidationIssueDTO | Mapping[str, Any]
    ] = ()
    related_artifacts: Sequence[ArtifactMetadata] = ()
    metadata_filename: str = DEFAULT_METADATA_FILENAME
    qa_report_filename: str = DEFAULT_QA_REPORT_FILENAME
    generated_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        if not self.job_id.strip():
            raise ValueError("QAReportRequest job_id must not be empty.")
        object.__setattr__(self, "model_metadata", MappingProxyType(dict(self.model_metadata)))
        object.__setattr__(self, "input_specs", MappingProxyType(dict(self.input_specs)))
        object.__setattr__(self, "input_statistics", MappingProxyType(dict(self.input_statistics)))
        object.__setattr__(self, "output_metadata", MappingProxyType(dict(self.output_metadata)))
        object.__setattr__(
            self,
            "scientific_validation",
            MappingProxyType(dict(self.scientific_validation)),
        )
        object.__setattr__(self, "sentinel_scenes", tuple(self.sentinel_scenes))
        object.__setattr__(self, "warnings", tuple(self.warnings))
        object.__setattr__(self, "related_artifacts", tuple(self.related_artifacts))
        if not self.metadata_filename.strip() or not self.qa_report_filename.strip():
            raise ValueError("Report filenames must not be empty.")


class QAReportBuilder:
    """Build versioned metadata.json and qa_report.json payloads.

    The builder lives in the application layer and only receives DTOs/value
    objects. It does not read storage paths, open rasters, or call providers.
    """

    def build(self, request: QAReportRequest) -> GeneratedQAReports:
        """Build technical metadata and interpretable QA report artifacts."""
        metadata_payload = self.build_metadata_payload(request)
        qa_payload = self.build_qa_payload(request)
        return GeneratedQAReports(
            metadata=_json_artifact(request.metadata_filename, metadata_payload),
            qa_report=_json_artifact(request.qa_report_filename, qa_payload),
        )

    def build_metadata_payload(self, request: QAReportRequest) -> dict[str, JsonValue]:
        """Build the technical metadata payload for machines and reproducibility."""
        generated_at = _iso_datetime(request.generated_at)
        final_artifact = _artifact_metadata_dict(request.output_artifact)
        related_artifacts = tuple(
            _artifact_metadata_dict(artifact) for artifact in request.related_artifacts
        )
        scientific_validation = _scientific_validation_dict(request)
        return {
            "schema_version": TECHNICAL_METADATA_SCHEMA_VERSION,
            "generated_at": generated_at,
            "job_id": request.job_id,
            "artifact": final_artifact,
            "associated_reports": {
                "metadata": request.metadata_filename,
                "qa_report": request.qa_report_filename,
            },
            "related_artifacts": [_to_json_value(artifact) for artifact in related_artifacts],
            "input": {
                "specs": _to_json_value(request.input_specs),
                "statistics": _to_json_value(request.input_statistics),
            },
            "sentinel_scenes": [
                _to_json_value(_scene_metadata_dict(scene)) for scene in request.sentinel_scenes
            ],
            "model": _to_json_value(_model_metadata_dict(request)),
            "output": {
                "model_output": _to_json_value(_model_output_dict(request.model_output)),
                "export_metadata": _to_json_value(request.output_metadata),
            },
            "scientific_validation": _to_json_value(scientific_validation),
            "warnings": [_to_json_value(_warning_dict(warning)) for warning in request.warnings],
            "checksums": _to_json_value(_checksum_index(final_artifact, related_artifacts)),
        }

    def build_qa_payload(self, request: QAReportRequest) -> dict[str, JsonValue]:
        """Build the interpretable QA payload for users and operational review."""
        model = _model_metadata_dict(request)
        warning_payloads = tuple(_warning_dict(warning) for warning in request.warnings)
        scientific_validation = _scientific_validation_dict(request)
        return {
            "schema_version": QA_REPORT_SCHEMA_VERSION,
            "generated_at": _iso_datetime(request.generated_at),
            "job_id": request.job_id,
            "summary": {
                "status": "generated",
                "final_artifact": request.output_artifact.filename,
                "warning_count": len(warning_payloads),
                "sentinel_scene_count": len(request.sentinel_scenes),
            },
            "model": _to_json_value(
                {
                    "model_id": model["model_id"],
                    "model_version": model["model_version"],
                    "hash_sha256": model["hash_sha256"],
                    "device": model.get("device", "not_recorded"),
                }
            ),
            "input_stats": _to_json_value(request.input_statistics),
            "input_specs": _to_json_value(request.input_specs),
            "sentinel": {
                "scenes": [
                    _to_json_value(_scene_qa_dict(scene)) for scene in request.sentinel_scenes
                ],
            },
            "output": {
                "artifact_id": request.output_artifact.artifact_id,
                "filename": request.output_artifact.filename,
                "content_type": request.output_artifact.content_type,
                "size_bytes": request.output_artifact.size_bytes,
                "checksum_sha256": request.output_artifact.checksum_sha256,
                "grid": _to_json_value(_grid_dict(request.model_output.target_grid)),
            },
            "scientific_validation": _to_json_value(scientific_validation),
            "warnings": [_to_json_value(warning) for warning in warning_payloads],
            "checksums": _to_json_value(
                _checksum_index(
                    _artifact_metadata_dict(request.output_artifact),
                    tuple(_artifact_metadata_dict(a) for a in request.related_artifacts),
                )
            ),
        }


def _json_artifact(filename: str, payload: Mapping[str, JsonValue]) -> ReportArtifact:
    content = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    return ReportArtifact(
        filename=filename,
        content_type=JSON_ARTIFACT_CONTENT_TYPE,
        content=content,
        payload=payload,
    )


def _artifact_metadata_dict(metadata: ArtifactMetadata) -> dict[str, JsonValue]:
    return {
        "artifact_id": metadata.artifact_id,
        "job_id": metadata.job_id,
        "artifact_type": metadata.artifact_type,
        "filename": metadata.filename,
        "content_type": metadata.content_type,
        "size_bytes": metadata.size_bytes,
        "checksum_sha256": metadata.checksum_sha256,
        "uri": metadata.uri,
    }


def _model_metadata_dict(request: QAReportRequest) -> dict[str, JsonValue]:
    model_metadata = dict(request.model_metadata)
    model_output_metadata = dict(request.model_output.metadata)
    return {
        "model_id": request.model_output.model_id,
        "model_version": request.model_output.model_version,
        "hash_sha256": _first_present(model_metadata, model_output_metadata, keys=_MODEL_HASH_KEYS),
        "device": str(
            model_metadata.get("device", model_output_metadata.get("device", "not_recorded"))
        ),
        "metadata": _to_json_value(model_metadata),
        "output_metadata": _to_json_value(model_output_metadata),
    }


def _model_output_dict(output: ModelOutput) -> dict[str, JsonValue]:
    return {
        "model_id": output.model_id,
        "model_version": output.model_version,
        "shape": [output.shape[0], output.shape[1]],
        "target_grid": _to_json_value(_grid_dict(output.target_grid)),
        "metadata": _to_json_value(output.metadata),
    }


def _scientific_validation_dict(request: QAReportRequest) -> Mapping[str, Any]:
    explicit = dict(request.scientific_validation)
    if explicit:
        return explicit

    model_output_metadata = dict(request.model_output.metadata)
    embedded = model_output_metadata.get("scientific_validation")
    if isinstance(embedded, Mapping):
        return embedded

    source_metadata = request.output_metadata.get("source_metadata")
    if isinstance(source_metadata, Mapping):
        embedded = source_metadata.get("scientific_validation")
        if isinstance(embedded, Mapping):
            return embedded

    return {
        "available": False,
        "reason": "scientific_validation_not_computed",
    }


def _scene_metadata_dict(scene: SceneMetadata) -> dict[str, JsonValue]:
    return {
        "provider": scene.provider,
        "scene_id": scene.scene_id,
        "acquired_at": _iso_datetime(scene.acquired_at),
        "cloud_cover_percent": scene.cloud_cover_percent,
        "bands": {
            band_id: {
                "band_id": asset.band_id,
                "uri": asset.uri,
                "resolution_m": asset.resolution_m,
                "unit": asset.unit,
                "scale_factor": asset.scale_factor,
                "nodata_value": asset.nodata_value,
                "metadata": _to_json_value(asset.metadata),
            }
            for band_id, asset in scene.bands.items()
        },
        "metadata": _to_json_value(scene.metadata),
    }


def _scene_qa_dict(scene: SceneMetadata) -> dict[str, JsonValue]:
    return {
        "provider": scene.provider,
        "scene_id": scene.scene_id,
        "acquired_at": _iso_datetime(scene.acquired_at),
        "cloud_cover_percent": scene.cloud_cover_percent,
        "band_ids": [str(band_id) for band_id in sorted(scene.bands)],
    }


def _warning_dict(
    warning: InputValidationIssue | OutputValidationIssue | ValidationIssueDTO | Mapping[str, Any],
) -> dict[str, JsonValue]:
    if isinstance(warning, InputValidationIssue):
        return {
            "code": warning.code.value,
            "severity": warning.severity.value,
            "message": warning.message,
            "details": _to_json_value(warning.details),
        }
    if isinstance(warning, OutputValidationIssue):
        return {
            "code": warning.code.value,
            "severity": warning.severity.value,
            "message": warning.message,
            "details": _to_json_value(warning.details),
        }
    if isinstance(warning, ValidationIssueDTO):
        return {
            "code": warning.code,
            "severity": warning.severity,
            "message": warning.message,
            "details": _to_json_value(warning.details),
        }
    return {str(key): _to_json_value(value) for key, value in warning.items()}


def _checksum_index(
    final_artifact: Mapping[str, JsonValue],
    related_artifacts: Sequence[Mapping[str, JsonValue]],
) -> dict[str, JsonValue]:
    checksums: dict[str, JsonValue] = {
        str(final_artifact["filename"]): final_artifact["checksum_sha256"]
    }
    for artifact in related_artifacts:
        checksums[str(artifact["filename"])] = artifact["checksum_sha256"]
    return checksums


def _grid_dict(grid: RasterSpec | Any) -> dict[str, JsonValue]:
    return {
        "crs": str(grid.crs),
        "transform": [float(value) for value in grid.transform],
        "width": int(grid.width),
        "height": int(grid.height),
        "resolution": [float(value) for value in grid.resolution],
    }


def _first_present(
    primary: Mapping[str, Any],
    secondary: Mapping[str, Any],
    *,
    keys: Sequence[str],
) -> str:
    for key in keys:
        value = primary.get(key, secondary.get(key))
        if value is not None and str(value).strip():
            return str(value)
    return "not_recorded"


def _to_json_value(value: Any) -> JsonValue:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, datetime):
        return _iso_datetime(value)
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Mapping):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        return [_to_json_value(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return _to_json_value(asdict(value))
    return str(value)


def _iso_datetime(value: date | datetime) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC).isoformat()
        return value.astimezone(UTC).isoformat()
    return value.isoformat()


__all__ = [
    "DEFAULT_METADATA_FILENAME",
    "DEFAULT_QA_REPORT_FILENAME",
    "GeneratedQAReports",
    "JSON_ARTIFACT_CONTENT_TYPE",
    "QAReportBuilder",
    "QAReportRequest",
    "QA_REPORT_SCHEMA_VERSION",
    "ReportArtifact",
    "TECHNICAL_METADATA_SCHEMA_VERSION",
]
