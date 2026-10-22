#!/usr/bin/env python3
"""I14B: DEV-informed horizon adaptation; full Adam resume, never holdout evaluation."""

from __future__ import annotations

import argparse
import copy
import hashlib
import inspect
import json
import math
import random
import re
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import train_sr_proxy_m2 as m  # noqa: E402

np, m1 = m.np, m.m1
read, write, sha, identity, require = m.read, m.write, m.sha, m.identity, m.require
ROOT = m.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I14B-m2-horizon-extension"
STORAGE = Path("D:/teste_fathom_SR/S02-I14B")
PARENT = m.OUT / "run01"
PARENT_STORAGE = m.STORAGE / "run01"
BASELINE = "5fed4c11f944a3069561c5e91a23706117b67792"
PARENT_SHA = "cb418867257317d030798dc88c6238173d6eb04f392fa97874c2dc486921c22d"
MANIFEST_SHA = "a4f328929f7ff454366e95da9b050607dc3fa8bc91a9f09cf194facc80e3516b"
CONFIG_SHA = "277e883ed0c6eea404c90c6335d21f4f34da9824b04de49b0324c6079c900232"
PARENT_SCORE = 0.46570474458317584
DEV_TOLERANCE = 1e-10
MAX_EPOCH = 50
DISCLOSURE = {
    "I14B_DESIGN_TYPE": "DEV_INFORMED_PRE_HOLDOUT_ADAPTATION",
    "ADAPTATION_TRIGGER": "EPOCH30_WAS_BEST_DEV_AND_TRAINING_HAD_NOT_DEMONSTRATED_CONVERGENCE",
    "HYPOTHESIS": "M2_WEIGHTED_LOSS_MAY_BE_OPTIMIZATION_HORIZON_LIMITED_AT_30_EPOCHS",
    "I14B_INTERVENTION_VS_I14": "MAX_OPTIMIZATION_HORIZON_ONLY",
    "HOLDOUT_USED_TO_TRIGGER_EXTENSION": False,
    "REFERENCE_USED_TO_TRIGGER_EXTENSION": False,
    "M2_RESUME_MODE": "FULL_TRAINING_STATE_FROM_I14_EPOCH30",
}


def authenticate_refs():
    refs = {
        k: m1.design.git("rev-parse", k)
        for k in ("HEAD", "origin/" + m.BRANCH, "main", "origin/main", "v1.0.0^{}")
    }
    require(refs["HEAD"] == refs["origin/" + m.BRANCH] == BASELINE, "BLOCK_BASELINE_HEAD")
    require(m1.design.git("branch", "--show-current") == m.BRANCH, "BLOCK_BRANCH")
    require(
        all(refs[k] == m1.design.PROTECTED for k in ("main", "origin/main", "v1.0.0^{}")),
        "BLOCK_PROTECTED_REFS",
    )
    return refs


def authenticate_parent(full=True):
    for path, expected in (
        (PARENT_STORAGE / "selected_checkpoint.pt", PARENT_SHA),
        (PARENT / "m2_selected_checkpoint_manifest.json", MANIFEST_SHA),
        (PARENT / "m2_training_config.json", CONFIG_SHA),
    ):
        require(sha(path) == expected, "BLOCK_PARENT_HASH: " + path.name)
    decision = read(PARENT / "decision.json")
    require(
        decision["I14_STATUS"] == "PASS" and not (PARENT / "failure_receipt.json").exists(),
        "BLOCK_PARENT_I14_NOT_PASS",
    )
    require(
        decision["M2_STATUS"] == "SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION"
        and decision["SELECTED_EPOCH"] == 30
        and decision["OPTIMIZER_STEPS"] == 2280
        and decision["BEST_DEV_NORMALIZED_MAE"] == PARENT_SCORE
        and decision["EARLY_STOP_TRIGGERED"] is False,
        "BLOCK_PARENT_SELECTION",
    )
    if full:
        # Historical I14 verify pins the old HEAD; authenticate its immutable artifacts
        # directly while this stage authenticates the new committed baseline separately.
        m.verify_preserved(read(PARENT / "preservation_before.json"))
        seal = read(PARENT / "run_seal.json")
        m.verify_preserved(seal["files"])
        m.verify_preserved(seal["large_artifacts"])
        m1.verify_records(read(PARENT / "final_deliverables_manifest.json"))
    manifest = read(PARENT / "m2_selected_checkpoint_manifest.json")
    config = read(PARENT / "m2_training_config.json")
    history = read(PARENT / "training_history.json")
    best = min(history, key=lambda row: row["DEV_selection_metric"])
    require(
        [row["epoch"] for row in history] == list(range(1, 31))
        and best["epoch"] == 30
        and best["DEV_selection_metric"] == PARENT_SCORE,
        "BLOCK_PARENT_HISTORY",
    )
    return manifest, config, history


