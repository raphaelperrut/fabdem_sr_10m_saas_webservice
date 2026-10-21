"""I13B design checks: synthetic geometry/IDs only, no acquisition or real targets."""

import ast
import copy
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import design_sr_multisource_holdout as d  # noqa: E402
from fathom_values import FathomValues, convert_fathom_raw_to_meters  # noqa: E402


def tile(group="FATHOM_AMAPA"):
    top = 1.000138888888889 if group == "FATHOM_AMAPA" else -28.999861111111112
    t = Affine(1 / 3600, 0, -52.00013888888889, 0, -1 / 3600, top)
    return {
        "path": f"D:/synthetic/{group}/deliberately_misleading_name.tif",
        "EPSG": 4326,
        "CRS": "EPSG:4326",
        "CRS_WKT": "synthetic",
        "width": 3600,
        "height": 3600,
        "shape": [3600, 3600],
        "bands": 1,
        "transform": list(t)[:6],
        "bounds": [t.c, top - 1, t.c + 1, top],
        "dtype": ["int32"],
        "nodata": [-32768],
        "metadata_scale": [1.0],
        "metadata_offset": [0.0],
        "tags": dict(d.PRODUCT),
    }


def test_head_and_remote_refs_authenticated(monkeypatch):
    def git(*args):
        if args[0] == "rev-parse":
            return (
                d.EXPECTED_HEAD
                if args[1] in ("HEAD", "origin/feature/hydrology-sr-v1.1")
                else d.PROTECTED
            )
        if args[0] == "branch":
            return "feature/hydrology-sr-v1.1"
        return ""

    monkeypatch.setattr(d.h.cleanup.c, "git", git)
    result = d.authenticate_head()
    assert result["refs"]["HEAD"] == d.EXPECTED_HEAD
    assert result["SR_BASELINE_S02_V1"] == d.HISTORICAL


@pytest.mark.parametrize(
    "bad_ref", ["HEAD", "origin/feature/hydrology-sr-v1.1", "main", "origin/main", "v1.0.0^{}"]
)
def test_head_or_protected_ref_mismatch_blocks(monkeypatch, bad_ref):
    def git(*args):
        if args[0] == "rev-parse":
            if args[1] == bad_ref:
                return "bad"
            return (
                d.EXPECTED_HEAD
                if args[1] in ("HEAD", "origin/feature/hydrology-sr-v1.1")
                else d.PROTECTED
            )
        return "feature/hydrology-sr-v1.1"

    monkeypatch.setattr(d.h.cleanup.c, "git", git)
    with pytest.raises(ValueError, match="BLOCKED|protected"):
        d.authenticate_head()


def current_decision():
    return {
        "I13A_STATUS": d.q.BLOCKED,
        "M1_RESULT": "REJECT_PROXY",
        "HOLDOUT_BLOCK_COUNT": 0,
        "REFERENCE_VALUES_BLINDED": True,
        "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "REFERENCE_VALUES_USED_FOR_SELECTION": False,
        **{f"ELIGIBLE_COMPLETE_BLOCKS_{g}": 9 for g in d.GROUPS},
        **{f"{g}_FILE_COUNT": 1 for g in d.GROUPS},
    }


def test_i13a_decision_current_nine_each():
    decision = current_decision()
    d.validate_current_decision(decision)
    decision["ELIGIBLE_COMPLETE_BLOCKS_FATHOM_RS"] = 10
    with pytest.raises(ValueError, match="CAPACITY_MISMATCH"):
        d.validate_current_decision(decision)


def test_i13a_status_and_decision_hash_mismatch(tmp_path):
    decision = current_decision()
    decision["I13A_STATUS"] = "PASS"
    with pytest.raises(ValueError, match="I13A_STATUS_MISMATCH"):
        d.validate_current_decision(decision)
    path = tmp_path / "decision.json"
    d.h.write(path, current_decision())
    identity = d.check_identity(path, d.h.sha(path))
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="IDENTITY_MISMATCH"):
        d.check_identity(path, identity["sha256"])


