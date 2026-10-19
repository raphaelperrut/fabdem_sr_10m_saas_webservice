"""I09 contracts: immutable splits, corpus integrity, TRAIN-only fit, no updates."""

from __future__ import annotations

import ast
import importlib
import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from affine import Affine
from rasterio.io import MemoryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
b = importlib.import_module("build_sr_proxy_corpus")
TRANSFORM = Affine(30, 0, -5500000, 0, -30, -3100000)


def blocks():
    rows = []
    for i in range(63):
        c, r = i % 9 * 1065, i // 9 * 1065
        rows.append(
            {
                "id": f"b{i:03d}",
                "eligible": True,
                "pixel_bounds": [c, r, c + 1065, r + 1065],
                "usable_pixel_bounds": [c + 84, r + 84, c + 981, r + 981],
                "patches": [[c + 84, r + 84, c + 244, r + 244]],
                "excluded_pixel_bounds": [],
                "median_elevation_m": float(i * 10),
                "median_slope_degrees": float(i % 17),
                "roughness_m": float(i % 5),
                "zero_fraction": float(i % 4) / 10,
                "valid_fraction": 1.0,
                "split": "V1_MEMBERSHIP_IGNORED",
            }
        )
    return rows


def fixture_arrays(shape=(180, 300)):
    r, c = np.mgrid[: shape[0], : shape[1]]
    target = (20 + r * 0.05 + c * 0.03 + np.sin(c / 5)).astype(np.float32)
    valid = np.ones(shape, bool)
    coarse, base, residual, proxy_valid = b.i08.proxy(target, valid, TRANSFORM, "EPSG:3857")
    rng = np.random.default_rng(42)
    spectral = rng.uniform(0, 18000, size=(4, *shape)).astype(np.float32) * np.float32(0.0001)
    inputs = np.stack(
        [base, *spectral, b.i08.ndvi(spectral[0], spectral[3]), valid.astype(np.float32)]
    )
    return {
        "inputs": inputs,
        "target": target,
        "residual": residual,
        "valid": proxy_valid,
        "dem_valid": valid,
        "coarse": coarse,
    }


def fixture_patches():
    return [
        {
            "id": "train_p0",
            "block_id": "train",
            "split": "TRAIN",
            "local_support": [0, 0, 160, 160],
            "local_core": [16, 16, 144, 144],
        },
        {
            "id": "train_p1",
            "block_id": "train",
            "split": "TRAIN",
            "local_support": [128, 0, 288, 160],
            "local_core": [144, 16, 272, 144],
        },
    ]


def persist_fixture(folder):
    folder.mkdir()
    arrays = fixture_arrays()
    grid = {
        "shape": [180, 300],
        "crs": "EPSG:3857",
        "transform": list(TRANSFORM)[:6],
        "global_pixel_bounds": [0, 0, 300, 180],
    }
    files = {k: b.save_array(folder / (k + ".npy"), v) for k, v in arrays.items()}
    b.write(folder / "grid.json", {**grid, "channel_order": list(b.i08.ORDER)})
    return {
        "block_id": "train",
        "split": "TRAIN",
        "grid": grid,
        "files": files,
        "grid_file": b.identity(folder / "grid.json"),
    }


def test_v1_authentication_and_no_mutation(tmp_path, monkeypatch):
    path = tmp_path / "v1.json"
    b.write(path, {"blocks": blocks()})
    digest = b.sha(path)
    monkeypatch.setattr(b, "V1_HASH", digest)
    original = path.read_bytes()
    data = b.authenticate_v1(path)
    b.assign_v2(data["blocks"])
    assert len(data["blocks"]) == 63
    assert path.read_bytes() == original
    monkeypatch.setattr(b, "V1_HASH", "0" * 64)
    with pytest.raises(b.CorpusBlockedError, match="V1_HASH"):
        b.authenticate_v1(path)


def test_v1_refuses_wrong_eligible_count_and_duplicate_ids(tmp_path, monkeypatch):
    for name, rows in (("count", blocks()[:-1]), ("duplicate", blocks()[:-1] + [blocks()[0]])):
        path = tmp_path / (name + ".json")
        b.write(path, {"blocks": rows})
        monkeypatch.setattr(b, "V1_HASH", b.sha(path))
        with pytest.raises(b.CorpusBlockedError, match="BLOCK_IDS"):
            b.authenticate_v1(path)


