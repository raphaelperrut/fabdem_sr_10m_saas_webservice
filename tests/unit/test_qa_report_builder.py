"""Tests for versioned metadata and QA report generation."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime

from dtm_sr.application import (
    QA_REPORT_SCHEMA_VERSION,
    TECHNICAL_METADATA_SCHEMA_VERSION,
    QAReportBuilder,
    QAReportRequest,
)
from dtm_sr.application.ports import ArtifactMetadata, ModelOutput
from dtm_sr.domain import GridSpec


def _grid() -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 500000.0, 0.0, -10.0, 7500000.0),
        width=2,
        height=2,
        resolution=(10.0, 10.0),
    )


def _output() -> ModelOutput:
    return ModelOutput(
        model_id="deepdem-fabdem-s2",
        model_version="0.1.0",
        target_grid=_grid(),
        values=((101.0, 102.0), (103.0, 104.0)),
        metadata={"device": "cpu", "checkpoint_sha256": "b" * 64},
    )


def _artifact() -> ArtifactMetadata:
    return ArtifactMetadata(
        artifact_id="art_final",
        job_id="job_qa",
        artifact_type="fabdem_sr_10m",
        filename="fabdem_sr_10m.tif",
        content_type="image/tiff; application=geotiff; profile=cloud-optimized",
        size_bytes=128,
        checksum_sha256="a" * 64,
        uri="local://job_qa/art_final",
    )


def _request() -> QAReportRequest:
    return QAReportRequest(
        job_id="job_qa",
        output_artifact=_artifact(),
        model_output=_output(),
        model_metadata={
            "checkpoint_sha256": "c" * 64,
            "device": "cpu",
            "architecture_version": "deepdem-poc",
        },
        input_specs={
            "fabdem": {"crs": "EPSG:31983", "resolution_m": 30.0},
            "target_grid": {"crs": "EPSG:31983", "resolution_m": 10.0},
        },
        input_statistics={
            "fabdem": {"min": 100.0, "max": 140.0, "mean": 120.0},
            "ndvi": {"min": -0.1, "max": 0.7, "mean": 0.2},
        },
        output_metadata={"driver": "COG", "dtype": "float32", "nodata_value": -9999.0},
        warnings=(
            {
                "code": "RESOLUTION_OUTSIDE_TOLERANCE",
                "severity": "warning",
                "message": "Resolution is outside preferred tolerance.",
            },
        ),
        generated_at=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
    )


def test_qa_report_contains_model_hash() -> None:
    reports = QAReportBuilder().build(_request())
    qa = json.loads(reports.qa_report.content.decode("utf-8"))

    assert qa["model"]["hash_sha256"] == "c" * 64
    assert qa["model"]["device"] == "cpu"


def test_qa_report_contains_input_stats() -> None:
    reports = QAReportBuilder().build(_request())
    qa = json.loads(reports.qa_report.content.decode("utf-8"))

    assert qa["input_stats"]["fabdem"]["mean"] == 120.0
    assert qa["input_stats"]["ndvi"]["max"] == 0.7
    assert qa["summary"]["warning_count"] == 1


def test_metadata_schema_version_present() -> None:
    reports = QAReportBuilder().build(_request())
    metadata = json.loads(reports.metadata.content.decode("utf-8"))
    qa = json.loads(reports.qa_report.content.decode("utf-8"))

    assert metadata["schema_version"] == TECHNICAL_METADATA_SCHEMA_VERSION
    assert qa["schema_version"] == QA_REPORT_SCHEMA_VERSION
    assert metadata["associated_reports"]["qa_report"] == "qa_report.json"
    assert metadata["checksums"]["fabdem_sr_10m.tif"] == "a" * 64


def test_qa_report_contains_scientific_validation() -> None:
    request = replace(
        _request(),
        scientific_validation={
            "available": True,
            "decision": "different_from_interpolation",
            "sample_count": 100,
            "interpolation_difference": {
                "bicubic": {"p95_abs_delta_m": 1.25},
            },
        },
    )

    reports = QAReportBuilder().build(request)
    metadata = json.loads(reports.metadata.content.decode("utf-8"))
    qa = json.loads(reports.qa_report.content.decode("utf-8"))

    assert qa["scientific_validation"]["decision"] == "different_from_interpolation"
    assert metadata["scientific_validation"]["sample_count"] == 100
