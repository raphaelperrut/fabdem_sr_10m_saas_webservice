"""I10 frozen science and lifecycle guards, tested before the real candidate run."""

from __future__ import annotations

import copy
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("train_sr_proxy_m1")


def fixture_data(split="TRAIN"):
    patch = {
        "id": "b_p000",
        "block_id": "b",
        "split": split,
        "local_support": [0, 0, 160, 160],
        "local_core": [16, 16, 144, 144],
    }
    x = np.empty((7, 160, 160), np.float32)
    x[:6] = np.array(m.MEAN, np.float32)[:, None, None]
    x[6] = 1
    arrays = {
        "inputs": x,
        "residual": np.full((160, 160), np.float32(m.SCALE)),
        "target": x[0] + np.float32(m.SCALE),
        "valid": np.ones((160, 160), bool),
    }
    data = {
        "patches": [patch],
        "shards": [{"block_id": "b", "grid": {"shape": [160, 160]}}],
        "norm": {"input_mean": m.MEAN, "input_std": m.STD, "TARGET_SCALE_M": m.SCALE},
    }
    return data, arrays


def paired_blocks(improved=20, candidate=0.8, baseline=1.0):
    return [
        {
            "block_id": str(i),
            "B0": {"MAE": baseline, "RMSE": baseline},
            "M1": {
                "MAE": candidate if i < improved else 1.01,
                "RMSE": candidate if i < improved else 1.01,
            },
        }
        for i in range(20)
    ]


@pytest.mark.parametrize("key", list(m.EXPECTED_HASHES))
def test_every_frozen_i09_hash_is_required_before_any_model(key, monkeypatch):
    original = m.read
    pointer_path = m.corpus.OUTPUT / "active_run.json"

    def changed(path):
        payload = original(path)
        if Path(path) == pointer_path:
            payload[key]["sha256"] = "0" * 64
        return payload

    monkeypatch.setattr(m, "read", changed)
    monkeypatch.setattr(
        m, "new_model", lambda: pytest.fail("model instantiated before authentication")
    )
    with pytest.raises(m.TrainingBlockedError, match="I09_CONTRACT_MISMATCH"):
        m.authenticate_inputs(full=False)


def test_actual_frozen_contract_membership_and_no_leakage():
    data = m.authenticate_inputs(full=False)
    assert data["leakage"]["LEAKAGE_CHECK"] == "PASS"
    assert len(data["patches"]) == 2185
    assert data["config"]["batch_size"] == 16
    assert data["norm"]["TARGET_SCALE_M"] == m.SCALE
    assert list(m.design.ORDER) == [
        "B_proxy",
        "red",
        "green",
        "blue",
        "nir",
        "ndvi",
        "dem_valid_mask",
    ]


@pytest.mark.parametrize("key", ["input_mean", "input_std", "TARGET_SCALE_M"])
def test_normalization_cannot_be_refitted(key):
    norm = {"input_mean": m.MEAN.copy(), "input_std": m.STD.copy(), "TARGET_SCALE_M": m.SCALE}
    if isinstance(norm[key], list):
        norm[key][0] += 0.001
    else:
        norm[key] += 0.001
    with pytest.raises(m.TrainingBlockedError, match="NORMALIZATION"):
        m.check_normalization(norm)


def test_dataset_exact_extraction_normalization_no_augmentation(monkeypatch):
    data, arrays = fixture_data()
    arrays["valid"][0, 0] = False
    arrays["inputs"][6, 0, 0] = 0
    monkeypatch.setattr(m.corpus, "load_shard", lambda *a, **kw: arrays)
    dataset = m.PatchDataset(data, "TRAIN")
    x, y, valid = dataset[0]
    xx, yy, vv = dataset[0]
    assert x.shape == (7, 160, 160)
    assert y.shape == (1, 160, 160)
    assert np.all(x[:6] == 0)
    assert x[6, 0, 0] == 0
    assert np.all(x[6, 1:] == 1)
    assert np.all(y == 1)
    assert not valid[0, 0, 0]
    assert np.array_equal(x, xx)
    assert np.array_equal(y, yy)
    assert np.array_equal(valid, vv)
    assert (y * np.float32(m.SCALE))[0, 1, 1] == np.float32(m.SCALE)


