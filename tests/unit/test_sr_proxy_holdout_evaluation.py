"""I15 synthetic controls. No real holdout decode or model forward in this suite."""

import copy
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
e = importlib.import_module("evaluate_sr_proxy_holdout")


def synthetic_blocks():
    return [
        {
            "block_id": str(i),
            "source_group": e.GROUPS[i // 10],
            "B0": {"MAE": 10.0, "RMSE": 12.0, "n_valid": (i + 1) * 100},
            "M1": {"MAE": 9.0, "RMSE": 11.0, "n_valid": (i + 1) * 100},
            "M2": {"MAE": 8.0, "RMSE": 10.0, "n_valid": (i + 1) * 100},
            "structural": {m: {"B0": 1.0, "M1": 0.99, "M2": 0.98} for m in e.m1.PRIMARY},
        }
        for i in range(20)
    ]


def good_boot():
    return {"M2_MINUS_B0": {"CI95_HIGH": -1.0}}


def test_current_head_and_origin_authenticated():
    assert e.authenticate_head()["HEAD"] == e.BASELINE


@pytest.mark.parametrize("ref", ["HEAD", "origin/" + e.m2.BRANCH, "main"])
def test_head_mismatch_blocks(ref, monkeypatch):
    original = e.m1.design.git
    monkeypatch.setattr(
        e.m1.design, "git", lambda *a: "bad" if a == ("rev-parse", ref) else original(*a)
    )
    with pytest.raises(ValueError, match="BLOCK"):
        e.authenticate_head()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("HOLDOUT_CANDIDATE_COUNT", 2),
        ("selected_epoch", 30),
        ("selected_epoch", 50),
        ("global_step", 2280),
        ("DEV_selection_score", 0.4),
        ("target_scale_m", 1.0),
        ("normalization_sha256", "bad"),
        ("architecture", {}),
    ],
)
def test_final_candidate_identity(key, value):
    final = e.read(e.FINAL_RUN / "m2_final_dev_selected_checkpoint_manifest.json")
    decision = e.read(e.FINAL_RUN / "decision.json")
    final[key] = value
    with pytest.raises(ValueError, match="BLOCK"):
        e.validate_final(final, decision)


def test_final_identity_pass():
    e.validate_final(
        e.read(e.FINAL_RUN / "m2_final_dev_selected_checkpoint_manifest.json"),
        e.read(e.FINAL_RUN / "decision.json"),
    )


@pytest.mark.parametrize("name", ["M1", "M2"])
def test_checkpoint_sha_blocks_before_deserialization(name, monkeypatch):
    monkeypatch.setattr(
        e, "sha", lambda p: "bad" if Path(p) == getattr(e, name + "_PATH") else e.m2.M1_SHA
    )
    monkeypatch.setattr(
        torch, "load", lambda *a, **k: pytest.fail("checkpoint decode after bad SHA")
    )
    with pytest.raises(ValueError, match="SHA"):
        e.load_models({})


@pytest.mark.parametrize("name", ["membership", "patches", "holdout_manifest"])
def test_holdout_hash_mismatch_blocks_before_array_decode(name, monkeypatch):
    original = e.m2.sha
    target = e.m2.CONTRACTS[name][0]
    monkeypatch.setattr(e.m2, "sha", lambda p: "bad" if Path(p) == target else original(p))
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("array decoded"))
    with pytest.raises(ValueError, match="CONTRACT_HASH"):
        e.m2.authenticate_contracts()


def real_metadata():
    return (
        e.read(e.m2.CONTRACTS["membership"][0])["blocks"],
        e.read(e.m2.CONTRACTS["shards"][0])["shards"],
        e.read(e.m2.CONTRACTS["patches"][0])["patches"],
    )


def test_frozen_counts_metadata_only():
    blocks, shards, patches = real_metadata()
    e.validate_inventory(blocks, shards, patches)
    assert len(blocks) == len(shards) == 20
    assert len(patches) == 850
    assert [sum(b["source_group"] == g for b in blocks) for g in e.GROUPS] == [10, 10]