def extension_config(parent):
    training = copy.deepcopy(parent)
    training["max_epochs"] = 50
    return {
        "training": training,
        "parent_config_sha256": CONFIG_SHA,
        "parent_checkpoint_sha256": PARENT_SHA,
        "parent_manifest_sha256": MANIFEST_SHA,
        "resume_epoch": 30,
        "resume_global_step": 2280,
        "start_epoch": 31,
        "max_epoch": 50,
        "patience": 5,
        "min_delta": 0,
        "optimizer_continuity": "FULL_ADAM_MOMENTS_AND_STEPS_REQUIRED",
        "shuffle_policy": "default_rng(42+zero_based_epoch); epoch31 seed72; epoch50 seed91",
        "selection_rule": m.SELECTION_RULE,
        "resume_DEV_tolerance": DEV_TOLERANCE,
        "holdout_exclusion": m.INTEGRITY,
        **DISCLOSURE,
    }


def audit_config(config, parent):
    require(config == extension_config(parent), "BLOCK_HORIZON_ONLY_VIOLATION")
    differences = [key for key in parent if parent[key] != config["training"][key]]
    require(differences == ["max_epochs"], "BLOCK_HORIZON_ONLY_VIOLATION")
    return {"changed_training_fields": differences, "from": 30, "to": 50, **DISCLOSURE}


def train_order(dataset, epoch):
    require(31 <= epoch <= 50, "BLOCK_EXTENSION_EPOCH_NUMBER")
    return np.random.default_rng(42 + epoch - 1).permutation(len(dataset)).tolist()


class Selection:
    def __init__(self):
        self.epoch, self.best, self.stale, self.last = 30, PARENT_SCORE, 0, 30

    def update(self, epoch, metric):
        require(
            epoch == self.last + 1 and epoch <= 50 and not self.stop and math.isfinite(metric),
            "BLOCK_SELECTION_SEQUENCE",
        )
        self.last = epoch
        improved = metric < self.best
        if improved:
            self.epoch, self.best, self.stale = epoch, metric, 0
        else:
            self.stale += 1
        return improved

    @property
    def stop(self):
        return self.stale >= 5


def state_digest(value):
    """Stable tensor/value identity independent of pickle/zip serialization."""
    import torch

    digest = hashlib.sha256()

    def visit(item):
        if torch.is_tensor(item):
            array = item.detach().cpu().contiguous().numpy()
            digest.update(str((array.shape, array.dtype.str)).encode())
            digest.update(array.tobytes())
        elif isinstance(item, dict):
            for key in sorted(item, key=repr):
                digest.update(repr(key).encode())
                visit(item[key])
        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)
        else:
            digest.update(repr(item).encode())

    visit(value)
    return digest.hexdigest()


