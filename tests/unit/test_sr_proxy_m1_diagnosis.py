"""Pure diagnostic contracts; no optimizer, training or EVAL inference."""

from __future__ import annotations

import ast
import importlib
import inspect
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("diagnose_sr_proxy_m1")


def test_checkpoint_frozen_identity_and_tamper_detection(tmp_path):
    assert m.CHECKPOINT_SHA == "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e"
    path = tmp_path / "identity.bin"
    path.write_bytes(b"original")
    record = m.identity(path)
    m.m1.corpus.verify_identity(record)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="HASH"):
        m.m1.corpus.verify_identity(record)


def test_errata_keeps_strict_zero_guard_and_corrected_twenty_block_median():
    assert m.errata.relative_improvement(0, 0.007595409377) == 0
    assert m.errata.baseline_zero_satisfied(0, 0.007595409377) is False
    assert m.errata.baseline_zero_satisfied(0, 0) is True
    rows = m.read(m.RUN / "proxy_eval_metrics_by_block.json")["blocks"]
    gates = m.read(m.RUN / "proxy_acceptance_gates.json")
    corrected, _ = m.errata.correct_relative_gate(rows, gates["accuracy"])
    assert corrected["median_relative_MAE_improvement"] == pytest.approx(0.20086738231147533)
    assert corrected["checks"]["median_5percent"] is True
    assert corrected["checks"]["baseline_zero"] is False
    assert corrected["status"] == "FAIL"


def test_eval_consumed_and_future_unbiased_reuse_prohibited():
    record = m.consumption_status()
    assert record["PROXY_EVAL_V2_STATUS"] == "CONSUMED_BY_M1_ONE_SHOT_EVALUATION"
    assert record["FUTURE_M2_REUSE_OF_EVAL_V2"] == "PROHIBITED_FOR_UNBIASED_MODEL_SELECTION"
    assert record["M2_INDEPENDENT_EVAL_REQUIREMENT"] == "NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED"
    assert record["PROXY_EVAL_NEW_FORWARDS"] == 0
    assert record["new_holdout_constructed"] is False


def test_exact_zero_and_all_bin_boundaries_without_epsilon():
    values = np.array([0, np.nextafter(0.0, 1.0), 0.1, 0.25, 0.5, 1, 2, 5, 10, 11])
    expected = [0, 1, 1, 2, 3, 4, 5, 6, 7, 8]
    np.testing.assert_array_equal(m.bin_indices(values), expected)
    np.testing.assert_array_equal(m.bin_indices(-values), expected)
    for i, edge in enumerate(m.EDGES[1:], 1):
        assert m.bin_indices(np.array([np.nextafter(edge, np.inf)]))[0] == i + 1
    table = m.bin_table(values * 0.5, values)
    assert sum(r["n"] for r in table) == len(values)
    assert table[0]["n"] == 1


def test_near_zero_boundaries_and_nonzero_subsets():
    target = np.array([0.0, -0.01, 0.05, -0.1, 0.25, np.nextafter(0.25, np.inf)])
    masks = m.near_masks(target)
    assert [int(v.sum()) for v in masks.values()] == [2, 3, 4, 5]
    stats = m.low_target_analysis(np.full(len(target), 0.01), target)
    assert stats["zero"]["fraction_exactly_zero"] == 0
    assert stats["zero"]["fractions_abs_le_m"]["0.01"] == 1
    assert stats["near"]["0.25"]["nonzero_target_n"] == 4
    assert stats["near"]["0.01"]["M1_MAE"] == pytest.approx(0.015)


def test_regression_calibration_ratios_signs_and_rank_ties():
    target = np.array([-4.0, -2, 0, 2, 4])
    prediction = 0.5 * target + 0.1
    record = m.calibration(prediction, target)
    assert record["descriptive_OLS_slope"] == pytest.approx(0.5)
    assert record["descriptive_OLS_intercept"] == pytest.approx(0.1)
    assert record["std_ratio"] == pytest.approx(0.5)
    assert record["Pearson"] == pytest.approx(1)
    assert record["Spearman"] == pytest.approx(1)
    assert record["sign_agreement"] == pytest.approx(0.8)
    np.testing.assert_array_equal(m.ranks(np.array([2, 1, 2, 4])), [2.5, 1, 2.5, 4])
    constant = m.calibration(np.ones(3), np.zeros(3))
    assert constant["descriptive_OLS_slope"] is None
    assert constant["std_ratio"] is None
    assert constant["Pearson"] is None