@pytest.mark.parametrize("change", ["blocks", "shards", "patches", "group", "overlap", "halo"])
def test_inventory_mismatches(change):
    blocks, shards, patches = real_metadata()
    if change == "blocks":
        blocks.pop()
    elif change == "shards":
        shards.pop()
    elif change == "patches":
        patches.pop()
    elif change == "group":
        blocks[0]["source_group"] = e.GROUPS[1]
    elif change == "overlap":
        patches[1] = dict(patches[0], id="different")
    else:
        patches[0]["core_bounds"][0] += 1
    with pytest.raises(ValueError, match="BLOCK"):
        e.validate_inventory(blocks, shards, patches)


def test_all_gates_pass_accept():
    d = e.gate_decision(synthetic_blocks(), good_boot())
    assert set(d["gates"]) == set(e.GATES)
    assert all(d["gates"].values())
    assert d["M2_PROXY_DECISION"] == "ACCEPT_PROXY"


@pytest.mark.parametrize("gate", e.GATES)
def test_each_gate_fails_in_isolation(gate):
    blocks, boot = synthetic_blocks(), good_boot()
    if gate == e.GATES[0]:
        # MAE tie while median and 19/20 wins still pass.
        for b in blocks[:19]:
            b["M2"]["MAE"] = 9.0
        blocks[-1]["M2"]["MAE"] = 29.0
    elif gate == e.GATES[1]:
        for b in blocks:
            b["M2"]["RMSE"] = 12.0
    elif gate == e.GATES[2]:
        for b in blocks:
            b["M2"]["MAE"] = 9.6
    elif gate == e.GATES[3]:
        for b in blocks[13:]:
            b["M2"]["MAE"] = 10.0
    elif gate == e.GATES[4]:
        boot["M2_MINUS_B0"]["CI95_HIGH"] = np.nextafter(0.0, 1.0)
    elif gate == e.GATES[5]:
        for b in blocks:
            b["structural"]["slope"]["M2"] = 1.021
    else:
        blocks[-1]["B0"]["MAE"] = 0.0
        blocks[-1]["M2"]["MAE"] = np.nextafter(0.0, 1.0)
    d = e.gate_decision(blocks, boot)
    assert [k for k, v in d["gates"].items() if not v] == [gate]
    assert d["M2_PROXY_DECISION"] == "REJECT_PROXY"


@pytest.mark.parametrize(("wins", "passed"), [(13, False), (14, True)])
def test_fourteen_wins_threshold(wins, passed):
    blocks = synthetic_blocks()
    for b in blocks[wins:]:
        b["M2"]["MAE"] = b["B0"]["MAE"]
    d = e.gate_decision(blocks, good_boot())
    assert d["M2_IMPROVED_BLOCK_COUNT"] == wins
    assert d["gates"][e.GATES[3]] == passed


@pytest.mark.parametrize(("mae", "passed"), [(9.5, True), (9.50001, False)])
def test_median_five_percent_boundary(mae, passed):
    blocks = synthetic_blocks()
    for b in blocks:
        b["M2"]["MAE"] = mae
    assert e.gate_decision(blocks, good_boot())["gates"][e.GATES[2]] == passed


@pytest.mark.parametrize(("upper", "passed"), [(0.0, True), (1e-30, False), (-1.0, True)])
def test_ci_upper_exact_boundary(upper, passed):
    boot = good_boot()
    boot["M2_MINUS_B0"]["CI95_HIGH"] = upper
    assert e.gate_decision(synthetic_blocks(), boot)["gates"][e.GATES[4]] == passed


def test_bootstrap_independent_reference_and_strata():
    blocks = synthetic_blocks()
    for i, b in enumerate(blocks):
        b["M2"]["MAE"] = i * 0.07 + 7
        b["B0"]["MAE"] = i * 0.11 + 8
    actual = e.bootstrap(blocks)
    rng = np.random.Generator(np.random.PCG64(42))
    a = rng.integers(0, 10, (10000, 10))
    r = rng.integers(10, 20, (10000, 10))
    indices = e.stratified_indices(blocks)
    np.testing.assert_array_equal(indices, np.column_stack([a, r]))
    assert indices.shape == (10000, 20)
    assert np.all(indices[:, :10] < 10)
    assert np.all(indices[:, 10:] >= 10)
    assert any(len(set(row)) < 10 for row in a)  # with replacement
    for other in ("B0", "M1"):
        simple = []
        for ai, ri in zip(a, r, strict=True):
            pairs = [blocks[int(j)]["M2"]["MAE"] - blocks[int(j)][other]["MAE"] for j in [*ai, *ri]]
            simple.append(np.mean(pairs))
        expected = np.percentile(simple, [2.5, 97.5])
        np.testing.assert_allclose(
            [actual["M2_MINUS_" + other]["CI95_LOW"], actual["M2_MINUS_" + other]["CI95_HIGH"]],
            expected,
            rtol=0,
            atol=1e-14,
        )
    assert actual == e.bootstrap(blocks)
    assert actual["replicates"] == 10000
    assert actual["seed"] == 42
    assert actual["bit_generator"] == "PCG64"
    assert actual["CI"] == "percentile"


