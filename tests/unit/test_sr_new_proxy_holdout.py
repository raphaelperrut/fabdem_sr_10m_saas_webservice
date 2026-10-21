"""I13 contract tests with synthetic geometry/bytes only; no model execution."""

import ast
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_sr_new_proxy_holdout as h  # noqa: E402
import cleanup_sr_intermediate_checkpoints as c  # noqa: E402


@pytest.fixture
def checkpoint(tmp_path):
    folder = tmp_path / "outputs/diagnostics/M1/checkpoints"
    folder.mkdir(parents=True)
    p = folder / "epoch01.pt"
    p.write_bytes(b"historical state")
    row = {
        **c.identity(p),
        "known_hashes": [c.sha(p)],
        "tracked": False,
        "classification": "OPTIONAL_LARGE_ARTIFACT",
        "category": "INTERMEDIATE_M1_CHECKPOINTS",
    }
    return tmp_path, folder, p, row


@pytest.mark.skipif(not c.CANDIDATES.exists(), reason="sealed local I12 inventory unavailable")
def test_cleanup_only_i12_category():
    rows = c.read(c.CANDIDATES)
    selected = c.eligible_rows(rows)
    assert len(selected) == 22
    assert sum(r["bytes"] for r in selected) / c.c.GIB == 6.01724468357861
    assert not any(
        Path(r["path"]).name in {"epoch30.pt", "selected_checkpoint.pt"} for r in selected
    )
    assert len(rows) > len(selected)  # Other OPTIONAL categories are preserved.


@pytest.mark.parametrize("name", ["selected_checkpoint.pt", "epoch30.pt", "epoch31.pt"])
def test_selected_and_canonical_protected(checkpoint, name):
    root, folder, p, row = checkpoint
    other = folder / name
    other.write_bytes(p.read_bytes())
    with pytest.raises(ValueError, match="protected"):
        c.validate_candidate({**row, "path": str(other)}, set(), root, folder)


def test_tracked_protected(checkpoint):
    root, folder, p, row = checkpoint
    with pytest.raises(ValueError, match="tracked"):
        c.validate_candidate(row, {c.key(p)}, root, folder)


def test_checkpoint_sha_checked_immediately(checkpoint):
    root, folder, p, row = checkpoint
    assert c.validate_candidate(row, set(), root, folder) == row["sha256"]
    p.write_bytes(b"changed content!")
    row["bytes"] = p.stat().st_size
    with pytest.raises(ValueError, match="SHA"):
        c.validate_candidate(row, set(), root, folder)


def test_no_outside_path(checkpoint):
    root, folder, _, row = checkpoint
    with pytest.raises(ValueError, match="unsafe"):
        c.validate_candidate({**row, "path": str(root.parent / "epoch01.pt")}, set(), root, folder)


def test_exact_tombstone_only(checkpoint):
    _, _, p, row = checkpoint
    p.unlink()
    tombstone = {**row, "classification_after": c.REMOVED}
    assert (
        c.verify_records(row, {c.key(p): tombstone})[c.key(p)]
        == "AUTHORIZED_HISTORICAL_STATE_REMOVAL"
    )
    with pytest.raises(ValueError, match="missing"):
        c.verify_records(row, {c.key(p): {**tombstone, "sha256": "wrong"}})
    with pytest.raises(ValueError, match="missing"):
        c.verify_records(row)


def test_apply_exact_pinned_plan_and_deletion_manifest(checkpoint, monkeypatch):
    root, folder, _, template = checkpoint
    out = root / "audit"
    out.mkdir()
    rows = []
    for epoch in range(1, 23):
        p = folder / f"epoch{epoch:02}.pt"
        if not p.exists():
            p.write_bytes(f"epoch{epoch}".encode())
        rows.append(
            {
                **template,
                **c.identity(p),
                "known_hashes": [c.sha(p)],
                "classification_after": c.REMOVED,
            }
        )
    candidates = root / "i12.json"
    c.write(candidates, rows)
    c.write(out / "protected_manifest_before.json", {"files": rows})
    plan = {
        "files": rows,
        "candidate_inventory": c.identity(candidates),
        "protected_manifest": c.identity(out / "protected_manifest_before.json"),
    }
    c.write(out / "intermediate_checkpoint_cleanup_plan.json", plan)
    plan_hash = c.sha(out / "intermediate_checkpoint_cleanup_plan.json")
    c.write(out / "dry_run_receipt.json", {"plan": {"sha256": plan_hash}, "deleted": 0})
    monkeypatch.setattr(c, "CANDIDATES", candidates)
    monkeypatch.setattr(c, "authenticate", lambda *a, **k: {})
    monkeypatch.setattr(c.c, "tracked_paths", lambda: set())
    validator = c.validate_candidate
    monkeypatch.setattr(
        c, "validate_candidate", lambda row, tracked: validator(row, tracked, root, folder)
    )
    with pytest.raises(ValueError, match="hash"):
        c.apply("wrong", "intermediate-m1-checkpoints", out)
    assert all(Path(r["path"]).exists() for r in rows)
    c.apply(plan_hash, "intermediate-m1-checkpoints", out)
    manifest = c.read(out / "intermediate_checkpoint_deletion_manifest.json")
    assert manifest["CHECKPOINT_FILES_DELETED"] == 22
    assert all(not Path(r["path"]).exists() for r in rows)
    assert c.read(out / "dry_run_receipt.json")["deleted"] == 0
    with pytest.raises(ValueError, match="overwrite"):
        c.apply(plan_hash, "intermediate-m1-checkpoints", out)