@pytest.mark.parametrize(("a", "r"), [(9, 9), (9, 11), (11, 9), (8, 12), (12, 8), (20, 0)])
def test_reject_all_unbalanced_or_eighteen_compositions(a, r):
    with pytest.raises(ValueError, match=r"10\+10"):
        d.validate_composition(dict(zip(d.GROUPS, (a, r), strict=True)))


def test_accept_exact_twenty_weights_and_capacity():
    result = d.validate_composition(dict.fromkeys(d.GROUPS, 10))
    assert result["total_blocks"] == 20
    assert result["block_weight"] == 1 / 20
    assert result["source_weights"] == dict.fromkeys(d.GROUPS, 0.5)
    d.require_capacity({"FATHOM_AMAPA": 12, "FATHOM_RS": 10})
    with pytest.raises(ValueError, match="INSUFFICIENT_BALANCED"):
        d.require_capacity({"FATHOM_AMAPA": 100, "FATHOM_RS": 9})


@pytest.mark.parametrize("extra", ["THIRD_GEOGRAPHY", "HISTORICAL_I09", "OLD_EDGE_17"])
def test_no_third_or_historical_source(extra):
    with pytest.raises(ValueError, match="third/historical"):
        d.validate_composition({**dict.fromkeys(d.GROUPS, 10), extra: 2})
    with pytest.raises(ValueError, match="third/historical"):
        d.acquisition_key(extra, [0, 0, 1, 1])


def test_lattice_anchor_immutable_negative_indices_and_no_origin_shift():
    t = tile()
    anchor = d.lattice_anchor(d.GROUPS[0], t)
    old = d.anchored_pixel_bounds(anchor, 0, 0)
    assert anchor["origin_xy"] == [t["transform"][2], t["transform"][5]]
    assert anchor["immutable_after_expansion"]
    assert old == [0, 0, 978, 978]
    assert d.anchored_pixel_bounds(anchor, -1, -1) == [-978, -978, 0, 0]
    d.neighbor_candidates(d.GROUPS[0], t, anchor)
    assert d.anchored_pixel_bounds(anchor, 0, 0) == old
    schema = d.source_group_schema(d.GROUPS[0], anchor)
    assert schema["properties"]["lattice_anchor"] == {"const": anchor}


def test_neighbors_from_bounds_with_real_half_pixel_phase_not_filename():
    t = tile()
    anchor = d.lattice_anchor(d.GROUPS[0], t)
    rows = d.neighbor_candidates(d.GROUPS[0], t, anchor)
    assert len(rows) == 4
    assert {r["direction"] for r in rows} == {"NORTH", "SOUTH", "EAST", "WEST"}
    north = next(r for r in rows if r["direction"] == "NORTH")
    assert north["WGS84_bounds"] == [
        t["bounds"][0],
        t["bounds"][1] + 1,
        t["bounds"][2],
        t["bounds"][3] + 1,
    ]
    assert north["expected_anchor_pixel_offset"] == [0, -3600]
    assert north["expected_filename_hint_only"] == "n01w052.tif"
    renamed = {**t, "path": "not_a_coordinate.tif"}
    assert rows == d.neighbor_candidates(d.GROUPS[0], renamed, anchor)
    assert all(d.edge_adjacent(t["bounds"], r["WGS84_bounds"]) for r in rows)


def test_diagonal_rejected_and_frozen_anchor_capacity():
    base = [0, 0, 1, 1]
    assert not d.edge_adjacent(base, [1, 1, 2, 2])
    assert not d.edge_adjacent(base, [0.2, 0.2, 1.2, 1.2])
    assert d.edge_adjacent(base, [1, 0, 2, 1])
    rows = d.neighbor_candidates(d.GROUPS[0], tile(), d.lattice_anchor(d.GROUPS[0], tile()))
    capacities = {r["direction"]: r["geometric_complete_blocks_on_frozen_lattice"] for r in rows}
    assert capacities == {"NORTH": 18, "SOUTH": 21, "EAST": 21, "WEST": 18}