def test_macro_unequal_pixel_counts_and_rmse():
    blocks = synthetic_blocks()
    blocks[0]["M2"].update(MAE=100.0, RMSE=120.0, n_valid=1)
    macro = e.macro_metrics(blocks)
    assert macro["M2"]["MAE"] == (100 + 19 * 8) / 20
    assert macro["M2"]["RMSE"] == (120 + 19 * 10) / 20
    pooled = sum(b["M2"]["MAE"] * b["M2"]["n_valid"] for b in blocks) / sum(
        b["M2"]["n_valid"] for b in blocks
    )
    assert macro["M2"]["MAE"] != pooled
    assert macro["M2"]["RMSE"] != np.sqrt(np.mean([b["M2"]["RMSE"] ** 2 for b in blocks]))


@pytest.mark.parametrize("name", ["B0", "M1", "M2"])
def test_composition_target_scale_no_rescaling(name):
    base, truth = np.full((160, 160), 100.0), np.full((160, 160), 104.0)
    pred = np.full((160, 160), 2.0)
    surface = base if name == "B0" else e.compose(base, pred)
    expected = -4.0 if name == "B0" else 2 * e.m1.SCALE - 4
    valid = np.ones((160, 160), bool)
    stats = e.sums_metrics(e.metric_sums(surface - truth, valid))
    assert stats["MAE"] == pytest.approx(abs(expected))
    assert stats["RMSE"] == pytest.approx(abs(expected))
    assert stats["n_valid"] == 128 * 128


def test_unique_core_and_validity_only():
    err = np.full((160, 160), 1e6)
    err[e.m1.CORE] = 2
    mask = np.ones((160, 160), bool)
    mask[16, 16] = False
    err[16, 16] = 1e10
    result = e.sums_metrics(e.metric_sums(err, mask))
    assert result == {"MAE": 2.0, "RMSE": 2.0, "n_valid": 128 * 128 - 1}


@pytest.mark.parametrize(("candidate", "passed"), [(0.0, True), (1e-30, False)])
def test_baseline_zero_exact_and_median(candidate, passed):
    blocks = synthetic_blocks()
    blocks[0]["B0"]["MAE"] = 0
    blocks[0]["M2"]["MAE"] = candidate
    assert e.relative_values(blocks, "M2")[0] == 0
    assert e.gate_decision(blocks, good_boot())["gates"][e.GATES[6]] == passed


@pytest.mark.parametrize("metric", e.m1.PRIMARY)
@pytest.mark.parametrize(("candidate", "passed"), [(1.02, True), (1.0200001, False)])
def test_every_structural_endpoint_two_percent(metric, candidate, passed):
    blocks = synthetic_blocks()
    for b in blocks:
        b["structural"][metric]["M2"] = candidate
    assert e.structural_summary(blocks)[metric]["gate_result"] == passed


def test_structural_zero_baseline_exact():
    blocks = synthetic_blocks()
    for b in blocks:
        b["structural"]["slope"].update(B0=0, M2=1e-30)
    assert not e.structural_summary(blocks)["slope"]["gate_result"]


def test_same_input_eval_no_grad_no_batchnorm_update():
    seen = []

    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.bn = torch.nn.BatchNorm2d(7)

        def forward(self, x):
            assert not self.training
            assert not torch.is_grad_enabled()
            assert x.device.type == "cpu"
            seen.append(x.clone())
            return self.bn(x)[:, :1]

    models = {name: Model().eval() for name in ("M1", "M2")}
    before = {name: copy.deepcopy(model.state_dict()) for name, model in models.items()}
    predictions, digests = e.forward_pair(models, np.ones((7, 160, 160), np.float32))
    assert digests["M1"] == digests["M2"]
    assert predictions["M1"].shape == (160, 160)
    assert torch.equal(seen[0], seen[1])
    for name, model in models.items():
        assert all(torch.equal(v, before[name][k]) for k, v in model.state_dict().items())
        assert all(p.grad is None for p in model.parameters())


