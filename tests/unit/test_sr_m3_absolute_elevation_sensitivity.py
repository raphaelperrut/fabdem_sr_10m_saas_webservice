"""Invariants specific to the diagnostic translations."""

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("diagnose_sr_m3_absolute_elevation_sensitivity")


def test_translation_preserves_invalid_dem_other_channels_and_original():
    x = np.arange(42, dtype=float).reshape(7, 2, 3)
    x[6] = [[1, 0, 1], [0, 1, 1]]
    x[0, 0, 1] = np.nan
    before = x.copy()
    y = m.translated(x, -800)
    np.testing.assert_array_equal(x, before)
    np.testing.assert_array_equal(y[1:], x[1:])
    np.testing.assert_array_equal(y[0], [[-800, np.nan, -798], [3, -796, -795]])


@pytest.mark.parametrize(
    ("area", "bounds"),
    [
        ("AP", [240, 240, 400, 400]),
        ("RS", [240, 240, 400, 400]),
        ("g01", [512, 240, 640, 400]),
        ("g02", [240, 512, 400, 640]),
    ],
)
def test_clipped_support_matches_historical_domain(area, bounds):
    core, support = m.geometry(area, 256)
    assert support == bounds
    assert core[2] - core[0] == core[3] - core[1] == 128


def test_signed_sensitivity_and_spatial_change():
    ref = np.array([2.0, 4.0])
    pred = ref + np.array([-3.0, -1.0])
    row = m.response(pred, ref, -2.0)
    assert row["sensitivity_m_per_m"]["mean"] == 1.0
    assert row["MAE"] == 2.0
    assert row["RMSE"] == pytest.approx(np.sqrt(5))
    assert row["spatial_std_after_removing_mean_change"] == 1.0
    assert m.response(ref, ref, 0)["sensitivity_m_per_m"] is None
    assert m.response(pred * 0.25, ref * 0.25, -2.0)["MAE"] == 0.5