def test_dry_run_has_no_unlink():
    tree = ast.parse(Path(c.__file__).read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "dry_run")
    assert not any(isinstance(n, ast.Attribute) and n.attr == "unlink" for n in ast.walk(node))


@pytest.mark.skipif(not c.I12.exists(), reason="sealed local I12 contracts unavailable")
def test_frozen_contracts_and_eval_consumed():
    assert c.sha(c.I12 / "loss_contract_m2_v1.json") == c.LOSS_SHA
    assert c.sha(c.I12 / "holdout_contract_v1.json") == c.HOLDOUT_SHA
    contract = c.read(c.I12 / "holdout_contract_v1.json")
    assert contract["old_EVAL_status"] == h.CONSUMED
    assert contract["TARGET_SCALE_M"] == h.SCALE
    assert contract["refit_normalization_on_holdout"] is False


def test_source_discovery_deterministic_restricted(tmp_path):
    (tmp_path / "z.tif").write_bytes(b"z")
    (tmp_path / "a.tiff").write_bytes(b"a")
    (tmp_path / "B04.tif").write_bytes(b"spectral")
    (tmp_path / "mosaico_sr_10m.tif").write_bytes(b"derived SR")
    (tmp_path / "mosaico_interpol_cubic.tif").write_bytes(b"derived interpolation")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "outputs/derived.tif").write_bytes(b"derived")
    paths, ignored = h.discover_paths([tmp_path])
    assert [p.name for p in paths] == ["a.tiff", "z.tif"]
    assert ignored
    with pytest.raises(ValueError, match="whole-drive"):
        h.discover_paths([Path(tmp_path.anchor)])


def synthetic_source(tmp_path):
    p = tmp_path / "native.tif"
    with rasterio.open(
        p,
        "w",
        driver="GTiff",
        width=6,
        height=6,
        count=1,
        dtype="int32",
        crs="EPSG:3857",
        transform=Affine(30, 0, 0, 0, -30, 0),
    ) as ds:
        ds.write(np.ones((6, 6), dtype=np.int32), 1)
    return p


def test_source_semantics_never_guessed(tmp_path):
    p = synthetic_source(tmp_path)
    row = h.source_inventory(p, [])
    assert not row["compatible"]
    assert row["numeric_semantics"] is None
    assert row["VERTICAL_DATUM_STATUS"] == "UNAUTHENTICATED"
    assert row["ground_spacing_m_range"][0] > 0


def test_new_same_task_source_requires_authenticated_physical_compatibility(tmp_path):
    p = synthetic_source(tmp_path)
    proof = {
        "path": str(p),
        "sha256": c.sha(p),
        "numeric_semantics": "float32(raw)*0.01; round2",
        "source_class": "LOCAL_NATIVE_NOMINAL30M_NUMERIC_CONVENTION",
    }
    assert not h.source_inventory(p, [proof])["compatible"]
    proof["resolution_compatibility"] = "SAME_PHYSICAL_PROXY_TASK"
    assert h.source_inventory(p, [proof])["compatible"]


def test_macroblock_geometry_uses_physical_grid_not_1065(tmp_path):
    p = synthetic_source(tmp_path)
    geometry = h.source_inventory(p, [])["geometry"]
    edge = geometry["macroblock_edge_pixels"]
    assert edge != 1065
    assert edge % 3 == 0
    assert edge >= 6 * 160
    assert geometry["minimum_macroblock_ground_edge_m"] >= 30000