def test_train_mode_forward_blocked():
    model = torch.nn.Conv2d(7, 1, 1)
    with pytest.raises(ValueError, match="EVAL_MODE"):
        e.forward_pair(dict.fromkeys(("M1", "M2"), model), np.ones((7, 160, 160), np.float32))


def test_m1_and_geographies_cannot_change_acceptance():
    blocks = synthetic_blocks()
    expected = e.gate_decision(blocks, good_boot())
    for b in blocks:
        b["M1"] = {"MAE": 0.0, "RMSE": 0.0}
        b["source_group"] = "renamed"
    actual = e.gate_decision(blocks, good_boot())
    assert expected["gates"] == actual["gates"]
    assert e.config()["M1_role"] == "SECONDARY_ONLY"
    assert e.config()["source_group_role"] == "DESCRIPTIVE_ONLY"


def test_no_reference_old_eval_training_or_production_route():
    config = e.config()
    assert config["OPTIMIZER_STEPS"] == config["OLD_EVAL_V2_NEW_FORWARDS"] == 0
    assert config["REFERENCE_VALUES_BLINDED"]
    assert not config["REFERENCE_USED_FOR_PROXY_HOLDOUT_EVALUATION"]
    assert not config["PRODUCTION_CHANGE"]
    assert not config["FATHOM_SCALE_REAPPLIED"]
    assert config["TARGET_SCALE_M"] == 3.276184347757525
    assert config["channel_order"] == [
        "B_proxy",
        "red",
        "green",
        "blue",
        "nir",
        "ndvi",
        "dem_valid_mask",
    ]


@pytest.mark.parametrize(
    "name",
    [
        "scientific_attempt.json",
        "consumption_receipt.json",
        "decision.json",
        "failure_receipt.json",
        "final_seal.json",
    ],
)
@pytest.mark.parametrize("where", ["out", "storage"])
def test_no_second_execution_after_any_marker(tmp_path, name, where):
    out, storage = tmp_path / "out", tmp_path / "storage"
    out.mkdir()
    storage.mkdir()
    (out if where == "out" else storage).joinpath(name).write_text("{}")
    with pytest.raises(ValueError, match="SECOND_SCIENTIFIC_EXECUTION"):
        e.assert_unused(out, storage)


def test_exclusive_receipt_never_overwrites(tmp_path):
    path = tmp_path / "receipt.json"
    e.write(path, {"a": 1})
    with pytest.raises(FileExistsError):
        e.write(path, {"a": 2})
    assert e.read(path) == {"a": 1}


def test_preflight_has_no_holdout_array_decode_or_forward(tmp_path, monkeypatch):
    out, storage, report = tmp_path / "out", tmp_path / "storage", tmp_path / "report.md"
    monkeypatch.setattr(e, "OUT", out)
    monkeypatch.setattr(e, "STORAGE", storage)
    monkeypatch.setattr(e, "REPORT", report)
    monkeypatch.setattr(e, "authenticate", lambda: {"extension": {}})
    monkeypatch.setattr(e, "load_models", lambda _: {})
    monkeypatch.setattr(e.m2, "environment", lambda _: {})
    monkeypatch.setattr(e, "run_checks", lambda: pytest.fail("tests/forwards inside preflight"))
    monkeypatch.setattr(e, "VALIDATION", tmp_path / "validation.json")
    e.write(e.VALIDATION, {"status": "PASS", "code_and_tests": []})
    monkeypatch.setattr(e, "preservation_paths", lambda _: [])
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("array decoded"))
    monkeypatch.setattr(e, "forward_pair", lambda *a: pytest.fail("forward"))
    receipt = e.preflight()
    assert receipt["READY_FOR_ONE_SHOT"]
    assert receipt["TARGET_ARRAY_DECODES"] == receipt["MODEL_FORWARDS"] == 0


