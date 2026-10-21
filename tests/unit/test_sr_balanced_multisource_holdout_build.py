"""I13C mechanics on synthetic rasters; never substitute mocks for real PASS."""

import ast
import copy
import io
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_sr_balanced_multisource_holdout as b  # noqa: E402
from fathom_values import FathomValues, convert_fathom_raw_to_meters  # noqa: E402


def metadata(group="FATHOM_AMAPA"):
    top = 1.000138888888889 if group == "FATHOM_AMAPA" else -28.999861111111112
    transform = Affine(1 / 3600, 0, -52.00013888888889, 0, -1 / 3600, top)
    return {
        "path": f"D:/synthetic/{group}.tif",
        "CRS": "EPSG:4326",
        "EPSG": 4326,
        "CRS_WKT": b.q.CRS.from_epsg(4326).to_wkt(),
        "transform": list(transform)[:6],
        "width": 3600,
        "height": 3600,
        "shape": [3600, 3600],
        "bands": 1,
        "bounds": [transform.c, top - 1, transform.c + 1, top],
        "WGS84_bounds": [transform.c, top - 1, transform.c + 1, top],
        "dtype": ["int32"],
        "nodata": [-32768],
        "metadata_scale": [1.0],
        "metadata_offset": [0.0],
        "tags": dict(b.d.PRODUCT),
    }


def neighbor(group, direction):
    row = metadata(group)
    anchor = b.d.lattice_anchor(group, row)
    candidate = next(
        c for c in b.d.neighbor_candidates(group, row, anchor) if c["direction"] == direction
    )
    result = copy.deepcopy(row)
    result["bounds"] = candidate["WGS84_bounds"]
    result["WGS84_bounds"] = candidate["WGS84_bounds"]
    result["transform"][2], result["transform"][5] = result["bounds"][0], result["bounds"][3]
    result["path"] = "D:/synthetic/misleading_name.tif"
    return row, anchor, candidate, result


@pytest.mark.parametrize("bad_ref", ["HEAD", "origin/feature/hydrology-sr-v1.1", "main"])
def test_head_mismatch_before_discovery(monkeypatch, bad_ref):
    def git(*args):
        if args[0] == "rev-parse":
            if args[1] == bad_ref:
                return "bad"
            return (
                b.EXPECTED_HEAD
                if args[1] in ("HEAD", "origin/feature/hydrology-sr-v1.1")
                else b.d.PROTECTED
            )
        return "feature/hydrology-sr-v1.1"

    monkeypatch.setattr(b.h.cleanup.c, "git", git)
    with pytest.raises(ValueError, match="CONTRACT_MISMATCH"):
        b.check_head()


@pytest.mark.parametrize(
    "name",
    [
        "manifest_after.json",
        "fathom_scale_contract.json",
        "multi_source_holdout_contract_v1.json",
        "n00w052.tif",
    ],
)
def test_contract_mismatch_cannot_create_output(tmp_path, monkeypatch, name):
    monkeypatch.setattr(b, "check_head", lambda: {})
    monkeypatch.setattr(b.h.cleanup, "verify_records", lambda *a, **kw: {})
    monkeypatch.setattr(b.h, "read", lambda p: {"I13B_STATUS": "PASS_DESIGN_ONLY"})

    def identity(path, expected):
        if Path(path).name == name:
            raise ValueError("BLOCK_CONTRACT_MISMATCH")
        return {"path": str(path), "sha256": expected}

    monkeypatch.setattr(b.d, "check_identity", identity)
    out = tmp_path / "not_created"
    with pytest.raises(ValueError, match="CONTRACT_MISMATCH"):
        b.phase_authenticate(out)
    assert not out.exists()


def synthetic_raster(
    tmp_path, name="random_name.tif", *, width=990, height=990, dc=0, dr=0, group="FATHOM_AMAPA"
):
    p = tmp_path / name
    t = Affine(*metadata(group)["transform"]) * Affine.translation(dc, dr)
    with rasterio.open(
        p,
        "w",
        driver="GTiff",
        crs="EPSG:4326",
        transform=t,
        width=width,
        height=height,
        count=1,
        dtype="int32",
        nodata=-32768,
        compress="deflate",
    ) as ds:
        ds.write(np.full((height, width), 10000, np.int32), 1)
        ds.update_tags(**b.d.PRODUCT)
    row = b.d.metadata_only(p)
    row["WGS84_bounds"] = list(row["bounds"])
    return row


