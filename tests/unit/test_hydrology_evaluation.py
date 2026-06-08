"""Tests for optional hydrological benchmark evaluation."""

from __future__ import annotations

import pytest

from dtm_sr.application.science import HydrologyEvaluator


def test_hydrology_metric_known_toy_network() -> None:
    reference = (
        (0, 1, 0),
        (0, 1, 0),
        (0, 1, 0),
    )
    predicted = (
        (0, 1, 0),
        (0, 1, 1),
        (0, 0, 0),
    )

    report = HydrologyEvaluator().evaluate(
        predicted_network=predicted,
        reference_network=reference,
        geomorphic_domain="toy-valley",
        reference_uncertainty="synthetic exact grid",
    )

    assert report.skipped is False
    assert report.metrics is not None
    assert report.metrics.precision == pytest.approx(2.0 / 3.0)
    assert report.metrics.recall == pytest.approx(2.0 / 3.0)
    assert report.metrics.f1 == pytest.approx(2.0 / 3.0)
    assert report.metadata["geomorphic_domain"] == "toy-valley"


def test_missing_reference_skips_metric_with_warning() -> None:
    report = HydrologyEvaluator().evaluate(
        predicted_network=((0, 1), (0, 1)),
        reference_network=None,
    )

    assert report.skipped is True
    assert report.metrics is None
    assert report.warnings
    assert "skipped" in report.warnings[0].lower()
    assert "Do not claim" in report.metadata["recommendation"]
