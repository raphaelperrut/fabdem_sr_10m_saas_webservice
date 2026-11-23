"""One scientific opening of frozen M3_CONFIRM, C2 only; hash-only offline verify."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import train_sr_m3_two_group_real as frozen  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEAD = "e1ee8b8c25e51450a8da1f5cd738dba5fbdaeaba"
PREVIOUS = "71230d2a1bad9d59aca84be867856163973fa759e02f272a6a878f65eaf82cb2"
CHECKPOINT_SHA = "ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67"
CANDIDATE = "M3_C2"
ARCH = "A1_FULL_RESOLUTION_RESIDUAL_CNN"
LOSS = "L0_M2_WEIGHTED_L1"
TRAIN = frozen.OUT
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-ONE-SHOT-CONFIRM")
CHECKPOINT = TRAIN / "checkpoints/M3_C2.pt"
RESULT_KEY = "M3_ONE_SHOT_CONFIRM_RESULT_SHA256"
BOXES = {"g01": [512, 0, 640, 640], "g02": [0, 512, 640, 640]}
require, read, receipt, encode = frozen.require, frozen.read, frozen.receipt, frozen.encode


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def baseline():
    require(frozen.git("rev-parse", "HEAD") == HEAD, "BASELINE_HEAD_MISMATCH")
    require(frozen.git("branch", "--show-current") == frozen.BRANCH, "BRANCH_MISMATCH")


def confirm_rules():
    return {
        "timing": "PREOPEN_PREMETRIC",
        "candidate": CANDIDATE,
        "checkpoint_sha256": CHECKPOINT_SHA,
        "epoch": 25,
        "step": 150,
        "GEOMETRY_AMENDMENT": "TWO_GROUP_FULL_SPAN_STRIPS_V1",
        "GROUP_CATASTROPHIC_REGRESSION_THRESHOLD": 0.05,
        "group_catastrophic_rule": "C2_MAE > 1.05*B0_MAE OR C2_RMSE > 1.05*B0_RMSE",
        "threshold_equality": "NOT_CATASTROPHIC",
        "PASS": "finite/stable AND pooled C2 MAE < B0 MAE AND pooled C2 RMSE <= B0 RMSE "
        "AND no catastrophic group",
        "MIXED": "pooled MAE/RMSE satisfy PASS inequalities BUT at least one catastrophic group",
        "REJECT": "pooled C2 MAE >= B0 MAE OR pooled C2 RMSE > B0 RMSE",
        "small_group_regressions": "Report all; <=5% does not veto pooled PASS",
        "authority": "User's explicit preopening +5% rule and subsequent decision diff",
        "scientific_evaluations_max": 1,
        "inference": "Frozen canonical phase=0 only; five exactly-once cores per strip; "
        "no repeat/control-phase inference",
        "stability": "Frozen deterministic software/device profile; strict state load; "
        "eval/no-grad; finite inputs/outputs, exact core coverage; no scientific repeat",
        "pooled": "Concatenate identical paired-valid pixels from both strips; "
        "RMSE=sqrt(pooled squared error mean)",
        "macro": "Separately report equal-strip mean of per-strip metrics as in training",
        "full_square_diagnostics": "GEOMETRY_AMENDED; diagnostics only; no adjusted thresholds",
        "tuning_retraining_other_candidates": "FORBIDDEN",
    }


def authenticate():
    baseline()
    require(
        receipt(TRAIN / "result_manifest.json")["sha256"] == PREVIOUS,
        "PREVIOUS_RESULT_SHA256_MISMATCH",
    )
    # Only the predecessor's old-HEAD guard is rebound in memory to this authenticated
    # successor HEAD. All immutable input/artifact/checkpoint checks remain unchanged.
    original = frozen.baseline
    try:
        frozen.baseline = baseline
        with contextlib.redirect_stdout(io.StringIO()):
            frozen.verify()
    finally:
        frozen.baseline = original
    previous = read(TRAIN / "result_manifest.json")
    decision = read(TRAIN / "decision.json")
    require(decision[frozen.RESULT_KEY] == PREVIOUS, "PREVIOUS_DECISION_MISMATCH")
    require(
        decision["M3_TWO_GROUP_TRAINING_STATUS"] == "PASS_M3_DEV_CANDIDATE_SELECTED",
        "PREVIOUS_STATUS_MISMATCH",
    )
    require(decision["M3_SELECTED_CANDIDATE"] == CANDIDATE, "SELECTED_CANDIDATE_MISMATCH")
    require(decision["M3_SELECTED_CHECKPOINT"] == CHECKPOINT.as_posix(), "CHECKPOINT_PATH_MISMATCH")
    require(decision["M3_SELECTED_CHECKPOINT_SHA256"] == CHECKPOINT_SHA, "CHECKPOINT_SHA_MISMATCH")
    require(receipt(CHECKPOINT)["sha256"] == CHECKPOINT_SHA, "CHECKPOINT_BYTES_MISMATCH")
    require(
        decision["M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION"] == 0,
        "CONFIRM_PREVIOUSLY_USED_FOR_SELECTION",
    )
    selected = read(TRAIN / "m3_selected_checkpoint.json")
    require(
        selected["candidate"] == CANDIDATE and not selected["M3_CONFIRM_OPENED"],
        "SELECTED_CONTRACT_MISMATCH",
    )
    record = read(TRAIN / "m3_c2_training.json")
    require(
        record["selected_epoch"] == 25
        and record["architecture"] == ARCH
        and record["loss"] == LOSS,
        "C2_ARCHITECTURE_OR_EPOCH_MISMATCH",
    )
    require(
        next(e for e in record["epochs"] if e["epoch"] == 25)["step"] == 150,
        "SELECTED_STEP_MISMATCH",
    )
    split = read(TRAIN / "m3_two_group_split_contract.json")
    membership = read(TRAIN / "m3_two_group_membership.json")
    config = read(TRAIN / "m3_training_config.json")
    norm = read(TRAIN / "m3_train_normalization.json")
    require(config["candidate_matrix"][CANDIDATE] == [ARCH, LOSS], "C2_CONFIG_MISMATCH")
    require(
        config["split_contract_sha256"]
        == receipt(TRAIN / "m3_two_group_split_contract.json")["sha256"],
        "SPLIT_HASH_MISMATCH",
    )
    require(
        config["membership_sha256"] == receipt(TRAIN / "m3_two_group_membership.json")["sha256"],
        "MEMBERSHIP_HASH_MISMATCH",
    )
    require(
        norm["fit_split"] == "TRAIN"
        and norm["DEV_contribution"] == 0
        and norm["M3_CONFIRM_contribution"] == 0,
        "NORMALIZATION_SCOPE_MISMATCH",
    )
    require(
        split["GEOMETRY_AMENDMENT"] == "TWO_GROUP_FULL_SPAN_STRIPS_V1"
        and split["GUARD_WIDTH"] == 16,
        "GEOMETRY_OR_GUARD_MISMATCH",
    )
    require(encode(frozen.membership(split)) == encode(membership), "MEMBERSHIP_CHANGED")
    groups = read(TRAIN / "m3_input_authentication.json")["groups"]
    require([g["short"] for g in groups] == ["g01", "g02"], "GROUP_IDENTITIES_MISMATCH")
    confirm_members = [r for r in membership["patches"] if r["split"] == "M3_CONFIRM"]
    require(len(confirm_members) == 10, "CONFIRM_MEMBERSHIP_COUNT_MISMATCH")
    for group, geometry in zip(groups, split["groups"], strict=True):
        require(group["group_id"] == geometry["group_id"], "GROUP_GEOMETRY_MISMATCH")
        require(
            geometry["boxes_rc"]["M3_CONFIRM"] == BOXES[group["short"]], "CONFIRM_GEOMETRY_MISMATCH"
        )
        rows = [r for r in confirm_members if r["group_id"] == group["group_id"]]
        require(
            len(rows) == 5
            and sum(
                (r["target_bounds_rc"][2] - r["target_bounds_rc"][0])
                * (r["target_bounds_rc"][3] - r["target_bounds_rc"][1])
                for r in rows
            )
            == 81920,
            "CONFIRM_CORE_COVERAGE_MISMATCH",
        )
    inputs = dict(previous["inputs"])
    for name, expected in previous["artifacts"].items():
        inputs[(TRAIN / name).as_posix()] = expected
    for path in (
        TRAIN / "decision.json",
        TRAIN / "result_manifest.json",
        Path(__file__),
        ROOT / "tests/unit/test_sr_m3_one_shot_confirm.py",
    ):
        inputs[path.as_posix()] = receipt(path)
    return {
        "authentication_status": "PASS",
        "BASELINE_HEAD": HEAD,
        "previous_result_sha256": PREVIOUS,
        "inputs": inputs,
        "groups": groups,
        "split": split,
        "confirm_membership": confirm_members,
        "config": config,
        "normalization": norm,
        "checkpoint": CHECKPOINT.as_posix(),
        "checkpoint_receipt": receipt(CHECKPOINT),
        "candidate": CANDIDATE,
        "selected_epoch": 25,
        "selected_step": 150,
        "normalization_receipt": receipt(TRAIN / "m3_train_normalization.json"),
        "scientific_confirm_reads_before_authentication": 0,
    }


def catastrophic(baseline_metrics, candidate_metrics):
    return any(candidate_metrics[k] > 1.05 * baseline_metrics[k] for k in ("MAE", "RMSE"))


def classify(b0, c2, groups, finite_stable):
    products = [b0, c2, *[g[p] for g in groups for p in ("B0", "C2")]]
    if not finite_stable or not all(
        math.isfinite(p[k]) and p[k] >= 0 for p in products for k in ("MAE", "RMSE")
    ):
        return "TECHNICAL_FAILURE"
    if c2["MAE"] >= b0["MAE"] or c2["RMSE"] > b0["RMSE"]:
        return "REJECT_M3_REAL_CONFIRM"
    if any(catastrophic(g["B0"], g["C2"]) for g in groups):
        return "MIXED_M3_REAL_CONFIRM"
    return "PASS_M3_REAL_CONFIRM"


def load_model(auth):
    require(auth["candidate"] == CANDIDATE, "OTHER_CANDIDATE_FORBIDDEN")
    torch = frozen.configure_runtime()
    profile = auth["config"]["runtime"]
    require(
        str(torch.__version__) == profile["torch"]
        and torch.get_num_threads() == profile["threads"],
        "FROZEN_RUNTIME_MISMATCH",
    )
    device = profile["device"]
    require(device == "cpu" or torch.cuda.is_available(), "FROZEN_DEVICE_UNAVAILABLE")
    frozen.seed_all(torch)
    checkpoint = torch.load(CHECKPOINT, map_location=device, weights_only=True)
    for key, expected in {
        "candidate": CANDIDATE,
        "architecture": ARCH,
        "loss": LOSS,
        "epoch": 25,
        "steps": 150,
        "normalization_sha256": auth["normalization_receipt"]["sha256"],
        "split_sha256": auth["config"]["split_contract_sha256"],
        "membership_sha256": auth["config"]["membership_sha256"],
    }.items():
        require(checkpoint[key] == expected, f"CHECKPOINT_METADATA_MISMATCH: {key}")
    spec = read(frozen.R0 / "m3_architecture_contract.json")[ARCH]
    require(
        (spec["width"], spec["blocks"], spec["trainable_parameters"]) == (264, 20, 25120393),
        "A1_SPEC_MISMATCH",
    )
    model = frozen.make_model(ARCH, spec).to(device)
    model.load_state_dict(checkpoint["state_dict"], strict=True)
    require(
        sum(p.numel() for p in model.parameters()) == spec["trainable_parameters"],
        "MODEL_CAPACITY_MISMATCH",
    )
    model.eval().requires_grad_(False)
    return torch, model, device


class OneShotOpening:
    """Explicit successor-stage authorization; predecessor's disk guard stays frozen."""

    def __init__(self, auth):
        require(auth["authentication_status"] == "PASS", "UNAUTHENTICATED_OPENING")
        self.auth, self.opened = auth, set()
        save(
            "m3_confirm_opening_claim.json",
            {
                "candidate": CANDIDATE,
                "checkpoint_sha256": CHECKPOINT_SHA,
                "rules_sha256": receipt(OUT / "m3_confirm_rules.json")["sha256"],
                "authentication_sha256": receipt(OUT / "m3_confirm_authentication.json")["sha256"],
                "membership": auth["confirm_membership"],
                "scientific_evaluations_authorized": 1,
                "automatic_retry": False,
            },
        )

    def region(self, group):
        short = group["short"]
        require(short in BOXES and short not in self.opened, "SECOND_SCIENTIFIC_OPENING_FORBIDDEN")
        require(group in self.auth["groups"], "UNAUTHENTICATED_GROUP")
        self.opened.add(short)
        original = frozen.allowed_read
        try:

            def allow(split):
                require(split == "M3_CONFIRM", "NONCONFIRM_SCIENTIFIC_READ_FORBIDDEN")

            frozen.allowed_read = allow
            return frozen.read_region(group, "M3_CONFIRM", BOXES[short])
        finally:
            frozen.allowed_read = original