def test_discovery_matches_bounds_filename_only_hint_and_skips_truth(tmp_path):
    row = synthetic_raster(tmp_path)
    references = tmp_path / "referencias"
    references.mkdir()
    (references / "must_never_be_opened.tif").write_bytes(b"not a raster")
    (tmp_path / "fake_neighbor.tif.part").write_bytes(b"partial")
    discovered = b.discover_local(tmp_path)
    assert [r["path"] for r in discovered["rasters"]] == [row["path"]]
    assert b.matches({"WGS84_bounds": row["bounds"]}, row)
    assert not b.matches({"WGS84_bounds": [-1, -1, 0, 0]}, row)
    assert not discovered["errors"]
    assert not discovered["raster_bands_read"]


def test_amapa_rs_canonical_order():
    for group, expected in (
        ("FATHOM_AMAPA", ["NORTH", "SOUTH", "EAST", "WEST"]),
        ("FATHOM_RS", ["SOUTH", "EAST", "WEST", "NORTH"]),
    ):
        row = metadata(group)
        actual = b.d.neighbor_candidates(group, row, b.d.lattice_anchor(group, row))
        assert [c["direction"] for c in actual] == expected
        assert [c["acquisition_key"] for c in actual] == sorted(
            c["acquisition_key"] for c in actual
        )


@pytest.mark.parametrize(
    ("field", "bad"),
    [("EPSG", 3857), ("dtype", ["float32"]), ("nodata", [None]), ("metadata_scale", [0.01])],
)
def test_new_source_metadata_mismatch(field, bad):
    current, anchor, candidate, new = neighbor("FATHOM_AMAPA", "NORTH")
    new[field] = bad
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        b.phase_qualify_sources("FATHOM_AMAPA", [current], candidate, new, anchor)


def test_version_and_pixel_phase_mismatch():
    current, anchor, candidate, new = neighbor("FATHOM_AMAPA", "NORTH")
    new["tags"]["LAYERID"] = "v3.0"
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        b.phase_qualify_sources("FATHOM_AMAPA", [current], candidate, new, anchor)
    current, anchor, candidate, new = neighbor("FATHOM_AMAPA", "NORTH")
    new["transform"][2] += 1 / 7200
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        b.phase_qualify_sources("FATHOM_AMAPA", [current], candidate, new, anchor)


def test_rs_south_real_geometry_rejects_1131_not_preemptive():
    current, anchor, candidate, new = neighbor("FATHOM_RS", "SOUTH")
    with pytest.raises(b.BuildBlockedError, match="BLOCK_EXTENSION_EDGE_CHANGED:1131"):
        b.phase_qualify_sources("FATHOM_RS", [current], candidate, new, anchor)
    assert anchor["macroblock_edge_pixels"] == 1122
    assert anchor["origin_xy"] == [current["transform"][2], current["transform"][5]]


def test_rs_south_accept_only_if_recalculation_stays_1122(monkeypatch):
    current, anchor, candidate, new = neighbor("FATHOM_RS", "SOUTH")
    monkeypatch.setattr(
        b, "group_geometry", lambda *args: {"geometry": {"macroblock_edge_pixels": 1122}}
    )
    assert (
        b.phase_qualify_sources("FATHOM_RS", [current], candidate, new, anchor)["geometry"][
            "macroblock_edge_pixels"
        ]
        == 1122
    )


@pytest.mark.parametrize(("group", "edge"), [("FATHOM_AMAPA", 978), ("FATHOM_RS", 1122)])
def test_edges_and_north_anchor_unchanged(group, edge):
    current, anchor, candidate, new = neighbor(group, "NORTH")
    old = copy.deepcopy(anchor)
    result = b.phase_qualify_sources(group, [current], candidate, new, anchor)
    assert result["geometry"]["macroblock_edge_pixels"] == edge
    assert result["anchor_pixel_bounds"][1] == -3600
    assert anchor == old