def test_rs_south_would_change_edge_and_must_not_retile():
    group = d.GROUPS[1]
    anchor = d.lattice_anchor(group, tile(group))
    rows = d.neighbor_candidates(group, tile(group), anchor)
    south = next(r for r in rows if r["direction"] == "SOUTH")
    assert south["expanded_edge_expected_pixels"] == 1131
    assert not south["expanded_edge_unchanged"]
    assert anchor["macroblock_edge_pixels"] == 1122
    assert all(r["expanded_edge_unchanged"] for r in rows if r["direction"] != "SOUTH")


def test_canonical_acquisition_key_uses_only_seed_group_bounds():
    group = d.GROUPS[0]
    rows = d.neighbor_candidates(group, tile(), d.lattice_anchor(group, tile()))
    assert [r["acquisition_key"] for r in rows] == sorted(r["acquisition_key"] for r in rows)
    for row in rows:
        payload = json.dumps(
            [42, group, row["WGS84_bounds"]],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
        assert row["acquisition_key"] == hashlib.sha256(payload).hexdigest()
        assert row["availability"] == "NOT_QUERIED_DESIGN_ONLY"
        assert not row["reference_geometry_used"]
        assert not row["performance_used"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("EPSG", 3857),
        ("dtype", ["float32"]),
        ("nodata", [None]),
        ("bands", 2),
        ("metadata_scale", [0.01]),
        ("metadata_offset", [1]),
        ("transform", [1 / 3600, 0.0001, -52, 0, -1 / 3600, 1]),
        ("transform", [1 / 1200, 0, -52, 0, -1 / 1200, 1]),
    ],
)
def test_extension_metadata_mismatch_blocks(field, value):
    metadata = tile()
    metadata[field] = value
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        d.validate_extension_metadata(metadata)


@pytest.mark.parametrize("key", list(d.PRODUCT))
def test_extension_product_vertical_metadata_must_match(key):
    metadata = tile()
    metadata["tags"][key] = "contradiction"
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        d.validate_extension_metadata(metadata)


def test_extension_same_grid_integer_phase_only():
    metadata = tile()
    anchor = d.lattice_anchor(d.GROUPS[0], metadata)
    d.validate_extension_metadata(metadata, anchor)
    metadata["transform"][2] -= 1
    d.validate_extension_metadata(metadata, anchor)
    metadata["transform"][2] += 1 / 7200
    with pytest.raises(ValueError, match="METADATA_MISMATCH"):
        d.validate_extension_metadata(metadata, anchor)


def synthetic_universes():
    sources, universes = {}, {}
    for g in d.GROUPS:
        anchor = d.lattice_anchor(g, tile(g))
        sources[g] = {
            "sha256": "a" * 64,
            "CRS": "EPSG:4326",
            "lattice_anchor": anchor,
            "sealed": True,
            "universe_sealed": True,
        }
        universes[g] = [
            {
                "qualified_id": f"{g}:{i}",
                "source_group": g,
                "row": -1,
                "col": i,
                "pixel_bounds": d.anchored_pixel_bounds(anchor, -1, i),
                "eligible": True,
                "complete": True,
                "source_valid_geometry": True,
                "overlap_exclusions": [],
                "support_dependency_constraints_pass": True,
            }
            for i in range(12)
        ]
    return universes, sources


def test_future_membership_deterministic_ten_each_and_exact_key():
    universes, sources = synthetic_universes()
    chosen = d.select_balanced_membership(universes, sources)
    assert dict(Counter(r["source_group"] for r in chosen)) == dict.fromkeys(d.GROUPS, 10)
    assert chosen == d.select_balanced_membership(
        {g: list(reversed(rows)) for g, rows in universes.items()}, sources
    )
    first = chosen[0]
    s = sources[first["source_group"]]
    assert first["selection_key"] == d.h.digest(
        [
            42,
            first["source_group"],
            s["sha256"],
            s["CRS"],
            s["lattice_anchor"],
            first["pixel_bounds"],
        ]
    )


@pytest.mark.parametrize("field", ["sealed", "universe_sealed"])
def test_future_selection_requires_seals(field):
    universes, sources = synthetic_universes()
    sources[d.GROUPS[0]][field] = False
    with pytest.raises(ValueError, match="must be sealed"):
        d.select_balanced_membership(universes, sources)


