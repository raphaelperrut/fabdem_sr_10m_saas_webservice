"""Analytical controls for the offline S02-I04 experiment and rejection rules."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.processing.tiling import (
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    _finalize_merge,
    _merge_tile_output,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
ablation = importlib.import_module("ablate_sr_tiling_merge")


def tiles(shape, value=7.25, overlap=16):
    plan = TilePlanner(TilePlannerConfig(tile_size=128, overlap=overlap)).plan(
        channel_count=7,
        height=shape[0],
        width=shape[1],
    )
    return [(w, np.full((w.input_height, w.input_width), value)) for w in plan.windows]


@pytest.mark.parametrize("variant", ablation.VARIANTS)
@pytest.mark.parametrize("shape", [(7, 9), (256, 256), (258, 273)])
def test_normalization_single_overlap_external_and_dimensions(variant, shape):
    output, weights = ablation.remerge(tiles(shape), shape, variant)
    assert output.shape == shape
    assert np.isfinite(output).all()
    assert (weights > 0).all()
    np.testing.assert_allclose(output, 7.25, atol=2e-15, rtol=0)
    np.testing.assert_allclose(output[[0, -1]], 7.25, atol=2e-15, rtol=0)


@pytest.mark.parametrize("variant", ablation.VARIANTS)
def test_convexity_symmetry_and_exact_repeat(variant):
    shape = (128, 256)
    data = tiles(shape)
    data[0][1][:] = 0
    data[1][1][:] = 2
    first, weights = ablation.remerge(data, shape, variant)
    second, repeated_weights = ablation.remerge(data, shape, variant)
    assert np.array_equal(first, second)
    assert np.array_equal(weights, repeated_weights)
    assert (first >= 0).all()
    assert (first <= 2).all()
    np.testing.assert_allclose(first + first[:, ::-1], 2, atol=1e-15, rtol=0)


def test_known_step_partition_spreads_transition_without_gain():
    shape = (128, 256)
    data = tiles(shape)
    data[0][1][:] = 0
    data[1][1][:] = 2
    crop, _ = ablation.remerge(data, shape, "core_crop")
    smooth, _ = ablation.remerge(data, shape, "distance_partition")
    assert crop[64, 128] - crop[64, 127] == 2
    assert smooth[64, 128] - smooth[64, 127] == 2 / 32
    assert smooth[64, 64] == 0
    assert smooth[64, 192] == 2


@pytest.mark.parametrize("variant", ablation.VARIANTS)
def test_zero_overlap_and_one_pixel_halo_have_safe_coverage(variant):
    for overlap in (0, 1):
        output, weights = ablation.remerge(tiles((129, 129), overlap=overlap), (129, 129), variant)
        assert np.isfinite(output).all()
        assert (weights > 0).all()


def test_nonfinite_raw_and_uncovered_pixels_are_rejected():
    data = tiles((256, 256))
    data[0][1][0, 0] = np.nan
    with pytest.raises(ValueError, match="invalid raw"):
        ablation.remerge(data, (256, 256), "cosine_halo")
    with pytest.raises(ValueError, match="uncovered"):
        ablation.remerge([], (256, 256), "core_crop")


def row(name, seam=0.08, gate="PASS"):
    return {
        "ROI": name,
        **{key: {"status": gate} for key in ("A", "B", "D", "E", "interior", "WATER")},
        "F": {
            "status": gate,
            "baseline_seam": 0.1,
            "candidate_seam": seam,
            "baseline_derivative": 0.2,
            "candidate_derivative": 0.19,
        },
    }


def test_selection_rejects_local_failure_despite_macro_improvement():
    score = {v: [row("a"), row("b", gate="FAIL")] for v in ablation.VARIANTS}
    decision = ablation.select_variant(score)
    assert decision["state"] == "NO_VARIANT_PASSES"
    assert decision["SELECTED_VARIANT"] is None


def test_selection_prefers_simplest_passing_not_hidden_score():
    score = {v: [row("a"), row("b")] for v in ablation.VARIANTS}
    score["distance_partition"][0]["F"]["candidate_seam"] = 0
    assert ablation.select_variant(score)["SELECTED_VARIANT"] == "core_crop"


def test_robust_hydrology_rejects_new_pit_and_reports_ambiguous_budget():
    old = np.tile(np.arange(7, dtype=float), (7, 1))
    # Break exact neighbor ties so the tested center is robust under frozen 2q.
    old += np.arange(7)[:, None] * 0.1
    new = old.copy()
    new[3, 3] = -10
    result = ablation.hydrology_gate(old, new, 0.01, np.ones(old.shape, dtype=bool))
    assert result["status"] == "FAIL"
    assert result["new_robust_pits"] == 1
    assert result["robust_downslope_loss"] == 1
    assert result["robust"] + result["ambiguous_budget"] == result["denominator"]


def test_no_boundary_does_not_become_zero_pass():
    residual = np.zeros((80, 80))
    absent = ablation.anchor.boundary_metrics(residual, [], "y")
    result = ablation.seam_comparison(absent, absent, 0.01)
    assert result["status"] == "NOT_ASSESSABLE_NO_SUPPORTED_BOUNDARY"


def test_valid_first_difference_without_second_stencil_is_partial():
    residual = np.zeros((258, 258))
    residual[-1] = np.nan
    metric = ablation.anchor.boundary_metrics(residual, [256], "y")
    result = ablation.seam_comparison(metric, metric, 0.01)
    assert result["status"] == "PARTIAL_DERIVATIVE_UNAVAILABLE"
    assert result["changes"]["derivative"] is None


def productive_merge(data, shape, strategy):
    merged = [[0.0] * shape[1] for _ in range(shape[0])]
    weights = [[0.0] * shape[1] for _ in range(shape[0])]
    for window, raw in data:
        _merge_tile_output(merged, weights, raw.tolist(), window, strategy)
    return np.asarray(_finalize_merge(merged, weights)), np.asarray(weights)


@pytest.mark.parametrize("shape", [(7, 9), (256, 256), (258, 273)])
def test_productive_cosine_normalization_coverage_dimensions_and_determinism(shape):
    data = tiles(shape)
    first, weights = productive_merge(data, shape, TileMergeStrategy.COSINE_FEATHER)
    second, _ = productive_merge(data, shape, TileMergeStrategy.COSINE_FEATHER)
    offline, _ = ablation.remerge(data, shape, "cosine_halo")
    assert first.shape == shape
    assert (weights > 0).all()
    assert np.isfinite(first).all()
    assert np.array_equal(first, second)
    np.testing.assert_allclose(first, 7.25, atol=2e-15, rtol=0)
    np.testing.assert_allclose(first, offline, atol=2e-15, rtol=0)


def test_productive_cosine_symmetric_known_step_smooths_support_entry():
    shape = (128, 256)
    data = tiles(shape)
    data[0][1][:] = 0
    data[1][1][:] = 2
    cosine, _ = productive_merge(data, shape, TileMergeStrategy.COSINE_FEATHER)
    linear, _ = productive_merge(data, shape, TileMergeStrategy.FEATHER)
    assert cosine[64, 113] - cosine[64, 112] < linear[64, 113] - linear[64, 112]
    np.testing.assert_allclose(cosine + cosine[:, ::-1], 2, atol=1e-15, rtol=0)
    assert cosine[64, 0] == 0
    assert cosine[64, -1] == 2


def test_productive_missing_weight_is_rejected_before_division():
    with pytest.raises(ApplicationError, match="did not cover"):
        _finalize_merge([[1.0]], [[0.0]])
