"""I12 cleanup confinement and frozen loss/holdout design contracts."""

from __future__ import annotations

import ast
import copy
import importlib
import inspect
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
c = importlib.import_module("cleanup_sr_diagnostics")
m = importlib.import_module("design_sr_proxy_m2_loss")


def create(root, relative, content=b"test"):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_cleanup_authorized_roots_only_and_external_source_protected(tmp_path):
    root = tmp_path / "project"
    allowed = create(root, ".pytest_cache/a")
    assert c.safe_root(allowed, root)
    assert c.safe_root(create(root, "outputs/diagnostics/test/a.tmp"), root)
    for rel in (
        "models/checkpoint.pt",
        "src/data.tmp",
        "docs/report.md",
        ".git/object",
        ".venv/a",
        "scripts/__pycache__/a.pyc",
    ):
        p = create(root, rel)
        assert not c.safe_root(p, root)
        assert c.classify(p, root=root)[0] == "PRESERVE_ALWAYS"
    external = create(tmp_path, "external/source.tif")
    assert not c.safe_root(external, root)
    assert c.classify(external, root=root)[0] == "PRESERVE_ALWAYS"


def test_tracked_cache_and_duplicate_path_reference_override_safe(tmp_path):
    path = create(tmp_path, ".ruff_cache/entry")
    assert c.classify(path, tracked=True, root=tmp_path)[0] == "PRESERVE_ALWAYS"
    assert c.classify(path, referenced=True, root=tmp_path)[0] == "PRESERVE_ALWAYS"
    assert c.classify(path, active=True, root=tmp_path)[0] == "PRESERVE_ALWAYS"
    assert c.classify(path, root=tmp_path)[0] == "SAFE_TO_DELETE"


def test_safe_optional_unknown_and_i09_i11_protection(tmp_path):
    for rel, expected in (
        ("outputs/diagnostics/S02-I09-proxy-corpus/run05/shards/inputs.npy", "PRESERVE_ALWAYS"),
        (
            "outputs/diagnostics/S02-I09-proxy-corpus/run05/sentinel_shared_assets/a.tif",
            "PRESERVE_ALWAYS",
        ),
        (
            "outputs/diagnostics/S02-I10-first-proxy-training/run01/checkpoints/epoch30.pt",
            "PRESERVE_ALWAYS",
        ),
        (
            "outputs/diagnostics/S02-I10-first-proxy-training/run01/checkpoints/epoch05.pt",
            "OPTIONAL_LARGE_ARTIFACT",
        ),
        (
            "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run03/pairs_train.npy",
            "PRESERVE_ALWAYS",
        ),
        (
            "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run02/pred_dev_epoch01.npy",
            "PRESERVE_ALWAYS",
        ),
        (
            "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run02/features_train.npy",
            "OPTIONAL_LARGE_ARTIFACT",
        ),
        ("outputs/diagnostics/unknown/file.tmp", "UNKNOWN_PRESERVE"),
    ):
        path = create(tmp_path, rel)
        assert c.classify(path, root=tmp_path)[0] == expected


def test_dry_run_no_deletion_and_apply_requires_identical_plan(tmp_path, monkeypatch):
    path = create(tmp_path, ".ruff_cache/data")
    out = tmp_path / "outputs/diagnostics/S02-I12-cleanup"
    monkeypatch.setattr(
        c, "git", lambda *args, **kw: c.HEAD if args[:2] == ("rev-parse", "HEAD") else ""
    )
    monkeypatch.setattr(c, "metrics", lambda: {"test": True})
    monkeypatch.setattr(c, "tracked_paths", lambda: set())
    monkeypatch.setattr(
        c,
        "inventory",
        lambda: [
            {
                "path": str(path),
                "bytes": 4,
                "parent_experiment": "cache",
                "classification": "SAFE_TO_DELETE",
            }
        ],
    )
    c.dry_run(out)
    assert path.read_bytes() == b"test"
    assert c.read(out / "cleanup_plan.json")["DRY_RUN_DELETED_FILES"] == 0
    c.validate_plan(out)
    with pytest.raises(ValueError, match="PINNED_PLAN_HASH"):
        c.validate_plan(out, "0" * 64)
    with (out / "cleanup_plan.json").open("a") as stream:
        stream.write(" ")
    with pytest.raises(ValueError, match="FROZEN_PLAN_HASH"):
        c.validate_plan(out)


