#!/usr/bin/env python3
"""I12 phases01–04: one frozen loss and unseen-holdout requirements, never train."""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["GDAL_PAM_ENABLED"] = "NO"
for _name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_name] = "1"

import numpy as np  # noqa: E402

import cleanup_sr_diagnostics as cleanup  # noqa: E402
import train_sr_proxy_m1 as m1  # noqa: E402

ROOT = cleanup.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I12-loss-design"
I11 = ROOT / "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run03"
THRESHOLD_M = 0.10
LOSS_NAME = "DOMAIN_BALANCED_WEIGHTED_L1"
EVAL_STATUS = "CONSUMED_BY_M1_ONE_SHOT_EVALUATION"
HOLDOUT_REQUIRED = "NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED"
SCOPE = "CLEANUP_AND_M2_LOSS_AND_HOLDOUT_PREREGISTRATION_ONLY"
read, write, sha, identity, require = (
    cleanup.read,
    cleanup.write,
    cleanup.sha,
    cleanup.identity,
    cleanup.require,
)
UNALTERED = (
    "architecture",
    "encoder",
    "encoder_weights",
    "activation",
    "in_channels",
    "out_channels",
    "init",
    "optimizer",
    "learning_rate",
    "adam_betas",
    "adam_eps",
    "weight_decay",
    "scheduler",
    "max_epochs",
    "early_stopping_patience",
    "early_stopping_min_delta",
    "seed",
    "batch_size",
    "augmentation",
    "sampling",
    "DEV_EVAL_sampling",
    "checkpoint_selection",
    "DEV_metric",
    "training_device",
    "torch_threads",
    "epoch_semantics",
    "oversampling",
    "channel7_limitation",
)


def low_membership(target_m):
    """Float64 meters, inclusive threshold, no epsilon or normalized comparison."""
    return np.abs(np.asarray(target_m, np.float64)) <= THRESHOLD_M


def frozen_weights(n_low, n_valid):
    require(0 < n_low < n_valid, "BLOCKED_DEGENERATE_TRAIN_DOMAINS")
    p_low = n_low / n_valid
    p_high = 1 - p_low
    w_low, w_high = 0.5 / p_low, 0.5 / p_high
    require(all(math.isfinite(v) and v > 0 for v in (w_low, w_high)), "BLOCKED_NONFINITE_WEIGHT")
    return {
        "N_VALID_TRAIN": n_valid,
        "N_LOW": n_low,
        "N_HIGH": n_valid - n_low,
        "P_LOW_TRAIN": p_low,
        "P_HIGH_TRAIN": p_high,
        "W_LOW": w_low,
        "W_HIGH": w_high,
        "float64_expected_mass_LOW": p_low * w_low,
        "float64_expected_mass_HIGH": p_high * w_high,
        "W_LOW_rational": str(Fraction(n_valid, 2 * n_low)),
        "W_HIGH_rational": str(Fraction(n_valid, 2 * (n_valid - n_low))),
        "exact_rational_mass_LOW": "1/2",
        "exact_rational_mass_HIGH": "1/2",
    }


