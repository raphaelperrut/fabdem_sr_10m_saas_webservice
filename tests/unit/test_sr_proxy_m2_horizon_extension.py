"""I14B: full-state continuity, absolute epoch order, adaptive disclosure and selection."""

import copy
import importlib
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
e = importlib.import_module("extend_sr_proxy_m2_horizon")


def test_current_head_and_parent_frozen_metadata():
    assert e.authenticate_refs()["HEAD"] == e.BASELINE
    manifest, config, history = e.authenticate_parent(full=False)
    assert manifest["checkpoint"]["sha256"] == e.PARENT_SHA
    assert config["TARGET_SCALE_M"] == e.m1.SCALE
    assert history[-1]["epoch"] == 30


@pytest.mark.parametrize("ref", ["HEAD", "origin/" + e.m.BRANCH, "main"])
def test_wrong_head_blocks(ref, monkeypatch):
    original = e.m1.design.git
    monkeypatch.setattr(
        e.m1.design, "git", lambda *args: "bad" if args == ("rev-parse", ref) else original(*args)
    )
    with pytest.raises(ValueError, match="BLOCK"):
        e.authenticate_refs()


@pytest.mark.parametrize(
    "name",
    ["selected_checkpoint.pt", "m2_selected_checkpoint_manifest.json", "m2_training_config.json"],
)
def test_parent_hash_required(name, monkeypatch):
    original = e.sha
    monkeypatch.setattr(e, "sha", lambda path: "bad" if Path(path).name == name else original(path))
    with pytest.raises(ValueError, match="PARENT_HASH"):
        e.authenticate_parent(full=False)


def test_parent_pass_required(monkeypatch):
    original = e.read

    def changed(path):
        value = original(path)
        if Path(path) == e.PARENT / "decision.json":
            value["I14_STATUS"] = "FAIL"
        return value

    monkeypatch.setattr(e, "read", changed)
    with pytest.raises(ValueError, match="NOT_PASS"):
        e.authenticate_parent(full=False)


@pytest.mark.parametrize("epoch", [31, 32, 50])
def test_shuffle_continues_original_formula(epoch):
    dataset = list(range(1201))
    actual = e.train_order(dataset, epoch)
    expected = np.random.default_rng(42 + epoch - 1).permutation(1201).tolist()
    assert actual == expected
    assert actual != e.m1.train_order(dataset, 0)
    assert (42 + epoch - 1) == {31: 72, 32: 73, 50: 91}[epoch]


@pytest.mark.parametrize("epoch", [0, 1, 30, 51])
def test_no_epoch_reset_or_extra_horizon(epoch):
    with pytest.raises(ValueError, match="EPOCH_NUMBER"):
        e.train_order([0, 1], epoch)


def test_five_nonimprovements_stop35_keep_parent_and_ties():
    selection = e.Selection()
    assert (selection.epoch, selection.best, selection.stale) == (30, e.PARENT_SCORE, 0)
    for epoch in range(31, 36):
        assert not selection.update(epoch, e.PARENT_SCORE)
    assert selection.stop
    assert selection.last == 35
    assert selection.epoch == 30
    with pytest.raises(ValueError, match="SEQUENCE"):
        selection.update(36, 0.1)


def test_strict_improvement_resets_patience():
    selection = e.Selection()
    selection.update(31, 1)
    assert selection.stale == 1
    assert selection.update(32, 0.4)
    assert (selection.epoch, selection.stale) == (32, 0)
    assert not selection.update(33, 0.4)
    assert selection.epoch == 32


def test_continuous_improvement_through50_without_early_stop():
    selection = e.Selection()
    for epoch in range(31, 51):
        assert selection.update(epoch, e.PARENT_SCORE - 0.001 * (epoch - 30))
    assert selection.last == selection.epoch == 50
    assert not selection.stop
    with pytest.raises(ValueError, match="SEQUENCE"):
        selection.update(51, 0.1)


