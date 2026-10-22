"""I14 frozen causal design, physical loss metadata and DEV-only lifecycle guards."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("train_sr_proxy_m2")


def metadata():
    data = m.m1.authenticate_inputs(full=False)
    data["patches"] = [p for p in data["patches"] if p["split"] in ("TRAIN", "DEV")]
    data["shards"] = [r for r in data["shards"] if r["split"] in ("TRAIN", "DEV")]
    return data


def test_baseline_head_and_local_origin():
    assert m.authenticate_refs()["refs"]["HEAD"] == m.BASELINE


@pytest.mark.parametrize("ref", ["HEAD", "origin/" + m.BRANCH, "main"])
def test_head_and_protected_ref_mismatch_blocks(ref, monkeypatch):
    original = m.m1.design.git

    def changed(*args):
        return "0" * 40 if args == ("rev-parse", ref) else original(*args)

    monkeypatch.setattr(m.m1.design, "git", changed)
    with pytest.raises(m.m1.TrainingBlockedError, match="BLOCK_"):
        m.authenticate_refs()


@pytest.mark.parametrize("name", list(m.CONTRACTS))
def test_each_contract_hash_blocks_before_model(name, monkeypatch):
    original = m.sha
    monkeypatch.setattr(
        m, "sha", lambda p: "0" * 64 if Path(p) == m.CONTRACTS[name][0] else original(p)
    )
    monkeypatch.setattr(m.m1, "new_model", lambda: pytest.fail("premature model"))
    with pytest.raises(m.m1.TrainingBlockedError, match="CONTRACT_HASH"):
        m.authenticate_contracts()


@pytest.mark.parametrize(
    ("file", "field", "value", "error"),
    [
        ("decision.json", "I13C_STATUS", "FAIL", "I13C_NOT_PASS"),
        ("holdout_lock.json", "status", "UNLOCKED", "HOLDOUT_LOCK"),
        ("holdout_lock.json", "evaluation_unlocked", True, "HOLDOUT_LOCK"),
    ],
)
def test_holdout_pass_and_lock_required(file, field, value, error, monkeypatch):
    original = m.read

    def changed(path):
        payload = original(path)
        if Path(path) == m.I13C / file:
            payload[field] = value
        return payload

    monkeypatch.setattr(m, "read", changed)
    with pytest.raises(m.m1.TrainingBlockedError, match=error):
        m.authenticate_contracts()


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "UNLOCKED"), ("REFERENCE_VALUES_BLINDED", False), ("evaluation_unlocked", True)],
)
def test_reference_lock_required(field, value, monkeypatch):
    original = m.read

    def changed(path):
        payload = original(path)
        if Path(path) == m.CONTRACTS["reference_lock"][0]:
            payload[field] = value
        return payload

    monkeypatch.setattr(m, "read", changed)
    with pytest.raises(m.m1.TrainingBlockedError, match="REFERENCE_LOCK"):
        m.authenticate_contracts()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("architecture", "other"),
        ("encoder", "resnet18"),
        ("encoder_weights", "imagenet"),
        ("init", "M1_WARM_START"),
        ("optimizer", "AdamW"),
        ("learning_rate", 0.001),
        ("batch_size", 8),
        ("training_device", "cuda"),
        ("seed", 43),
        ("max_epochs", 31),
        ("early_stopping_patience", 6),
        ("early_stopping_min_delta", 0.001),
        ("adam_betas", [0.8, 0.99]),
        ("weight_decay", 0.1),
        ("scheduler", "cosine"),
        ("TARGET_SCALE_M", 1),
        ("input_mean", [0] * 6),
        ("input_std", [1] * 6),
        ("LOW_THRESHOLD_M", 0.2),
        ("W_LOW", 1),
        ("W_HIGH", 1),
        ("patch_geometry", {"support": 128}),
        ("channel_order", []),
    ],
)
def test_only_loss_can_change(field, value):
    data = metadata()
    config = m.training_config(data)
    config[field] = value
    with pytest.raises(ValueError, match="BLOCK"):
        m.causal_audit(data, config)


def test_real_config_causal_isolation_and_train_dev_counts():
    data = metadata()
    config = m.training_config(data)
    assert m.causal_audit(data, config)["LOSS_IS_ONLY_CAUSAL_INTERVENTION"]
    for split, patches, blocks in (("TRAIN", 1201, 35), ("DEV", 272, 8)):
        ds = m.Dataset(data, split)
        assert len(ds) == patches
        assert len(ds.records) == blocks
        assert config[split]["patches"] == patches
        assert all(r["split"] == split for r in ds.records.values())
    assert config["encoder_weights"] is None
    assert config["init"] == "FROM_SCRATCH"
    assert config["normalization_sha256"] == m.m1.EXPECTED_HASHES["normalization"]


@pytest.mark.parametrize("split", ["PROXY_EVAL", "HOLDOUT", "NEW_HOLDOUT", "PEC_A"])
def test_off_limits_dataset_never_loads_arrays(split, monkeypatch):
    monkeypatch.setattr(m.m1.corpus, "load_shard", lambda *a, **k: pytest.fail("forbidden read"))
    with pytest.raises(m.m1.TrainingBlockedError, match="NON_TRAIN_DEV"):
        m.Dataset(metadata(), split)


def test_authentication_full_only_loads_i09_train_dev(monkeypatch):
    loaded = []
    original = m.m1.corpus.load_shard

    def load(record, **kwargs):
        assert record["split"] in ("TRAIN", "DEV")
        loaded.append(record["block_id"])
        return original(record, **kwargs)

    monkeypatch.setattr(m.m1.corpus, "load_shard", load)
    data, _ = m.authenticate_data()
    assert len(loaded) == 43
    assert len(data["patches"]) == 1473


def test_physical_membership_kept_separate_from_rounded_normalization(monkeypatch):
    data = metadata()
    ds = m.Dataset(data, "TRAIN")
    patch = ds.patches[0]
    c, r, c1, r1 = patch["local_support"]
    shape = (r1, c1)
    x = np.zeros((7, *shape), np.float32)
    x[0] = np.float32(1000)
    x[6] = 1
    target = np.full(shape, np.float32(1000.1))
    arrays = {
        "inputs": x,
        "target": target,
        "residual": target - x[0],
        "valid": np.ones(shape, bool),
    }
    monkeypatch.setattr(m.m1.corpus, "load_shard", lambda *a, **kw: arrays)
    inputs, norm, _ = ds[0]
    physical = ds.meters([0])
    assert inputs.shape == (7, 160, 160)
    assert physical.dtype == torch.float64
    assert physical[0, 0, 0, 0] == float(np.float32(1000.1)) - 1000
    assert norm.dtype == np.float32
    with pytest.raises(m.m1.TrainingBlockedError, match="NO_HOLDOUT_UNLOCK"):
        ds.unlock()


@pytest.mark.parametrize(
    "target", [0, 0.1, -0.1, np.nextafter(0.1, 1), -np.nextafter(0.1, 1), 1, -1]
)
def test_fixed_low_high_weight_boundary_and_gradient(target):
    meters = torch.tensor([target, 1.0], dtype=torch.float64)
    pred = torch.tensor([2.0, 4.0], dtype=torch.float64, requires_grad=True)
    norm = torch.zeros(2, dtype=torch.float64)
    valid = torch.ones(2, dtype=torch.bool)
    w = m.W_LOW if abs(target) <= 0.1 else m.W_HIGH
    result = m.loss_design.weighted_l1(pred, norm, meters, valid, m.W_LOW, m.W_HIGH)
    assert result.item() == pytest.approx((2 * w + 4 * m.W_HIGH) / (w + m.W_HIGH))
    result.backward()
    assert pred.grad[0] / pred.grad[1] == pytest.approx(w / m.W_HIGH)


def test_invalid_excluded_denominator_and_core_halo():
    pred = torch.zeros((1, 1, 160, 160), dtype=torch.float64, requires_grad=True)
    target = torch.zeros_like(pred)
    meters = torch.ones_like(pred)
    valid = torch.zeros_like(pred, dtype=torch.bool)
    with torch.no_grad():
        pred[..., 16, 16], pred[..., 16, 17], pred[..., 0, 0] = 2, 4, 1e9
        pred[..., 16, 18] = float("nan")
        meters[..., 16, 16] = 0.1
        valid[..., 16, 16:18], valid[..., 0, 0] = True, True
    result = m.loss_design.core_weighted_l1(pred, target, meters, valid, m.W_LOW, m.W_HIGH)
    assert result.item() == pytest.approx((2 * m.W_LOW + 4 * m.W_HIGH) / (m.W_LOW + m.W_HIGH))
    result.backward()
    assert pred.grad[..., 0, 0] == 0
    assert pred.grad[..., 16, 18] == 0


def test_global_weights_unchanged_with_different_batch_compositions():
    ratios = []
    for high_count in (1, 10):
        meters = torch.tensor([0.0] + [1.0] * high_count, dtype=torch.float64)
        pred = torch.ones_like(meters, requires_grad=True)
        result = m.loss_design.weighted_l1(
            pred,
            torch.zeros_like(pred),
            meters,
            torch.ones_like(pred, dtype=torch.bool),
            m.W_LOW,
            m.W_HIGH,
        )
        result.backward()
        ratios.append(float(pred.grad[0] / pred.grad[1]))
    assert ratios == pytest.approx([m.W_LOW / m.W_HIGH] * 2)


@pytest.mark.parametrize("nonfinite", [float("nan"), float("inf")])
def test_nonfinite_and_empty_valid_block(nonfinite):
    p = torch.tensor([nonfinite])
    t = torch.zeros(1)
    meters = t.double()
    with pytest.raises(ValueError, match="NONFINITE"):
        m.loss_design.weighted_l1(p, t, meters, torch.tensor([True]), m.W_LOW, m.W_HIGH)
    with pytest.raises(ValueError, match="EMPTY"):
        m.loss_design.weighted_l1(t, t, meters, torch.tensor([False]), m.W_LOW, m.W_HIGH)


def test_selection_equal_macroblocks_unequal_patch_sizes_and_earliest_tie():
    sums = {"one_patch": [1 * 16384, 16384], "ten_patches": [3 * 163840, 163840]}
    assert m.m1.macro_mae(sums) == 2
    assert m.m1.macro_mae(sums) != sum(v[0] for v in sums.values()) / sum(
        v[1] for v in sums.values()
    )
    selection = m.m1.Selection()
    assert selection.update(1, 2)
    for epoch in range(2, 7):
        assert not selection.update(epoch, 2)
    assert selection.epoch == 1
    assert selection.stop


def synthetic_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "STORAGE", tmp_path)
    out = tmp_path / "run01/checkpoints"
    out.mkdir(parents=True)
    config_path = tmp_path / "config.json"
    config = {"seed": 42}
    m.write(config_path, config)
    payload = {
        "model_state_dict": {"weight": torch.tensor([1.0])},
        "optimizer_state_dict": {"state": {}, "param_groups": []},
        "epoch": 2,
        "global_step": 152,
        "metadata": {
            "training_config": config,
            "loss_contract_sha256": m.CONTRACTS["loss"][1],
            "training_config_sha256": m.sha(config_path),
        },
    }
    path = out / "epoch02.pt"
    record = m.save_checkpoint(path, payload)
    manifest = {
        "checkpoint": record,
        "selected_epoch": 2,
        "global_step": 152,
        "training_config": m.identity(config_path),
    }
    return path, config, manifest


def test_checkpoint_roundtrip_structure_manifest_and_no_overwrite(tmp_path, monkeypatch):
    path, config, manifest = synthetic_checkpoint(tmp_path, monkeypatch)
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    payload = m.validate_checkpoint(path, manifest, config)
    assert payload["model_state_dict"]["weight"].item() == 1
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    with pytest.raises(FileExistsError):
        m.save_checkpoint(path, payload)
    manifest["selected_epoch"] = 3
    with pytest.raises(m.m1.TrainingBlockedError, match="CHECKPOINT_EPOCH"):
        m.validate_checkpoint(path, manifest, config)


def test_checkpoint_corruption_blocks(tmp_path, monkeypatch):
    path, config, manifest = synthetic_checkpoint(tmp_path, monkeypatch)
    path.write_bytes(b"corrupt")
    with pytest.raises(m.m1.TrainingBlockedError, match="CHECKPOINT_HASH"):
        m.validate_checkpoint(path, manifest, config)


def test_preservation_catches_bytes_and_mtime(tmp_path):
    path = tmp_path / "critical"
    path.write_bytes(b"before")
    rows = m.preserved([str(path)])
    m.verify_preserved(rows)
    path.write_bytes(b"after")
    with pytest.raises(m.m1.TrainingBlockedError, match="PRESERVATION"):
        m.verify_preserved(rows)


def test_exclusive_run_creation_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path / "evidence")
    monkeypatch.setattr(m, "STORAGE", tmp_path / "data")
    (m.OUT / "run01").mkdir(parents=True)
    with pytest.raises(m.m1.TrainingBlockedError, match="EXCLUSIVE_RUN"):
        m.train("run01")


def test_integrity_scope_no_forward_or_reference_use():
    assert m.INTEGRITY["NEW_HOLDOUT_MODEL_INPUT_READS"] == 0
    assert m.INTEGRITY["M1_NEW_HOLDOUT_FORWARDS"] == 0
    assert m.INTEGRITY["M2_NEW_HOLDOUT_FORWARDS"] == 0
    assert m.INTEGRITY["OLD_EVAL_V2_NEW_FORWARDS"] == 0
    assert m.INTEGRITY["NEW_HOLDOUT_TARGET_STATS_OPENED"] is False
    assert m.INTEGRITY["REFERENCE_VALUES_BLINDED"] is True
    assert m.INTEGRITY["PRODUCTION_CHANGE"] is False


def test_completed_run_readonly_verify_bytes_and_mtimes(tmp_path, monkeypatch):
    # Synthetic completed run exercises the same public verify path without training.
    checkpoint, config, manifest = synthetic_checkpoint(tmp_path, monkeypatch)
    out = tmp_path / "evidence"
    out.mkdir()
    config_path = out / "m2_training_config.json"
    m.write(config_path, config)
    manifest["training_config"] = m.identity(config_path)
    manifest["selected_epoch"], manifest["DEV_selection_score"] = 1, 2.0
    payload = torch.load(checkpoint, weights_only=True)
    payload["epoch"] = 1
    payload["metadata"]["training_config_sha256"] = m.sha(config_path)
    with checkpoint.open("wb") as stream:
        torch.save(payload, stream)
    manifest["checkpoint"] = m.identity(checkpoint)
    m.write(out / "m2_selected_checkpoint_manifest.json", manifest)
    rows = [
        {
            "epoch": i,
            "DEV_selection_metric": 2.0,
            "DEV_macroblock_count": 8,
            "DEV_patch_count": 272,
            "DEV_blocks": {str(j): {"MAE_norm": 2.0} for j in range(8)},
        }
        for i in range(1, 7)
    ]
    m.write(out / "training_history.json", rows)
    m.write(out / "decision.json", {"I14_STATUS": "PASS", **m.INTEGRITY})
    m.write(out / "preservation_before.json", [])
    m.write(
        out / "run_seal.json",
        {
            "files": m.preserved(str(p) for p in out.iterdir()),
            "large_artifacts": m.preserved([str(checkpoint)]),
        },
    )
    monkeypatch.setattr(m, "authenticate_refs", lambda: {})
    monkeypatch.setattr(m, "authenticate_contracts", lambda: ({}, {}))
    before = m.preserved(str(p) for p in tmp_path.rglob("*") if p.is_file())
    monkeypatch.setattr(m.m1, "new_model", lambda: pytest.fail("verify instantiated model"))
    assert m.verify(out)["VERIFY_STATUS"] == "PASS"
    m.verify_preserved(before)
    json.dumps(m.verify(out), allow_nan=False)
