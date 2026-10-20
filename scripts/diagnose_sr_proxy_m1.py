#!/usr/bin/env python3
"""S02-I11: authenticated M1 post-mortem; development inference only, no training.

Analysis conventions and decision rules are saved before accessing new
predictions. Selection uses TRAIN/DEV only and is sealed before EVAL post-mortem.
Every output is exclusive-created. No optimizer or checkpoint writer exists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402

import errata_sr_proxy_relative_mae as errata  # noqa: E402
import train_sr_proxy_m1 as m1  # noqa: E402
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import (  # noqa: E402
    local_moments,
    physical_basis,
    terrain_attributes,
)

ROOT = m1.ROOT
BASE = ROOT / "outputs/diagnostics/S02-I11-proxy-training-diagnosis"
RUN = m1.OUTPUT / "run01"
ERRATA = m1.OUTPUT / "errata01-relative-mae"
EXPECTED = "47d87fa2def2fed1e25abdf02fd2380e710d42cf"
CHECKPOINT_SHA = errata.SELECTED_SHA
EVAL_STATUS = "CONSUMED_BY_M1_ONE_SHOT_EVALUATION"
EVAL_REUSE = "PROHIBITED_FOR_UNBIASED_MODEL_SELECTION"
HOLDOUT = "NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED"
EDGES = (0.0, 0.10, 0.25, 0.50, 1.0, 2.0, 5.0, 10.0)
BIN_NAMES = (
    "exact_zero",
    "(0,.10]",
    "(.10,.25]",
    "(.25,.50]",
    "(.50,1]",
    "(1,2]",
    "(2,5]",
    "(5,10]",
    ">10",
)
NEAR = (0.01, 0.05, 0.10, 0.25)
FEATURE_NAMES = (
    "B_proxy",
    "target_elevation",
    "target_slope",
    "B_roughness",
    "red",
    "green",
    "blue",
    "nir",
    "ndvi",
    "grad_red",
    "grad_green",
    "grad_blue",
    "grad_nir",
    "grad_ndvi",
    "spectral_local_std",
    "spectral_gradient",
)
CLASSES = (
    "EXTEND_TRAINING_HORIZON",
    "CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL",
    "MACROBLOCK_BALANCED_TRAINING_LOSS",
    "MODEL_CAPACITY_OR_OPTIMIZER_CHANGE",
    "SPECTRAL_REGULARIZATION_OR_ABLATION",
    "NO_DEFENSIBLE_NEXT_TRAINING_HYPOTHESIS",
)
read, write, sha, identity = m1.read, m1.write, m1.sha, m1.identity
require = m1.require


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def bin_indices(target):
    """Exact zero separately; all positive-magnitude bins are right-closed."""
    return np.searchsorted(np.asarray(EDGES), np.abs(target), side="left")


def near_masks(target):
    return {str(t): np.abs(target) <= t for t in NEAR}


def finite(x):
    require(np.isfinite(x).all(), "BLOCKED_NONFINITE_DIAGNOSTIC")


def ratio(a, b):
    return float(a / b) if b != 0 else None


def describe(x):
    x = np.asarray(x, np.float64)
    if not x.size:
        return {"n": 0, "status": "NO_SUPPORT"}
    finite(x)
    q = np.percentile(x, [1, 5, 50, 90, 95, 99])
    return {
        "n": int(x.size),
        "mean": float(x.mean()),
        "mean_abs": float(np.abs(x).mean()),
        "std": float(x.std()),
        "RMS": float(np.sqrt(np.mean(x * x))),
        "min": float(x.min()),
        "max": float(x.max()),
        "max_abs": float(np.abs(x).max()),
        "quantiles": dict(zip(("P01", "P05", "P50", "P90", "P95", "P99"), q.tolist(), strict=True)),
    }


def pearson(x, y):
    if len(x) < 2:
        return None
    a, b = np.asarray(x, np.float64), np.asarray(y, np.float64)
    a, b = a - a.mean(), b - b.mean()
    denominator = float(np.sqrt(np.dot(a, a) * np.dot(b, b)))
    return float(np.dot(a, b) / denominator) if denominator else None


def ranks(x):
    """Average ranks with exact ties; no epsilon/tie perturbation."""
    x = np.asarray(x)
    order = np.argsort(x, kind="stable")
    sorted_x = x[order]
    starts = np.r_[0, np.flatnonzero(sorted_x[1:] != sorted_x[:-1]) + 1]
    ends = np.r_[starts[1:], len(x)]
    result = np.empty(len(x), np.float64)
    result[order] = np.repeat((starts + ends - 1) / 2 + 1, ends - starts)
    return result


def sample_indices(n, limit=200000):
    if n <= limit:
        return np.arange(n)
    return np.sort(np.random.default_rng(42).choice(n, limit, replace=False))


def association(x, y):
    n = len(x)
    if n < 2:
        return {"n": n, "Pearson": None, "Spearman": None, "sampled_n": n}
    index = sample_indices(n)
    return {
        "n": n,
        "Pearson": pearson(x, y),
        "Spearman": pearson(ranks(np.asarray(x)[index]), ranks(np.asarray(y)[index])),
        "sampled_n": len(index),
        "Spearman_policy": "exact ties; deterministic max200000 seed42",
    }


def calibration(pred, target):
    pred, target = np.asarray(pred, np.float64), np.asarray(target, np.float64)
    finite(pred)
    finite(target)
    p, t = describe(pred), describe(target)
    if not len(pred):
        return {"n": 0, "status": "NO_SUPPORT"}
    dt = target - target.mean()
    denominator = float(np.dot(dt, dt))
    slope = float(np.dot(dt, pred - pred.mean()) / denominator) if denominator else None
    nz = target != 0
    return dict(
        predicted=p,
        target=t,
        error=describe(pred - target),
        std_ratio=ratio(p["std"], t["std"]),
        mean_abs_ratio=ratio(p["mean_abs"], t["mean_abs"]),
        RMS_ratio=ratio(p["RMS"], t["RMS"]),
        descriptive_OLS_slope=slope,
        descriptive_OLS_intercept=float(pred.mean() - slope * target.mean())
        if slope is not None
        else None,
        **association(target, pred),
        sign_agreement=float((np.sign(pred) == np.sign(target)).mean()),
        sign_agreement_nonzero_target=float((np.sign(pred[nz]) == np.sign(target[nz])).mean())
        if nz.any()
        else None,
        interpretation="descriptive regression, not robust causal identification or "
        "deployable gain",
    )


def bin_table(pred, target):
    ids = bin_indices(target)
    result = []
    for index, name in enumerate(BIN_NAMES):
        mask = ids == index
        p, t = pred[mask], target[mask]
        result.append(
            {
                "bin": name,
                "n": len(p),
                "mean_target": float(t.mean()) if len(t) else None,
                "mean_prediction": float(p.mean()) if len(p) else None,
                "mean_abs_target": float(np.abs(t).mean()) if len(t) else None,
                "mean_abs_prediction": float(np.abs(p).mean()) if len(p) else None,
                "MAE": float(np.abs(p - t).mean()) if len(p) else None,
                "B0_MAE": float(np.abs(t).mean()) if len(p) else None,
                "bias": float((p - t).mean()) if len(p) else None,
                "sign_agreement": float((np.sign(p) == np.sign(t)).mean()) if len(p) else None,
            }
        )
    require(sum(r["n"] for r in result) == len(pred), "BLOCKED_BIN_COVERAGE")
    return result


def zero_summary(pred):
    s = describe(pred)
    if not len(pred):
        return s
    return {
        **s,
        "abs_prediction_quantiles": dict(
            zip(
                ("P50", "P90", "P95", "P99"),
                np.percentile(np.abs(pred), [50, 90, 95, 99]).tolist(),
                strict=True,
            )
        ),
        "fraction_exactly_zero": float((pred == 0).mean()),
        "fractions_abs_le_m": {
            str(t): float((np.abs(pred) <= t).mean()) for t in (0.001, 0.005, 0.01, 0.02, 0.05)
        },
    }


def low_target_analysis(pred, target):
    zero = target == 0
    near = {}
    for key, mask in near_masks(target).items():
        selected = pred[mask]
        err = pred[mask] - target[mask]
        nonzero = mask & ~zero
        near[key] = {
            "n": int(mask.sum()),
            "prediction": zero_summary(selected),
            "error": describe(err),
            "nonzero_target_n": int(nonzero.sum()),
            "nonzero_target_error": describe(pred[nonzero] - target[nonzero]),
            "nonzero_target_B0_MAE": float(np.abs(target[nonzero]).mean())
            if nonzero.any()
            else None,
            "B0_MAE": float(np.abs(target[mask]).mean()) if mask.any() else None,
            "M1_MAE": float(np.abs(err).mean()) if mask.any() else None,
        }
    return {
        "zero_target_fraction": float(zero.mean()),
        "zero": zero_summary(pred[zero]),
        "near": near,
    }


def linear_fit(x, y):
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    a = float(np.dot(x - x.mean(), y - y.mean()) / np.dot(x - x.mean(), x - x.mean()))
    b = float(y.mean() - a * x.mean())
    return {
        "slope": a,
        "intercept": b,
        "fitted_RMSE": float(np.sqrt(np.mean((y - (a * x + b)) ** 2))),
    }


def learning_curve(history):
    epoch = np.array([h["epoch"] for h in history])
    value = np.array([h["normalized_macro_MAE"] for h in history])
    finite(value)
    require(
        len(history) == 30 and np.array_equal(epoch, np.arange(1, 31)), "BLOCKED_LEARNING_HISTORY"
    )
    table = []
    for i, (e, v) in enumerate(zip(epoch, value, strict=True)):
        table.append(
            {
                "epoch": int(e),
                "DEV_MAE": float(v),
                "difference": float(v - value[i - 1]) if i else None,
                "relative_improvement": float((value[i - 1] - v) / value[i - 1]) if i else None,
                "rolling_slope_5": linear_fit(epoch[i - 4 : i + 1], value[i - 4 : i + 1])["slope"]
                if i >= 4
                else None,
                "best_so_far": float(value[: i + 1].min()),
            }
        )
    late = epoch >= 20
    fit = linear_fit(epoch[late], value[late])
    late_gain = float((value[19] - value[-1]) / value[19])
    rolling_negative = all(r["rolling_slope_5"] < 0 for r in table if r["epoch"] >= 24)
    signal = (
        "STRONG"
        if fit["slope"] < 0 and rolling_negative and late_gain >= 0.05
        else ("WEAK" if fit["slope"] < 0 else "NONE")
    )
    return {
        "epochs": table,
        "epochs20_30_linear": fit,
        "relative_drop_20_to30": late_gain,
        "all_late_rolling5_slopes_negative": rolling_negative,
        "TRAINING_HORIZON_SIGNAL": signal,
        "best_epoch": int(epoch[value.argmin()]),
        "BEST_EPOCH_AT_LIMIT": int(epoch[value.argmin()]) == 30,
        "inference": "descriptive serially correlated curve; no optimal epoch extrapolation",
    }


def domain_balance(pred, target, offsets):
    error = np.abs(pred - target)
    total_error = float(error.sum())
    groups = {
        "exact_zero": target == 0,
        "abs_le_0.1": np.abs(target) <= 0.1,
        "abs_le_0.25": np.abs(target) <= 0.25,
        "abs_gt_1": np.abs(target) > 1,
        "abs_gt_2": np.abs(target) > 2,
        "abs_gt_5": np.abs(target) > 5,
    }
    domains = {
        k: {
            "n": int(v.sum()),
            "pixel_fraction": float(v.mean()),
            "physical_L1_sum": float(error[v].sum()),
            "L1_fraction": ratio(float(error[v].sum()), total_error),
        }
        for k, v in groups.items()
    }
    blocks = []
    for row in offsets:
        lo, hi = row["start"], row["end"]
        e, t = error[lo:hi], target[lo:hi]
        blocks.append(
            {
                "block_id": row["block_id"],
                "patch_count": row["patch_count"],
                "valid_pixels": len(e),
                "pixel_weight": len(e) / len(error),
                "equal_block_weight": 1 / len(offsets),
                "mean_abs_target": float(np.abs(t).mean()),
                "approximate_L1_sum": float(e.sum()),
                "approximate_L1_share": ratio(float(e.sum()), total_error),
                "M1_MAE": float(e.mean()),
                "B0_MAE": float(np.abs(t).mean()),
            }
        )
    weights = np.array([b["pixel_weight"] for b in blocks])
    return {
        "groups": domains,
        "groups_overlap": True,
        "blocks": blocks,
        "pixel_weight_CV": float(weights.std() / weights.mean()),
        "max_to_min_pixel_weight": float(weights.max() / weights.min()),
        "weighting_vs_target_correlation": pearson(weights, [b["mean_abs_target"] for b in blocks]),
        "approximation": "selected checkpoint eval-mode physical L1 on unique TRAIN cores; "
        "divide by frozen TARGET_SCALE_M for normalized loss; not "
        "historical batch loss/gradient shares",
    }


def connected_components(mask):
    """Exact four-connected row-run union/labels, including single-pixel regions."""
    labels = np.zeros(mask.shape, np.int32)
    parent = [0]

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    previous = []
    for y, line in enumerate(mask):
        delta = np.diff(np.r_[False, line, False].astype(np.int8))
        starts, ends = np.flatnonzero(delta == 1), np.flatnonzero(delta == -1)
        current, pointer = [], 0
        for a, b in zip(starts, ends, strict=True):
            while pointer < len(previous) and previous[pointer][1] <= a:
                pointer += 1
            neighbors, j = [], pointer
            while j < len(previous) and previous[j][0] < b:
                neighbors.append(find(previous[j][2]))
                j += 1
            if neighbors:
                label = min(neighbors)
                for other in neighbors:
                    parent[other] = label
            else:
                label = len(parent)
                parent.append(label)
            labels[y, a:b] = label
            current.append((a, b, label))
        previous = current
    lut = np.array([find(i) for i in range(len(parent))], np.int32)
    roots = np.unique(lut[1:])
    mapping = np.zeros(len(parent), np.int32)
    mapping[roots] = np.arange(1, len(roots) + 1)
    return mapping[lut[labels]], len(roots)


def consumption_status():
    return {
        "PROXY_EVAL_V2_STATUS": EVAL_STATUS,
        "permitted_use": "POST_MORTEM_DIAGNOSTIC_ONLY",
        "FUTURE_M2_REUSE_OF_EVAL_V2": EVAL_REUSE,
        "M2_INDEPENDENT_EVAL_REQUIREMENT": HOLDOUT,
        "TRAIN_DEV": "AVAILABLE_FOR_FUTURE_DEVELOPMENT",
        "PROXY_EVAL_NEW_FORWARDS": 0,
        "new_holdout_constructed": False,
    }


def check_output(out):
    require(
        out.resolve().parent == BASE.resolve() and out.name.startswith("run"), "BLOCKED_OUTPUT_PATH"
    )


def exclusive(*paths):
    m1.corpus.exclusive(paths)


def authenticate(out, full=False):
    check_output(out)
    require(m1.design.git("rev-parse", "HEAD") == EXPECTED, "BLOCKED_HEAD")
    require(
        m1.design.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "BLOCKED_BRANCH"
    )
    m1.corpus.verify_identity(
        {"path": str(RUN / "selected_checkpoint.pt"), "sha256": CHECKPOINT_SHA}
    )
    for folder in (RUN, ERRATA):
        manifest = read(folder / "manifest_after.json")
        m1.verify_records(manifest["files"] + manifest["deliverables"])
    pointer = read(m1.OUTPUT / "active_run.json")
    m1.verify_records(pointer)
    corrected = read(ERRATA / "proxy_acceptance_gates_corrected.json")
    require(
        corrected["accuracy"]["checks"]["median_5percent"]
        and not corrected["accuracy"]["checks"]["baseline_zero"]
        and corrected["accuracy"]["status"] == "FAIL",
        "BLOCKED_ERRATA",
    )
    require(
        read(ERRATA / "decision_corrected.json")["MODEL_RESULT"] == "REJECT_PROXY",
        "BLOCKED_M1_RESULT",
    )
    return m1.authenticate_inputs(full=full)


def phase_prepare(out):
    exclusive(out / "diagnostic_contract.json")
    require((out / "manifest_before.json").exists(), "BLOCKED_BEFORE_MANIFEST")
    data = authenticate(out, full=True)
    contract = {
        "HEAD": EXPECTED,
        "script": identity(Path(__file__)),
        "feature_names": FEATURE_NAMES,
        "target": "float64(T_native)-float64(B_proxy); same physical definition as "
        "sealed I10 metrics",
        "prediction": "float64(saved normalized float32 output)*frozen TARGET_SCALE_M",
        "magnitude_bins": BIN_NAMES,
        "magnitude_edges": EDGES,
        "near_zero_limits": NEAR,
        "spatial_regions": "four-connected eligible core union; exact zero and abs(target)<=.10; "
        "all components counted; details for largest10 per block/mask, ties by label",
        "correlation_policy": "Pearson all eligible pairs; Spearman deterministic max200000 "
        "seed42, exact ties",
        "spectral_policy": "raw bands and per-pixel gradient; local3x3 standardized spectral std; "
        "low/high texture split by TRAIN low-target median, then same "
        "threshold in DEV; associations only",
        "epoch_subset": [1, 5, 15, 25, 30],
        "missing_requested_epochs": [10, 20],
        "selection_rules": {
            "horizon_strong": "OLS20:30 slope<0, every late rolling5 slope<0, relative endpoint "
            "drop>=5%",
            "identity_material_improvement": (
                "DEV exact-zero and <=.10 MAE both fall>=10% from epoch1"
            ),
            "identity_no_late_degradation": "epoch30 zero and <=.10 MAE no larger than epoch25",
            "shrinkage": "TRAIN+DEV std ratio, meanabs ratio and descriptive OLS slope<.9",
            "spectral_support": "low-target abs(pred) vs local spectral std Pearson>.2 in "
            "TRAIN+DEV "
            "and positive in>=70% assessable blocks; same TRAIN median split "
            "raises false correction in both",
            "loss_sampling_imbalance": (
                "TRAIN pixel-weight CV>=.25 and weight/target correlation>.5"
            ),
            "priority": "A if horizon and improving identity/amplitude; E if spectral supported; "
            "B if generalized zero/near-zero floor without material identity "
            "improvement; C if sampling "
            "imbalance clearly supported; otherwise F (capacity/optimizer "
            "unidentifiable observationally)",
        },
        "rules_scope": "diagnostic descriptors only, not modified M1 gates or M2 hyperparameters",
        "future_holdout": consumption_status(),
        "new_optimizer_steps": 0,
        "new_checkpoint": False,
    }
    write(out / "diagnostic_contract.json", contract)
    with (out / "executed_diagnostic_script.py").open("xb") as f:
        f.write(Path(__file__).read_bytes())
    write(
        out / "m1_identity.json",
        {
            "checkpoint": identity(RUN / "selected_checkpoint.pt"),
            "MODEL_RESULT": "REJECT_PROXY",
            "ERRATA_APPLIED": True,
            "corrected_gates": identity(ERRATA / "proxy_acceptance_gates_corrected.json"),
            "I09_authenticated": True,
            "leakage": data["leakage"],
            "HEAD": EXPECTED,
        },
    )
    write(out / "eval_consumption_status.json", consumption_status())


def assert_script(out):
    digest = read(out / "diagnostic_contract.json")["script"]["sha256"]
    require(
        sha(__file__) == digest == sha(out / "executed_diagnostic_script.py"),
        "BLOCKED_SCRIPT_CHANGED",
    )


def model_state_hash(model):
    h = hashlib.sha256()
    for key, value in model.state_dict().items():
        h.update(key.encode())
        array = value.detach().cpu().numpy()
        h.update(str(array.shape).encode())
        h.update(m1.corpus.logical_hash(array.reshape(1, -1)).encode())
    return h.hexdigest()


def development_forward(model, x, split):
    require(split in ("TRAIN", "DEV"), "BLOCKED_EVAL_MODEL_FORWARD")
    import torch

    with torch.inference_mode():
        result = model(x)
    require(m1.finite_tensors([result]), "BLOCKED_NONFINITE_PREDICTION")
    return result


def predict(model, data, split, path, out, epoch):
    require(split in ("TRAIN", "DEV"), "BLOCKED_EVAL_MODEL_FORWARD")
    exclusive(path)
    ds = m1.PatchDataset(data, split)
    predictions = np.lib.format.open_memmap(
        path, mode="w+", dtype="float32", shape=(len(ds), 160, 160)
    )
    initial = model_state_hash(model)
    batches_count = 0
    for indices, (x, _target, _valid) in m1.batches(ds, list(range(len(ds)))):
        prediction = development_forward(model, x, split)
        require(prediction.shape == (len(indices), 1, 160, 160), "BLOCKED_OUTPUT_SHAPE")
        predictions[indices] = prediction[:, 0].numpy()
        batches_count += 1
        m1.append(
            out / "development_forward_log.jsonl",
            {
                "epoch": epoch,
                "split": split,
                "batch": batches_count,
                "patch_ids": [ds.patches[i]["id"] for i in indices],
            },
        )
    predictions.flush()
    require(model_state_hash(model) == initial, "BLOCKED_MODEL_OR_BN_MUTATION")
    print(
        json.dumps({"prediction_complete": split, "epoch": epoch, "patches": len(ds)}), flush=True
    )
    return {
        "epoch": epoch,
        "split": split,
        "patches": len(ds),
        "batches": batches_count,
        "predictions": identity(path),
        "state_hash_before_after": initial,
        "model_eval": True,
        "gradients_disabled": True,
        "optimizer_created": False,
    }


def phase_predict(out):
    exclusive(out / "predict_started.json", out / "prediction_manifest.json")
    assert_script(out)
    data = authenticate(out)
    write(out / "predict_started.json", {"utc": m1.corpus.now(), "resume": False})
    torch = m1.setup_torch()
    model = m1.new_model().eval().requires_grad_(False)
    records = []
    for epoch in (30, 1, 5, 15, 25):
        path = RUN / "checkpoints" / f"epoch{epoch:02d}.pt"
        if epoch == 30:
            require(sha(path) == CHECKPOINT_SHA, "BLOCKED_CHECKPOINT_HASH")
        payload = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
        model.load_state_dict(payload["model_state_dict"], strict=True)
        require(
            m1.parameter_hash(model) == payload["parameter_sha256"], "BLOCKED_CHECKPOINT_PARAMETERS"
        )
        del payload
        if epoch == 30:
            records.append(
                predict(model, data, "TRAIN", out / "pred_train_epoch30.npy", out, epoch)
            )
        records.append(
            predict(model, data, "DEV", out / f"pred_dev_epoch{epoch:02d}.npy", out, epoch)
        )
    write(
        out / "prediction_manifest.json",
        {
            "records": records,
            "PROXY_EVAL_NEW_FORWARDS": 0,
            "TRAINING_EXECUTED": False,
            "OPTIMIZER_STEPS": 0,
            "NEW_CHECKPOINT": False,
            "environment": m1.environment(torch),
            "memory": m1.corpus.memory_snapshot(),
        },
    )


def phase_reuse(out):
    """Reuse authenticated I11 development outputs without model inference."""
    exclusive(out / "predict_started.json", out / "prediction_manifest.json")
    assert_script(out)
    authenticate(out)
    source = BASE / "run02"
    require(source.resolve() != out.resolve(), "BLOCKED_REUSE_SELF")
    original_contract = read(source / "diagnostic_contract.json")
    require(
        sha(source / "executed_diagnostic_script.py") == original_contract["script"]["sha256"],
        "BLOCKED_REUSE_SCRIPT_IDENTITY",
    )
    require(
        original_contract["HEAD"] == EXPECTED
        and original_contract["magnitude_edges"] == list(EDGES)
        and original_contract["near_zero_limits"] == list(NEAR),
        "BLOCKED_REUSE_CONTRACT",
    )
    original = read(source / "prediction_manifest.json")
    m1.verify_records(original)
    require(
        original["PROXY_EVAL_NEW_FORWARDS"] == 0 and original["OPTIMIZER_STEPS"] == 0,
        "BLOCKED_REUSE_SCOPE",
    )
    write(
        out / "predict_started.json",
        {"utc": m1.corpus.now(), "mode": "REUSE_PERSISTED_TRAIN_DEV_ONLY"},
    )
    records = []
    for row in original["records"]:
        require(row["split"] in ("TRAIN", "DEV"), "BLOCKED_REUSE_EVAL")
        src = Path(row["predictions"]["path"])
        dst = out / src.name
        with src.open("rb") as inp, dst.open("xb") as stream:
            shutil.copyfileobj(inp, stream)
        require(sha(dst) == row["predictions"]["sha256"], "BLOCKED_REUSE_BYTES")
        records.append({**row, "predictions": identity(dst), "reused_from": row["predictions"]})
    with (
        (source / "development_forward_log.jsonl").open("rb") as inp,
        (out / "development_forward_log.jsonl").open("xb") as stream,
    ):
        shutil.copyfileobj(inp, stream)
    write(
        out / "prediction_manifest.json",
        {
            "records": records,
            "PROXY_EVAL_NEW_FORWARDS": 0,
            "TRAINING_EXECUTED": False,
            "OPTIMIZER_STEPS": 0,
            "NEW_CHECKPOINT": False,
            "new_development_forwards": 0,
            "reused_development_patches": 2561,
            "source_manifest": identity(source / "prediction_manifest.json"),
            "forward_log_scope": "copied provenance of run02; no forwards performed in this run",
        },
    )


def feature_patch(arrays, patch, grid):
    c, r, c1, r1 = patch["local_support"]
    x = np.array(arrays["inputs"][:, r:r1, c:c1], np.float64)
    truth = np.array(arrays["target"][r:r1, c:c1], np.float64)
    transform = m1.design.Affine(*grid["transform"]) * m1.design.Affine.translation(c, r)
    basis = physical_basis(grid["crs"], transform, 80, 80)
    attrs = terrain_attributes(truth, basis, (90, 300))
    _, roughness = local_moments(x[0], 4, 4)
    bands = x[1:6]
    gradients = np.stack([np.hypot(*np.gradient(b)) for b in bands])
    variances = np.stack([local_moments(b, 1, 1)[1] ** 2 for b in bands])
    scale = np.array(m1.STD[1:6])[:, None, None]
    texture = np.sqrt(np.mean(variances / scale**2, axis=0))
    gradient = np.sqrt(np.mean((gradients / scale) ** 2, axis=0))
    values = np.concatenate(
        [
            np.stack([x[0], truth, attrs["slope"], roughness]),
            bands,
            gradients,
            texture[None],
            gradient[None],
        ],
        axis=0,
    )
    finite(values[:, 16:144, 16:144])
    return values[:, 16:144, 16:144].reshape(len(FEATURE_NAMES), -1).T


def extract_split(data, split, predictions, out):
    exclusive(out / f"pairs_{split.lower()}.npy", out / f"features_{split.lower()}.npy")
    ps = [p for p in data["patches"] if p["split"] == split]
    records = {r["block_id"]: r for r in data["shards"]}
    total = len(ps) * 128 * 128
    pairs = np.lib.format.open_memmap(
        out / f"pairs_{split.lower()}.npy", mode="w+", dtype="float64", shape=(total, 2)
    )
    features = np.lib.format.open_memmap(
        out / f"features_{split.lower()}.npy",
        mode="w+",
        dtype="float32",
        shape=(total, len(FEATURE_NAMES)),
    )
    offsets, current, start, arrays = [], None, 0, None
    for index, patch in enumerate(ps):
        block = patch["block_id"]
        if block != current:
            if current is not None:
                offsets[-1]["end"] = start
            current = block
            arrays = m1.corpus.load_shard(records[block], check_hash=False)
            offsets.append({"block_id": block, "start": start, "end": None, "patch_count": 0})
        c, r, c1, r1 = patch["local_core"]
        base = np.asarray(arrays["inputs"][0, r:r1, c:c1], np.float64)
        target = np.asarray(arrays["target"][r:r1, c:c1], np.float64) - base
        pred = np.asarray(predictions[index, 16:144, 16:144], np.float64) * m1.SCALE
        stop = start + 128 * 128
        pairs[start:stop, 0] = pred.ravel()
        pairs[start:stop, 1] = target.ravel()
        features[start:stop] = feature_patch(arrays, patch, records[block]["grid"])
        offsets[-1]["patch_count"] += 1
        start = stop
    offsets[-1]["end"] = start
    pairs.flush()
    features.flush()
    return pairs, features, offsets


def split_diagnostics(pairs, offsets):
    p, t = pairs[:, 0], pairs[:, 1]
    blocks = []
    for row in offsets:
        lo, hi = row["start"], row["end"]
        blocks.append(
            {
                "block_id": row["block_id"],
                "patch_count": row["patch_count"],
                "calibration": calibration(p[lo:hi], t[lo:hi]),
                "magnitude_bins": bin_table(p[lo:hi], t[lo:hi]),
                "low_target": low_target_analysis(p[lo:hi], t[lo:hi]),
            }
        )
    return {
        "blocks": blocks,
        "pooled_descriptive_only": calibration(p, t),
        "pooled_magnitude_bins": bin_table(p, t),
        "pooled_low_target": low_target_analysis(p, t),
        "equal_macro_MAE": float(np.mean([b["calibration"]["error"]["mean_abs"] for b in blocks])),
    }


def spectral_summary(pairs, features, threshold):
    eligible = np.flatnonzero(np.abs(pairs[:, 1]) <= 0.1)
    chosen = eligible[sample_indices(len(eligible))]
    p, t = np.asarray(pairs[chosen, 0]), np.asarray(pairs[chosen, 1])
    f = np.asarray(features[chosen], np.float64)
    if not len(chosen):
        return {"n": 0, "status": "NO_LOW_TARGET_SUPPORT"}
    raw, gradients = {}, {}
    for column, name in enumerate(("red", "green", "blue", "nir", "ndvi"), 4):
        raw[name] = {
            "signed_prediction": association(f[:, column], p),
            "abs_prediction": association(f[:, column], np.abs(p)),
        }
        gradients[name] = association(f[:, column + 5], np.abs(p))
    strata = {}
    for key, mask in (
        ("low_variance", f[:, 14] <= threshold),
        ("high_variance", f[:, 14] > threshold),
    ):
        strata[key] = {
            "n": int(mask.sum()),
            "predicted": describe(p[mask]),
            "target": describe(t[mask]),
            "error": describe(p[mask] - t[mask]),
            "mean_B_roughness": float(f[mask, 3].mean()) if mask.any() else None,
        }
    controls = np.column_stack([np.ones(len(chosen)), np.abs(t), f[:, 2], f[:, 3]])
    residual_p = np.abs(p) - controls @ np.linalg.lstsq(controls, np.abs(p), rcond=None)[0]
    residual_texture = f[:, 14] - controls @ np.linalg.lstsq(controls, f[:, 14], rcond=None)[0]
    return {
        "n": int(len(eligible)),
        "sampled_n": len(chosen),
        "raw_band_associations": raw,
        "spectral_gradient_associations": gradients,
        "texture_abs_prediction": association(f[:, 14], np.abs(p)),
        "gradient_abs_prediction": association(f[:, 15], np.abs(p)),
        "partial_Pearson_controlling_abs_target_slope_Broughness": pearson(
            residual_texture, residual_p
        ),
        "low_high_variance": strata,
        "TRAIN_texture_median_threshold": threshold,
        "interpretation": "observational association; no causal feature importance or tuning",
    }


def spectral_diagnostics(train_pairs, train_features, dev_pairs, dev_features, offsets):
    low_train = np.abs(train_pairs[:, 1]) <= 0.1
    threshold = float(np.median(train_features[low_train, 14]))
    global_records, block_records = {}, {}
    for split, pairs, features in (
        ("TRAIN", train_pairs, train_features),
        ("DEV", dev_pairs, dev_features),
    ):
        global_records[split] = spectral_summary(pairs, features, threshold)
        block_records[split] = [
            dict(
                block_id=row["block_id"],
                **spectral_summary(
                    pairs[row["start"] : row["end"]], features[row["start"] : row["end"]], threshold
                ),
            )
            for row in offsets[split]
        ]
    positive_fractions = {}
    for split, records in block_records.items():
        assessable = [
            r["texture_abs_prediction"]["Pearson"]
            for r in records
            if r["n"] >= 128 and r["texture_abs_prediction"]["Pearson"] is not None
        ]
        positive_fractions[split] = (
            sum(v > 0 for v in assessable) / len(assessable) if assessable else 0
        )
    supported = all(
        global_records[s]["texture_abs_prediction"]["Pearson"] is not None
        and global_records[s]["texture_abs_prediction"]["Pearson"] > 0.2
        and positive_fractions[s] >= 0.7
        and global_records[s]["low_high_variance"]["high_variance"]["predicted"]["n"] > 0
        and global_records[s]["low_high_variance"]["low_variance"]["predicted"]["n"] > 0
        and global_records[s]["low_high_variance"]["high_variance"]["predicted"]["mean_abs"]
        > global_records[s]["low_high_variance"]["low_variance"]["predicted"]["mean_abs"]
        for s in ("TRAIN", "DEV")
    )
    weak = any(
        global_records[s]["texture_abs_prediction"]["Pearson"] is not None
        and global_records[s]["texture_abs_prediction"]["Pearson"] > 0
        for s in ("TRAIN", "DEV")
    )
    return {
        "SPECTRAL_FALSE_DETAIL_SIGNAL": "SUPPORTED"
        if supported
        else ("WEAK" if weak else "NOT_SUPPORTED"),
        "global_descriptive": global_records,
        "blocks": block_records,
        "fraction_positive_block_associations": positive_fractions,
        "caveat": "correlated terrain, cloud/coverage and zero-filled spectral "
        "support remain confounders",
    }


def block_surfaces(data, split, block, predictions):
    ps = [p for p in data["patches"] if p["split"] == split]
    record = next(r for r in data["shards"] if r["block_id"] == block)
    arrays = m1.corpus.load_shard(record, check_hash=False)
    shape = record["grid"]["shape"]
    p = np.full(shape, np.nan)
    mask = np.zeros(shape, bool)
    for index, patch in enumerate(ps):
        if patch["block_id"] != block:
            continue
        c, r, c1, r1 = patch["local_core"]
        require(not mask[r:r1, c:c1].any(), "BLOCKED_DUPLICATE_CORE")
        p[r:r1, c:c1] = np.asarray(predictions[index, 16:144, 16:144], np.float64) * m1.SCALE
        mask[r:r1, c:c1] = True
    base = np.asarray(arrays["inputs"][0], np.float64)
    truth = np.asarray(arrays["target"], np.float64)
    target = truth - base
    basis = physical_basis(
        record["grid"]["crs"],
        m1.design.Affine(*record["grid"]["transform"]),
        shape[1] / 2,
        shape[0] / 2,
    )
    return arrays, p, target, mask, truth, base, basis


def regions(data, split, predictions):
    require(split in ("TRAIN", "DEV"), "BLOCKED_REGION_SPLIT")
    result = []
    for record in data["shards"]:
        if record["split"] != split:
            continue
        block = record["block_id"]
        arrays, p, t, eligible, truth, base, basis = block_surfaces(data, split, block, predictions)
        slope = terrain_attributes(truth, basis, (90, 300))["slope"]
        spectra = arrays["inputs"][1:6]
        for name, mask in (
            ("exact_zero", eligible & (t == 0)),
            ("abs_le_0.10", eligible & (np.abs(t) <= 0.1)),
        ):
            labels, count = connected_components(mask)
            sizes = np.bincount(labels.ravel(), minlength=count + 1)[1:]
            top = sorted(range(1, count + 1), key=lambda i: (-int(sizes[i - 1]), i))[:10]
            components = []
            for label in top:
                take = labels == label
                yy, xx = np.where(take)
                band_variance = {
                    band: float(np.var(np.asarray(spectra[k][take], np.float64)))
                    for k, band in enumerate(("red", "green", "blue", "nir", "ndvi"))
                }
                components.append(
                    {
                        "component_id": label,
                        "pixels": int(take.sum()),
                        "area_m2_approx": float(take.sum() * abs(np.linalg.det(basis))),
                        "local_pixel_bounds": [
                            int(xx.min()),
                            int(yy.min()),
                            int(xx.max() + 1),
                            int(yy.max() + 1),
                        ],
                        "target_elevation": describe(truth[take]),
                        "B_proxy_variance": float(base[take].var()),
                        "target_slope": describe(slope[take]),
                        "spectral_variance": band_variance,
                        "prediction": zero_summary(p[take]),
                        "constant_bias_energy_fraction": ratio(
                            float(p[take].mean() ** 2), float(np.mean(p[take] ** 2))
                        ),
                    }
                )
            spatial_neighbors = []
            for axis in (0, 1):
                a, b = (p[:-1], p[1:]) if axis == 0 else (p[:, :-1], p[:, 1:])
                together = (mask[:-1] & mask[1:]) if axis == 0 else (mask[:, :-1] & mask[:, 1:])
                spatial_neighbors.append(
                    {
                        "axis": axis,
                        "n_pairs": int(together.sum()),
                        "Pearson": pearson(a[together], b[together]),
                        "mean_abs_difference": float(np.abs(a[together] - b[together]).mean())
                        if together.any()
                        else None,
                    }
                )
            result.append(
                {
                    "split": split,
                    "block_id": block,
                    "mask": name,
                    "components": count,
                    "foreground_pixels": int(mask.sum()),
                    "component_sizes": describe(sizes),
                    "components_at_least128": int((sizes >= 128).sum()),
                    "all_region_predictions": zero_summary(p[mask]),
                    "spatial_neighbor_diagnostics": spatial_neighbors,
                    "spatial_interpretation": "neighbor association distinguishes smooth patterns "
                    "from independent pixel noise; not a causal texture attribution",
                    "largest10": components,
                    "scope": "components clipped to fixed eligible core union; not "
                    "full-geography areas",
                }
            )
        print(json.dumps({"regions_complete": block, "split": split}), flush=True)
    return result


def epoch_diagnostics(data, out):
    ps = [p for p in data["patches"] if p["split"] == "DEV"]
    pairs = np.load(out / "pairs_dev.npy", mmap_mode="r")
    target = pairs[:, 1]
    result = []
    for epoch in (1, 5, 15, 25, 30):
        pred = np.load(out / f"pred_dev_epoch{epoch:02d}.npy", mmap_mode="r")
        vector = np.asarray(pred[:, 16:144, 16:144], np.float64).reshape(-1) * m1.SCALE
        require(len(vector) == len(ps) * 128 * 128, "BLOCKED_EPOCH_SUPPORT")
        result.append(
            {
                "epoch": epoch,
                "split": "DEV",
                "calibration": calibration(vector, target),
                "low_target": low_target_analysis(vector, target),
                "magnitude_bins": bin_table(vector, target),
            }
        )
    return {
        "checkpoints": result,
        "requested_but_not_saved": [10, 20],
        "new_EVAL_forwards": 0,
        "evaluation": "all272 frozen DEV patches per available checkpoint; no BN "
        "adaptation or selection changes",
    }


def tradeoff(diagnostics):
    result = {}
    for split, record in diagnostics.items():
        block_rows = []
        for b in record["blocks"]:
            c = b["calibration"]
            b0, model = c["target"]["mean_abs"], c["error"]["mean_abs"]
            block_rows.append(
                {
                    "block_id": b["block_id"],
                    "B0_MAE": b0,
                    "M1_MAE": model,
                    "delta_MAE": model - b0,
                    "relative_improvement": errata.relative_improvement(b0, model),
                    "baseline_zero": errata.baseline_zero_satisfied(b0, model),
                    "zero_fraction": b["low_target"]["zero_target_fraction"],
                }
            )
        grouped = []
        ids = bin_indices(np.array([b["B0_MAE"] for b in block_rows]))
        for i, name in enumerate(BIN_NAMES):
            take = [r for j, r in enumerate(block_rows) if ids[j] == i]
            grouped.append(
                {
                    "bin_mean_abs_target": name,
                    "n_blocks": len(take),
                    "macro_delta_MAE": float(np.mean([r["delta_MAE"] for r in take]))
                    if take
                    else None,
                    "improved_blocks": sum(r["delta_MAE"] < 0 for r in take),
                }
            )
        low = [r for r in block_rows if r["B0_MAE"] <= 0.1]
        high = [r for r in block_rows if r["B0_MAE"] > 1]
        result[split] = {
            "blocks": block_rows,
            "bins": grouped,
            "low_residual_macro_delta": float(np.mean([r["delta_MAE"] for r in low]))
            if low
            else None,
            "high_residual_macro_delta": float(np.mean([r["delta_MAE"] for r in high]))
            if high
            else None,
        }
    supported = all(
        result[s]["low_residual_macro_delta"] is not None
        and result[s]["high_residual_macro_delta"] is not None
        and result[s]["low_residual_macro_delta"] > 0
        and result[s]["high_residual_macro_delta"] < 0
        for s in ("TRAIN", "DEV")
    )
    return {
        "TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY": "SUPPORTED" if supported else "WEAK_OR_NOT_SUPPORTED",
        "splits": result,
        "interpretation": "association of error gains/losses with target scale, not a causal"
        " loss experiment",
    }


def choose_hypothesis(signals):
    """Exactly one preregistered class, using development evidence only."""
    if signals["horizon_supported"]:
        selected = CLASSES[0]
    elif signals["spectral_supported"]:
        selected = CLASSES[4]
    elif signals["abstention_supported"] and signals["low_domain_supported"]:
        selected = CLASSES[1]
    elif signals["sampling_imbalance_supported"]:
        selected = CLASSES[2]
    else:
        selected = CLASSES[5]
    require(selected in CLASSES, "BLOCKED_MULTIPLE_HYPOTHESES")
    return selected


def hypothesis_scorecard(curve, diagnostics, epochs, spectral, balance, trade):
    progression = {r["epoch"]: r for r in epochs["checkpoints"]}
    first, late, last = (progression[e] for e in (1, 25, 30))

    def zero_mae(row):
        return row["low_target"]["zero"]["mean_abs"]

    def near_mae(row):
        return row["low_target"]["near"]["0.1"]["M1_MAE"]

    identity_material = zero_mae(last) <= 0.9 * zero_mae(first) and near_mae(
        last
    ) <= 0.9 * near_mae(first)
    identity_no_late_degradation = zero_mae(last) <= zero_mae(late) and near_mae(last) <= near_mae(
        late
    )
    amplitude = abs(1 - last["calibration"]["std_ratio"]) < abs(
        1 - first["calibration"]["std_ratio"]
    )
    horizon = (
        curve["TRAINING_HORIZON_SIGNAL"] == "STRONG"
        and identity_material
        and identity_no_late_degradation
        and amplitude
    )
    shrink = all(
        all(
            diagnostics[s]["pooled_descriptive_only"][k] is not None
            and diagnostics[s]["pooled_descriptive_only"][k] < 0.9
            for k in ("std_ratio", "mean_abs_ratio", "descriptive_OLS_slope")
        )
        for s in ("TRAIN", "DEV")
    )
    near_floor = all(
        diagnostics[s]["pooled_low_target"]["near"]["0.1"]["M1_MAE"]
        > diagnostics[s]["pooled_low_target"]["near"]["0.1"]["B0_MAE"]
        for s in ("TRAIN", "DEV")
    )
    persistent = all(
        diagnostics[s]["pooled_low_target"]["zero"]["mean_abs"] > 0 for s in ("TRAIN", "DEV")
    )
    abstention = persistent and not identity_material
    zero_material_improvement = zero_mae(last) <= 0.9 * zero_mae(first)
    imbalance = (
        balance["pixel_weight_CV"] >= 0.25
        and balance["weighting_vs_target_correlation"] is not None
        and balance["weighting_vs_target_correlation"] > 0.5
    )
    signals = {
        "horizon_supported": horizon,
        "spectral_supported": spectral["SPECTRAL_FALSE_DETAIL_SIGNAL"] == "SUPPORTED",
        "abstention_supported": abstention,
        "low_domain_supported": near_floor,
        "sampling_imbalance_supported": imbalance,
    }
    selected = choose_hypothesis(signals)
    return {
        "H1": {
            "name": "TRAINING_HORIZON_LIMITED",
            "status": "SUPPORTED" if horizon else "WEAK",
            "curve_signal": curve["TRAINING_HORIZON_SIGNAL"],
            "identity_material_improvement": identity_material,
            "identity_no_late_degradation": identity_no_late_degradation,
            "amplitude_toward_target": amplitude,
            "zero_MAE_epoch1": zero_mae(first),
            "zero_MAE_epoch25": zero_mae(late),
            "zero_MAE_epoch30": zero_mae(last),
            "near_MAE_epoch1": near_mae(first),
            "near_MAE_epoch25": near_mae(late),
            "near_MAE_epoch30": near_mae(last),
        },
        "H2": {
            "name": "L1_RESIDUAL_SHRINKAGE",
            "status": "SUPPORTED" if shrink else "WEAK",
            "attribution": "shrinkage is observational; L1-specific causal attribution not "
            "identified",
        },
        "H3": {
            "name": "ZERO_RESIDUAL_ABSTENTION_FAILURE",
            "status": "SUPPORTED" if persistent and not zero_material_improvement else "WEAK",
            "exact_nonzero_persistent": persistent,
            "material_exact_zero_improvement": zero_material_improvement,
            "zero_stagnation_criterion_met": not zero_material_improvement,
            "interpretation": "nonzero prediction persists, but material error reduction "
            "prevents full temporal H3 support; combined identity failure is separate",
        },
        "H4": {
            "name": "SYSTEMATIC_BIAS_ON_LOW_RESIDUAL_TERRAIN",
            "status": "SUPPORTED" if near_floor else "WEAK_OR_NOT_SUPPORTED",
        },
        "H5": {
            "name": "CAPACITY_OR_OPTIMIZATION_LIMIT",
            "status": "NOT_IDENTIFIABLE_FROM_OBSERVATIONAL_RUN",
            "reason": "no controlled architecture/optimizer comparison; not assumed",
        },
        "TRAIN_LOSS_DOMAIN_IMBALANCE": "SUPPORTED"
        if imbalance
        else "NOT_SUPPORTED_AS_SAMPLING_DOMINANCE",
        "TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY": trade["TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY"],
        "signals": signals,
        "selection_signal_scope": "abstention_supported in selector means combined zero/near-zero "
        "identity objective failure; it does not assert H3 exact-zero stagnation",
        "NEXT_TRAINING_HYPOTHESIS": selected,
        "selection_evidence_splits": ["TRAIN", "DEV"],
        "EVAL_used_for_hypothesis_selection": False,
        "number_of_selected_hypothesis_classes": 1,
    }


def eval_postmortem(data, out):
    """Read sealed outputs only. This function has no model argument or forward path."""
    selection = identity(out / "train_dev_hypothesis_selection.json")
    saved = np.load(RUN / "eval_predictions_norm.npy", mmap_mode="r")
    result = []
    for block in ("r002_c008", "r000_c002"):
        arrays, p, t, mask, truth, base, basis = block_surfaces(data, "PROXY_EVAL", block, saved)
        pv, tv = p[mask], t[mask]
        attrs = terrain_attributes(truth, basis, (90, 300))
        spectra = {}
        for k, band in enumerate(("red", "green", "blue", "nir", "ndvi"), 1):
            band_array = np.asarray(arrays["inputs"][k], np.float64)
            spectra[band] = {
                "distribution": describe(band_array[mask]),
                "prediction_association": association(band_array[mask], pv),
                "gradient_abs_prediction": association(
                    np.hypot(*np.gradient(band_array))[mask], np.abs(pv)
                ),
            }
        # Distance to each 128x128 output core's edge, with no additional inference.
        distance = np.minimum(np.arange(128), np.arange(128)[::-1])
        edge_distance = np.minimum(distance[:, None], distance[None, :])
        profiles, edges = [], (0, 1, 2, 4, 8, 16, 32, 64)
        block_patches = [
            patch
            for patch in data["patches"]
            if patch["split"] == "PROXY_EVAL" and patch["block_id"] == block
        ]
        patch_values = []
        for patch in block_patches:
            c, r, c1, r1 = patch["local_core"]
            patch_values.append(p[r:r1, c:c1])
        tiled = np.stack(patch_values)
        for lo, hi in zip(edges[:-1], edges[1:], strict=True):
            profiles.append(
                {
                    "edge_distance_interval": [lo, hi],
                    "prediction": describe(tiled[:, (edge_distance >= lo) & (edge_distance < hi)]),
                }
            )
        seam_values, interior_values = [], []
        for axis in (0, 1):
            difference = np.abs(np.diff(p, axis=axis))
            valid = np.isfinite(difference)
            seam = np.zeros(difference.shape, bool)
            for patch in block_patches:
                c, r, c1, r1 = patch["local_core"]
                if axis == 0 and r > 0:
                    seam[r - 1, c:c1] = True
                if axis == 1 and c > 0:
                    seam[r:r1, c - 1] = True
            seam_values.extend(difference[valid & seam])
            interior_values.extend(difference[valid & ~seam])
        _, components = connected_components(mask & (t == 0))
        result.append(
            {
                "block_id": block,
                "evidence_class": "POST_MORTEM_EVAL_EVIDENCE",
                "n": int(mask.sum()),
                "T_native": describe(truth[mask]),
                "B0": describe(base[mask]),
                "R_target": describe(tv),
                "R_pred": zero_summary(pv),
                "residual_error": describe(pv - tv),
                "T_native_constant": bool(np.ptp(truth[mask]) == 0),
                "B_proxy_exactly_equals_target_fraction": float((base[mask] == truth[mask]).mean()),
                "target_exact_zero_fraction": float((tv == 0).mean()),
                "zero_connected_components": components,
                "spectra": spectra,
                "target_slope": describe(attrs["slope"][mask]),
                "target_curvature": describe(attrs["curvature"][mask]),
                "constant_bias_energy_fraction": ratio(
                    float(pv.mean() ** 2), float(np.mean(pv**2))
                ),
                "core_edge_profiles": profiles,
                "seam_neighbor_abs_difference": describe(np.asarray(seam_values)),
                "interior_neighbor_abs_difference": describe(np.asarray(interior_values)),
                "interpretation": "spatial associations and edge profiles are descriptive; neither "
                "spectral causation nor tile causation identified",
            }
        )
    return {
        "evidence_class": "POST_MORTEM_EVAL_EVIDENCE",
        "selection_sealed_before_postmortem": selection,
        "saved_predictions": identity(RUN / "eval_predictions_norm.npy"),
        "blocks": result,
        "PROXY_EVAL_NEW_FORWARDS": 0,
        "comparison": "r002_c008 tests exact identity; r000_c002 has nonzero target and "
        "must not be assumed to share its mechanism",
    }


def markdown_table(headers, records):
    def cell(value):
        if isinstance(value, float):
            return f"{value:.8g}"
        return str(value).replace("|", "\\|")

    return "\n".join(
        [
            "| " + " | ".join(cell(h) for h in headers) + " |",
            "| " + " | ".join(["---"] * len(headers)) + " |",
        ]
        + ["| " + " | ".join(cell(v) for v in row) + " |" for row in records]
    )


def report(out, decision, curve, diagnostics, spectral, balance, trade, epochs, score, post):
    path = ROOT / "docs/V1_1_S02_PROXY_TRAINING_DIAGNOSIS.md"
    exclusive(path)
    table = markdown_table
    flat_dev = next(
        r
        for r in read(out / "spatial_zero_regions.json")["DEV"]
        if r["block_id"] == "r001_c008" and r["mask"] == "exact_zero"
    )
    flat_neighbors = flat_dev["spatial_neighbor_diagnostics"]
    text = [
        "# S02-I11 — diagnóstico causal do primeiro treinamento proxy M1\n",
        "## 1. Objetivo\n\nDiagnosticar M1 e selecionar uma única hipótese futura com TRAIN/DEV. "
        "Trata-se de diagnóstico observacional; mecanismos causais não são"
        " identificados por este experimento único.",
        "## 2. Baseline\n\nHEAD `" + EXPECTED + "`, branch `feature/hydrology-sr-v1.1`. "
        "B0 é B_proxy; o residual físico é float64(T_native) − float64(B_proxy). "
        "Mesmos splits I09 run05, suporte160/core128, sem sobreposição dos"
        " cores; 35/8/20 macroblocks TRAIN/DEV/EVAL.",
        "## 3. Resultado M1 e errata\n\nM1 permanece **REJECT_PROXY**. Checkpoint SHA256 `"
        + CHECKPOINT_SHA
        + "`. "
        "Errata01: MAE_B0=0 atribui improvement=0 à mediana e exige "
        "MAE_M1=0 no gate separado baseline_zero; sem epsilon. "
        "Mediana corrigida 0.20086738231147533; macro MAE/RMSE, "
        "median_5percent, fraction_70percent, bootstrap_upper "
        "e structural PASS. Somente baseline_zero FAIL. A melhora de "
        "médias e de 18/20 blocos não satisfaz uma conjunção que exige "
        "identidade exata em todos os blocos B0=0. "
        "No EVAL selado, macro MAE passou de 2.06785250 para 1.56542985 m; macro RMSE "
        "de 2.93809314 para 2.22171842 m. Os ganhos médios são compatíveis com redução de "
        "erro em residual alto, mesmo havendo correção espúria em residual baixo: "
        "a tabela de tradeoff TRAIN/DEV documenta essa combinação. O gate estrutural "
        "mede outros endpoints/tolerâncias; seu PASS não implica identidade exata.",
        "## 4. Consumo de EVAL\n\n`PROXY_EVAL_V2_STATUS = " + EVAL_STATUS + "`. "
        "Uso atual somente POST_MORTEM_DIAGNOSTIC. `FUTURE_M2_REUSE_OF_EVAL_V2 = "
        + EVAL_REUSE
        + "`. "
        "A seleção TRAIN/DEV foi selada antes do post-mortem; autenticar "
        "hashes de EVAL não é um novo forward.",
        "## 5. Curva de aprendizado\n\nUnidade da tabela: MAE normalizado; "
        "multiplicar pelo scale congelado "
        f"{m1.SCALE} para metros. Sinal **{curve['TRAINING_HORIZON_SIGNAL']}**. "
        f"OLS20–30={curve['epochs20_30_linear']['slope']:.9g}/época; "
        f"queda relativa20→30={curve['relative_drop_20_to30']:.6%}. "
        "Diferenças e rolling slopes são descritivos, com correlação "
        "serial; nenhuma época ótima extrapolada.\n\n"
        + table(
            ["época", "DEV MAE", "ΔMAE", "melhora relativa", "slope5", "best-so-far"],
            [
                [
                    r[k]
                    for k in (
                        "epoch",
                        "DEV_MAE",
                        "difference",
                        "relative_improvement",
                        "rolling_slope_5",
                        "best_so_far",
                    )
                ]
                for r in curve["epochs"]
                if r["epoch"] >= 20
            ],
        ),
        "## 6. Shrinkage do residual\n\n"
        + table(
            [
                "split",
                "std ratio",
                "meanabs ratio",
                "RMS ratio",
                "OLS slope",
                "intercept",
                "Pearson",
                "Spearman",
                "sign agreement",
            ],
            [
                [s]
                + [
                    diagnostics[s]["pooled_descriptive_only"][k]
                    for k in (
                        "std_ratio",
                        "mean_abs_ratio",
                        "RMS_ratio",
                        "descriptive_OLS_slope",
                        "descriptive_OLS_intercept",
                        "Pearson",
                        "Spearman",
                        "sign_agreement",
                    )
                ]
                for s in ("TRAIN", "DEV")
            ],
        )
        + "\n\nEstatísticas pooled são descritivas; as métricas por macroblock estão nos JSON. "
        "Spearman usa até200000 pares amostrados com seed42; Pearson/OLS "
        "usam todos. Inclinação não é gain produtivo. "
        "Magnitude conservadora pode resultar de previsibilidade limitada,"
        " otimização ou loss; não se atribui causalidade exclusivamente à "
        "L1.",
        "## 7. Target zero\n\n"
        + table(
            [
                "split",
                "n",
                "fração target=0",
                "mean pred",
                "meanabs pred",
                "std pred",
                "maxabs",
                "fração pred=0",
            ],
            [
                [
                    s,
                    diagnostics[s]["pooled_low_target"]["zero"]["n"],
                    diagnostics[s]["pooled_low_target"]["zero_target_fraction"],
                ]
                + [
                    diagnostics[s]["pooled_low_target"]["zero"][k]
                    for k in ("mean", "mean_abs", "std", "max_abs", "fraction_exactly_zero")
                ]
                for s in ("TRAIN", "DEV")
            ],
        )
        + "\n\nQuantis assinados/absolutos, frações<=.001/.005/.01/.02/.05 e "
        "todos os blocos constam de zero_target_analysis.json. "
        "spatial_zero_regions.json conta todos os componentes "
        "4-conectados, incluindo pixels isolados; detalha os dez maiores "
        "por bloco/máscara, "
        "com área física aproximada, elevação, slope, variância B/spectral"
        " e predictions. Regiões são recortadas pela união dos cores "
        "elegíveis. No análogo DEV perfeitamente plano r001_c008, as correlações de pred "
        f"entre vizinhos são {flat_neighbors[0]['Pearson']:.5f} "
        f"e {flat_neighbors[1]['Pearson']:.5f}. "
        "Isso mostra estrutura espacial na falsa correção, além de ruído pixelwise independente; "
        "não identifica sua causa. Os demais blocos/máscaras incluem a mesma medida.",
        "## 8. Target near-zero\n\n"
        + table(
            [
                "split",
                "limite |target|",
                "n",
                "B0 MAE",
                "M1 MAE",
                "n não-zero",
                "B0 MAE não-zero",
                "M1 MAE não-zero",
            ],
            [
                [
                    s,
                    k,
                    r["n"],
                    r["B0_MAE"],
                    r["M1_MAE"],
                    r["nonzero_target_n"],
                    r["nonzero_target_B0_MAE"],
                    r["nonzero_target_error"].get("mean_abs"),
                ]
                for s in ("TRAIN", "DEV")
                for k, r in diagnostics[s]["pooled_low_target"]["near"].items()
            ],
        )
        + "\n\nOs nove bins fixos e suas fronteiras foram registrados antes dos novos forwards. "
        "Magnitude_bins, MAE, bias, médias e sign agreement por "
        "bloco/split constam de residual_calibration_*.json. "
        "Nenhum limiar de M2 foi escolhido.",
        "## 9. Análogos DEV\n\n"
        + table(
            ["bloco", "B0 MAE", "M1 MAE", "zero fraction", "MAE target<=.1"],
            [
                [
                    b["block_id"],
                    b["calibration"]["target"]["mean_abs"],
                    b["calibration"]["error"]["mean_abs"],
                    b["low_target"]["zero_target_fraction"],
                    b["low_target"]["near"]["0.1"]["M1_MAE"],
                ]
                for b in diagnostics["DEV"]["blocks"]
            ],
        )
        + "\n\nOs dados espaciais complementam a tabela com terreno/variância;"
        " a decisão utiliza esses domínios de desenvolvimento, sem "
        "thresholds derivados de EVAL.",
        "## 10. False detail espectral\n\nSinal **"
        + spectral["SPECTRAL_FALSE_DETAIL_SIGNAL"]
        + "**.\n\n"
        + table(
            [
                "split",
                "Pearson textura vs |pred|",
                "Pearson parcial",
                "fração blocos positiva",
                "meanabs baixa textura",
                "meanabs alta textura",
            ],
            [
                [
                    s,
                    spectral["global_descriptive"][s]["texture_abs_prediction"]["Pearson"],
                    spectral["global_descriptive"][s][
                        "partial_Pearson_controlling_abs_target_slope_Broughness"
                    ],
                    spectral["fraction_positive_block_associations"][s],
                    spectral["global_descriptive"][s]["low_high_variance"]["low_variance"][
                        "predicted"
                    ].get("mean_abs"),
                    spectral["global_descriptive"][s]["low_high_variance"]["high_variance"][
                        "predicted"
                    ].get("mean_abs"),
                ]
                for s in ("TRAIN", "DEV")
            ],
        )
        + "\n\nTextura=RMS do std local3x3 dos cinco canais, dividido pelos "
        "std TRAIN congelados; separador é a mediana TRAIN no domínio "
        "|target|<=.1. "
        "Bandas e gradientes individuais no JSON. Associações não são "
        "feature importance causal; terreno, cobertura espectral e zeros "
        "de preenchimento confundem a interpretação.",
        "## 11. Balanço da loss TRAIN\n\n"
        + table(
            ["grupo (sobrepostos)", "pixel fraction", "L1 fraction"],
            [[k, r["pixel_fraction"], r["L1_fraction"]] for k, r in balance["groups"].items()],
        )
        + f"\n\nCV dos pesos pixelwise entre blocos={balance['pixel_weight_CV']:.6g}; "
        f"razão max/min={balance['max_to_min_pixel_weight']:.6g}; "
        f"corr peso/meanabs target={balance['weighting_vs_target_correlation']}. "
        "Cada bloco tem patch count, valid pixels e contribuição no JSON. "
        "Loss aproximada reavaliada no checkpoint selecionado/eval-mode, "
        "não reconstrução das contribuições históricas de gradiente em "
        "train-mode. Pixel share mede frequência; L1 share mede erro "
        "restante, não demonstra pressão de gradiente suficiente. "
        "Seleção DEV equal-macroblock e treino pixelwise usam ponderações distintas.",
        "## 12. Tradeoff macroblock\n\n**"
        + trade["TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY"]
        + "**.\n\n"
        + table(
            ["split", "ΔMAE blocos meanabs target<=.1", "ΔMAE blocos meanabs target>1"],
            [
                [
                    s,
                    trade["splits"][s]["low_residual_macro_delta"],
                    trade["splits"][s]["high_residual_macro_delta"],
                ]
                for s in ("TRAIN", "DEV")
            ],
        )
        + "\n\nΔMAE=M1−B0. Todos os blocos e bins fixos no JSON, sem remover "
        "casos desfavoráveis. Observação conjunta não comprova conflito "
        "causal da loss.",
        "## 13. Progressão dos checkpoints\n\n"
        + table(
            ["época DEV", "MAE zero", "MAE <=.1", "std ratio", "meanabs ratio"],
            [
                [
                    r["epoch"],
                    r["low_target"]["zero"]["mean_abs"],
                    r["low_target"]["near"]["0.1"]["M1_MAE"],
                    r["calibration"]["std_ratio"],
                    r["calibration"]["mean_abs_ratio"],
                ]
                for r in epochs["checkpoints"]
            ],
        )
        + "\n\n1/5/15/25/30 preservados;10/20 indisponíveis porque não foram "
        "novos melhores checkpoints. "
        "Inferência DEV somente, com BN congelado, sem adaptação, "
        "optimizer ou seleção de novo checkpoint. "
        "A ausência histórica de RMSE DEV por época permanece a limitação "
        "aceita em I10; RMSE final existe.",
        "## 14. Post-mortem EVAL\n\nClasse **POST_MORTEM_EVAL_EVIDENCE**; "
        "somente predictions persistidas.\n\n"
        + table(
            [
                "bloco",
                "T constante",
                "B=T fraction",
                "target=0 fraction",
                "B0 MAE",
                "M1 MAE",
                "pred bias",
                "pred std",
                "energia bias constante",
            ],
            [
                [
                    r["block_id"],
                    r["T_native_constant"],
                    r["B_proxy_exactly_equals_target_fraction"],
                    r["target_exact_zero_fraction"],
                    r["R_target"]["mean_abs"],
                    r["residual_error"]["mean_abs"],
                    r["R_pred"]["mean"],
                    r["R_pred"]["std"],
                    r["constant_bias_energy_fraction"],
                ]
                for r in post["blocks"]
            ],
        )
        + "\n\nr002_c008 falha identidade exata; um bias/padrão pequeno ainda viola B0=0→M1=0. "
        "r000_c002 contém residual não-zero: sua regressão não é uma "
        "segunda prova de falha baseline_zero. "
        "Variabilidade Sentinel, correlações, perfis por distância da "
        "borda do core e diferenças entre vizinhos nas seams "
        "estão em eval_postmortem.json; não identificam causalidade "
        "espectral ou imprint por si sós. "
        "Em r002_c008, Sentinel tem std não-zero nos cinco canais; Pearson NDVI/pred é "
        "0.16915 (demais bandas |r|<.081). Bias constante explica21.26% da energia de pred; "
        "há também variação espacial. MAE pred a0–1pixel da borda do core é0.01145 m contra "
        "0.00382 m no interior32–64; diferenças entre vizinhos nas seams são0.01187 m contra "
        "0.00420 m fora delas: sinal descritivo de imprint do suporte/tile. Em r000_c002 "
        "a razão seam/interior é1.0035 e não há o mesmo perfil de borda; não há suporte "
        "para atribuir as duas regressões ao mesmo mecanismo. Essas observações são "
        "POST_MORTEM_EVAL_EVIDENCE e não motivam uma intervenção adicional. "
        "Nenhum resultado EVAL entra no scorecard/seleção da próxima hipótese.",
        "## 15. Hipóteses\n\n"
        + table(
            ["hipótese", "status"],
            [[h, score[h]["status"]] for h in ("H1", "H2", "H3", "H4", "H5")],
        )
        + "\n\nH1 exige curva descendente, melhora material de zero/near-zero,"
        " ausência de degradação tardia e amplitude mais próxima do "
        "target. "
        "H2 identifica shrinkage descritivo, sem isolar L1. H3 tem suporte parcial: não-zero "
        "persiste, mas erro zero melhora materialmente; o critério temporal de estagnação não "
        "é satisfeito. H4 avalia piso low-residual; "
        "H5 não é identificável sem experimento controlado. Regras e "
        "prioridades de seleção foram registradas antes das novas predictions. A revisão "
        "interpretativa de H3 corrige sua rotulagem sem alterar a escolha B e sem novos forwards.",
        "## 16. Única próxima hipótese\n\n**" + decision["NEXT_TRAINING_HYPOTHESIS"] + "**. "
        "Escolha baseada exclusivamente nos sinais TRAIN/DEV registrados "
        "em hypothesis_scorecard.json. "
        "B é sustentada pelo piso generalizado em TRAIN/DEV, pelo análogo DEV r001_c008 e "
        "pela degradação near-zero ao longo do treino. Zero DEV melhora de 0.06760975 para "
        "0.01135834 m entre1→30, enquanto MAE <=.1 sobe de 0.13012045 para 0.14604104 m "
        "(na época5 era0.07763207). Entre25→30 também piora nesse domínio. Por isso A não "
        "satisfaz a condição de identidade/near-zero não degradada, apesar da curva global "
        "descendente. E tem associação inconsistente entre TRAIN e DEV; C não tem evidência "
        "de dominância amostral; D não é identificável neste experimento. "
        "A classe selecionada é uma hipótese de intervenção para desenho "
        "posterior; não demonstra que a intervenção resolverá a falha. "
        "Não combina classes, não fixa epochs/loss/pesos/gating e não executa M2.",
        "## 17. Futuro holdout\n\n`M2_INDEPENDENT_EVAL_REQUIREMENT = " + HOLDOUT + "`. "
        "Investigar separadamente geografia/source ampliado, novos "
        "macroblocks nunca usados, outro mosaico compatível ou corpus "
        "externo. "
        "Nenhum holdout foi construído aqui. TRAIN/DEV seguem disponíveis;"
        " EVAL v2 permanece benchmark histórico/post-mortem.",
        "## 18. Claims e limitações\n\nEscopo: "
        "M1_PROXY_POSTMORTEM_AND_NEXT_HYPOTHESIS_SELECTION_ONLY. "
        "M1 melhora médias no proxy e falha baseline_zero. Este estudo "
        "descreve curva, calibração, abstention e associações; "
        "não valida melhor DEM10m, não promete superioridade M2 ou "
        "eficácia de mais epochs/nova loss. "
        "Quantis/pooled não substituem gates macroblock; correlação não é causalidade. "
        "Uma rede contínua sem restrição de identidade não garante zero "
        "matemático com treinamento finito. "
        "Os critérios descritivos I11 não alteram nenhum gate I08/I10.\n\n"
        + table(["campo", "valor"], list(decision.items())),
        "## 19. Validação\n\nResultados executados em validation.json; "
        "auditoria de preservação em artifact_audit.json e "
        "manifest_after.json. "
        "Testes cobrem fronteiras exatas, errata, regressão/trend, pesos, "
        "identidade, proibição de forward EVAL/optimizer, escolha única e "
        "overwrite. "
        "run01 I11 foi interrompido antes de inferência por hash de buffer escalar; run02 "
        "produziu todas as predições e a seleção B, mas superestimou suporte temporal de H3. "
        "run03 reutiliza os mesmos bytes de predição, corrige essa interpretação e preserva "
        "as tentativas anteriores. Nenhum forward foi repetido para a revisão. "
        "manifest_before.json autentica os arquivos preservados; os "
        "manifests novos autenticam os artefatos I11. "
        "Nenhum commit/push, alteração de produção, treinamento ou checkpoint novo.",
        "## 20. Próxima etapa\n\n`"
        + decision["NEXT_STAGE"]
        + "`. Somente desenho posterior; nenhum treino M2 automático.",
    ]
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(text) + "\n")


def phase_analyze(out):
    exclusive(out / "analyze_started.json", out / "decision.json")
    assert_script(out)
    data = authenticate(out)
    m1.verify_records(read(out / "prediction_manifest.json"))
    write(out / "analyze_started.json", {"utc": m1.corpus.now()})
    curve = learning_curve(rows(RUN / "dev_history.jsonl"))
    curve["training_history"] = rows(RUN / "training_history.jsonl")
    write(out / "learning_curve_analysis.json", curve)
    pairs, features, offsets, diagnostics, predictions = {}, {}, {}, {}, {}
    for split in ("TRAIN", "DEV"):
        predictions[split] = np.load(out / f"pred_{split.lower()}_epoch30.npy", mmap_mode="r")
        pairs[split], features[split], offsets[split] = extract_split(
            data, split, predictions[split], out
        )
        diagnostics[split] = split_diagnostics(pairs[split], offsets[split])
        write(out / f"residual_calibration_{split.lower()}.json", diagnostics[split])
        print(json.dumps({"calibration_complete": split}), flush=True)
    write(out / "core_offsets.json", offsets)
    write(
        out / "zero_target_analysis.json",
        {
            s: diagnostics[s]["pooled_low_target"]["zero"]
            | {"target_pixel_fraction": diagnostics[s]["pooled_low_target"]["zero_target_fraction"]}
            for s in diagnostics
        },
    )
    write(
        out / "near_zero_analysis.json",
        {s: diagnostics[s]["pooled_low_target"]["near"] for s in diagnostics},
    )
    spectral = spectral_diagnostics(
        pairs["TRAIN"], features["TRAIN"], pairs["DEV"], features["DEV"], offsets
    )
    write(out / "spectral_false_detail.json", spectral)
    balance = domain_balance(pairs["TRAIN"][:, 0], pairs["TRAIN"][:, 1], offsets["TRAIN"])
    write(out / "train_loss_domain_balance.json", balance)
    trade = tradeoff(diagnostics)
    write(out / "macroblock_tradeoff.json", trade)
    spatial = {s: regions(data, s, predictions[s]) for s in ("TRAIN", "DEV")}
    write(out / "spatial_zero_regions.json", spatial)
    epochs = epoch_diagnostics(data, out)
    write(out / "epoch_checkpoint_diagnostics.json", epochs)
    score = hypothesis_scorecard(curve, diagnostics, epochs, spectral, balance, trade)
    write(out / "hypothesis_scorecard.json", score)
    selection_evidence = [
        identity(out / name)
        for name in (
            "learning_curve_analysis.json",
            "residual_calibration_train.json",
            "residual_calibration_dev.json",
            "spectral_false_detail.json",
            "train_loss_domain_balance.json",
            "macroblock_tradeoff.json",
            "epoch_checkpoint_diagnostics.json",
            "hypothesis_scorecard.json",
        )
    ]
    write(
        out / "train_dev_hypothesis_selection.json",
        {
            "selected_class": score["NEXT_TRAINING_HYPOTHESIS"],
            "selection_evidence": selection_evidence,
            "EVAL_used": False,
            "utc": m1.corpus.now(),
        },
    )
    post = eval_postmortem(data, out)
    write(out / "eval_postmortem.json", post)
    chosen = score["NEXT_TRAINING_HYPOTHESIS"]
    decision = {
        "M1_RESULT": "REJECT_PROXY",
        "M1_CHECKPOINT_SHA256": CHECKPOINT_SHA,
        "ERRATA_APPLIED": True,
        "PROXY_EVAL_V2_STATUS": EVAL_STATUS,
        "FUTURE_M2_REUSE_OF_EVAL_V2": EVAL_REUSE,
        "PROXY_EVAL_NEW_FORWARDS": 0,
        "TRAINING_HORIZON_SIGNAL": curve["TRAINING_HORIZON_SIGNAL"],
        "RESIDUAL_SHRINKAGE": score["H2"]["status"],
        "ZERO_TARGET_PIXEL_FRACTION_TRAIN": diagnostics["TRAIN"]["pooled_low_target"][
            "zero_target_fraction"
        ],
        "ZERO_TARGET_M1_MEAN_ABS_TRAIN": diagnostics["TRAIN"]["pooled_low_target"]["zero"][
            "mean_abs"
        ],
        "ZERO_TARGET_M1_MEAN_ABS_DEV": diagnostics["DEV"]["pooled_low_target"]["zero"]["mean_abs"],
        "NEAR_ZERO_DOMAIN_FAILURE": score["H4"]["status"],
        "SPECTRAL_FALSE_DETAIL_SIGNAL": spectral["SPECTRAL_FALSE_DETAIL_SIGNAL"],
        "TRAIN_LOSS_DOMAIN_IMBALANCE": score["TRAIN_LOSS_DOMAIN_IMBALANCE"],
        "TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY": trade["TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY"],
        "BEST_EPOCH_AT_LIMIT": curve["BEST_EPOCH_AT_LIMIT"],
        "NEXT_TRAINING_HYPOTHESIS": chosen,
        "M2_INDEPENDENT_EVAL_REQUIREMENT": HOLDOUT,
        "TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "NEW_CHECKPOINT": False,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "S02_I12_ADDITIONAL_PROXY_DIAGNOSTICS"
        if chosen == CLASSES[5]
        else "S02_I12_" + chosen + "_DESIGN",
        "CLAIM_SCOPE": "M1_PROXY_POSTMORTEM_AND_NEXT_HYPOTHESIS_SELECTION_ONLY",
    }
    write(out / "decision.json", decision)
    report(out, decision, curve, diagnostics, spectral, balance, trade, epochs, score, post)
    print(json.dumps(decision), flush=True)


def phase_verify(out):
    exclusive(out / "manifest_after.json", out / "artifact_audit.json", BASE / "active_run.json")
    assert_script(out)
    authenticate(out)
    before = read(out / "manifest_before.json")
    m1.verify_records(before["protected_files"])
    for ref, digest in before["git"]["refs"].items():
        require(m1.design.git("rev-parse", ref) == digest, "BLOCKED_REF_CHANGED")
    log = rows(out / "development_forward_log.jsonl")
    require(all(r["split"] in ("TRAIN", "DEV") for r in log), "BLOCKED_EVAL_MODEL_FORWARD")
    require(
        sum(len(r["patch_ids"]) for r in log if r["split"] == "TRAIN") == 1201,
        "BLOCKED_TRAIN_COUNT",
    )
    require(
        sum(len(r["patch_ids"]) for r in log if r["split"] == "DEV") == 272 * 5, "BLOCKED_DEV_COUNT"
    )
    decision = read(out / "decision.json")
    require(
        decision["M1_RESULT"] == "REJECT_PROXY"
        and decision["OPTIMIZER_STEPS"] == 0
        and decision["PROXY_EVAL_NEW_FORWARDS"] == 0
        and not decision["TRAINING_EXECUTED"],
        "BLOCKED_SCOPE",
    )
    require(
        decision["NEXT_TRAINING_HYPOTHESIS"] in CLASSES
        and read(out / "hypothesis_scorecard.json")["number_of_selected_hypothesis_classes"] == 1,
        "BLOCKED_SELECTION",
    )
    validation = read(out / "validation.json")
    require(validation["status"] == "PASS", "BLOCKED_VALIDATION")
    write(
        out / "artifact_audit.json",
        {
            "protected_files_verified": len(before["protected_files"]),
            "all_protected_bytes_unchanged": True,
            "HEAD": EXPECTED,
            "checkpoint_sha256": sha(RUN / "selected_checkpoint.pt"),
            "PROXY_EVAL_NEW_FORWARDS": 0,
            "TRAINING_EXECUTED": False,
            "OPTIMIZER_STEPS": 0,
            "NEW_CHECKPOINT": False,
            "model_state_and_BN_unchanged_during_inference": True,
            "production_unchanged": True,
            "new_development_forward_batches": 0
            if "source_manifest" in read(out / "prediction_manifest.json")
            else len(log),
            "new_development_forward_patches": 0
            if "source_manifest" in read(out / "prediction_manifest.json")
            else 2561,
            "I11_total_new_development_patches_in_source_run02": 2561,
            "git_status": m1.design.git("status", "--short"),
            "validation": identity(out / "validation.json"),
        },
    )
    files = [identity(p) for p in sorted(out.rglob("*")) if p.is_file()]
    deliverables = [
        identity(ROOT / p)
        for p in (
            "scripts/diagnose_sr_proxy_m1.py",
            "tests/unit/test_sr_proxy_m1_diagnosis.py",
            "docs/V1_1_S02_PROXY_TRAINING_DIAGNOSIS.md",
        )
    ]
    write(
        out / "manifest_after.json",
        {
            "files": files,
            "deliverables": deliverables,
            "HEAD": EXPECTED,
            "claim_scope": decision["CLAIM_SCOPE"],
        },
    )
    write(
        BASE / "active_run.json",
        {
            "run": out.name,
            "manifest": identity(out / "manifest_after.json"),
            "decision": identity(out / "decision.json"),
        },
    )
    print(
        json.dumps({"verified": True, "protected_files": len(before["protected_files"])}),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase", required=True, choices=("prepare", "predict", "reuse", "analyze", "verify")
    )
    parser.add_argument("--output", type=Path, default=BASE / "run03")
    args = parser.parse_args()
    check_output(args.output)
    phases = {
        "prepare": phase_prepare,
        "predict": phase_predict,
        "reuse": phase_reuse,
        "analyze": phase_analyze,
        "verify": phase_verify,
    }
    started = time.monotonic()
    phases[args.phase](args.output)
    print(
        json.dumps({"phase": args.phase, "elapsed_seconds": time.monotonic() - started}), flush=True
    )


if __name__ == "__main__":
    main()