@pytest.mark.parametrize(
    "field",
    [
        "architecture",
        "encoder",
        "in_channels",
        "out_channels",
        "channel_order",
        "input_mean",
        "input_std",
        "TARGET_SCALE_M",
        "TRAIN",
        "DEV",
        "patch_geometry",
        "batch_size",
        "optimizer",
        "adam_betas",
        "adam_eps",
        "weight_decay",
        "learning_rate",
        "loss",
        "LOW_THRESHOLD_M",
        "W_LOW",
        "W_HIGH",
        "training_device",
        "sampling",
        "seed",
        "early_stopping_patience",
        "early_stopping_min_delta",
        "input_domain",
    ],
)
def test_every_non_horizon_setting_unchanged(field):
    parent = e.read(e.PARENT / "m2_training_config.json")
    config = e.extension_config(parent)
    assert e.audit_config(config, parent)["changed_training_fields"] == ["max_epochs"]
    config["training"][field] = "changed"
    with pytest.raises(ValueError, match="HORIZON_ONLY"):
        e.audit_config(config, parent)


def adam_payload(steps=76):
    torch.manual_seed(42)
    model = torch.nn.Linear(2, 1)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)
    x, target = torch.ones(3, 2), torch.zeros(3, 1)
    for _ in range(steps):
        optimizer.zero_grad()
        (model(x) - target).square().mean().backward()
        optimizer.step()
    return (
        model,
        optimizer,
        {
            "model_state_dict": copy.deepcopy(model.state_dict()),
            "optimizer_state_dict": copy.deepcopy(optimizer.state_dict()),
            "epoch": steps // 76,
            "global_step": steps,
        },
    )


def test_adam_roundtrip_moments_steps_and_equivalent_next_update(tmp_path):
    model, optimizer, payload = adam_payload()
    path = tmp_path / "synthetic.pt"
    torch.save(payload, path)
    loaded = torch.load(path, weights_only=True)
    restored_model = torch.nn.Linear(2, 1)
    restored_optimizer, audit = e.restore_training_state(restored_model, loaded, expected_step=76)
    assert audit["OPTIMIZER_STATE_RESTORED"]
    assert e.state_digest(optimizer.state_dict()) == e.state_digest(restored_optimizer.state_dict())
    assert e.state_digest(model.state_dict()) == e.state_digest(restored_model.state_dict())
    for net, opt in ((model, optimizer), (restored_model, restored_optimizer)):
        opt.zero_grad()
        net(torch.ones(3, 2)).square().mean().backward()
        opt.step()
    assert e.state_digest(model.state_dict()) == e.state_digest(restored_model.state_dict())
    assert e.state_digest(optimizer.state_dict()) == e.state_digest(restored_optimizer.state_dict())


@pytest.mark.parametrize("corruption", ["missing", "empty", "nan", "lr", "step", "model_shape"])
def test_insufficient_resume_state_blocks(corruption):
    _, _, payload = adam_payload()
    if corruption == "missing":
        del payload["optimizer_state_dict"]
    elif corruption == "empty":
        payload["optimizer_state_dict"]["state"] = {}
    elif corruption == "nan":
        payload["optimizer_state_dict"]["state"][0]["exp_avg"].fill_(float("nan"))
    elif corruption == "lr":
        payload["optimizer_state_dict"]["param_groups"][0]["lr"] = 0.01
    elif corruption == "step":
        payload["optimizer_state_dict"]["state"][0]["step"] += 1
    else:
        payload["model_state_dict"]["weight"] = torch.zeros(3, 3)
    with pytest.raises(ValueError, match="INSUFFICIENT_RESUME_STATE"):
        e.restore_training_state(torch.nn.Linear(2, 1), payload, expected_step=76)


def test_resume_reproduction_tolerance_frozen():
    assert e.reproduction_check(e.PARENT_SCORE)["RESUME_DEV_ABS_DIFF"] == 0
    with pytest.raises(ValueError, match="REPRODUCTION_MISMATCH"):
        e.reproduction_check(e.PARENT_SCORE + 1e-8)
    with pytest.raises(ValueError, match="REPRODUCTION_MISMATCH"):
        e.reproduction_check(float("nan"))


def test_dropout_is_rng_resume_dependency():
    model = torch.nn.Sequential(torch.nn.Dropout(0.5))
    with pytest.raises(ValueError, match="INSUFFICIENT_RNG"):
        e.stochastic_audit(model, model.state_dict(), {"augmentation": None, "oversampling": False})


