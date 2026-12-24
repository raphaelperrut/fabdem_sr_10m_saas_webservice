import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import transfer_fathom_hydro as t


def test_no_gain_on_fallback():
    items = {k: {"conditioned": 0, "water": 50, "benefit": False} for k in t.SITES}
    assert t.decision(items)[0] == "REJECT_GEOGRAPHIC_TRANSFER"
    items["vale"].update(conditioned=50, benefit=True)
    assert t.decision(items)[0] == "PARTIAL_GEOGRAPHIC_TRANSFER"


def test_exit_and_head():
    a = {"roots": {9: 1}, "outlet": np.array([0, 1, 2])}
    row = {"d": np.array([0, 2, 2]), "first": np.array([0, 9, 0])}
    groups = [{"code": 9, "bank": 0, "cells": 5}]
    y = np.array([10.0, 11.0, 10.0])
    assert t.eligible(a, {"R4": row}, y, y, groups) == []
    y[0] = 12
    assert t.eligible(a, {"R4": row}, y, y, groups) == [9]
    row["d"][1] = 1
    assert not t.eligible(a, {"R4": row}, y, y, groups)


def test_hard_guards():
    stats = {
        "new_sinks": 1,
        "closed_land": 1,
        "cycles": 0,
        "gained_classes": {"contradicted": 1},
        "switched_classes": {"contradicted": 0},
        "connected_land_m2": 400,
    }
    assert set(t.guards(stats, {}, stats)) == {"new_sinks", "closed_land", "gained_classes"}


def test_unchanged_cannot_pass():
    item = {
        "crossed": 10,
        "components": 8,
        "extra_parallel": 5,
        "d8_connected_cells": 70,
        "centerline_m": {"median": 3.0},
    }
    table = {"10000": {"pooled": item}}
    assert t.benefits(table, table)