def test_epoch_trend_and_best_so_far_are_descriptive():
    descending = [{"epoch": e, "normalized_macro_MAE": 2 - 0.03 * e} for e in range(1, 31)]
    result = m.learning_curve(descending)
    assert result["TRAINING_HORIZON_SIGNAL"] == "STRONG"
    assert result["BEST_EPOCH_AT_LIMIT"] is True
    assert result["epochs20_30_linear"]["slope"] == pytest.approx(-0.03)
    assert result["epochs"][-1]["difference"] == pytest.approx(-0.03)
    rising = [{"epoch": e, "normalized_macro_MAE": 1 + 0.01 * e} for e in range(1, 31)]
    assert m.learning_curve(rising)["TRAINING_HORIZON_SIGNAL"] == "NONE"
    with pytest.raises(ValueError, match="LEARNING_HISTORY"):
        m.learning_curve(descending[:-1])


def test_macroblock_loss_weighting_and_overlapping_domains():
    target = np.array([0.0, 0, 0.05, 0.2, 2, 4])
    prediction = np.zeros(6)
    offsets = [
        {"block_id": "a", "start": 0, "end": 2, "patch_count": 1},
        {"block_id": "b", "start": 2, "end": 6, "patch_count": 2},
    ]
    record = m.domain_balance(prediction, target, offsets)
    assert record["blocks"][0]["pixel_weight"] == pytest.approx(1 / 3)
    assert record["blocks"][0]["equal_block_weight"] == 0.5
    assert record["blocks"][1]["approximate_L1_share"] == 1
    assert record["groups"]["exact_zero"]["pixel_fraction"] == pytest.approx(1 / 3)
    assert record["groups"]["abs_gt_1"]["L1_fraction"] == pytest.approx(6 / 6.25)


def test_four_connected_regions_bridge_and_diagonal():
    labels, n = m.connected_components(np.array([[1, 0, 1], [1, 1, 1], [0, 0, 0]], bool))
    assert n == 1
    assert labels[0, 0] == labels[0, 2] == 1
    _, n = m.connected_components(np.eye(4, dtype=bool))
    assert n == 4
    _, n = m.connected_components(np.zeros((3, 4), bool))
    assert n == 0


@pytest.mark.parametrize("split", ["PROXY_EVAL", "EVAL", "eval", "HOLDOUT", ""])
def test_no_eval_forward_rejected_before_model_call(split):
    def forbidden(_):
        pytest.fail("model must not be called")

    with pytest.raises(ValueError, match="EVAL_MODEL_FORWARD"):
        m.development_forward(forbidden, None, split)


def test_no_optimizer_or_checkpoint_writer_and_postmortem_has_no_model():
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert not any(
        isinstance(f, ast.Attribute)
        and f.attr in {"step", "backward", "zero_grad", "save", "Adam", "AdamW", "SGD"}
        for f in calls
    )
    assert "model" not in inspect.signature(m.eval_postmortem).parameters
    post = ast.parse(inspect.getsource(m.eval_postmortem))
    assert not any(
        isinstance(node, ast.Name) and node.id in {"development_forward", "predict", "new_model"}
        for node in ast.walk(post)
    )


def test_model_integrity_includes_scalar_batchnorm_buffers():
    import torch

    model = torch.nn.BatchNorm1d(2).eval().requires_grad_(False)
    before = m.model_state_hash(model)
    assert m.model_state_hash(model) == before
    with torch.no_grad():
        model.num_batches_tracked.add_(1)
    assert m.model_state_hash(model) != before


def test_exactly_one_next_class_for_every_signal_combination():
    keys = (
        "horizon_supported",
        "spectral_supported",
        "abstention_supported",
        "low_domain_supported",
        "sampling_imbalance_supported",
    )
    for bits in itertools.product((False, True), repeat=len(keys)):
        selected = m.choose_hypothesis(dict(zip(keys, bits, strict=True)))
        assert isinstance(selected, str)
        assert selected in m.CLASSES
    assert m.choose_hypothesis(dict.fromkeys(keys, False)) == m.CLASSES[5]
    assert m.choose_hypothesis(dict.fromkeys(keys, True)) == m.CLASSES[0]
    assert "EVAL" not in inspect.getsource(m.choose_hypothesis)


