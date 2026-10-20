#!/usr/bin/env python3
"""S02-I10: frozen CPU training, DEV selection and one sealed proxy evaluation.

No resume, transfer, production writes or automatic experiment changes. Stages
exclusive-create evidence; an interrupted stage requires a new diagnostic root.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import random
import re
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402

import build_sr_proxy_corpus as corpus  # noqa: E402
import design_sr_retraining as design  # noqa: E402
import establish_sr_scientific_baseline as science  # noqa: E402

ROOT = design.ROOT
OUTPUT = ROOT / "outputs/diagnostics/S02-I10-first-proxy-training"
BASELINE = "48e2459fb969c239676f73a0ec74722976df8b34"
MODEL_ID = "deepdem-fabdem-s2-v1.1-proxy3x-m1"
EXPECTED_HASHES = {
    "split": "e65f087a38d41f5cb42ecd0c6957e4272ffd92fb845aec9c8e6a1025e16aac5c",
    "corpus": "218d667bc0c3ef356e4999bb9484d15bb7c165617dd0ee82bad629919df9e6b4",
    "normalization": "ca2e9a0da340cc95ceabb72c4c7a1828c6a356a6b5ea9c4670711f6399b428eb",
    "training_config": "9b61bbebbacb7b351245a81c2f8b8c32830cad3436c6a197c83d4591140ab646",
    "evaluation_contract": "108dc0165703cee8bc71f57a9510c3a1fdcb2fdffc8a2333705e79bf66aa9e52",
}
MEAN = [
    566.5155061733259,
    0.026262427729219013,
    0.0304515277243328,
    0.02289043526782289,
    0.12334811077166262,
    0.3144721690738374,
]
STD = [
    404.256456538713,
    0.06382048516664957,
    0.0632676759101349,
    0.061290347588475624,
    0.1463944802641172,
    0.40450516603415193,
]
SCALE = 3.276184347757525
COUNTS = {"TRAIN": 1201, "DEV": 272, "PROXY_EVAL": 712}
ARCHITECTURE = {
    "encoder_name": "resnet34",
    "encoder_weights": None,
    "in_channels": 7,
    "classes": 1,
    "activation": None,
}
PRIMARY = ("slope", "roughness", "curvature", "local_relief_3x3")
SECONDARY = ("aspect", "tpi_local", "tpi_intermediate", "gradient")
CORE = (slice(16, 144), slice(16, 144))
read, write, sha, identity = design.read, design.write, design.sha, design.identity


class TrainingBlockedError(ValueError):
    """Integrity/execution failure; never silently change the frozen experiment."""


def require(condition, message):
    if not condition:
        raise TrainingBlockedError(message)


def append(path, value):
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, allow_nan=False) + "\n")
        f.flush()


def authenticate_refs():
    require(design.git("rev-parse", "HEAD") == BASELINE, "BLOCKED_BASELINE")
    require(design.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "BLOCKED_BRANCH")
    require(
        design.git("remote", "get-url", "origin")
        == "https://github.com/raphaelperrut/fabdem_sr_10m_saas_webservice.git",
        "BLOCKED_ORIGIN",
    )
    for ref in ("main", "origin/main", "v1.0.0^{}"):
        require(design.git("rev-parse", ref) == design.PROTECTED, "BLOCKED_PROTECTED_REF")
    return {
        k: design.git("rev-parse", k)
        for k in (
            "HEAD",
            "main",
            "origin/main",
            "origin/feature/hydrology-sr-v1.1",
            "v1.0.0",
            "v1.0.0^{}",
        )
    }


def verify_records(value, checked=None):
    """Authenticate every nested local identity, including source and Sentinel caches."""
    checked = {} if checked is None else checked
    if isinstance(value, dict):
        if {"path", "sha256"} <= value.keys():
            key = str(Path(value["path"]).resolve())
            if key not in checked:
                corpus.verify_identity(value)
                if "bytes" in value:
                    require(Path(key).stat().st_size == value["bytes"], "BLOCKED_FILE_SIZE")
                checked[key] = value["sha256"]
            require(checked[key] == value["sha256"], "BLOCKED_CONFLICTING_IDENTITY")
        for child in value.values():
            verify_records(child, checked)
    elif isinstance(value, list):
        for child in value:
            verify_records(child, checked)
    return checked


def check_normalization(norm):
    require(
        norm["input_mean"] == MEAN and norm["input_std"] == STD and norm["TARGET_SCALE_M"] == SCALE,
        "BLOCKED_FROZEN_NORMALIZATION",
    )


def validate_i08_metadata(metadata):
    """Validate the complete fixed I08 schema vocabulary without optional dependencies."""
    schema = design.metadata_schema()

    def validate(value, rule):
        if "$ref" in rule:
            rule = schema["$defs"][rule["$ref"].rsplit("/", 1)[1]]
        if "const" in rule:
            require(value == rule["const"], "BLOCKED_METADATA_CONST")
        types = {
            "object": dict,
            "array": list,
            "string": str,
            "integer": int,
            "number": (int, float),
        }
        if "type" in rule:
            require(isinstance(value, types[rule["type"]]), "BLOCKED_METADATA_TYPE")
        if isinstance(value, (int, float)):
            require(math.isfinite(value), "BLOCKED_METADATA_NONFINITE")
            for key, predicate in (
                ("minimum", lambda x: value >= x),
                ("maximum", lambda x: value <= x),
                ("exclusiveMinimum", lambda x: value > x),
            ):
                require(key not in rule or predicate(rule[key]), "BLOCKED_METADATA_RANGE")
        if "pattern" in rule:
            require(re.fullmatch(rule["pattern"], value) is not None, "BLOCKED_METADATA_HASH")
        if "minLength" in rule:
            require(len(value) >= rule["minLength"], "BLOCKED_METADATA_LENGTH")
        if isinstance(value, list):
            require(
                len(value) >= rule.get("minItems", 0)
                and len(value) <= rule.get("maxItems", math.inf),
                "BLOCKED_METADATA_ITEMS",
            )
            if rule.get("uniqueItems"):
                require(len(set(value)) == len(value), "BLOCKED_METADATA_DUPLICATES")
            for item in value:
                validate(item, rule.get("items", {}))

    require(set(metadata) == set(schema["required"]), "BLOCKED_METADATA_FIELDS")
    for key, rule in schema["properties"].items():
        validate(metadata[key], rule)
    require(metadata["selected_epoch"] <= metadata["epochs"], "BLOCKED_METADATA_EPOCH")
    ids = [set(metadata[k]) for k in ("train_block_ids", "dev_block_ids", "eval_block_ids")]
    require(all(not ids[i] & ids[j] for i in range(3) for j in range(i)), "BLOCKED_METADATA_SPLIT")
    return True


def check_unique_cores(patches, shards):
    for block in shards:
        ps = [p for p in patches if p["block_id"] == block["block_id"]]
        seen = np.zeros(block["grid"]["shape"], bool)
        for p in ps:
            c, r, c1, r1 = p["local_core"]
            require((c1 - c, r1 - r) == (128, 128), "BLOCKED_CORE_SHAPE")
            require(not seen[r:r1, c:c1].any(), "BLOCKED_DUPLICATE_CORE")
            seen[r:r1, c:c1] = True
        require(int(seen.sum()) == len(ps) * 128 * 128, "BLOCKED_CORE_UNION")


def authenticate_inputs(full=True):
    pointer = read(corpus.OUTPUT / "active_run.json")
    require(
        pointer["status"] == "READY" and Path(pointer["active_root"]).name == "run05",
        "BLOCKED_I09_CONTRACT_MISMATCH",
    )
    for key, expected in EXPECTED_HASHES.items():
        require(
            pointer[key]["sha256"] == expected and sha(pointer[key]["path"]) == expected,
            "BLOCKED_I09_CONTRACT_MISMATCH: " + key,
        )
    active = Path(pointer["active_root"])
    split = read(pointer["split"]["path"])
    norm = read(pointer["normalization"]["path"])
    config = read(pointer["training_config"]["path"])
    check_normalization(norm)
    patches = read(active / "patch_index.json")["patches"]
    shards = read(active / "shard_manifest.json")["shards"]
    require(len({p["id"] for p in patches}) == sum(COUNTS.values()), "BLOCKED_PATCH_IDS")
    for name, count in COUNTS.items():
        require(sum(p["split"] == name for p in patches) == count, "BLOCKED_PATCH_COUNT")
        require(len(split["membership"][name]) == corpus.QUOTAS[name], "BLOCKED_MEMBERSHIP")
        require(
            {p["block_id"] for p in patches if p["split"] == name}
            == set(split["membership"][name]),
            "BLOCKED_PATCH_MEMBERSHIP",
        )
    sets = [set(split["membership"][s]) for s in COUNTS]
    require(all(not sets[i] & sets[j] for i in range(3) for j in range(i)), "BLOCKED_SPLIT_OVERLAP")
    require(
        patches
        == corpus.patch_index(split["blocks"], design.Affine(*shards[0]["grid"]["transform"])),
        "BLOCKED_PATCH_INDEX",
    )
    leakage = corpus.leakage_audit(split["blocks"], split["geometry"])
    check_unique_cores(patches, shards)
    require(
        config["batch_size"] == 16
        and config["training_device"] == "cpu"
        and config["torch_threads"] == 1,
        "BLOCKED_FROZEN_CONFIG",
    )
    checked = {}
    if full:
        for name in (
            "proxy_corpus_manifest.json",
            "training_config_frozen.json",
            "evaluation_contract_frozen.json",
            "shard_manifest.json",
            "sentinel_asset_manifest.json",
            "sentinel_source_cache_manifest.json",
            "sentinel_item_manifest.json",
            "normalization_v1.json",
        ):
            verify_records(read(active / name), checked)
        for record in shards:
            arrays = corpus.load_shard(record, check_hash=False)
            require(
                read(record["grid_file"]["path"])["channel_order"] == list(design.ORDER),
                "BLOCKED_CHANNEL_ORDER",
            )
            corpus.check_shard(arrays, record["grid"])
            for key, a in arrays.items():
                require(
                    corpus.logical_hash(a) == record["files"][key]["logical_sha256"],
                    "BLOCKED_LOGICAL_HASH",
                )
    return {
        "pointer": pointer,
        "split": split,
        "norm": norm,
        "config": config,
        "patches": patches,
        "shards": shards,
        "leakage": leakage,
        "checked_files": len(checked),
    }


def assert_no_eval(root=OUTPUT):
    require(not list(root.glob("run*/eval_started.json")), "BLOCKED_M1_ALREADY_EVALUATED")


def checked_output(out):
    require(
        out.resolve().parent == OUTPUT.resolve() and out.name.startswith("run"),
        "BLOCKED_NON_DIAGNOSTIC_OUTPUT",
    )


def script_authentication(out):
    expected = read(out / "training_contract.json")["executed_script"]["sha256"]
    require(
        sha(__file__) == expected and sha(out / "executed_training_script.py") == expected,
        "BLOCKED_EXECUTED_SCRIPT_CHANGED",
    )
    verify_records(read(out / "training_contract.json")["operator_sources"])


def phase_prepare(out):
    checked_output(out)
    require((out / "manifest_before.json").exists(), "BLOCKED_MISSING_BEFORE_MANIFEST")
    corpus.exclusive([out / "prepare_started.json", out / "training_contract.json"])
    write(out / "prepare_started.json", {"utc": corpus.now(), "RESUME_SUPPORTED": False})
    assert_no_eval()
    refs = authenticate_refs()
    data = authenticate_inputs()
    snapshot = out / "executed_training_script.py"
    with snapshot.open("xb") as target, Path(__file__).open("rb") as source:
        shutil.copyfileobj(source, target)
    operators = [
        Path(corpus.__file__),
        Path(design.__file__),
        Path(science.__file__),
        ROOT / "src/dtm_sr/infrastructure/raster/sr_terrain_diagnostics.py",
    ]
    write(
        out / "training_contract.json",
        {
            "model_id": MODEL_ID,
            "training_baseline_commit": BASELINE,
            "training_commit_semantics": (
                "repository baseline; exact uncommitted training implementation "
                "authenticated by training_script_hash"
            ),
            "executed_script": identity(snapshot),
            "operator_sources": [identity(p) for p in operators],
            "config": data["config"],
            "hashes": EXPECTED_HASHES,
            "epoch_index": "zero based; permutation numpy default_rng(42+index)",
            "fixed_threads": {"torch": 1, "interop": 1, "OMP": 1, "MKL": 1, "OPENBLAS": 1},
            "RESUME_SUPPORTED": False,
            "drop_last": False,
            "device": "cpu",
            "structural_support": "full160 prediction context; existing S02 derived(90,300); "
            "only unique core128 centers aggregated; halo used only as stencil context",
            "coarse_support": (
                "global D3 phase; complete 3x3 cells wholly inside each eligible core; "
                "boundary partial cells excluded symmetrically for B0 and M1"
            ),
            "hydrology": (
                "same unique core centers; complete3x3; strict and q=.01/robust2q=.02; descriptive"
            ),
            "nonfinite": "block; never clip or replace",
            "production_change": False,
            "transfer_30_to_10": False,
            "refs": refs,
        },
    )
    write(
        out / "input_contract_authentication.json",
        {
            "I09_CONTRACT_AUTHENTICATED": True,
            "hashes": EXPECTED_HASHES,
            "checked_files": data["checked_files"],
            "leakage": data["leakage"],
            "core_overlap_pixels": 0,
            "patch_counts": COUNTS,
            "model_instantiated": False,
            "normalization_refit": False,
            "channel7_limitation": corpus.MASK_LIMITATION,
        },
    )


def setup_torch():
    import torch

    require(os.environ.get("PYTHONHASHSEED") == "42", "BLOCKED_PYTHONHASHSEED")
    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(42)
    torch.use_deterministic_algorithms(True)
    return torch


def new_model():
    import segmentation_models_pytorch as smp

    return smp.Unet(**ARCHITECTURE).cpu()


def parameter_hash(model):
    h = hashlib.sha256()
    for name, value in model.named_parameters():
        h.update(name.encode())
        h.update(corpus.logical_hash(value.detach().cpu().numpy()).encode())
    return h.hexdigest()


def finite_tensors(values):
    import torch

    return all(bool(torch.isfinite(v).all()) for v in values)


class PatchDataset:
    """Only frozen extraction/normalization; no augmentation or randomized transforms."""

    def __init__(self, data, split, out=None):
        self.patches = [p for p in data["patches"] if p["split"] == split]
        self.records = {r["block_id"]: r for r in data["shards"]}
        self.norm = data["norm"]
        self.split, self.out = split, out
        self.arrays = {}
        self.unlocked_hash = None
        self.accesses = []

    def __len__(self):
        return len(self.patches)

    def unlock(self):
        require(self.split == "PROXY_EVAL" and self.unlocked_hash is None, "BLOCKED_EVAL_UNLOCK")
        seal = read(self.out / "checkpoint_selection.json")
        verify_records(seal)
        require(seal["preselection_eval_forwards"] == 0, "BLOCKED_EVAL_LEAKAGE")
        self.unlocked_hash = seal["selected_checkpoint"]["sha256"]

    def __getitem__(self, index):
        if self.split == "PROXY_EVAL":
            require(self.unlocked_hash is not None, "BLOCKED_EVAL_LOCKED")
            require(index == len(self.accesses), "BLOCKED_EVAL_REPEAT_OR_ORDER")
        patch = self.patches[index]
        block = patch["block_id"]
        if block not in self.arrays:
            self.arrays[block] = corpus.load_shard(self.records[block], check_hash=False)
        x, y, valid = corpus.normalized_patch(self.arrays[block], patch, self.norm)
        self.accesses.append(index)
        return x, y[None], valid[None]


def train_order(dataset, epoch_index):
    require(0 <= epoch_index < 30, "BLOCKED_MAX_EPOCHS")
    return np.random.default_rng(42 + epoch_index).permutation(len(dataset)).tolist()


def order_hash(dataset, order):
    return hashlib.sha256(
        json.dumps([dataset.patches[i]["id"] for i in order], separators=(",", ":")).encode()
    ).hexdigest()


def batches(dataset, order, size=16):
    import torch

    require(size == 16, "BLOCKED_FROZEN_BATCH_FAILURE")
    for start in range(0, len(order), size):
        indices = order[start : start + size]
        items = [dataset[i] for i in indices]
        yield (
            indices,
            tuple(torch.from_numpy(np.stack([item[j] for item in items])) for j in range(3)),
        )


def core_loss(pred, target, valid):
    require(pred.shape == target.shape and pred.shape[-2:] == (160, 160), "BLOCKED_OUTPUT_SHAPE")
    p, y, mask = (v[..., 16:144, 16:144] for v in (pred, target, valid))
    require(bool(mask.any()), "BLOCKED_EMPTY_LOSS")
    require(finite_tensors([p[mask], y[mask]]), "BLOCKED_NONFINITE_LOSS_INPUT")
    return (p[mask] - y[mask]).abs().mean()


class Selection:
    def __init__(self):
        self.best = math.inf
        self.epoch = None
        self.stale = 0

    def update(self, epoch, metric):
        require(1 <= epoch <= 30 and math.isfinite(metric), "BLOCKED_DEV_METRIC")
        improved = metric < self.best
        if improved:
            self.best, self.epoch, self.stale = metric, epoch, 0
        else:
            self.stale += 1
        return improved

    @property
    def stop(self):
        return self.stale >= 5


def macro_mae(sums):
    require(bool(sums) and all(v[1] > 0 for v in sums.values()), "BLOCKED_EMPTY_DEV_BLOCK")
    return float(np.mean([v[0] / v[1] for v in sums.values()]))


def evaluate_dev(model, dataset):
    import torch

    require(dataset.split == "DEV", "BLOCKED_NON_DEV_SELECTION")
    model.eval()
    sums = defaultdict(lambda: [0.0, 0])
    with torch.no_grad():
        for indices, (x, y, valid) in batches(dataset, list(range(len(dataset)))):
            pred = model(x)
            require(pred.shape == y.shape and finite_tensors([pred]), "BLOCKED_DEV_PREDICTION")
            error = (pred - y).double().abs()[..., 16:144, 16:144]
            for j, index in enumerate(indices):
                block = dataset.patches[index]["block_id"]
                mask = valid[j, :, 16:144, 16:144]
                sums[block][0] += float(error[j][mask].sum())
                sums[block][1] += int(mask.sum())
    require(len(sums) == 8, "BLOCKED_DEV_BLOCKS")
    return macro_mae(sums), {k: {"MAE_norm": v[0] / v[1], "n": v[1]} for k, v in sums.items()}


class StepGuard:
    def __init__(self, out, optimizer, torch):
        self.out, self.optimizer, self.torch = out, optimizer, torch
        self.threads = (torch.get_num_threads(), torch.get_num_interop_threads())
        self.env = {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
        }
        self.steps = 0

    def step(self):
        assert_no_eval(self.out.parent)
        require(not (self.out / "checkpoint_selection.json").exists(), "BLOCKED_SELECTED_TRAINING")
        require(self.steps < 2280, "BLOCKED_MAX_STEPS")
        require(
            self.threads == (self.torch.get_num_threads(), self.torch.get_num_interop_threads())
            and self.env == {k: os.environ.get(k) for k in self.env},
            "BLOCKED_THREAD_CHANGE",
        )
        self.optimizer.step()
        self.steps += 1


def environment(torch):
    return {
        "utc": corpus.now(),
        "python": sys.version,
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "numpy": np.__version__,
        "torch": str(torch.__version__),
        "smp": importlib.metadata.version("segmentation-models-pytorch"),
        "torch_threads": torch.get_num_threads(),
        "interop_threads": torch.get_num_interop_threads(),
        "environment": {
            k: os.environ.get(k)
            for k in (
                "PYTHONHASHSEED",
                "OMP_NUM_THREADS",
                "MKL_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
            )
        },
        "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
        "device": "cpu",
    }


def metadata(data, out, epoch, steps, dev):
    contract = read(out / "training_contract.json")
    versions = read(out / "environment.json")
    base = {
        "model_id": MODEL_ID,
        "architecture": ARCHITECTURE,
        "training_commit": BASELINE,
        "training_script_hash": contract["executed_script"]["sha256"],
        "split_manifest_hash": EXPECTED_HASHES["split"],
        "source_dem_hash": design.SOURCE_HASH,
        "source_contract": {"native_scale": 0.01, "vertical_datum": "UNAUTHENTICATED"},
        "sentinel_contract": design.contracts()["spectral_contract"],
        "channel_order": list(design.ORDER),
        "spectral_scale": 0.0001,
        "ndvi_formula": "float32((nir-red)/(nir+red+1e-6))",
        "mask_semantics": "1_VALID_0_INVALID",
        "input_mean": MEAN,
        "input_std": STD,
        "target_definition": "NATIVE_TARGET_MINUS_BILINEAR_BASE",
        "TARGET_SCALE_M": SCALE,
        "target_unit": "METERS_BY_CONSTRUCTION",
        "composition": "B+R_pred_m",
        "loss": "L1_NORMALIZED_RESIDUAL_CORE128",
        "optimizer": "Adam",
        "learning_rate": 0.0001,
        "epochs": epoch,
        "selected_epoch": epoch,
        "selected_dev_mae": dev,
        "optimizer_state": "optimizer_state_dict in same checkpoint; matching selected epoch",
        "training_config": data["config"],
        "seed": 42,
        "library_versions": versions,
        "train_block_ids": data["split"]["membership"]["TRAIN"],
        "dev_block_ids": data["split"]["membership"]["DEV"],
        "eval_block_ids": data["split"]["membership"]["PROXY_EVAL"],
        "proxy_metrics": {"DEV_normalized_macro_MAE": dev, "EVAL": "LOCKED_NOT_RUN"},
        "known_limitations": [
            corpus.MASK_LIMITATION,
            "Proxy only; vertical datum unauthenticated; "
            "no real10m/reference/drainage/generalization claim",
        ],
        "training_supervision": "SCALE_RECURSIVE_3X_PROXY",
        "eval_claim": "PROXY_RECONSTRUCTION_ONLY",
    }
    validate_i08_metadata(base)
    return {
        **base,
        "training_baseline_commit": BASELINE,
        "training_commit_semantics": contract["training_commit_semantics"],
        "training_script_sha256": base["training_script_hash"],
        "corpus_manifest_hash": EXPECTED_HASHES["corpus"],
        "normalization_hash": EXPECTED_HASHES["normalization"],
        "training_config_hash": EXPECTED_HASHES["training_config"],
        "evaluation_contract_hash": EXPECTED_HASHES["evaluation_contract"],
        "optimizer_steps": steps,
        "epochs_executed": epoch,
        "TRAINED_CHECKPOINT": "EXPERIMENTAL_PROXY_ONLY",
    }


def save_checkpoint(path, payload):
    import torch

    checked_output(path.parent.parent)
    require(path.parent.name == "checkpoints", "BLOCKED_CHECKPOINT_DESTINATION")
    with path.open("xb") as f:
        torch.save(payload, f)
    return identity(path)


def phase_train(out):
    checked_output(out)
    corpus.exclusive([out / "train_started.json", out / "checkpoint_selection.json"])
    assert_no_eval()
    script_authentication(out)
    authenticate_refs()
    data = authenticate_inputs()
    write(out / "train_started.json", {"utc": corpus.now(), "RESUME_SUPPORTED": False})
    torch = setup_torch()
    write(out / "environment.json", environment(torch))
    model = new_model()
    initial_hash = parameter_hash(model)
    write(
        out / "initial_model_identity.json",
        {
            "parameters_sha256": initial_hash,
            "architecture": ARCHITECTURE,
            "init": "FROM_SCRATCH",
            "legacy_loaded": False,
            "parameters": sum(p.numel() for p in model.parameters()),
        },
    )
    optimizer = torch.optim.Adam(
        model.parameters(), lr=1e-4, betas=(0.9, 0.999), eps=1e-8, weight_decay=0
    )
    guard = StepGuard(out, optimizer, torch)
    train, dev = PatchDataset(data, "TRAIN"), PatchDataset(data, "DEV")
    locked_eval = PatchDataset(data, "PROXY_EVAL", out)
    selection, best_record = Selection(), None
    (out / "checkpoints").mkdir(exist_ok=False)
    start = time.monotonic()
    for epoch_index in range(30):
        epoch = epoch_index + 1
        epoch_start = time.monotonic()
        order = train_order(train, epoch_index)
        append(
            out / "epoch_order_hashes.jsonl",
            {
                "epoch": epoch,
                "epoch_index": epoch_index,
                "seed_epoch": 42 + epoch_index,
                "patch_count": len(order),
                "order_sha256": order_hash(train, order),
            },
        )
        model.train()
        losses, pixels, epoch_steps = [], 0, 0
        for indices, (x, y, valid) in batches(train, order):
            optimizer.zero_grad(set_to_none=True)
            pred = model(x)
            require(finite_tensors([pred]), "BLOCKED_NONFINITE_TRAIN_PREDICTION")
            loss = core_loss(pred, y, valid)
            require(finite_tensors([loss]), "BLOCKED_NONFINITE_LOSS")
            loss.backward()
            params = [p for p in model.parameters() if p.grad is not None]
            require(finite_tensors(p.grad for p in params), "BLOCKED_NONFINITE_GRADIENT")
            first = guard.steps == 0
            if first:
                before = [p.detach().clone() for p in params]
                gradient_norm = float(
                    torch.sqrt(sum(p.grad.double().square().sum() for p in params))
                )
            guard.step()
            require(finite_tensors(model.state_dict().values()), "BLOCKED_NONFINITE_PARAMETERS")
            require(
                finite_tensors(v for state in optimizer.state.values() for v in state.values()),
                "BLOCKED_NONFINITE_OPTIMIZER_STATE",
            )
            if first:
                changed = sum(
                    not torch.equal(a, p.detach()) for a, p in zip(before, params, strict=True)
                )
                require(changed > 0 and math.isfinite(gradient_norm), "BLOCKED_NO_PARAMETER_UPDATE")
                write(
                    out / "first_optimizer_step.json",
                    {
                        "loss": float(loss.detach()),
                        "global_grad_norm": gradient_norm,
                        "n_parameters_with_grad": len(params),
                        "n_parameters_changed": changed,
                        "n_scalar_parameters_with_grad": sum(p.numel() for p in params),
                        "step": guard.steps,
                    },
                )
                del before
            losses.append(float(loss.detach()))
            pixels += int(valid[..., 16:144, 16:144].sum())
            epoch_steps += 1
            append(
                out / "batch_progress.jsonl",
                {
                    "epoch": epoch,
                    "batch": epoch_steps,
                    "optimizer_step": guard.steps,
                    "loss": losses[-1],
                    "patches": len(indices),
                },
            )
        require(epoch_steps == 76 and pixels == 1201 * 128 * 128, "BLOCKED_INCOMPLETE_EPOCH")
        metric, block_metrics = evaluate_dev(model, dev)
        improved = selection.update(epoch, metric)
        if improved:
            md = metadata(data, out, epoch, guard.steps, metric)
            best_record = save_checkpoint(
                out / "checkpoints" / f"epoch{epoch:02d}.pt",
                {
                    "model_state_dict": model.state_dict(),
                    "optimizer_state_dict": optimizer.state_dict(),
                    "metadata": md,
                    "epoch": epoch,
                    "optimizer_steps": guard.steps,
                    "best_dev_metric": metric,
                    "parameter_sha256": parameter_hash(model),
                },
            )
        append(
            out / "dev_history.jsonl",
            {
                "epoch": epoch,
                "normalized_macro_MAE": metric,
                "blocks": block_metrics,
                "strict_improvement": improved,
                "best_epoch": selection.epoch,
                "nonimproving_epochs": selection.stale,
            },
        )
        row = {
            "epoch": epoch,
            "mean_batch_loss": float(np.mean(losses)),
            "valid_core_pixels": pixels,
            "epoch_steps": epoch_steps,
            "optimizer_steps": guard.steps,
            "learning_rate": optimizer.param_groups[0]["lr"],
            "epoch_seconds": time.monotonic() - epoch_start,
            "memory": corpus.memory_snapshot(),
            "parameters_finite": True,
            "gradients_finite": True,
            "DEV_macro_MAE": metric,
        }
        append(out / "training_history.jsonl", row)
        print(json.dumps(row), flush=True)
        if selection.stop:
            break
    require(best_record is not None and len(locked_eval.accesses) == 0, "BLOCKED_SELECTION")
    selected = out / "selected_checkpoint.pt"
    with selected.open("xb") as target, Path(best_record["path"]).open("rb") as source:
        shutil.copyfileobj(source, target)
    require(sha(selected) == best_record["sha256"], "BLOCKED_CHECKPOINT_COPY")
    write(
        out / "checkpoint_selection.json",
        {
            "selected_checkpoint": identity(selected),
            "best_checkpoint": best_record,
            "best_epoch": selection.epoch,
            "best_dev_normalized_MAE": selection.best,
            "epochs_executed": epoch,
            "optimizer_steps": guard.steps,
            "early_stopping": selection.stop,
            "stop_epoch": epoch,
            "stop_reason": "PATIENCE_5" if selection.stop else "MAX_EPOCHS_30",
            "training_seconds": time.monotonic() - start,
            "preselection_eval_forwards": 0,
            "selection_rule": "strict minimum DEV equal8 macroblock normalized MAE; earliest tie",
            "executed_script": identity(out / "executed_training_script.py"),
            "sealed_utc": corpus.now(),
        },
    )
    write(out / "selected_checkpoint.sha256", {"sha256": sha(selected)})


def error_stats(values):
    x = np.asarray(values, dtype=np.float64).ravel()
    require(x.size > 0 and np.isfinite(x).all(), "BLOCKED_NONFINITE_OR_EMPTY_METRIC")
    median = float(np.median(x))
    qs = np.percentile(x, [1, 5, 50, 95, 99])
    return dict(
        n=int(x.size),
        bias=float(x.mean()),
        MAE=float(np.abs(x).mean()),
        RMSE=float(np.sqrt(np.mean(x * x))),
        median_error=median,
        NMAD=float(1.4826 * np.median(np.abs(x - median))),
        **dict(zip(("P01", "P05", "P50", "P95", "P99"), qs.tolist(), strict=True)),
        max_abs=float(np.abs(x).max()),
        abs_exceedance_fraction={
            str(t): float((np.abs(x) > t).mean()) for t in (0.25, 0.5, 1, 2, 5, 10)
        },
    )


def residual_stats(values):
    x = np.asarray(values, dtype=np.float64)
    s = error_stats(x)
    return {
        **s,
        "mean": s["bias"],
        "mean_abs": s["MAE"],
        "std": float(x.std()),
        "RMS": s["RMSE"],
        "min": float(x.min()),
        "max": float(x.max()),
        "negative_fraction": float((x < 0).mean()),
        "zero_fraction": float((x == 0).mean()),
        "positive_fraction": float((x > 0).mean()),
        "abs_gt_50_count": int((np.abs(x) > 50).sum()),
    }


def relative_improvement(baseline, candidate):
    if baseline == 0:
        return 0.0 if candidate == 0 else None
    return (baseline - candidate) / baseline


def bootstrap(blocks):
    require(len(blocks) == 20, "BLOCKED_BOOTSTRAP_BLOCK_COUNT")
    indices = np.random.default_rng(42).integers(0, 20, size=(10000, 20))
    result = {
        "unit": "MACROBLOCK",
        "n": 20,
        "paired": True,
        "replicates": 10000,
        "seed": 42,
        "percentiles": [2.5, 97.5],
    }
    for metric in ("MAE", "RMSE"):
        diff = np.array([b["M1"][metric] - b["B0"][metric] for b in blocks])
        require(np.isfinite(diff).all(), "BLOCKED_NONFINITE_BOOTSTRAP")
        result[metric + "_difference_CI95"] = np.percentile(
            diff[indices].mean(1), [2.5, 97.5]
        ).tolist()
    return result


def accuracy_gate(blocks, boot):
    rel = [relative_improvement(b["B0"]["MAE"], b["M1"]["MAE"]) for b in blocks]
    n = sum(b["M1"]["MAE"] < b["B0"]["MAE"] for b in blocks)
    macro = {
        name: {m: float(np.mean([b[name][m] for b in blocks])) for m in ("MAE", "RMSE")}
        for name in ("B0", "M1")
    }
    median = float(np.median(rel)) if all(v is not None for v in rel) else None
    checks = {
        "macro_MAE": macro["M1"]["MAE"] < macro["B0"]["MAE"],
        "macro_RMSE": macro["M1"]["RMSE"] < macro["B0"]["RMSE"],
        "median_5percent": median is not None and median >= 0.05,
        "fraction_70percent": len(blocks) == 20 and n >= 14,
        "bootstrap_upper": boot["MAE_difference_CI95"][1] <= 0,
        "baseline_zero": all(v is not None for v in rel),
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "macro": macro,
        "median_relative_MAE_improvement": median,
        "improved_blocks": n,
        "fraction": n / len(blocks),
    }


def structural_gate(blocks):
    endpoints = {}
    for key in PRIMARY:
        if len(blocks) != 20 or any(key not in b or not b[key]["n"] for b in blocks):
            endpoints[key] = {"status": "NOT_ASSESSABLE"}
            continue
        b0, m1 = (math.fsum(b[key][name]["MAE"] for b in blocks) / 20 for name in ("B0", "M1"))
        require(math.isfinite(b0) and math.isfinite(m1), "BLOCKED_NONFINITE_STRUCTURE")
        regression = (m1 - b0) / b0 if b0 else (0 if m1 == 0 else None)
        endpoints[key] = {
            "B0_macro_MAE": b0,
            "M1_macro_MAE": m1,
            "regression_fraction": regression,
            "status": "PASS" if (m1 == 0 if b0 == 0 else m1 <= b0 * 1.02) else "FAIL",
        }
    statuses = [e["status"] for e in endpoints.values()]
    return {
        "status": "FAIL"
        if "FAIL" in statuses
        else ("NOT_ASSESSABLE" if "NOT_ASSESSABLE" in statuses else "PASS"),
        "endpoints": endpoints,
    }


def patch_surfaces(dataset, index, pred_norm):
    p = dataset.patches[index]
    block = p["block_id"]
    if block not in dataset.arrays:
        dataset.arrays[block] = corpus.load_shard(dataset.records[block], check_hash=False)
    arrays = dataset.arrays[block]
    c, r, c1, r1 = p["local_support"]
    base = np.array(arrays["inputs"][0, r:r1, c:c1], dtype=np.float64)
    truth = np.array(arrays["target"][r:r1, c:c1], dtype=np.float64)
    residual = np.asarray(pred_norm, dtype=np.float64) * SCALE
    require(
        np.isfinite(residual).all() and np.isfinite(truth).all() and np.isfinite(base).all(),
        "BLOCKED_NONFINITE_PHYSICAL_SURFACE",
    )
    return truth, base, base + residual, residual, arrays


def hydrology_core(z):
    patch = np.lib.stride_tricks.sliding_window_view(z, (3, 3))[15:143, 15:143]
    center = z[CORE]
    neighbors = patch.reshape(128, 128, 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    drop = center - neighbors.min(-1)
    relief = patch.max((-2, -1)) - patch.min((-2, -1))
    require(np.isfinite(patch).all(), "BLOCKED_NONFINITE_HYDROLOGY")
    return {
        "n": 128 * 128,
        "strict_pits": int((drop < 0).sum()),
        "strict_downslope": int((drop > 0).sum()),
        "flat_le_q": int((relief <= 0.01).sum()),
        "robust_pits_gt_2q": int((drop < -0.02).sum()),
        "robust_downslope_gt_2q": int((drop > 0.02).sum()),
        "ambiguous_abs_drop_le_2q": int((np.abs(drop) <= 0.02).sum()),
    }


def coarse_error(z, patch, coarse):
    c, r, _, _ = patch["local_support"]
    c0, r0, c1, r1 = patch["local_core"]
    # D3 phase is shard-origin aligned (macroblock size1065 divisible by3).
    cc, rr = 3 * math.ceil(c0 / 3), 3 * math.ceil(r0 / 3)
    ce, re = 3 * (c1 // 3), 3 * (r1 // 3)
    area = z[rr - r : re - r, cc - c : ce - c]
    h, w = area.shape
    means = area.reshape(h // 3, 3, w // 3, 3).mean((1, 3))
    return (means - coarse[rr // 3 : re // 3, cc // 3 : ce // 3]).ravel()


def analyze_predictions(dataset, predictions, structural=False):
    require(predictions.shape == (len(dataset), 160, 160), "BLOCKED_PREDICTION_COUNT")
    grouped = defaultdict(list)
    for index, p in enumerate(dataset.patches):
        grouped[p["block_id"]].append(index)
    elevation, structures, hydros, coarse_rows, residual_rows = [], [], [], [], []
    all_pred, all_target = [], []
    for block, indices in grouped.items():
        errors = {k: [] for k in ("B0", "M1")}
        coarse = {k: [] for k in ("B0", "M1")}
        st = {k: {"B0": [], "M1": []} for k in (*PRIMARY, *SECONDARY)}
        hydro = {k: defaultdict(int) for k in ("T_native", "B0", "M1")}
        rp, rt = [], []
        for index in indices:
            p = dataset.patches[index]
            truth, base, candidate, resid, arrays = patch_surfaces(
                dataset, index, predictions[index]
            )
            for key, surface in (("B0", base), ("M1", candidate)):
                errors[key].append((surface - truth)[CORE].ravel())
                if structural:
                    coarse[key].append(coarse_error(surface, p, arrays["coarse"]))
            rp.append(resid[CORE].ravel())
            rt.append((truth - base)[CORE].ravel())
            if structural:
                grid = dataset.records[block]["grid"]
                transform = design.Affine(*grid["transform"]) * design.Affine.translation(
                    *p["local_support"][:2]
                )
                patch_grid = {
                    "crs": grid["crs"],
                    "transform": list(transform)[:6],
                    "width": 160,
                    "height": 160,
                }
                attrs = {}
                for key, surface in (("T_native", truth), ("B0", base), ("M1", candidate)):
                    attrs[key], _ = science.derived(surface, patch_grid)
                    for name, count in hydrology_core(surface).items():
                        hydro[key][name] += count
                for key in st:
                    t = attrs["T_native"][key][CORE]
                    mask = np.ones(t.shape, bool)
                    if key == "aspect":
                        mask &= attrs["T_native"]["slope"][CORE] >= 2
                    for name in ("B0", "M1"):
                        a = attrs[name][key][CORE]
                        require(
                            np.isfinite(t[mask]).all() and np.isfinite(a[mask]).all(),
                            "BLOCKED_NONFINITE_STRUCTURAL_ENDPOINT",
                        )
                        diff = a - t
                        if key == "aspect":
                            diff = (diff + 180) % 360 - 180
                        st[key][name].append(diff[mask])
        e = {k: error_stats(np.concatenate(v)) for k, v in errors.items()}
        elevation.append(
            {
                "block_id": block,
                **e,
                "relative_MAE_improvement": relative_improvement(e["B0"]["MAE"], e["M1"]["MAE"]),
            }
        )
        pred, target = np.concatenate(rp), np.concatenate(rt)
        all_pred.append(pred)
        all_target.append(target)
        residual_rows.append(
            {
                "block_id": block,
                "predicted": residual_stats(pred),
                "target": residual_stats(target),
                "error": error_stats(pred - target),
            }
        )
        if structural:
            row = {"block_id": block}
            for key, values in st.items():
                joined = {n: np.concatenate(v) for n, v in values.items()}
                n = len(joined["B0"])
                row[key] = {
                    "n": n,
                    **({name: error_stats(v) for name, v in joined.items()} if n else {}),
                }
            structures.append(row)
            hydros.append(
                {
                    "block_id": block,
                    **{
                        k: {
                            **v,
                            "strict_pit_fraction": v["strict_pits"] / v["n"],
                            "strict_downslope_fraction": v["strict_downslope"] / v["n"],
                            "flat_fraction": v["flat_le_q"] / v["n"],
                            "robust_pit_fraction": v["robust_pits_gt_2q"] / v["n"],
                            "robust_downslope_fraction": v["robust_downslope_gt_2q"] / v["n"],
                        }
                        for k, v in hydro.items()
                    },
                }
            )
            coarse_rows.append(
                {
                    "block_id": block,
                    **{k: error_stats(np.concatenate(v)) for k, v in coarse.items()},
                }
            )
        print(json.dumps({"analyzed_block": block, "structural": structural}), flush=True)
    pred, target = np.concatenate(all_pred), np.concatenate(all_target)
    residuals = {
        "blocks": residual_rows,
        "pooled_label": "POOLED_DESCRIPTIVE_ONLY",
        "pooled_predicted": residual_stats(pred),
        "pooled_target": residual_stats(target),
        "pooled_error": error_stats(pred - target),
        "macro_predicted_mean_abs": float(
            np.mean([r["predicted"]["mean_abs"] for r in residual_rows])
        ),
        "macro_target_mean_abs": float(np.mean([r["target"]["mean_abs"] for r in residual_rows])),
    }
    return {
        "blocks": elevation,
        "structural": structures,
        "hydrology": hydros,
        "coarse_consistency": coarse_rows,
        "residuals": residuals,
    }


def phase_evaluate(out):
    checked_output(out)
    corpus.exclusive([out / "eval_started.json", out / "decision.json"])
    assert_no_eval()
    script_authentication(out)
    authenticate_refs()
    data = authenticate_inputs()
    seal = read(out / "checkpoint_selection.json")
    verify_records(seal)
    require(seal["preselection_eval_forwards"] == 0, "BLOCKED_EVAL_LEAKAGE")
    torch = setup_torch()
    model = new_model()
    checkpoint = torch.load(out / "selected_checkpoint.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["model_state_dict"], strict=True)
    require(finite_tensors(model.state_dict().values()), "BLOCKED_NONFINITE_CHECKPOINT")
    require(parameter_hash(model) == checkpoint["parameter_sha256"], "BLOCKED_PARAMETER_HASH")
    write(
        out / "eval_started.json",
        {
            "utc": corpus.now(),
            "checkpoint_selection": identity(out / "checkpoint_selection.json"),
            "selected_checkpoint": seal["selected_checkpoint"],
            "logical_evaluation": 1,
            "retraining_permanently_prohibited_for_M1": True,
        },
    )
    dataset = PatchDataset(data, "PROXY_EVAL", out)
    dataset.unlock()
    write(
        out / "eval_unlock.json",
        {
            "selected_sha256": dataset.unlocked_hash,
            "selection": identity(out / "checkpoint_selection.json"),
            "preselection_eval_forwards": 0,
            "utc": corpus.now(),
        },
    )
    pred_path = out / "eval_predictions_norm.npy"
    require(not pred_path.exists(), "BLOCKED_PREDICTION_OVERWRITE")
    predictions = np.lib.format.open_memmap(
        pred_path, mode="w+", dtype="float32", shape=(712, 160, 160)
    )
    model.eval()
    started, forwards = time.monotonic(), 0
    with torch.no_grad():
        for indices, (x, y, _valid) in batches(dataset, list(range(712))):
            pred = model(x)
            require(pred.shape == y.shape and finite_tensors([pred]), "BLOCKED_EVAL_PREDICTION")
            predictions[indices] = pred[:, 0].numpy()
            forwards += 1
            append(
                out / "eval_forward_log.jsonl",
                {"batch": forwards, "patch_ids": [dataset.patches[i]["id"] for i in indices]},
            )
    predictions.flush()
    require(dataset.accesses == list(range(712)) and forwards == 45, "BLOCKED_EVAL_PASS_COUNT")
    require(parameter_hash(model) == checkpoint["parameter_sha256"], "BLOCKED_EVAL_MODEL_MUTATION")
    write(
        out / "eval_forward_complete.json",
        {
            "logical_evaluations": 1,
            "batches": forwards,
            "patches": 712,
            "seconds": time.monotonic() - started,
            "predictions": identity(pred_path),
            "selected_parameter_sha256": checkpoint["parameter_sha256"],
        },
    )
    # No additional EVAL model forwards: all subsequent analyses consume saved predictions.
    metrics = analyze_predictions(dataset, predictions, structural=True)
    dev = PatchDataset(data, "DEV")
    dev_pred = np.empty((len(dev), 160, 160), np.float32)
    with torch.no_grad():
        for indices, (x, _y, _valid) in batches(dev, list(range(len(dev)))):
            p = model(x)
            require(finite_tensors([p]), "BLOCKED_DEV_FINAL_PREDICTION")
            dev_pred[indices] = p[:, 0].numpy()
    dev_metrics = analyze_predictions(dev, dev_pred)
    boot = bootstrap(metrics["blocks"])
    accuracy, structure = (
        accuracy_gate(metrics["blocks"], boot),
        structural_gate(metrics["structural"]),
    )
    write(
        out / "proxy_eval_metrics_by_block.json",
        {"blocks": metrics["blocks"], "unique_core_pixels": 712 * 128 * 128},
    )
    write(
        out / "proxy_eval_metrics.json",
        {
            "aggregation": "EQUAL_MACROBLOCK_20",
            "macro": accuracy["macro"],
            "B1_STATUS": "NOT_RUN_NOT_REQUIRED",
            "LEGACY_B2_STATUS": "NOT_RUN_NOT_REQUIRED_FOR_PROXY_GATE",
        },
    )
    write(out / "bootstrap.json", boot)
    write(
        out / "structural_metrics.json",
        {
            "operators": read(out / "training_contract.json")["structural_support"],
            "blocks": metrics["structural"],
            "gate": structure,
        },
    )
    write(
        out / "hydrology_proxy.json",
        {
            "status": "PROXY_HYDROLOGIC_CONSISTENCY_DESCRIPTIVE_ONLY",
            "thresholds_m": {"quantum": 0.01, "robust": 0.02},
            "blocks": metrics["hydrology"],
            "new_acceptance_gate": False,
            "drainage_accuracy_claim": False,
        },
    )
    write(
        out / "coarse_consistency.json",
        {
            "status": "DIAGNOSTIC_ONLY",
            "blocks": metrics["coarse_consistency"],
            "support": read(out / "training_contract.json")["coarse_support"],
        },
    )
    write(
        out / "residual_distributions.json",
        {
            "DEV": dev_metrics["residuals"],
            "PROXY_EVAL": metrics["residuals"],
            "clipping": False,
            "post50": False,
        },
    )
    passed = accuracy["status"] == "PASS" and structure["status"] == "PASS"
    write(out / "proxy_acceptance_gates.json", {"accuracy": accuracy, "structural": structure})
    md = checkpoint["metadata"]
    md.update(
        epochs_executed=seal["epochs_executed"],
        proxy_metrics={"DEV": dev_metrics["blocks"], "EVAL": accuracy["macro"]},
        selected_parameter_sha256=checkpoint["parameter_sha256"],
        selected_checkpoint_sha256=seal["selected_checkpoint"]["sha256"],
        i08_schema_validation=(
            "PASS on exact required-field projection; I10 provenance extensions explicit"
        ),
    )
    validate_i08_metadata({k: md[k] for k in design.metadata_schema()["required"]})
    write(out / "selected_checkpoint_metadata.json", md)
    decision = {
        "I09_CONTRACT_AUTHENTICATED": True,
        "TRAINING_STATUS": "COMPLETED",
        "MODEL_ID": MODEL_ID,
        "TRAINING_DEVICE": "cpu",
        "BATCH_SIZE": 16,
        "TRAIN_PATCHES": 1201,
        "DEV_PATCHES": 272,
        "EVAL_PATCHES": 712,
        "EPOCHS_EXECUTED": seal["epochs_executed"],
        "OPTIMIZER_STEPS": seal["optimizer_steps"],
        "EARLY_STOPPING": seal["early_stopping"],
        "BEST_EPOCH": seal["best_epoch"],
        "BEST_DEV_NORMALIZED_MAE": seal["best_dev_normalized_MAE"],
        "SELECTED_CHECKPOINT_SHA256": seal["selected_checkpoint"]["sha256"],
        "PROXY_EVAL_MODEL_EVALUATIONS": 1,
        "MACRO_MAE_B0": accuracy["macro"]["B0"]["MAE"],
        "MACRO_MAE_M1": accuracy["macro"]["M1"]["MAE"],
        "MACRO_RMSE_B0": accuracy["macro"]["B0"]["RMSE"],
        "MACRO_RMSE_M1": accuracy["macro"]["M1"]["RMSE"],
        "MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT": accuracy["median_relative_MAE_improvement"],
        "EVAL_BLOCKS_IMPROVED": f"{accuracy['improved_blocks']} / 20",
        "EVAL_BLOCK_IMPROVEMENT_FRACTION": accuracy["fraction"],
        "BOOTSTRAP_MAE_DIFF_CI95": boot["MAE_difference_CI95"],
        "BOOTSTRAP_RMSE_DIFF_CI95": boot["RMSE_difference_CI95"],
        "PROXY_ACCURACY_GATE": accuracy["status"],
        "PROXY_STRUCTURAL_GATE": structure["status"],
        "HYDROLOGY_PROXY": "PROXY_HYDROLOGIC_CONSISTENCY_DESCRIPTIVE_ONLY",
        "COARSE_CONSISTENCY": "DIAGNOSTIC_ONLY",
        "R_PRED_MEAN_ABS_M": metrics["residuals"]["macro_predicted_mean_abs"],
        "R_TARGET_MEAN_ABS_M": metrics["residuals"]["macro_target_mean_abs"],
        "CHANNEL7_LIMITATION": "DEGENERATE_ALL_VALID",
        "MODEL_RESULT": "PASS_PROXY_ONLY" if passed else "REJECT_PROXY",
        "TRAINED_CHECKPOINT": "EXPERIMENTAL_PROXY_ONLY",
        "PRODUCTION_CHANGE": False,
        "TRANSFER_30_TO_10_EXECUTED": False,
        "NEXT_STAGE": "S02_I11_TECHNICAL_30_TO_10_TRANSFER"
        if passed
        else "S02_I11_PROXY_TRAINING_DIAGNOSIS",
        "CLAIM_SCOPE": "SCALE_RECURSIVE_PROXY_TRAINING_AND_SEALED_EVALUATION_ONLY",
    }
    write(out / "decision.json", decision)
    print(json.dumps(decision), flush=True)


def phase_verify(out):
    checked_output(out)
    corpus.exclusive(
        [out / "artifact_audit.json", out / "manifest_after.json", OUTPUT / "active_run.json"]
    )
    refs = authenticate_refs()
    script_authentication(out)
    data = authenticate_inputs()
    before = read(out / "manifest_before.json")
    verify_records(before["protected_files"])
    seal = read(out / "checkpoint_selection.json")
    verify_records(seal)
    verify_records(read(out / "eval_forward_complete.json"))
    decision = read(out / "decision.json")
    require(
        decision["PROXY_EVAL_MODEL_EVALUATIONS"] == 1
        and decision["TRAINING_STATUS"] == "COMPLETED",
        "BLOCKED_INCOMPLETE_EVALUATION",
    )
    logs = [json.loads(line) for line in (out / "eval_forward_log.jsonl").read_text().splitlines()]
    require(
        [p for row in logs for p in row["patch_ids"]]
        == [p["id"] for p in data["patches"] if p["split"] == "PROXY_EVAL"],
        "BLOCKED_EVAL_COVERAGE",
    )
    require(sha(ROOT / "models/deepdem_model.ckpt") == design.CHECKPOINT, "BLOCKED_LEGACY_CHANGED")
    require(sha(design.SOURCE) == design.SOURCE_HASH, "BLOCKED_SOURCE_CHANGED")
    report = ROOT / "docs/V1_1_S02_FIRST_PROXY_TRAINING.md"
    require(report.exists(), "BLOCKED_MISSING_REPORT")
    write(
        out / "artifact_audit.json",
        {
            "status": "PASS",
            "protected_files_unchanged": len(before["protected_files"]),
            "I09_contract_authenticated": True,
            "EVAL_unique_patches": 712,
            "EVAL_unique_core_pixels": 712 * 128 * 128,
            "preselection_eval_forwards": 0,
            "logical_final_evaluations": 1,
            "legacy_preserved": True,
            "source_preserved": True,
            "production_changes": 0,
            "transfer_executed": False,
            "RESUME_SUPPORTED": False,
            "refs": refs,
        },
    )
    write(
        out / "manifest_after.json",
        {
            "refs": refs,
            "protected_files_verified": len(before["protected_files"]),
            "files": [identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
            "deliverables": [
                identity(p)
                for p in (Path(__file__), report, ROOT / "tests/unit/test_sr_proxy_training.py")
            ],
            "git_status_short": design.git("status", "--short"),
        },
    )
    write(
        OUTPUT / "active_run.json",
        {
            "status": "COMPLETED",
            "active_root": str(out.resolve()),
            "decision": identity(out / "decision.json"),
            "audit": identity(out / "artifact_audit.json"),
            "manifest_after": identity(out / "manifest_after.json"),
            "selected_checkpoint": seal["selected_checkpoint"],
        },
    )


PHASES = {
    "prepare": phase_prepare,
    "train": phase_train,
    "evaluate": phase_evaluate,
    "verify": phase_verify,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=(*PHASES, "all"), required=True)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT / "run01")
    args = parser.parse_args()
    try:
        for name in PHASES if args.phase == "all" else (args.phase,):
            PHASES[name](args.output_dir)
    except Exception as exc:
        failure = args.output_dir / f"blocked_{args.phase}.json"
        if args.output_dir.exists() and not failure.exists():
            status = (
                "BLOCKED_I09_CONTRACT_MISMATCH"
                if "I09_CONTRACT_MISMATCH" in str(exc)
                else "BLOCKED_TRAINING"
            )
            if args.phase == "train" and isinstance(exc, RuntimeError):
                status = "BLOCKED_FROZEN_BATCH_FAILURE"
            write(
                failure,
                {
                    "TRAINING_STATUS": status,
                    "MODEL_RESULT": "BLOCKED_TRAINING",
                    "phase": args.phase,
                    "reason": repr(exc),
                    "utc": corpus.now(),
                    "NEXT_STAGE": "S02_I10_TRAINING_REPAIR_REQUIRED",
                    "RESUME_SUPPORTED": False,
                },
            )
        raise


if __name__ == "__main__":
    main()
