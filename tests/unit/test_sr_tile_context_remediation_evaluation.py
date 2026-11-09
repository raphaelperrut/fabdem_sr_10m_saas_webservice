"""R1 synthetic controls. These fixtures never perform a real M2 forward."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r1 = importlib.import_module("evaluate_sr_tile_context_remediation")
r0 = r1.r0


@pytest.mark.parametrize("invalid", [None, "branch", "head", "origin", "parent", "tracked"])
def test_exact_git_auth(monkeypatch, invalid):
    refs = {
        ("branch", "--show-current"): ("branch", r0.BRANCH),
        ("rev-parse", "HEAD"): ("head", r1.HEAD),
        ("rev-parse", f"refs/remotes/origin/{r0.BRANCH}"): ("origin", r1.HEAD),
        ("rev-parse", "HEAD^"): ("parent", r0.HEAD),
        ("diff", "HEAD", "--name-only"): ("tracked", ""),
        ("diff", "--cached", "--name-only"): ("index", ""),
    }

    def git(*args):
        label, value = refs[args]
        return "wrong" if invalid == label else value

    monkeypatch.setattr(r0, "git", git)
    if invalid is None:
        r1.authenticate_head()
    else:
        with pytest.raises(ValueError, match="WRONG|MUTATION"):
            r1.authenticate_head()


def test_contract_sha_fail_closed_before_any_metadata_or_forward(monkeypatch):
    monkeypatch.setattr(r1, "sha", lambda _: "wrong")
    monkeypatch.setattr(r1, "read", lambda _: pytest.fail("read after failed R0 hash"))
    monkeypatch.setattr(r1, "load_m2", lambda _: pytest.fail("checkpoint loaded"))
    with pytest.raises(ValueError, match="BLOCKED_R0_CONTRACT_MISMATCH"):
        r1.authenticate_contract()


def test_frozen_contract_and_checkpoint_authenticated():
    contract = r1.authenticate_contract()
    assert r1.sha(r1.R0_PATH) == r1.R0_SHA
    assert r1.sha(r0.CHECKPOINT) == r0.M2_SHA
    assert contract["I16A_R0_STATUS"] == "PASS_DESIGN_ONLY"
    assert contract["baseline"]["I16A_STATUS"] == "FAIL"
    assert contract["baseline"]["I16A_DIAG_STATUS"] == "PASS"
    assert len(contract["candidates"]) == 5


@pytest.mark.parametrize(
    ("name", "support", "core", "margin", "overlap"),
    [
        ("C0_CURRENT", 160, 128, 16, 32),
        ("A1_CORE96", 160, 96, 32, 64),
        ("A2_CORE64", 160, 64, 48, 96),
        ("B1_SUPPORT192", 192, 128, 32, 64),
        ("B2_SUPPORT256", 256, 128, 64, 128),
    ],
)
def test_exact_geometry_coverage_crop_input_and_centers(name, support, core, margin, overlap):
    geometry = next(g.record(True) for g in r0.GEOMETRIES if g.name == name)
    assert tuple(
        geometry[k] for k in ("support", "core", "stride", "context_margin", "support_overlap")
    ) == (support, core, core, margin, overlap)
    h, w = 285, 349
    rr, cc = np.indices((h, w))
    values = (rr - cc) / 64
    valid = (rr + cc) % 11 != 0
    x = np.stack([*(values + i for i in range(6)), valid]).astype(np.float32)
    digest = r1.logical(x)
    affine = Affine(10, 0, 1000, 0, -10, 2000)
    windows = r1.plan_tiles((h, w), geometry)
    last = windows[-1]
    assert (last.core_row_end, last.core_col_end) == (h, w)
    assert (last.input_row_end, last.input_col_end) == (h, w)
    assert windows[1].core_col_start == core
    assert windows[0].input_col_start == windows[0].input_row_start == 0
    tiles = []
    for window in windows:
        r, c = r1.diag.tile_region(window)
        assert (affine * Affine.translation(c.start, r.start)) * (0.5, 0.5) == (
            affine * (c.start + 0.5, r.start + 0.5)
        )
        tiles.append((window, x[0, r, c]))
    result, rejected, coverage = r1.merge_checked(tiles, (h, w))
    assert r1.logical(x) == digest
    assert coverage["one_core_per_cell"]
    assert coverage["weight_min"] >= 1
    assert rejected == 0
    assert result.shape == (h, w)
    np.testing.assert_allclose(result, values, atol=1e-12, rtol=0)
    sr, _ = r1.transfer.compose(values, result, valid)
    np.testing.assert_array_equal(np.isfinite(sr), valid)


def test_fixed_c0_interior_across_all_geometries():
    r, c = np.indices((257, 259))
    base = (r + 2 * c) / 10
    surface = base.copy()
    surface[64, 64] -= 5
    surface[128, 50] -= 5
    values = [r1.hydro(base, surface, np.ones(base.shape, bool), g.core) for g in r0.GEOMETRIES]
    assert len({v["fixed_interior_mask_sha256"] for v in values}) == 1
    assert all(v["INTERIOR"]["new_pits"] == 1 for v in values)
    assert all(v["NEAR_SEAM"]["new_pits"] == 1 for v in values)
    assert values[2]["candidate_native"]["interior_pits"] == 0


def test_overlap_bins_use_matching_physical_pixels():
    geometry = r0.GEOMETRIES[2].record(True)
    shape = (120, 192)
    windows = r1.plan_tiles(shape, geometry)
    surface = np.arange(np.prod(shape)).reshape(shape).astype(float)
    tiles = [(w, surface[r1.diag.tile_region(w)] + w.index) for w in windows]
    result = r1.overlap(tiles, np.ones(shape, bool))
    assert result["OVERLAP_PIXEL_PAIRS"] > 0
    assert result["OVERLAP_P50_ABS_DIFF"] > 0
    assert result["minimum_pair_support_edge"][">=32"]["n"] > 0


def summary(geometry, *, eligible=True):
    return {
        **r0.TECHNICAL,
        **r0.HYDRO,
        "TECHNICAL_ELIGIBILITY": True,
        "CANDIDATE_ELIGIBLE": eligible,
        "gate_f_by_roi": dict.fromkeys(r0.ROI_NAMES, "PASS" if eligible else "FAIL"),
        "matched_supported_seam_scores": dict.fromkeys(r0.ROI_NAMES, [(1.0, 0.0)]),
        "EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC": 1.0,
        "EQUAL_ROI_MACRO_SEAM_INCREASE_VS_LEGACY": 1.0,
        "FIXED_C0_MACRO_MAX_SUPPORTED": 1.0,
        "MEAN_OVERLAP_P95_ABS_DIFF": 1.0,
        "geometry": geometry,
        "GATE_F_PASS_ROI_COUNT": 9 if eligible else 0,
        "GATE_E_PASS_ROIS": 0,
    }


@pytest.mark.parametrize(("key", "limit"), list(r0.HYDRO.items()))
def test_each_hydro_boundary_inclusive(key, limit):
    data = summary(r0.GEOMETRIES[1].record(True))
    assert r0.eligible(data)
    data[key] = limit + 1
    assert not r0.eligible(data)


def test_gate_f_eight_of_nine_and_nodata_fail():
    data = summary(r0.GEOMETRIES[1].record(True))
    data["gate_f_by_roi"][r0.ROI_NAMES[0]] = "FAIL"
    assert not r0.eligible(data)
    data["gate_f_by_roi"][r0.ROI_NAMES[0]] = "PASS"
    assert r0.eligible(data)
    data["NODATA_MISMATCH_PIXELS"] = 1
    assert not r0.eligible(data)


def test_no_selection_one_and_lexicographic_selection():
    geometries = [g.record(True) for g in r0.GEOMETRIES]
    contract = {"candidates": geometries, "GATE_F": {"quantum_m": 0.01}, "SELECTION_RULE": r0.RULE}
    results = {g["id"]: summary(g, eligible=False) for g in geometries}
    a, b = geometries[1], geometries[-1]
    assert r1.finalize_selection(results, contract)["SELECTED_CANDIDATE"] is None
    results[a["id"]] = summary(a)
    assert r1.finalize_selection(results, contract)["SELECTED_CANDIDATE"] == a["id"]
    results[b["id"]] = summary(b)
    assert r1.finalize_selection(results, contract)["SELECTED_CANDIDATE"] == a["id"]
    results[b["id"]]["matched_supported_seam_scores"] = dict.fromkeys(r0.ROI_NAMES, [(0.9, 0.0)])
    assert r1.finalize_selection(results, contract)["SELECTED_CANDIDATE"] == b["id"]
    with pytest.raises(ValueError, match="WRONG_CANDIDATE_SET"):
        r1.finalize_selection({**results, "sixth": summary(b)}, contract)


def test_verify_checks_receipts_without_writes_or_science(tmp_path, monkeypatch):
    out, storage = tmp_path / "small", tmp_path / "large"
    out.mkdir()
    storage.mkdir()
    report = tmp_path / "report.md"
    monkeypatch.setattr(r1, "OUT", out)
    monkeypatch.setattr(r1, "STORAGE", storage)
    monkeypatch.setattr(r1, "REPORT", report)
    monkeypatch.setattr(r1, "authenticate_head", lambda: None)
    monkeypatch.setattr(r1, "authenticate_contract", lambda: {})
    monkeypatch.setattr(r1, "load_m2", lambda _: pytest.fail("verify loaded weights"))
    monkeypatch.setattr(r1, "load_roi", lambda _: pytest.fail("verify read raster inputs"))
    monkeypatch.setattr(r1, "evaluate_roi", lambda *_: pytest.fail("verify evaluated science"))
    monkeypatch.setattr(r1, "NAMES", ("C0_CURRENT",))
    monkeypatch.setattr(r0, "ROI_NAMES", ("one",))
    d = out / "C0_CURRENT"
    d.mkdir()
    for path in (
        out / "selection_receipt.json",
        out / "pre_execution_validation.json",
        d / "summary.json",
        d / "one.json",
    ):
        r1.write(path, {})
    r1.write(
        out / "execution_receipt.json",
        {"R0_CONTRACT_SHA256": r1.R0_SHA, "historical_artifacts": []},
    )
    manifest = out / "result_manifest.json"
    artifacts = [r1.receipt(path) for path in out.rglob("*.json")]
    decision = {"I16A_R1_STATUS": "PASS"}
    r1.write(manifest, {"decision": decision, "artifacts": artifacts})
    digest = r1.sha(manifest)
    r1.write(out / "decision.json", {**decision, "TILE_CONTEXT_REMEDIATION_RESULT_SHA256": digest})
    report.write_text(digest, encoding="utf-8")
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    monkeypatch.setattr(r1, "write", lambda *_: pytest.fail("verify wrote bytes"))
    r1.verify()
    assert {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")} == before
    (d / "one.json").write_bytes(b"bad")
    with pytest.raises(ValueError, match="CHANGED_BYTES"):
        r1.verify()


def test_state_fingerprint_hashes_scalar_batchnorm_buffer():
    import torch

    model = torch.nn.BatchNorm2d(2).eval()
    name = "num_batches_tracked"
    assert model.state_dict()[name].ndim == 0
    before = r1.state_fingerprint(model)
    assert r1.state_fingerprint(model) == before
    assert before["weight"] == r1.logical(model.weight.detach().numpy())

    model.num_batches_tracked.add_(1)
    after = r1.state_fingerprint(model)
    assert {key for key in before if before[key] != after[key]} == {name}

    vector = torch.nn.Module()
    vector.register_buffer(name, model.num_batches_tracked.reshape(1))
    assert r1.state_fingerprint(vector)[name] != after[name]
