"""Artifact storage port used by application services."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class ArtifactMetadata:
    """Metadata registered when an artifact is stored."""

    artifact_id: str
    job_id: str
    artifact_type: str
    filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    uri: str
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for repositories and APIs."""
        return {
            "artifact_id": self.artifact_id,
            "job_id": self.job_id,
            "artifact_type": self.artifact_type,
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "checksum_sha256": self.checksum_sha256,
            "uri": self.uri,
            "metadata": dict(self.metadata),
        }


class ArtifactStorage(Protocol):
    """Application port for storing and loading job artifacts."""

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
        """Persist bytes and return metadata without exposing an internal path."""

    def load_bytes(self, *, job_id: str, artifact_id: str) -> bytes:
        """Load stored bytes using public identifiers, not a filesystem path."""

    def load_metadata(self, *, job_id: str, artifact_id: str) -> ArtifactMetadata:
        """Load stored metadata using public identifiers, not a filesystem path."""