def test_eval_lock_selection_hash_order_once(tmp_path, monkeypatch):
    data, arrays = fixture_data("PROXY_EVAL")
    monkeypatch.setattr(m.corpus, "load_shard", lambda *a, **kw: arrays)
    ds = m.PatchDataset(data, "PROXY_EVAL", tmp_path)
    with pytest.raises(m.TrainingBlockedError, match="EVAL_LOCKED"):
        ds[0]
    with pytest.raises(FileNotFoundError):
        ds.unlock()
    ckpt = tmp_path / "selected_checkpoint.pt"
    ckpt.write_bytes(b"selected synthetic checkpoint")
    m.write(
        tmp_path / "checkpoint_selection.json",
        {"selected_checkpoint": m.identity(ckpt), "preselection_eval_forwards": 0},
    )
    ds.unlock()
    assert ds.unlocked_hash == m.sha(ckpt)
    ds[0]
    with pytest.raises(m.TrainingBlockedError, match="REPEAT_OR_ORDER"):
        ds[0]
    with pytest.raises(m.TrainingBlockedError, match="EVAL_UNLOCK"):
        ds.unlock()


def test_tampered_checkpoint_never_unlocks(tmp_path):
    data, _ = fixture_data("PROXY_EVAL")
    ckpt = tmp_path / "selected_checkpoint.pt"
    ckpt.write_bytes(b"first")
    m.write(
        tmp_path / "checkpoint_selection.json",
        {"selected_checkpoint": m.identity(ckpt), "preselection_eval_forwards": 0},
    )
    ckpt.write_bytes(b"tampered")
    with pytest.raises(m.corpus.CorpusBlockedError, match="HASH"):
        m.PatchDataset(data, "PROXY_EVAL", tmp_path).unlock()


def test_epoch_shuffle_seed_hash_no_drop_last():
    ds = SimpleNamespace(patches=[{"id": str(i)} for i in range(1201)])

    class Dataset:
        patches = ds.patches

        def __len__(self):
            return 1201

    dataset = Dataset()
    order = m.train_order(dataset, 0)
    assert order == m.train_order(dataset, 0)
    assert order != m.train_order(dataset, 1)
    assert sorted(order) == list(range(1201))
    assert m.order_hash(dataset, order) == m.order_hash(dataset, m.train_order(dataset, 0))
    assert len([order[i : i + 16] for i in range(0, 1201, 16)]) == 76
    assert len(order[1200:]) == 1
    with pytest.raises(m.TrainingBlockedError, match="MAX_EPOCHS"):
        m.train_order(dataset, 30)


def test_batch16_and_core_loss_excludes_halo_invalid():
    pred = torch.ones((1, 1, 160, 160), requires_grad=True)
    target = torch.zeros_like(pred)
    valid = torch.ones_like(pred, dtype=torch.bool)
    target[..., :16, :] = 1000
    target[..., 20, 20] = 1000
    valid[..., 20, 20] = False
    loss = m.core_loss(pred, target, valid)
    assert float(loss.detach()) == 1
    loss.backward()
    assert pred.grad[..., :16, :].count_nonzero() == 0
    assert pred.grad[..., 20, 20] == 0
    with pytest.raises(m.TrainingBlockedError, match="FROZEN_BATCH"):
        list(m.batches([], [], size=8))


def test_real_architecture_from_scratch_reproducible():
    torch.set_num_threads(1)
    torch.manual_seed(42)
    first = m.new_model()
    h = m.parameter_hash(first)
    assert first.encoder.conv1.in_channels == 7
    assert first.segmentation_head[0].out_channels == 1
    assert m.ARCHITECTURE["encoder_weights"] is None
    first.eval()
    with torch.no_grad():
        assert first(torch.zeros((1, 7, 160, 160))).shape == (1, 1, 160, 160)
    del first
    torch.manual_seed(42)
    assert m.parameter_hash(m.new_model()) == h


def test_synthetic_optimizer_step_and_post_eval_block(tmp_path):
    out = tmp_path / "run01"
    out.mkdir()
    model = torch.nn.Conv2d(7, 1, 1)
    opt = torch.optim.Adam(
        model.parameters(), lr=1e-4, betas=(0.9, 0.999), eps=1e-8, weight_decay=0
    )
    assert opt.defaults["lr"] == 1e-4
    assert opt.defaults["betas"] == (0.9, 0.999)
    assert opt.defaults["weight_decay"] == 0
    assert opt.defaults["eps"] == 1e-8
    guard = m.StepGuard(out, opt, torch)
    before = m.parameter_hash(model)
    prediction = model(torch.ones((1, 7, 160, 160)))
    loss = m.core_loss(
        prediction, torch.zeros_like(prediction), torch.ones_like(prediction, dtype=torch.bool)
    )
    loss.backward()
    assert m.finite_tensors(p.grad for p in model.parameters())
    guard.step()
    assert m.parameter_hash(model) != before
    assert guard.steps == 1
    m.write(out / "eval_started.json", {})
    with pytest.raises(m.TrainingBlockedError, match="ALREADY_EVALUATED"):
        guard.step()