def restore_training_state(model, payload, expected_step=2280):
    import torch

    try:
        require(
            {"model_state_dict", "optimizer_state_dict", "epoch", "global_step"} <= payload.keys(),
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        require(
            payload["epoch"] == expected_step // 76 and payload["global_step"] == expected_step,
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        model.load_state_dict(payload["model_state_dict"], strict=True)
        require(
            state_digest(model.state_dict()) == state_digest(payload["model_state_dict"]),
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        optimizer = torch.optim.Adam(
            model.parameters(), lr=1e-4, betas=(0.9, 0.999), eps=1e-8, weight_decay=0
        )
        expected_options = {k: v for k, v in optimizer.param_groups[0].items() if k != "params"}
        optimizer.load_state_dict(payload["optimizer_state_dict"])
        require(len(optimizer.param_groups) == 1, "BLOCKED_INSUFFICIENT_RESUME_STATE")
        group = optimizer.param_groups[0]
        require(
            {k: v for k, v in group.items() if k != "params"} == expected_options,
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        require(
            (group["lr"], tuple(group["betas"]), group["eps"], group["weight_decay"])
            == (1e-4, (0.9, 0.999), 1e-8, 0),
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        require(
            state_digest(optimizer.state_dict()) == state_digest(payload["optimizer_state_dict"]),
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        require(
            len(optimizer.state) == len(list(model.parameters())),
            "BLOCKED_INSUFFICIENT_RESUME_STATE",
        )
        for parameter in model.parameters():
            state = optimizer.state[parameter]
            require(
                {"exp_avg", "exp_avg_sq", "step"} <= state.keys()
                and state["exp_avg"].shape == parameter.shape
                and state["exp_avg_sq"].shape == parameter.shape
                and float(state["step"]) == expected_step
                and m1.finite_tensors(state.values()),
                "BLOCKED_INSUFFICIENT_RESUME_STATE",
            )
        require(m1.finite_tensors(model.state_dict().values()), "BLOCKED_INSUFFICIENT_RESUME_STATE")
        return optimizer, {
            "MODEL_STATE_RESTORED": True,
            "PARENT_MODEL_STATE_RESTORED": True,
            "OPTIMIZER_STATE_RESTORED": True,
            "model_state_sha256": state_digest(model.state_dict()),
            "optimizer_state_sha256": state_digest(optimizer.state_dict()),
            "parameter_states": len(optimizer.state),
            "step": expected_step,
            "param_group_options": {k: v for k, v in group.items() if k != "params"},
        }
    except (KeyError, RuntimeError, ValueError, TypeError) as exc:
        raise m1.TrainingBlockedError("BLOCKED_INSUFFICIENT_RESUME_STATE: " + str(exc)) from exc


def stochastic_audit(model, parent_state, config):
    import torch

    dependencies, sources = [], {}
    for name, module in model.named_modules():
        cls = type(module)
        key = cls.__module__ + "." + cls.__name__
        if isinstance(module, torch.nn.modules.dropout._DropoutNd) and module.p > 0:
            dependencies.append(name + ":dropout")
        if key not in sources:
            try:
                source = inspect.getsource(cls.forward)
            except (OSError, TypeError) as exc:
                raise m1.TrainingBlockedError("BLOCKED_INSUFFICIENT_RNG_RESUME_STATE") from exc
            sources[key] = hashlib.sha256(source.encode()).hexdigest()
            if re.search(
                r"\b(dropout|drop_path|stochastic_depth|rand|randn|rand_like|bernoulli|multinomial)\s*\(",
                source,
            ):
                dependencies.append(key + ":stochastic_forward_source")
    require(
        config["augmentation"] is None and config["oversampling"] is False,
        "BLOCKED_INSUFFICIENT_RNG_RESUME_STATE",
    )
    require(not dependencies, "BLOCKED_INSUFFICIENT_RNG_RESUME_STATE: " + str(dependencies))
    before = torch.get_rng_state().clone()
    python_before, numpy_before = random.getstate(), np.random.get_state()
    model.train()
    with torch.no_grad():
        model(torch.zeros(16, 7, 160, 160))
    require(torch.equal(before, torch.get_rng_state()), "BLOCKED_INSUFFICIENT_RNG_RESUME_STATE")
    numpy_after = np.random.get_state()
    require(
        random.getstate() == python_before
        and numpy_before[0] == numpy_after[0]
        and np.array_equal(numpy_before[1], numpy_after[1])
        and numpy_before[2:] == numpy_after[2:],
        "BLOCKED_INSUFFICIENT_RNG_RESUME_STATE",
    )
    # Undo BatchNorm counters/statistics from this audit, before the DEV reproduction.
    model.load_state_dict(parent_state, strict=True)
    require(state_digest(model.state_dict()) == state_digest(parent_state), "BLOCK_RNG_AUDIT_STATE")
    return {
        "STOCHASTIC_RESUME_DEPENDENCIES": [],
        "RNG_CHECKPOINT_STATE_REQUIRED": False,
        "forward_source_sha256": sources,
        "torch_RNG_unchanged_by_train_forward": True,
        "BatchNorm_restored_after_audit": True,
        "justification": "ResNet34 Unet forward audited; no stochastic modules/functional ops; "
        "no augmentation/transforms/workers; sampler uses an independent epoch-seeded RNG. "
        "Constructor RNG is irrelevant after strict parent state restoration.",
    }


def reproduction_check(score):
    difference = abs(score - PARENT_SCORE)
    require(
        math.isfinite(score) and difference <= DEV_TOLERANCE, "BLOCK_RESUME_REPRODUCTION_MISMATCH"
    )
    return {
        "RESUME_REPRODUCED_EPOCH30_DEV": score,
        "RESUME_DEV_ABS_DIFF": difference,
        "tolerance": DEV_TOLERANCE,
        "metric": m.SELECTION_RULE,
    }


def environment(torch):
    current, parent = m.environment(torch), read(PARENT / "environment.json")
    differences = {
        k: [parent[k], current[k]] for k in parent if k != "utc" and parent[k] != current.get(k)
    }
    require(not differences, "BLOCK_ENVIRONMENT_INCOMPATIBILITY: " + str(differences))
    return {
        "current": current,
        "parent": identity(PARENT / "environment.json"),
        "differences": differences,
    }


def save_checkpoint(path, payload):
    require(
        path.parent.parent.parent.resolve() == STORAGE.resolve()
        and path.parent.name == "checkpoints",
        "BLOCK_CHECKPOINT_DESTINATION",
    )
    import torch

    with path.open("xb") as stream:
        torch.save(payload, stream)
    return identity(path)


def train(attempt):
    require(re.fullmatch(r"run\d{2}", attempt) is not None, "BLOCK_RUN_ID")
    out, storage = OUT / attempt, STORAGE / attempt
    require(not out.exists() and not storage.exists(), "BLOCK_EXCLUSIVE_RUN_EXISTS")
    out.mkdir(parents=True, exist_ok=False)
    context = {"phase": "authentication", "epoch": 30, "global_step": 2280}
    try:
        storage.mkdir(parents=True, exist_ok=False)
        (storage / "checkpoints").mkdir()
        (storage / "logs").mkdir()
        run(out, storage, context)
    except BaseException as exc:
        status = next(
            (
                tag
                for tag in (
                    "BLOCKED_INSUFFICIENT_RESUME_STATE",
                    "BLOCKED_INSUFFICIENT_RNG_RESUME_STATE",
                    "BLOCK_RESUME_REPRODUCTION_MISMATCH",
                )
                if tag in str(exc)
            ),
            "BLOCKED_TECHNICAL_TRAINING_FAILURE",
        )
        write(
            out / "failure_receipt.json",
            {"I14B_STATUS": status, "reason": str(exc), **context, **m.timestamps(), **m.INTEGRITY},
        )
        raise


def run(out, storage, context):
    require(shutil.disk_usage(storage).free >= 12 * 1024**3, "BLOCK_RESOURCE_CONSTRAINT")
    refs = authenticate_refs()
    parent_manifest, parent_config, parent_history = authenticate_parent()
    contracts, checked = m.authenticate_contracts()
    data, checked_data = m.authenticate_data()
    checked.update(checked_data)
    paths = set(checked)
    paths.update(row["path"] for row in read(PARENT / "preservation_before.json"))
    paths.update(
        str(p) for root in (PARENT, PARENT_STORAGE) for p in root.rglob("*") if p.is_file()
    )
    paths.update(record["path"] for record in contracts.values())
    paths.add(str(Path(__file__).resolve()))
    before = m.preserved(paths)
    write(out / "preservation_before.json", before)
    config = extension_config(parent_config)
    write(out / "unchanged_configuration_audit.json", audit_config(config, parent_config))
    write(out / "m2_horizon_extension_config.json", config)
    config_id = identity(out / "m2_horizon_extension_config.json")
    write(out / "m2_horizon_extension_config.sha256.json", config_id)
    shutil.copyfile(__file__, out / "executed_extension_script.py")
    torch = m1.setup_torch()
    write(out / "environment.json", environment(torch))
    payload = m.validate_checkpoint(
        parent_manifest["checkpoint"]["path"], parent_manifest, parent_config
    )
    model = m1.new_model()  # Constructor only; every tensor is then replaced strictly.
    optimizer, restored = restore_training_state(model, payload)
    write(out / "resume_state_audit.json", restored)
    write(
        out / "stochastic_resume_audit.json",
        stochastic_audit(model, payload["model_state_dict"], parent_config),
    )
    train_data, dev_data = m.Dataset(data, "TRAIN"), m.Dataset(data, "DEV")
    metric, blocks = m1.evaluate_dev(model, dev_data)
    write(out / "epoch30_DEV_reproduction.json", {**reproduction_check(metric), "blocks": blocks})
    require(
        state_digest(optimizer.state_dict()) == restored["optimizer_state_sha256"],
        "BLOCK_OPTIMIZER_MUTATED_DURING_REPRODUCTION",
    )
    del payload
    write(
        out / "pre_extension_authentication.json",
        {
            "refs": refs,
            "contracts": contracts,
            "parent_checkpoint": parent_manifest["checkpoint"],
            "parent_manifest_sha256": MANIFEST_SHA,
            "parent_history": identity(PARENT / "training_history.json"),
            "config": config_id,
            "resume": restored,
            "DEV_reproduction": identity(out / "epoch30_DEV_reproduction.json"),
            "CURRENT_GLOBAL_STEP": 2280,
            "NEXT_GLOBAL_STEP": 2281,
            **DISCLOSURE,
            **m.timestamps(),
            **m.INTEGRITY,
        },
    )
    selection, history, checkpoints = Selection(), [], []
    start = time.monotonic()
    for epoch in range(31, 51):
        context.update(phase="training", epoch=epoch)
        epoch_start = time.monotonic()
        order = train_order(train_data, epoch)
        m1.append(
            storage / "logs/epoch_order_hashes.jsonl",
            {
                "epoch": epoch,
                "seed": 42 + epoch - 1,
                "order_sha256": m1.order_hash(train_data, order),
                "patch_count": len(order),
            },
        )
        model.train()
        losses, pixels = [], 0
        for batch, (indices, (x, y, valid)) in enumerate(m1.batches(train_data, order), 1):
            context.update(
                batch=batch,
                input_ids=[train_data.patches[i]["id"] for i in indices],
                valid_core_pixels=int(valid[..., 16:144, 16:144].sum()),
                target_finite=m1.finite_tensors([y[valid]]),
            )
            optimizer.zero_grad(set_to_none=True)
            pred = model(x)
            require(m1.finite_tensors([pred]), "BLOCK_NONFINITE_PREDICTION")
            loss = m.loss_design.core_weighted_l1(
                pred, y, train_data.meters(indices), valid, m.W_LOW, m.W_HIGH
            )
            require(m1.finite_tensors([loss]), "BLOCK_NONFINITE_LOSS")
            loss.backward()
            require(
                m1.finite_tensors(p.grad for p in model.parameters() if p.grad is not None),
                "BLOCK_NONFINITE_GRADIENT",
            )
            require(
                torch.get_num_threads() == torch.get_num_interop_threads() == 1,
                "BLOCK_THREAD_CHANGE",
            )
            optimizer.step()
            context["global_step"] += 1
            require(m1.finite_tensors(model.state_dict().values()), "BLOCK_NONFINITE_PARAMETER")
            require(
                m1.finite_tensors(v for s in optimizer.state.values() for v in s.values()),
                "BLOCK_NONFINITE_OPTIMIZER",
            )
            if context["global_step"] == 2281:
                write(
                    out / "first_extension_optimizer_step.json",
                    {
                        "EXTENSION_TRAINING_EXECUTED": True,
                        "FIRST_EXTENSION_EPOCH": 31,
                        "FIRST_EXTENSION_GLOBAL_STEP": 2281,
                        "config": config_id,
                        **m.timestamps(),
                    },
                )
            losses.append(float(loss.detach()))
            pixels += context["valid_core_pixels"]
            m1.append(
                storage / "logs/batch_progress.jsonl",
                {
                    "epoch": epoch,
                    "batch": batch,
                    "global_step": context["global_step"],
                    "loss": losses[-1],
                },
            )
        require(
            len(losses) == 76 and pixels == 19677184 and context["global_step"] == epoch * 76,
            "BLOCK_INCOMPLETE_EPOCH",
        )
        context["phase"] = "DEV selection"
        metric, blocks = m1.evaluate_dev(model, dev_data)
        improved = selection.update(epoch, metric)
        row = {
            "epoch": epoch,
            "global_step": context["global_step"],
            "TRAIN_weighted_loss_mean_batches": float(np.mean(losses)),
            "DEV_selection_metric": metric,
            "DEV_blocks": blocks,
            "DEV_patch_count": 272,
            "DEV_macroblock_count": 8,
            "learning_rate": 1e-4,
            "strict_improvement": improved,
            "best_epoch": selection.epoch,
            "nonimproving_epochs": selection.stale,
            "epoch_seconds": time.monotonic() - epoch_start,
        }
        checkpoint = save_checkpoint(
            storage / f"checkpoints/epoch{epoch:02d}.pt",
            {
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "epoch": epoch,
                "global_step": context["global_step"],
                "DEV_selection_metric": metric,
                "metadata": {
                    "extension_config": config,
                    "extension_config_sha256": config_id["sha256"],
                    "parent_checkpoint_sha256": PARENT_SHA,
                    "parent_manifest_sha256": MANIFEST_SHA,
                    "loss_contract_sha256": m.CONTRACTS["loss"][1],
                    "corpus_sha256": m1.EXPECTED_HASHES["corpus"],
                    "split_sha256": m1.EXPECTED_HASHES["split"],
                    "normalization_sha256": m1.EXPECTED_HASHES["normalization"],
                    "target_scale_m": m1.SCALE,
                    "architecture": m1.ARCHITECTURE,
                    "seed_policy": config["shuffle_policy"],
                },
            },
        )
        history.append(row)
        checkpoints.append(checkpoint)
        write(out / f"epoch{epoch:02d}_receipt.json", {"history": row, "checkpoint": checkpoint})
        m1.append(storage / "logs/training_history.jsonl", row)
        print(json.dumps(row), flush=True)
        if selection.stop:
            break
    write(out / "extension_training_history.json", history)
    write(
        out / "combined_selection_history.json",
        {
            "parent_epochs1_30": identity(PARENT / "training_history.json"),
            "extension_epochs31_N": identity(out / "extension_training_history.json"),
            "initial_best_epoch": 30,
            "initial_best_score": PARENT_SCORE,
            "initial_patience": 0,
        },
    )
    best = (
        parent_manifest["checkpoint"]
        if selection.epoch == 30
        else checkpoints[selection.epoch - 31]
    )
    selected = storage / "selected_checkpoint.pt"
    with selected.open("xb") as target, Path(best["path"]).open("rb") as source:
        shutil.copyfileobj(source, target)
    require(sha(selected) == best["sha256"], "BLOCK_SELECTED_COPY")
    final = {
        "checkpoint": identity(selected),
        "selected_epoch": selection.epoch,
        "global_step": selection.epoch * 76,
        "DEV_selection_score": selection.best,
        "parent_I14_commit": BASELINE,
        "parent_checkpoint_sha256": PARENT_SHA,
        "parent_manifest_sha256": MANIFEST_SHA,
        "extension_config": config_id,
        "loss_contract_sha256": m.CONTRACTS["loss"][1],
        "corpus_sha256": m1.EXPECTED_HASHES["corpus"],
        "split_sha256": m1.EXPECTED_HASHES["split"],
        "normalization_sha256": m1.EXPECTED_HASHES["normalization"],
        "target_scale_m": m1.SCALE,
        "architecture": m1.ARCHITECTURE,
        "optimizer_continuity": restored,
        "horizon": 50,
        "HOLDOUT_CANDIDATE_COUNT": 1,
        "selection_rule": m.SELECTION_RULE,
        "all_extension_checkpoints": checkpoints,
        **DISCLOSURE,
        **m.INTEGRITY,
    }
    validate_selected(final, config)
    write(out / "m2_final_dev_selected_checkpoint_manifest.json", final)
    write(
        out / "m2_final_dev_selected_checkpoint_manifest.sha256.json",
        identity(out / "m2_final_dev_selected_checkpoint_manifest.json"),
    )
    if selection.epoch == 30:
        diagnostics = read(PARENT / "selected_DEV_diagnostics.json")
    else:
        loaded = torch.load(selected, map_location="cpu", weights_only=True)
        model.load_state_dict(loaded["model_state_dict"], strict=True)
        diagnostics = m.selected_diagnostics(model, dev_data)
    write(out / "selected_DEV_diagnostics.json", diagnostics)
    write(
        out / "model_input_access_audit.json",
        {
            "TRAIN_patch_reads": len(train_data.accesses),
            "DEV_patch_reads": len(dev_data.accesses),
            "TRAIN_block_ids": sorted(train_data.arrays),
            "DEV_block_ids": sorted(dev_data.arrays),
            **m.INTEGRITY,
        },
    )
    m.verify_preserved(before)
    require(len(parent_history) == 30, "BLOCK_PARENT_HISTORY")
    authenticate_refs()
    decision = selection_result(selection, epoch, config_id, final)
    decision.update(
        extension_seconds=time.monotonic() - start, **read(out / "epoch30_DEV_reproduction.json")
    )
    write(out / "decision.json", decision)
    write(
        out / "m2_final_dev_selection_complete_receipt.json",
        {
            "FINAL_M2_DEV_SELECTION_COMPLETE": True,
            "NEW_HOLDOUT_NOT_YET_EVALUATED": True,
            "HOLDOUT_CANDIDATE_COUNT": 1,
            "I15_executed": False,
            "final_manifest": identity(out / "m2_final_dev_selected_checkpoint_manifest.json"),
            **m.INTEGRITY,
        },
    )
    write(
        out / "run_seal.json",
        {
            "files": m.preserved(str(p) for p in out.iterdir() if p.is_file()),
            "large_artifacts": m.preserved(str(p) for p in storage.rglob("*") if p.is_file()),
        },
    )
    print(json.dumps(verify(out)), flush=True)


def selection_result(selection, epoch, config_id, final):
    extended = selection.epoch > 30
    return {
        "I14B_STATUS": "PASS",
        "BASELINE_HEAD": BASELINE,
        "PARENT_I14_STATUS": "PASS",
        "M2_STATUS": "FINAL_DEV_SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION",
        "NEXT_STAGE": "S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION",
        "PARENT_SELECTED_EPOCH": 30,
        "PARENT_GLOBAL_STEP": 2280,
        "PARENT_BEST_DEV_NORMALIZED_MAE": PARENT_SCORE,
        "PARENT_CHECKPOINT_SHA256": PARENT_SHA,
        "MODEL_STATE_RESTORED": True,
        "OPTIMIZER_STATE_RESTORED": True,
        "START_EPOCH": 31,
        "MAX_EPOCH": 50,
        "PATIENCE": 5,
        "MIN_DELTA": 0,
        "LEARNING_RATE": 1e-4,
        "BATCH_SIZE": 16,
        "DEVICE": "CPU",
        "M2_HORIZON_EXTENSION_CONFIG_SHA256": config_id["sha256"],
        "EXTENSION_TRAINING_EXECUTED": True,
        "EXTENSION_EPOCHS_EXECUTED": epoch - 30,
        "LAST_EPOCH_EXECUTED": epoch,
        "EXTENSION_OPTIMIZER_STEPS": (epoch - 30) * 76,
        "FINAL_GLOBAL_STEP": epoch * 76,
        "EARLY_STOP_TRIGGERED": selection.stop and epoch < 50,
        "CHECKPOINT_SELECTION_RULE": m.SELECTION_RULE,
        "FINAL_SELECTED_EPOCH": selection.epoch,
        "FINAL_SELECTED_GLOBAL_STEP": selection.epoch * 76,
        "FINAL_BEST_DEV_NORMALIZED_MAE": selection.best,
        "FINAL_SELECTED_CHECKPOINT_SHA256": final["checkpoint"]["sha256"],
        "M2_FINAL_SELECTED_CHECKPOINT_MANIFEST_SHA256": sha(
            Path(config_id["path"]).parent / "m2_final_dev_selected_checkpoint_manifest.json"
        ),
        "HOLDOUT_CANDIDATE_COUNT": 1,
        "HORIZON_EXTENSION_IMPROVEMENT": "SUPPORTED" if extended else "NOT_SUPPORTED",
        "OPTIMIZATION_HORIZON_SIGNAL": "SUPPORTED" if extended else "NOT_SUPPORTED",
        "FINAL_M2_VS_M1_PRIMARY_DESIGN_DIFFERENCES": ["LOSS", "OPTIMIZATION_HORIZON"]
        if extended
        else ["LOSS"],
        "LOSS_ONLY_CAUSAL_ATTRIBUTION_FOR_FINAL_EXTENDED_MODEL": not extended,
        "ABS_CHANGE": selection.best - PARENT_SCORE,
        "RELATIVE_CHANGE": (selection.best - PARENT_SCORE) / PARENT_SCORE,
        "CONVERGENCE_BY_EPOCH50": "NOT_DEMONSTRATED"
        if selection.epoch == 50
        else "EARLY_STOP_CRITERION_MET"
        if selection.stop
        else "NOT_ESTABLISHED",
        **DISCLOSURE,
        **m.INTEGRITY,
    }


def validate_selected(final, config):
    import torch

    require(identity(final["checkpoint"]["path"]) == final["checkpoint"], "BLOCK_SELECTED_HASH")
    payload = torch.load(final["checkpoint"]["path"], map_location="cpu", weights_only=True)
    require(
        payload["epoch"] == final["selected_epoch"]
        and payload["global_step"] == final["global_step"],
        "BLOCK_SELECTED_STATE",
    )
    if payload["epoch"] == 30:
        require(final["checkpoint"]["sha256"] == PARENT_SHA, "BLOCK_PARENT_SELECTED_HASH")
    else:
        require(
            payload["metadata"]["extension_config"] == config
            and payload["metadata"]["parent_checkpoint_sha256"] == PARENT_SHA,
            "BLOCK_EXTENSION_CONFIG",
        )
    require(m1.finite_tensors(payload["model_state_dict"].values()), "BLOCK_SELECTED_NONFINITE")
    return payload


def verify(out):
    authenticate_refs()
    authenticate_parent()
    m.authenticate_contracts()
    m.verify_preserved(read(out / "preservation_before.json"))
    seal = read(out / "run_seal.json")
    m.verify_preserved(seal["files"])
    m.verify_preserved(seal["large_artifacts"])
    require(not (out / "failure_receipt.json").exists(), "BLOCK_FAILED_RUN")
    config = read(out / "m2_horizon_extension_config.json")
    audit_config(config, read(PARENT / "m2_training_config.json"))
    selection = Selection()
    history = read(out / "extension_training_history.json")
    for row in history:
        require(
            row["global_step"] == row["epoch"] * 76
            and row["DEV_patch_count"] == 272
            and len(row["DEV_blocks"]) == 8,
            "BLOCK_EXTENSION_HISTORY",
        )
        require(
            float(np.mean([v["MAE_norm"] for v in row["DEV_blocks"].values()]))
            == row["DEV_selection_metric"],
            "BLOCK_DEV_AGGREGATION",
        )
        selection.update(row["epoch"], row["DEV_selection_metric"])
    require(selection.last == 50 or selection.stop, "BLOCK_PREMATURE_STOP")
    final = read(out / "m2_final_dev_selected_checkpoint_manifest.json")
    require(
        final["selected_epoch"] == selection.epoch
        and final["DEV_selection_score"] == selection.best
        and final["HOLDOUT_CANDIDATE_COUNT"] == 1,
        "BLOCK_FINAL_SELECTION",
    )
    reproduction_check(read(out / "epoch30_DEV_reproduction.json")["RESUME_REPRODUCED_EPOCH30_DEV"])
    validate_selected(final, config)
    require(
        all(read(out / "decision.json")[k] == v for k, v in m.INTEGRITY.items()),
        "BLOCK_HOLDOUT_INTEGRITY",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "FINAL_SELECTED_EPOCH": selection.epoch,
        "FINAL_BEST_DEV_NORMALIZED_MAE": selection.best,
        **m.INTEGRITY,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--attempt", default="run01")
    args = parser.parse_args()
    require(re.fullmatch(r"run\d{2}", args.attempt) is not None, "BLOCK_RUN_ID")
    if args.verify:
        print(json.dumps(verify(OUT / args.attempt)), flush=True)
    else:
        train(args.attempt)


if __name__ == "__main__":
    main()