def test_candidate_universe_uses_real_geometry_exclusion(tmp_path):
    p = synthetic_source(tmp_path)
    source = {
        "path": str(p),
        "sha256": "synthetic",
        "shape": [6, 6],
        "CRS": "EPSG:3857",
        "transform": [30, 0, 0, 0, -30, 0],
        "geometry": {"macroblock_edge_pixels": 3},
    }
    exclusions = {
        "entries": [
            {"id": "different-id", "group": "TRAIN", "CRS": "EPSG:3857", "bounds": [0, -90, 90, 0]}
        ]
    }
    rows = h.candidate_universe(source, exclusions)
    assert len(rows) == 4
    assert sum(r["eligible"] for r in rows) == 3
    assert rows[0]["overlap_exclusions"] == ["TRAIN:different-id"]


def test_authentication_refuses_wrong_head(monkeypatch):
    monkeypatch.setattr(c.c, "git", lambda *a, **k: "wrong")
    with pytest.raises(ValueError, match="CONTRACT_MISMATCH"):
        c.authenticate(full=False)


def test_source_selection_uses_geometry_priority_hash_only():
    def source(i, priority=1, n=20):
        return {
            "sha256": str(i),
            "CRS": "EPSG:3857",
            "transform": [30, 0, 0, 0, -30, 0],
            "shape": [1000, 1000],
            "numeric_semantics": "authenticated",
            "priority": priority,
            "compatible": True,
            "eligible_complete_blocks": n,
            "M1_error": i,
        }

    a, b = source(1), source(2)
    first = h.source_selection([a, b])
    a["M1_error"], b["M1_error"] = 999, -999
    assert h.source_selection([b, a]) is first
    assert h.source_selection([source(0, n=19)]) is None
    assert h.source_selection([source(1, priority=3), source(2, priority=1)])["sha256"] == "2"


def test_spatial_intersection_cross_crs():
    geographic = h.transformed_polygon([-1, -1, 1, 1], "EPSG:4326", "EPSG:3857")
    assert geographic.intersection(box(-100, -100, 100, 100)).area > 0
    assert geographic.intersection(box(500000, 500000, 600000, 600000)).is_empty


def candidates(n):
    return [
        {
            "qualified_id": str(i),
            "pixel_bounds": [i * 1200, 0, (i + 1) * 1200, 1200],
            "complete": True,
            "source_valid_geometry": True,
            "overlap_exclusions": [],
            "eligible": True,
        }
        for i in range(n)
    ]


@pytest.fixture
def source():
    return {"sha256": "abc", "CRS": "EPSG:3857", "transform": [30, 0, 0, 0, -30, 0]}