def test_vrt_raw_masks_no_warp_scale_or_resampling(tmp_path, monkeypatch):
    left = synthetic_raster(tmp_path, "left.tif")
    right = synthetic_raster(tmp_path, "right.tif", dc=990)
    anchor = b.d.lattice_anchor("FATHOM_AMAPA", left)
    monkeypatch.setattr(b, "STORAGE", tmp_path)
    path = tmp_path / "raw.vrt"
    b.write_raw_vrt([left, right], anchor, path)
    with rasterio.open(path) as ds:
        assert ds.shape == (990, 1980)
        assert (ds.read(1, window=Window(985, 0, 10, 6)) == 10000).all()
        assert ds.read_masks(1, window=Window(985, 0, 10, 6)).all()
    text = path.read_text()
    assert "Warped" not in text
    assert "ScaleRatio" not in text
    with pytest.raises(FileExistsError):
        b.write_raw_vrt([left, right], anchor, path)


def test_frozen_anchor_candidates_masks_old_exclusions_and_negative_indices(tmp_path):
    current = synthetic_raster(tmp_path, "current.tif")
    north = synthetic_raster(tmp_path, "north.tif", dr=-990)
    anchor = b.d.lattice_anchor("FATHOM_AMAPA", current)
    rows = b.candidate_universe("FATHOM_AMAPA", [current, north], anchor, {"entries": []})
    eligible = [r for r in rows if r["eligible"]]
    assert len(eligible) == 2
    assert {r["row"] for r in eligible} == {-1, 0}
    assert all(
        r["pixel_bounds"] == b.d.anchored_pixel_bounds(anchor, r["row"], r["col"]) for r in rows
    )
    exclusions = {
        "entries": [
            {
                "group": "I06_BUFFER",
                "id": "prior",
                "bounds": eligible[0]["geographic_bounds"],
                "CRS": "EPSG:4326",
            }
        ]
    }
    rows = b.candidate_universe("FATHOM_AMAPA", [current, north], anchor, exclusions)
    assert sum(r["eligible"] for r in rows) == 1


@pytest.mark.parametrize(("a", "r"), [(9, 11), (11, 9), (9, 9)])
def test_no_quota_compensation(a, r):
    with pytest.raises(ValueError, match="INSUFFICIENT_BALANCED"):
        b.d.require_capacity({"FATHOM_AMAPA": a, "FATHOM_RS": r})


def test_receipt_gate_requires_source_then_universe_then_membership(tmp_path):
    for func in (
        b.phase_candidate_universes,
        b.phase_seal_membership,
        b.phase_sentinel,
        b.phase_lock,
    ):
        with pytest.raises(FileNotFoundError):
            func(tmp_path)
    assert not (tmp_path / "balanced_holdout_membership_v1.json").exists()


def test_receipt_chain_rejects_parent_mutation(tmp_path):
    b.emit(tmp_path, "data.json", {"fact": "sealed"})
    b.receipt(tmp_path, "authenticate", ["data.json"])
    b.prior(tmp_path, "authenticate")
    (tmp_path / "data.json").write_text('{"fact":"changed"}')
    with pytest.raises(ValueError, match="hash mismatch"):
        b.prior(tmp_path, "authenticate")


def test_future_membership_exact_twenty_ten_each_real_seals(tmp_path):
    contracts, universes = [], []
    for group, short in b.SHORT.items():
        anchor = b.d.lattice_anchor(group, metadata(group))
        contract = f"source_group_contract_{short}.json"
        b.emit(tmp_path, contract, {"accepted_CRS": "EPSG:4326", "lattice_anchor": anchor})
        rows = [
            {
                "source_group": group,
                "qualified_id": f"{group}:{i}",
                "row": 0,
                "col": i,
                "pixel_bounds": b.d.anchored_pixel_bounds(anchor, 0, i),
                "geographic_bounds": [0, 0, 1, 1],
                "eligible": True,
                "complete": True,
                "source_valid_geometry": True,
                "overlap_exclusions": [],
                "support_dependency_constraints_pass": True,
            }
            for i in range(12)
        ]
        universe = f"candidate_universe_{short}.json"
        b.emit(
            tmp_path,
            universe,
            {"source_group_contract": b.h.identity(tmp_path / contract), "rows": rows},
        )
        contracts.append(contract)
        universes.append(universe)
    for phase in b.PHASES[:6]:
        products = (
            contracts
            if phase == "build_source_groups"
            else universes
            if phase == "candidate_universes"
            else []
        )
        b.receipt(tmp_path, phase, products)
    b.phase_seal_membership(tmp_path)
    sealed = b.h.read(tmp_path / "balanced_holdout_membership_v1.json")
    assert len(sealed["blocks"]) == 20
    for group in b.d.GROUPS:
        selected = [r for r in sealed["blocks"] if r["source_group"] == group]
        assert len(selected) == 10
        assert [r["selection_key"] for r in selected] == sorted(
            r["selection_key"] for r in selected
        )
    b.prior(tmp_path, "seal_membership")
    with pytest.raises(FileExistsError):
        b.phase_seal_membership(tmp_path)
    assert not (tmp_path / "sentinel_selection_seal.json").exists()