def test_v2_exact_quotas_determinism_and_pretraining_features_only():
    rows = blocks()
    assigned = b.assign_v2(rows)
    assert assigned == b.assign_v2(rows)
    assert {s: sum(r["split"] == s for r in assigned) for s in b.i08.SPLITS} == b.QUOTAS
    memberships = [{r["id"] for r in assigned if r["split"] == s} for s in b.i08.SPLITS]
    assert len(set.union(*memberships)) == sum(map(len, memberships)) == 63
    assert len(memberships[2]) == 20
    assert rows[0]["split"] == "V1_MEMBERSHIP_IGNORED"
    changed = [
        {**r, "split": "OTHER_V1", "prediction_error": 1e20, "cloudiness": -i}
        for i, r in enumerate(rows)
    ]
    assert [r["split"] for r in b.assign_v2(changed)] == [r["split"] for r in assigned]
    assert [r["split"] for r in b.assign_v2(rows, seed=43)] != [r["split"] for r in assigned]
    source = ast.parse(Path(b.__file__).read_text(encoding="utf-8"))
    function = next(
        n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "assign_v2"
    )
    assert not any(
        isinstance(n, ast.Constant)
        and n.value in ("prediction_error", "cloudiness", "residual", "Sentinel")
        for n in ast.walk(function)
    )


def test_patch_geometry_guard_bands_i06_and_cross_block_audit():
    rows = b.assign_v2(blocks())
    geometry = {"block_erosion_per_side_pixels": 84, "guard_band_pixels": 160}
    audit = b.leakage_audit(rows, geometry)
    assert audit["LEAKAGE_CHECK"] == "PASS"
    index = b.patch_index(rows, TRANSFORM)
    for p in index:
        assert p["local_support"] == [84, 84, 244, 244]
        assert p["local_core"] == [100, 100, 228, 228]
    bad = [{**r} for r in rows]
    bad[0]["excluded_pixel_bounds"] = [[80, 80, 100, 100]]
    with pytest.raises(b.CorpusBlockedError, match="I06_LEAKAGE"):
        b.leakage_audit(bad, geometry)
    bad[0]["excluded_pixel_bounds"] = []
    bad[0]["patches"] = [[900, 900, 1060, 1060]]
    with pytest.raises(b.CorpusBlockedError, match="CROSSES_BLOCK"):
        b.leakage_audit(bad, geometry)


def item(id_, cloud=5, date="2026-08-02T00:00:00Z"):
    return {
        "id": id_,
        "collection": "sentinel-2-l2a",
        "properties": {"eo:cloud_cover": cloud, "datetime": date},
        "assets": {
            alias: {"href": f"https://example.org/{id_}/{alias}.tif"} for alias in b.ALIASES
        },
    }


def test_sentinel_selection_total_order_and_fixed_window_bands():
    candidates = [
        item("z"),
        item("a"),
        item("cloudy", 31),
        item("wrong", 0, "2026-09-01T00:00:00Z"),
    ]
    chosen, assets, order = b.choose_item(candidates)
    assert chosen["id"] == "a"
    assert order == ["a", "z"]
    assert b.choose_item(list(reversed(candidates)))[0]["id"] == "a"
    assert list(assets) == list(b.BANDS)
    assert assets["B04"]["channel"] == "red"
    del candidates[1]["assets"]["nir"]
    assert b.choose_item(candidates)[0]["id"] == "z"
    with pytest.raises(b.CorpusBlockedError, match="SEALED_BLOCK_UNAVAILABLE"):
        b.choose_item([])


def test_selection_contract_documents_production_order_difference():
    c = b.selection_contract()
    assert c["sort"] == ["eo:cloud_cover asc", "datetime asc", "id asc"]
    assert c["cloud_lte"] == 30
    assert not c["mosaic"]
    assert not c["cloud_SCL_mask"]
    assert "limit100" in c["deterministic_difference"]
    assert c["spectral_factor"] == 0.0001
    assert not c["clip"]