def test_changed_or_non_safe_candidate_never_deleted(tmp_path):
    p = create(tmp_path, ".pytest_cache/data")
    row = {
        "path": str(p),
        "bytes": p.stat().st_size,
        "mtime_ns": p.stat().st_mtime_ns,
        "sha256": c.sha(p),
        "classification": "SAFE_TO_DELETE",
    }
    assert c.validate_candidate(row, set(), tmp_path) == p
    with pytest.raises(ValueError, match="DELETE_SCOPE"):
        c.validate_candidate(row, {str(p.resolve()).casefold()}, tmp_path)
    with pytest.raises(ValueError, match="NON_SAFE_CLASS"):
        c.validate_candidate(row | {"classification": "OPTIONAL_LARGE_ARTIFACT"}, set(), tmp_path)
    p.write_bytes(b"changed")
    with pytest.raises(ValueError, match="CANDIDATE_CHANGED"):
        c.validate_candidate(row, set(), tmp_path)
    assert p.exists()


def test_critical_identity_mismatch_blocks_before_any_unlink(tmp_path, monkeypatch):
    p = create(tmp_path, ".pytest_cache/data")
    monkeypatch.setattr(c, "validate_plan", lambda *a: ({"candidates": [{"path": str(p)}]}, "hash"))

    def fail():
        raise ValueError("BLOCKED_IDENTITY_MISMATCH")

    monkeypatch.setattr(c, "critical_authenticate", fail)
    with pytest.raises(ValueError, match="IDENTITY_MISMATCH"):
        c.apply_safe(tmp_path)
    assert p.exists()


def test_cleanup_output_refuses_overwrite(tmp_path):
    path = tmp_path / "artifact.json"
    c.write(path, {"original": True})
    with pytest.raises(FileExistsError):
        c.write(path, {"replacement": True})


def test_threshold_exact_zero_and_adjacent_float64_boundary():
    values = np.array([0, 0.1, -0.1, np.nextafter(0.1, np.inf), -np.nextafter(0.1, np.inf)])
    np.testing.assert_array_equal(m.low_membership(values), [True, True, True, False, False])


@pytest.mark.parametrize(("n_low", "n_valid"), [(0, 10), (10, 10), (11, 10), (0, 0)])
def test_degenerate_domain_population_blocks(n_low, n_valid):
    with pytest.raises(ValueError, match="DEGENERATE_TRAIN_DOMAINS"):
        m.frozen_weights(n_low, n_valid)


def test_fixed_train_frequency_weights_mass_and_no_batch_refit():
    result = m.frozen_weights(20, 100)
    assert result["W_LOW"] == 2.5
    assert result["W_HIGH"] == 0.625
    assert result["float64_expected_mass_LOW"] == 0.5
    assert result["float64_expected_mass_HIGH"] == 0.5
    assert result["P_HIGH_TRAIN"] == 1 - result["P_LOW_TRAIN"]


def population_fixture():
    target = np.full((128, 256), 0.2, np.float32)
    target[64:, :128] = 0
    valid = np.ones(target.shape, bool)
    valid[70, 0] = False
    arrays = {"target": target, "valid": valid, "inputs": np.zeros((7, *target.shape), np.float32)}
    patches = [
        {"id": "p1", "block_id": "a", "split": "TRAIN", "local_core": [0, 0, 128, 128]},
        {"id": "p2", "block_id": "a", "split": "TRAIN", "local_core": [128, 0, 256, 128]},
        {"id": "dev", "block_id": "dev", "split": "DEV", "local_core": [0, 0, 128, 128]},
        {"id": "eval", "block_id": "eval", "split": "PROXY_EVAL", "local_core": [0, 0, 128, 128]},
    ]
    shards = [
        {"block_id": b, "split": s}
        for b, s in (("a", "TRAIN"), ("dev", "DEV"), ("eval", "PROXY_EVAL"))
    ]
    return patches, shards, arrays


def test_population_unique_valid_train_cores_only_no_dev_or_eval_load():
    patches, shards, arrays = population_fixture()
    accessed = []

    def loader(record):
        assert record["split"] == "TRAIN"
        accessed.append(record["block_id"])
        return arrays

    result = m.population(patches, shards, loader)
    assert accessed == ["a"]
    assert result["N_VALID_TRAIN"] == 32767
    assert result["N_LOW"] == 8191
    assert result["N_HIGH"] == 24576
    assert result["unique_patch_ids"] == 2
    assert result["overlap_pixels"] == 0