def test_dev_equal_block_not_pixel_mean():
    assert m.macro_mae({"a": [10, 10], "b": [900, 100]}) == 5


def test_eval_cannot_supply_checkpoint_selection():
    with pytest.raises(m.TrainingBlockedError, match="NON_DEV_SELECTION"):
        m.evaluate_dev(None, SimpleNamespace(split="PROXY_EVAL"))


def test_strict_earliest_tie_patience5_max30():
    selection = m.Selection()
    assert selection.update(1, 1)
    assert not selection.update(2, 1)
    assert selection.epoch == 1
    for epoch in range(3, 6):
        selection.update(epoch, 2)
        assert not selection.stop
    selection.update(6, 2)
    assert selection.stop
    assert selection.update(7, 0.5)
    assert not selection.stop
    with pytest.raises(m.TrainingBlockedError, match="DEV_METRIC"):
        selection.update(31, 0.1)


def test_selected_state_blocks_steps(tmp_path):
    out = tmp_path / "run01"
    out.mkdir()
    model = torch.nn.Linear(1, 1)
    guard = m.StepGuard(out, torch.optim.Adam(model.parameters()), torch)
    m.write(out / "checkpoint_selection.json", {})
    with pytest.raises(m.TrainingBlockedError, match="SELECTED_TRAINING"):
        guard.step()


def test_metadata_complete_schema_and_provenance(tmp_path):
    data = m.authenticate_inputs(full=False)
    m.write(
        tmp_path / "training_contract.json",
        {
            "executed_script": {"sha256": "a" * 64},
            "training_commit_semantics": "repository baseline; uncommitted script authenticated",
        },
    )
    m.write(tmp_path / "environment.json", {"torch": str(torch.__version__)})
    md = m.metadata(data, tmp_path, 2, 152, 0.3)
    base = {k: md[k] for k in m.design.metadata_schema()["required"]}
    assert m.validate_i08_metadata(base)
    assert md["training_baseline_commit"] == m.BASELINE
    assert md["training_script_hash"] == "a" * 64
    assert m.corpus.MASK_LIMITATION in md["known_limitations"]
    assert md["TRAINED_CHECKPOINT"] == "EXPERIMENTAL_PROXY_ONLY"
    for key, value in [
        ("TARGET_SCALE_M", 0),
        ("channel_order", []),
        ("training_script_hash", "bad"),
        ("selected_epoch", 3),
        ("optimizer_state", ""),
        ("seed", 1),
    ]:
        bad = copy.deepcopy(base)
        bad[key] = value
        with pytest.raises(m.TrainingBlockedError):
            m.validate_i08_metadata(bad)


def test_checkpoint_exclusive_hash_and_production_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUTPUT", tmp_path)
    folder = tmp_path / "run01/checkpoints"
    folder.mkdir(parents=True)
    path = folder / "epoch01.pt"
    record = m.save_checkpoint(
        path, {"model_state_dict": {"a": torch.ones(1)}, "optimizer_state_dict": {}, "metadata": {}}
    )
    assert record["sha256"] == m.sha(path)
    with pytest.raises(FileExistsError):
        m.save_checkpoint(path, {})
    with pytest.raises(m.TrainingBlockedError, match="NON_DIAGNOSTIC"):
        m.save_checkpoint(tmp_path / "models/deepdem_model.ckpt", {})
    with pytest.raises(FileExistsError):
        m.write(path, {})


def test_bootstrap_paired20_seed42_reproducible():
    blocks = paired_blocks()
    result = m.bootstrap(blocks)
    assert result == m.bootstrap(blocks)
    assert result["unit"] == "MACROBLOCK"
    assert result["n"] == 20
    assert result["replicates"] == 10000
    assert result["seed"] == 42
    assert result["MAE_difference_CI95"] == pytest.approx([-0.2, -0.2])
    with pytest.raises(m.TrainingBlockedError, match="BLOCK_COUNT"):
        m.bootstrap(blocks[:19])