def test_search_pagination_is_complete_and_origin_checked(monkeypatch):
    responses = [
        {"features": [item("a")], "links": [{"rel": "next", "href": b.API + "/page2"}]},
        {"features": [item("b")], "links": []},
    ]
    calls = []

    def fetch(url, payload):
        calls.append((url, payload))
        return responses.pop(0)

    monkeypatch.setattr(b, "fetch_json", fetch)
    features, _ = b.search_items([-50, -28, -49, -27])
    assert [x["id"] for x in features] == ["a", "b"]
    assert calls[0][1]["datetime"] == b.INTERVAL
    assert calls[0][1]["query"]["eo:cloud_cover"]["lte"] == 30
    assert calls[1][1] is None
    monkeypatch.setattr(
        b,
        "fetch_json",
        lambda *_: {"features": [], "links": [{"rel": "next", "href": "http://127.0.0.1/private"}]},
    )
    with pytest.raises(b.CorpusBlockedError, match="ORIGIN"):
        b.search_items([-50, -28, -49, -27])


def test_raw_warp_reflectance_once_without_clipping_and_cache_hash(tmp_path):
    shape = (18, 21)
    grid = {"shape": list(shape), "crs": "EPSG:3857", "transform": list(TRANSFORM)[:6]}
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff",
            height=18,
            width=21,
            count=1,
            dtype="uint16",
            crs="EPSG:3857",
            transform=TRANSFORM,
            nodata=0,
        ) as dataset:
            raw = np.full(shape, 20000, np.uint16)
            raw[0, 0] = 0
            dataset.write(raw, 1)
        path = tmp_path / "raw.npy"
        reflectance, record = b.warp_raw({"href": memory.name}, grid, path)
        assert reflectance.dtype == np.float32
        assert reflectance[3, 3] == 2  # No clipping and no x10000 boost.
        assert reflectance[0, 0] == 0
        assert record["cache"]["sha256"] == b.sha(path)
        assert record["resampling"] == "bilinear"
        assert np.load(path)[3, 3] == 20000
        with pytest.raises(FileExistsError):
            b.warp_raw({"href": memory.name}, grid, path)


def test_ndvi_order_shard_roundtrip_d3_identity_and_logical_hash(tmp_path):
    record = persist_fixture(tmp_path / "shard")
    arrays = b.load_shard(record)
    check = b.check_shard(arrays, record["grid"])
    assert check["D3_bilinear_exact"]
    assert check["channel_order"] == list(b.i08.ORDER)
    assert check["identity_max_abs_m"] <= 1e-5
    x = arrays["inputs"]
    np.testing.assert_array_equal(x[5], (x[4] - x[1]) / (x[4] + x[1] + np.float32(1e-6)))
    for key, a in arrays.items():
        assert b.logical_hash(a) == record["files"][key]["logical_sha256"]


@pytest.mark.parametrize("corruption", ["dtype", "nonfinite", "ndvi", "residual", "coarse", "mask"])
def test_invalid_shard_blocks_instead_of_dropping_block(corruption):
    arrays = fixture_arrays()
    grid = {"shape": [180, 300], "transform": list(TRANSFORM)[:6], "crs": "EPSG:3857"}
    if corruption == "dtype":
        arrays["inputs"] = arrays["inputs"].astype(np.float64)
    if corruption == "nonfinite":
        arrays["inputs"][1, 4, 4] = np.nan
    if corruption == "ndvi":
        arrays["inputs"][5, 4, 4] += 1
    if corruption == "residual":
        arrays["residual"][4, 4] += 1
    if corruption == "coarse":
        arrays["coarse"][4, 4] += 1
    if corruption == "mask":
        arrays["inputs"][6, 4, 4] = 0
    with pytest.raises(b.CorpusBlockedError, match="INVALID_SHARD"):
        b.check_shard(arrays, grid)


def test_shard_missing_or_replaced_block_is_fatal():
    rows = blocks()
    with pytest.raises(b.CorpusBlockedError, match="SEALED_BLOCK_UNAVAILABLE"):
        b.require_blocks(rows, [{"block_id": r["id"]} for r in rows[:-1]])
    with pytest.raises(b.CorpusBlockedError, match="SEALED_BLOCK_UNAVAILABLE"):
        b.require_blocks(rows, [{"block_id": "replacement"} for _ in rows])


