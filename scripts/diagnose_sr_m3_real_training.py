"""Frozen C2 diagnosis only: existing membership, cached confirmation, fixed alpha oracle."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import evaluate_sr_m3_one_shot_confirm as confirm  # noqa: E402

frozen = confirm.frozen
ROOT = Path(__file__).resolve().parents[1]
HEAD = "938b50ad2413e6d0ee3882008c626dfd2a6440b5"
ONE_SHOT = "79548e4cfc89f3aa0a710860e27c76202c8648d7c9a4cdfc9b087233443cf67d"
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-REAL-TRAINING-DIAGNOSIS")
ALPHAS = (0.0, 0.25, 0.50, 0.75, 1.0)
BIN_EDGES = (0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, float("inf"))
RESULT_KEY = "M3_REAL_TRAINING_DIAGNOSIS_RESULT_SHA256"
require, receipt, read, encode = frozen.require, frozen.receipt, frozen.read, frozen.encode


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def baseline():
    require(frozen.git("rev-parse", "HEAD") == HEAD, "BASELINE_HEAD_MISMATCH")
    require(frozen.git("branch", "--show-current") == frozen.BRANCH, "BRANCH_MISMATCH")


def authenticate():
    baseline()
    root = confirm.OUT
    require(
        receipt(root / "result_manifest.json")["sha256"] == ONE_SHOT,
        "ONE_SHOT_RESULT_SHA256_MISMATCH",
    )
    original = confirm.baseline
    try:
        confirm.baseline = baseline
        with contextlib.redirect_stdout(io.StringIO()):
            confirm.verify()
    finally:
        confirm.baseline = original
    manifest = read(root / "result_manifest.json")
    decision = read(root / "decision.json")
    require(decision[confirm.RESULT_KEY] == ONE_SHOT, "ONE_SHOT_DECISION_MISMATCH")
    require(
        decision["M3_ONE_SHOT_CONFIRM_STATUS"] == "REJECT_M3_REAL_CONFIRM"
        and decision["SCIENTIFIC_CONFIRM_EVALUATIONS"] == 1,
        "CONFIRM_STATE_MISMATCH",
    )
    require(
        decision["M3_SELECTED_CANDIDATE"] == "M3_C2"
        and decision["SELECTED_EPOCH"] == 25
        and decision["SELECTED_STEP"] == 150,
        "SELECTED_MODEL_MISMATCH",
    )
    require(
        decision["M3_SELECTED_CHECKPOINT"] == confirm.CHECKPOINT.as_posix()
        and decision["M3_SELECTED_CHECKPOINT_SHA256"] == confirm.CHECKPOINT_SHA
        and receipt(confirm.CHECKPOINT)["sha256"] == confirm.CHECKPOINT_SHA,
        "CHECKPOINT_MISMATCH",
    )
    auth = read(root / "m3_confirm_authentication.json")
    members = read(confirm.TRAIN / "m3_two_group_membership.json")
    require(encode(members) == encode(frozen.membership(auth["split"])), "MEMBERSHIP_CHANGED")
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        inputs[(root / name).as_posix()] = expected
    for p in (
        root / "result_manifest.json",
        root / "decision.json",
        Path(__file__),
        ROOT / "tests/unit/test_sr_m3_real_training_diagnosis.py",
    ):
        inputs[p.as_posix()] = receipt(p)
    return {
        "BASELINE_HEAD": HEAD,
        "ONE_SHOT_RESULT_SHA256": ONE_SHOT,
        "inputs": inputs,
        "frozen_authentication": auth,
        "membership": members,
        "candidate": "M3_C2",
        "checkpoint_sha256": confirm.CHECKPOINT_SHA,
        "selected_epoch": 25,
        "selected_step": 150,
    }


def plan():
    return {
        "purpose": "DIAGNOSIS_ONLY; no production gate or model/alpha selection",
        "previous_confirm_metrics_already_known": True,
        "new_diagnostic_pixel_reads_before_plan": 0,
        "TRAIN_population": "Unique union of original canonical+shifted supervised cores; "
        "canonical first, then shifted, original patch order. No new split, averaging "
        "or performance-based ownership.",
        "TRAIN_inference": "Original paired 2x7x160x160 supports; frozen model eval/no-grad. "
        "Also report canonical-only reference matching calibration population.",
        "DEV_inference": "Frozen canonical unique-core strip inference, phase0, unchanged padding",
        "CONFIRM_prediction": "Read authenticated one-shot NPZ only; no new CONFIRM forward",
        "alpha_set": list(ALPHAS),
        "alpha_selection": "FORBIDDEN",
        "bins": "[0,.5),[.5,1),[1,2),[2,3),[3,5),[5,10],(10,+inf); nonoverlapping",
        "target_gradient": "Central differences of T10 /10m on complete 5-point target stencils, "
        "m/m. TRAIN computed before core extraction; held-out gradients never cross their strip.",
        "correlations": "Paired truth-valid physical cells, average-tie Spearman; "
        "constant/empty domains => null, no p-values",
        "sign_agreement": "sign(P)==sign(R) where |R|>=0.5m; P=0 disagrees",
        "KS": "Exact two-sample empirical CDF maximum distance, deterministic, "
        "no independence/p-value claim",
        "H2_support_rule": "At least 2 of .25/.50/.75 remove >=50% of BOTH G01 CONFIRM "
        "MAE/RMSE degradation vs alpha1 while BOTH G02 MAE/RMSE remain strictly better than B0. "
        "One qualifying alpha or two helping MAE alphas retaining G02 => PARTIALLY_SUPPORTED. "
        "Alpha0 excluded from benefit rule.",
        "H3_support_rule": "G01 CONFIRM sign agreement <.5 and Pearson/Spearman both <=-.2 "
        "=> SUPPORTED global sign inversion; wrong-sign majority or negative association alone "
        "=> PARTIALLY_SUPPORTED, not proof of global inversion",
        "H4_support_rule": "G01 abs C2 bias exceeds B0 and G02 C2; positive bias-squared increase "
        "explains >=50% of positive G01 MSE increase => SUPPORTED; smaller positive contribution "
        "=> PARTIALLY_SUPPORTED. No bias correction evaluated.",
        "H6_support_rule": "For G01, CONFIRM-vs-TRAIN KS exceeds DEV-vs-TRAIN KS by >=.10 "
        "in >=2 of R/B10/NDVI/gradient => SUPPORTED; >=1 large difference or "
        ">=2 positive differences => PARTIALLY_SUPPORTED",
        "H1_support_rule": "H6 supported plus mean CONFIRM-vs-TRAIN KS larger in G01 than G02 "
        "=> SUPPORTED association; H6 partial => PARTIALLY_SUPPORTED. Not a causal proof.",
        "H5_support_rule": "PARTIALLY_SUPPORTED only if G01 CONFIRM edge-vs-interior "
        "delta-MAE gap >=.25m or |position/mean-P Spearman|>=.5. Never causal SUPPORTED "
        "without a geometry intervention. Otherwise UNRESOLVED.",
        "geometry_bands": "42px=(A1 RF85-1)/2 to strip exterior; canonical core-boundary "
        "support deficit26px=42-16 halo. All profiles/pixels, no cherry-picking.",
        "recommendation_priority": "H2 SUPPORTED=>A; else H4 SUPPORTED=>D; else H6 SUPPORTED=>C; "
        "else H3 SUPPORTED=>E; else F. Exactly one family, never implement it.",
        "interpretation": "Observational evidence and fixed-output oracle; no causal "
        "identification of acquisition/domain versus geography/context without another experiment",
    }


def describe(a):
    import numpy as np

    a = np.asarray(a, dtype=np.float64)
    a = a[np.isfinite(a)]
    if not a.size:
        return {"count": 0, **dict.fromkeys(("mean", "median", "std", "p05", "p50", "p95"))}
    q = np.percentile(a, [5, 50, 95])
    return {
        "count": int(a.size),
        "mean": float(a.mean()),
        "median": float(q[1]),
        "std": float(a.std()),
        "p05": float(q[0]),
        "p50": float(q[1]),
        "p95": float(q[2]),
    }


def correlation(a, b, rank=False):
    import numpy as np
    from scipy.stats import rankdata

    a, b = np.asarray(a, float), np.asarray(b, float)
    require(a.shape == b.shape, "CORRELATION_SHAPE_MISMATCH")
    if a.size < 2:
        return None
    require(np.isfinite(a).all() and np.isfinite(b).all(), "NONFINITE_CORRELATION")
    if rank:
        a, b = rankdata(a, method="average"), rankdata(b, method="average")
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def ks_distance(a, b):
    import numpy as np
    from scipy.stats import ks_2samp

    a, b = np.asarray(a), np.asarray(b)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    return float(ks_2samp(a, b, method="asymp").statistic) if a.size and b.size else None


def target_gradient(t):
    import numpy as np

    result = np.full(t.shape, np.nan)
    center = t[1:-1, 1:-1]
    valid = np.isfinite(center) & np.isfinite(t[:-2, 1:-1]) & np.isfinite(t[2:, 1:-1])
    valid &= np.isfinite(t[1:-1, :-2]) & np.isfinite(t[1:-1, 2:])
    dzdy = (t[2:, 1:-1] - t[:-2, 1:-1]) / 20
    dzdx = (t[1:-1, 2:] - t[1:-1, :-2]) / 20
    result[1:-1, 1:-1] = np.where(valid, np.hypot(dzdy, dzdx), np.nan)
    return result


def metric(base, truth, prediction, valid, alpha=1.0):
    return frozen.pixel_metrics(frozen.compose(base, alpha * prediction), truth, valid)


def magnitude_bins(r, p):
    import numpy as np

    rows = []
    for i, (lower, upper) in enumerate(zip(BIN_EDGES[:-1], BIN_EDGES[1:], strict=True)):
        mask = (np.abs(r) >= lower) & (np.abs(r) < upper)
        if i == 5:
            mask = (np.abs(r) >= lower) & (np.abs(r) <= upper)
        if i == 6:
            mask = np.abs(r) > lower
        count = int(mask.sum())
        b0 = float(np.abs(r[mask]).mean()) if count else None
        c2 = float(np.abs(p[mask] - r[mask]).mean()) if count else None
        rows.append(
            {
                "lower_m": lower,
                "upper_m": upper if math.isfinite(upper) else None,
                "count": count,
                "B0_MAE": b0,
                "C2_MAE": c2,
                "delta_MAE": c2 - b0 if count else None,
                "mean_R": float(r[mask].mean()) if count else None,
                "mean_P": float(p[mask].mean()) if count else None,
            }
        )
    require(sum(row["count"] for row in rows) == r.size, "MAGNITUDE_BIN_COVERAGE_FAILURE")
    return rows


def core_diagnostics(data):
    import numpy as np

    valid = data["valid"]
    r = (data["T10"] - data["B10"])[valid]
    p = data["P"][valid]
    require(np.isfinite(p).all(), "NONFINITE_FROZEN_OUTPUT")
    b0 = metric(data["B10"], data["T10"], data["P"], valid, 0.0)
    c2 = metric(data["B10"], data["T10"], data["P"], valid)
    e0, e1 = -r, p - r
    sign_mask = np.abs(r) >= 0.5
    delta_mse = c2["RMSE"] ** 2 - b0["RMSE"] ** 2
    delta_bias2 = c2["bias"] ** 2 - b0["bias"] ** 2
    return {
        "R": describe(r),
        "P": describe(p),
        "Pearson_P_R": correlation(p, r),
        "Spearman_P_R": correlation(p, r, True),
        "sign_agreement_abs_R_ge_05": float((np.sign(p[sign_mask]) == np.sign(r[sign_mask])).mean())
        if sign_mask.any()
        else None,
        "sign_domain_count": int(sign_mask.sum()),
        "B0": b0,
        "C2": c2,
        "fraction_pixels_improved": float((np.abs(e1) < np.abs(e0)).mean()),
        "mean_abs_error_reduction_m": float((np.abs(e0) - np.abs(e1)).mean()),
        "magnitude_bins": magnitude_bins(r, p),
        "MSE_decomposition": {
            "delta_MSE": delta_mse,
            "delta_bias_squared": delta_bias2,
            "delta_centered_variance": delta_mse - delta_bias2,
            "bias_fraction_of_MSE_regression": delta_bias2 / delta_mse if delta_mse > 0 else None,
        },
    }


def spatial_diagnostics(data):
    import numpy as np

    valid, base, truth, p = (data[k] for k in ("valid", "B10", "T10", "P"))

    def profile(a, axis):
        count = valid.sum(axis=axis)
        sums = np.where(valid, a, 0.0).sum(axis=axis)
        return [float(s / n) if n else None for s, n in zip(sums, count, strict=True)]

    profiles = {
        "rows": {
            "B0_MAE": profile(np.abs(base - truth), 1),
            "C2_MAE": profile(np.abs(base + p - truth), 1),
            "mean_P": profile(p, 1),
        },
        "columns": {
            "B0_MAE": profile(np.abs(base - truth), 0),
            "C2_MAE": profile(np.abs(base + p - truth), 0),
            "mean_P": profile(p, 0),
        },
    }
    trends = {}
    for axis, arrays in profiles.items():
        for name, values in arrays.items():
            a = np.array([np.nan if v is None else v for v in values])
            good = np.isfinite(a)
            trends[f"{axis}_{name}"] = {
                "min": float(a[good].min()) if good.any() else None,
                "max": float(a[good].max()) if good.any() else None,
                "position_Spearman": correlation(np.arange(a.size)[good], a[good], True),
            }
    rr, cc = np.indices(valid.shape)
    distance = np.minimum.reduce([rr, cc, valid.shape[0] - 1 - rr, valid.shape[1] - 1 - cc])
    gr, gc = rr + data["origin_rc"][0], cc + data["origin_rc"][1]
    seam_distance = np.minimum.reduce([gr % 128, 127 - gr % 128, gc % 128, 127 - gc % 128])
    bands = {}
    for name, mask in (
        ("strip_edge_RF42", valid & (distance < 42)),
        ("strip_interior_RF42", valid & (distance >= 42)),
        ("core_context_deficit26", valid & (seam_distance < 26)),
        ("core_context_complete26", valid & (seam_distance >= 26)),
    ):
        if not mask.any():
            bands[name] = {"count": 0}
            continue
        b0, c2 = metric(base, truth, p, mask, 0.0), metric(base, truth, p, mask)
        bands[name] = {
            "count": int(mask.sum()),
            "B0": b0,
            "C2": c2,
            "delta_MAE": c2["MAE"] - b0["MAE"],
            "mean_P": float(p[mask].mean()),
        }
    return {
        "origin_rc": data["origin_rc"],
        "shape": list(valid.shape),
        "profiles": profiles,
        "trends": trends,
        "bands": bands,
    }


def read_confirm(group):
    """Consumed confirmation, cached predictions only; frozen loader exception is scoped."""
    original = frozen.allowed_read
    try:
        frozen.allowed_read = lambda split: require(split == "M3_CONFIRM", "DIAGNOSTIC_READ_SCOPE")
        return frozen.read_region(group, "M3_CONFIRM", confirm.BOXES[group["short"]])
    finally:
        frozen.allowed_read = original


def train_domain(torch, model, group, members, norm, device):
    import numpy as np

    rows = [
        r
        for r in members["patches"]
        if r["group_id"] == group["group_id"] and r["split"] == "TRAIN"
    ]
    items, canonical_mask = [], np.zeros((640, 640), bool)
    for row in rows:
        box = row["paired_meta_bounds_rc"]
        x, truth, valid = frozen.read_region(group, "TRAIN", box)
        nx = frozen.normalize(x, norm)
        pair = np.stack([nx[:, :160, :160], nx[:, 64:, 64:]])
        with torch.no_grad():
            output = (
                model(torch.from_numpy(pair).to(device))[:, 0].cpu().numpy() * norm["TARGET_SCALE"]
            )
        require(np.isfinite(output).all(), "NONFINITE_TRAIN_PREDICTION")
        items.append((box, x, truth, valid, output, target_gradient(truth)))
    arrays = {key: np.full((640, 640), np.nan) for key in ("B10", "T10", "P", "NDVI", "gradient")}
    owned = np.zeros((640, 640), bool)
    phase_difference = []
    for view in (0, 1):
        offset = 16 + 64 * view
        for box, x, truth, valid, output, gradient in items:
            a, b = box[0] + offset, box[1] + offset
            target = (slice(a, a + 128), slice(b, b + 128))
            local = (slice(offset, offset + 128), slice(offset, offset + 128))
            mask = valid[local] & ~owned[target]
            values = {
                "B10": x[0][local],
                "T10": truth[local],
                "NDVI": x[5][local],
                "gradient": gradient[local],
                "P": output[view, 16:144, 16:144],
            }
            for key, value in values.items():
                arrays[key][target][mask] = value[mask]
            owned[target] |= valid[local]
            if view == 0:
                canonical_mask[target] |= valid[local]
                shared = valid[80:144, 80:144]
                phase_difference.extend(
                    np.abs(output[0, 80:144, 80:144] - output[1, 16:80, 16:80])[shared].tolist()
                )
    return {
        **arrays,
        "valid": owned,
        "canonical_mask": canonical_mask,
        "origin_rc": [0, 0],
        "TRAIN_paired_phase_difference_m": describe(phase_difference),
        "paired_meta_count": len(rows),
    }


def held_out_domain(model, group, split, auth, device):
    import numpy as np

    geometry = next(
        g
        for g in auth["frozen_authentication"]["split"]["groups"]
        if g["group_id"] == group["group_id"]
    )
    box = geometry["boxes_rc"]["M3_CONFIRM" if split == "CONFIRM" else "DEV"]
    if split == "CONFIRM":
        x, truth, valid = read_confirm(group)
        with np.load(
            confirm.OUT / "predictions" / f"{group['short']}_confirm.npz", allow_pickle=False
        ) as cache:
            require(
                np.array_equal(cache["B0"], x[0], equal_nan=True)
                and np.array_equal(cache["T10"], truth, equal_nan=True)
                and np.array_equal(cache["paired_valid"], valid),
                "CONSUMED_CONFIRM_CACHE_MISMATCH",
            )
            p = cache["P"].copy()
            require(
                np.array_equal(cache["SR"], frozen.compose(x[0], p), equal_nan=True),
                "CACHED_SR_FORMULA_MISMATCH",
            )
    else:
        x, truth, valid = frozen.read_region(group, "DEV", box)
        p = frozen.infer(
            model, x, auth["frozen_authentication"]["normalization"], box, device, phase=0
        )
    require(np.isfinite(p).all(), "NONFINITE_HELD_OUT_PREDICTION")
    return {
        "B10": x[0],
        "T10": truth,
        "P": p,
        "NDVI": x[5],
        "gradient": target_gradient(truth),
        "valid": valid,
        "origin_rc": box[:2],
    }


def distribution_comparison(domains):
    import numpy as np

    result = {}
    for short in ("g01", "g02"):
        entries = {s: domains[f"{short}_{s}"] for s in ("TRAIN", "DEV", "CONFIRM")}
        variables = {}
        for variable in ("R_target", "B10", "NDVI", "gradient"):
            arrays = {}
            for split, data in entries.items():
                value = data["T10"] - data["B10"] if variable == "R_target" else data[variable]
                arrays[split] = value[data["valid"] & np.isfinite(value)]
            d_dev = ks_distance(arrays["TRAIN"], arrays["DEV"])
            d_conf = ks_distance(arrays["TRAIN"], arrays["CONFIRM"])
            variables[variable] = {
                "statistics": {s: describe(a) for s, a in arrays.items()},
                "KS_TRAIN_DEV": d_dev,
                "KS_TRAIN_CONFIRM": d_conf,
                "KS_DEV_CONFIRM": ks_distance(arrays["DEV"], arrays["CONFIRM"]),
                "DEV_more_similar_to_TRAIN": d_dev < d_conf
                if d_dev is not None and d_conf is not None
                else None,
                "CONFIRM_minus_DEV_KS": d_conf - d_dev
                if d_dev is not None and d_conf is not None
                else None,
            }
        result[short] = variables
    return result


def shrinkage(domains):
    result = {}
    for key, data in domains.items():
        if key.endswith("TRAIN"):
            continue
        result[key] = {
            f"{a:.2f}": metric(data["B10"], data["T10"], data["P"], data["valid"], a)
            for a in ALPHAS
        }
    return {
        "DIAGNOSTIC_ONLY": True,
        "alpha_set": list(ALPHAS),
        "domains": result,
        "alpha_selected_or_deployed": False,
    }


def hypothesis_decisions(core, distributions, spatial, oracle):
    h, evidence = {}, {}
    g1, g2 = core["g01_CONFIRM"], core["g02_CONFIRM"]
    differences = [v["CONFIRM_minus_DEV_KS"] for v in distributions["g01"].values()]
    large, positive = (
        sum(d is not None and d >= 0.10 for d in differences),
        sum(d is not None and d > 0 for d in differences),
    )
    h["H6_INPUT_OR_TARGET_DISTRIBUTION_SHIFT"] = (
        "SUPPORTED"
        if large >= 2
        else "PARTIALLY_SUPPORTED"
        if large >= 1 or positive >= 2
        else "NOT_SUPPORTED"
    )
    distances = {
        g: sum(v["KS_TRAIN_CONFIRM"] for v in variables.values()) / 4
        for g, variables in distributions.items()
    }
    h["H1_DOMAIN_SHIFT"] = (
        "SUPPORTED"
        if large >= 2 and distances["g01"] > distances["g02"]
        else "PARTIALLY_SUPPORTED"
        if large >= 1 or positive >= 2
        else "UNRESOLVED"
    )
    qualifying, helping = [], []
    for alpha in ("0.25", "0.50", "0.75"):
        a1, a2 = oracle["domains"]["g01_CONFIRM"][alpha], oracle["domains"]["g02_CONFIRM"][alpha]
        fixed = all(
            g1["C2"][k] > g1["B0"][k] and a1[k] - g1["B0"][k] <= 0.5 * (g1["C2"][k] - g1["B0"][k])
            for k in ("MAE", "RMSE")
        )
        retained = all(a2[k] < g2["B0"][k] for k in ("MAE", "RMSE"))
        if fixed and retained:
            qualifying.append(alpha)
        if retained and a1["MAE"] < g1["C2"]["MAE"]:
            helping.append(alpha)
    h["H2_OUTPUT_AMPLITUDE_MISCALE"] = (
        "SUPPORTED"
        if len(qualifying) >= 2
        else "PARTIALLY_SUPPORTED"
        if qualifying or len(helping) >= 2
        else "NOT_SUPPORTED"
    )
    sign, pearson, spearman = (
        g1[k] for k in ("sign_agreement_abs_R_ge_05", "Pearson_P_R", "Spearman_P_R")
    )
    h["H3_OUTPUT_SIGN_FAILURE"] = (
        "UNRESOLVED"
        if None in (sign, pearson, spearman)
        else "SUPPORTED"
        if sign < 0.5 and pearson <= -0.2 and spearman <= -0.2
        else "PARTIALLY_SUPPORTED"
        if sign < 0.5 or pearson < 0 or spearman < 0
        else "NOT_SUPPORTED"
    )
    bias_worse = abs(g1["C2"]["bias"]) > abs(g1["B0"]["bias"]) and abs(g1["C2"]["bias"]) > abs(
        g2["C2"]["bias"]
    )
    share = g1["MSE_decomposition"]["bias_fraction_of_MSE_regression"]
    h["H4_GROUP_SPECIFIC_BIAS"] = (
        "SUPPORTED"
        if bias_worse and share is not None and share >= 0.5
        else "PARTIALLY_SUPPORTED"
        if bias_worse and share is not None and share > 0
        else "NOT_SUPPORTED"
    )
    bands = spatial["g01_CONFIRM"]["bands"]
    edge_gap = bands["strip_edge_RF42"].get("delta_MAE", 0) - bands["strip_interior_RF42"].get(
        "delta_MAE", 0
    )
    trends = spatial["g01_CONFIRM"]["trends"]
    trend = max(
        (
            abs(v["position_Spearman"])
            for k, v in trends.items()
            if k.endswith("mean_P") and v["position_Spearman"] is not None
        ),
        default=0.0,
    )
    h["H5_SPLIT_GEOMETRY_SENSITIVITY"] = (
        "PARTIALLY_SUPPORTED" if edge_gap >= 0.25 or trend >= 0.5 else "UNRESOLVED"
    )
    if h["H2_OUTPUT_AMPLITUDE_MISCALE"] == "SUPPORTED":
        family, primary = "A", "EXCESSIVE_FROZEN_OUTPUT_AMPLITUDE_ON_G01_CONFIRM"
    elif h["H4_GROUP_SPECIFIC_BIAS"] == "SUPPORTED":
        family, primary = "D", "GROUP_SPECIFIC_RESIDUAL_CONDITIONING_BIAS"
    elif h["H6_INPUT_OR_TARGET_DISTRIBUTION_SHIFT"] == "SUPPORTED":
        family, primary = "C", "WITHIN_GROUP_DISTRIBUTION_SHIFT_AND_DEV_REPRESENTATIVENESS"
    elif h["H3_OUTPUT_SIGN_FAILURE"] == "SUPPORTED":
        family, primary = "E", "NEGATIVE_PREDICTION_TRUTH_ASSOCIATION"
    else:
        family, primary = "F", "MECHANISM_NOT_IDENTIFIED_WITHOUT_COUNTERFACTUAL_EXPERIMENT"
    secondary = (
        "WITHIN_GROUP_DISTRIBUTION_SHIFT"
        if h["H6_INPUT_OR_TARGET_DISTRIBUTION_SHIFT"] in ("SUPPORTED", "PARTIALLY_SUPPORTED")
        else "GROUP_SPECIFIC_BIAS_AND_SPATIAL_CONTEXT_ASSOCIATIONS"
    )
    evidence.update(
        {
            "H2_qualifying_fixed_alphas": qualifying,
            "H2_helping_alphas": helping,
            "H2_note": "Oracle evidence, no selected alpha; does not prove a universal "
            "scalar/normalization bug",
            "H6_G01_large_KS_differences": large,
            "H6_G01_positive_KS_differences": positive,
            "H1_mean_CONFIRM_TRAIN_KS": distances,
            "H4_G01_bias_share_of_MSE_regression": share,
            "H5_edge_interior_delta_MAE_gap_m": edge_gap,
            "H5_max_position_meanP_Spearman_abs": trend,
            "causal_limits": "Observational signatures may co-occur. No new split, phase, "
            "sign flip, vertical/bias fit or alpha selection tested.",
        }
    )
    return {
        "hypotheses": h,
        "evidence": evidence,
        "PRIMARY_FAILURE_MECHANISM": primary,
        "SECONDARY_FAILURE_MECHANISM": secondary,
        "RECOMMENDED_INTERVENTION_FAMILY": family,
        "SPLIT_REPRESENTATIVENESS_STATUS": {
            g: {
                "DEV_closer_variables": sum(
                    v["DEV_more_similar_to_TRAIN"] is True for v in variables.values()
                ),
                "variable_count": 4,
                "note": "Distances only; geometry and membership unchanged",
            }
            for g, variables in distributions.items()
        },
    }


def seal(decision, inputs):
    for path, expected in inputs.items():
        require(receipt(path) == expected, f"IMMUTABLE_INPUT_MUTATION: {path}")
    manifest = {
        "decision": decision,
        "inputs": inputs,
        "artifacts": {
            p.relative_to(OUT).as_posix(): receipt(p) for p in sorted(OUT.rglob("*")) if p.is_file()
        },
    }
    save("result_manifest.json", manifest)
    save("decision.json", {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]})


def run():
    require(not OUT.exists(), "DIAGNOSIS_OUTPUT_EXISTS_USE_VERIFY")
    auth = authenticate()
    save("m3_diag_authentication.json", auth)
    save("m3_diag_plan.json", plan())
    torch, model, device = confirm.load_model(auth["frozen_authentication"])
    counters = {
        "C2_TRAIN_forward_batches": 0,
        "C2_DEV_forward_batches": 0,
        "C2_CONFIRM_forward_batches": 0,
    }
    current = [None]

    def hook(module, args):
        require(not module.training and not torch.is_grad_enabled(), "TRAINING_FORBIDDEN")
        require(current[0] in ("TRAIN", "DEV"), "CONFIRM_OR_OTHER_INFERENCE_FORBIDDEN")
        counters[f"C2_{current[0]}_forward_batches"] += 1

    handle = model.register_forward_pre_hook(hook)
    domains, core = {}, {}
    previous_dev = read(confirm.TRAIN / "m3_c2_training.json")["DEV_details"]["strips"]
    previous_confirm = read(confirm.OUT / "m3_confirm_group_metrics.json")["groups"]
    for group in auth["frozen_authentication"]["groups"]:
        short = group["short"]
        current[0] = "TRAIN"
        domains[f"{short}_TRAIN"] = train_domain(
            torch,
            model,
            group,
            auth["membership"],
            auth["frozen_authentication"]["normalization"],
            device,
        )
        current[0] = "DEV"
        domains[f"{short}_DEV"] = held_out_domain(model, group, "DEV", auth, device)
        current[0] = None
        domains[f"{short}_CONFIRM"] = held_out_domain(None, group, "CONFIRM", auth, device)
        for split in ("TRAIN", "DEV", "CONFIRM"):
            key = f"{short}_{split}"
            core[key] = core_diagnostics(domains[key])
            if split in ("DEV", "CONFIRM"):
                previous = next(
                    r
                    for r in (previous_dev if split == "DEV" else previous_confirm)
                    if r["group_id"] == group["group_id"]
                )
                expected = previous if split == "DEV" else previous["C2"]
                require(
                    all(
                        core[key]["C2"][k] == expected[k]
                        for k in ("MAE", "RMSE", "bias", "median_absolute_error", "valid_cells")
                    ),
                    f"FROZEN_METRIC_REPLAY_MISMATCH: {key}",
                )
            print(f"C2 diagnostic domain complete: {key}", flush=True)
    handle.remove()
    require(
        counters
        == {
            "C2_TRAIN_forward_batches": 6,
            "C2_DEV_forward_batches": 10,
            "C2_CONFIRM_forward_batches": 0,
        },
        "INFERENCE_SCOPE_MISMATCH",
    )
    spatial = {
        key: spatial_diagnostics(data) for key, data in domains.items() if not key.endswith("TRAIN")
    }
    distributions, oracle = distribution_comparison(domains), shrinkage(domains)
    interpretation = hypothesis_decisions(core, distributions, spatial, oracle)
    canonical = {}
    for short in ("g01", "g02"):
        data = domains[f"{short}_TRAIN"]
        canonical[short] = core_diagnostics({**data, "valid": data["canonical_mask"]})
    summary = {
        "domains": core,
        "TRAIN_canonical_calibration_reference": canonical,
        "TRAIN_paired_phase_difference_m": {
            g: domains[f"{g}_TRAIN"]["TRAIN_paired_phase_difference_m"] for g in ("g01", "g02")
        },
        "distribution_shift": distributions,
        "spatial": spatial,
        "interpretation": interpretation,
        "counters": counters,
        "CONFIRM_P_source": "Authenticated one-shot NPZ; no new CONFIRM inference",
        "training_steps": 0,
        "production_change": False,
    }
    save("m3_diag_summary.json", summary)
    save("m3_diag_shrinkage.json", oracle)
    decision = {
        "M3_REAL_TRAINING_DIAGNOSIS_STATUS": "PASS_DIAGNOSIS_COMPLETE",
        "BASELINE_HEAD": HEAD,
        "ONE_SHOT_RESULT_SHA256": ONE_SHOT,
        **interpretation["hypotheses"],
        **{
            k: interpretation[k]
            for k in (
                "PRIMARY_FAILURE_MECHANISM",
                "SECONDARY_FAILURE_MECHANISM",
                "SPLIT_REPRESENTATIVENESS_STATUS",
                "RECOMMENDED_INTERVENTION_FAMILY",
            )
        },
        "TRAINING_STEPS_THIS_STAGE": 0,
        "OTHER_CANDIDATE_CONFIRM_EVALUATIONS": 0,
        "PEC_REFERENCE_READS": 0,
        "I15_NEW_SCIENTIFIC_READS": 0,
        "PRODUCTION_CHANGE": False,
        "C2_NEW_CONFIRM_INFERENCE_BATCHES": 0,
        "INTERVENTION_IMPLEMENTED": False,
        "ALPHA_SELECTED_OR_DEPLOYED": False,
        "NEXT_STAGE": "S02_I16A_M3_INTERVENTION_DESIGN_ONLY",
    }
    for group in ("g01", "g02"):
        decision[f"{group.upper()}_CONFIRM_SIGN_AGREEMENT"] = core[f"{group}_CONFIRM"][
            "sign_agreement_abs_R_ge_05"
        ]
        decision[f"{group.upper()}_CONFIRM_FRACTION_PIXELS_IMPROVED"] = core[f"{group}_CONFIRM"][
            "fraction_pixels_improved"
        ]
        for label, alpha in (("025", "0.25"), ("050", "0.50"), ("075", "0.75")):
            decision[f"SHRINKAGE_ALPHA_{label}_{group.upper()}_MAE"] = oracle["domains"][
                f"{group}_CONFIRM"
            ][alpha]["MAE"]
    seal(decision, auth["inputs"])
    print(
        json.dumps(
            {
                "status": decision["M3_REAL_TRAINING_DIAGNOSIS_STATUS"],
                "recommended_family": decision["RECOMMENDED_INTERVENTION_FAMILY"],
            }
        ),
        flush=True,
    )


def verify():
    baseline()
    manifest, decision = read(OUT / "result_manifest.json"), read(OUT / "decision.json")
    require(
        decision
        == {**manifest["decision"], RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
        "RESULT_SEAL_MISMATCH",
    )
    require(decision["ONE_SHOT_RESULT_SHA256"] == ONE_SHOT, "ONE_SHOT_ANCHOR_MISMATCH")
    for path, expected in manifest["inputs"].items():
        require(receipt(path) == expected, f"INPUT_DRIFT: {path}")
    for name, expected in manifest["artifacts"].items():
        require(receipt(OUT / name) == expected, f"ARTIFACT_DRIFT: {name}")
    require(
        all(
            decision[k] == 0
            for k in (
                "TRAINING_STEPS_THIS_STAGE",
                "OTHER_CANDIDATE_CONFIRM_EVALUATIONS",
                "PEC_REFERENCE_READS",
                "I15_NEW_SCIENTIFIC_READS",
            )
        )
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_FAILURE",
    )
    print(
        json.dumps(
            {
                "verify": "PASS",
                "status": decision["M3_REAL_TRAINING_DIAGNOSIS_STATUS"],
                "result_sha256": decision[RESULT_KEY],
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
        run()


if __name__ == "__main__":
    main()