def test_future_selection_rejects_partial_overlap_dependencies_and_shift():
    universes, sources = synthetic_universes()
    universes[d.GROUPS[0]][0]["overlap_exclusions"] = ["I06+buffer"]
    universes[d.GROUPS[0]][1]["complete"] = False
    universes[d.GROUPS[0]][2]["support_dependency_constraints_pass"] = False
    with pytest.raises(ValueError, match="INSUFFICIENT_BALANCED"):
        d.select_balanced_membership(universes, sources)
    universes, sources = synthetic_universes()
    universes[d.GROUPS[0]][0]["pixel_bounds"][0] += 1
    with pytest.raises(ValueError, match="lattice anchor changed"):
        d.select_balanced_membership(universes, sources)


def test_stratified_bootstrap_ten_each_in_all_ten_thousand_replicates():
    groups = [d.GROUPS[i % 2] for i in range(20)]
    draws = d.stratified_draw_indices(groups)
    labels = np.asarray(groups)
    assert draws.shape == (10000, 20)
    assert (labels[draws[:, :10]] == d.GROUPS[0]).all()
    assert (labels[draws[:, 10:]] == d.GROUPS[1]).all()
    np.testing.assert_array_equal(draws, d.stratified_draw_indices(groups))
    assert len(set(draws[0, :10])) < 10  # Replacement is active.


def test_bootstrap_preserves_pairing_and_equal_macroblock_weights():
    groups = [g for g in d.GROUPS for _ in range(10)]
    baseline = np.arange(20) * 10000.0
    delta = np.array([2.0] * 10 + [-4.0] * 10)
    differences = d.paired_bootstrap_differences(baseline + delta, baseline, groups)
    np.testing.assert_array_equal(differences, np.full(10000, -1.0))
    assert d.bootstrap_contract()["block_weight"] == 0.05


@pytest.mark.parametrize(("replicates", "seed"), [(9999, 42), (10000, 0)])
def test_bootstrap_parameters_frozen(replicates, seed):
    with pytest.raises(ValueError, match="frozen"):
        d.stratified_draw_indices(
            [g for g in d.GROUPS for _ in range(10)], replicates=replicates, seed=seed
        )


def test_canonical_fathom_conversion_only_once():
    result = convert_fathom_raw_to_meters(
        FathomValues(np.array([10000, -32768]), np.ones(2, bool)), nodata=-32768
    )
    assert result.values[0] == 100
    assert not result.valid[1]
    with pytest.raises(ValueError, match="only RAW"):
        convert_fathom_raw_to_meters(result)
    tree = ast.parse(Path(d.__file__).read_text())
    assert not any(
        isinstance(n, ast.FunctionDef) and n.name == "convert_fathom_raw_to_meters"
        for n in ast.walk(tree)
    )


def test_reference_lock_keeps_values_and_footprints_out_of_selection(monkeypatch):
    reserve = {"files": [{}] * 17}
    lock = {
        "status": d.q.TRUTH_LOCK,
        "evaluation_unlocked": False,
        "REFERENCE_VALUES_BLINDED": True,
    }
    monkeypatch.setattr(
        d.h, "read", lambda p: lock if Path(p).name == "reference_truth_lock.json" else reserve
    )
    monkeypatch.setattr(d.h, "identity", lambda p: {"path": str(p), "sha256": "a" * 64})
    monkeypatch.setattr(d.h.cleanup, "verify_records", lambda *a: {})
    result = d.authenticate_references()
    assert result["reference_elevation_band_reads"] == 0
    assert not result["reference_footprints_used_for_acquisition_or_membership"]
    assert result["REFERENCE_VALUES_BLINDED"]
    lock["evaluation_unlocked"] = True
    with pytest.raises(ValueError, match="truth lock"):
        d.authenticate_references()