def test_failure_after_open_preserved_and_rerun_blocked(tmp_path, monkeypatch):
    out, storage = tmp_path / "out", tmp_path / "storage"
    out.mkdir()
    storage.mkdir()
    original_guard = e.assert_unused
    monkeypatch.setattr(e, "OUT", out)
    monkeypatch.setattr(e, "STORAGE", storage)
    monkeypatch.setattr(e, "assert_unused", lambda: original_guard(out, storage))
    e.write(out / "evaluation_config.json", e.config())
    e.write(out / "preservation_before.json", [])
    e.write(
        out / "preflight_receipt.json",
        {
            "READY_FOR_ONE_SHOT": True,
            "EVALUATION_CONFIG_SHA256": e.sha(out / "evaluation_config.json"),
        },
    )
    monkeypatch.setattr(e, "authenticate", lambda: {"extension": {}})
    monkeypatch.setattr(e, "load_models", lambda _: {})

    def fail(context, models, counters):
        assert (out / "scientific_attempt.json").exists()
        assert (storage / "scientific_attempt.json").exists()
        (storage / "partial.bin").write_bytes(b"preserve")
        counters["M1_NEW_HOLDOUT_FORWARDS"] += 1
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(e, "evaluate", fail)
    with pytest.raises(RuntimeError, match="interruption"):
        e.execute_once()
    failure = e.read(out / "failure_receipt.json")
    assert failure["I15_STATUS"] == "TECHNICAL_FAILURE_AFTER_HOLDOUT_OPEN"
    assert failure["M1_NEW_HOLDOUT_FORWARDS"] == 1
    assert (storage / "partial.bin").read_bytes() == b"preserve"
    with pytest.raises(ValueError, match="SECOND_SCIENTIFIC_EXECUTION"):
        e.execute_once()


def test_verify_read_only_without_models_or_targets(tmp_path, monkeypatch):
    out, storage = tmp_path / "out", tmp_path / "storage"
    out.mkdir()
    storage.mkdir()
    monkeypatch.setattr(e, "OUT", out)
    monkeypatch.setattr(e, "STORAGE", storage)
    monkeypatch.setattr(e, "authenticate_head", lambda: {})
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("array decode in verify"))
    monkeypatch.setattr(torch, "load", lambda *a, **k: pytest.fail("checkpoint load in verify"))
    monkeypatch.setattr(e, "forward_pair", lambda *a, **k: pytest.fail("forward in verify"))
    e.write(out / "evaluation_config.json", e.config())
    e.write(out / "preservation_before.json", [])
    decision = {
        "I15_STATUS": "PASS",
        "gates": dict.fromkeys(e.GATES, True),
        "ALL_FROZEN_GATES_PASS": True,
        "M2_PROXY_DECISION": "ACCEPT_PROXY",
        "NEW_HOLDOUT_STATUS": "CONSUMED_BY_I15",
        **e.INTEGRITY,
        "M1_NEW_HOLDOUT_FORWARDS": 850,
        "M2_NEW_HOLDOUT_FORWARDS": 850,
    }
    e.write(out / "decision.json", decision)
    receipt = {
        "EVALUATION_CONFIG_SHA256": e.sha(out / "evaluation_config.json"),
        "I15_SCIENTIFIC_ATTEMPT": 1,
    }
    consumed = {"NEW_HOLDOUT_STATUS": "CONSUMED_BY_I15"}
    for root in (out, storage):
        e.write(root / "scientific_attempt.json", receipt)
        e.write(root / "consumption_receipt.json", consumed)
    e.write(
        out / "final_seal.json",
        {
            "files": e.snapshot([*out.iterdir(), *storage.iterdir()]),
            "preservation": e.identity(out / "preservation_before.json"),
        },
    )
    before = e.snapshot([*out.iterdir(), *storage.iterdir()])
    assert e.verify()["VERIFY_STATUS"] == "PASS"
    assert before == e.snapshot([*out.iterdir(), *storage.iterdir()])
    decision["M2_PROXY_DECISION"] = "REJECT_PROXY"
    (out / "decision.json").write_text(json.dumps(decision))
    with pytest.raises(ValueError, match="PRESERVATION"):
        e.verify()