def test_population_rejects_duplicate_patch_or_core_support():
    patches, shards, arrays = population_fixture()
    with pytest.raises(ValueError, match="DUPLICATE_PATCH_ID"):
        m.population(patches + [patches[0]], shards, lambda r: arrays)
    overlap = {**patches[0], "id": "another"}
    with pytest.raises(ValueError, match="DUPLICATE_CORE_SUPPORT"):
        m.population(patches + [overlap], shards, lambda r: arrays)


@pytest.mark.parametrize("meters", [[0, 0.05, 0.1], [0.2, 0.5, -1], [0, 0.1, 0.2]])
def test_synthetic_weighted_l1_all_low_all_high_and_mixed(meters):
    import torch

    physical = torch.tensor(meters, dtype=torch.float64)
    target = (physical / m.m1.SCALE).float()
    pred = target + torch.tensor([1.0, 2, 3])
    valid = torch.ones(3, dtype=torch.bool)
    weights = torch.where(physical.abs() <= 0.1, 2.5, 0.625)
    expected = (weights * torch.tensor([1.0, 2, 3])).sum() / weights.sum()
    value = m.weighted_l1(pred, target, physical, valid, 2.5, 0.625)
    assert value.item() == pytest.approx(expected.item())


def test_synthetic_gradient_finite_invalid_nan_excluded_and_exact_meter_threshold():
    import torch

    meters = torch.tensor([0.0, 0.1, np.nextafter(0.1, np.inf), float("nan")], dtype=torch.float64)
    target = torch.zeros(4)
    pred = torch.tensor([1.0, 2, 4, float("nan")], requires_grad=True)
    valid = torch.tensor([True, True, True, False])
    loss = m.weighted_l1(pred, target, meters, valid, 2.5, 0.625)
    (gradient,) = torch.autograd.grad(loss, pred)
    assert torch.isfinite(gradient).all()
    assert gradient[3] == 0
    assert gradient[1] / gradient[2] == pytest.approx(4)
    with pytest.raises(ValueError, match="METERS_REQUIRE_FLOAT64"):
        m.weighted_l1(pred, target, meters.float(), valid, 2.5, 0.625)


def test_loss_core_excludes_halo_and_empty_validity_blocks():
    import torch

    pred = torch.full((1, 1, 160, 160), 999.0)
    pred[..., 16:144, 16:144] = 1
    target = torch.zeros_like(pred)
    meters = torch.zeros_like(pred, dtype=torch.float64)
    valid = torch.ones_like(pred, dtype=torch.bool)
    assert m.core_weighted_l1(pred, target, meters, valid, 2.5, 0.625).item() == 1
    with pytest.raises(ValueError, match="EMPTY_OR_NONBOOL_VALID"):
        m.weighted_l1(pred, target, meters, valid & False, 2.5, 0.625)


@pytest.fixture
def frozen_config():
    config = dict.fromkeys(m.UNALTERED)
    config.update(
        architecture="SMP_UNET_RESNET34_7_TO_1",
        init="FROM_SCRATCH",
        encoder_weights=None,
        optimizer="Adam",
        learning_rate=1e-4,
        adam_betas=[0.9, 0.999],
        adam_eps=1e-8,
        weight_decay=0,
        scheduler=None,
        max_epochs=30,
        early_stopping_patience=5,
        early_stopping_min_delta=0,
        seed=42,
        batch_size=16,
        augmentation=None,
        in_channels=7,
        out_channels=1,
    )
    return config


def test_architecture_optimizer_epochs_batch_frozen_and_input_not_mutated(frozen_config):
    original = copy.deepcopy(frozen_config)
    result = m.settings(frozen_config)
    assert result == original == frozen_config
    assert result["max_epochs"] == 30
    assert result["batch_size"] == 16
    for key, changed in (
        ("architecture", "other"),
        ("optimizer", "SGD"),
        ("max_epochs", 31),
        ("batch_size", 8),
        ("learning_rate", 0.01),
        ("seed", 43),
    ):
        with pytest.raises(ValueError, match="M1_SETTING_CHANGED"):
            m.settings({**frozen_config, key: changed})