def test_disk_preflight_uses_external_root_and_frozen_formula(tmp_path, monkeypatch):
    assert b.STORAGE.as_posix() == "D:/teste_fathom_SR/S02-I13C"
    monkeypatch.setattr(b, "STORAGE", tmp_path / "external_volume")
    monkeypatch.setattr(b, "prior", lambda *a: None)
    monkeypatch.setattr(b, "receipt", lambda *a: None)
    seen = []

    def disk(path):
        seen.append(Path(path))
        return type("Disk", (), {"free": 100 * 1024**3})()

    monkeypatch.setattr(b.shutil, "disk_usage", disk)
    b.emit(
        tmp_path,
        "balanced_holdout_membership_v1.json",
        {"blocks": [{"pixel_bounds": [0, 0, 978, 978]} for _ in range(20)]},
    )
    b.phase_disk_preflight(tmp_path)
    result = b.h.read(tmp_path / "disk_preflight.json")
    assert seen == [b.STORAGE]
    assert result["volume"] == "D:"
    assert (
        result["required_free_bytes"] == (result["estimated_new_bytes"] * 5 + 3) // 4 + 2 * 1024**3
    )


def test_constant_proxy_canonical_scales_ndvi_reconstruction():
    raw = np.full((9, 9), 10000, np.int32)
    mask = np.ones_like(raw, bool)
    spectral = [np.full(raw.shape, v, np.int32) for v in (1000, 2000, 3000, 4000)]
    arrays, validation = b.mechanical_proxy(
        raw, mask, spectral, Affine(30, 0, 0, 0, -30, 300), "EPSG:3857"
    )
    assert set(arrays) == set(b.ARRAY_NAMES)
    assert (arrays["T_native"] == 100).all()
    assert (arrays["B_proxy"] == 100).all()
    assert (arrays["R_target_m"] == 0).all()
    np.testing.assert_array_equal(
        arrays["red"], spectral[0].astype(np.float32) * np.float32(0.0001)
    )
    np.testing.assert_array_equal(
        arrays["ndvi"],
        (arrays["nir"] - arrays["red"]) / (arrays["nir"] + arrays["red"] + np.float32(1e-6)),
    )
    assert validation["FATHOM_SCALE_APPLICATION_COUNT"] == 1
    assert validation["identity_max_abs_m"] <= 1e-5
    assert not any(
        t in k.lower() for k in validation for t in ("mae", "quantile", "std", "low_fraction")
    )
    meters = convert_fathom_raw_to_meters(FathomValues(raw, mask))
    with pytest.raises(ValueError, match="only RAW"):
        b.mechanical_proxy(meters, mask, spectral, Affine(30, 0, 0, 0, -30, 300), "EPSG:3857")


def test_d3_strict_and_bilinear_operator():
    values = np.arange(36, dtype=np.float32).reshape(6, 6)
    valid = np.ones_like(values, bool)
    coarse, support = b.corpus.i08.degrade3(values, valid)
    np.testing.assert_array_equal(coarse, [[7, 10], [25, 28]])
    base, _ = b.corpus.i08.bilinear_base(
        coarse, support, Affine(30, 0, 0, 0, -30, 300), "EPSG:3857", values.shape
    )
    assert base[0, 0] == 7
    assert base[-1, -1] == 28
    valid[0, 0] = False
    _, support = b.corpus.i08.degrade3(values, valid)
    assert not support[0, 0]


def test_partial_download_never_promoted_or_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "STORAGE", tmp_path)

    class Response(io.BytesIO):
        headers = {"ETag": "frozen"}

    monkeypatch.setattr(b, "urlopen", lambda *args, **kw: Response(b"short"))
    monkeypatch.setattr(
        b.shutil, "disk_usage", lambda *args: type("Disk", (), {"free": 100 * 1024**3})()
    )
    path = tmp_path / "asset.tif"
    with pytest.raises(ValueError, match="incomplete asset"):
        b.download_complete(
            {"url": "https://example.test/file", "content_length": 100, "ETag": "frozen"},
            path,
            lambda p: None,
        )
    assert not path.exists()
    assert path.with_suffix(".tif.part").exists()


