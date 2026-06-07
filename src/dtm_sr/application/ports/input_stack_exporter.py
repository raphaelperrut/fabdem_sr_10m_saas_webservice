"""Input stack export port used by application services."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from dtm_sr.application.processing import InputStack


@dataclass(frozen=True, slots=True)
class InputStackChannelStatistics:
    """QA statistics for one exported input stack channel."""

    index: int
    name: str
    valid_pixel_count: int
    masked_pixel_count: int
    total_pixel_count: int
    min_value: float | None
    max_value: float | None
    mean_value: float | None

    def as_dict(self) -> dict[str, float | int | str | None]:
        """Return a serializable representation for metadata and QA reports."""
        return {
            "index": self.index,
            "name": self.name,
            "valid_pixel_count": self.valid_pixel_count,
            "masked_pixel_count": self.masked_pixel_count,
            "total_pixel_count": self.total_pixel_count,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "mean_value": self.mean_value,
        }


@dataclass(frozen=True, slots=True)
class InputStackExportResult:
    """Serializable output produced by an input stack exporter."""

    content: bytes
    filename: str
    content_type: str
    channel_statistics: tuple[InputStackChannelStatistics, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class InputStackExporter(Protocol):
    """Port for exporting a prepared input stack as an auditable artifact."""

    def export(self, stack: InputStack) -> InputStackExportResult:
        """Export a stack without knowing job repositories or artifact storage."""
