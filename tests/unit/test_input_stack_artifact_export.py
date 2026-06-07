"""Tests for optional input stack artifact export use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dtm_sr.application import (
    ExportInputStackArtifact,
    ExportInputStackArtifactCommand,
    InputStackArtifactExportPolicy,
    InputStackChannelStatistics,
    InputStackExportResult,
    StackBuilder,
)
from dtm_sr.application.ports import ArtifactStorage
from dtm_sr.application.processing import InputStack
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from tests.unit.test_stack_builder import make_request


@dataclass(slots=True)
class FakeInputStackExporter:
    """Fake exporter that records calls and returns deterministic bytes."""

    calls: int = 0

    def export(self, stack: InputStack) -> InputStackExportResult:
        self.calls += 1
        return InputStackExportResult(
            content=b"fake-geotiff-bytes",
            filename="input_stack_10m.tif",
            content_type="image/tiff; application=geotiff",
            channel_statistics=(
                InputStackChannelStatistics(
                    index=1,
                    name="dem_base",
                    valid_pixel_count=4,
                    masked_pixel_count=0,
                    total_pixel_count=4,
                    min_value=100.0,
                    max_value=103.0,
                    mean_value=101.5,
                ),
            ),
        )


def build_stack() -> InputStack:
    return StackBuilder().build(make_request())


def test_input_stack_artifact_export_can_be_disabled(tmp_path: Path) -> None:
    storage: ArtifactStorage = LocalArtifactStorage(tmp_path)
    exporter = FakeInputStackExporter()
    use_case = ExportInputStackArtifact(
        exporter=exporter,
        storage=storage,
        policy=InputStackArtifactExportPolicy(enabled=False),
    )

    result = use_case.execute(
        ExportInputStackArtifactCommand(job_id="job_disabled", stack=build_stack())
    )

    assert result is None
    assert exporter.calls == 0


def test_input_stack_artifact_export_registers_metadata(tmp_path: Path) -> None:
    storage = LocalArtifactStorage(tmp_path)
    exporter = FakeInputStackExporter()
    use_case = ExportInputStackArtifact(
        exporter=exporter,
        storage=storage,
        policy=InputStackArtifactExportPolicy(enabled=True),
    )

    result = use_case.execute(
        ExportInputStackArtifactCommand(job_id="job_stack_export", stack=build_stack())
    )

    assert result is not None
    assert exporter.calls == 1
    assert result.artifact.artifact_type == "input_stack"
    assert result.artifact.filename == "input_stack_10m.tif"
    assert result.artifact.content_type == "image/tiff; application=geotiff"
    assert result.artifact.size_bytes == len(b"fake-geotiff-bytes")
    assert result.artifact.checksum_sha256
    assert result.channel_statistics[0].name == "dem_base"
    assert (
        storage.load_bytes(
            job_id="job_stack_export",
            artifact_id=result.artifact.artifact_id,
        )
        == b"fake-geotiff-bytes"
    )
