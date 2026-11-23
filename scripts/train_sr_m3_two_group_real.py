"""Two-group M3 experiment, approved full-span strips, blind confirmation.

The verifier hashes opaque bytes only: no raster/model imports or scientific
recomputation. Run output is append-only; checkpoints are replaced only while
their candidate is actively training, before the final result seal.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
HEAD = "4154e409c5ea765fc6d3edcb654f13bee226b325"
BRANCH = "feature/hydrology-sr-v1.1"
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-TWO-GROUP-TRAINING")
DIAG = ROOT / "outputs/diagnostics"
R0 = DIAG / "S02-I16A-M3-R0-retraining-design/run01"
R0_SHA = "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
STAGES = [
    (
        "S02-I16A-M3-R14-geosampa-gap-causal-continuous-mdt",
        "g01",
        "594cd17471d0eb98c649ddef3058030516ef4e51f7eb0b978eb1247f0f5ce22e",
    ),
    (
        "S02-I16A-M3-R15-second-real-target-group",
        "g02",
        "67651b0b6d3b36b7b6f842a9a24404c3397f5bd789042ddc1ffa382a468074de",
    ),
]
SPLITS = ("TRAIN", "DEV", "M3_CONFIRM")
RESULT_KEY = "M3_TWO_GROUP_TRAINING_RESULT_SHA256"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def receipt(path):
    path = Path(path)
    before = path.stat()
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    after = path.stat()
    require(
        (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
        f"CONCURRENT_MUTATION: {path}",
    )
    return {"sha256": h.hexdigest(), "bytes": after.st_size, "mtime_ns": after.st_mtime_ns}


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], cwd=ROOT, text=True
    ).strip()


def baseline():
    require(git("rev-parse", "HEAD") == HEAD, "BASELINE_HEAD_MISMATCH")
    require(git("branch", "--show-current") == BRANCH, "BRANCH_MISMATCH")


def authenticate():
    baseline()
    inputs, groups = {}, []

    def bind(path, expected=None):
        path = Path(path)
        actual = receipt(path)
        if expected:
            require(
                all(actual[k] == expected[k] for k in expected if k in actual),
                f"AUTHENTICATION_FAILURE: {path}",
            )
        inputs[path.as_posix()] = actual

    bind(R0 / "m3_retraining_design.json", {"sha256": R0_SHA})
    design = read(R0 / "m3_retraining_design.json")
    for name, sha in design["contracts_sha256"].items():
        bind(R0 / name, {"sha256": sha})
    for stage, short, sha in STAGES:
        directory = DIAG / stage / "run01"
        bind(directory / "result_manifest.json", {"sha256": sha})
        seal = read(directory / "result_manifest.json")
        group_path = directory / f"m3_{short}_group_manifest.json"
        bind(group_path, seal["artifacts"][group_path.name])
        group = read(group_path)
        require(
            group["GROUP_ELIGIBLE"] and group["grid"]["shape"] == [640, 640], "GROUP_NOT_QUALIFIED"
        )
        for row in group["files"].values():
            bind(row["path"], row)
        data = Path(f"D:/teste_fathom_SR/S02-I16A-M3-R{'14' if short == 'g01' else '15'}")
        paths = [
            data / "vertical/t10_egm2008.tif",
            data
            / "fabdem"
            / ("b10_fabdem_egm2008.tif" if short == "g01" else "g02_b10_fabdem_egm2008.tif"),
        ]
        paths += [
            data / "sentinel/aligned" / name
            for name in (
                "B04_reflectance.tif",
                "B03_reflectance.tif",
                "B02_reflectance.tif",
                "B08_reflectance.tif",
                "ndvi.tif",
            )
        ]
        for path in paths:
            require(path.as_posix() in seal["inputs"], f"UNSEALED_RASTER: {path}")
            bind(path, seal["inputs"][path.as_posix()])
        groups.append(
            {
                "short": short,
                "group_id": group["GROUP_ID"],
                "grid": group["grid"],
                "rasters": [p.as_posix() for p in paths],
            }
        )
    for relative in (
        "scripts/design_sr_m3_retraining.py",
        "scripts/design_sr_proxy_m2_loss.py",
        "tests/unit/test_sr_m3_retraining_design.py",
        "scripts/establish_sr_scientific_baseline.py",
        "scripts/train_sr_m3_two_group_real.py",
        "tests/unit/test_sr_m3_two_group_real_training.py",
        "src/dtm_sr/ml/deepdem_smp_unet.py",
    ):
        bind(ROOT / relative)
    return {"inputs": inputs, "groups": groups, "training": design["training"]}


def contains(outer, inner):
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and inner[2] <= outer[2]
        and inner[3] <= outer[3]
    )


def intersection(a, b):
    box = [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
    return box if box[0] < box[2] and box[1] < box[3] else None


def polygon(box, grid):
    r0, c0, r1, c1 = box
    x, y = grid["xmin"], grid["ymax"]
    return [
        [x + 10 * c0, y - 10 * r0],
        [x + 10 * c1, y - 10 * r0],
        [x + 10 * c1, y - 10 * r1],
        [x + 10 * c0, y - 10 * r1],
        [x + 10 * c0, y - 10 * r0],
    ]


def split_contract(groups, training):
    geometry = training["patch_geometry"]
    support, core, meta = (geometry[k] for k in ("support_px", "core_px", "meta_px"))
    phase = meta - support
    guard = (meta - phase - core) // 2
    require((support, core, meta, guard) == (160, 128, 224, 16), "R0_GEOMETRY_CHANGED")
    records = []
    for group in groups:
        boxes = {
            "DEV": [0, 0, 128, 640],
            "TRAIN": [128 + guard, 0, 512 - guard, 640],
            "M3_CONFIRM": [512, 0, 640, 640],
        }
        if group["short"] == "g02":
            boxes = {k: [b[1], b[0], b[3], b[2]] for k, b in boxes.items()}
        records.append(
            {
                "group_id": group["group_id"],
                "short": group["short"],
                "crs": group["grid"]["crs"],
                "boxes_rc": boxes,
                "polygons": {k: polygon(b, group["grid"]) for k, b in boxes.items()},
            }
        )
    return {
        "GEOMETRY_AMENDMENT": "TWO_GROUP_FULL_SPAN_STRIPS_V1",
        "ORIGINAL_DEV_GEOMETRY": "640x640",
        "AMENDED_DEV_GEOMETRY_G01": "640x128",
        "AMENDED_DEV_GEOMETRY_G02": "128x640",
        "AMENDMENT_TIMING": "PRETRAIN_PREMETRIC",
        "AMENDMENT_REASON": "ORIGINAL_GEOMETRY_INFEASIBLE_WITH_TWO_640x640_GROUPS",
        "SCIENTIFIC_RESULT_SEEN_BEFORE_AMENDMENT": False,
        "GUARD_WIDTH": guard,
        "guard_units": "T10 pixels (10 m each)",
        "guard_derivation": "(maximum paired footprint 224 - phase offset 64 - core 128)/2 = 16. "
        "Additionally require the ENTIRE paired 224px TRAIN footprint inside TRAIN; "
        "the phase extension cannot consume the guard. Evaluation clips physical input support "
        "to its own strip and pads elsewhere with normalized zero, DEM mask=0. Thus all "
        "nonzero input support is disjoint, including phase views. No other split is decoded.",
        "maximum_complete_support_px": meta,
        "single_view_support_px": support,
        "groups": records,
        "SPLIT_FIRST_PATCH_EXTRACTION_SECOND": True,
        "selection": {
            "eligible": "finite stable output AND DEV macro MAE < B0 macro MAE",
            "rank": ["DEV_MAE", "DEV_RMSE", "candidate_id"],
            "checkpoint": training["checkpoint"],
            "confirm_access": "FORBIDDEN",
        },
        "metrics": {
            "pixelwise": ["MAE", "RMSE", "bias", "median_absolute_error"],
            "macro": "equal weight to each of the two DEV strips",
            "long_axis": "640px X G01; 640px Y G02; unchanged detrend/Hann/exact DFT bins",
            "full_square": "GEOMETRY_AMENDED; structural/hydro/local seam/phase/identity "
            "diagnostics on strip only, not selection gates; no rescaled thresholds",
        },
        "limitation": "training/dev/confirm share GeoSampa source family",
        "mitigation": "strict contiguous spatial splits + guard bands + blind M3_CONFIRM + "
        "later PEC/I15 independent checks",
        "R0_overrides": [
            "group-level split allocation and minimum group/block counts",
            "full-square evaluation geometry and its support requirements",
            "DEV eligibility/ranking explicitly replaced by approved amendment",
        ],
    }


def membership(contract):
    rows = []
    for group in contract["groups"]:
        for split in SPLITS:
            box = group["boxes_rc"][split]
            for r in range(0, 640, 128):
                for c in range(0, 640, 128):
                    full = [r - 16, c - 16, r + 208, c + 208]
                    if split == "TRAIN":
                        if not contains(box, full):
                            continue
                        target = [r, c, r + 128, c + 128]
                        effective = full
                    else:
                        target = intersection(box, [r, c, r + 128, c + 128])
                        if target is None:
                            continue
                        effective = intersection(box, [r - 16, c - 16, r + 144, c + 144])
                    row = {
                        "group_id": group["group_id"],
                        "short": group["short"],
                        "split": split,
                        "patch_id": f"{group['short']}_{split}_r{r:03d}_c{c:03d}",
                        "target_bounds_rc": target,
                        "input_support_bounds_rc": effective,
                        "paired_meta_bounds_rc": full if split == "TRAIN" else None,
                        "valid_fractions": None,
                        "validity_status": "NOT_READ_AT_GEOMETRY_FREEZE",
                    }
                    row["geometry_sha256"] = digest(row)
                    rows.append(row)
    require(
        all(
            any(r["split"] == s and r["short"] == g for r in rows)
            for s in SPLITS
            for g in ("g01", "g02")
        ),
        "EMPTY_SPLIT",
    )
    return {
        "patches": rows,
        "scientific_membership_sha256": digest(rows),
        "same_membership_all_four_candidates": True,
        "confirmation_validity": "SEALED_UNTIL_ONE_SHOT; no scientific validity filtering",
    }


def allowed_read(split):
    require(split in ("TRAIN", "DEV"), "M3_CONFIRM_SCIENTIFIC_READ_FORBIDDEN")


def read_region(group, split, box):
    allowed_read(split)
    import numpy as np
    import rasterio
    from rasterio.windows import Window

    r, c, r1, c1 = box
    arrays = []
    for path in group["rasters"]:
        with rasterio.open(path) as source:
            require((source.height, source.width) == (640, 640), "RASTER_GRID_CHANGED")
            require(source.crs.to_string() == group["grid"]["crs"], "CRS_CHANGED")
            require(tuple(source.transform)[:6] == tuple(group["grid"]["affine"]), "AFFINE_CHANGED")
            arrays.append(
                source.read(1, window=Window(c, r, c1 - c, r1 - r), masked=True)
                .astype("float64")
                .filled(np.nan)
            )
    truth, base, *spectral = arrays
    stack = np.stack([base, *spectral, np.isfinite(base).astype(float)])
    valid = np.isfinite(base) & np.isfinite(truth)
    return stack, truth, valid


def edge_values(t, v):
    import numpy as np

    gradients, orders = [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        h, w = t.shape
        a = (slice(0, h - dr), slice(max(0, -dc), w - max(0, dc)))
        b = (slice(dr, h), slice(max(0, dc), w + min(0, dc)))
        dt = (t[b] - t[a])[v[a] & v[b]]
        if dr == 0 or dc == 0:
            gradients.extend(np.abs(dt).tolist())
        orders.extend(np.abs(dt[np.abs(dt) > 0.02]).tolist())
    return gradients, orders


def fit_normalization(samples):
    import numpy as np

    channels = [[] for _ in range(6)]
    residuals, gradients, orders = [], [], []
    for row, x, t, v in samples:
        require(row["split"] == "TRAIN", "NORMALIZATION_NONTRAIN_SAMPLE_FORBIDDEN")
        sl = (slice(16, 144), slice(16, 144))
        xc, tc, vc = x[:, sl[0], sl[1]], t[sl], v[sl]
        for i in range(6):
            mask = np.isfinite(xc[i])
            if i == 5:
                mask &= np.isfinite(xc[1]) & np.isfinite(xc[4])
            channels[i].append(xc[i][mask])
        residuals.append((tc - xc[0])[vc])
        g, o = edge_values(tc, vc)
        gradients.extend(g)
        orders.extend(o)
    values = [np.concatenate(c) for c in channels]
    means = [float(a.mean(dtype=np.float64)) for a in values] + [0.0]
    stds = [float(a.std(dtype=np.float64)) for a in values] + [1.0]
    residual = np.concatenate(residuals)
    low = np.abs(residual) <= 0.1
    require(
        all(s > 0 for s in stds) and low.any() and (~low).any() and gradients and orders,
        "TRAIN_CALIBRATION_DOMAIN_EMPTY",
    )
    scale = float(np.sqrt(np.mean(residual**2)))
    require(scale > 0 and np.isfinite(means + stds + [scale]).all(), "NORMALIZATION_NONFINITE")
    return {
        "fit_split": "TRAIN",
        "support": "unique canonical TRAIN supervised cores only",
        "INPUT_MEAN": means,
        "INPUT_STD": stds,
        "TARGET_SCALE": scale,
        "canonical_valid_cells": len(residual),
        "P_LOW": float(low.mean()),
        "W_LOW": float(0.5 / low.mean()),
        "W_HIGH": float(0.5 / (~low).mean()),
        "scales": {
            "S_identity": max(0.01, float(np.sqrt(np.mean(residual[low] ** 2)))),
            "S_gradient": max(0.01, float(np.mean(gradients))),
            "S_order": max(0.01, float(np.mean(orders))),
            "S": scale,
        },
        "channel_valid_cell_counts": [len(a) for a in values],
        "DEV_contribution": 0,
        "M3_CONFIRM_contribution": 0,
    }


def normalize(x, norm):
    import numpy as np

    out = (x - np.asarray(norm["INPUT_MEAN"])[:, None, None]) / np.asarray(norm["INPUT_STD"])[
        :, None, None
    ]
    out[~np.isfinite(out)] = 0
    return out.astype("float32")


def make_model(architecture, config):
    import design_sr_m3_retraining as r0

    if architecture == r0.A0:
        import segmentation_models_pytorch as smp

        require(smp.__version__ == config["smp_version"], "SMP_VERSION_MISMATCH")
        return smp.Unet(**config["kwargs"])
    # Reuse the exact executable A1 reference from R0, avoiding a second implementation.
    path = ROOT / "tests/unit/test_sr_m3_retraining_design.py"
    spec = importlib.util.spec_from_file_location("m3_r0_architecture_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.A1Synthetic(config)


def configure_runtime():
    os.environ["GDAL_PAM_ENABLED"] = "NO"
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    import torch

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    return torch


def seed_all(torch):
    import numpy as np

    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)


def state_digest(model):
    h = hashlib.sha256()
    for key, value in model.state_dict().items():
        h.update(key.encode())
        h.update(value.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def loss_value(output, base, truth, valid, norm, loss_id):
    import design_sr_m3_retraining as r0
    import design_sr_proxy_m2_loss as m2

    residual = truth - base
    target = (residual / norm["TARGET_SCALE"]).float()
    loss = m2.core_weighted_l1(output, target, residual, valid, norm["W_LOW"], norm["W_HIGH"])
    if loss_id == r0.L1:
        terms = r0.synthetic_auxiliary_terms(
            output * norm["TARGET_SCALE"], base, truth, valid, norm["scales"]
        )
        coefficients = r0.loss_contract()[r0.L1]["coefficients"]
        loss = loss + sum(coefficients[k] * value for k, value in terms.items())
    return loss


def infer(model, raw, norm, box, device, phase=0):
    import numpy as np
    import torch

    x = normalize(raw, norm)
    prediction = np.full(raw.shape[1:], np.nan)
    coverage = np.zeros(raw.shape[1:], np.uint8)
    r0, c0, r1, c1 = box
    model.eval()
    with torch.no_grad():
        for r in range(phase - 128 if phase else 0, 640, 128):
            for c in range(phase - 128 if phase else 0, 640, 128):
                core = intersection(box, [r, c, r + 128, c + 128])
                if core is None:
                    continue
                support = intersection(box, [r - 16, c - 16, r + 144, c + 144])
                inputs = np.zeros((7, 160, 160), np.float32)
                a, b, d, e = support
                inputs[:, a - r + 16 : d - r + 16, b - c + 16 : e - c + 16] = x[
                    :, a - r0 : d - r0, b - c0 : e - c0
                ]
                output = model(torch.from_numpy(inputs[None]).to(device))[0, 0].cpu().numpy()
                a, b, d, e = core
                prediction[a - r0 : d - r0, b - c0 : e - c0] = (
                    output[a - r + 16 : d - r + 16, b - c + 16 : e - c + 16] * norm["TARGET_SCALE"]
                )
                coverage[a - r0 : d - r0, b - c0 : e - c0] += 1
    require((coverage == 1).all(), "INFERENCE_CORE_COVERAGE_FAILURE")
    return prediction


def compose(base, correction):
    return base + correction


def pixel_metrics(prediction, truth, valid):
    import numpy as np

    error = (prediction - truth)[valid]
    require(error.size > 0 and np.isfinite(error).all(), "NONFINITE_OR_EMPTY_DEV_OUTPUT")
    return {
        "MAE": float(np.abs(error).mean()),
        "RMSE": float(np.sqrt(np.mean(error**2))),
        "bias": float(error.mean()),
        "median_absolute_error": float(np.median(np.abs(error))),
        "valid_cells": int(error.size),
    }


def summarize(blocks):
    import numpy as np

    return {
        key: float(np.mean([b[key] for b in blocks]))
        for key in ("MAE", "RMSE", "bias", "median_absolute_error")
    }


def choose_candidate(records, baseline_mae):
    eligible = [r for r in records if r.get("finite_stable") and r["DEV"]["MAE"] < baseline_mae]
    return (
        min(eligible, key=lambda r: (r["DEV"]["MAE"], r["DEV"]["RMSE"], r["candidate"]))
        if eligible
        else None
    )


def evaluate(model, dev, norm, device, diagnostics=False):
    import numpy as np

    blocks, extras = [], []
    for group, x, truth, valid, box in dev:
        correction = infer(model, x, norm, box, device)
        blocks.append(
            {
                "group_id": group["group_id"],
                **pixel_metrics(compose(x[0], correction), truth, valid),
            }
        )
        if diagnostics:
            repeat = infer(model, x, norm, box, device)
            shifted = infer(model, x, norm, box, device, 64)
            require(np.array_equal(correction, repeat), "NONDETERMINISTIC_DEV_INFERENCE")
            extras.append(strip_diagnostics(group, x[0], truth, valid, correction, shifted, box))
    return {"macro": summarize(blocks), "strips": blocks, "diagnostics": extras}


def strip_diagnostics(group, base, truth, valid, correction, shifted, box):
    import numpy as np

    import establish_sr_scientific_baseline as operators

    sr = compose(base, correction)
    grid = {
        "transform": group["grid"]["affine"],
        "crs": group["grid"]["crs"],
        "width": truth.shape[1],
        "height": truth.shape[0],
    }
    products = [np.where(valid, a, np.nan) for a in (truth, base, sr)]
    attributes = [operators.derived(a, grid)[0] for a in products]
    structure = {}
    for key in ("slope", "roughness", "curvature", "local_relief_3x3"):
        a, b, c = [v[key] for v in attributes]
        mask = np.isfinite(a) & np.isfinite(b) & np.isfinite(c)
        structure[key] = {
            "support": int(mask.sum()),
            "B0_MAE": float(np.abs(b - a)[mask].mean()),
            "SR_MAE": float(np.abs(c - a)[mask].mean()),
        }
    error = np.where(valid, sr - truth, np.nan)
    base_error = np.where(valid, base - truth, np.nan)
    axis = "x" if group["short"] == "g01" else "y"
    frequencies = {}
    for label, signal in (("B0", base_error), ("SR", error)):
        spectrum = operators.frequencies(signal, np.eye(2) * 10)["axis"][axis]
        require(spectrum["complete_transects"] >= 64, "INSUFFICIENT_LONG_AXIS_TRANSECTS")
        frequencies[label] = {
            "complete_transects": spectrum["complete_transects"],
            "length_px": 640,
            "axis": axis,
            "mode_amplitude_m": {
                str(p): float(np.sqrt(spectrum["psd"][640 // p] / 640)) for p in (16, 32, 128, 160)
            },
        }
    patches = np.lib.stride_tricks.sliding_window_view(np.where(valid, truth, np.nan), (3, 3))
    neighbors = patches.reshape(*patches.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    dt = neighbors - truth[1:-1, 1:-1, None]
    robust = (
        np.isfinite(patches).all(axis=(-1, -2))
        & (np.abs(dt) > 0.02).all(axis=-1)
        & (dt < 0).any(axis=-1)
    )
    rr, cc = np.indices(robust.shape)
    rr, cc = rr + box[0] + 1, cc + box[1] + 1
    interior = (np.minimum(rr % 128, 128 - rr % 128) >= 32) & (
        np.minimum(cc % 128, 128 - cc % 128) >= 32
    )
    interior &= (rr >= box[0] + 32) & (rr < box[2] - 32) & (cc >= box[1] + 32) & (cc < box[3] - 32)
    hydro = {}
    for name, product in (("B0", base), ("SR", sr)):
        patch = np.lib.stride_tricks.sliding_window_view(product, (3, 3))
        nb = patch.reshape(*patch.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
        delta = nb - product[1:-1, 1:-1, None]
        events = {
            "new_robust_pit": (delta > 0).all(axis=-1),
            "downslope_order_loss": ~((dt < 0) & (delta < 0)).any(axis=-1),
        }
        hydro[name] = {
            part: {
                "support": int(mask.sum()),
                **{k: int((mask & e).sum()) for k, e in events.items()},
            }
            for part, mask in (
                ("all", robust),
                ("interior", robust & interior),
                ("near_seam_or_exterior", robust & ~interior),
            )
        }
    phase = np.abs(correction - shifted)[valid]
    low = valid & (np.abs(truth - base) <= 0.1)
    identity = np.abs(correction[low])
    seams = {}
    for ax, length, offset in ((1, sr.shape[1], box[1]), (0, sr.shape[0], box[0])):
        coords = [j for j in range(2, length - 2) if (j + offset) % 128 == 0]
        if coords:
            seams[str(ax)] = {
                label: operators.boundary_metrics(a, coords, "x" if ax == 1 else "y")
                for label, a in (("B0_error", base_error), ("SR_error", error))
            }
    return {
        "group_id": group["group_id"],
        "status": "GEOMETRY_AMENDED",
        "selection_role": "DIAGNOSTIC_ONLY; no dimension-dependent square thresholds reused",
        "structural": structure,
        "hydro": hydro,
        "long_axis_640": frequencies,
        "seams": seams,
        "phase": {"mean": float(phase.mean()), "p95": float(np.percentile(phase, 95))},
        "identity_LOW": {
            "support": int(identity.size),
            "mean": float(identity.mean()) if identity.size else None,
            "p95": float(np.percentile(identity, 95)) if identity.size else None,
        },
    }


def pretraining_audit(torch, config, architectures, device):
    """Synthetic shape, registration, repeatability and paired float32 Adam probe."""
    import numpy as np

    records = []
    for name, spec in architectures.items():
        if not isinstance(spec, dict) or "trainable_parameters" not in spec:
            continue
        seed_all(torch)
        model = make_model(name, spec).to(device)
        require(
            sum(p.numel() for p in model.parameters()) == spec["trainable_parameters"],
            "CAPACITY_MISMATCH",
        )
        row, col = np.indices((160, 160))
        patterns = {
            "constant": np.ones((160, 160)),
            "plane": (row + col) / 320,
            "impulse": ((row == 80) & (col == 80)).astype(float),
            "checker": (row + col) % 2,
        }
        patterns.update({f"sine_{p}": np.sin(2 * np.pi * col / p) for p in (16, 32, 128, 160)})
        outputs = {}
        model.eval()
        with torch.no_grad():
            if "smp_version" in spec:
                encoder_shapes = [
                    f.shape[-1] for f in model.encoder(torch.zeros(2, 7, 160, 160, device=device))
                ]
                require(
                    encoder_shapes == spec["spatial_audit"]["encoder_sizes_px"],
                    "ENCODER_SPATIAL_AUDIT_FAILED",
                )
            for key, value in patterns.items():
                x = torch.from_numpy(
                    np.broadcast_to(value, (2, 7, 160, 160)).copy().astype("float32")
                ).to(device)
                a = model(x)
                require(
                    a.shape == (2, 1, 160, 160) and bool(torch.isfinite(a).all()),
                    "SYNTHETIC_SHAPE_OR_FINITE",
                )
                require(torch.equal(a, model(x)), "SYNTHETIC_NONDETERMINISM")
                outputs[key] = {"min": float(a.min()), "max": float(a.max())}
            if "blocks" in spec:
                signal = torch.randn(2, 7, 160, 160, device=device)
                original = model(signal)
                translated = model(torch.roll(signal, (1, 1), (-2, -1)))
                # RF=85: these common pixels have complete identical 85px neighborhoods.
                delta = (translated[..., 44:116, 44:116] - original[..., 43:115, 43:115]).abs()
                require(float(delta.max()) <= 1e-5, "A1_TRANSLATION_REGISTRATION_FAILED")
                outputs["integer_translation"] = {"max_error": float(delta.max())}
        probe = []
        for loss_id in ("L0_M2_WEIGHTED_L1", "L1_GEOMORPH_PHASE_OBJECTIVE"):
            model.train()
            optimizer = torch.optim.Adam(model.parameters(), lr=1e-4, foreach=False, fused=False)
            x = torch.randn(2, 7, 160, 160, device=device)
            # Registered paired data; shared synthetic plane occupies the same physical coordinates.
            world = torch.arange(224, device=device, dtype=torch.float64)
            meta = (world[:, None] + world[None, :]) * 0.1
            base = torch.stack([meta[:160, :160], meta[64:, 64:]])
            truth = base + torch.where(base.remainder(1) < 0.5, 0.05, 0.5)
            valid = torch.ones_like(base, dtype=torch.bool)
            norm = {
                "TARGET_SCALE": 1.0,
                "W_LOW": 1.0,
                "W_HIGH": 1.0,
                "scales": {"S": 1.0, "S_identity": 0.05, "S_gradient": 0.1, "S_order": 0.1},
            }
            start = time.monotonic()
            optimizer.zero_grad(set_to_none=True)
            value = loss_value(model(x)[:, 0], base, truth, valid, norm, loss_id)
            value.backward()
            require(
                all(
                    p.grad is None or bool(torch.isfinite(p.grad).all()) for p in model.parameters()
                ),
                "SYNTHETIC_GRADIENT",
            )
            optimizer.step()
            probe.append({"loss": loss_id, "seconds": time.monotonic() - start, "finite": True})
            del optimizer
        records.append(
            {
                "architecture": name,
                "parameters": spec["trainable_parameters"],
                "synthetic_patterns": outputs,
                "paired_float32_backward_adam": probe,
            }
        )
        print(f"synthetic pretraining audit {name}: PASS", flush=True)
        del model
    return {
        "profile": config["runtime"],
        "architectures": records,
        "scientific_reads": 0,
        "synthetic_optimizer_steps": 4,
    }


def run():
    auth = authenticate()
    require(not OUT.exists(), "OUTPUT_EXISTS_USE_VERIFY; never overwrite a sealed experiment")
    split = split_contract(auth["groups"], auth["training"])
    save("m3_two_group_split_contract.json", split)
    members = membership(split)
    save("m3_two_group_membership.json", members)
    torch = configure_runtime()
    import numpy as np

    device = "cuda" if torch.cuda.is_available() else "cpu"
    architectures = read(R0 / "m3_architecture_contract.json")
    matrix = {
        f"M3_C{i}": pair for i, pair in enumerate(auth["training"]["candidate_matrix"].values())
    }
    config = {
        "BASELINE_HEAD": HEAD,
        "R0_training": auth["training"],
        "candidate_matrix": matrix,
        "selection": split["selection"],
        "split_contract_sha256": receipt(OUT / "m3_two_group_split_contract.json")["sha256"],
        "membership_sha256": receipt(OUT / "m3_two_group_membership.json")["sha256"],
        "runtime": {
            "torch": str(torch.__version__),
            "device": device,
            "threads": torch.get_num_threads(),
            "float32": True,
            "mixed_precision": False,
            "deterministic_algorithms": True,
        },
        "G03_REQUIRED": False,
        "real_only": True,
        "proxy_training": False,
    }
    save("m3_training_config.json", config)
    save("m3_input_authentication.json", auth)
    # No scientific decode until split + selection + configuration are persisted and hashed.
    print("PRETRAIN_PREMETRIC split/selection frozen", config["split_contract_sha256"], flush=True)
    audit = pretraining_audit(torch, config, architectures, device)
    save("m3_pretraining_audit.json", audit)
    samples, dev = [], []
    for group, geometry in zip(auth["groups"], split["groups"], strict=True):
        for row in members["patches"]:
            if row["group_id"] != group["group_id"] or row["split"] != "TRAIN":
                continue
            x, t, v = read_region(group, "TRAIN", row["paired_meta_bounds_rc"])
            require(
                v[16:144, 16:144].any() and v[80:144, 80:144].any() and v[80:208, 80:208].any(),
                "EMPTY_PAIRED_SAMPLE",
            )
            samples.append((row, x, t, v))
        box = geometry["boxes_rc"]["DEV"]
        x, t, v = read_region(group, "DEV", box)
        dev.append((group, x, t, v, box))
    norm = fit_normalization(samples)
    save("m3_train_normalization.json", norm)
    materialized = []
    for _row, x, truth, valid in samples:
        normalized = normalize(x, norm)
        xp = np.stack([normalized[:, :160, :160], normalized[:, 64:, 64:]])
        tp = np.stack([truth[:160, :160], truth[64:, 64:]])
        bp = np.stack([x[0, :160, :160], x[0, 64:, 64:]])
        vp = np.stack([valid[:160, :160], valid[64:, 64:]])
        # Mask invalid targets to finite constants; the frozen loss masks their contribution.
        tp = np.where(vp, tp, 0.0)
        bp = np.where(vp, bp, 0.0)
        materialized.append(tuple(torch.from_numpy(a).to(device) for a in (xp, bp, tp, vp)))
    scientific_receipts = []
    for row, x, t, v in samples:
        scientific_receipts.append(
            {
                "patch_id": row["patch_id"],
                "split": "TRAIN",
                "input_sha256": hashlib.sha256(x.tobytes()).hexdigest(),
                "target_sha256": hashlib.sha256(t.tobytes()).hexdigest(),
                "target_valid_fraction": float(v.mean()),
                "input_valid_fraction": float(np.isfinite(x[:6]).mean()),
            }
        )
    save(
        "m3_materialization_manifest.json",
        {
            "TRAIN": scientific_receipts,
            "DEV": [
                {
                    "group_id": g["group_id"],
                    "box": box,
                    "valid_fraction": float(v.mean()),
                    "input_sha256": hashlib.sha256(x.tobytes()).hexdigest(),
                    "target_sha256": hashlib.sha256(t.tobytes()).hexdigest(),
                }
                for g, x, t, v, box in dev
            ],
            "M3_CONFIRM": "GEOMETRY_ONLY_NO_SCIENTIFIC_READS",
            "candidate_membership": dict.fromkeys(matrix, members["scientific_membership_sha256"]),
        },
    )
    b0blocks = [{"group_id": g["group_id"], **pixel_metrics(x[0], t, v)} for g, x, t, v, _ in dev]
    b0 = summarize(b0blocks)
    save("m3_b0_dev.json", {"macro": b0, "strips": b0blocks})
    records, initialization = [], {}
    for candidate, (architecture, loss_id) in matrix.items():
        seed_all(torch)
        model = make_model(architecture, architectures[architecture]).to(device)
        initial = state_digest(model)
        if architecture in initialization:
            require(initialization[architecture] == initial, "INITIALIZATION_MISMATCH")
        initialization[architecture] = initial
        opt = config["R0_training"]["optimizer"]
        optimizer = torch.optim.Adam(
            model.parameters(),
            lr=opt["lr"],
            betas=tuple(opt["betas"]),
            eps=opt["eps"],
            weight_decay=opt["weight_decay"],
            amsgrad=opt["amsgrad"],
            foreach=False,
            fused=False,
        )
        path = OUT / "checkpoints" / f"{candidate}.pt"
        path.parent.mkdir(exist_ok=True)
        best, stale, steps = float("inf"), 0, 0
        history, best_epoch = [], None
        for epoch in range(1, config["R0_training"]["max_epochs"] + 1):
            model.train()
            losses = []
            order = (
                np.random.Generator(np.random.PCG64(42 + epoch))
                .permutation(len(materialized))
                .tolist()
            )
            started = time.monotonic()
            for index in order:
                x, base, truth, valid = materialized[index]
                optimizer.zero_grad(set_to_none=True)
                loss = loss_value(model(x)[:, 0], base, truth, valid, norm, loss_id)
                require(bool(torch.isfinite(loss)), "NONFINITE_REAL_LOSS")
                loss.backward()
                require(
                    all(
                        p.grad is None or bool(torch.isfinite(p.grad).all())
                        for p in model.parameters()
                    ),
                    "NONFINITE_REAL_GRADIENT",
                )
                optimizer.step()
                steps += 1
                losses.append(float(loss.detach()))
            metric = evaluate(model, dev, norm, device)["macro"]
            if metric["MAE"] < best:
                best, stale, best_epoch = metric["MAE"], 0, epoch
                torch.save(
                    {
                        "state_dict": model.state_dict(),
                        "candidate": candidate,
                        "architecture": architecture,
                        "loss": loss_id,
                        "epoch": epoch,
                        "steps": steps,
                        "DEV": metric,
                        "normalization_sha256": receipt(OUT / "m3_train_normalization.json")[
                            "sha256"
                        ],
                        "split_sha256": config["split_contract_sha256"],
                        "membership_sha256": config["membership_sha256"],
                    },
                    path,
                )
            else:
                stale += 1
            history.append(
                {
                    "epoch": epoch,
                    "step": steps,
                    "mean_TRAIN_loss": float(np.mean(losses)),
                    "DEV": metric,
                    "ordered_patch_indices": order,
                    "seconds": time.monotonic() - started,
                }
            )
            save(f"epochs/{candidate}_{epoch:02d}.json", history[-1])
            print(
                f"{candidate} epoch={epoch} steps={steps} "
                f"DEV_MAE={metric['MAE']:.6f} DEV_RMSE={metric['RMSE']:.6f} "
                f"best_epoch={best_epoch} elapsed={history[-1]['seconds']:.1f}s",
                flush=True,
            )
            if stale >= config["R0_training"]["early_stop_patience"]:
                break
        checkpoint = torch.load(path, map_location=device, weights_only=True)
        model.load_state_dict(checkpoint["state_dict"])
        scored = evaluate(model, dev, norm, device, diagnostics=True)
        require(scored["macro"] == checkpoint["DEV"], "CHECKPOINT_DEV_REPLAY_MISMATCH")
        record = {
            "candidate": candidate,
            "architecture": architecture,
            "loss": loss_id,
            "finite_stable": True,
            "DEV": scored["macro"],
            "DEV_details": scored,
            "checkpoint": path.as_posix(),
            "checkpoint_receipt": receipt(path),
            "selected_epoch": best_epoch,
            "steps": steps,
            "epochs": history,
            "initial_state_sha256": initial,
            "membership_sha256": members["scientific_membership_sha256"],
            "M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION": 0,
        }
        save(f"{candidate.lower()}_training.json", record)
        records.append(record)
        del optimizer, model, checkpoint
    winner = choose_candidate(records, b0["MAE"])
    save(
        "m3_dev_comparison.json",
        {
            "B0": {"macro": b0, "strips": b0blocks},
            "candidates": records,
            "selection_contract": split["selection"],
            "M3_CONFIRM_used": False,
        },
    )
    selected = {
        "candidate": winner["candidate"] if winner else None,
        "checkpoint": winner["checkpoint"] if winner else None,
        "checkpoint_sha256": winner["checkpoint_receipt"]["sha256"] if winner else None,
        "DEV": winner["DEV"] if winner else None,
        "M3_CONFIRM_OPENED": False,
    }
    save("m3_selected_checkpoint.json", selected)
    decision = {
        "M3_TWO_GROUP_TRAINING_STATUS": "PASS_M3_DEV_CANDIDATE_SELECTED"
        if winner
        else "NO_M3_CANDIDATE_BEATS_REAL_BASELINE",
        "BASELINE_HEAD": HEAD,
        "G03_REQUIRED": False,
        "THIRD_SOURCE_FAMILY_AVAILABLE": False,
        "GUARD_WIDTH": split["GUARD_WIDTH"],
        "GUARD_WIDTH_UNITS": "10m pixels",
        "B0_DEV_MAE": b0["MAE"],
        "B0_DEV_RMSE": b0["RMSE"],
        "M3_SELECTED_CANDIDATE": selected["candidate"],
        "M3_SELECTED_CHECKPOINT": selected["checkpoint"],
        "M3_SELECTED_CHECKPOINT_SHA256": selected["checkpoint_sha256"],
        "M3_SELECTED_DEV_MAE": winner["DEV"]["MAE"] if winner else None,
        "M3_SELECTED_DEV_RMSE": winner["DEV"]["RMSE"] if winner else None,
        "M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION": 0,
        "PEC_REFERENCE_ELEVATION_READS": 0,
        "I15_TARGET_READS": 0,
        "PRODUCTION_CHANGE": False,
        "LIMITATION": split["limitation"],
        "MITIGATION": split["mitigation"],
        "GEOMETRY_AMENDMENT": split["GEOMETRY_AMENDMENT"],
        "NEXT_STAGE": "S02_I16A_M3_ONE_SHOT_CONFIRM"
        if winner
        else "S02_I16A_M3_REAL_TRAINING_DIAGNOSIS",
    }
    for name in SPLITS:
        decision[f"{name}_PATCH_COUNT"] = sum(r["split"] == name for r in members["patches"])
        decision[f"{name}_GROUPS"] = [g["group_id"] for g in auth["groups"]]
    for record in records:
        for metric in ("MAE", "RMSE"):
            decision[f"{record['candidate']}_DEV_{metric}"] = record["DEV"][metric]
    seal(decision, auth["inputs"])


def seal(decision, inputs):
    for path, expected in inputs.items():
        require(receipt(path) == expected, f"IMMUTABLE_INPUT_MUTATION: {path}")
    files = {
        p.relative_to(OUT).as_posix(): receipt(p)
        for p in sorted(OUT.rglob("*"))
        if p.is_file() and p.name not in ("decision.json", "result_manifest.json", "execution.log")
    }
    manifest = {"decision": decision, "inputs": inputs, "artifacts": files}
    save("result_manifest.json", manifest)
    save("decision.json", {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]})


def verify():
    baseline()
    manifest = read(OUT / "result_manifest.json")
    decision = read(OUT / "decision.json")
    require(
        decision
        == {**manifest["decision"], RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
        "RESULT_SEAL_MISMATCH",
    )
    for path, expected in manifest["inputs"].items():
        require(receipt(path) == expected, f"INPUT_DRIFT: {path}")
    for relative, expected in manifest["artifacts"].items():
        require(receipt(OUT / relative) == expected, f"ARTIFACT_DRIFT: {relative}")
    require(
        decision["M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION"] == 0
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_FAILURE",
    )
    print(
        json.dumps(
            {
                "verify": "PASS",
                "status": decision["M3_TWO_GROUP_TRAINING_STATUS"],
                "result_sha256": decision[RESULT_KEY],
                "files": len(manifest["artifacts"]),
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        require(not OUT.exists(), "OUTPUT_EXISTS_USE_VERIFY; existing evidence is immutable")
        try:
            run()
        except Exception as exc:
            if OUT.exists() and not (OUT / "result_manifest.json").exists():
                save("technical_failure.json", {"type": type(exc).__name__, "error": str(exc)})
                authentication = OUT / "m3_input_authentication.json"
                inputs = read(authentication)["inputs"] if authentication.exists() else {}
                decision = {
                    "M3_TWO_GROUP_TRAINING_STATUS": "TECHNICAL_FAILURE",
                    "BASELINE_HEAD": HEAD,
                    "G03_REQUIRED": False,
                    "THIRD_SOURCE_FAMILY_AVAILABLE": False,
                    "M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION": 0,
                    "PEC_REFERENCE_ELEVATION_READS": 0,
                    "I15_TARGET_READS": 0,
                    "PRODUCTION_CHANGE": False,
                    "M3_SELECTED_CANDIDATE": None,
                    "M3_SELECTED_CHECKPOINT": None,
                    "M3_SELECTED_CHECKPOINT_SHA256": None,
                    "M3_SELECTED_DEV_MAE": None,
                    "M3_SELECTED_DEV_RMSE": None,
                    "TECHNICAL_FAILURE": str(exc),
                    "NEXT_STAGE": "S02_I16A_M3_REAL_TRAINING_DIAGNOSIS",
                }
                member_path = OUT / "m3_two_group_membership.json"
                members = read(member_path)["patches"] if member_path.exists() else []
                for split in SPLITS:
                    decision[f"{split}_PATCH_COUNT"] = sum(r["split"] == split for r in members)
                    decision[f"{split}_GROUPS"] = sorted(
                        {r["group_id"] for r in members if r["split"] == split}
                    )
                decision["GUARD_WIDTH"] = 16
                b0_path = OUT / "m3_b0_dev.json"
                b0 = read(b0_path)["macro"] if b0_path.exists() else {}
                for metric in ("MAE", "RMSE"):
                    decision[f"B0_DEV_{metric}"] = b0.get(metric)
                    for i in range(4):
                        path = OUT / f"m3_c{i}_training.json"
                        record = read(path) if path.exists() else {}
                        decision[f"M3_C{i}_DEV_{metric}"] = record.get("DEV", {}).get(metric)
                seal(decision, inputs)
            raise


if __name__ == "__main__":
    main()