def test_twenty_shards_files_and_hashes(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "STORAGE", tmp_path)
    monkeypatch.setattr(b, "prior", lambda *args: None)
    monkeypatch.setattr(b, "receipt", lambda *args: None)
    records = []
    for i in range(20):
        folder = tmp_path / f"shard{i}"
        folder.mkdir()
        grid = folder / "grid.json"
        b.h.write(grid, {"synthetic": True, "shape": [6, 6]})
        files = {
            name: b.corpus.save_array(folder / f"{name}.npy", np.zeros((6, 6), np.float32))
            for name in b.ARRAY_NAMES
        }
        records.append(
            {
                "source_group": b.d.GROUPS[i // 10],
                "qualified_id": str(i),
                "folder": str(folder),
                "grid": b.h.identity(grid),
                "files": files,
            }
        )
    b.emit(
        tmp_path,
        "proxy_build_manifest.json",
        {"blocks": records, "membership": {"synthetic": True}},
    )
    b.phase_build_shards(tmp_path)
    manifest = b.h.read(tmp_path / "balanced_holdout_shard_manifest_v1.json")
    assert len(manifest["shards"]) == 20
    b.h.cleanup.verify_records(manifest)


def test_holdout_guard_never_calls_model_reader():
    calls = []
    dataset = b.h.LockedHoldoutDataset({"evaluation_unlocked": False}, lambda i: calls.append(i))
    with pytest.raises(ValueError, match="HOLDOUT_LOCKED"):
        dataset[0]
    assert calls == []


def test_verify_no_mutation(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "check_head", lambda: {})
    monkeypatch.setattr(b.d, "authenticate_references", lambda: {})
    b.emit(
        tmp_path,
        "decision.json",
        {
            "I13C_STATUS": b.BLOCK_ACQUISITION,
            "M1_NEW_HOLDOUT_FORWARDS": 0,
            "M2_NEW_HOLDOUT_FORWARDS": 0,
        },
    )
    b.emit(tmp_path, "manifest_after.json", {"files": [b.h.identity(tmp_path / "decision.json")]})
    before = {
        str(p): (p.stat().st_mtime_ns, b.h.sha(p)) for p in tmp_path.rglob("*") if p.is_file()
    }
    assert b.phase_verify(tmp_path)["mutation_performed"] is False
    assert before == {
        str(p): (p.stat().st_mtime_ns, b.h.sha(p)) for p in tmp_path.rglob("*") if p.is_file()
    }


def acquisition_fixture(tmp_path, monkeypatch, current):
    out = tmp_path / "evidence"
    out.mkdir()
    baseline = {
        "anchors": {g: b.d.lattice_anchor(g, row) for g, row in current.items()},
        "neighbors": {
            g: b.d.neighbor_candidates(g, row, b.d.lattice_anchor(g, row))
            for g, row in current.items()
        },
        "current_sources": {g: {"metadata": row} for g, row in current.items()},
    }
    b.emit(out, "baseline_authentication.json", baseline)
    monkeypatch.setattr(b, "prior", lambda *args: None)
    monkeypatch.setattr(b, "receipt", lambda *args: None)
    monkeypatch.setattr(b.h, "exclusion_registry", lambda: {"entries": []})
    return out


def test_missing_rs_south_not_skipped_or_rejected_by_prediction(tmp_path, monkeypatch):
    current = {g: metadata(g) for g in b.d.GROUPS}
    out = acquisition_fixture(tmp_path, monkeypatch, current)
    b.emit(out, "local_discovery.json", {"rasters": []})
    monkeypatch.setattr(b, "candidate_universe", lambda *args: [{"eligible": True}] * 9)
    assert not b.phase_acquire_sources(out)
    acquisition = b.h.read(out / "fathom_acquisition_manifest_v1.json")
    assert len(acquisition["attempts"]) == 8
    south = next(a for a in acquisition["attempts"] if a["source_group"] == "FATHOM_RS")
    assert south["direction"] == "SOUTH"
    assert south["status"] == "NOT_AVAILABLE"
    assert south["edge_recalculation"] is None
    assert south["reject_reason"] is None
    assert south["predicted_edge_I13B"] == 1131
    assert acquisition["eligible_capacity"] == dict.fromkeys(b.d.GROUPS, 9)


def test_synthetic_tiles_real_mask_capacity_stop_and_rs_south_rejection(tmp_path, monkeypatch):
    current = {
        g: synthetic_raster(tmp_path, f"anchor_{i}.tif", width=3600, height=3600, group=g)
        for i, g in enumerate(b.d.GROUPS)
    }
    new = [
        synthetic_raster(tmp_path, "north_amapa.tif", width=3600, height=3600, dr=-3600),
        synthetic_raster(
            tmp_path, "south_rs.tif", width=3600, height=3600, dr=3600, group="FATHOM_RS"
        ),
        synthetic_raster(
            tmp_path, "east_rs.tif", width=3600, height=3600, dc=3600, group="FATHOM_RS"
        ),
    ]
    out = acquisition_fixture(tmp_path, monkeypatch, current)
    b.emit(out, "local_discovery.json", {"rasters": new})
    assert b.phase_acquire_sources(out)
    acquisition = b.h.read(out / "fathom_acquisition_manifest_v1.json")
    assert acquisition["eligible_capacity"] == dict.fromkeys(b.d.GROUPS, 18)
    rs = [a for a in acquisition["attempts"] if a["source_group"] == "FATHOM_RS"]
    assert rs[0]["direction"] == "SOUTH"
    assert rs[0]["status"] == "REJECTED_MECHANICALLY"
    assert rs[0]["edge_recalculation"] == 1131
    assert rs[0]["reject_reason"] == "BLOCK_EXTENSION_EDGE_CHANGED"
    assert rs[1]["status"] == "AVAILABLE_LOCAL"
    assert rs[2]["status"] == rs[3]["status"] == "NOT_ATTEMPTED_AFTER_CAPACITY_REACHED"
    assert not (out / "balanced_holdout_membership_v1.json").exists()


def test_no_models_training_or_distribution_exports():
    tree = ast.parse(Path(b.__file__).read_text())
    calls = {
        n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute | ast.Name)
    }
    assert not calls & {
        "forward",
        "load_model",
        "load_state_dict",
        "new_model",
        "train_epochs",
        "step",
        "backward",
        "fit_normalization",
        "fit_target_scale",
        "quantile",
        "percentile",
        "std",
    }
    assert set(b.PHASES) == {
        "authenticate",
        "discover_local",
        "acquire_sources",
        "qualify_sources",
        "build_source_groups",
        "candidate_universes",
        "seal_membership",
        "disk_preflight",
        "sentinel",
        "build_proxy",
        "build_shards",
        "patch_index",
        "lock",
    }