def test_horizon_cannot_be_selected_when_identity_worsens():
    target = np.array([0.0, 0, 0.01, -0.01, -3, 3])
    diagnostics = {}
    for split in ("TRAIN", "DEV"):
        prediction = 0.5 * target + 0.04
        diagnostics[split] = {
            "pooled_descriptive_only": m.calibration(prediction, target),
            "pooled_low_target": m.low_target_analysis(prediction, target),
        }
    checkpoints = []
    for epoch, bias in ((1, 0.02), (5, 0.025), (15, 0.03), (25, 0.035), (30, 0.04)):
        prediction = (0.3 + 0.005 * epoch) * target + bias
        checkpoints.append(
            {
                "epoch": epoch,
                "calibration": m.calibration(prediction, target),
                "low_target": m.low_target_analysis(prediction, target),
            }
        )
    score = m.hypothesis_scorecard(
        {"TRAINING_HORIZON_SIGNAL": "STRONG"},
        diagnostics,
        {"checkpoints": checkpoints},
        {"SPECTRAL_FALSE_DETAIL_SIGNAL": "WEAK"},
        {"pixel_weight_CV": 0, "weighting_vs_target_correlation": None},
        {"TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY": "SUPPORTED"},
    )
    assert score["H1"]["identity_no_late_degradation"] is False
    assert score["NEXT_TRAINING_HYPOTHESIS"] == "CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL"
    assert score["EVAL_used_for_hypothesis_selection"] is False


def test_feature_extraction_preserves_core_geometry_and_physical_units():
    y, x = np.mgrid[:160, :160]
    channels = np.ones((7, 160, 160), np.float32)
    channels[0] = x + 0.5 * y
    arrays = {"inputs": channels, "target": channels[0] + 0.1}
    patch = {"local_support": [0, 0, 160, 160]}
    grid = {"crs": "EPSG:3857", "transform": [32.0, 0.0, 0.0, 0.0, -32.0, 0.0]}
    features = m.feature_patch(arrays, patch, grid)
    assert features.shape == (128 * 128, len(m.FEATURE_NAMES))
    assert np.isfinite(features).all()
    np.testing.assert_array_equal(features[:, 0], channels[0, 16:144, 16:144].ravel())
    assert (features[:, 2] > 0).all()
    assert (features[:, 14] == 0).all()


def test_h3_temporal_stagnation_cannot_be_claimed_when_zero_error_improves():
    target = np.array([0.0, 0, 0.01, -0.01, -3, 3])
    first = np.array([0.1, 0.1, 0, 0, -0.3, 0.3])
    final = np.array([0.01, 0.01, 0.4, -0.4, -1.5, 1.5])
    checkpoints = [
        {
            "epoch": e,
            "calibration": m.calibration(p, target),
            "low_target": m.low_target_analysis(p, target),
        }
        for e, p in ((1, first), (25, final * 1.1), (30, final))
    ]
    diagnostics = {
        s: {
            "pooled_descriptive_only": m.calibration(final, target),
            "pooled_low_target": m.low_target_analysis(final, target),
        }
        for s in ("TRAIN", "DEV")
    }
    score = m.hypothesis_scorecard(
        {"TRAINING_HORIZON_SIGNAL": "STRONG"},
        diagnostics,
        {"checkpoints": checkpoints},
        {"SPECTRAL_FALSE_DETAIL_SIGNAL": "WEAK"},
        {"pixel_weight_CV": 0, "weighting_vs_target_correlation": None},
        {"TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY": "SUPPORTED"},
    )
    assert score["H3"]["material_exact_zero_improvement"] is True
    assert score["H3"]["zero_stagnation_criterion_met"] is False
    assert score["H3"]["status"] == "WEAK"
    assert score["NEXT_TRAINING_HYPOTHESIS"] == "CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL"


def test_markdown_table_escapes_absolute_value_bars():
    table = m.markdown_table(["|target|", "n"], [["|pred|", 5]])
    assert "\\|target\\|" in table
    assert "\\|pred\\|" in table


def test_prediction_reuse_has_no_model_forward_path():
    tree = ast.parse(inspect.getsource(m.phase_reuse))
    assert not any(
        isinstance(n, ast.Name) and n.id in {"development_forward", "predict", "new_model"}
        for n in ast.walk(tree)
    )


def test_overwrite_refusal_before_writing(tmp_path):
    path = tmp_path / "sealed.json"
    m.write(path, {"original": True})
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        m.exclusive(path)
    with pytest.raises(FileExistsError):
        m.write(path, {"replacement": True})
    assert path.read_bytes() == original