def population(patches, shards, loader=None):
    """Recount physical residual on valid, unique TRAIN cores. Never load DEV/EVAL."""
    loader = loader or (lambda r: m1.corpus.load_shard(r, check_hash=False))
    records = {r["block_id"]: r for r in shards}
    grouped = {}
    seen_ids = set()
    for patch in patches:
        if patch["split"] != "TRAIN":
            continue
        require(patch["id"] not in seen_ids, "BLOCKED_DUPLICATE_PATCH_ID")
        seen_ids.add(patch["id"])
        grouped.setdefault(patch["block_id"], []).append(patch)
    blocks, n_valid, n_low = [], 0, 0
    for block, items in grouped.items():
        require(records[block]["split"] == "TRAIN", "BLOCKED_NON_TRAIN_SHARD")
        a = loader(records[block])
        occupied = np.zeros(a["target"].shape, bool)
        valid_count, low_count = 0, 0
        for p in items:
            c, r, c1, r1 = p["local_core"]
            require(
                c1 - c == r1 - r == 128
                and 0 <= r < r1 <= occupied.shape[0]
                and 0 <= c < c1 <= occupied.shape[1],
                "BLOCKED_CORE_GEOMETRY",
            )
            require(not occupied[r:r1, c:c1].any(), "BLOCKED_DUPLICATE_CORE_SUPPORT")
            occupied[r:r1, c:c1] = True
            valid = np.asarray(a["valid"][r:r1, c:c1], bool)
            target_m = np.asarray(a["target"][r:r1, c:c1], np.float64) - np.asarray(
                a["inputs"][0, r:r1, c:c1], np.float64
            )
            require(np.isfinite(target_m[valid]).all(), "BLOCKED_NONFINITE_VALID_TARGET")
            valid_count += int(valid.sum())
            low_count += int((low_membership(target_m) & valid).sum())
        blocks.append(
            {
                "block_id": block,
                "patch_count": len(items),
                "N_VALID": valid_count,
                "N_LOW": low_count,
                "N_HIGH": valid_count - low_count,
            }
        )
        n_valid += valid_count
        n_low += low_count
    weights = frozen_weights(n_low, n_valid)
    return {
        **weights,
        "blocks": blocks,
        "split": "TRAIN_ONLY",
        "unique_patch_ids": len(seen_ids),
        "core_shape": [128, 128],
        "overlap_pixels": 0,
        "target_semantics": "float64(T_native_float32)-float64(B_proxy_float32); valid I09 mask",
        "membership": "abs(target_m)<=0.10; invalid excluded; exact zero is LOW",
    }


def weighted_l1(pred_norm, target_norm, target_m, valid, w_low, w_high):
    """Reference core loss; autograd permitted on synthetic controls, no optimizer."""
    import torch

    require(
        pred_norm.shape == target_norm.shape == target_m.shape == valid.shape, "BLOCKED_LOSS_SHAPES"
    )
    require(valid.dtype == torch.bool and bool(valid.any()), "BLOCKED_EMPTY_OR_NONBOOL_VALID")
    require(target_m.dtype == torch.float64, "BLOCKED_METERS_REQUIRE_FLOAT64")
    require(all(math.isfinite(w) and w > 0 for w in (w_low, w_high)), "BLOCKED_NONFINITE_WEIGHT")
    p, t, meters = pred_norm[valid], target_norm[valid], target_m[valid]
    require(all(bool(torch.isfinite(v).all()) for v in (p, t, meters)), "BLOCKED_NONFINITE_LOSS")
    # Construct double constants directly, avoiding float32 rounding of frozen weights.
    weight = torch.where(
        meters.abs() <= THRESHOLD_M,
        torch.tensor(w_low, dtype=torch.float64, device=meters.device),
        torch.tensor(w_high, dtype=torch.float64, device=meters.device),
    )
    return (weight * (p - t).abs().to(torch.float64)).sum() / weight.sum()


def core_weighted_l1(pred_norm, target_norm, target_m, valid, w_low, w_high):
    require(pred_norm.shape[-2:] == (160, 160), "BLOCKED_SUPPORT160")
    sliced = [v[..., 16:144, 16:144] for v in (pred_norm, target_norm, target_m, valid)]
    return weighted_l1(*sliced, w_low, w_high)


def settings(config):
    expected = {
        "batch_size": 16,
        "max_epochs": 30,
        "early_stopping_patience": 5,
        "early_stopping_min_delta": 0,
        "optimizer": "Adam",
        "learning_rate": 1e-4,
        "adam_betas": [0.9, 0.999],
        "adam_eps": 1e-8,
        "weight_decay": 0,
        "scheduler": None,
        "seed": 42,
        "architecture": "SMP_UNET_RESNET34_7_TO_1",
        "init": "FROM_SCRATCH",
        "encoder_weights": None,
        "augmentation": None,
        "in_channels": 7,
        "out_channels": 1,
    }
    require(all(config[k] == v for k, v in expected.items()), "BLOCKED_M1_SETTING_CHANGED")
    return {k: copy.deepcopy(config[k]) for k in UNALTERED}


