"""Local filesystem artifact storage adapter."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactMetadata

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_PAYLOAD_FILENAME = "payload"
_METADATA_FILENAME = "metadata.json"


class LocalArtifactStorage:
    """Store artifacts under a local root without exposing filesystem paths."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        """Return the resolved local artifact storage root."""
        return self._root

    def save_bytes(
        self,
        *,
        job_id: str,
        artifact_type: str,
        filename: str,
        content: bytes,
        content_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactMetadata:
        """Persist bytes using generated artifact paths and return metadata."""
        safe_job_id = _validate_identifier(job_id, "job_id")
        safe_artifact_type = _validate_identifier(artifact_type, "artifact_type")
        safe_filename = _validate_filename(filename)
        safe_content_type = _validate_content_type(content_type)
        artifact_id = f"art_{uuid4().hex}"

        artifact_dir = self._artifact_dir(safe_job_id, artifact_id)
        artifact_dir.mkdir(parents=True, exist_ok=False)
        payload_path = self._resolve_inside_root(artifact_dir / _PAYLOAD_FILENAME)
        metadata_path = self._resolve_inside_root(artifact_dir / _METADATA_FILENAME)

        try:
            payload_path.write_bytes(content)
        except OSError as exc:  # pragma: no cover - difficult to force portably
            raise ApplicationError(
                ApplicationErrorCode.ARTIFACT_STORAGE_ERROR,
                "Could not write artifact payload.",
                {"job_id": safe_job_id, "artifact_id": artifact_id},
                retryable=True,
            ) from exc

        artifact_metadata = ArtifactMetadata(
            artifact_id=artifact_id,
            job_id=safe_job_id,
            artifact_type=safe_artifact_type,
            filename=safe_filename,
            content_type=safe_content_type,
            size_bytes=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            uri=f"local://{safe_job_id}/{artifact_id}",
            metadata=metadata or {},
        )
        try:
            metadata_path.write_text(
                json.dumps(artifact_metadata.as_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except OSError as exc:  # pragma: no cover - difficult to force portably
            raise ApplicationError(
                ApplicationErrorCode.ARTIFACT_STORAGE_ERROR,
                "Could not write artifact metadata.",
                {"job_id": safe_job_id, "artifact_id": artifact_id},
                retryable=True,
            ) from exc
        return artifact_metadata

    def load_bytes(self, *, job_id: str, artifact_id: str) -> bytes:
        """Load stored bytes using public identifiers, not a filesystem path."""
        payload_path = self._artifact_path(job_id, artifact_id, _PAYLOAD_FILENAME)

        try:
            return payload_path.read_bytes()
        except OSError as exc:
            raise ApplicationError(
                ApplicationErrorCode.ARTIFACT_STORAGE_ERROR,
                "Could not read artifact payload.",
                {
                    "job_id": job_id,
                    "artifact_id": artifact_id,
                    "storage_root": str(self._root),
                    "payload_path": str(payload_path),
                    "payload_exists": payload_path.exists(),
                    "error_type": exc.__class__.__name__,
                    "os_error": str(exc),
                },
                retryable=False,
            ) from exc

    def load_metadata(self, *, job_id: str, artifact_id: str) -> ArtifactMetadata:
        """Load stored metadata using public identifiers, not a filesystem path."""
        metadata_path = self._artifact_path(job_id, artifact_id, _METADATA_FILENAME)
        try:
            raw_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ApplicationError(
                ApplicationErrorCode.ARTIFACT_STORAGE_ERROR,
                "Could not read artifact metadata.",
                {"job_id": job_id, "artifact_id": artifact_id},
                retryable=False,
            ) from exc

        return ArtifactMetadata(
            artifact_id=str(raw_metadata["artifact_id"]),
            job_id=str(raw_metadata["job_id"]),
            artifact_type=str(raw_metadata["artifact_type"]),
            filename=str(raw_metadata["filename"]),
            content_type=str(raw_metadata["content_type"]),
            size_bytes=int(raw_metadata["size_bytes"]),
            checksum_sha256=str(raw_metadata["checksum_sha256"]),
            uri=str(raw_metadata["uri"]),
            metadata=dict(raw_metadata.get("metadata") or {}),
        )

    def _artifact_dir(self, job_id: str, artifact_id: str) -> Path:
        safe_job_id = _validate_identifier(job_id, "job_id")
        safe_artifact_id = _validate_identifier(artifact_id, "artifact_id")
        return self._resolve_inside_root(self._root / safe_job_id / safe_artifact_id)

    def _artifact_path(self, job_id: str, artifact_id: str, filename: str) -> Path:
        return self._resolve_inside_root(self._artifact_dir(job_id, artifact_id) / filename)

    def _resolve_inside_root(self, candidate: Path) -> Path:
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self._root)
        except ValueError as exc:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE,
                "Artifact path escapes the configured storage root.",
                {"storage_root": str(self._root)},
                retryable=False,
            ) from exc
        return resolved


def _validate_identifier(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized or ".." in normalized or not _SAFE_IDENTIFIER_RE.fullmatch(normalized):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE,
            f"{field_name} is not a safe artifact identifier.",
            {"field": field_name, "value": value},
            retryable=False,
        )
    return normalized


def _validate_filename(filename: str) -> str:
    normalized = filename.strip()
    if not normalized or normalized in {".", ".."} or "/" in normalized or "\\" in normalized:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE,
            "Artifact filename must be a display name, not a path.",
            {"field": "filename", "value": filename},
            retryable=False,
        )
    return normalized


def _validate_content_type(content_type: str) -> str:
    normalized = content_type.strip()
    if not normalized:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE,
            "content_type must be a non-empty string.",
            {"field": "content_type"},
            retryable=False,
        )
    return normalized