def structural(group, base, truth, valid, correction):
    """Frozen local operators on canonical outputs only; no second model evaluation."""
    import numpy as np

    import establish_sr_scientific_baseline as operators

    box = BOXES[group["short"]]
    sr = frozen.compose(base, correction)
    affine = list(group["grid"]["affine"])
    affine[2] += box[1] * 10
    affine[5] -= box[0] * 10
    grid = {
        "transform": affine,
        "crs": group["grid"]["crs"],
        "width": truth.shape[1],
        "height": truth.shape[0],
    }
    products = [np.where(valid, a, np.nan) for a in (truth, base, sr)]
    derived = [operators.derived(a, grid)[0] for a in products]
    attributes = {}
    for key in ("slope", "roughness", "curvature", "local_relief_3x3"):
        a, b, c = [v[key] for v in derived]
        paired = np.isfinite(a) & np.isfinite(b) & np.isfinite(c)
        attributes[key] = {
            "support": int(paired.sum()),
            "B0_MAE": float(np.abs(b - a)[paired].mean()) if paired.any() else None,
            "C2_MAE": float(np.abs(c - a)[paired].mean()) if paired.any() else None,
        }
    axis = "x" if group["short"] == "g01" else "y"
    spectra, seams = {}, {}
    for name, product in (("B0", base), ("C2", sr)):
        error = np.where(valid, product - truth, np.nan)
        spectrum = operators.frequencies(error, np.eye(2) * 10)["axis"][axis]
        require(spectrum.get("complete_transects", 0) >= 64, "INSUFFICIENT_640PX_TRANSECTS")
        spectra[name] = {
            "axis": axis,
            "length_px": 640,
            "complete_transects": spectrum["complete_transects"],
            "mode_amplitude_m": {
                str(p): float(np.sqrt(spectrum["psd"][640 // p] / 640)) for p in (16, 32, 128, 160)
            },
        }
        seams[name] = {}
        for ax, length, offset in (("x", truth.shape[1], box[1]), ("y", truth.shape[0], box[0])):
            coordinates = [i for i in range(2, length - 2) if (i + offset) % 128 == 0]
            seams[name][ax] = operators.boundary_metrics(error, coordinates, ax)
    # Same truth-robust local event definitions as the frozen R0/training scorer.
    patches = np.lib.stride_tricks.sliding_window_view(products[0], (3, 3))
    neighbors = patches.reshape(*patches.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    dt = neighbors - truth[1:-1, 1:-1, None]
    robust = (
        np.isfinite(patches).all(axis=(-1, -2))
        & (np.abs(dt) > 0.02).all(axis=-1)
        & (dt < 0).any(axis=-1)
    )
    hydro = {}
    rr, cc = np.indices(robust.shape)
    rr, cc = rr + box[0] + 1, cc + box[1] + 1
    interior = (np.minimum(rr % 128, 128 - rr % 128) >= 32) & (
        np.minimum(cc % 128, 128 - cc % 128) >= 32
    )
    interior &= (rr >= box[0] + 32) & (rr < box[2] - 32) & (cc >= box[1] + 32) & (cc < box[3] - 32)
    for name, product in (("B0", products[1]), ("C2", products[2])):
        patch = np.lib.stride_tricks.sliding_window_view(product, (3, 3))
        nb = patch.reshape(*patch.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
        dp = nb - product[1:-1, 1:-1, None]
        events = {
            "new_robust_pit": (dp > 0).all(axis=-1),
            "downslope_order_loss": ~((dt < 0) & (dp < 0)).any(axis=-1),
        }
        hydro[name] = {
            part: {
                "support": int(mask.sum()),
                **{k: int((mask & event).sum()) for k, event in events.items()},
            }
            for part, mask in (
                ("all", robust),
                ("interior", robust & interior),
                ("near_seam_or_exterior", robust & ~interior),
            )
        }
    low = valid & (np.abs(truth - base) <= 0.1)
    identity = np.abs(correction[low])
    return {
        "group_id": group["group_id"],
        "status": "GEOMETRY_AMENDED",
        "role": "DIAGNOSTIC_ONLY; no dimension-adjusted thresholds",
        "structural": attributes,
        "long_axis_640": spectra,
        "seams": seams,
        "hydro": hydro,
        "identity_LOW": {
            "support": int(low.sum()),
            "mean_m": float(identity.mean()) if identity.size else None,
            "p95_m": float(np.percentile(identity, 95)) if identity.size else None,
        },
        "phase_consistency": "NOT_EVALUATED_ONE_SHOT_CANONICAL_ONLY",
        "repeat_inference": "NOT_PERFORMED_ONE_SHOT",
    }


def relative(baseline_value, candidate_value):
    return (baseline_value - candidate_value) / baseline_value if baseline_value else None


def base_decision():
    result = {
        "M3_ONE_SHOT_CONFIRM_STATUS": "TECHNICAL_FAILURE",
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREVIOUS,
        "M3_SELECTED_CANDIDATE": CANDIDATE,
        "M3_SELECTED_CHECKPOINT": CHECKPOINT.as_posix(),
        "M3_SELECTED_CHECKPOINT_SHA256": CHECKPOINT_SHA,
        "SELECTED_EPOCH": 25,
        "SELECTED_STEP": 150,
        "M3_CONFIRM_PIXEL_COUNT": 0,
        "SOURCE_FAMILY_GENERALIZATION": "NOT_TESTED",
        "THIRD_SOURCE_FAMILY_AVAILABLE": False,
        "TRAINING_STEPS_THIS_STAGE": 0,
        "OTHER_CANDIDATE_CONFIRM_EVALUATIONS": 0,
        "PRODUCTION_CHANGE": False,
        "PEC_REFERENCE_ELEVATION_READS": 0,
        "I15_TARGET_READS": 0,
        "GEOMETRY_AMENDMENT": "TWO_GROUP_FULL_SPAN_STRIPS_V1",
        "GROUP_CATASTROPHIC_REGRESSION_THRESHOLD": 0.05,
        "SCIENTIFIC_CONFIRM_EVALUATIONS": 0,
        "NEXT_STAGE": "S02_I16A_M3_CONFIRM_DIAGNOSIS",
    }
    for product in ("B0", "C2"):
        for metric in ("MAE", "RMSE", "BIAS", "MEDIAN_ABSOLUTE_ERROR"):
            result[f"{product}_CONFIRM_{metric}"] = None
        for group in ("G01", "G02"):
            for metric in ("MAE", "RMSE"):
                result[f"{group}_CONFIRM_{product}_{metric}"] = None
    for key in (
        "DELTA_MAE_M",
        "DELTA_RMSE_M",
        "RELATIVE_MAE_IMPROVEMENT",
        "RELATIVE_RMSE_IMPROVEMENT",
    ):
        result[key] = None
    return result


def seal(decision, inputs):
    for path, expected in inputs.items():
        require(receipt(path) == expected, f"IMMUTABLE_INPUT_MUTATION: {path}")
    manifest = {
        "decision": decision,
        "inputs": inputs,
        "artifacts": {
            p.relative_to(OUT).as_posix(): receipt(p)
            for p in sorted(OUT.rglob("*"))
            if p.is_file() and p.name not in ("result_manifest.json", "decision.json")
        },
    }
    save("result_manifest.json", manifest)
    save("decision.json", {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]})


def run():
    require(not OUT.exists(), "ONE_SHOT_OUTPUT_ALREADY_EXISTS_NO_RETRY")
    decision, auth = base_decision(), None
    try:
        auth = authenticate()
        save("m3_confirm_authentication.json", auth)
        save("m3_confirm_rules.json", confirm_rules())
        torch, model, device = load_model(auth)
        import numpy as np

        counters = {"canonical_forward_calls": 0}

        def check_forward(module, args):
            require(
                not module.training and not torch.is_grad_enabled(), "TRAINING_OR_GRAD_FORBIDDEN"
            )
            require(tuple(args[0].shape) == (1, 7, 160, 160), "FROZEN_INPUT_SHAPE_MISMATCH")
            require(bool(torch.isfinite(args[0]).all()), "NONFINITE_NORMALIZED_INPUT")
            counters["canonical_forward_calls"] += 1

        handle = model.register_forward_pre_hook(check_forward)
        opening = OneShotOpening(auth)
        decision["SCIENTIFIC_CONFIRM_EVALUATIONS"] = 1
        groups, diagnostics, pooled_base, pooled_sr, pooled_truth = [], [], [], [], []
        for group in auth["groups"]:
            x, truth, valid = opening.region(group)
            baseline_metrics = frozen.pixel_metrics(x[0], truth, valid)
            print(f"one-shot canonical inference: {group['group_id']}", flush=True)
            correction = frozen.infer(
                model, x, auth["normalization"], BOXES[group["short"]], device, phase=0
            )
            require(np.isfinite(correction).all(), "NONFINITE_CONFIRM_PREDICTION")
            sr = frozen.compose(x[0], correction)
            c2_metrics = frozen.pixel_metrics(sr, truth, valid)
            record = {
                "group_id": group["group_id"],
                "short": group["short"],
                "box_rc": BOXES[group["short"]],
                "B0": baseline_metrics,
                "C2": c2_metrics,
                "same_paired_pixel_count": int(valid.sum()),
                "catastrophic_regression": catastrophic(baseline_metrics, c2_metrics),
                "relative_change": {
                    k: -relative(baseline_metrics[k], c2_metrics[k])
                    if baseline_metrics[k]
                    else None
                    for k in ("MAE", "RMSE")
                },
            }
            groups.append(record)
            pooled_base.append(x[0][valid])
            pooled_sr.append(sr[valid])
            pooled_truth.append(truth[valid])
            diagnostics.append(structural(group, x[0], truth, valid, correction))
            path = OUT / "predictions" / f"{group['short']}_confirm.npz"
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as stream:
                np.savez_compressed(
                    stream, B0=x[0], T10=truth, P=correction, SR=sr, paired_valid=valid
                )
            save(f"group_receipts/{group['short']}.json", record)
        handle.remove()
        require(
            counters["canonical_forward_calls"] == 10 and len(opening.opened) == 2,
            "ONE_SHOT_FORWARD_OR_GROUP_COUNT_MISMATCH",
        )
        truth = np.concatenate(pooled_truth)
        valid = np.ones(truth.shape, dtype=bool)
        b0 = frozen.pixel_metrics(np.concatenate(pooled_base), truth, valid)
        c2 = frozen.pixel_metrics(np.concatenate(pooled_sr), truth, valid)
        save(
            "m3_confirm_baseline_metrics.json",
            {
                "pooled": b0,
                "macro": frozen.summarize([g["B0"] for g in groups]),
                "paired_support_identical_to_C2": True,
            },
        )
        save(
            "m3_confirm_c2_metrics.json",
            {
                "pooled": c2,
                "macro": frozen.summarize([g["C2"] for g in groups]),
                "finite_stable": True,
                "stability_method": confirm_rules()["stability"],
                "candidate": CANDIDATE,
                "checkpoint_sha256": CHECKPOINT_SHA,
                **counters,
                "repeat_or_control_phase_forward_calls": 0,
            },
        )
        save("m3_confirm_group_metrics.json", {"groups": groups, "catastrophic_multiplier": 1.05})
        save(
            "m3_confirm_structural_metrics.json",
            {"groups": diagnostics, "status": "GEOMETRY_AMENDED", "inference_repetitions": 0},
        )
        status = classify(b0, c2, groups, True)
        decision.update(
            {
                "M3_ONE_SHOT_CONFIRM_STATUS": status,
                "M3_CONFIRM_RESULT": {
                    "PASS_M3_REAL_CONFIRM": "PASS",
                    "REJECT_M3_REAL_CONFIRM": "REJECT",
                    "MIXED_M3_REAL_CONFIRM": "MIXED",
                }[status],
                "M3_CONFIRM_PIXEL_COUNT": int(truth.size),
                "DELTA_MAE_M": c2["MAE"] - b0["MAE"],
                "DELTA_RMSE_M": c2["RMSE"] - b0["RMSE"],
                "RELATIVE_MAE_IMPROVEMENT": relative(b0["MAE"], c2["MAE"]),
                "RELATIVE_RMSE_IMPROVEMENT": relative(b0["RMSE"], c2["RMSE"]),
                "CATASTROPHIC_GROUPS": [g["short"] for g in groups if g["catastrophic_regression"]],
                "CANONICAL_FORWARD_CALLS": counters["canonical_forward_calls"],
                "NEXT_STAGE": {
                    "PASS_M3_REAL_CONFIRM": "S02_I16A_M3_POST_FREEZE_EXTERNAL_CHECKS",
                    "REJECT_M3_REAL_CONFIRM": "S02_I16A_M3_REAL_TRAINING_DIAGNOSIS",
                    "MIXED_M3_REAL_CONFIRM": "S02_I16A_M3_CONFIRM_DIAGNOSIS",
                }[status],
            }
        )
        for name, metrics in (("B0", b0), ("C2", c2)):
            for metric in ("MAE", "RMSE", "bias", "median_absolute_error"):
                decision[f"{name}_CONFIRM_{metric.upper()}"] = metrics[metric]
        for group in groups:
            for product in ("B0", "C2"):
                for metric in ("MAE", "RMSE"):
                    decision[f"{group['short'].upper()}_CONFIRM_{product}_{metric}"] = group[
                        product
                    ][metric]
        seal(decision, auth["inputs"])
        print(status, flush=True)
    except Exception as exc:
        if (OUT / "result_manifest.json").exists():
            raise
        if not (OUT / "m3_confirm_authentication.json").exists():
            save(
                "m3_confirm_authentication.json",
                {"authentication_status": "FAIL", "error": str(exc), "scientific_confirm_reads": 0},
            )
        decision["M3_ONE_SHOT_CONFIRM_STATUS"] = "TECHNICAL_FAILURE"
        decision["M3_CONFIRM_RESULT"] = "TECHNICAL_FAILURE"
        decision["NEXT_STAGE"] = "S02_I16A_M3_CONFIRM_DIAGNOSIS"
        decision["TECHNICAL_FAILURE"] = str(exc)
        save(
            "technical_failure.json",
            {"error": str(exc), "type": type(exc).__name__, "automatic_retry": False},
        )
        seal(decision, auth["inputs"] if auth else {})
        raise


def verify():
    baseline()
    manifest = read(OUT / "result_manifest.json")
    decision = read(OUT / "decision.json")
    require(
        decision
        == {**manifest["decision"], RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
        "RESULT_SEAL_MISMATCH",
    )
    require(
        decision["PREVIOUS_RESULT_SHA256"] == PREVIOUS
        and decision["M3_SELECTED_CANDIDATE"] == CANDIDATE,
        "CONFIRM_IDENTITY_MISMATCH",
    )
    for path, expected in manifest["inputs"].items():
        require(receipt(path) == expected, f"INPUT_DRIFT: {path}")
    for name, expected in manifest["artifacts"].items():
        require(receipt(OUT / name) == expected, f"ARTIFACT_DRIFT: {name}")
    require(
        decision["TRAINING_STEPS_THIS_STAGE"] == 0
        and decision["OTHER_CANDIDATE_CONFIRM_EVALUATIONS"] == 0
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_FAILURE",
    )
    print(
        json.dumps(
            {
                "verify": "PASS",
                "status": decision["M3_ONE_SHOT_CONFIRM_STATUS"],
                "result_sha256": decision[RESULT_KEY],
                "artifacts": len(manifest["artifacts"]),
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