def authenticate_baseline():
    require(
        read(cleanup.OUTPUT / "cleanup_validation.json")["CLEANUP_STATUS"] == "PASS",
        "BLOCKED_PHASE00_NOT_COMPLETE",
    )
    require(cleanup.git("rev-parse", "HEAD") == cleanup.HEAD, "BLOCKED_BASELINE_HEAD")
    critical = cleanup.critical_authenticate()
    require(
        not cleanup.git("diff", "--name-only")
        and not cleanup.git("diff", "--cached", "--name-only"),
        "BLOCKED_TRACKED_WORKTREE_DIRTY",
    )
    allowed = {
        "scripts/cleanup_sr_diagnostics.py",
        "scripts/design_sr_proxy_m2_loss.py",
        "tests/unit/test_sr_proxy_m2_loss_design.py",
        "docs/V1_1_S02_M2_LOSS_AND_HOLDOUT_DESIGN.md",
    }
    untracked = set(cleanup.git("ls-files", "--others", "--exclude-standard").splitlines())
    require(untracked <= allowed, "BLOCKED_UNEXPECTED_UNTRACKED_FILE")
    data = m1.authenticate_inputs(full=False)
    require(sha(I11 / "decision.json") == cleanup.I11_DECISION_SHA, "BLOCKED_I11_DECISION_HASH")
    d = read(I11 / "decision.json")
    require(
        d["PROXY_EVAL_V2_STATUS"] == EVAL_STATUS and d["M1_RESULT"] == "REJECT_PROXY",
        "BLOCKED_EVAL_STATE",
    )
    return data, {
        "BASELINE_HEAD": cleanup.HEAD,
        "SR_BASELINE_S02_V1": m1.design.HISTORICAL,
        "critical": critical,
        "cleanup_validation": identity(cleanup.OUTPUT / "cleanup_validation.json"),
        "I11_decision": identity(I11 / "decision.json"),
        "tracked_worktree_clean": True,
        "new_untracked_paths": sorted(untracked),
        "EVAL_predictions_used_for_design": False,
    }


