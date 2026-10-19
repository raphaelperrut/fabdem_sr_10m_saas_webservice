"""S02-I08 analytical proxy and spatial leakage contracts, with no model training."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from affine import Affine
from rasterio.io import MemoryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
d = importlib.import_module("design_sr_retraining")
TRANSFORM = Affine(
    32.13428739056068, 0, -5677309.491509709, 0, -32.13428739056068, -2999063.741483511
)


def surface(shape=(18, 21)):
    r, c = np.mgrid[: shape[0], : shape[1]]
    return (100 + r * r + c * 3).astype(np.float32)


def block(index, edge=1050):
    c, r = index % 10 * edge, index // 10 * edge
    return {
        "id": f"b{index:03d}",
        "pixel_bounds": [c, r, c + edge, r + edge],
        "usable_pixel_bounds": [c + 84, r + 84, c + edge - 84, r + edge - 84],
        "excluded_pixel_bounds": [],
        "eligible": True,
        "median_elevation_m": float(index * 10),
        "median_slope_degrees": float(index % 12),
        "roughness_m": float(index % 7),
        "zero_fraction": float(index % 3) / 10,
        "valid_fraction": 1.0,
    }


def test_d3_means_each_complete_3x3_without_mutating_source():
    x = np.arange(54).reshape(6, 9).astype(np.float32)
    original = x.copy()
    coarse, good = d.degrade3(x, np.ones(x.shape, bool))
    np.testing.assert_array_equal(coarse, [[10, 13, 16], [37, 40, 43]])
    assert good.all()
    np.testing.assert_array_equal(x, original)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -9999])
def test_d3_requires_nine_of_nine_and_never_fills(bad):
    x = surface((9, 9))
    mask = np.ones(x.shape, bool)
    x[1, 1], mask[1, 1] = bad, False
    coarse, valid = d.degrade3(x, mask)
    assert np.isnan(coarse[0, 0])
    assert not valid[0, 0]
    assert valid.sum() == 8


def test_d3_implicit_nonfinite_is_invalid_even_with_true_mask():
    x = surface((6, 6))
    x[0, 0] = np.nan
    _, valid = d.degrade3(x, np.ones(x.shape, bool))
    assert not valid[0, 0]


def test_grid_preserves_origin_aligns_coarse_and_records_incomplete_edges():
    grid = d.validate_grid(TRANSFORM, (7777, 10393))
    assert grid["target_shape"] == [7776, 10392]
    assert grid["coarse_shape"] == [2592, 3464]
    assert grid["discarded_bottom_rows"] == grid["discarded_right_columns"] == 1
    assert grid["discarded_pixels"] == 18169
    ct = Affine(*grid["coarse_transform"])
    assert (ct.c, ct.f) == (TRANSFORM.c, TRANSFORM.f)
    np.testing.assert_allclose(ct * (4, 5), TRANSFORM * (12, 15), atol=1e-8)
    coarse, _ = d.degrade3(surface((10, 11)), np.ones((10, 11), bool))
    assert coarse.shape == (3, 3)


@pytest.mark.parametrize(
    ("transform", "shape"),
    [
        (Affine(30, 0, 0, 0, -31, 0), (9, 9)),
        (Affine(30, 1, 0, 0, -30, 0), (9, 9)),
        (Affine(30, 0, 0, 0, 30, 0), (9, 9)),
        (Affine(30, 0, np.nan, 0, -30, 0), (9, 9)),
        (Affine(30, 0, 0, 0, -30, 0), (2, 9)),
    ],
)
def test_invalid_grid_blocks_design(transform, shape):
    with pytest.raises(ValueError, match="BLOCKED_GRID_GEOMETRY"):
        d.validate_grid(transform, shape)


def test_native_target_is_scaled_meters_with_valid_zero_and_centimetric_rounding():
    raw = np.array([[12345, 0, -12345, 99999]], dtype=np.int32)
    target, valid = d.native_meters(raw, [[True, True, True, False]])
    np.testing.assert_allclose(target[0, :3], [123.45, 0, -123.45], atol=1e-5)
    assert valid[0, 1]
    assert np.isnan(target[0, 3])
    assert target.dtype == np.float32


def test_bilinear_reconstructs_linear_surface_at_interior_target_centers():
    # Coarse centers at target coords 1.5,4.5,...; target centers .5,1.5,...
    r, c = np.mgrid[:5, :6]
    coarse = (3 * (3 * c + 1.5) + 2 * (3 * r + 1.5)).astype(np.float32)
    base, valid = d.bilinear_base(
        coarse, np.ones(coarse.shape, bool), TRANSFORM, "EPSG:3857", (15, 18)
    )
    rr, cc = np.mgrid[:15, :18]
    expected = 3 * (cc + 0.5) + 2 * (rr + 0.5)
    assert valid.all()
    np.testing.assert_allclose(base[2:-2, 2:-2], expected[2:-2, 2:-2], atol=1e-5)


def test_bilinear_does_not_renormalize_away_a_missing_coarse_neighbor():
    coarse = np.full((5, 5), 50, np.float32)
    valid = np.ones((5, 5), bool)
    valid[2, 2] = False
    base, good = d.bilinear_base(coarse, valid, TRANSFORM, "EPSG:3857", (15, 15))
    assert not good[7, 7]
    assert not good[6, 6]
    assert np.isnan(base[6, 6])
    assert good[0, 0]
    assert base[0, 0] == 50


def test_proxy_identity_is_native_minus_bilinear_and_not_highpass():
    x = surface()
    coarse, base, residual, valid = d.proxy(x, np.ones(x.shape, bool), TRANSFORM, "EPSG:3857")
    np.testing.assert_allclose((base + residual)[valid], x[valid], atol=1e-5)
    np.testing.assert_array_equal(residual[valid], (x - base)[valid])
    assert coarse.shape == (6, 7)
    assert np.std(residual) > 0


def norm_record(split, offset=0):
    x = np.arange(4 * 5 * 6).reshape(4, 5, 6).astype(np.float32) + offset
    return {
        "split": split,
        "inputs": x,
        "residual_m": surface((4, 5)) - 110 + offset,
        "valid": np.ones((4, 5), bool),
    }


def test_normalization_and_target_scale_fit_exclusively_train_and_invert():
    train = norm_record("TRAIN")
    params = d.fit_normalization([train])
    leaked = d.fit_normalization([train, norm_record("DEV", 1e8), norm_record("PROXY_EVAL", -1e8)])
    assert params == leaked
    np.testing.assert_allclose(params["mean"], train["inputs"].mean(axis=(0, 1)))
    target = train["residual_m"]
    normalized = target / params["TARGET_SCALE_M"]
    np.testing.assert_allclose(normalized * params["TARGET_SCALE_M"], target, atol=1e-5)
    assert params["TARGET_SCALE_M"] == pytest.approx(target.std())
    assert params["fit_split"] == "TRAIN"
    dev = norm_record("DEV", 100)
    x = d.normalize_inputs(dev["inputs"], dev["valid"], params)
    expected = (dev["inputs"] - params["mean"]) / params["std"]
    np.testing.assert_allclose(x[..., :6], expected, rtol=1e-6)
    assert x[..., :6].mean() > 1  # DEV is never recentered to its own mean.


def test_mask_channel_is_valid_one_invalid_zero_and_never_standardized():
    rec = norm_record("TRAIN")
    params = d.fit_normalization([rec])
    rec["valid"][0, 0] = False
    x = d.normalize_inputs(rec["inputs"], rec["valid"], params)
    assert x.shape == (4, 5, 7)
    np.testing.assert_array_equal(x[..., 6], rec["valid"].astype(np.float32))
    assert (x[0, 0, :6] == 0).all()


def test_empty_or_degenerate_train_normalization_is_blocked():
    with pytest.raises(ValueError, match="TRAIN"):
        d.fit_normalization([norm_record("DEV")])
    rec = norm_record("TRAIN")
    rec["residual_m"][:] = 1
    with pytest.raises(ValueError, match="degenerate"):
        d.fit_normalization([rec])


def test_reflectance_once_ndvi_float32_on_target_grid_without_dn_boost():
    red = d.reflectance(np.array([[1000, 0, -100]], dtype=np.float32), [[True, True, False]])
    nir = d.reflectance(np.array([[3000, 0, 5000]], dtype=np.float32), [[True, True, True]])
    np.testing.assert_allclose(red, [[0.1, 0, 0]], atol=1e-8)
    result = d.ndvi(red, nir)
    np.testing.assert_array_equal(result, (nir - red) / (nir + red + np.float32(1e-6)))
    assert result.dtype == np.float32
    assert result[0, 1] == 0
    assert result[0, 0] == pytest.approx(0.5, abs=2e-6)
    contract = d.contracts()["spectral_contract"]
    assert contract["raw_to_reflectance_factor_once"] == 0.0001
    assert not contract["per_pixel_SCL_cloud_mask"]


def test_patch_core_halo_guard_and_mercator_physical_macroblock_floor():
    dataset = SimpleNamespace(transform=TRANSFORM, crs="EPSG:3857", height=7777, width=10393)
    geometry = d.patch_geometry(dataset, d.validate_grid(TRANSFORM, (7777, 10393)))
    assert (geometry["support"], geometry["core"], geometry["halo"]) == (160, 128, 16)
    assert geometry["loss_slice"] == [16, 144, 16, 144]
    assert geometry["minimum_macroblock_ground_edge_m"] >= 30000
    assert geometry["macroblock_edge_pixels"] % 3 == 0
    assert geometry["macroblock_edge_pixels"] >= 6 * 160
    assert geometry["theoretical_receptive_field_pixels"] == 1023
    assert geometry["effective_receptive_field_pixels"] == 160
    assert geometry["guard_band_pixels"] >= geometry["effective_receptive_field_pixels"]
    assert geometry["physical_pixel_spacing_m_range"][1] < TRANSFORM.a


def test_split_is_macroblock_deterministic_seeded_and_has_no_overlap():
    blocks = [block(i) for i in range(70)]
    assigned, counts = d.assign_blocks(blocks)
    again, counts_again = d.assign_blocks(blocks)
    different, _ = d.assign_blocks(blocks, seed=43)
    assert assigned == again
    assert counts == counts_again == {"TRAIN": 49, "DEV": 11, "PROXY_EVAL": 10}
    assert [r["split"] for r in assigned] != [r["split"] for r in different]
    assert "split" not in blocks[0]
    memberships = [{r["id"] for r in assigned if r["split"] == s} for s in d.SPLITS]
    assert sum(map(len, memberships)) == len(set.union(*memberships)) == 70
    for i, left in enumerate(assigned):
        for right in assigned[i + 1 :]:
            assert not d.intersects(left["pixel_bounds"], right["pixel_bounds"])


def test_spatial_guard_separates_supports_and_no_patch_crosses_split_or_i06_buffer():
    blocks = [block(i) for i in range(40)]
    # Simulate an I06 footprint buffered by an entire patch; dependency also excluded.
    exclusion = d.buffer_bounds([450, 200, 550, 300], 160)
    blocks[0]["excluded_pixel_bounds"] = [exclusion]
    assigned, _ = d.assign_blocks(blocks)
    for row in assigned:
        for support in d.plan_patches(row):
            assert d.contains(row["usable_pixel_bounds"], support)
            dependency = d.buffer_bounds(support, d.DEGRADATION_HALO)
            assert d.contains(row["pixel_bounds"], dependency)
            assert not any(d.intersects(dependency, e) for e in row["excluded_pixel_bounds"])
    left, right = blocks[0], blocks[1]
    assert right["usable_pixel_bounds"][0] - left["usable_pixel_bounds"][2] >= 160
    assert len(list(d.plan_patches(blocks[0]))) < len(list(d.plan_patches(block(0))))


def test_inventory_masks_exclusions_and_partial_edges_on_real_raster_api():
    # Miniature geometry to exercise IO; the 30km/160 contract is tested separately.
    transform = Affine(30, 0, -5500000, 0, -30, -3100000)
    shape = (240, 450)
    geometry = {
        "grid": {"target_shape": list(shape)},
        "macroblock_edge_pixels": 240,
        "block_erosion_per_side_pixels": 4,
        "guard_band_grid_units": 4800,
    }
    profile = {
        "driver": "GTiff",
        "height": shape[0],
        "width": shape[1],
        "count": 1,
        "dtype": "int32",
        "crs": "EPSG:3857",
        "transform": transform,
    }
    with MemoryFile() as memory, memory.open(**profile) as dataset:
        dataset.write(surface(shape).astype(np.int32), 1)
        rows, _ = d.build_inventory(dataset, geometry, [])
        assert rows[0]["eligible"]
        assert not rows[1]["eligible"]
        x, y = transform * (80, 80)
        roi = {"name": "I06", "bounds": [x - 10, y - 10, x + 10, y + 10], "crs": "EPSG:3857"}
        excluded_rows, exclusions = d.build_inventory(dataset, geometry, [roi])
        assert excluded_rows[0]["valid_patch_count"] == 0
        assert exclusions[0]["role"] == "REGRESSION_ONLY"
        assert exclusions[0]["buffer_grid_units"] == 4800


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ({"TRAIN": 20, "DEV": 5, "PROXY_EVAL": 5}, "SUFFICIENT_BLOCK_DIVERSITY"),
        ({"TRAIN": 19, "DEV": 6, "PROXY_EVAL": 5}, "INSUFFICIENT_BLOCK_DIVERSITY"),
        ({"TRAIN": 21, "DEV": 4, "PROXY_EVAL": 5}, "INSUFFICIENT_BLOCK_DIVERSITY"),
        ({"TRAIN": 21, "DEV": 5, "PROXY_EVAL": 4}, "INSUFFICIENT_BLOCK_DIVERSITY"),
    ],
)
def test_minimum_corpus_never_silently_relaxes(counts, expected):
    assert d.corpus_status(counts) == expected


def test_eval_is_sealed_with_membership_geometry_hashes_and_forbidden_tuning():
    rows, counts = d.assign_blocks([block(i) for i in range(40)])
    files = [{"path": "fixture.tif", "sha256": "a" * 64}]
    sealed = d.seal_split(rows, counts, files, {"guard_band_pixels": 160}, [])
    assert sealed["PROXY_EVAL_SEALED"]
    assert sealed["files"] == files
    assert not sealed["metrics_consumed"]
    assert "normalization" in sealed["EVAL_forbidden_uses"]
    assert "selection" in sealed["EVAL_forbidden_uses"]
    assert len(sealed["membership"]["PROXY_EVAL"]) == counts["PROXY_EVAL"]
    assert not d.seal_split([], dict.fromkeys(d.SPLITS, 0), [], {}, [])["PROXY_EVAL_SEALED"]


def test_metadata_schema_authenticates_units_scale_provenance_and_initialization():
    schema = d.metadata_schema()
    assert schema["$schema"].endswith("2020-12/schema")
    assert set(schema["required"]) == set(schema["properties"])
    fields = schema["properties"]
    for name in (
        "training_commit",
        "training_script_hash",
        "source_dem_hash",
        "split_manifest_hash",
        "sentinel_contract",
        "input_mean",
        "input_std",
        "optimizer_state",
        "proxy_metrics",
        "train_block_ids",
        "dev_block_ids",
        "eval_block_ids",
        "known_limitations",
    ):
        assert name in schema["required"]
    assert fields["TARGET_SCALE_M"]["exclusiveMinimum"] == 0
    assert fields["target_unit"]["const"] == "METERS_BY_CONSTRUCTION"
    assert fields["channel_order"]["const"] == list(d.ORDER)
    config = d.contracts()["training_config"]
    assert config["encoder_weights"] is None
    assert config["init"] == "FROM_SCRATCH"
    assert config["max_epochs"] == 30
    assert config["early_stopping_patience"] == 5
    assert config["scheduler"] is None


def test_gates_preregister_exact_five_percent_structural_two_and_block_bootstrap():
    contracts = d.contracts()
    accuracy = contracts["acceptance_gates"]["proxy_accuracy"]
    assert accuracy["median_block_relative_MAE_improvement_min"] == 0.05
    assert accuracy["fraction_eval_blocks_improving_MAE_min"] == 0.7
    assert not accuracy["thresholds_posthoc_changes"]
    assert (
        contracts["acceptance_gates"]["proxy_structural"]["max_macro_MAE_regression_fraction"]
        == 0.02
    )
    bootstrap = contracts["evaluation_contract"]["bootstrap"]
    assert bootstrap["unit"] == "MACROBLOCK"
    assert not bootstrap["pixelwise_p_values"]
    assert "NOT_ASSESSABLE_SMALL_N" in bootstrap["small_n"]


def test_exclusive_output_refuses_overwrite_and_nonfinite_json(tmp_path):
    output = tmp_path / "contract.json"
    d.write(output, {"sealed": True})
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        d.write(output, {"sealed": False})
    assert output.read_bytes() == before
    with pytest.raises(ValueError, match="JSON"):
        d.write(tmp_path / "invalid.json", {"bad": float("nan")})
    assert not (tmp_path / "invalid.json").exists()


def test_design_refuses_existing_results_before_any_raster_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "authenticate_refs", lambda: {})
    d.write(tmp_path / "manifest_before.json", {})
    d.write(tmp_path / "decision.json", {"sealed": True})
    with pytest.raises(FileExistsError, match="overwrite"):
        d.design(tmp_path)


def test_analytic_control_and_no_training_or_checkpoint_serialization():
    assert d.analytic_checks()["T_equals_B_plus_R"]
    tree = ast.parse(Path(d.__file__).read_text(encoding="utf-8"))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(n.name for n in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {"step", "backward", "train", "save", "save_checkpoint"}
    assert not any(x and x.startswith(("torch", "segmentation_models_pytorch")) for x in imports)
    assert not d.contracts()["training_config"]["training_executed"]
