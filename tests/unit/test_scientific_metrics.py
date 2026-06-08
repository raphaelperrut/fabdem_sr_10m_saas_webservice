"""Tests for altimetric and geomorphological benchmark metrics."""

from __future__ import annotations

import pytest

from dtm_sr.application.science import MetricsCalculator, MetricsExport
from dtm_sr.domain import GridSpec


def metric_grid(width: int = 3, height: int = 3) -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 0.0, 0.0, -10.0, 0.0),
        width=width,
        height=height,
        resolution=(10.0, 10.0),
    )


def test_metrics_ignore_nodata() -> None:
    report = MetricsCalculator().compare(
        candidate=((1.0, -9999.0), (3.0, 4.0)),
        reference=((1.0, -9999.0), (1.0, 1.0)),
        grid=metric_grid(width=2, height=2),
        nodata_value=-9999.0,
    )

    assert report.elevation.sample_count == 3
    assert report.elevation.mae == pytest.approx((0.0 + 2.0 + 3.0) / 3.0)
    assert report.metadata["groups"] == ["elevation", "geomorphology"]


def test_rmse_known_fixture() -> None:
    report = MetricsCalculator().compare(
        candidate=((2.0, 4.0), (6.0, 8.0)),
        reference=((1.0, 2.0), (3.0, 4.0)),
        grid=metric_grid(width=2, height=2),
    )

    assert report.elevation.rmse == pytest.approx(((1.0 + 4.0 + 9.0 + 16.0) / 4.0) ** 0.5)
    assert "elevation,rmse" in MetricsExport().to_csv(report)
    assert '"geomorphology"' in MetricsExport().to_json(report)


def test_slope_metric_known_fixture() -> None:
    reference = ((0.0, 10.0, 20.0), (0.0, 10.0, 20.0), (0.0, 10.0, 20.0))
    candidate = ((0.0, 20.0, 40.0), (0.0, 20.0, 40.0), (0.0, 20.0, 40.0))

    report = MetricsCalculator().compare(
        candidate=candidate,
        reference=reference,
        grid=metric_grid(),
    )

    assert report.geomorphology.slope_mae == pytest.approx(2.0 / 3.0)