def holdout_contract(data):
    split = data["split"]
    forbidden = {s: list(split["membership"][s]) for s in ("TRAIN", "DEV", "PROXY_EVAL")}
    frozen_eval = read(data["pointer"]["evaluation_contract"]["path"])
    gates = copy.deepcopy(frozen_eval["gates"])
    return {
        "schema": "S02-I12-NEW-HOLDOUT-CONTRACT-v1",
        "status": "PREREGISTERED_NOT_BUILT",
        "M2_INDEPENDENT_EVAL_REQUIREMENT": HOLDOUT_REQUIRED,
        "old_EVAL_status": EVAL_STATUS,
        "FUTURE_M2_REUSE_OF_EVAL_V2": "PROHIBITED_FOR_UNBIASED_MODEL_SELECTION",
        "minimum_blocks": 20,
        "preferred_blocks": 20,
        "membership": None,
        "geography_priority": [
            "NEW_COMPATIBLE_GEOGRAPHY_OR_MOSAIC",
            "PROVEN_UNSEEN_EXTENSION",
            "LAST_RESORT_NEVER_USED_REGION_OF_SAME_SOURCE",
        ],
        "source_class": "technically compatible native DEM nominal30m class; authenticate "
        "compatibility before materialization",
        "source_authentication_required": [
            "path/identity",
            "SHA256",
            "CRS",
            "shape",
            "dtype",
            "transform",
            "nodata",
            "scale/offset",
            "vertical_datum_status",
            "source_provenance_status",
        ],
        "unknown_vertical_datum": "NO_ABSOLUTE_ALTIMETRIC_CLAIM",
        "proxy_task": {
            "scale_factor": 3,
            "truth": "T_native",
            "D3": "mean of complete valid3x3, require9/9",
            "coarse_grid": "same native origin, spacing3x; incomplete edges discarded and "
            "never promoted",
            "B_proxy": "bilinear coarse->native target using frozen I08 operator",
            "residual": "T_native-B_proxy",
            "composition": "B_proxy+R_pred_m",
            "reference_source": identity(m1.design.SOURCE),
        },
        "geometry": {
            "support": 160,
            "core": 128,
            "halo": 16,
            "stride": 128,
            "guard_band_pixels": 160,
            "block_erosion_per_side_pixels": 84,
            "proxy_dependency_halo_pixels": 4,
            "macroblock_rule": "max(30km ground,6*patch physical width), ceil to3 native pixels",
            "complete_macroblocks_only": True,
            "old17_partial_edge_blocks_auto_promotion": False,
        },
        "channels": list(m1.design.ORDER),
        "normalization": data["pointer"]["normalization"],
        "TARGET_SCALE_M": m1.SCALE,
        "refit_normalization_on_holdout": False,
        "Sentinel": {
            "selection_policy": m1.corpus.selection_contract(),
            "selection_contract_identity": identity(
                Path(data["pointer"]["active_root"]) / "sentinel_selection_contract.json"
            ),
            "selection_and_acquisition_contract": "exact I09 protocol; "
            "future new geography may require new STAC IDs",
            "interval": m1.corpus.INTERVAL,
            "collection": "sentinel-2-l2a",
            "bands": list(m1.corpus.BANDS),
            "reflectance": "float32 DN*0.0001 exactly once, no clipping or DN boost",
            "NDVI": "float32(nir-red)/(nir+red+float32(1e-6)), after target-grid "
            "alignment; same I08 function",
            "mask": "same DEM validity semantics; no new mask feature or spectral ablation",
            "reference_item_manifest": identity(
                Path(data["pointer"]["active_root"]) / "sentinel_item_manifest.json"
            ),
        },
        "excluded_block_ids_by_split": forbidden,
        "excluded_qualified_block_ids": [
            m1.design.SOURCE_HASH + ":" + b for ids in forbidden.values() for b in ids
        ],
        "excluded_geometries": [
            {"id": b["id"], "bounds": b["bounds"], "geographic_bounds": b["geographic_bounds"]}
            for b in split["blocks"]
            if b["id"] in set(sum(forbidden.values(), []))
        ],
        "I06_exclusions_and_buffer": split["I06_exclusions"],
        "reference_split_geometry": split["geometry"],
        "all_prior_exposure_rule": "I13 must inventory/authenticate the union of ALL S01/S02 "
        "diagnostic footprints that influenced M2, including I06+buffer; "
        "no overlap, relabeling or source-ID evasion",
        "footprint_registry_sources": [
            identity(m1.design.ROI_FILE),
            data["pointer"]["split"],
            identity(I11 / "decision.json"),
        ],
        "selection": {
            "seed": 42,
            "performance_blind": True,
            "algorithm": "freeze source/universe and all exclusions first; rank complete "
            "eligible candidates by SHA256 of canonical JSON "
            "[42,source_SHA256,CRS,transform,pixel_bounds]; ascending digest, "
            "lexical qualified ID tie; first20; block if fewer20",
            "allowed_pre_model_attributes": [
                "geometry",
                "elevation_distribution",
                "slope",
                "roughness",
                "valid_fraction",
                "geometric_source_zero_fraction",
            ],
            "forbidden": [
                "M1_error",
                "M2_prediction",
                "M2_error",
                "spectral_response",
                "target_residual_error",
                "performance",
            ],
        },
        "bootstrap": {
            "unit": "MACROBLOCK",
            "paired": True,
            "replicates": 10000,
            "seed": 42,
            "CI_percent": 95,
            "percentiles": [2.5, 97.5],
            "primary": "M2-B0",
            "secondary": "M2-M1",
            "M1_secondary_requirement": "execute frozen M1 on the SAME new holdout "
            "after M2 DEV checkpoint selection is sealed",
        },
        "gates_unchanged_I08_I10": gates,
        "proxy_accuracy_M2_vs_B0": {
            "macro_MAE": "M2<B0",
            "macro_RMSE": "M2<B0",
            "median_relative_MAE_min": 0.05,
            "fraction_blocks_improving_min": 0.70,
            "bootstrap_MAE_difference_CI_upper_max": 0,
            "structural_primary_regression_max": 0.02,
            "baseline_zero": "MAE_B0==0 -> MAE_M2==0 exactly; no epsilon",
            "relative_improvement_zero_baseline": 0,
            "all_required": True,
        },
        "new_zero_or_low_gate": False,
        "low_zero_diagnostics_required": True,
        "unsealing": "only after independent membership, source contracts, loss "
        "contract and M2 DEV-selected checkpoint are sealed; B0/M1/M2 one "
        "final evaluation, no tuning/reselection",
        "I13_scope": "build and seal holdout only; no model evaluation",
        "new_holdout_built": False,
    }


