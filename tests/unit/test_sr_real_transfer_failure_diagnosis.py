"""Synthetic and receipt controls for the read-only I16A failure diagnosis."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
diag = importlib.import_module("diagnose_sr_real_transfer_failure")


def test_authenticate_exact_refs_and_reject_production_diff(monkeypatch):
    refs = {
        "branch": "feature/hydrology-sr-v1.1",
        "HEAD": diag.BASELINE,
        "origin/feature/hydrology-sr-v1.1": diag.BASELINE,
    }
    monkeypatch.setattr(diag.science, "refs", lambda: refs)
    changes = []
    monkeypatch.setattr(
        diag.science,
        "git",
        lambda *args: diag.PARENT if args[0] == "rev-parse" else "".join(changes),
    )
    assert diag.authenticate_head() == refs
    changes.append("models/deepdem_model.ckpt")
    with pytest.raises(ValueError, match="TRACKED_MUTATION"):
        diag.authenticate_head()
    refs["HEAD"] = diag.PARENT
    with pytest.raises(ValueError, match="WRONG_HEAD"):
        diag.authenticate_head()


def test_authenticate_failure_and_every_sealed_artifact(tmp_path, monkeypatch):
    transfer = diag.transfer
    monkeypatch.setattr(transfer, "OUT", tmp_path)
    artifact = tmp_path / "artifact.npy"
    artifact.write_bytes(b"original")
    decision = {
        "I16A_STATUS": "FAIL",
        "BASELINE_HEAD": diag.PARENT,
        "COMPLETED_ROI_COUNT": 9,
        "NONFINITE_VALID_OUTPUT_COUNT": 0,
        "NODATA_MISMATCH_PIXELS": 0,
        "DETERMINISM_STATUS": "PASS",
        "REFERENCE_VALUES_BLINDED": True,
        "PRODUCTION_CHANGE": False,
    }
    diag.write(tmp_path / "decision.json", decision)
    files = [diag.receipt(artifact), diag.receipt(tmp_path / "decision.json")]
    for index, name in enumerate(transfer.ROI_NAMES):
        counts = 757 if index == 0 else 0
        path = tmp_path / f"{name}.json"
        diag.write(
            path,
            {
                "hydrology": {
                    "M2": {
                        "new_robust_pits": counts,
                        "robust_downslope_loss": counts,
                    }
                }
            },
        )
        files.append(diag.receipt(path))
    diag.write(tmp_path / "final_seal.json", {"files": files})
    evidence, rows = diag.authenticate_i16a()
    assert len(evidence) == len(files) + 1
    assert len(rows) == 9
    artifact.write_bytes(b"modified")
    with pytest.raises(ValueError, match="CHANGED_BYTES"):
        diag.authenticate_i16a()


@pytest.mark.parametrize(
    "name", ["S02-I15", "S02-I13C", "referencias/MDT_RS.tif", "MDT_RS.tif", "Amapá.tif"]
)
def test_blind_path_rejected(tmp_path, name):
    with pytest.raises(ValueError, match="FORBIDDEN_DATA_PATH"):
        diag.assert_allowed(tmp_path / name)


def test_strict_d3_and_bilinear_reconstruction():
    transform = Affine(30, 0, 500, 0, -30, 1000)
    cols = np.indices((9, 9))[1].astype(np.float32)
    target = 9 + 3 * cols
    valid = np.ones_like(target, dtype=bool)
    coarse, base, residual, mask = diag.proxy.proxy(target, valid, transform, "EPSG:3857")
    np.testing.assert_array_equal(coarse, np.tile([12, 21, 30], (3, 1)))
    np.testing.assert_array_equal(base[4], [12, 12, 15, 18, 21, 24, 27, 30, 30])
    np.testing.assert_array_equal((base + residual)[mask], target[mask])
    assert (transform * Affine.scale(3)).a == 90
    valid[1, 1] = False
    coarse, base, _, mask = diag.proxy.proxy(target, valid, transform, "EPSG:3857")
    assert np.isnan(coarse[0, 0])
    assert not mask[:3, :3].any()
    assert np.isfinite(base[4:, 4:]).all()


def test_overlap_pairs_align_physical_coordinates_and_bin_both_edges():
    shape = (100, 200)
    w0, w1 = diag.tile_plan(shape)
    rows, cols = np.indices(shape)
    field = 100 * rows + cols
    tile_a = w0, field[diag.tile_region(w0)]
    tile_b = w1, field[diag.tile_region(w1)] + 0.5
    pair = diag.overlap_pair(tile_a, tile_b)
    assert pair["cols"][0, 0] == 112
    np.testing.assert_array_equal(pair["difference"], -0.5)
    assert pair["support_b"][50, 0] == 0
    assert pair["core_b"][50, 16] == 0
    stats = diag.overlap_analysis([tile_a, tile_b], np.ones(shape, bool))
    assert stats["OVERLAP_PIXEL_PAIRS"] == 3200
    assert stats["OVERLAP_P95_ABS_DIFF"] == 0.5
    assert stats["minimum_pair_support_edge"]["0-3"]["n"] > 0
    assert stats["minimum_pair_support_edge"]["16-31"]["n"] == 0


def test_phase_geometry_and_synthetic_grid_locked_anomaly():
    shape = (350, 360)
    canonical = diag.boundary_geometry(shape)
    shifted = diag.boundary_geometry(shape, 64)
    assert canonical["x"] == [128, 256]
    assert shifted["x"] == [64, 192, 320]
    for phase in (0, 64):
        coverage = np.zeros(shape, int)
        for w in diag.tile_plan(shape, phase):
            assert max(w.input_height, w.input_width) <= 160
            coverage[w.core_row_start : w.core_row_end, w.core_col_start : w.core_col_end] += 1
        np.testing.assert_array_equal(coverage, 1)
    a, b = [grid["boundary"].astype(float) for grid in (canonical, shifted)]
    valid = np.ones(shape, bool)
    result, _ = diag.phase_association(a, b, valid)
    assert result["SEAM_MOVES_WITH_GRID"] is True
    result, _ = diag.phase_association(a, a, valid)
    assert result["SEAM_MOVES_WITH_GRID"] == "ambiguous"


def test_monolithic_feasibility():
    assert diag.monolithic_possible((258, 258))
    assert not diag.monolithic_possible((258, 2006))
    assert not diag.monolithic_possible((8, 200))


def test_dose_is_exact_unclipped_and_no_alpha_is_selected():
    base = np.array([[2.0, 3.0, 1.0]])
    residual = np.array([[70.0, -80.0, 5.0]])
    valid = np.array([[True, True, False]])
    doses = list(diag.dose_surfaces(base, residual, valid))
    assert [a for a, _ in doses] == [0, 0.25, 0.5, 0.75, 1]
    for alpha, surface in doses:
        np.testing.assert_array_equal(surface[valid], (base + alpha * residual)[valid])
        assert np.isnan(surface[~valid]).all()
    contract = diag.preregistration()
    assert not contract["alpha_selection"]
    assert not contract["REMEDIATION_EXECUTED"]
    assert not contract["PRODUCTION_CHANGE"]
    assert contract["OPTIMIZER_STEPS"] == 0
    assert contract["no_I15_data_access"]
    assert contract["REFERENCE_VALUES_BLINDED"]


def test_interior_hydro_keeps_a_seam_pit_separate():
    shape = (256, 256)
    r, c = np.indices(shape)
    base = r * 0.1 + c * 0.2
    surface = base.copy()
    surface[64, 64] -= 5
    surface[128, 64] -= 5
    geometry = diag.boundary_geometry(shape)
    assert geometry["interior"][64, 64]
    assert not geometry["interior"][128, 64]
    counts, _, _ = diag.hydro_partition(base, surface, np.ones(shape, bool), geometry)
    assert counts["new_pits"] == counts["downloss"] == 2
    assert counts["INTERIOR"]["new_pits"] == counts["NEAR_SEAM"]["new_pits"] == 1
    assert counts["NEAR_INTERNAL_SEAM"]["downloss"] == 1


def test_percentiles_z_fractions_channel_order_and_mask():
    values = diag.distribution(np.array([-6, -4, 0, 4, 6], float))
    assert values["p50"] == 0
    assert values["p95"] == pytest.approx(5.6)
    assert values["abs_gt3_fraction"] == 0.8
    assert values["abs_gt5_fraction"] == 0.4
    assert diag.CHANNELS == ("B", "Red", "Green", "Blue", "NIR", "NDVI", "mask")
    x = np.zeros((7, 2, 2), np.float32)
    x[:6] = np.asarray(diag.transfer.training.MEAN, np.float32)[:, None, None]
    x[6, 0] = 1
    normalized = diag.normalized_values(x, x[6] == 1)
    assert diag.distribution(normalized[6])["mean"] == 0.5
    np.testing.assert_array_equal(normalized[:6], 0)
    np.testing.assert_array_equal(normalized, diag.transfer.normalize(x))


def test_independent_merge_and_fixed_rejection():
    shape = (100, 200)
    tiles = [
        (w, np.full((w.input_height, w.input_width), 2.0 + w.index)) for w in diag.tile_plan(shape)
    ]
    tiles[1][1][50, 5] = 51.0
    a, rejected = diag.independent_merge(tiles, shape)
    b, original_rejected = diag.transfer.merge_tiles(tiles, shape)
    np.testing.assert_allclose(a, b, atol=1e-12)
    assert rejected == original_rejected == 1
    assert {row[-1] for row in diag.adapter_table()} == {"IDENTICAL", "ANALOGOUS", "DIFFERENT"}


def test_grid_locked_periods_and_energy():
    shape = (64, 640)
    field = np.tile(np.sin(2 * np.pi * np.arange(shape[1]) / 32), (shape[0], 1))
    axis = diag.spectrum(field, np.eye(2))["axis"]["x"]
    assert set(axis["period_modes"]) == {"16", "32", "128", "160"}
    assert axis["period_modes"]["32"]["PSD"] == max(v["PSD"] for v in axis["period_modes"].values())
    assert axis["GRID_LOCKED_ENERGY_RATIO"] > 0.6


def test_verify_uses_receipts_only_and_preserves_mtimes(tmp_path, monkeypatch):
    out = tmp_path / "small"
    large = tmp_path / "large"
    report = tmp_path / "report.md"
    out.mkdir()
    large.mkdir()
    monkeypatch.setattr(diag, "OUT", out)
    monkeypatch.setattr(diag, "STORAGE", large)
    monkeypatch.setattr(diag, "REPORT", report)
    monkeypatch.setattr(diag, "authenticate_head", lambda: {})
    monkeypatch.setattr(diag, "model_forward", lambda *_: pytest.fail("verify attempted inference"))
    monkeypatch.setattr(diag, "raster_values", lambda *_: pytest.fail("verify opened a raster"))
    monkeypatch.setattr(diag, "proxy_sentinel", lambda *_: pytest.fail("verify attempted download"))
    report.write_text("sealed", encoding="utf-8")
    asset = large / "arrays.npz"
    asset.write_bytes(b"diagnostics")
    for key in (
        "decision",
        "preregistration",
        "execution",
        "domain",
        "adapter_contract",
        *diag.transfer.ROI_NAMES,
    ):
        diag.write(out / f"{key}.json", {})
    diag.write(out / "authentication.json", {"evidence": [diag.receipt(asset)]})
    diag.write(out / "preservation_before.json", [diag.receipt(report)])
    diag.write(out / "execution_source.json", diag.receipt(__file__))
    assert diag.seal() == 0
    prior = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    assert diag.verify() == 0
    assert prior == {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}


def test_new_forward_is_frozen_no_grad_and_single_target_scale():
    import torch

    class Frozen(torch.nn.Module):
        def forward(self, x):
            assert not torch.is_grad_enabled()
            assert x.device.type == "cpu"
            return x[:, :1] * 0 + 2

    model = Frozen().eval()
    counts = {}
    result = diag.model_forward(model, np.zeros((7, 16, 16)), counts, "control")
    np.testing.assert_array_equal(result, 2 * diag.transfer.training.SCALE)
    assert counts == {"control": 1}
    model.train()
    with pytest.raises(ValueError, match="NO_TRAINING"):
        diag.model_forward(model, np.zeros((7, 16, 16)), counts, "control")


def test_classification_keeps_incomplete_scale_unresolved():
    metrics = {"new_pits": 0, "downloss": 0}
    row = {
        "ROI": "ocean_core",
        "scale": {"status": "BLOCKED_SENTINEL"},
        "overlap": {"M2": {"OVERLAP_PIXEL_PAIRS": 0}},
        "dose": [{**metrics, "NEAR_SEAM": metrics, "INTERIOR": metrics} for _ in diag.ALPHAS],
        "adapter": {"status": "PASS"},
        "registration": {"status": "PASS"},
    }
    stats = diag.distribution(np.array([0, 1]))
    domain = {
        key: {"channels": dict.fromkeys(diag.CHANNELS, stats)} for key in ("TRAIN", "DEV", "REAL")
    }
    decision = diag.classify([row], domain)
    assert decision["I16A_DIAG_STATUS"] == "INCOMPLETE"
    assert decision["H1_SCALE_EXTRAPOLATION_FAILURE"] == "UNRESOLVED"
    assert decision["H5_ADAPTER_COMPOSITION_MISMATCH"] == "NOT_SUPPORTED"
    assert decision["PRIMARY_FAILURE_MECHANISM"] == "UNRESOLVED"
