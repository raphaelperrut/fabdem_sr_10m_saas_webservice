"""Causal channel intervention and frozen downstream analytical controls."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from dtm_sr.application.processing.residual_acceptance import accepts_residual_contribution
from dtm_sr.application.processing.tiling import (
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    _finalize_merge,
    _merge_tile_output,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
diagnostic = importlib.import_module("ablate_sr_spectral_input_domain")


def fixture_tensor():
    rng = np.random.default_rng(42)
    x = rng.uniform(-0.01, 0.9, size=(1, 7, 5, 7)).astype(np.float32)
    x[:, 0] *= 1000
    x[:, 6] = (x[:, 6] > 0.3).astype(np.float32)
    x[:, 1:5, 0, :2] = 0
    return x


def test_only_four_spectral_channels_change_without_mutating_capture():
    x = fixture_tensor()
    original = x.copy()
    y = diagnostic.intervene(x)
    assert x.tobytes() == original.tobytes()
    assert y.dtype == np.float32
    assert y.shape == x.shape
    for channel in (0, 5, 6):
        assert y[:, channel].tobytes() == x[:, channel].tobytes()
    np.testing.assert_array_equal(y[:, 1:5], np.multiply(x[:, 1:5], np.float32(10000)))


def test_ndvi_is_preserved_even_when_not_algebraically_consistent():
    x = fixture_tensor()
    x[:, 5] = np.float32(-0.31234567)
    y = diagnostic.intervene(x)
    assert y[:, 5].tobytes() == x[:, 5].tobytes()
    assert not np.allclose(y[:, 5], (y[:, 4] - y[:, 1]) / (y[:, 4] + y[:, 1] + 1e-10))


def test_mask_is_never_inverted_and_channel_order_is_checked():
    x = fixture_tensor()
    y = diagnostic.intervene(x, diagnostic.ORDER)
    assert y[:, 6].tobytes() == x[:, 6].tobytes()
    with pytest.raises(ValueError, match="order"):
        diagnostic.intervene(x, tuple(reversed(diagnostic.ORDER)))


def test_zero_negative_and_signed_zero_without_clipping():
    x = fixture_tensor()
    x[:, 1:5, 0, :3] = np.array([0.0, -0.0, -0.1], dtype=np.float32)
    y = diagnostic.intervene(x)
    assert np.all(y[:, 1:5, 0, 0] == 0)
    assert np.signbit(y[:, 1:5, 0, 1]).all()
    np.testing.assert_array_equal(y[:, 1:5, 0, 2], np.float32(-1000))


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf, np.finfo(np.float32).max])
def test_nonfinite_input_or_multiplication_overflow_is_rejected(value):
    x = fixture_tensor()
    x[0, 1, 0, 0] = value
    with pytest.raises(ValueError, match="nonfinite"):
        diagnostic.intervene(x)


@pytest.mark.parametrize("dtype", [np.float64, np.int32])
def test_input_dtype_is_not_silently_reinterpreted(dtype):
    with pytest.raises(ValueError, match="float32"):
        diagnostic.intervene(fixture_tensor().astype(dtype))


def test_repeat_and_channel_hashes_authenticate_the_same_intervention():
    x = fixture_tensor()
    y = diagnostic.intervene(x)
    repeated = diagnostic.intervene(x)
    assert diagnostic.i04.tensor_hash(y) == diagnostic.i04.tensor_hash(repeated)
    assert diagnostic.i04.tensor_hash(x) != diagnostic.i04.tensor_hash(y)
    for channel in range(7):
        same = diagnostic.i05.logical_hash(x[:, channel]) == diagnostic.i05.logical_hash(
            y[:, channel]
        )
        assert same == (channel in diagnostic.FIXED)


def test_p1_cosine_normalization_and_b_plus_p_remain_operational():
    config = TilePlannerConfig(tile_size=3, overlap=1)
    assert config.merge_strategy is TileMergeStrategy.COSINE_FEATHER
    windows = TilePlanner(config).plan(channel_count=7, height=3, width=6).windows
    total, weights = [[0.0] * 6 for _ in range(3)], [[0.0] * 6 for _ in range(3)]
    rejected = 0
    for window, value in zip(windows, (51.0, -5.0), strict=True):
        raw = np.full((window.input_height, window.input_width), value).tolist()
        rejected += _merge_tile_output(
            total, weights, raw, window, config.merge_strategy, max_abs_residual_m=diagnostic.LIMIT
        )
    p = np.asarray(_finalize_merge(total, weights, empty_as_zero=True))
    assert rejected > 0
    # The outer halo sample has zero geometric weight in this one-pixel fixture.
    assert np.all(p[:, :3] == 0)
    assert np.all(p[:, 3:] == -5)
    base = np.full((3, 6), 123.0)
    applied = np.where(accepts_residual_contribution(-5, diagnostic.LIMIT), p, 0)
    np.testing.assert_array_equal(base + applied, np.where(p == 0, 123, 118))


def test_existing_forward_results_are_refused_without_any_new_forward(tmp_path):
    (tmp_path / "intervention_contract.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError, match="refusing"):
        diagnostic.forwards(tmp_path)


@pytest.mark.parametrize(
    ("ratio", "band"),
    [
        (1.2499, "SMALL_RESPONSE"),
        (1.25, "MODERATE_RESPONSE"),
        (2.0, "MODERATE_RESPONSE"),
        (2.00001, "LARGE_RESPONSE"),
    ],
)
def test_magnitude_bands_are_frozen_at_requested_boundaries(ratio, band):
    assert diagnostic.magnitude_band(ratio) == band


def test_guard_safety_thresholds_use_strict_requested_fractions():
    raw = np.zeros(1000)
    raw[:10] = 51
    assert diagnostic.stability(raw) == "GUARD_ACTIVE"
    raw[10] = 51
    assert diagnostic.stability(raw) == "UNSTABLE_GUARD_DOMINATED"
    raw[:] = 0
    raw[:100] = 11
    assert diagnostic.stability(raw) == "STABLE"
    raw[100] = 11
    assert diagnostic.stability(raw) == "EXTREME_MAGNITUDE_SHIFT"
    raw[0] = np.nan
    assert diagnostic.stability(raw) == "UNSTABLE"


def test_changed_s0_is_rejected_before_a_model_call(tmp_path, monkeypatch):
    x = fixture_tensor()
    delivered = x.copy()
    delivered[0, 0, 0, 0] += 1
    monkeypatch.setattr(diagnostic.i04, "load_captured_tensor", lambda *_: (x, None))
    forward = {"file": {"path": "fixture"}, "tensor_logical_sha256": "unused"}
    wrapper = diagnostic.CapturedIntervention(
        object(), [forward], tmp_path, "S0", 1, "fixture", 0, None
    )
    with pytest.raises(ValueError, match="S0 input differs"):
        wrapper.predict(
            SimpleNamespace(values=delivered[0].tolist(), channel_order=diagnostic.ORDER)
        )
    assert wrapper.rows == []


def test_actual_downstream_preserves_b_plus_p_post50_rounding_and_nodata():
    chunk = {
        "grid": {
            "crs": "EPSG:3857",
            "transform": [10, 0, 0, 0, -10, 0],
            "height": 1,
            "width": 6,
            "resolution": [10, 10],
        },
        "threshold_m": 50,
        "rounding_decimals": 2,
    }
    base = np.full((1, 6), 100.0)
    invalid = np.zeros((1, 6), dtype=bool)
    invalid[0, 5] = True
    p = np.array([[0.123456, -0.23456, 50, -50, 50.00001, 1]])
    result = diagnostic.i04.local_downstream(
        p, {"B_current": base, "source_invalid": invalid}, chunk
    )
    np.testing.assert_allclose(
        result["C_current"], [[100.12, 99.77, 150, 50, 100, -9999]], atol=1e-5
    )
    assert result["U"][0, 0] == 100 + p[0, 0]
    assert result["rejected"][0, 4]
    assert result["A_local"][0, 5] == 0


def test_highpass_classification_preserves_the_six_of_nine_rule():
    cases = [{"properties_met": 3}] * 5 + [{"properties_met": 1}] * 4
    assert diagnostic.hp_classification(cases) == "NOT_SUPPORTED"
    cases[5] = {"properties_met": 2}
    assert diagnostic.hp_classification(cases) == "WEAKLY_SUPPORTED"
    cases[5] = {"properties_met": 3}
    assert diagnostic.hp_classification(cases) == "SUPPORTED"