def phase_authenticate():
    OUT.mkdir(parents=True, exist_ok=True)
    require(not (OUT / "baseline_authentication.json").exists(), "REFUSING_OVERWRITE")
    _, auth = authenticate_baseline()
    write(OUT / "baseline_authentication.json", auth)
    with (OUT / "executed_design_script.py").open("xb") as stream:
        stream.write(Path(__file__).read_bytes())
    write(OUT / "design_script_identity.json", identity(__file__))
    print(json.dumps({"phase": "01", "baseline_authenticated": True}), flush=True)


def phase_loss():
    require(
        sha(__file__) == read(OUT / "design_script_identity.json")["sha256"],
        "BLOCKED_SCRIPT_CHANGED",
    )
    require(not (OUT / "loss_contract_m2_v1.json").exists(), "REFUSING_OVERWRITE")
    data = m1.authenticate_inputs(full=False)
    auth = read(OUT / "baseline_authentication.json")
    require(
        sha(I11 / "decision.json") == auth["I11_decision"]["sha256"], "BLOCKED_I11_DECISION_HASH"
    )
    p = population(data["patches"], data["shards"])
    write(OUT / "train_low_residual_population.json", p)
    frozen = settings(data["config"])
    contract = {
        "schema": "S02-I12-M2-LOSS-CONTRACT-v1",
        "LOSS_NAME": LOSS_NAME,
        "threshold_m": THRESHOLD_M,
        "threshold_norm": float(np.float64(THRESHOLD_M) / np.float64(m1.SCALE)),
        "threshold_norm_float64_hex": float(np.float64(THRESHOLD_M) / np.float64(m1.SCALE)).hex(),
        **{
            k: v
            for k, v in p.items()
            if k not in ("blocks", "split", "core_shape", "overlap_pixels")
        },
        "formula": "sum(weight*abs(pred_norm-target_norm))/sum(weight) over valid "
        "core pixels of each batch",
        "membership": "LOW iff abs(R_target_m)<=0.10; HIGH iff >0.10; no epsilon; "
        "exact-zero belongs LOW",
        "TARGET_SCALE_M": m1.SCALE,
        "target_norm_semantics": "UNCHANGED I09 float32 residual / float32 TARGET_SCALE_M",
        "target_m_semantics": p["target_semantics"],
        "physical_target_loader_requirement": "carry float64 physical target metadata "
        "separately for membership; never invert rounded normalized target; "
        "no extra model input channel",
        "weight_policy": "fixed once from full unique valid TRAIN core population; never "
        "fit per batch/DEV/EVAL",
        "batch_normalization": "sum weights of actual valid batch pixels; no per-batch class "
        "equalization; single-domain batch constant weights cancel",
        "expected_weight_mass_LOW": 0.5,
        "expected_weight_mass_HIGH": 0.5,
        "expected_mass_scope": "TRAIN corpus weighting mass, not guaranteed50/50 error value or "
        "gradient per batch",
        "source_split_hash": m1.EXPECTED_HASHES["split"],
        "normalization_hash": m1.EXPECTED_HASHES["normalization"],
        "I11_decision_hash": auth["I11_decision"]["sha256"],
        "population": identity(OUT / "train_low_residual_population.json"),
        "M2_unchanged_settings": frozen,
        "M2_MAX_EPOCHS_POLICY": "UNCHANGED_FROM_M1",
        "initialization": {
            "policy": "FROM_SCRATCH",
            "seed": 42,
            "load_M1_weights": False,
            "load_M1_optimizer": False,
        },
        "DEV_checkpoint_selection": "UNCHANGED strict minimum equal-macroblock normalized residual "
        "MAE; earliest tie",
        "DEV_diagnostics_per_epoch": [
            "global_macro_MAE",
            "exact_zero_MAE",
            "abs_target_le_0.10_MAE",
            "abs_target_gt_0.10_MAE",
            "pred_target_std_ratio",
            "pred_target_meanabs_ratio",
        ],
        "diagnostics_checkpoint_reselection": False,
        "composition": "B_proxy+R_pred_m",
        "prohibited_changes": list(UNALTERED)
        + [
            "input_normalization",
            "TARGET_SCALE_M",
            "TRAIN_DEV_membership",
            "patch_geometry",
            "Sentinel",
            "NDVI",
            "mask",
            "postprocessing",
            "zero_specific_penalty",
            "hard_zero_gate",
            "residual_clipping",
            "posthoc_threshold",
            "EVAL_based_weight_or_threshold_tuning",
        ],
        "PROXY_EVAL_V2_STATUS": EVAL_STATUS,
        "EVAL_V2_USED_FOR_LOSS_DESIGN": False,
        "TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "NEW_CHECKPOINT": False,
    }
    write(OUT / "loss_contract_m2_v1.json", contract)
    write(OUT / "loss_contract_seal.json", identity(OUT / "loss_contract_m2_v1.json"))
    print(
        json.dumps(
            {
                "phase": "02",
                **{
                    k: p[k]
                    for k in (
                        "N_VALID_TRAIN",
                        "N_LOW",
                        "N_HIGH",
                        "P_LOW_TRAIN",
                        "P_HIGH_TRAIN",
                        "W_LOW",
                        "W_HIGH",
                    )
                },
            }
        ),
        flush=True,
    )