def sealed_sentinel_fixture(tmp_path, monkeypatch):
    out = tmp_path / "evidence"
    out.mkdir()
    storage = tmp_path / "data"
    storage.mkdir()
    monkeypatch.setattr(b, "STORAGE", storage)
    monkeypatch.setattr(b, "prior", lambda *args: None)
    monkeypatch.setattr(b, "receipt", lambda *args: None)
    monkeypatch.setattr(b, "old_cached_asset", lambda *args: None)
    monkeypatch.setattr(
        b.corpus, "search_items", lambda *args: pytest.fail("sealed choices cannot be requeried")
    )
    b.emit(out, "balanced_holdout_membership_v1.json", {"blocks": []})
    remote = {"url": "https://example.invalid/frozen.tif", "ETag": "frozen", "content_length": "8"}
    b.emit(
        out,
        "sentinel_selection_seal.json",
        {
            "membership": b.h.identity(out / "balanced_holdout_membership_v1.json"),
            "items": [{"item_id": "frozen", "assets": {"B04": {"href": remote["url"]}}}],
            "assets": [remote],
        },
    )
    b.emit(out, "sentinel_disk_preflight.json", {"DISK_PREFLIGHT_FOR_HOLDOUT": "PASS"})
    token = b.h.digest([remote["url"], remote["ETag"], None])
    return out, storage, remote, token