def test_streaming_chan_matches_numpy_and_shard_order_with_large_offset():
    x = np.random.default_rng(42).normal(size=(2000, 6)) + 1e5
    forward, reverse = b.Moments(6), b.Moments(6)
    chunks = np.array_split(x, 17)
    for chunk in chunks:
        forward.update(chunk)
    for chunk in reversed(chunks):
        reverse.update(chunk)
    mean, std = forward.finish()
    revmean, revstd = reverse.finish()
    np.testing.assert_allclose(mean, x.mean(axis=0), rtol=b.MOMENT_RTOL, atol=b.MOMENT_ATOL)
    np.testing.assert_allclose(std, x.std(axis=0), rtol=b.MOMENT_RTOL, atol=b.MOMENT_ATOL)
    np.testing.assert_allclose(mean, revmean, rtol=b.MOMENT_RTOL, atol=b.MOMENT_ATOL)
    np.testing.assert_allclose(std, revstd, rtol=b.MOMENT_RTOL, atol=b.MOMENT_ATOL)


def test_unique_train_support_and_core_unions_exclude_dev_eval():
    arrays = fixture_arrays()
    patches = fixture_patches()
    opened = []
    records = [
        {"block_id": "train", "split": "TRAIN"},
        {"block_id": "dev", "split": "DEV"},
        {"block_id": "eval", "split": "PROXY_EVAL"},
    ]

    def loader(record):
        assert record["split"] == "TRAIN"
        opened.append(record["block_id"])
        return arrays

    fitted = b.fit_training(records, patches, loader)
    assert opened == ["train"]
    assert fitted["input_normalization_unique_pixel_count"] == 160 * 288
    assert fitted["target_scale_unique_core_pixel_count"] == 2 * 128 * 128
    mask = b.union_mask((180, 300), patches, "local_support")
    core = b.union_mask((180, 300), patches, "local_core")
    np.testing.assert_allclose(
        fitted["input_mean"], arrays["inputs"][:6, mask].mean(axis=1, dtype=np.float64)
    )
    assert fitted["TARGET_SCALE_M"] == pytest.approx(arrays["residual"][core].std(dtype=np.float64))
    assert fitted["input_normalization_unique_pixel_count"] < 2 * 160 * 160
    # EVAL inputs/errors/cloudiness cannot even reach the fit loader.
    changed = [
        records[0],
        {**records[1], "inputs": "arbitrary"},
        {**records[2], "target": "arbitrary"},
    ]
    assert fitted == b.fit_training(changed, patches, loader)


def test_normalized_loader_keeps_mask_and_inverts_target_using_train_stats():
    arrays = fixture_arrays()
    patches = fixture_patches()
    params = b.fit_training([{"block_id": "train", "split": "TRAIN"}], patches, lambda _: arrays)
    x, y, valid = b.normalized_patch(arrays, patches[0], params)
    assert x.shape == (7, 160, 160)
    assert x.dtype == np.float32
    assert (x[6] == 1).all()
    np.testing.assert_allclose(
        y * params["TARGET_SCALE_M"], arrays["residual"][:160, :160], atol=1e-5
    )
    assert valid.all()


def test_normalization_empty_zero_or_nonfinite_blocks():
    with pytest.raises(b.CorpusBlockedError, match="EMPTY"):
        b.Moments(6).finish()
    m = b.Moments(1)
    m.update(np.ones((20, 1)))
    with pytest.raises(b.CorpusBlockedError, match="ZERO_STD"):
        m.finish()
    with pytest.raises(b.CorpusBlockedError, match="NONFINITE"):
        b.Moments(1).update([[np.nan]])


def test_batch_selection_uses_memory_and_failures_never_loss():
    results = [
        {"batch_size": 1, "stable": True, "peak_bytes": 30, "capacity_bytes": 100, "loss": 999},
        {"batch_size": 2, "stable": True, "peak_bytes": 70, "capacity_bytes": 100, "loss": 999},
        {"batch_size": 4, "stable": True, "peak_bytes": 81, "capacity_bytes": 100, "loss": 0},
    ]
    assert b.choose_batch(results) == 2
    assert b.choose_batch(results[:2] + [{"batch_size": 4, "stable": False}]) == 2
    assert b.choose_batch(results[:2] + [{"batch_size": 4, "stable": False}], reliable=False) == 2
    with pytest.raises(b.CorpusBlockedError, match="HEADROOM"):
        b.choose_batch(results[:2], reliable=False)
    with pytest.raises(b.CorpusBlockedError, match="NO_STABLE"):
        b.choose_batch([{"batch_size": 1, "stable": False}])