def phase_holdout():
    require(
        sha(__file__) == read(OUT / "design_script_identity.json")["sha256"],
        "BLOCKED_SCRIPT_CHANGED",
    )
    require(
        sha(OUT / "loss_contract_m2_v1.json") == read(OUT / "loss_contract_seal.json")["sha256"],
        "BLOCKED_LOSS_HASH",
    )
    require(not (OUT / "holdout_contract_v1.json").exists(), "REFUSING_OVERWRITE")
    data = m1.authenticate_inputs(full=False)
    write(OUT / "holdout_contract_v1.json", holdout_contract(data))
    write(OUT / "holdout_contract_seal.json", identity(OUT / "holdout_contract_v1.json"))
    p = read(OUT / "train_low_residual_population.json")
    c = read(cleanup.OUTPUT / "cleanup_validation.json")
    decision = {
        **{
            k: v
            for k, v in c.items()
            if k not in ("post_apply_authentication", "optional_categories", "disk_note")
        },
        "I12_STATUS": "PASS",
        "BASELINE_HEAD": cleanup.HEAD,
        "M1_RESULT": "REJECT_PROXY",
        "I11_HYPOTHESIS": "CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL",
        "PROXY_EVAL_V2_STATUS": EVAL_STATUS,
        "EVAL_V2_USED_FOR_LOSS_DESIGN": False,
        "LOW_RESIDUAL_THRESHOLD_M": THRESHOLD_M,
        "TRAIN_VALID_CORE_PIXELS": p["N_VALID_TRAIN"],
        "TRAIN_LOW_PIXELS": p["N_LOW"],
        "TRAIN_HIGH_PIXELS": p["N_HIGH"],
        **{k: p[k] for k in ("P_LOW_TRAIN", "P_HIGH_TRAIN", "W_LOW", "W_HIGH")},
        "LOSS_NAME": LOSS_NAME,
        "LOSS_EXPECTED_WEIGHT_MASS_LOW": 0.5,
        "LOSS_EXPECTED_WEIGHT_MASS_HIGH": 0.5,
        "M2_ARCHITECTURE_CHANGE": False,
        "M2_OPTIMIZER_CHANGE": False,
        "M2_MAX_EPOCHS_CHANGE": False,
        "M2_BATCH_CHANGE": False,
        "LOSS_CONTRACT_SHA256": sha(OUT / "loss_contract_m2_v1.json"),
        "HOLDOUT_CONTRACT_SHA256": sha(OUT / "holdout_contract_v1.json"),
        "M2_INDEPENDENT_EVAL_REQUIREMENT": HOLDOUT_REQUIRED,
        "NEW_HOLDOUT_BUILT": False,
        "TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "NEW_CHECKPOINT": False,
        "PROXY_EVAL_NEW_FORWARDS": 0,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "S02_I13_NEW_UNSEEN_PROXY_HOLDOUT_BUILD",
        "CLAIM_SCOPE": SCOPE,
    }
    write(OUT / "decision.json", decision)
    print(json.dumps(decision), flush=True)


