"""Use case for optionally exporting input stack audit artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dtm_sr.application.ports import ArtifactMetadata, ArtifactStorage, InputStackExporter
from dtm_sr.application.ports.input_stack_exporter import InputStackChannelStatistics

if TYPE_CHECKING:
    from dtm_sr.application.processing import InputStack

DEFAULT_INPUT_STACK_ARTIFACT_TYPE = "input_stack"
DEFAULT_INPUT_STACK_FILENAME = "input_stack_10m.tif"
DEFAULT_INPUT_STACK_CONTENT_TYPE = "image/tiff; application=geotiff"


@dataclass(frozen=True, slots=True)
class InputStackArtifactExportPolicy:
    """Configuration controlling whether stack audit export is produced."""

    enabled: bool = False
    artifact_type: str = DEFAULT_INPUT_STACK_ARTIFACT_TYPE
    filename: str = DEFAULT_INPUT_STACK_FILENAME
    content_type: str = DEFAULT_INPUT_STACK_CONTENT_TYPE

    def __post_init__(self) -> None:
        _ensure_non_empty(self.artifact_type, "artifact_type")
        _ensure_non_empty(self.filename, "filename")
        _ensure_non_empty(self.content_type, "content_type")


@dataclass(frozen=True, slots=True)
class ExportInputStackArtifactCommand:
    """Command for optional stack artifact export."""

    job_id: str
    stack: InputStack


@dataclass(frozen=True, slots=True)
class InputStackArtifactExportDTO:
    """Result returned when an input stack audit artifact is exported."""

    artifact: ArtifactMetadata
    channel_statistics: tuple[InputStackChannelStatistics, ...]


class ExportInputStackArtifact:
    """Export input_stack_10m.tif when the audit policy is enabled.

    The use case combines two application ports only: an exporter and an artifact
    storage adapter. It does not know Rasterio, local filesystems or HTTP.
    """

    def __init__(
        self,
        *,
        exporter: InputStackExporter,
        storage: ArtifactStorage,
        policy: InputStackArtifactExportPolicy | None = None,
    ) -> None:
        self._exporter = exporter
        self._storage = storage
        self._policy = policy or InputStackArtifactExportPolicy()

    def execute(
        self,
        command: ExportInputStackArtifactCommand,
    ) -> InputStackArtifactExportDTO | None:
        """Return exported artifact metadata, or None when export is disabled."""
        if not self._policy.enabled:
            return None

        export = self._exporter.export(command.stack)
        metadata = self._storage.save_bytes(
            job_id=command.job_id,
            artifact_type=self._policy.artifact_type,
            filename=self._policy.filename,
            content=export.content,
            content_type=self._policy.content_type,
        )
        return InputStackArtifactExportDTO(
            artifact=metadata,
            channel_statistics=export.channel_statistics,
        )


def _ensure_non_empty(value: str, field_name: str) -> None:
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty.")


__all__ = [
    "DEFAULT_INPUT_STACK_ARTIFACT_TYPE",
    "DEFAULT_INPUT_STACK_CONTENT_TYPE",
    "DEFAULT_INPUT_STACK_FILENAME",
    "ExportInputStackArtifact",
    "ExportInputStackArtifactCommand",
    "InputStackArtifactExportDTO",
    "InputStackArtifactExportPolicy",
]