def test_memory_probe_backward_has_zero_updates_no_saves_and_only_train(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setitem(
        sys.modules,
        "segmentation_models_pytorch",
        SimpleNamespace(__version__="fixture", Unet=lambda **_: torch.nn.Conv2d(7, 1, 1)),
    )
    record = persist_fixture(tmp_path / "shard")
    b.write(tmp_path / "shards.json", {"shards": [record]})
    b.write(
        tmp_path / "patches.json",
        {
            "patches": fixture_patches()
            + [{"id": "eval_must_not_load", "split": "PROXY_EVAL", "block_id": "absent"}]
        },
    )
    params = b.fit_training([record], fixture_patches())
    b.write(tmp_path / "norm.json", params)
    b.write(tmp_path / "split.json", {})
    b.write(
        tmp_path / "proxy_corpus_manifest.json",
        {
            k: b.identity(tmp_path / name)
            for k, name in (
                ("split", "split.json"),
                ("shard_manifest", "shards.json"),
                ("patch_index", "patches.json"),
                ("normalization", "norm.json"),
            )
        },
    )
    result = tmp_path / "probe.json"
    b.probe_worker(tmp_path, 2, result)
    probe = b.read(result)
    assert probe["stable"]
    assert probe["parameters_unchanged"]
    assert probe["parameter_hash_before"] == probe["parameter_hash_after"]
    assert probe["optimizer_steps"] == probe["checkpoint_saves"] == probe["epochs"] == 0
    assert probe["TRAIN_patch_ids"] == ["train_p0", "train_p1"]
    assert probe["metrics"] == "NOT_USED"
    assert probe["weights_discarded"]


def test_exclusive_outputs_and_metadata_hash_checks(tmp_path):
    path = tmp_path / "sealed.json"
    b.write(path, {"sealed": True})
    record = b.identity(path)
    b.verify_identity(record)
    with pytest.raises(FileExistsError):
        b.exclusive([path])
    with pytest.raises(FileExistsError):
        b.write(path, {"sealed": False})
    with pytest.raises(b.CorpusBlockedError, match="HASH"):
        b.verify_identity({**record, "sha256": "0" * 64})


def test_split_and_frozen_phases_refuse_overwrite_before_work(tmp_path):
    b.write(tmp_path / "proxy_split_manifest_v2.json", {})
    with pytest.raises(FileExistsError):
        b.phase_split(tmp_path)
    b.write(tmp_path / "normalization_v1.json", {})
    with pytest.raises(FileExistsError):
        b.phase_normalize(tmp_path)
    b.write(tmp_path / "training_config_frozen.json", {})
    with pytest.raises(FileExistsError):
        b.phase_memory(tmp_path)


def test_no_training_loop_optimizer_step_or_weight_serialization():
    tree = ast.parse(Path(b.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {
                "step",
                "save_checkpoint",
                "save_model",
                "state_dict",
            }
            if node.func.attr == "save":
                assert isinstance(node.func.value, ast.Name)
                assert node.func.value.id == "np"  # Corpus arrays only; no torch/model save.
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            assert node.target.id not in {"epoch", "epochs"}
    assert "not learned from empirical TRAIN" in b.MASK_LIMITATION
    gate = b.i08.contracts()["acceptance_gates"]["proxy_accuracy"]
    assert gate["median_block_relative_MAE_improvement_min"] == 0.05
    assert gate["fraction_eval_blocks_improving_MAE_min"] == 0.7
    assert b.i08.contracts()["evaluation_contract"]["bootstrap"]["min_eval_blocks"] == 20


def test_ndvi_is_not_legacy_clipped():
    red = np.array([[-0.2]], np.float32)
    nir = np.array([[0.1]], np.float32)
    value = b.i08.ndvi(red, nir)
    assert value.dtype == np.float32
    assert value[0, 0] < -1


def test_shared_asset_download_authenticates_bytes_size_etag_and_refuses_overwrite(
    tmp_path, monkeypatch
):
    class Response(BytesIO):
        headers = {"ETag": '"frozen"'}

    requests = []

    def opened(request, **kwargs):
        requests.append(request)
        return Response(b"frozen-source-bytes")

    monkeypatch.setattr(b, "urlopen", opened)
    remote = {"url": "https://example.org/B04.tif", "content_length": 19, "ETag": '"frozen"'}
    result = b.download_asset(remote, tmp_path)
    assert result["file"]["bytes"] == 19
    b.verify_identity(result["file"])
    assert result["ETag_verified"]
    assert requests[0].get_header("If-match") == '"frozen"'
    with pytest.raises(FileExistsError):
        b.download_asset(remote, tmp_path)


def test_sentinel_reuses_sealed_items_without_requery_or_reselection(tmp_path, monkeypatch):
    prior = tmp_path / "old-items.json"
    metadata = tmp_path / "metadata.json"
    b.write(metadata, {})
    row = {
        "block_id": "a",
        "split": "TRAIN",
        "item_id": "fixed",
        "item_metadata": b.identity(metadata),
        "query": b.identity(metadata),
    }
    b.write(prior, {"items": [row], "SENTINEL_ITEM_MANIFEST_SEALED": True})
    b.write(tmp_path / "manifest_before.json", {"prior_attempt": {"sentinel": b.identity(prior)}})
    for name in ("proxy_split_manifest_v2", "sentinel_selection_contract"):
        b.write(tmp_path / (name + ".json"), {})
    monkeypatch.setattr(b, "checked_split", lambda _: {"blocks": [{"id": "a", "split": "TRAIN"}]})

    def forbidden(*args):
        raise AssertionError("sealed items must not be reselected")

    monkeypatch.setattr(b, "search_items", forbidden)
    b.phase_sentinel(tmp_path)
    result = b.read(tmp_path / "sentinel_item_manifest.json")
    assert result["items"] == [row]
    assert result["reused_sealed_items"]["sha256"] == b.sha(prior)


def test_memory_phase_freezes_batch_config_epoch_and_single_eval_policy(tmp_path, monkeypatch):
    for name in ("proxy_corpus_manifest", "normalization_v1", "proxy_split_manifest_v2"):
        b.write(tmp_path / (name + ".json"), {})
    monkeypatch.setattr(b, "memory_snapshot", lambda: {"available_bytes": 100000})

    def worker(command, **kwargs):
        batch = int(command[command.index("--probe-batch") + 1])
        path = Path(command[command.index("--probe-result") + 1])
        b.write(
            path,
            {
                "batch_size": batch,
                "stable": True,
                "capacity_bytes": 100000,
                "baseline_memory": {"rss_bytes": 100},
                "peak_bytes": 100 + batch * 10,
                "device": "cpu",
            },
        )
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(b.subprocess, "run", worker)
    b.phase_memory(tmp_path)
    config = b.read(tmp_path / "training_config_frozen.json")
    assert config["batch_size"] == 16
    assert config["init"] == "FROM_SCRATCH"
    assert config["encoder_weights"] is None
    assert config["learning_rate"] == 1e-4
    assert config["max_epochs"] == 30
    assert config["early_stopping_patience"] == 5
    assert "every TRAIN index patch" in config["epoch_semantics"]
    assert not config["oversampling"]
    assert config["augmentation"] is None
    assert config["channel7_limitation"] == b.MASK_LIMITATION
    evaluation = b.read(tmp_path / "evaluation_contract_frozen.json")
    assert evaluation["EVAL_block_count"] == 20
    assert evaluation["EVAL_execution"] == "once on DEV-selected checkpoint only"
    assert not evaluation["EVAL_checkpoint_reselection"]
    assert not evaluation["EVAL_every_epoch"]
    template = b.read(tmp_path / "checkpoint_metadata_template.json")
    assert b.MASK_LIMITATION in template["known_limitations"]
    with pytest.raises(FileExistsError):
        b.phase_memory(tmp_path)
