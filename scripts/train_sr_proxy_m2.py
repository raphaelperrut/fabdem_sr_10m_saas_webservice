#!/usr/bin/env python3
"""I14: loss-only M2, TRAIN/DEV only, append-only evidence and read-only verify.

No holdout execution entry point exists here. Historical locks are never changed.
Large checkpoints stay on D:. Failed attempts require a new run number.
"""

from __future__ import annotations

import argparse
import copy
import importlib.metadata
import json
import os
import re
import shutil
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402

import design_sr_proxy_m2_loss as loss_design  # noqa: E402
import train_sr_proxy_m1 as m1  # noqa: E402

ROOT = m1.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I14-first-m2-weighted-loss-training"
STORAGE = Path("D:/teste_fathom_SR/S02-I14")
BASELINE = "9f371d5dae1a247ffcc8c541d14e276d9c7ff8a6"
BRANCH = "feature/hydrology-sr-v1.1"
I13C = ROOT / "outputs/diagnostics/S02-I13C-balanced-multisource-holdout/run03"
I13A = ROOT / "outputs/diagnostics/S02-I13A-source-acquisition"
I12 = loss_design.OUT
M1_RUN = m1.OUTPUT / "run01"
M1_SHA = "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e"
W_LOW, W_HIGH = 2.501197263644344, 0.6249252157904361
SELECTION_RULE = "EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE"
LOCK = "LOCKED_UNTIL_M2_DEV_SELECTION"
REFERENCE_LOCK = "LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION"
CONTRACTS = {
    "multi_source": (
        ROOT
        / "outputs/diagnostics/S02-I13B-multisource-holdout-design"
        / "multi_source_holdout_contract_v1.json",
        "75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac",
    ),
    "parent_holdout": (
        I12 / "holdout_contract_v1.json",
        "4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d",
    ),
    "loss": (
        I12 / "loss_contract_m2_v1.json",
        "6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56",
    ),
    "fathom_scale": (
        I13A / "fathom_scale_contract.json",
        "d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d",
    ),
    "membership": (
        I13C / "balanced_holdout_membership_v1.json",
        "82a11c3b188d84c1a7b3df73a88265b043db88faf324e9cb649eec9b3f95df8f",
    ),
    "sentinel": (
        I13C / "balanced_holdout_sentinel_item_manifest_v1.json",
        "0336ec01e1354438a57407ea5df02083bf7e8deb8905f48f8c9f82642da8dcdc",
    ),
    "shards": (
        I13C / "balanced_holdout_shard_manifest_v1.json",
        "7071ba6c4b13d20f2ebe1669853321e44685f2f03515cab11e132897592cbed4",
    ),
    "patches": (
        I13C / "balanced_holdout_patch_index_v1.json",
        "ab4022346008b38dd21563da84cb44f4d3a0ad5816ed057c8c3e3dc499d82e78",
    ),
    "holdout_manifest": (
        I13C / "balanced_proxy_holdout_manifest_v1.json",
        "bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b",
    ),
    "reference_lock": (
        I13A / "reference_truth_lock.json",
        "b3d1de04284739e08d727e723c5f29f7ab0a1e9ac28c1ac4f5beef719ae46225",
    ),
}
read, write, sha, identity, require = m1.read, m1.write, m1.sha, m1.identity, m1.require
INTEGRITY = {
    "NEW_HOLDOUT_MODEL_INPUT_READS": 0,
    "NEW_HOLDOUT_READ_FOR_MODEL_INPUT": False,
    "M1_NEW_HOLDOUT_FORWARDS": 0,
    "M2_NEW_HOLDOUT_FORWARDS": 0,
    "B0_NEW_HOLDOUT_METRICS": 0,
    "OLD_EVAL_V2_NEW_FORWARDS": 0,
    "NEW_HOLDOUT_TARGET_STATS_OPENED": False,
    "REFERENCE_VALUES_BLINDED": True,
    "REFERENCE_TRUTH_LOCK_STATUS": REFERENCE_LOCK,
    "REFERENCE_USED_FOR_M2_TRAINING": False,
    "REFERENCE_USED_FOR_M2_DEV_SELECTION": False,
    "REFERENCE_USED_FOR_PROXY_HOLDOUT_EVALUATION": False,
    "PRODUCTION_CHANGE": False,
}


