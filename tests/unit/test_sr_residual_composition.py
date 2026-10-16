"""Analytical controls for the diagnostic composition experiment; no model forward."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
diagnostic = importlib.import_module("ablate_sr_residual_composition")


@pytest.fixture(scope="module", autouse=True)
def scientific_runtime():
    output = diagnostic.ROOT / "outputs/diagnostics/S02-I06-residual-composition"
    if (output / "dependencies").exists():
        sys.path.insert(0, str(output / "dependencies"))
    pytest.importorskip("scipy", reason="diagnostic-only SciPy runtime required")
    diagnostic.scientific_libraries(output)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_gaussian_preserves_constant_units_and_dtype(dtype):
    base = np.full((65, 65), 237.5, dtype=dtype)
    trend = diagnostic.gaussian(base)
    assert trend.dtype == dtype
    np.testing.assert_allclose(trend, base, rtol=0, atol=1e-12)


def test_impulse_has_unit_mass_and_symmetric_finite_support():
    impulse = np.zeros((65, 65), dtype=np.float64)
    impulse[32, 32] = 1
    trend = diagnostic.gaussian(impulse)
    assert trend.sum() == pytest.approx(1.0, abs=1e-14)
    assert np.array_equal(trend, trend[::-1, :])
    assert np.array_equal(trend, trend[:, ::-1])
    assert np.count_nonzero(trend) == 41 * 41
    assert np.array_equal(trend, diagnostic.gaussian(impulse))


def test_composition_control_separates_smoothing_from_fixed_residual():
    y, x = np.indices((81, 81))
    base = 250.0 + 6 * ((x + y) % 2) + 0.1 * x
    residual = np.sin(x / 3) * 0.02
    trend = diagnostic.gaussian(base)
    current, notebook, control = base + residual, trend + residual, trend
    np.testing.assert_allclose(notebook - control, residual, rtol=0, atol=3e-14)
    np.testing.assert_allclose(notebook - current, trend - base, rtol=0, atol=6e-14)
    assert np.mean(np.abs(notebook - current)) > 100 * np.mean(np.abs(residual))


def test_mask_boundary_exclusion_prevents_fill_contamination():
    valid = np.ones((121, 121), dtype=bool)
    valid[:, :20] = False
    captured = np.where(valid, 100.0, 0.0)
    trend = diagnostic.gaussian(captured)
    strict = diagnostic.i04.complete_footprint(valid, 20, 20)
    assert strict.any()
    np.testing.assert_allclose(trend[strict], 100, rtol=0, atol=3e-14)
    assert trend[60, 20] < 60
    assert not strict[60, 20]


def test_regression_is_descriptive_and_recovers_known_linear_relation():
    h = np.arange(-100, 101, dtype=float)
    p = h * 0.003 + 0.01
    result = diagnostic.paired_highpass(p, h)
    fit = result["descriptive_regression_P_a_HB_plus_b"]
    assert fit["a"] == pytest.approx(0.003)
    assert fit["b"] == pytest.approx(0.01)
    assert result["correlation"]["Pearson"] == pytest.approx(1)
    assert result["correlation"]["Spearman"] == pytest.approx(1)
    assert result["regression_is_gain_source"] is False


def test_constant_ocean_does_not_fabricate_highpass_scale_ratio():
    result = diagnostic.paired_highpass(np.full((32, 32), 0.01), np.zeros((32, 32)))
    assert result["R_scale_std_P_over_HB"] is None
    assert result["R_abs_meanabs_P_over_HB"] is None
    assert result["correlation"]["Pearson"] is None


def test_signed_and_magnitude_associations_are_distinct():
    x = np.arange(-100, 101, dtype=float)
    result = diagnostic.relationships(x, {"terrain_complexity": np.abs(x)})
    assert result["terrain_complexity"]["signed"]["Pearson"] == pytest.approx(0, abs=1e-14)
    assert result["terrain_complexity"]["magnitude"]["Spearman"] == pytest.approx(1)


@pytest.mark.parametrize(
    ("ratio", "band"), [(1.0, "SMALL"), (0.96, "SMALL"), (0.9, "MODERATE"), (0.7, "LARGE")]
)
def test_attenuation_labels_do_not_claim_quality(ratio, band):
    result = diagnostic.attenuation(ratio)
    assert result["descriptive_band"] == band
    assert result["quality_gate"] is False


def test_existing_output_is_refused_before_any_model_load(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic, "ROOT", tmp_path)
    output = tmp_path / "outputs/diagnostics/fixture"
    output.mkdir(parents=True)
    preserved = output / "composition_definitions.json"
    preserved.write_text('{"sentinel":true}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["ablation", "--output-dir", str(output)])
    with pytest.raises(SystemExit) as error:
        diagnostic.main()
    assert error.value.code == 2
    assert preserved.read_text(encoding="utf-8") == '{"sentinel":true}'