def phase_verify():
    require(not (OUT / "manifest_after.json").exists(), "REFUSING_OVERWRITE")
    require(read(OUT / "validation.json")["status"] == "PASS", "BLOCKED_VALIDATION")
    require(
        sha(__file__) == read(OUT / "design_script_identity.json")["sha256"],
        "BLOCKED_SCRIPT_CHANGED",
    )
    cleanup.critical_authenticate()
    for r in read(cleanup.OUTPUT / "tracked_before.json"):
        require(sha(r["path"]) == r["sha256"], "BLOCKED_TRACKED_CHANGE")
    for name in ("loss", "holdout"):
        seal = read(OUT / f"{name}_contract_seal.json")
        require(sha(seal["path"]) == seal["sha256"], "BLOCKED_CONTRACT_CHANGED")
    files = [
        identity(p)
        for folder in (cleanup.OUTPUT, OUT)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    ]
    deliverables = [
        identity(ROOT / p)
        for p in (
            "scripts/cleanup_sr_diagnostics.py",
            "scripts/design_sr_proxy_m2_loss.py",
            "tests/unit/test_sr_proxy_m2_loss_design.py",
            "docs/V1_1_S02_M2_LOSS_AND_HOLDOUT_DESIGN.md",
        )
    ]
    write(
        OUT / "manifest_after.json",
        {
            "schema": "S02-I12-FINAL-MANIFEST-v1",
            "files": files,
            "deliverables": deliverables,
            "HEAD": cleanup.HEAD,
            "CLAIM_SCOPE": SCOPE,
        },
    )
    print(json.dumps({"phase": "04", "preserved": True, "artifacts": len(files)}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase", required=True, choices=("authenticate", "loss", "holdout", "verify")
    )
    args = parser.parse_args()
    {
        "authenticate": phase_authenticate,
        "loss": phase_loss,
        "holdout": phase_holdout,
        "verify": phase_verify,
    }[args.phase]()


if __name__ == "__main__":
    main()