def timestamps():
    now = datetime.now(UTC)
    return {
        "utc": now.isoformat(),
        "local": now.astimezone(timezone(timedelta(hours=-3))).isoformat(),
    }


def authenticate_refs():
    refs = {
        key: m1.design.git("rev-parse", key)
        for key in ("HEAD", "origin/" + BRANCH, "main", "origin/main", "v1.0.0^{}")
    }
    require(refs["HEAD"] == refs["origin/" + BRANCH] == BASELINE, "BLOCK_BASELINE_HEAD")
    require(m1.design.git("branch", "--show-current") == BRANCH, "BLOCK_BRANCH")
    require(
        all(refs[key] == m1.design.PROTECTED for key in ("main", "origin/main", "v1.0.0^{}")),
        "BLOCK_PROTECTED_REFS",
    )
    return {"refs": refs, "branch": BRANCH}


def authenticate_contracts():
    records = {}
    for name, (path, digest) in CONTRACTS.items():
        require(sha(path) == digest, "BLOCK_CONTRACT_HASH: " + name)
        records[name] = identity(path)
    decision = read(I13C / "decision.json")
    require(decision["I13C_STATUS"] == "PASS", "BLOCK_I13C_NOT_PASS")
    require(
        (decision["HOLDOUT_BLOCK_COUNT"], decision["SHARD_COUNT"], decision["PATCH_COUNT"])
        == (20, 20, 850),
        "BLOCK_I13C_COUNTS",
    )
    lock = read(I13C / "holdout_lock.json")
    require(lock["status"] == LOCK and lock["evaluation_unlocked"] is False, "BLOCK_HOLDOUT_LOCK")
    reference = read(CONTRACTS["reference_lock"][0])
    require(
        reference["status"] == REFERENCE_LOCK
        and reference["REFERENCE_VALUES_BLINDED"] is True
        and reference["evaluation_unlocked"] is False,
        "BLOCK_REFERENCE_LOCK",
    )
    loss = read(CONTRACTS["loss"][0])
    require(
        (loss["threshold_m"], loss["W_LOW"], loss["W_HIGH"], loss["TARGET_SCALE_M"])
        == (0.1, W_LOW, W_HIGH, m1.SCALE),
        "BLOCK_LOSS_CONSTANTS",
    )
    # Byte authentication only: never call np.load/rasterio on the new holdout.
    checked = {}
    for name in ("holdout_manifest", "shards", "sentinel", "reference_lock"):
        m1.verify_records(read(CONTRACTS[name][0]), checked)
    m1.verify_records(lock, checked)
    m1.verify_records(read(I13C / "reference_blinding_authentication.json"), checked)
    require(sha(M1_RUN / "selected_checkpoint.pt") == M1_SHA, "BLOCK_M1_CHECKPOINT")
    require(sha(ROOT / "models/deepdem_model.ckpt") == m1.design.CHECKPOINT, "BLOCK_LEGACY")
    records["i13c_decision"] = identity(I13C / "decision.json")
    records["holdout_lock"] = identity(I13C / "holdout_lock.json")
    records["m1_checkpoint"] = identity(M1_RUN / "selected_checkpoint.pt")
    records["legacy_checkpoint"] = identity(ROOT / "models/deepdem_model.ckpt")
    return records, checked