def test_holdout_minimum20_exclusions_i06_consumption_bootstrap_gates(tmp_path, monkeypatch):
    evaluation = {
        "gates": {
            "relative_improvement": "B0=0 -> candidate=0, improvement=0",
            "proxy_accuracy": {"median_block_relative_MAE_improvement_min": 0.05},
            "proxy_structural": {"max_macro_MAE_regression_fraction": 0.02},
        }
    }
    path = tmp_path / "eval_contract.json"
    c.write(path, evaluation)
    ids = {"TRAIN": ["train"], "DEV": ["dev"], "PROXY_EVAL": [f"eval{i}" for i in range(20)]}
    split = {
        "membership": ids,
        "blocks": [
            {"id": i, "bounds": [0, 0, 1, 1], "geographic_bounds": [0, 0, 1, 1]}
            for group in ids.values()
            for i in group
        ],
        "I06_exclusions": {"buffer_m": 5000},
        "geometry": {"guard_band_pixels": 160},
    }
    data = {
        "split": split,
        "pointer": {
            "evaluation_contract": {"path": str(path)},
            "normalization": {"sha256": "a" * 64},
            "active_root": str(tmp_path),
            "split": {"sha256": "b" * 64},
        },
    }
    monkeypatch.setattr(m, "identity", lambda p: {"path": str(p), "sha256": "c" * 64, "bytes": 1})
    contract = m.holdout_contract(data)
    assert contract["minimum_blocks"] == contract["preferred_blocks"] == 20
    assert contract["membership"] is None
    assert contract["new_holdout_built"] is False
    assert contract["M2_INDEPENDENT_EVAL_REQUIREMENT"] == "NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED"
    assert contract["old_EVAL_status"] == "CONSUMED_BY_M1_ONE_SHOT_EVALUATION"
    assert contract["excluded_block_ids_by_split"] == ids
    assert len(contract["excluded_geometries"]) == 22
    assert contract["I06_exclusions_and_buffer"] == split["I06_exclusions"]
    assert contract["gates_unchanged_I08_I10"] == evaluation["gates"]
    assert contract["proxy_accuracy_M2_vs_B0"]["baseline_zero"].endswith("exactly; no epsilon")
    assert contract["proxy_accuracy_M2_vs_B0"]["relative_improvement_zero_baseline"] == 0
    assert contract["new_zero_or_low_gate"] is False
    bootstrap = contract["bootstrap"]
    assert bootstrap["replicates"] == 10000
    assert bootstrap["seed"] == 42
    assert bootstrap["paired"] is True
    assert bootstrap["percentiles"] == [2.5, 97.5]


def test_phase01_requires_finished_cleanup_and_i11_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "read", lambda p: {"CLEANUP_STATUS": "FAIL"})
    with pytest.raises(ValueError, match="PHASE00_NOT_COMPLETE"):
        m.authenticate_baseline()
    monkeypatch.setattr(m, "read", lambda p: {"CLEANUP_STATUS": "PASS"})
    monkeypatch.setattr(m.cleanup, "critical_authenticate", lambda: {})
    monkeypatch.setattr(
        m.cleanup, "git", lambda *args: c.HEAD if args[:2] == ("rev-parse", "HEAD") else ""
    )
    monkeypatch.setattr(m.m1, "authenticate_inputs", lambda **kwargs: {})
    monkeypatch.setattr(m, "sha", lambda p: "0" * 64)
    with pytest.raises(ValueError, match="I11_DECISION_HASH"):
        m.authenticate_baseline()


def test_no_optimizer_model_forward_or_eval_predictions_in_weight_design():
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    assert not any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr in {"step", "save", "load", "Adam", "AdamW", "SGD", "load_state_dict"}
        for n in ast.walk(tree)
    )
    assert "eval_predictions" not in inspect.getsource(m.phase_loss)
    assert list(inspect.signature(m.frozen_weights).parameters) == ["n_low", "n_valid"]


def test_loss_phase_refuses_overwrite_before_loading_corpus(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    c.write(tmp_path / "design_script_identity.json", {"sha256": m.sha(m.__file__)})
    path = tmp_path / "loss_contract_m2_v1.json"
    c.write(path, {"sealed": True})
    with pytest.raises(ValueError, match="REFUSING_OVERWRITE"):
        m.phase_loss()
    assert c.read(path) == {"sealed": True}