def test_exact20_canonical_hash_order(source):
    rows = candidates(30)
    chosen = h.select_twenty(source, rows)
    assert len(chosen) == 20
    assert chosen == h.select_twenty(source, list(reversed(rows)))
    expected = hashlib.sha256(
        json.dumps(
            [42, "abc", "EPSG:3857", source["transform"], rows[0]["pixel_bounds"]],
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    assert (
        next(r for r in h.select_twenty(source, rows[:20]) if r["qualified_id"] == "0")[
            "selection_key"
        ]
        == expected
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("complete", False),
        ("source_valid_geometry", False),
        ("overlap_exclusions", ["TRAIN:old"]),
        ("eligible", False),
    ],
)
def test_no_edge_or_overlap_promotion(source, field, value):
    rows = candidates(20)
    rows[0][field] = value
    with pytest.raises(ValueError, match="INSUFFICIENT"):
        h.select_twenty(source, rows)


def test_seal_and_overwrite_refusal(tmp_path):
    p = tmp_path / "seal.json"
    c.write(p, {"files": [], "hash": h.digest([1, 2])})
    before = c.sha(p)
    with pytest.raises(FileExistsError):
        c.write(p, {"overwritten": True})
    assert c.sha(p) == before


def sentinel_item(item_id, cloud):
    return {
        "id": item_id,
        "collection": "sentinel-2-l2a",
        "properties": {"eo:cloud_cover": cloud, "datetime": "2026-08-02T00:00:00Z"},
        "assets": {b: {"href": f"https://example.test/{b}"} for b in h.corpus.BANDS},
    }


def test_sentinel_full_pagination_deterministic_sort(monkeypatch):
    calls = []

    def fetch(url, body):
        calls.append(url)
        if len(calls) == 1:
            return {
                "features": [sentinel_item("z", 20)],
                "links": [{"rel": "next", "href": h.corpus.API + "/next", "method": "GET"}],
            }
        return {"features": [sentinel_item("a", 1)], "links": []}

    monkeypatch.setattr(h.corpus, "fetch_json", fetch)
    features, query = h.corpus.search_items([-1, -1, 1, 1])
    assert len(query["pages"]) == len(calls) == 2
    assert h.corpus.choose_item(features)[0]["id"] == "a"
    assert h.corpus.choose_item(list(reversed(features)))[0]["id"] == "a"


def test_cache_reuse_exact_identity():
    a = {
        "item_id": "x",
        "asset": "B04",
        "ETag": "etag",
        "version_id": None,
        "content_length": "100",
        "sha256": "abc",
    }
    assert h.cache_reusable(a, dict(a))
    for k in a:
        assert not h.cache_reusable(a, {**a, k: "changed"})


def test_disk_formula_and_boundary():
    required = 1000 * 1.25 + 2 * c.c.GIB
    assert h.disk_preflight({"raw": 1000}, int(required))["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS"
    assert (
        h.disk_preflight({"raw": 1000}, int(required) - 1)["DISK_PREFLIGHT_FOR_HOLDOUT"]
        == "BLOCKED"
    )


def test_frozen_numerics_channel_order_identity():
    raw = np.arange(36, dtype=np.int32).reshape(6, 6) * 100
    spectral = [np.full((6, 6), v, np.float32) for v in (1000, 2000, 3000, 4000)]
    transform = Affine(30, 0, 0, 0, -30, 0)
    arrays, report = h.mechanical_arrays(
        raw, np.ones_like(raw, bool), spectral, transform, "EPSG:3857"
    )
    inputs = arrays["inputs"]
    assert report["channel_order"] == h.CHANNELS
    np.testing.assert_array_equal(inputs[1], spectral[0] * np.float32(0.0001))
    np.testing.assert_array_equal(
        inputs[5], (inputs[4] - inputs[1]) / (inputs[4] + inputs[1] + np.float32(1e-6))
    )
    assert (inputs[6] == 1).all()
    coarse, valid = h.corpus.i08.degrade3(arrays["target_native_m"], np.ones_like(raw, bool))
    np.testing.assert_array_equal(coarse, [[7, 10], [25, 28]])
    base, _ = h.corpus.i08.bilinear_base(coarse, valid, transform, "EPSG:3857", raw.shape)
    assert base[0, 0] == 7
    assert base[-1, -1] == 28
    assert report["identity_max_abs_m"] <= 1e-5
    assert not any("mean_abs" in k or "MAE" in k for k in report)


def test_d3_strict9_valid():
    raw = np.ones((6, 6), np.float32)
    valid = np.ones_like(raw, bool)
    valid[0, 0] = False
    coarse, mask = h.corpus.i08.degrade3(raw, valid)
    assert not mask[0, 0]
    assert np.isnan(coarse[0, 0])


def test_nonfinite_blocks():
    raw = np.zeros((6, 6), np.float32)
    spectral = [np.ones_like(raw) for _ in range(4)]
    spectral[0][0, 0] = np.nan
    with pytest.raises(ValueError, match="nonfinite|NONFINITE"):
        h.mechanical_arrays(
            raw, np.ones_like(raw, bool), spectral, Affine(30, 0, 0, 0, -30, 0), "EPSG:3857"
        )


def test_patch_unique_and_geometric_only(source):
    rows = h.patch_index(candidates(2), source)
    assert len(rows) == len({tuple(r["core_bounds"]) for r in rows})
    assert all(r["core_bounds"][2] - r["core_bounds"][0] == 128 for r in rows)
    assert not any("target" in k.lower() for r in rows for k in r)
    with pytest.raises(ValueError, match="duplicate"):
        h.patch_index([candidates(1)[0], candidates(1)[0]], source)


def test_holdout_guard_no_reader_before_unlock():
    calls = []
    dataset = h.LockedHoldoutDataset({"evaluation_unlocked": False}, lambda i: calls.append(i))
    with pytest.raises(ValueError, match="LOCKED"):
        dataset[0]
    assert calls == []
    dataset.lock = {"evaluation_unlocked": True}
    with pytest.raises(ValueError, match="LOCKED"):
        dataset[0]


def test_no_training_models_or_refits_in_i13_code():
    forbidden = {
        "new_model",
        "load_model",
        "load_state_dict",
        "optimizer",
        "step",
        "backward",
        "fit_normalization",
        "fit_target_scale",
        "eval_forward",
        "train_epochs",
    }
    for path in (Path(h.__file__), Path(c.__file__)):
        tree = ast.parse(path.read_text())
        calls = {
            n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute | ast.Name)
        }
        assert not calls & forbidden


def test_no_performance_selection_reads():
    tree = ast.parse(Path(h.__file__).read_text())
    node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "candidate_universe"
    )
    attrs = {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
    assert "read_masks" in attrs
    assert "read" not in attrs  # Source validity only before membership seal.