def training_config(data):
    config = copy.deepcopy(data["config"])
    config.update(
        model_id="deepdem-fabdem-s2-v1.1-proxy3x-m2",
        loss=loss_design.LOSS_NAME,
        loss_reduction="sum(weight*abs(pred_norm-target_norm))/sum(valid weights)",
        training_executed=True,
        loss_contract_sha256=CONTRACTS["loss"][1],
        W_LOW=W_LOW,
        W_HIGH=W_HIGH,
        LOW_THRESHOLD_M=0.1,
        LOSS_WEIGHTS_RECOMPUTED=False,
        TARGET_SCALE_M=m1.SCALE,
        input_mean=m1.MEAN,
        input_std=m1.STD,
        channel_order=list(m1.design.ORDER),
        input_domain="I09 meters; Sentinel reflectance float32 scale0.0001 once; NDVI no clipping",
        patch_geometry={"support": 160, "core": 128, "halo": 16},
        selection_rule=SELECTION_RULE,
        TRAIN={"macroblocks": 35, "patches": 1201, "ids": data["split"]["membership"]["TRAIN"]},
        DEV={"macroblocks": 8, "patches": 272, "ids": data["split"]["membership"]["DEV"]},
        corpus_sha256=m1.EXPECTED_HASHES["corpus"],
        normalization_sha256=m1.EXPECTED_HASHES["normalization"],
        split_sha256=m1.EXPECTED_HASHES["split"],
        physical_membership="float64(T_native_float32)-float64(B_proxy_float32)",
    )
    return config


def causal_audit(data, config):
    frozen = loss_design.settings(data["config"])
    require(loss_design.settings(config) == frozen, "BLOCK_CAUSAL_ISOLATION_VIOLATION")
    require(
        frozen == read(CONTRACTS["loss"][0])["M2_unchanged_settings"],
        "BLOCK_CAUSAL_ISOLATION_VIOLATION",
    )
    history = read(M1_RUN / "training_contract.json")["config"]
    require(history == data["config"], "BLOCK_M1_CONFIG_IDENTITY")
    m1.check_normalization(data["norm"])
    require(config == training_config(data), "BLOCK_CAUSAL_ISOLATION_VIOLATION")
    return {
        "LOSS_IS_ONLY_CAUSAL_INTERVENTION": True,
        "unchanged_settings": frozen,
        "unchanged_data": {
            key: config[key]
            for key in (
                "TRAIN",
                "DEV",
                "input_mean",
                "input_std",
                "TARGET_SCALE_M",
                "patch_geometry",
                "channel_order",
                "input_domain",
                "corpus_sha256",
                "normalization_sha256",
                "split_sha256",
            )
        },
        "M1_loss": history["loss"],
        "M2_loss": config["loss"],
        "operators_reused": [
            "m1.new_model",
            "m1.PatchDataset",
            "m1.batches",
            "m1.train_order",
            "m1.evaluate_dev",
            "m1.Selection",
            "loss_design.core_weighted_l1",
        ],
    }


def authenticate_data(full=True):
    # M1's metadata-only authentication is safe; its full mode would load EVAL arrays.
    data = m1.authenticate_inputs(full=False)
    checked = {}
    active = Path(data["pointer"]["active_root"])
    for name in (
        "proxy_corpus_manifest.json",
        "shard_manifest.json",
        "patch_index.json",
        "normalization_v1.json",
        "training_config_frozen.json",
        "evaluation_contract_frozen.json",
    ):
        m1.verify_records(read(active / name), checked)
    data["patches"] = [p for p in data["patches"] if p["split"] in ("TRAIN", "DEV")]
    data["shards"] = [r for r in data["shards"] if r["split"] in ("TRAIN", "DEV")]
    if full:
        for record in data["shards"]:
            arrays = m1.corpus.load_shard(record, check_hash=False)
            m1.corpus.check_shard(arrays, record["grid"])
            for key, array in arrays.items():
                require(
                    m1.corpus.logical_hash(array) == record["files"][key]["logical_sha256"],
                    "BLOCK_DATASET_CORRUPTION",
                )
            require(
                read(record["grid_file"]["path"])["channel_order"] == list(m1.design.ORDER),
                "BLOCK_CHANNEL_ORDER",
            )
    return data, checked