def test_synthetic_shard_full_path_persists_predictions_and_identity(tmp_path, monkeypatch):
    storage = tmp_path / "predictions"
    storage.mkdir()
    monkeypatch.setattr(e, "STORAGE", storage)
    monkeypatch.setattr(torch.optim, "Adam", lambda *a, **k: pytest.fail("optimizer created"))
    files = {}
    rr, cc = np.indices((160, 160))
    base = (100 + 0.1 * rr + 0.2 * cc).astype(np.float32)
    for channel in [*e.CHANNELS, "T_native", "R_target_m", "proxy_valid"]:
        array = np.ones((160, 160), np.float32)
        if channel == "B_proxy":
            array = base
        elif channel == "T_native":
            array = base + 2
        elif channel == "R_target_m":
            array *= 2
        elif channel == "proxy_valid":
            array = array.astype(bool)
            array[16, 16] = False
        path = tmp_path / (channel + ".npy")
        np.save(path, array)
        files[channel] = {**e.identity(path), "shape": list(array.shape), "dtype": array.dtype.str}
    grid_path = tmp_path / "grid.json"
    e.write(grid_path, {"transform": [30, 0, 0, 0, -30, 4800], "CRS": "EPSG:3857"})
    block = {
        "qualified_id": "SYNTHETIC",
        "source_group": e.GROUPS[0],
        "pixel_bounds": [0, 0, 160, 160],
    }
    patch = {
        "block": "SYNTHETIC",
        "id": "synthetic:0",
        "support_bounds": [0, 0, 160, 160],
        "core_bounds": [16, 16, 144, 144],
    }
    context = {
        "blocks": [block],
        "patches": [patch],
        "shards": [{"qualified_id": "SYNTHETIC", "files": files, "grid": e.identity(grid_path)}],
        "norm": {"input_mean": e.m1.MEAN, "input_std": e.m1.STD, "TARGET_SCALE_M": e.m1.SCALE},
    }

    class Constant(torch.nn.Module):
        def forward(self, x):
            return torch.zeros_like(x[:, :1])

    models = {name: Constant().eval() for name in ("M1", "M2")}
    counters = {"M1_NEW_HOLDOUT_FORWARDS": 0, "M2_NEW_HOLDOUT_FORWARDS": 0}
    rows = e.evaluate(context, models, counters)
    assert len(rows) == 1
    assert rows[0]["n_valid"] == 128 * 128 - 1
    for name in e.MODELS:
        assert rows[0][name]["MAE"] == 2
        assert rows[0][name]["RMSE"] == pytest.approx(2, abs=1e-12)
    assert counters == {"M1_NEW_HOLDOUT_FORWARDS": 1, "M2_NEW_HOLDOUT_FORWARDS": 1}
    folder = next(p for p in storage.iterdir() if p.is_dir())
    audit = e.read(folder / "patch_audit.json")[0]
    assert audit["input_digests"]["M1"] == audit["input_digests"]["M2"]
    for name in ("M1", "M2"):
        assert np.load(folder / (name + "_pred_norm.npy")).shape == (1, 160, 160)
    e.m2.verify_preserved(e.read(folder / "block_receipt.json")["files"])


def test_synthetic_final_report_and_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(e, "OUT", tmp_path)
    monkeypatch.setattr(e, "REPORT", tmp_path / "report.md")
    blocks = synthetic_blocks()
    for b in blocks:
        b.update(
            n_valid=b["B0"]["n_valid"],
            baseline_zero_flag=False,
            relative_M2_vs_B0=0.2,
            M2_improved_vs_B0=True,
            M2_minus_M1_MAE=-1.0,
        )
    decision = e.build_decision(
        blocks, {"M1_NEW_HOLDOUT_FORWARDS": 850, "M2_NEW_HOLDOUT_FORWARDS": 850}
    )
    e.write(tmp_path / "scientific_attempt.json", {"I15_SCIENTIFIC_ATTEMPT": 1})
    e.write(tmp_path / "validation_before_open.json", {"status": "PASS"})
    e.write_tables(blocks, decision)
    e.report(blocks, decision)
    text = e.REPORT.read_text(encoding="utf-8")
    assert text.count("\n## ") == 28
    assert "ACCEPT_PROXY" in text
    assert all(gate in text for gate in e.GATES)
    assert len((tmp_path / "macroblock_results.csv").read_text().splitlines()) == 21
    assert decision["M1_secondary"]["historical_status"] == "REJECT_PROXY"
    assert decision["source_groups"][e.GROUPS[0]]["M2_WINS_VS_B0"] == 10
