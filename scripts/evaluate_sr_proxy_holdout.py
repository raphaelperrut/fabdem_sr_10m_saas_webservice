#!/usr/bin/env python3
"""I15: authenticate, preflight without decoding, execute once, verify bytes only.

No continuation entry point. A failure after the exclusive scientific receipt
requires a later explicit decision; this program cannot reopen that attempt.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import traceback
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402

import extend_sr_proxy_m2_horizon as horizon  # noqa: E402
import train_sr_proxy_m1 as m1  # noqa: E402
import train_sr_proxy_m2 as m2  # noqa: E402

ROOT = m1.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I15-one-shot-balanced-proxy-holdout/run01"
STORAGE = Path("D:/teste_fathom_SR/S02-I15/run01")
REPORT = ROOT / "docs/V1_1_S02_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION.md"
VALIDATION = OUT.parent / "synthetic_validation_receipt.json"
BASELINE = "bcc8c65f77fb8db69a9333456c87acc20f2f1d72"
M1_PATH = m2.M1_RUN / "selected_checkpoint.pt"
M2_PATH = horizon.STORAGE / "run01/selected_checkpoint.pt"
M2_SHA = "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
FINAL_SHA = "692a1741b567c96c94f7b8da2302549d964c01db237efa6fc1ed78ed93357d82"
CONFIG_SHA = "5c93e6a6e8820405107f0999267de16c4ff2f0bc6cbd5aceae66113eae61dc42"
FINAL_RUN = horizon.OUT / "run01"
GROUPS = ("FATHOM_AMAPA", "FATHOM_RS")
MODELS = ("B0", "M1", "M2")
CHANNELS = list(m1.design.ORDER)
GATES = (
    "G1_MACRO_MAE",
    "G2_MACRO_RMSE",
    "G3_MEDIAN_RELATIVE_MAE",
    "G4_BLOCK_WIN_FRACTION",
    "G5_BOOTSTRAP_CI",
    "G6_STRUCTURAL",
    "G7_BASELINE_ZERO",
)
INTEGRITY = {
    "OPTIMIZER_STEPS": 0,
    "OLD_EVAL_V2_NEW_FORWARDS": 0,
    "REFERENCE_VALUES_BLINDED": True,
    "REFERENCE_TRUTH_LOCK_STATUS": m2.REFERENCE_LOCK,
    "REFERENCE_USED_FOR_PROXY_HOLDOUT_EVALUATION": False,
    "PRODUCTION_CHANGE": False,
    "FATHOM_SCALE_REAPPLIED": False,
    "M1_STATUS": "REJECT_PROXY",
    "MODEL_SCOPE": "EXPERIMENTAL_PROXY_ONLY",
}
read, write, sha, identity, require = m1.read, m1.write, m1.sha, m1.identity, m1.require


def durable_receipt(path, value):
    encoded = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(encoded + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def authenticate_head():
    refs = {
        k: m1.design.git("rev-parse", k)
        for k in ("HEAD", "origin/" + m2.BRANCH, "main", "origin/main", "v1.0.0^{}")
    }
    require(refs["HEAD"] == refs["origin/" + m2.BRANCH] == BASELINE, "BLOCK_HEAD")
    require(m1.design.git("branch", "--show-current") == m2.BRANCH, "BLOCK_BRANCH")
    require(
        not m1.design.git("diff", "--name-only")
        and not m1.design.git("diff", "--cached", "--name-only"),
        "BLOCK_TRACKED_CHANGES",
    )
    require(
        all(refs[k] == m1.design.PROTECTED for k in ("main", "origin/main", "v1.0.0^{}")),
        "BLOCK_PROTECTED_REFS",
    )
    return refs


def config():
    return {
        "schema": "S02-I15-v1",
        "BASELINE_HEAD": BASELINE,
        "HOLDOUT_CANDIDATE_COUNT": 1,
        "M2_SELECTED_EPOCH": 49,
        "M2_SELECTED_GLOBAL_STEP": 3724,
        "M1_CHECKPOINT_SHA256": m2.M1_SHA,
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "contracts": {k: v[1] for k, v in m2.CONTRACTS.items()},
        "TARGET_SCALE_M": m1.SCALE,
        "channel_order": CHANNELS,
        "normalization_sha256": m1.EXPECTED_HASHES["normalization"],
        "geometry": {"support": 160, "core": 128, "halo": 16, "stride": 128},
        "TOTAL_MACROBLOCKS": 20,
        "AMAPA_MACROBLOCKS": 10,
        "RS_MACROBLOCKS": 10,
        "TOTAL_SHARDS": 20,
        "TOTAL_PATCHES": 850,
        "aggregation": "EQUAL_MACROBLOCK_WEIGHTED",
        "RMSE_aggregation": "arithmetic mean of the 20 block RMSEs (I10)",
        "geography_weights": [0.5, 0.5],
        "block_weight": 1 / 20,
        "composition": "float64(B_proxy)+float64(pred_norm)*TARGET_SCALE_M",
        "bootstrap": {
            "replicates": 10000,
            "seed": 42,
            "bit_generator": "PCG64",
            "strata": "10 Amapa + 10 RS with replacement per replicate",
            "paired": True,
            "CI": "percentile",
            "percentiles": [2.5, 97.5],
            "draw_order": "all Amapa draws then all RS draws; same indices both pairs",
        },
        "gates": {
            "G1": "M2_MAE<B0_MAE",
            "G2": "M2_RMSE<B0_RMSE",
            "G3": ">=0.05",
            "G4": ">=14/20",
            "G5": "CI_high<=0",
            "G6": "every structural macro MAE <= B0*1.02; exact zero baseline",
            "G7": "B0_MAE==0 implies M2_MAE==0 exactly",
        },
        "structural_operators": list(m1.PRIMARY),
        "device": "cpu",
        "batch_size": 1,
        "threads": 1,
        "eval_mode": True,
        "no_grad": True,
        "deterministic_algorithms": True,
        "M1_role": "SECONDARY_ONLY",
        "source_group_role": "DESCRIPTIVE_ONLY",
        **INTEGRITY,
    }


def validate_final(final, decision):
    require(decision["I14B_STATUS"] == "PASS", "BLOCK_I14B_STATUS")
    require(
        decision["M2_STATUS"] == "FINAL_DEV_SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION",
        "BLOCK_M2_STATUS",
    )
    require(final["HOLDOUT_CANDIDATE_COUNT"] == 1, "BLOCK_CANDIDATE_COUNT")
    require(
        (final["selected_epoch"], final["global_step"], final["DEV_selection_score"])
        == (49, 3724, 0.3983424814182913),
        "BLOCK_EPOCH49_IDENTITY",
    )
    require(final["checkpoint"]["sha256"] == M2_SHA, "BLOCK_M2_SHA")
    require(final["architecture"] == m1.ARCHITECTURE, "BLOCK_ARCHITECTURE")
    require(final["target_scale_m"] == m1.SCALE, "BLOCK_TARGET_SCALE")
    for name in ("corpus", "split", "normalization"):
        require(final[name + "_sha256"] == m1.EXPECTED_HASHES[name], "BLOCK_" + name)


def validate_payload(payload, name, extension):
    meta = payload["metadata"]
    require(meta["architecture"] == m1.ARCHITECTURE, "BLOCK_ARCHITECTURE")
    require(m1.finite_tensors(payload["model_state_dict"].values()), "BLOCK_NONFINITE_STATE")
    if name == "M1":
        m1.validate_i08_metadata({k: meta[k] for k in m1.design.metadata_schema()["required"]})
        for key, value in {
            "TARGET_SCALE_M": m1.SCALE,
            "input_mean": m1.MEAN,
            "input_std": m1.STD,
            "channel_order": CHANNELS,
            "target_unit": "METERS_BY_CONSTRUCTION",
            "spectral_scale": 0.0001,
            "mask_semantics": "1_VALID_0_INVALID",
            "normalization_hash": m1.EXPECTED_HASHES["normalization"],
            "corpus_manifest_hash": m1.EXPECTED_HASHES["corpus"],
            "split_manifest_hash": m1.EXPECTED_HASHES["split"],
        }.items():
            require(meta[key] == value, "BLOCK_M1_METADATA: " + key)
    else:
        require(
            (payload["epoch"], payload["global_step"], payload["DEV_selection_metric"])
            == (49, 3724, 0.3983424814182913),
            "BLOCK_EPOCH49_PAYLOAD",
        )
        require(
            meta["extension_config"] == extension and meta["extension_config_sha256"] == CONFIG_SHA,
            "BLOCK_EXTENSION_CONFIG",
        )
        require(meta["target_scale_m"] == m1.SCALE, "BLOCK_TARGET_SCALE")
        for key in ("corpus", "split", "normalization"):
            require(meta[key + "_sha256"] == m1.EXPECTED_HASHES[key], "BLOCK_M2_" + key)
        train = extension["training"]
        for key, value in {
            "input_mean": m1.MEAN,
            "input_std": m1.STD,
            "channel_order": CHANNELS,
            "TARGET_SCALE_M": m1.SCALE,
            "input_domain": (
                "I09 meters; Sentinel reflectance float32 scale0.0001 once; NDVI no clipping"
            ),
            "patch_geometry": {"support": 160, "core": 128, "halo": 16},
        }.items():
            require(train[key] == value, "BLOCK_M2_METADATA: " + key)


def load_models(extension):
    import torch

    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    models = {}
    checkpoints = (("M1", M1_PATH, m2.M1_SHA), ("M2", M2_PATH, M2_SHA))
    for name, path, expected in checkpoints:
        require(sha(path) == expected, "BLOCK_" + name + "_SHA")
    for name, path, _ in checkpoints:
        payload = torch.load(path, map_location="cpu", weights_only=True)
        validate_payload(payload, name, extension)
        model = m1.new_model()
        model.load_state_dict(payload["model_state_dict"], strict=True)
        model.requires_grad_(False)
        model.eval()
        require(all(not p.requires_grad for p in model.parameters()), "BLOCK_GRAD")
        models[name] = model
    m2.environment(torch)
    return models


def validate_inventory(blocks, shards, patches):
    require(len(blocks) == len(shards) == 20, "BLOCK_20_BLOCKS_SHARDS")
    require(
        Counter(b["source_group"] for b in blocks) == dict.fromkeys(GROUPS, 10), "BLOCK_10_PLUS_10"
    )
    ids = {b["qualified_id"] for b in blocks}
    require(len(ids) == 20 and ids == {s["qualified_id"] for s in shards}, "BLOCK_MEMBERSHIP")
    require(len(patches) == 850 and len({p["id"] for p in patches}) == 850, "BLOCK_850_PATCHES")
    require({p["block"] for p in patches} == ids, "BLOCK_PATCH_MEMBERSHIP")
    lookup = {b["qualified_id"]: b for b in blocks}
    shard_lookup = {s["qualified_id"]: s for s in shards}
    cores = {key: [] for key in ids}
    for p in patches:
        b = lookup[p["block"]]
        require(p["source_group"] == b["source_group"], "BLOCK_PATCH_GROUP")
        require(p["shard"] == shard_lookup[p["block"]]["shard"], "BLOCK_PATCH_SHARD")
        c, r, ce, re = p["support_bounds"]
        require(
            (ce - c, re - r) == (160, 160)
            and p["core_bounds"] == [c + 16, r + 16, c + 144, r + 144],
            "BLOCK_GEOMETRY",
        )
        bc, br, bce, bre = b["pixel_bounds"]
        require(bc <= c < ce <= bce and br <= r < re <= bre, "BLOCK_SUPPORT_BOUNDS")
        core = p["core_bounds"]
        for old in cores[p["block"]]:
            require(
                not (
                    core[0] < old[2] and old[0] < core[2] and core[1] < old[3] and old[1] < core[3]
                ),
                "BLOCK_CORE_OVERLAP",
            )
        cores[p["block"]].append(core)


def authenticate():
    """Only JSON, checkpoint state and file bytes. Never decode any holdout array."""
    authenticate_head()
    records, checked = m2.authenticate_contracts()
    for path, digest in (
        (M2_PATH, M2_SHA),
        (FINAL_RUN / "m2_final_dev_selected_checkpoint_manifest.json", FINAL_SHA),
        (FINAL_RUN / "m2_horizon_extension_config.json", CONFIG_SHA),
    ):
        require(sha(path) == digest, "BLOCK_FINAL_HASH: " + str(path))
        checked[str(path.resolve())] = digest
    final = read(FINAL_RUN / "m2_final_dev_selected_checkpoint_manifest.json")
    validate_final(final, read(FINAL_RUN / "decision.json"))
    manifest = read(m2.CONTRACTS["holdout_manifest"][0])
    norm = read(manifest["normalization"]["path"])
    m1.check_normalization(norm)
    blocks = read(m2.CONTRACTS["membership"][0])["blocks"]
    shards = read(m2.CONTRACTS["shards"][0])["shards"]
    patch_manifest = read(m2.CONTRACTS["patches"][0])
    require(all(patch_manifest[k] == v for k, v in config()["geometry"].items()), "BLOCK_GEOMETRY")
    patches = patch_manifest["patches"]
    validate_inventory(blocks, shards, patches)
    for s in shards:
        grid = read(s["grid"]["path"])
        require(
            grid["channel_order"] == CHANNELS
            and grid["FATHOM_SCALE_APPLICATION_COUNT"] == 1
            and grid["FATHOM_VALUE_DOMAIN"] == "METERS"
            and grid["Sentinel_scale_once"] == 0.0001,
            "BLOCK_GRID_CONTRACT",
        )
    return {
        "records": records,
        "checked": checked,
        "blocks": blocks,
        "shards": shards,
        "patches": patches,
        "norm": norm,
        "extension": read(FINAL_RUN / "m2_horizon_extension_config.json"),
    }


def snapshot(paths):
    return m2.preserved(str(p) for p in sorted({Path(p).resolve() for p in paths}))


def preservation_paths(context):
    paths = set(context["checked"])
    paths.update(r["path"] for r in context["records"].values())
    for folder in (ROOT / "scripts", ROOT / "src", ROOT / "tests"):
        paths.update(str(p) for p in folder.rglob("*.py"))
    # Historical diagnostics and production are protected by bytes AND mtime.
    paths.update(
        str(p)
        for p in (ROOT / "outputs/diagnostics").rglob("*")
        if p.is_file() and OUT.parent not in p.parents
    )
    paths.update(str(p) for p in (ROOT / "models").rglob("*") if p.is_file())
    paths.add(str(ROOT / "pyproject.toml"))
    return paths


def assert_unused(out=OUT, storage=STORAGE):
    for root in (out, storage):
        for name in (
            "scientific_attempt.json",
            "consumption_receipt.json",
            "decision.json",
            "failure_receipt.json",
            "final_seal.json",
        ):
            require(not (root / name).exists(), "BLOCK_SECOND_SCIENTIFIC_EXECUTION")


def run_checks():
    tests = [
        "test_sr_retraining_design.py",
        "test_sr_proxy_corpus_build.py",
        "test_sr_proxy_training.py",
        "test_sr_proxy_m1_diagnosis.py",
        "test_sr_proxy_relative_mae_errata.py",
        "test_sr_proxy_m2_loss_design.py",
        "test_sr_new_proxy_holdout.py",
        "test_sr_multisource_holdout_design.py",
        "test_sr_source_acquisition.py",
        "test_sr_balanced_multisource_holdout_build.py",
        "test_sr_proxy_m2_training.py",
        "test_sr_proxy_m2_horizon_extension.py",
        "test_sr_proxy_holdout_evaluation.py",
    ]
    # Two historical tests pin their original committed HEAD. Their files stay untouched.
    deselect = [
        "tests/unit/test_sr_proxy_m2_training.py::test_baseline_head_and_local_origin",
        "tests/unit/test_sr_proxy_m2_horizon_extension.py::test_current_head_and_parent_frozen_metadata",
    ]
    (ROOT / ".pytest_cache").mkdir(exist_ok=True)
    test_temp = tempfile.mkdtemp(prefix="i15-validation-", dir=ROOT / ".pytest_cache")
    commands = [
        [sys.executable, "-m", "ruff", "check", "scripts", "tests/unit", "src"],
        [sys.executable, "-m", "ruff", "format", "--check", "scripts", "tests/unit", "src"],
        ["git", "diff", "--check"],
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--no-cov",
            "--basetemp=" + test_temp,
            *["tests/unit/" + t for t in tests],
            *["--deselect=" + t for t in deselect],
        ],
    ]
    results = []
    for command in commands:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        results.append(
            {
                "command": command,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
        print(json.dumps({"validation": command[:5], "returncode": result.returncode}), flush=True)
        require(result.returncode == 0, "BLOCK_VALIDATION: " + result.stdout + result.stderr)
    return {"status": "PASS", "commands": results, "historical_HEAD_tests_deselected": deselect}


def preflight():
    assert_unused()
    require(not OUT.exists() and not STORAGE.exists() and not REPORT.exists(), "BLOCK_RUN_EXISTS")
    context = authenticate()
    # Construct and strictly load models; deliberately no synthetic or real forward here.
    models = load_models(context["extension"])
    environment = m2.environment(__import__("torch"))
    del models
    validation = read(VALIDATION)
    require(validation["status"] == "PASS", "BLOCK_SYNTHETIC_VALIDATION")
    m2.verify_preserved(validation["code_and_tests"])
    before = snapshot(preservation_paths(context))
    OUT.mkdir(parents=True, exist_ok=False)
    STORAGE.mkdir(parents=True, exist_ok=False)
    write(OUT / "evaluation_config.json", config())
    write(OUT / "validation_before_open.json", validation)
    write(OUT / "preservation_before.json", before)
    write(
        OUT / "preflight_receipt.json",
        {
            "READY_FOR_ONE_SHOT": True,
            "timestamp": m2.timestamps(),
            "CODE_HEAD": BASELINE,
            "EVALUATION_CONFIG_SHA256": sha(OUT / "evaluation_config.json"),
            "config": identity(OUT / "evaluation_config.json"),
            "preservation": identity(OUT / "preservation_before.json"),
            "validation": identity(OUT / "validation_before_open.json"),
            "TARGET_ARRAY_DECODES": 0,
            "MODEL_FORWARDS": 0,
            "B0_METRICS": 0,
            "TOTAL_MACROBLOCKS": 20,
            "AMAPA_MACROBLOCKS": 10,
            "RS_MACROBLOCKS": 10,
            "TOTAL_SHARDS": 20,
            "TOTAL_PATCHES": 850,
            "environment": environment,
            **INTEGRITY,
        },
    )
    return read(OUT / "preflight_receipt.json")


def validate_synthetic():
    assert_unused()
    require(not VALIDATION.exists(), "BLOCK_VALIDATION_RECEIPT_EXISTS")
    validation = run_checks()
    validation["code_and_tests"] = snapshot(
        p for folder in ("scripts", "src", "tests") for p in (ROOT / folder).rglob("*.py")
    )
    validation["timestamp"] = m2.timestamps()
    VALIDATION.parent.mkdir(parents=True, exist_ok=True)
    write(VALIDATION, validation)
    return {"SYNTHETIC_VALIDATION": "PASS", "receipt": identity(VALIDATION)}


def stratified_indices(blocks):
    require(len(blocks) == 20, "BLOCK_BOOTSTRAP_COUNT")
    rng = np.random.Generator(np.random.PCG64(42))
    strata = []
    for group in GROUPS:
        pool = np.array([i for i, b in enumerate(blocks) if b["source_group"] == group])
        require(len(pool) == 10, "BLOCK_BOOTSTRAP_STRATA")
        strata.append(pool[rng.integers(0, 10, size=(10000, 10))])
    return np.concatenate(strata, axis=1)


def bootstrap(blocks):
    indices = stratified_indices(blocks)
    result = dict(config()["bootstrap"])
    result["indices_sha256"] = hashlib.sha256(indices.astype("<i8").tobytes()).hexdigest()
    for other in ("B0", "M1"):
        diff = np.array([b["M2"]["MAE"] - b[other]["MAE"] for b in blocks])
        require(np.isfinite(diff).all(), "BLOCK_BOOTSTRAP_NONFINITE")
        low, high = np.percentile(diff[indices].mean(axis=1), [2.5, 97.5], method="linear")
        result["M2_MINUS_" + other] = {
            "mean": float(diff.mean()),
            "CI95_LOW": float(low),
            "CI95_HIGH": float(high),
            "role": "PRIMARY" if other == "B0" else "SECONDARY_DESCRIPTIVE",
        }
    return result


def relative_values(blocks, name):
    # Baseline-zero failure is an independent gate. Median always includes 20 values.
    return [
        0.0 if b["B0"]["MAE"] == 0 else m1.relative_improvement(b["B0"]["MAE"], b[name]["MAE"])
        for b in blocks
    ]


def macro_metrics(blocks):
    return {
        name: {
            metric: float(np.mean([b[name][metric] for b in blocks])) for metric in ("MAE", "RMSE")
        }
        for name in MODELS
    }


def structural_summary(blocks):
    result = {}
    for metric in m1.PRIMARY:
        values = {
            name: math.fsum(b["structural"][metric][name] for b in blocks) / len(blocks)
            for name in MODELS
        }
        require(all(math.isfinite(v) and v >= 0 for v in values.values()), "BLOCK_STRUCTURE")
        b0, candidate = values["B0"], values["M2"]
        change = (candidate - b0) / b0 if b0 else (0.0 if candidate == 0 else None)
        result[metric] = {
            **values,
            "M2_vs_B0_relative_change": change,
            "gate_threshold": 0.02,
            "gate_result": candidate <= b0 * 1.02 if b0 else candidate == 0,
        }
    return result


def gate_decision(blocks, boot):
    require(len(blocks) == 20, "BLOCK_GATE_BLOCK_COUNT")
    macro = macro_metrics(blocks)
    structure = structural_summary(blocks)
    median = float(np.median(relative_values(blocks, "M2")))
    wins = sum(b["M2"]["MAE"] < b["B0"]["MAE"] for b in blocks)
    gates = {
        GATES[0]: macro["M2"]["MAE"] < macro["B0"]["MAE"],
        GATES[1]: macro["M2"]["RMSE"] < macro["B0"]["RMSE"],
        GATES[2]: median >= 0.05,
        GATES[3]: wins >= 14,
        GATES[4]: boot["M2_MINUS_B0"]["CI95_HIGH"] <= 0,
        GATES[5]: all(s["gate_result"] for s in structure.values()),
        GATES[6]: all(b["M2"]["MAE"] == 0 for b in blocks if b["B0"]["MAE"] == 0),
    }
    return {
        "macro": macro,
        "structural": structure,
        "gates": gates,
        "MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT_M2_VS_B0": median,
        "M2_IMPROVED_BLOCK_COUNT": wins,
        "M2_IMPROVED_BLOCK_FRACTION": wins / 20,
        "ALL_FROZEN_GATES_PASS": all(gates.values()),
        "M2_PROXY_DECISION": "ACCEPT_PROXY" if all(gates.values()) else "REJECT_PROXY",
    }


def compose(base, pred_norm):
    return np.asarray(base, dtype=np.float64) + np.asarray(pred_norm, dtype=np.float64) * m1.SCALE


def forward_pair(models, x):
    import torch

    batch = torch.from_numpy(np.ascontiguousarray(x[None]))
    digest = m1.corpus.logical_hash(batch.numpy())
    predictions, digests = {}, {}
    with torch.no_grad():
        for name in ("M1", "M2"):
            model = models[name]
            require(not any(v.training for v in model.modules()), "BLOCK_EVAL_MODE")
            require(
                not torch.is_grad_enabled() and batch.device.type == "cpu", "BLOCK_FORWARD_MODE"
            )
            digests[name] = m1.corpus.logical_hash(batch.numpy())
            require(digests[name] == digest, "BLOCK_INPUT_MUTATED")
            pred = model(batch)
            require(
                pred.shape == (1, 1, 160, 160)
                and not pred.requires_grad
                and bool(torch.isfinite(pred).all()),
                "BLOCK_FORWARD_OUTPUT",
            )
            predictions[name] = pred[0, 0].cpu().numpy().copy()
            require(m1.corpus.logical_hash(batch.numpy()) == digest, "BLOCK_INPUT_MUTATED")
    return predictions, digests


def patch_arrays(arrays, patch, block, norm):
    bc, br = block["pixel_bounds"][:2]
    c, r, ce, re = patch["support_bounds"]
    local = {"local_support": [c - bc, r - br, ce - bc, re - br]}
    # I09 normalization is reused verbatim, including binary channel7 and invalid fill.
    x, _, valid = m1.corpus.normalized_patch(arrays, local, norm)
    truth = np.array(arrays["target"][r - br : re - br, c - bc : ce - bc], dtype=np.float64)
    base = np.array(arrays["inputs"][0, r - br : re - br, c - bc : ce - bc], dtype=np.float64)
    return x, valid, truth, base, local


def metric_sums(error, valid):
    selected = error[m1.CORE][valid[m1.CORE]]
    require(selected.size > 0 and np.isfinite(selected).all(), "BLOCK_EMPTY_OR_NONFINITE")
    return [float(np.abs(selected).sum()), float(np.square(selected).sum()), int(selected.size)]


def sums_metrics(sums):
    absolute, squared, n = sums
    return {"MAE": float(absolute / n), "RMSE": math.sqrt(squared / n), "n_valid": int(n)}


def patch_structures(truth, surfaces, valid, grid):
    attrs = {"T_native": m1.science.derived(truth, grid)[0]}
    attrs.update({k: m1.science.derived(z, grid)[0] for k, z in surfaces.items()})
    result = {}
    for metric in m1.PRIMARY:
        t = attrs["T_native"][metric][m1.CORE]
        mask = valid[m1.CORE]
        require(np.isfinite(t[mask]).all(), "BLOCK_STRUCTURAL_STENCIL")
        result[metric] = {}
        for name in MODELS:
            a = attrs[name][metric][m1.CORE]
            require(np.isfinite(a[mask]).all(), "BLOCK_STRUCTURAL_STENCIL")
            result[metric][name] = [float(np.abs(a[mask] - t[mask]).sum()), int(mask.sum())]
    return result


def evaluate(context, models, counters):
    blocks = []
    visited_indices = []
    for block in context["blocks"]:
        key = block["qualified_id"]
        record = next(s for s in context["shards"] if s["qualified_id"] == key)
        grid_meta = read(record["grid"]["path"])
        raw = {
            k: np.load(v["path"], mmap_mode="r", allow_pickle=False)
            for k, v in record["files"].items()
        }
        for k, array in raw.items():
            require(
                list(array.shape) == record["files"][k]["shape"]
                and array.dtype.str == record["files"][k]["dtype"],
                "BLOCK_ARRAY_METADATA",
            )
        arrays = {
            "inputs": np.stack([raw[k] for k in CHANNELS]),
            "target": raw["T_native"],
            "residual": raw["R_target_m"],
            "valid": raw["proxy_valid"],
        }
        sums = {k: np.zeros(3, dtype=np.float64) for k in MODELS}
        structural = {metric: {k: np.zeros(2) for k in MODELS} for metric in m1.PRIMARY}
        audits = []
        folder = STORAGE / hashlib.sha256(key.encode()).hexdigest()
        folder.mkdir(exist_ok=False)
        indexed = [(i, p) for i, p in enumerate(context["patches"]) if p["block"] == key]
        pred_files = {
            name: np.lib.format.open_memmap(
                folder / (name + "_pred_norm.npy"),
                mode="w+",
                dtype="<f4",
                shape=(len(indexed), 160, 160),
            )
            for name in ("M1", "M2")
        }
        for j, (index, patch) in enumerate(indexed):
            require(index == len(visited_indices), "BLOCK_PATCH_ORDER")
            visited_indices.append(index)
            x, valid, truth, base, local = patch_arrays(arrays, patch, block, context["norm"])
            # Count actual completed calls, including a model succeeding before its pair fails.
            wrapped = {name: CountedModel(model, name, counters) for name, model in models.items()}
            predictions, digests = forward_pair(wrapped, x)
            surfaces = {"B0": base, **{k: compose(base, p) for k, p in predictions.items()}}
            for name, surface in surfaces.items():
                sums[name] += metric_sums(surface - truth, valid)
                if name != "B0":
                    pred_files[name][j] = predictions[name]
                    pred_files[name].flush()
            transform = m1.design.Affine(*grid_meta["transform"]) * m1.design.Affine.translation(
                *local["local_support"][:2]
            )
            grid = {
                "crs": grid_meta["CRS"],
                "transform": list(transform)[:6],
                "width": 160,
                "height": 160,
            }
            attrs = patch_structures(truth, surfaces, valid, grid)
            for metric in m1.PRIMARY:
                for name in MODELS:
                    structural[metric][name] += attrs[metric][name]
            audits.append(
                {
                    "patch_index": index,
                    "patch_id": patch["id"],
                    "prediction_row": j,
                    "input_digests": digests,
                    "valid_sha256": m1.corpus.logical_hash(valid),
                    "support_bounds": patch["support_bounds"],
                    "core_bounds": patch["core_bounds"],
                    "n_valid": int(valid[m1.CORE].sum()),
                }
            )
            # Append-only journal makes partial counters and completed patches auditable.
            m1.append(STORAGE / "forward_journal.jsonl", {"patch_index": index, **counters})
        for prediction in pred_files.values():
            prediction.flush()
        pred_files.clear()
        row = {
            "block_id": key,
            "source_group": block["source_group"],
            **{name: sums_metrics(s) for name, s in sums.items()},
            "structural": {
                metric: {name: float(s[0] / s[1]) for name, s in values.items()}
                for metric, values in structural.items()
            },
        }
        row.update(
            n_valid=row["B0"]["n_valid"],
            baseline_zero_flag=row["B0"]["MAE"] == 0,
            relative_M2_vs_B0=0.0
            if row["B0"]["MAE"] == 0
            else m1.relative_improvement(row["B0"]["MAE"], row["M2"]["MAE"]),
            M2_improved_vs_B0=row["M2"]["MAE"] < row["B0"]["MAE"],
            M2_minus_M1_MAE=row["M2"]["MAE"] - row["M1"]["MAE"],
        )
        write(folder / "block_metrics.json", row)
        write(folder / "patch_audit.json", audits)
        write(
            folder / "block_receipt.json",
            {
                "block_id": key,
                "source_shard": record,
                "counters": dict(counters),
                "files": snapshot(p for p in folder.iterdir() if p.is_file()),
            },
        )
        blocks.append(row)
        print(json.dumps({"completed_block": key, "patches": len(indexed), **counters}), flush=True)
        del raw, arrays
    return blocks


class CountedModel:
    def __init__(self, model, name, counters):
        self.model, self.name, self.counters = model, name, counters

    def modules(self):
        return self.model.modules()

    def __call__(self, batch):
        # Increment before entering the actual forward, so partial failing calls count too.
        self.counters[self.name + "_NEW_HOLDOUT_FORWARDS"] += 1
        return self.model(batch)


def build_decision(blocks, counters):
    boot = bootstrap(blocks)
    result = gate_decision(blocks, boot)
    macro = result["macro"]
    result.update(
        I15_STATUS="PASS",
        BASELINE_HEAD=BASELINE,
        M1_CHECKPOINT_SHA256=m2.M1_SHA,
        M2_CHECKPOINT_SHA256=M2_SHA,
        M2_SELECTED_EPOCH=49,
        M2_SELECTED_GLOBAL_STEP=3724,
        HOLDOUT_CANDIDATE_COUNT=1,
        I15_SCIENTIFIC_ATTEMPT=1,
        TOTAL_MACROBLOCKS=20,
        AMAPA_MACROBLOCKS=10,
        RS_MACROBLOCKS=10,
        TOTAL_SHARDS=20,
        TOTAL_PATCHES=850,
        bootstrap=boot,
        holdout_hashes={k: v[1] for k, v in m2.CONTRACTS.items()},
        NEW_HOLDOUT_STATUS="CONSUMED_BY_I15",
        FIRST_HOLDOUT_EVALUATION_STAGE="S02-I15",
        M2_MINUS_B0_MACRO_MAE=macro["M2"]["MAE"] - macro["B0"]["MAE"],
        M2_MINUS_M1_MACRO_MAE=macro["M2"]["MAE"] - macro["M1"]["MAE"],
        M2_MINUS_M1_MACRO_RMSE=macro["M2"]["RMSE"] - macro["M1"]["RMSE"],
        M2_IMPROVED_BLOCK_COUNT_VS_M1=sum(b["M2"]["MAE"] < b["M1"]["MAE"] for b in blocks),
        M1_secondary={
            "macro": macro["M1"],
            "role": "SECONDARY_ONLY",
            "historical_status": "REJECT_PROXY",
            "median_relative_MAE_vs_B0": float(np.median(relative_values(blocks, "M1"))),
            "improved_block_count": sum(b["M1"]["MAE"] < b["B0"]["MAE"] for b in blocks),
            "improved_block_fraction": sum(b["M1"]["MAE"] < b["B0"]["MAE"] for b in blocks) / 20,
            "baseline_zero_pass": all(b["M1"]["MAE"] == 0 for b in blocks if b["B0"]["MAE"] == 0),
        },
        **INTEGRITY,
        **counters,
    )
    result.update(BOOTSTRAP_REPLICATES=10000, BOOTSTRAP_SEED=42, BOOTSTRAP_BIT_GENERATOR="PCG64")
    for other in ("B0", "M1"):
        for endpoint in ("LOW", "HIGH"):
            result[f"M2_MINUS_{other}_MAE_CI95_{endpoint}"] = boot[f"M2_MINUS_{other}"][
                f"CI95_{endpoint}"
            ]
    for name in MODELS:
        for metric in ("MAE", "RMSE"):
            result[f"MACRO_{metric}_{name}"] = macro[name][metric]
    source_groups = {}
    for group in GROUPS:
        subset = [b for b in blocks if b["source_group"] == group]
        means = macro_metrics(subset)
        base, candidate = means["B0"]["MAE"], means["M2"]["MAE"]
        source_groups[group] = {
            "role": "DESCRIPTIVE_ONLY",
            "macro": means,
            "M2_MINUS_B0_MAE": candidate - base,
            "M2_MINUS_B0_RELATIVE_MAE": (candidate - base) / base if base else None,
            "M2_MINUS_M1_MAE": candidate - means["M1"]["MAE"],
            "M2_MINUS_M1_RMSE": means["M2"]["RMSE"] - means["M1"]["RMSE"],
            "M2_MINUS_B0_RMSE": means["M2"]["RMSE"] - means["B0"]["RMSE"],
            "M2_WINS_VS_B0": sum(b["M2"]["MAE"] < b["B0"]["MAE"] for b in subset),
            "M2_WIN_FRACTION_VS_B0": sum(b["M2"]["MAE"] < b["B0"]["MAE"] for b in subset) / 10,
        }
    result["source_groups"] = source_groups
    for group, short in zip(GROUPS, ("AMAPA", "RS"), strict=True):
        for name in MODELS:
            for metric in ("MAE", "RMSE"):
                result[f"{short}_MACRO_{metric}_{name}"] = source_groups[group]["macro"][name][
                    metric
                ]
        result[short + "_M2_WINS_VS_B0"] = source_groups[group]["M2_WINS_VS_B0"]
    result["SOURCE_HETEROGENEITY_OPPOSITE_MAE_DIRECTIONS"] = (
        source_groups[GROUPS[0]]["M2_MINUS_B0_MAE"] * source_groups[GROUPS[1]]["M2_MINUS_B0_MAE"]
        < 0
    )
    result["NEXT_STAGE"] = (
        "S02_I16_REAL_30_TO_10_TRANSFER_AND_HYDROLOGICAL_CONDITIONING"
        if result["ALL_FROZEN_GATES_PASS"]
        else "S02_POST_I15_FAILURE_DIAGNOSIS"
    )
    return result


def write_tables(blocks, decision):
    rows = []
    for b in blocks:
        rows.append(
            {
                k: b[k]
                for k in (
                    "block_id",
                    "source_group",
                    "n_valid",
                    "relative_M2_vs_B0",
                    "M2_improved_vs_B0",
                    "M2_minus_M1_MAE",
                    "baseline_zero_flag",
                )
            }
            | {f"{metric}_{name}": b[name][metric] for metric in ("MAE", "RMSE") for name in MODELS}
        )
    with (OUT / "macroblock_results.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    structure = [
        {
            "metric": metric,
            **{name + "_macro_error": values[name] for name in MODELS},
            "M2_vs_B0_relative_change": values["M2_vs_B0_relative_change"],
            "gate_threshold": 0.02,
            "gate_result": "PASS" if values["gate_result"] else "FAIL",
        }
        for metric, values in decision["structural"].items()
    ]
    with (OUT / "structural_results.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(structure[0]))
        writer.writeheader()
        writer.writerows(structure)


def report(blocks, decision):
    d = decision
    sections = []

    def section(title, content):
        sections.append(f"## {len(sections) + 1}. {title}\n\n{content}\n")

    def dump(value):
        return (
            "```json\n" + json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n```"
        )

    section("Objective", "One final DEV-selected M2 versus B0; historical M1 secondary only.")
    section(
        "Scientific one-shot rule",
        "Attempt1. No checkpoint reselection, rerun, tuning or training.",
    )
    section("Baseline HEAD", f"Branch `{m2.BRANCH}`; HEAD/origin `{BASELINE}`. No commit or push.")
    section(
        "Frozen candidate authentication",
        f"M2 epoch49, step3724, DEV0.3983424814182913. "
        f"SHA256 `{M2_SHA}`; final manifest `{FINAL_SHA}`; extension config `{CONFIG_SHA}`.",
    )
    section(
        "M1 comparator authentication",
        f"SHA256 `{m2.M1_SHA}`. Historical status REJECT_PROXY unchanged.",
    )
    section("Holdout authentication", dump(d["holdout_hashes"]))
    section(
        "Preflight",
        "READY_FOR_ONE_SHOT=true. Bytes/JSON/checkpoint authentication only; "
        "no holdout target decode, forward, B0 calculation or holdout statistics. "
        "See preflight_receipt.json and validation_before_open.json.\n\n"
        "`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --preflight`",
    )
    section(
        "Irreversible execution receipt",
        dump(read(OUT / "scientific_attempt.json"))
        + "\n\n`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --execute-once`",
    )
    section(
        "Evaluation contract",
        "20 blocks,10 Amapá+10 RS,20 shards,850 patches; equal block weight1/20. "
        "Macro RMSE is arithmetic mean of block RMSEs, reusing I10 semantics. "
        "Support160/core128/halo16; only valid unique-core pixels. CPU,batch1,eval,no_grad,"
        "deterministic algorithms,threads1. Frozen channel order and TRAIN normalization.",
    )
    section(
        "B0/M1/M2 composition",
        f"B0=B_proxy. M1/M2=B_proxy+float64(pred_norm)*{m1.SCALE}. "
        "T_native is already meters; no further Fathom scale. I09 normalized_patch reused. "
        "Per-patch input hashes are equal; predictions and patch ordering retained on D:.",
    )
    block_lines = [
        "| Block | Group | n_valid | MAE B0 | M1 | M2 | RMSE B0 | M1 | M2 | "
        "rel M2/B0 | win | M2-M1 MAE | B0 zero |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|",
    ]
    for b in blocks:
        vals = [
            b["block_id"],
            b["source_group"],
            b["n_valid"],
            *[b[name][metric] for metric in ("MAE", "RMSE") for name in MODELS],
            b["relative_M2_vs_B0"],
            b["M2_improved_vs_B0"],
            b["M2_minus_M1_MAE"],
            b["baseline_zero_flag"],
        ]
        block_lines.append(
            "| "
            + " | ".join(format(v, ".12g") if isinstance(v, float) else str(v) for v in vals)
            + " |"
        )
    section(
        "Macroblock results",
        "\n".join(block_lines) + "\n\nFull precision: macroblock_results.csv, block_results.json.",
    )
    section(
        "Aggregate MAE/RMSE",
        dump({"macro": d["macro"], **{k: v for k, v in d.items() if k.startswith("M2_MINUS_")}}),
    )
    section(
        "Relative improvement",
        dump(
            {
                "M2_median": d["MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT_M2_VS_B0"],
                "M1_secondary": d["M1_secondary"],
            }
        ),
    )
    section(
        "Block-win fraction", dump({k: v for k, v in d.items() if k.startswith("M2_IMPROVED_")})
    )
    section("Primary bootstrap", dump(d["bootstrap"]))
    section(
        "Secondary M2-M1 bootstrap",
        dump(d["bootstrap"]["M2_MINUS_M1"])
        + "\n\nDescriptive only. No M1 gate or candidate selection.",
    )
    structural_lines = [
        "| Metric | B0 macro error | M1 macro error | M2 macro error | "
        "Relative change | Threshold | Gate |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for metric, row in d["structural"].items():
        structural_lines.append(
            f"| {metric} | {row['B0']:.12g} | {row['M1']:.12g} | {row['M2']:.12g} | "
            f"{row['M2_vs_B0_relative_change']} | <=0.02 | "
            f"{'PASS' if row['gate_result'] else 'FAIL'} |"
        )
    section(
        "Structural metrics",
        "Frozen science.derived/I10 operators; local_relief maps to "
        "local_relief_3x3. Per-block valid-core absolute errors; equal-block aggregation.\n\n"
        + "\n".join(structural_lines)
        + "\n\nFull precision: structural_results.csv and decision.json.",
    )
    section(
        "Baseline-zero gate",
        dump(
            {
                "M2_PASS": d["gates"][GATES[6]],
                "M1_secondary_PASS": d["M1_secondary"]["baseline_zero_pass"],
                "blocks": [b["block_id"] for b in blocks if b["baseline_zero_flag"]],
            }
        )
        + "\n\nExact equality; no epsilon. Median contribution always0 for B0=0; G7 independent.",
    )
    source_lines = [
        "| Source | MAE B0 | MAE M1 | MAE M2 | RMSE B0 | RMSE M1 | RMSE M2 | "
        "M2-B0 MAE | relative | M2-M1 MAE | wins |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, source in d["source_groups"].items():
        vals = [
            group,
            *[source["macro"][name][metric] for metric in ("MAE", "RMSE") for name in MODELS],
            source["M2_MINUS_B0_MAE"],
            source["M2_MINUS_B0_RELATIVE_MAE"],
            source["M2_MINUS_M1_MAE"],
            source["M2_WINS_VS_B0"],
        ]
        source_lines.append("| " + " | ".join(str(v) for v in vals) + " |")
    section(
        "Source heterogeneity",
        "\n".join(source_lines)
        + "\n\n"
        + dump(d["source_groups"])
        + f"\n\nOpposite MAE directions: {d['SOURCE_HETEROGENEITY_OPPOSITE_MAE_DIRECTIONS']}. "
        "Geography results descriptive only; no geography gates.",
    )
    observed = [
        d["macro"]["M2"]["MAE"],
        d["macro"]["M2"]["RMSE"],
        d["MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT_M2_VS_B0"],
        d["M2_IMPROVED_BLOCK_FRACTION"],
        d["bootstrap"]["M2_MINUS_B0"]["CI95_HIGH"],
        "see endpoints",
        d["gates"][GATES[6]],
    ]
    rules = [
        f"< {d['macro']['B0']['MAE']}",
        f"< {d['macro']['B0']['RMSE']}",
        ">=0.05",
        ">=14/20",
        "CI95 high<=0",
        "all endpoints<=2% regression",
        "every exact B0 requires exact M2",
    ]
    lines = ["| Gate | Observed | Threshold/rule | Result |", "|---|---|---|---|"]
    for gate, value, rule in zip(GATES, observed, rules, strict=True):
        lines.append(f"| {gate} | {value} | {rule} | {'PASS' if d['gates'][gate] else 'FAIL'} |")
        if gate == GATES[5]:
            for metric, row in d["structural"].items():
                lines.append(
                    f"| G6 {metric} | {row['M2_vs_B0_relative_change']} | <=0.02; exact if zero | "
                    f"{'PASS' if row['gate_result'] else 'FAIL'} |"
                )
    section(
        "Gate table", "\n".join(lines) + f"\n\nALL_FROZEN_GATES_PASS={d['ALL_FROZEN_GATES_PASS']}."
    )
    section(
        "Final proxy decision",
        f"I15_STATUS=PASS. M2_PROXY_DECISION={d['M2_PROXY_DECISION']}. "
        "Technical validity and scientific acceptance are separate.",
    )
    section(
        "Holdout consumption",
        dump(
            {
                k: d[k]
                for k in (
                    "NEW_HOLDOUT_STATUS",
                    "I15_SCIENTIFIC_ATTEMPT",
                    "FIRST_HOLDOUT_EVALUATION_STAGE",
                    "M1_NEW_HOLDOUT_FORWARDS",
                    "M2_NEW_HOLDOUT_FORWARDS",
                )
            }
        )
        + "\n\nHistorical I13C lock untouched; new consumption receipt. Predictions/audit under "
        + str(STORAGE),
    )
    section(
        "Reference blinding",
        "REFERENCE_VALUES_BLINDED=true; truth lock remains "
        + m2.REFERENCE_LOCK
        + ". No PEC band opened. Reference files authenticated only as bytes.",
    )
    section(
        "Production isolation",
        dump(INTEGRITY) + "\n\nNo API, pipeline, model, stitching or residual-rejection change.",
    )
    section(
        "Validation",
        dump(
            {
                k: v
                for k, v in read(OUT / "validation_before_open.json").items()
                if k != "code_and_tests"
            }
        )
        + "\n\nSynthetic checks run separately, before preflight:\n\n"
        "`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --validate-synthetic`\n\n"
        "Final seal authenticates source, output, prediction bytes and mtimes. "
        "Read-only verification:\n\n"
        "`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --verify`\n\n"
        "Verify checks hashes/receipts/decision only; no targets decoded or model forward. "
        "Historical helpers unchanged. Two historical HEAD-pin tests excluded; "
        "current HEAD authenticated by I15.",
    )
    section(
        "Limitations",
        "Independent balanced proxy evidence only. No real10m, field accuracy, "
        "PEC A compliance, hydrological superiority or production readiness established. "
        "Source provenance/datum and constant TRAIN channel7 limitations remain. One trajectory; "
        "M1 has a different loss/horizon, so comparison cannot isolate the loss effect. "
        "Any model adapted with I15 knowledge needs a new independent confirmatory holdout.",
    )
    section(
        "Decision",
        dump({k: d[k] for k in ("I15_STATUS", "M2_PROXY_DECISION", "ALL_FROZEN_GATES_PASS")}),
    )
    section(
        "Next stage",
        d["NEXT_STAGE"] + ". Separate stage; not executed. No retraining or promotion.",
    )
    with REPORT.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(
            "# S02-I15 — One-shot balanced proxy holdout evaluation\n\n" + "\n".join(sections)
        )


def execute_once():
    assert_unused()
    pre = read(OUT / "preflight_receipt.json")
    require(pre["READY_FOR_ONE_SHOT"] is True, "BLOCK_PREFLIGHT")
    m1.verify_records(pre)
    require(read(OUT / "evaluation_config.json") == config(), "BLOCK_CONFIG_CHANGED")
    m2.verify_preserved(read(OUT / "preservation_before.json"))
    context = authenticate()
    models = load_models(context["extension"])
    state_before = {
        name: horizon.state_digest(model.state_dict()) for name, model in models.items()
    }
    counters = {"M1_NEW_HOLDOUT_FORWARDS": 0, "M2_NEW_HOLDOUT_FORWARDS": 0}
    receipt = {
        "I15_SCIENTIFIC_ATTEMPT": 1,
        "HOLDOUT_OPEN_TIMESTAMP": m2.timestamps(),
        "CODE_HEAD": BASELINE,
        "M1_CHECKPOINT_SHA256": m2.M1_SHA,
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "EVALUATION_CONFIG_SHA256": pre["EVALUATION_CONFIG_SHA256"],
        "preflight": identity(OUT / "preflight_receipt.json"),
        "HOLDOUT_CANDIDATE_COUNT": 1,
        "holdout_hashes": config()["contracts"],
        "evaluation_code": identity(Path(__file__)),
        "tests": identity(ROOT / "tests/unit/test_sr_proxy_holdout_evaluation.py"),
    }
    # First marker is the irreversible boundary, before any target decode or model forward.
    durable_receipt(OUT / "scientific_attempt.json", receipt)
    try:
        durable_receipt(STORAGE / "scientific_attempt.json", receipt)
        blocks = evaluate(context, models, counters)
        state_after = {
            name: horizon.state_digest(model.state_dict()) for name, model in models.items()
        }
        require(state_before == state_after, "BLOCK_MODEL_OR_BATCHNORM_MUTATION")
        write(
            OUT / "model_state_audit.json",
            {
                "before": state_before,
                "after": state_after,
                "eval": True,
                "no_grad": True,
                "device": "cpu",
            },
        )
        require(
            counters == {"M1_NEW_HOLDOUT_FORWARDS": 850, "M2_NEW_HOLDOUT_FORWARDS": 850},
            "BLOCK_FORWARD_COUNTS",
        )
        decision = build_decision(blocks, counters)
        m2.verify_preserved(read(OUT / "preservation_before.json"))
        authenticate_head()
        write(OUT / "block_results.json", blocks)
        write(OUT / "bootstrap_results.json", decision["bootstrap"])
        write_tables(blocks, decision)
        write(OUT / "decision.json", decision)
        report(blocks, decision)
        durable_receipt(
            OUT / "consumption_receipt.json",
            {
                "NEW_HOLDOUT_STATUS": "CONSUMED_BY_I15",
                "FIRST_HOLDOUT_EVALUATION_STAGE": "S02-I15",
                "I15_SCIENTIFIC_ATTEMPT": 1,
                "attempt": identity(OUT / "scientific_attempt.json"),
                "decision": identity(OUT / "decision.json"),
                "report": identity(REPORT),
                "timestamp": m2.timestamps(),
                **counters,
                **INTEGRITY,
            },
        )
        durable_receipt(
            STORAGE / "consumption_receipt.json", read(OUT / "consumption_receipt.json")
        )
        write(
            OUT / "final_seal.json",
            {
                "files": snapshot(
                    [
                        REPORT,
                        *[p for p in OUT.rglob("*") if p.is_file()],
                        *[p for p in STORAGE.rglob("*") if p.is_file()],
                    ]
                ),
                "preservation": identity(OUT / "preservation_before.json"),
                "I15_STATUS": "PASS",
                "timestamp": m2.timestamps(),
            },
        )
        return verify()
    except BaseException:
        write(
            OUT / "failure_receipt.json",
            {
                "I15_STATUS": "TECHNICAL_FAILURE_AFTER_HOLDOUT_OPEN",
                "timestamp": m2.timestamps(),
                "scientific_interpretation": "PROHIBITED_PARTIAL_RESULT",
                "attempt": receipt,
                "traceback": traceback.format_exc(),
                **counters,
                **INTEGRITY,
            },
        )
        raise


def verify():
    """Read-only bytes/JSON. No checkpoint load, np.load, forward, target or metric recompute."""
    authenticate_head()
    require(not (OUT / "failure_receipt.json").exists(), "BLOCK_TECHNICAL_FAILURE")
    seal = read(OUT / "final_seal.json")
    m2.verify_preserved(seal["files"])
    m1.verify_records(seal["preservation"])
    m2.verify_preserved(read(OUT / "preservation_before.json"))
    decision = read(OUT / "decision.json")
    receipt = read(OUT / "scientific_attempt.json")
    consumed = read(OUT / "consumption_receipt.json")
    require(read(OUT / "evaluation_config.json") == config(), "BLOCK_CONFIG_CHANGED")
    require(
        receipt["EVALUATION_CONFIG_SHA256"] == sha(OUT / "evaluation_config.json")
        and receipt["I15_SCIENTIFIC_ATTEMPT"] == 1,
        "BLOCK_RECEIPT",
    )
    require(
        decision["I15_STATUS"] == "PASS" and set(decision["gates"]) == set(GATES), "BLOCK_GATES"
    )
    all_pass = all(decision["gates"].values())
    require(
        decision["ALL_FROZEN_GATES_PASS"] == all_pass
        and decision["M2_PROXY_DECISION"] == ("ACCEPT_PROXY" if all_pass else "REJECT_PROXY"),
        "BLOCK_DECISION",
    )
    require(
        consumed["NEW_HOLDOUT_STATUS"] == decision["NEW_HOLDOUT_STATUS"] == "CONSUMED_BY_I15",
        "BLOCK_CONSUMPTION",
    )
    require(
        read(STORAGE / "scientific_attempt.json") == receipt
        and read(STORAGE / "consumption_receipt.json") == consumed,
        "BLOCK_RECEIPT_COPIES",
    )
    for name in ("M1", "M2"):
        require(decision[name + "_NEW_HOLDOUT_FORWARDS"] == 850, "BLOCK_COUNTS")
    require(all(decision[k] == v for k, v in INTEGRITY.items()), "BLOCK_INTEGRITY")
    return {
        "VERIFY_STATUS": "PASS",
        "I15_STATUS": decision["I15_STATUS"],
        "M2_PROXY_DECISION": decision["M2_PROXY_DECISION"],
        "READ_ONLY": True,
        "TARGET_DECODES": 0,
        "MODEL_FORWARDS": 0,
    }


def main():
    if os.environ.get("PYTHONHASHSEED") != "42":
        env = dict(os.environ, PYTHONHASHSEED="42")
        raise SystemExit(
            subprocess.run([sys.executable, *sys.argv], env=env, check=False).returncode
        )
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--validate-synthetic", action="store_true")
    mode.add_argument("--execute-once", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.validate_synthetic:
        result = validate_synthetic()
    elif args.preflight:
        result = preflight()
    elif args.execute_once:
        result = execute_once()
    else:
        result = verify()
    print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
