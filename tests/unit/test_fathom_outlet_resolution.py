"""R5 shared paths, original D8 competition and acceptance gates."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import resolve_fathom_outlets as f


def test_shared_path_floor_translation_and_unrelated_cells():
    for offset in [-800, 0, 800]:
        z = np.array([10.0, 12.0, 13.0, 14.0, 18.0]) + offset
        f.propagate(
            z,
            {2: 11.0 + offset, 3: 10.5 + offset},
            [0, 0, 1, 1],
            [0, 1, 2, 3],
            [0, 1, 2, 2],
            10.0 + offset,
            0.5,
        )
        np.testing.assert_array_equal(z - offset, [10.0, 10.0, 11.0, 10.5, 18.0])


def test_d8_gradient_competition():
    z = np.full((5, 5), 12.0)
    z[2, 2] = 10
    z[3, 3] = 8.7
    z[2, 3] = 9
    assert f.r.route(z)[0][12] == 13
    z[3, 3] = 8.5
    assert f.r.route(z)[0][12] == 18


def test_pass_requires_both_alignment_and_branch_control():
    b = {
        "crossed": 1,
        "d8_connected_cells": 1,
        "components": 1,
        "internal_terminal_segments": 0,
        "extra_parallel": 1,
        "closed_water_terminals": 0,
        "centerline_m": {"median": 4},
        "lost_connected_inbound": 0,
        "physical_exit_losses": 0,
        "physical_external_losses": 0,
    }
    x = dict(b, crossed=2, d8_connected_cells=3)
    assert f.compare(x, b, b, x) == []
    assert f.compare(dict(x, extra_parallel=2, centerline_m={"median": 5}), b, b, x) == [
        "extra_parallel",
        "alignment",
    ]
    assert f.compare(dict(x, lost_connected_inbound=1), b, b, x) == ["lost_connected_inbound"]


def test_complete_unit_fallback_and_stable_mask():
    lab = np.array([0, 3, 3, 4, 7, 8, 11, 12])
    assert np.isin(lab, f.CONFIG["condition"]).tolist() == [
        False,
        True,
        True,
        False,
        False,
        False,
        False,
        False,
    ]
    assert f.CONFIG["thresholds_m2"] == [10000, 50000, 100000]
