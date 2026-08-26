"""Model output export port used by worker pipelines."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Protocol

from dtm_sr.application.ports.super_resolution_model import ModelOutput


@dataclass(frozen=True, slots=True)
class ModelOutputExportResult:
    """Serializable raster artifact produced from a super-resolution output."""

    content: bytes
    filename: str
    content_type: str
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class ModelOutputExporter(Protocol):
    """Port for exporting a model output without knowing storage or HTTP."""

    def export(
        self,
        output: ModelOutput,
        *,
        filename: str | None = None,
    ) -> ModelOutputExportResult:
        """Export a super-resolution output raster into artifact bytes."""