def test_adaptive_disclosure_and_exclusions():
    assert e.DISCLOSURE["I14B_INTERVENTION_VS_I14"] == "MAX_OPTIMIZATION_HORIZON_ONLY"
    assert e.DISCLOSURE["I14B_DESIGN_TYPE"] == "DEV_INFORMED_PRE_HOLDOUT_ADAPTATION"
    assert not e.DISCLOSURE["HOLDOUT_USED_TO_TRIGGER_EXTENSION"]
    for split in ("PROXY_EVAL", "HOLDOUT", "PEC_A"):
        with pytest.raises(ValueError, match="NON_TRAIN_DEV"):
            e.m.Dataset({}, split)
    assert e.m.INTEGRITY["REFERENCE_VALUES_BLINDED"]
    assert e.m.INTEGRITY["M2_NEW_HOLDOUT_FORWARDS"] == 0


def test_parent_files_readonly(tmp_path):
    path = tmp_path / "parent"
    path.write_bytes(b"frozen")
    before = e.m.preserved([str(path)])
    assert path.read_bytes() == b"frozen"
    e.m.verify_preserved(before)
    path.write_bytes(b"mutated")
    with pytest.raises(ValueError, match="PRESERVATION"):
        e.m.verify_preserved(before)


@pytest.mark.parametrize("selected_epoch", [30, 31])
def test_final_manifest_single_candidate_and_readonly_validation(selected_epoch, tmp_path):
    path = tmp_path / "selected.pt"
    config = {"test": "extension"}
    payload = {
        "epoch": selected_epoch,
        "global_step": selected_epoch * 76,
        "model_state_dict": {"weight": torch.ones(1)},
        "metadata": {"extension_config": config, "parent_checkpoint_sha256": e.PARENT_SHA},
    }
    torch.save(payload, path)
    final = {
        "checkpoint": e.identity(path),
        "selected_epoch": selected_epoch,
        "global_step": selected_epoch * 76,
        "HOLDOUT_CANDIDATE_COUNT": 1,
    }
    before = e.m.preserved([str(path)])
    if selected_epoch == 30:
        with pytest.raises(ValueError, match="PARENT_SELECTED_HASH"):
            e.validate_selected(final, config)
    else:
        assert e.validate_selected(final, config)["epoch"] == selected_epoch
    e.m.verify_preserved(before)


def test_complete_verify_readonly_without_model_or_forward(tmp_path, monkeypatch):
    parent_config = e.read(e.PARENT / "m2_training_config.json")
    config = e.extension_config(parent_config)
    checkpoint = tmp_path / "selected.pt"
    torch.save(
        {
            "epoch": 31,
            "global_step": 2356,
            "model_state_dict": {"w": torch.ones(1)},
            "metadata": {"extension_config": config, "parent_checkpoint_sha256": e.PARENT_SHA},
        },
        checkpoint,
    )
    e.write(tmp_path / "m2_horizon_extension_config.json", config)
    rows = [
        {
            "epoch": epoch,
            "global_step": epoch * 76,
            "DEV_patch_count": 272,
            "DEV_blocks": {str(i): {"MAE_norm": 0.4} for i in range(8)},
            "DEV_selection_metric": 0.4,
        }
        for epoch in range(31, 37)
    ]
    e.write(tmp_path / "extension_training_history.json", rows)
    e.write(tmp_path / "preservation_before.json", [])
    e.write(tmp_path / "epoch30_DEV_reproduction.json", e.reproduction_check(e.PARENT_SCORE))
    e.write(
        tmp_path / "m2_final_dev_selected_checkpoint_manifest.json",
        {
            "checkpoint": e.identity(checkpoint),
            "selected_epoch": 31,
            "global_step": 2356,
            "DEV_selection_score": 0.4,
            "HOLDOUT_CANDIDATE_COUNT": 1,
        },
    )
    e.write(tmp_path / "decision.json", dict(e.m.INTEGRITY))
    e.write(
        tmp_path / "run_seal.json",
        {"files": e.m.preserved(str(p) for p in tmp_path.iterdir()), "large_artifacts": []},
    )
    monkeypatch.setattr(e, "authenticate_refs", lambda: {})
    monkeypatch.setattr(e, "authenticate_parent", lambda: (None, parent_config, []))
    monkeypatch.setattr(e.m, "authenticate_contracts", lambda: ({}, {}))
    monkeypatch.setattr(e.m1, "new_model", lambda: pytest.fail("verify created a model"))
    before = e.m.preserved(str(p) for p in tmp_path.iterdir())
    assert e.verify(tmp_path)["FINAL_SELECTED_EPOCH"] == 31
    e.m.verify_preserved(before)