@pytest.mark.parametrize(
    ("improved", "candidate", "upper", "status"),
    [
        (20, 0.95, 0, "PASS"),
        (20, 0.9500001, 0, "FAIL"),
        (14, 0.8, 0, "PASS"),
        (13, 0.8, 0, "FAIL"),
        (20, 0.8, 1e-12, "FAIL"),
        (20, 1.0, 0, "FAIL"),
    ],
)
def test_accuracy_exact_thresholds(improved, candidate, upper, status):
    result = m.accuracy_gate(
        paired_blocks(improved, candidate), {"MAE_difference_CI95": [-1, upper]}
    )
    assert result["status"] == status


@pytest.mark.parametrize(
    ("b0", "m1", "status"),
    [(1, 1.02, "PASS"), (1, 1.020001, "FAIL"), (0, 0, "PASS"), (0, 0.001, "FAIL")],
)
def test_structure_2percent_zero_baseline(b0, m1, status):
    blocks = [
        {key: {"n": 10, "B0": {"MAE": b0}, "M1": {"MAE": m1}} for key in m.PRIMARY}
        for _ in range(20)
    ]
    assert m.structural_gate(blocks)["status"] == status


def test_unavailable_endpoint_prevents_pass_and_zero_relative_semantics():
    assert m.structural_gate([{} for _ in range(20)])["status"] == "NOT_ASSESSABLE"
    assert m.relative_improvement(0, 0) == 0
    assert m.relative_improvement(0, 1) is None
    blocks = paired_blocks(candidate=0, baseline=0)
    assert m.accuracy_gate(blocks, {"MAE_difference_CI95": [0, 0]})["status"] == "FAIL"


def test_metrics_exact_nmad_nonfinite_and_residual_no_clipping():
    x = np.array([-2.0, 0, 2, 60])
    s = m.error_stats(x)
    assert s["NMAD"] == 1.4826 * 2
    assert s["bias"] == 15
    assert s["n"] == 4
    assert m.residual_stats(x)["abs_gt_50_count"] == 1
    with pytest.raises(m.TrainingBlockedError, match="NONFINITE"):
        m.error_stats([np.nan])


def test_core_hydrology_and_coarse_phase():
    z = np.full((160, 160), 3.0)
    p = {"local_support": [0, 0, 160, 160], "local_core": [16, 16, 144, 144]}
    hydro = m.hydrology_core(z)
    assert hydro["n"] == 128 * 128
    assert hydro["strict_pits"] == 0
    assert hydro["flat_le_q"] == 128 * 128
    assert np.all(m.coarse_error(z, p, np.full((60, 60), 3.0)) == 0)
    z[50, 50] = 2
    assert m.hydrology_core(z)["robust_pits_gt_2q"] == 1


def test_structural_existing_operators_and_unique_core_analysis(monkeypatch):
    data, arrays = fixture_data()
    grid = {
        "shape": [160, 160],
        "crs": "EPSG:3857",
        "transform": [30, 0, -5500000, 0, -30, -3100000],
    }
    data["shards"][0]["grid"] = grid
    arrays["coarse"] = np.full((60, 60), float(arrays["target"][0, 0]))
    monkeypatch.setattr(m.corpus, "load_shard", lambda *a, **kw: arrays)
    ds = m.PatchDataset(data, "TRAIN")
    result = m.analyze_predictions(ds, np.zeros((1, 160, 160), np.float32), structural=True)
    assert result["blocks"][0]["B0"]["n"] == 128 * 128
    assert result["structural"][0]["roughness"]["n"] == 128 * 128
    assert result["hydrology"][0]["M1"]["n"] == 128 * 128


def test_cross_run_eval_marker_prohibits_retraining(tmp_path):
    (tmp_path / "run01").mkdir()
    m.assert_no_eval(tmp_path)
    m.write(tmp_path / "run01/eval_started.json", {})
    (tmp_path / "run02").mkdir()
    with pytest.raises(m.TrainingBlockedError, match="ALREADY_EVALUATED"):
        m.assert_no_eval(tmp_path)


def test_checkpoint_selection_is_not_modified_by_eval_metrics():
    selector = m.Selection()
    selector.update(1, 0.2)
    before = vars(selector).copy()
    m.accuracy_gate(paired_blocks(), {"MAE_difference_CI95": [-0.2, -0.1]})
    assert vars(selector) == before
    assert "PROXY_EVAL" not in m.evaluate_dev.__code__.co_consts


def test_nested_identity_authentication_and_tamper(tmp_path):
    f = tmp_path / "file"
    f.write_bytes(b"immutable")
    nested = {"x": [{"artifact": m.identity(f)}]}
    assert len(m.verify_records(nested)) == 1
    f.write_bytes(b"changed")
    with pytest.raises(m.corpus.CorpusBlockedError, match="HASH"):
        m.verify_records(nested)