class Dataset(m1.PatchDataset):
    """The inherited frozen loader can only see authenticated I09 TRAIN/DEV shards."""

    def __init__(self, data, split):
        require(split in ("TRAIN", "DEV"), "BLOCK_NON_TRAIN_DEV_DATASET")
        allowed = set(data["split"]["membership"][split])
        require(
            all(p["block_id"] in allowed for p in data["patches"] if p["split"] == split),
            "BLOCK_DATASET_MEMBERSHIP",
        )
        super().__init__(data, split)
        self.records = {
            r["block_id"]: r
            for r in data["shards"]
            if r["split"] == split and r["block_id"] in allowed
        }
        require(set(self.records) == allowed, "BLOCK_DATASET_SHARDS")

    def unlock(self):
        raise m1.TrainingBlockedError("BLOCK_NO_HOLDOUT_UNLOCK_IN_I14")

    def meters(self, indices):
        """Separate float64 metadata, never an eighth input or inverted normalized target."""
        import torch

        values = []
        for index in indices:
            p = self.patches[index]
            a = self.arrays[p["block_id"]]
            c, r, c1, r1 = p["local_support"]
            values.append(
                (
                    np.asarray(a["target"][r:r1, c:c1], np.float64)
                    - np.asarray(a["inputs"][0, r:r1, c:c1], np.float64)
                )[None]
            )
        return torch.from_numpy(np.stack(values))


def preserved(records):
    return [dict(identity(p), mtime_ns=Path(p).stat().st_mtime_ns) for p in sorted(records)]


def verify_preserved(rows):
    for row in rows:
        require(
            identity(row["path"]) == {k: row[k] for k in ("path", "bytes", "sha256")},
            "BLOCK_PRESERVATION_BYTES: " + row["path"],
        )
        require(
            Path(row["path"]).stat().st_mtime_ns == row["mtime_ns"],
            "BLOCK_PRESERVATION_MTIME: " + row["path"],
        )


def environment(torch):
    env = m1.environment(torch)
    for package in ("torchvision", "rasterio"):
        env[package] = importlib.metadata.version(package)
    import ctypes

    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (k, ctypes.c_ulonglong)
            for k in (
                "total",
                "available",
                "page",
                "free_page",
                "virtual",
                "free_virtual",
                "extended",
            )
        ]

    if sys.platform == "win32":
        memory = Memory()
        memory.length = ctypes.sizeof(memory)
        require(
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)), "BLOCK_RAM_QUERY"
        )
        env["ram_total_bytes"] = memory.total
    env["physical_cores"] = "UNAVAILABLE_WITHOUT_ADDITIONAL_DEPENDENCY"
    env["cross_platform_bit_exact_determinism"] = "NOT_CLAIMED"
    historical = read(M1_RUN / "environment.json")
    require(
        all(
            env[k] == historical[k]
            for k in (
                "python",
                "numpy",
                "torch",
                "smp",
                "torch_threads",
                "interop_threads",
                "deterministic_algorithms",
                "device",
                "environment",
            )
        ),
        "BLOCK_ENVIRONMENT_MISMATCH",
    )
    return env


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


def validate_checkpoint(path, manifest, config):
    import torch

    require(identity(path) == manifest["checkpoint"], "BLOCK_CHECKPOINT_HASH")
    payload = torch.load(path, map_location="cpu", weights_only=True)
    require(
        {"model_state_dict", "optimizer_state_dict", "epoch", "global_step", "metadata"}
        <= payload.keys(),
        "BLOCK_CHECKPOINT_STRUCTURE",
    )
    require(
        payload["epoch"] == manifest["selected_epoch"]
        and payload["global_step"] == manifest["global_step"],
        "BLOCK_CHECKPOINT_EPOCH",
    )
    md = payload["metadata"]
    require(
        md["training_config"] == config
        and md["loss_contract_sha256"] == CONTRACTS["loss"][1]
        and md["training_config_sha256"] == manifest["training_config"]["sha256"],
        "BLOCK_CHECKPOINT_METADATA",
    )
    require(m1.finite_tensors(payload["model_state_dict"].values()), "BLOCK_CHECKPOINT_NONFINITE")
    return payload


