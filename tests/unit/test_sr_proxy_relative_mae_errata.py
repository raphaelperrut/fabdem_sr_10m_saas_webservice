"""Pure analytical correction: no model imports, instantiations or forwards."""

from __future__ import annotations

import copy
import importlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("errata_sr_proxy_relative_mae")


def test_zero_baseline_positive_candidate_has_zero_improvement_but_fails_guard():
    assert m.relative_improvement(0.0, 0.007595409377389508) == 0
    assert m.baseline_zero_satisfied(0.0, 0.007595409377389508) is False


def test_zero_baseline_exact_candidate_passes_guard():
    assert m.relative_improvement(0.0, 0.0) == 0
    assert m.baseline_zero_satisfied(0.0, 0.0) is True


def test_positive_baseline_uses_exact_ratio_without_epsilon():
    assert m.relative_improvement(2.0, 1.0) == 0.5
    assert m.baseline_zero_satisfied(2.0, 3.0) is True
    assert m.relative_improvement(1e-100, 0.0) == 1


def test_sealed_twenty_blocks_correct_median_without_changing_evidence():
    run = m.BASE / "run01"
    blocks = json.loads((run / "proxy_eval_metrics_by_block.json").read_text())["blocks"]
    gates = json.loads((run / "proxy_acceptance_gates.json").read_text())
    untouched_blocks, untouched_gates = copy.deepcopy(blocks), copy.deepcopy(gates)
    corrected, rows = m.correct_relative_gate(blocks, gates["accuracy"])
    assert len(rows) == 20
    assert corrected["median_relative_MAE_improvement"] == pytest.approx(0.2008673823, abs=1e-10)
    assert corrected["checks"]["median_5percent"] is True
    assert corrected["checks"]["baseline_zero"] is False
    assert corrected["status"] == "FAIL"
    zero = next(row for row in rows if row["block_id"] == "r002_c008")
    assert zero["relative_MAE_improvement"] == 0
    assert zero["baseline_zero"] is False
    assert blocks == untouched_blocks
    assert gates == untouched_gates
    assert corrected["macro"] == gates["accuracy"]["macro"]
    for key in ("macro_MAE", "macro_RMSE", "fraction_70percent", "bootstrap_upper"):
        assert corrected["checks"][key] == gates["accuracy"]["checks"][key]


def test_incomplete_block_set_is_rejected():
    with pytest.raises(ValueError, match="20 unique"):
        m.correct_relative_gate([], {})
