"""Artifact storage port used by application services."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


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

    def as_dict(self) -> dict[str, int | str]:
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
    ) -> ArtifactMetadata:
        """Persist bytes and return metadata without exposing an internal path."""

    def load_bytes(self, *, job_id: str, artifact_id: str) -> bytes:
        """Load stored bytes using public identifiers, not a filesystem path."""

    def load_metadata(self, *, job_id: str, artifact_id: str) -> ArtifactMetadata:
        """Load stored metadata using public identifiers, not a filesystem path."""