def selected_diagnostics(model, dataset):
    """Physical DEV only, descriptive; no reselection or new gates."""
    import torch

    require(dataset.split == "DEV", "BLOCK_NON_DEV_DIAGNOSTICS")
    totals = {key: [0.0, 0] for key in ("LOW", "HIGH", "near_zero", "baseline_zero")}
    model.eval()
    with torch.no_grad():
        for indices, (x, _y, valid) in m1.batches(dataset, list(range(len(dataset)))):
            pred = model(x).double() * m1.SCALE
            require(m1.finite_tensors([pred]), "BLOCK_NONFINITE_DEV_DIAGNOSTIC")
            meters = dataset.meters(indices)
            p, t, mask = [v[..., 16:144, 16:144] for v in (pred, meters, valid)]
            low = t.abs() <= 0.1
            for name, domain in (
                ("LOW", low),
                ("HIGH", ~low),
                ("near_zero", low),
                ("baseline_zero", t == 0),
            ):
                chosen = mask & domain
                # Near-zero false correction is |pred_m|; MAE is |pred_m-target_m|.
                value = p.abs() if name in ("near_zero", "baseline_zero") else (p - t).abs()
                totals[name][0] += float(value[chosen].sum())
                totals[name][1] += int(chosen.sum())
    return {
        "scope": "DESCRIPTIVE_ONLY",
        "units": "meters",
        "aggregation": "valid DEV pixels",
        "definitions": {
            "near_zero": "abs(target_m)<=0.1; mean abs(pred_m)",
            "baseline_zero": "target_m==0; mean abs(pred_m)",
        },
        "domains": {
            k: {"MAE_or_false_correction_m": v / n if n else None, "n": n}
            for k, (v, n) in totals.items()
        },
    }


def train(attempt):
    require(re.fullmatch(r"run\d{2}", attempt) is not None, "BLOCK_RUN_ID")
    out, storage = OUT / attempt, STORAGE / attempt
    require(not out.exists() and not storage.exists(), "BLOCK_EXCLUSIVE_RUN_EXISTS")
    out.mkdir(parents=True, exist_ok=False)
    context = {"phase": "authentication", "epoch": 0, "batch": 0, "optimizer_steps": 0}
    try:
        storage.mkdir(parents=True, exist_ok=False)
        (storage / "checkpoints").mkdir()
        (storage / "logs").mkdir()
        run_training(out, storage, context)
    except BaseException as exc:
        write(
            out / "failure_receipt.json",
            {
                **context,
                **timestamps(),
                "I14_STATUS": "BLOCKED_TECHNICAL_TRAINING_FAILURE",
                "exception": type(exc).__name__,
                "reason": str(exc),
                **INTEGRITY,
            },
        )
        raise