def test_sealed_download_continuation_keeps_partial_and_reuses_complete_receipt(
    tmp_path, monkeypatch
):
    out, storage, remote, token = sealed_sentinel_fixture(tmp_path, monkeypatch)
    cache = storage / "sentinel_cache"
    cache.mkdir()
    partial = cache / (token + ".tif.part")
    partial.write_bytes(b"partial evidence")
    raw_partial = partial.read_bytes()
    payload = synthetic_raster(tmp_path, "payload.tif", width=3, height=3)
    downloaded = []

    def complete(source, destination, validator):
        downloaded.append(destination)
        destination.write_bytes(Path(payload["path"]).read_bytes())
        validator(destination)
        return {"file": b.h.identity(destination), "source": source}

    monkeypatch.setattr(b, "download_complete", complete)
    original_emit = b.emit

    def interrupt_before_manifest(path, name, value):
        if name == "balanced_holdout_sentinel_item_manifest_v1.json":
            raise OSError("interruption after complete cache receipt")
        return original_emit(path, name, value)

    monkeypatch.setattr(b, "emit", interrupt_before_manifest)
    with pytest.raises(OSError, match="interruption"):
        b.materialize_selected_sentinel(out)
    assert len(downloaded) == 1
    assert downloaded[0].name == token + ".retry01.tif"
    assert partial.read_bytes() == raw_partial
    monkeypatch.setattr(b, "emit", original_emit)
    monkeypatch.setattr(b, "download_complete", lambda *args: pytest.fail("cache redownload"))
    b.materialize_selected_sentinel(out)
    manifest = b.h.read(out / "balanced_holdout_sentinel_item_manifest_v1.json")
    assert manifest["cache"][remote["url"]]["file"] == b.h.identity(downloaded[0])
    assert partial.read_bytes() == raw_partial


def test_sealed_continuation_rejects_unreceipted_final_cache(tmp_path, monkeypatch):
    out, storage, _, token = sealed_sentinel_fixture(tmp_path, monkeypatch)
    cache = storage / "sentinel_cache"
    cache.mkdir()
    (cache / (token + ".tif")).write_bytes(b"unknown")
    with pytest.raises(ValueError, match="unreceipted cache"):
        b.materialize_selected_sentinel(out)


def test_resume_rejects_changed_membership_before_any_download(tmp_path, monkeypatch):
    out, _, _, _ = sealed_sentinel_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(b, "check_head", lambda: {})
    monkeypatch.setattr(b.d, "authenticate_references", lambda: {})
    identity = b.h.identity(out / "balanced_holdout_membership_v1.json")
    b.emit(out, "technical_interruption_receipt.json", {"membership": identity})
    (out / "balanced_holdout_membership_v1.json").write_text('{"changed":true}')
    with pytest.raises(ValueError, match="hash|identity|bytes|sha|size"):
        b.resume_sealed(out)
    assert not (out / "technical_continuation_receipt.json").exists()


def test_append_only_continuation_preserves_seal_bytes_and_prior_failed_decision(
    tmp_path, monkeypatch
):
    source, out = tmp_path / "blocked", tmp_path / "continued"
    source.mkdir()
    script, snapshot = tmp_path / "script.py", tmp_path / "snapshot.py"
    script.write_bytes(b"old executed source")
    old_identity = b.h.identity(script)
    snapshot.write_bytes(script.read_bytes())
    monkeypatch.setattr(b, "__file__", str(script))
    monkeypatch.setattr(b, "check_head", lambda: {})
    monkeypatch.setattr(b, "prior", lambda *args: None)
    b.emit(source, "decision.json", {"I13C_STATUS": "BLOCKED_SENTINEL_ACQUISITION"})
    b.emit(source, "manifest_after.json", {"script": old_identity})
    b.emit(source, "balanced_holdout_membership_v1.json", {"blocks": ["same immutable block"]})
    script.write_bytes(b"new technical implementation")
    before = {p.name: p.read_bytes() for p in source.glob("*.json")}
    b.copy_sealed_attempt(source, out, snapshot)
    assert (out / "balanced_holdout_membership_v1.json").read_bytes() == before[
        "balanced_holdout_membership_v1.json"
    ]
    assert {p.name: p.read_bytes() for p in source.glob("*.json")} == before
    assert not (out / "decision.json").exists()
    lineage = b.h.read(out / "technical_prior_attempt.json")
    assert lineage["membership_reselection"] is False
    assert lineage["Sentinel_requery_or_reselection"] is False


def test_sealed_bytes_allow_relocation_but_reject_content_changes(tmp_path):
    original, relocated = tmp_path / "original.json", tmp_path / "copied.json"
    original.write_bytes(b"immutable seal")
    relocated.write_bytes(original.read_bytes())
    identity = b.h.identity(original)
    assert b.same_sealed_bytes(identity, relocated)
    relocated.write_bytes(b"different membership")
    assert not b.same_sealed_bytes(identity, relocated)