def test_metadata_only_never_reads_bands_or_masks(monkeypatch):
    t = tile()
    ds = type(
        "MetadataOnly",
        (),
        {
            "crs": d.q.CRS.from_epsg(4326),
            "width": 3600,
            "height": 3600,
            "shape": (3600, 3600),
            "count": 1,
            "transform": Affine(*t["transform"]),
            "bounds": t["bounds"],
            "dtypes": ("int32",),
            "nodatavals": (-32768,),
            "scales": (1.0,),
            "offsets": (0.0,),
            "tags": lambda self: dict(d.PRODUCT),
            "__enter__": lambda self: self,
            "__exit__": lambda *args: None,
        },
    )()
    monkeypatch.setattr(d.rasterio, "open", lambda *args: ds)
    result = d.metadata_only("synthetic.tif")
    assert result["bands"] == 1
    d.validate_extension_metadata(result)


def contract_fixture():
    parent = {
        k: {"sentinel": k}
        for k in (
            "normalization",
            "Sentinel",
            "proxy_task",
            "geometry",
            "gates_unchanged_I08_I10",
            "proxy_accuracy_M2_vs_B0",
        )
    }
    loss = {
        "LOSS_NAME": "DOMAIN_BALANCED_WEIGHTED_L1",
        "threshold_m": 0.1,
        "W_LOW": 2.501197263644344,
        "W_HIGH": 0.6249252157904361,
        "P_LOW_TRAIN": 0.19990426475658304,
        "TARGET_SCALE_M": 3.276184347757525,
        "M2_unchanged_settings": {"architecture": "frozen"},
        "DEV_checkpoint_selection": "frozen",
    }
    anchors = {g: d.lattice_anchor(g, tile(g)) for g in d.GROUPS}
    return parent, loss, anchors


def test_additive_amendment_parent_immutable_and_hash(tmp_path):
    parent, loss, anchors = contract_fixture()
    before = copy.deepcopy(parent)
    contract = d.multisource_contract(parent, loss, anchors, {}, {}, {})
    assert parent == before
    assert contract["parent_contract_sha256"] == d.h.cleanup.HOLDOUT_SHA
    assert contract["amendment_scope"] == "SOURCE_COMPOSITION_AND_STRATIFIED_RESAMPLING_ONLY"
    assert contract["preserved_contracts"]["Fathom_scale_contract_sha256"] == d.FATHOM_SCALE_SHA
    assert contract["preserved_contracts"]["W_LOW"] == loss["W_LOW"]
    assert contract["preserved_contracts"]["W_HIGH"] == loss["W_HIGH"]
    assert contract["preserved_contracts"]["gates"] == parent["gates_unchanged_I08_I10"]
    assert not contract["preserved_contracts"]["normalization_refit"]
    assert not contract["preserved_contracts"]["target_scale_refit"]
    assert contract["source_reporting"]["SOURCE_HETEROGENEITY_DIAGNOSTIC"] == "REQUIRED"
    assert not contract["source_reporting"]["source_specific_new_gates"]
    path = tmp_path / "contract.json"
    d.h.write(path, contract)
    digest = d.h.sha(path)
    assert d.check_identity(path, digest)["sha256"] == digest
    with pytest.raises(FileExistsError):
        d.h.write(path, contract)


def test_future_storage_and_sentinel_not_changed():
    parent, loss, anchors = contract_fixture()
    contract = d.multisource_contract(parent, loss, anchors, {}, {}, {})
    assert contract["storage"]["root"] == "D:/teste_fathom_SR/S02-I13C/"
    assert contract["storage"]["I13A_free_space_is_not_current_preflight"]
    assert contract["preserved_contracts"]["Sentinel"] == parent["Sentinel"]
    assert not contract["HOLDOUT_BUILT"]
    assert contract["membership"] is None


def test_no_download_reference_or_target_reads_models_or_training():
    tree = ast.parse(Path(d.__file__).read_text())
    calls = {
        n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute | ast.Name)
    }
    forbidden = {
        "read_masks",
        "sample",
        "statistics",
        "mechanical_arrays",
        "degrade3",
        "bilinear_base",
        "search_items",
        "download_asset",
        "urlopen",
        "requests",
        "forward",
        "load_model",
        "new_model",
        "optimizer",
        "step",
        "backward",
        "train_epochs",
        "save_checkpoint",
        "fit_normalization",
        "fit_target_scale",
    }
    assert not calls & forbidden
    assert "torch" not in {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