def run_training(out, storage, context):
    disk = shutil.disk_usage(storage)
    require(disk.free >= 16 * 1024**3, "BLOCK_RESOURCE_CONSTRAINT: checkpoint storage")
    write(out / "disk_preflight.json", {"free_bytes": disk.free, "required_bytes": 16 * 1024**3})
    refs = authenticate_refs()
    contracts, checked = authenticate_contracts()
    data, data_checked = authenticate_data()
    checked.update(data_checked)
    for record in contracts.values():
        checked[record["path"]] = record["sha256"]
    sources = [
        Path(__file__),
        Path(m1.__file__),
        Path(loss_design.__file__),
        Path(m1.corpus.__file__),
        Path(m1.design.__file__),
        Path(m1.science.__file__),
    ]
    for path in sources:
        checked[str(path.resolve())] = sha(path)
    before = preserved(checked)
    write(out / "preservation_before.json", before)
    config = training_config(data)
    audit = causal_audit(data, config)
    write(out / "m2_training_config.json", config)
    config_id = identity(out / "m2_training_config.json")
    write(out / "causal_comparability_audit.json", audit)
    torch = m1.setup_torch()
    env = environment(torch)
    write(out / "environment.json", env)
    shutil.copyfile(__file__, out / "executed_training_script.py")
    write(
        out / "pre_training_authentication.json",
        {
            **refs,
            **timestamps(),
            "I13C_STATUS": "PASS",
            "contracts": contracts,
            "i09": data["pointer"],
            "config": config_id,
            "environment": env,
            "HOLDOUT_LOCK_STATUS_INITIAL": LOCK,
            "TRAINING_EXECUTED": False,
            "seed": 42,
            "device": "CPU",
            "preservation": identity(out / "preservation_before.json"),
            **INTEGRITY,
        },
    )
    write(
        out / "pre_training_authentication.sha256.json",
        identity(out / "pre_training_authentication.json"),
    )
    model = m1.new_model()
    initial = m1.parameter_hash(model)
    require(
        initial == read(M1_RUN / "initial_model_identity.json")["parameters_sha256"],
        "BLOCK_FROM_SCRATCH_INITIALIZATION_MISMATCH",
    )
    write(
        out / "initial_model_identity.json",
        {
            "parameters_sha256": initial,
            "architecture": m1.ARCHITECTURE,
            "initialization": "FROM_SCRATCH",
            "M1_weights_loaded": False,
            "legacy_weights_loaded": False,
            "encoder_weights": None,
        },
    )
    optimizer = torch.optim.Adam(
        model.parameters(), lr=1e-4, betas=(0.9, 0.999), eps=1e-8, weight_decay=0
    )
    train_data, dev_data = Dataset(data, "TRAIN"), Dataset(data, "DEV")
    selection = m1.Selection()
    history, checkpoints = [], []
    context["phase"] = "training"
    start = time.monotonic()
    for epoch_index in range(30):
        epoch = epoch_index + 1
        context.update(epoch=epoch, batch=0)
        epoch_start = time.monotonic()
        order = m1.train_order(train_data, epoch_index)
        m1.append(
            storage / "logs/epoch_order_hashes.jsonl",
            {
                "epoch": epoch,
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
            loss = loss_design.core_weighted_l1(
                pred, y, train_data.meters(indices), valid, W_LOW, W_HIGH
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
            context["optimizer_steps"] += 1
            if context["optimizer_steps"] == 1:
                write(
                    out / "first_optimizer_step.json",
                    {
                        **timestamps(),
                        "TRAINING_EXECUTED": True,
                        "FIRST_OPTIMIZER_STEP": 1,
                        "config": config_id,
                        "loss": float(loss.detach()),
                    },
                )
            require(m1.finite_tensors(model.state_dict().values()), "BLOCK_NONFINITE_PARAMETERS")
            require(
                m1.finite_tensors(v for s in optimizer.state.values() for v in s.values()),
                "BLOCK_NONFINITE_OPTIMIZER",
            )
            losses.append(float(loss.detach()))
            pixels += context["valid_core_pixels"]
            m1.append(
                storage / "logs/batch_progress.jsonl",
                {
                    "epoch": epoch,
                    "batch": batch,
                    "optimizer_step": context["optimizer_steps"],
                    "loss": losses[-1],
                    "patches": len(indices),
                },
            )
        require(len(losses) == 76 and pixels == 19677184, "BLOCK_INCOMPLETE_EPOCH")
        context["phase"] = "DEV selection"
        metric, blocks = m1.evaluate_dev(model, dev_data)
        improved = selection.update(epoch, metric)
        row = {
            "epoch": epoch,
            "optimizer_steps": context["optimizer_steps"],
            "TRAIN_weighted_loss_mean_batches": float(np.mean(losses)),
            "DEV_selection_metric": metric,
            "DEV_patch_count": len(dev_data),
            "DEV_macroblock_count": len(blocks),
            "DEV_blocks": blocks,
            "learning_rate": optimizer.param_groups[0]["lr"],
            "strict_improvement": improved,
            "best_epoch": selection.epoch,
            "nonimproving_epochs": selection.stale,
            "epoch_seconds": time.monotonic() - epoch_start,
        }
        payload = {
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "epoch": epoch,
            "global_step": context["optimizer_steps"],
            "DEV_selection_metric": metric,
            "metadata": {
                "training_config": config,
                "training_config_sha256": config_id["sha256"],
                "loss_contract_sha256": CONTRACTS["loss"][1],
                "corpus_sha256": m1.EXPECTED_HASHES["corpus"],
                "split_sha256": m1.EXPECTED_HASHES["split"],
                "normalization_sha256": m1.EXPECTED_HASHES["normalization"],
                "target_scale_m": m1.SCALE,
                "architecture": m1.ARCHITECTURE,
                "seed": 42,
                "initialization": "FROM_SCRATCH",
            },
        }
        checkpoint = save_checkpoint(storage / f"checkpoints/epoch{epoch:02d}.pt", payload)
        checkpoints.append(checkpoint)
        history.append(row)
        write(out / f"epoch{epoch:02d}_receipt.json", {"history": row, "checkpoint": checkpoint})
        m1.append(storage / "logs/training_history.jsonl", row)
        print(json.dumps(row), flush=True)
        context["phase"] = "training"
        if selection.stop:
            break
    context["phase"] = "sealing"
    write(out / "training_history.json", history)
    best = checkpoints[selection.epoch - 1]
    selected = storage / "selected_checkpoint.pt"
    with selected.open("xb") as target, Path(best["path"]).open("rb") as source:
        shutil.copyfileobj(source, target)
    require(sha(selected) == best["sha256"], "BLOCK_CHECKPOINT_COPY")
    manifest = {
        "checkpoint": identity(selected),
        "selected_epoch": selection.epoch,
        "global_step": history[selection.epoch - 1]["optimizer_steps"],
        "DEV_selection_score": selection.best,
        "architecture": m1.ARCHITECTURE,
        "loss_contract_sha256": CONTRACTS["loss"][1],
        "training_corpus_sha256": config["corpus_sha256"],
        "normalization_sha256": config["normalization_sha256"],
        "split_sha256": config["split_sha256"],
        "training_config": config_id,
        "seed": 42,
        "device": "CPU",
        "selection_rule": SELECTION_RULE,
        "tie_rule": "strict less-than; earliest epoch on exact equality",
        "all_checkpoints": checkpoints,
        **timestamps(),
        **INTEGRITY,
    }
    payload = validate_checkpoint(selected, manifest, config)
    write(out / "m2_selected_checkpoint_manifest.json", manifest)
    write(
        out / "m2_selected_checkpoint_manifest.sha256.json",
        identity(out / "m2_selected_checkpoint_manifest.json"),
    )
    model.load_state_dict(payload["model_state_dict"], strict=True)
    del payload
    diagnostics = selected_diagnostics(model, dev_data)
    write(out / "selected_DEV_diagnostics.json", diagnostics)
    write(
        out / "model_input_access_audit.json",
        {
            "allowed_splits": ["TRAIN", "DEV"],
            "TRAIN_patch_reads": len(train_data.accesses),
            "DEV_patch_reads": len(dev_data.accesses),
            "TRAIN_loaded_block_ids": sorted(train_data.arrays),
            "DEV_loaded_block_ids": sorted(dev_data.arrays),
            **INTEGRITY,
        },
    )
    verify_preserved(before)
    authenticate_refs()
    write(
        out / "holdout_selection_receipt.json",
        {
            "status": "M2_DEV_SELECTION_COMPLETE_HOLDOUT_NOT_YET_EVALUATED",
            "historical_lock": contracts["holdout_lock"],
            "selected_manifest": identity(out / "m2_selected_checkpoint_manifest.json"),
            "historical_lock_modified": False,
            "I15_executed": False,
            **INTEGRITY,
        },
    )
    write(
        out / "decision.json",
        {
            "I14_STATUS": "PASS",
            "M2_STATUS": "SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION",
            "CLAIM_SCOPE": "M2_TRAINED_AND_SELECTED_BY_DEV_ONLY",
            "NEXT_STAGE": "S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION",
            "BASELINE_HEAD": BASELINE,
            "I13C_STATUS": "PASS",
            "HOLDOUT_LOCK_STATUS_INITIAL": LOCK,
            "M2_INITIALIZATION": "FROM_SCRATCH",
            "ARCHITECTURE": "SMP_UNET_RESNET34_7_TO_1",
            "ENCODER_WEIGHTS": None,
            "DEVICE": "CPU",
            "BATCH_SIZE": 16,
            "OPTIMIZER": "ADAM",
            "LEARNING_RATE": 1e-4,
            "MAX_EPOCHS": 30,
            "PATIENCE": 5,
            "MIN_DELTA": 0,
            "SEED": 42,
            "TRAIN_PATCH_COUNT": 1201,
            "DEV_PATCH_COUNT": 272,
            "TRAIN_MACROBLOCK_COUNT": 35,
            "DEV_MACROBLOCK_COUNT": 8,
            "TARGET_SCALE_M": m1.SCALE,
            "LOSS": loss_design.LOSS_NAME,
            "LOW_THRESHOLD_M": 0.1,
            "W_LOW": W_LOW,
            "W_HIGH": W_HIGH,
            "LOSS_WEIGHTS_RECOMPUTED": False,
            "LOSS_IS_ONLY_CAUSAL_INTERVENTION": True,
            "TRAINING_EXECUTED": True,
            "EPOCHS_EXECUTED": epoch,
            "OPTIMIZER_STEPS": context["optimizer_steps"],
            "EARLY_STOP_TRIGGERED": selection.stop,
            "STOP_EPOCH": epoch,
            "SELECTED_EPOCH": selection.epoch,
            "SELECTED_GLOBAL_STEP": manifest["global_step"],
            "BEST_DEV_NORMALIZED_MAE": selection.best,
            "CHECKPOINT_SELECTION_RULE": SELECTION_RULE,
            "M2_TRAINING_CONFIG_SHA256": config_id["sha256"],
            "M2_SELECTED_CHECKPOINT_SHA256": manifest["checkpoint"]["sha256"],
            "M2_SELECTED_CHECKPOINT_MANIFEST_SHA256": sha(
                out / "m2_selected_checkpoint_manifest.json"
            ),
            "MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256": CONTRACTS["multi_source"][1],
            "LOSS_CONTRACT_SHA256": CONTRACTS["loss"][1],
            "BALANCED_PROXY_HOLDOUT_MANIFEST_SHA256": CONTRACTS["holdout_manifest"][1],
            "M2_HOLDOUT_EVALUATION_RECOMMENDATION": "PROCEED_AS_PREREGISTERED",
            "training_seconds": time.monotonic() - start,
            **INTEGRITY,
        },
    )
    write(
        out / "run_seal.json",
        {
            "files": preserved(str(p) for p in out.iterdir() if p.is_file()),
            "large_artifacts": preserved(str(p) for p in storage.rglob("*") if p.is_file()),
        },
    )
    print(json.dumps(verify(out)), flush=True)


def verify(out):
    """No mkdir, logging, rewriting or model forward; bytes and mtimes are preserved."""
    authenticate_refs()
    authenticate_contracts()
    verify_preserved(read(out / "preservation_before.json"))
    seal = read(out / "run_seal.json")
    verify_preserved(seal["files"])
    verify_preserved(seal["large_artifacts"])
    manifest = read(out / "m2_selected_checkpoint_manifest.json")
    config = read(out / "m2_training_config.json")
    selection = m1.Selection()
    history = read(out / "training_history.json")
    for index, row in enumerate(history, 1):
        require(row["epoch"] == index and not selection.stop, "BLOCK_HISTORY_SEQUENCE")
        require(
            row["DEV_macroblock_count"] == 8 and row["DEV_patch_count"] == 272, "BLOCK_DEV_COUNTS"
        )
        require(
            float(np.mean([v["MAE_norm"] for v in row["DEV_blocks"].values()]))
            == row["DEV_selection_metric"],
            "BLOCK_DEV_RECONSTRUCTION",
        )
        selection.update(index, row["DEV_selection_metric"])
    require(len(history) == 30 or selection.stop, "BLOCK_PREMATURE_STOP")
    require(
        manifest["selected_epoch"] == selection.epoch
        and manifest["DEV_selection_score"] == selection.best,
        "BLOCK_SELECTION",
    )
    require(
        sha(out / "m2_training_config.json") == manifest["training_config"]["sha256"],
        "BLOCK_CONFIG_HASH",
    )
    validate_checkpoint(manifest["checkpoint"]["path"], manifest, config)
    decision = read(out / "decision.json")
    require(decision["I14_STATUS"] == "PASS", "BLOCK_DECISION")
    require(all(decision[k] == v for k, v in INTEGRITY.items()), "BLOCK_HOLDOUT_INTEGRITY")
    return {
        "VERIFY_STATUS": "PASS",
        "selected_epoch": selection.epoch,
        "M2_SELECTED_CHECKPOINT_SHA256": manifest["checkpoint"]["sha256"],
        **INTEGRITY,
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
