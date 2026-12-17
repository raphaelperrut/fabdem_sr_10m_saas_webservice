"""Metadata-only design of fixed physical residual shrinkage; never runs a model."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import diagnose_sr_m3_real_training as diagnosis  # noqa: E402

frozen = diagnosis.frozen
ROOT = Path(__file__).resolve().parents[1]
HEAD = "14e343453587a5588d22a381d04efc0d729a1073"
DIAGNOSIS_SHA = "2f4d690863a9932863afd0e8bf0fa6b38200d9bddf38762a85385ac029d0db76"
CHECKPOINT_SHA = "ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67"
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-INTERVENTION-DESIGN")
CANDIDATE = "M3_C2_S025"
ALPHA = 0.25
RESULT_KEY = "M3_INTERVENTION_DESIGN_RESULT_SHA256"
require, read, receipt, encode = frozen.require, frozen.read, frozen.receipt, frozen.encode


def baseline():
    require(frozen.git("rev-parse", "HEAD") == HEAD, "BASELINE_HEAD_MISMATCH")
    require(frozen.git("branch", "--show-current") == frozen.BRANCH, "BRANCH_MISMATCH")


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def authenticate():
    baseline()
    require(
        receipt(diagnosis.OUT / "result_manifest.json")["sha256"] == DIAGNOSIS_SHA,
        "DIAGNOSIS_RESULT_SHA256_MISMATCH",
    )
    original = diagnosis.baseline
    try:
        diagnosis.baseline = baseline
        with contextlib.redirect_stdout(io.StringIO()):
            diagnosis.verify()
    finally:
        diagnosis.baseline = original
    manifest = read(diagnosis.OUT / "result_manifest.json")
    decision = read(diagnosis.OUT / "decision.json")
    require(
        decision[diagnosis.RESULT_KEY] == DIAGNOSIS_SHA
        and decision["M3_REAL_TRAINING_DIAGNOSIS_STATUS"] == "PASS_DIAGNOSIS_COMPLETE",
        "DIAGNOSIS_DECISION_MISMATCH",
    )
    require(
        decision["H2_OUTPUT_AMPLITUDE_MISCALE"] == "SUPPORTED"
        and decision["RECOMMENDED_INTERVENTION_FAMILY"] == "A",
        "DIAGNOSIS_BASIS_MISMATCH",
    )
    require(
        not decision["INTERVENTION_IMPLEMENTED"] and not decision["ALPHA_SELECTED_OR_DEPLOYED"],
        "HISTORICAL_DIAGNOSIS_STATE_MISMATCH",
    )
    confirm = diagnosis.confirm
    previous = read(confirm.OUT / "decision.json")
    require(
        previous["M3_ONE_SHOT_CONFIRM_STATUS"] == "REJECT_M3_REAL_CONFIRM"
        and previous["SCIENTIFIC_CONFIRM_EVALUATIONS"] == 1,
        "CONSUMED_CONFIRM_STATE_MISMATCH",
    )
    require(
        previous["M3_SELECTED_CANDIDATE"] == "M3_C2"
        and previous["SELECTED_EPOCH"] == 25
        and previous["SELECTED_STEP"] == 150,
        "PARENT_MODEL_IDENTITY_MISMATCH",
    )
    require(
        previous["M3_SELECTED_CHECKPOINT"] == confirm.CHECKPOINT.as_posix()
        and previous["M3_SELECTED_CHECKPOINT_SHA256"] == CHECKPOINT_SHA
        and receipt(confirm.CHECKPOINT)["sha256"] == CHECKPOINT_SHA,
        "CHECKPOINT_MISMATCH",
    )
    oracle = read(diagnosis.OUT / "m3_diag_shrinkage.json")
    require(
        oracle["DIAGNOSTIC_ONLY"] and not oracle["alpha_selected_or_deployed"],
        "EXPLORATORY_ORACLE_STATE_MISMATCH",
    )
    evidence = {}
    for group in ("g01", "g02"):
        values = oracle["domains"][f"{group}_CONFIRM"]
        require(
            all(values["0.25"][k] < values["0.00"][k] for k in ("MAE", "RMSE")),
            "FIXED_ALPHA_RATIONALE_MISMATCH",
        )
        evidence[group] = {"B0": values["0.00"], "S025_exploratory": values["0.25"]}
    input_auth = read(confirm.TRAIN / "m3_input_authentication.json")
    config = read(confirm.TRAIN / "m3_training_config.json")
    require(
        config["candidate_matrix"]["M3_C2"]
        == ["A1_FULL_RESOLUTION_RESIDUAL_CNN", "L0_M2_WEIGHTED_L1"],
        "C2_CONFIGURATION_MISMATCH",
    )
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        inputs[(diagnosis.OUT / name).as_posix()] = expected
    paths = [
        diagnosis.OUT / "result_manifest.json",
        diagnosis.OUT / "decision.json",
        Path(__file__),
        ROOT / "tests/unit/test_sr_m3_intervention_design.py",
        ROOT / "scripts/build_sr_m3_geosampa_continuous_mdt.py",
        ROOT / "scripts/build_sr_m3_second_real_group.py",
    ]
    for path in paths:
        inputs[path.as_posix()] = receipt(path)
    return {
        "BASELINE_HEAD": HEAD,
        "DIAGNOSIS_RESULT_SHA256": DIAGNOSIS_SHA,
        "inputs": inputs,
        "checkpoint_path": confirm.CHECKPOINT.as_posix(),
        "checkpoint_receipt": receipt(confirm.CHECKPOINT),
        "parent_candidate": "M3_C2",
        "parent_epoch": 25,
        "parent_step": 150,
        "groups": input_auth["groups"],
        "exploratory_evidence": evidence,
        "scientific_pixel_reads": 0,
        "MODEL_FORWARDS": 0,
        "TRAINING_STEPS": 0,
    }


def composition_contract():
    """Declarative operation graph, not an executable model wrapper."""
    return {
        "equation": "SR = B10 + 0.25 * P_C2",
        "P_C2": "Frozen TARGET_SCALE * frozen C2 normalized network output",
        "ALPHA": ALPHA,
        "alpha_units": "dimensionless",
        "ordered_operations": [
            {
                "id": "denormalize",
                "expression": "P_C2_m = TARGET_SCALE_m * output_normalized",
                "output_units": "metres",
                "source": "unchanged frozen C2 pipeline",
            },
            {
                "id": "shrink_once",
                "expression": "P_S025_m = 0.25 * P_C2_m",
                "input_units": "metres",
                "output_units": "metres",
                "application_count": 1,
            },
            {"id": "compose", "expression": "SR_m = B10_m + P_S025_m", "output_units": "metres"},
        ],
        "scale_location": "physical residual after denormalization, before adding B10",
        "B10_coefficient": 1.0,
        "normalized_network_output_unchanged": True,
        "prohibited": [
            "alpha applied to B10 or full SR",
            "alpha applied twice",
            "alpha applied to normalized output before denormalization",
            "changed TARGET_SCALE",
            "/100",
            "round2",
            "fitted vertical/bias correction",
        ],
        "output_validity": "unchanged B10 validity; do not change nodata or masks",
        "scoring_validity": "unchanged paired T10-valid AND B10-valid pixels for B0 and candidate",
        "runtime_implementation_this_stage": False,
    }


def make_contract(auth):
    selection_path = frozen.R0 / "m3_selection_contract.json"
    r0 = read(selection_path)
    gates = r0["dev_gates"]
    references = {}
    for name in (
        "m3_architecture_contract.json",
        "m3_loss_contract.json",
        "m3_data_requirements.json",
    ):
        path = frozen.R0 / name
        references[name] = {"path": path.as_posix(), **receipt(path)}
    for name in (
        "m3_train_normalization.json",
        "m3_training_config.json",
        "m3_two_group_membership.json",
        "m3_two_group_split_contract.json",
    ):
        path = diagnosis.confirm.TRAIN / name
        references[name] = {"path": path.as_posix(), **receipt(path)}
    pipeline = {
        name: {"path": (ROOT / "scripts" / name).as_posix(), **receipt(ROOT / "scripts" / name)}
        for name in (
            "train_sr_m3_two_group_real.py",
            "build_sr_m3_geosampa_continuous_mdt.py",
            "build_sr_m3_second_real_group.py",
        )
    }
    return {
        "schema": "m3_intervention_design.v1",
        "stage": "DESIGN_ONLY",
        "BASELINE_HEAD": HEAD,
        "DIAGNOSIS_RESULT_SHA256": DIAGNOSIS_SHA,
        "SELECTED_INTERVENTION": CANDIDATE,
        "ALPHA": ALPHA,
        "variant_type": "CALIBRATED_MODEL_VARIANT_NOT_RETRAINED_CHECKPOINT",
        "parent": {
            "candidate": "M3_C2",
            "epoch": 25,
            "step": 150,
            "checkpoint": auth["checkpoint_path"],
            "sha256": CHECKPOINT_SHA,
            "architecture": "A1_FULL_RESOLUTION_RESIDUAL_CNN",
            "width": 264,
            "residual_blocks": 20,
            "trainable_parameters": 25120393,
            "loss_lineage": "L0_M2_WEIGHTED_L1; no new training",
        },
        "composition": composition_contract(),
        "preserved_references": references,
        "pipeline_references": pipeline,
        "r0_selection_reference": {"path": selection_path.as_posix(), **receipt(selection_path)},
        "preservation": {
            "architecture": "UNCHANGED",
            "weights": "UNCHANGED",
            "normalization": "UNCHANGED_TRAIN_ONLY",
            "preprocessing": "UNCHANGED",
            "B10_T10_vertical_units_and_construction": "UNCHANGED",
            "masks": "UNCHANGED",
            "patch_inference_geometry": "UNCHANGED",
            "historical_memberships_and_guard_bands": "UNCHANGED",
            "production": "UNCHANGED",
        },
        "evidence_status": {
            "ALPHA_SELECTED_FROM_EXPLORATORY_EVIDENCE": True,
            "PREVIOUS_CONFIRM_CONSUMED": True,
            "ORIGINAL_C2_CONFIRM_REJECTION_REMAINS_VALID": True,
            "ORIGINAL_C2_STATUS": "REJECT_M3_REAL_CONFIRM",
            "SHRINKAGE_CANDIDATE_INDEPENDENTLY_VALIDATED": False,
            "INDEPENDENT_VALIDATION": "PENDING",
            "ALPHA_FURTHER_OPTIMIZATION_ALLOWED": False,
            "calibration_data": "Consumed G01/G02_CONFIRM diagnosis alpha oracle",
            "exploratory_alpha025_metrics": auth["exploratory_evidence"],
            "validation_claim": "No independent confirmation or production acceptance",
        },
        "validation_sequence": [
            "Authenticate C2 checkpoint, frozen contracts, diagnosis and this design",
            "Implement the fixed physical-metres shrinkage descriptor/wrapper in "
            "the subsequent experimental stage",
            "Evaluate historical G01/G02 domains as regression diagnostics only; "
            "never relabel consumed CONFIRM as independent validation",
            "Evaluate structural, seams, periodicity and hydrology using "
            "applicable frozen M3 operators and thresholds",
            "Independently confirm the single frozen S025 variant on one "
            "previously unexposed, geographically disjoint GeoSampa block",
        ],
        "future_implementation": {
            "new_checkpoint_weights": False,
            "packaging": "Reference the same parent .pt path/SHA plus immutable alpha "
            "descriptor; do not rewrite parent checkpoint",
            "normalization_fit_or_target_scale_change": False,
            "input_channels": ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "B10 validity"],
            "infer_reuse": "train_sr_m3_two_group_real::make_model/normalize/infer; parent "
            "residual denormalization unchanged",
            "tile_support_core_halo_px": [160, 128, 16],
            "canonical_phase_rc": [0, 0],
            "padding": "frozen normalized zero and DEM mask=0 outside owned evaluation domain",
            "postprocessing": "Only fixed alpha after physical residual denormalization; no "
            "conditioning, clipping, averaging or vertical calibration",
            "training_steps": 0,
            "hyperparameter_or_alpha_sweep": False,
        },
        "independent_block_protocol": {
            "role": "CONFIRMATION_ONLY_NOT_A_G03_TRAINING_GROUP",
            "status_this_stage": "NOT_SELECTED_NOT_ACQUIRED",
            "block_id": None,
            "source_family": "GeoSampa MDT 2020; same proven R14/R15 lineage",
            "source_family_search_allowed": False,
            "G03_REQUIRED": False,
            "max_block_acquisition_attempts": 1,
            "max_independent_confirmation_assessments": 1,
            "new_block_grid": {
                "crs": "EPSG:31983",
                "shape": [640, 640],
                "pixel_size_m": 10,
                "side_m": 6400,
                "area_km2": 40.96,
                "origin_lattice_m": 10,
                "north_up": True,
            },
            "metadata_selection": "Reuse R15 official articulation/footprint/Sentinel metadata "
            "enumeration; generalize exclusion from G01 to the complete frozen "
            "exposure ledger",
            "exposure_ledger": "Before any new target values, hash the full G01/G02 extents and "
            "every prior geographic footprint used for training, selection or "
            "diagnosis, including relevant historical evaluation ROIs. "
            "Metadata-only inventories do not themselves consume targets. If "
            "prior exposure cannot be authenticated, do not claim independence.",
            "prior_group_extents": [
                {"group_id": g["group_id"], "grid": g["grid"]} for g in auth["groups"]
            ],
            "minimum_edge_distance_from_exposed_domains_m": 2240,
            "rank_in_order": [
                "complete official delivery/coverage metadata",
                "maximum minimum edge distance to all exposed domains",
                "maximum official articulation boundary clearance",
                "minimum required LAZ count",
                "minimum new FABDEM tile cost from frozen cache inventory",
                "ascending easting then northing",
            ],
            "selection_forbidden": [
                "target Z or residual",
                "slope/relief/difficulty",
                "NDVI or Sentinel appearance",
                "model performance",
                "shrinkage success",
            ],
            "preacquisition_freeze": (
                "Hash metadata inventory, exposure ledger, ranking, selected block "
                "and all required source/articulation IDs before scientific reads; no"
                " coordinate choice in this design stage"
            ),
            "one_attempt_definition": (
                "One frozen block and the official files needed to certify/build it. "
                "Metadata enumeration is permitted; no second block after "
                "acquisition, support or metric failure."
            ),
            "reuse_build_pipeline": (
                "R14/R15 official terrain-reduced MDT LAZ, certified continuous TIN, "
                "fixed 100 native-center evaluations per T10 cell, >=95/100 native "
                "support, authenticated deterministic vertical route to EGM2008; R4 "
                "FABDEM direct bilinear strict support; frozen Sentinel "
                "collection/window/ranking/scaling"
            ),
            "source_support_independence": (
                "Audit actual contributing TIN point/triangle support and "
                "FABDEM/Sentinel native cell stencils against all exposed domains. "
                "The 2.24km geographic buffer does not replace this audit. R14's 30m "
                "is an INITIAL compute halo, not a maximum: preserve adaptive "
                "circumcircle certification. If support independence cannot be "
                "proved, no confirmation claim."
            ),
            "group_validity_gates": (
                "Reuse R14/R15 target/FABDEM/Sentinel coverage and source/vertical "
                "qualification gates without new fitting or thresholds"
            ),
            "block_replacement_after_failure": False,
            "unavailability_action": (
                "Record INDEPENDENT_VALIDATION=UNAVAILABLE_NOT_CONFIRMED with the "
                "reason and preserve the independent-validation limitation. Do not "
                "substitute consumed strips, another block, PEC/I15 or another source"
                " family."
            ),
            "normalization_alpha_selection_or_training_on_new_block": False,
            "generalization_scope": "Geographic independence within GeoSampa; cross-source-family "
            "generalization NOT_TESTED",
        },
        "acceptance": {
            "scope": "Future independent block only; historical regression scores are diagnostics",
            "finite_deterministic_output": True,
            "MAE": "candidate < B0",
            "RMSE": "candidate <= B0",
            "paired_mask": "identical authenticated T10-valid AND B10-valid support for both "
            "products",
            "per_block_frozen_gates": {
                k: gates[k]
                for k in (
                    "structural",
                    "hydro_gate_e",
                    "periodicity_gate_f",
                    "phase_consistency",
                    "identity",
                    "technical",
                )
            },
            "gate_applicability": {
                "historical_strips": (
                    "GEOMETRY_AMENDED where full-square requirements are unsupported; "
                    "diagnostics only, never independent acceptance"
                ),
                "new_full_640_block": (
                    "Apply applicable R0 per-block structural/hydro/technical, seam/PSD, "
                    "phase and LOW identity limits unchanged. This restores dimensionally"
                    " supported R0 endpoints, not the multi-group statistical design."
                ),
                "missing_required_support": (
                    "FAIL_CLOSED_NOT_CONFIRMED; no dropping/replacing the frozen block or"
                    " silently passing an unavailable gate"
                ),
                "multi_group_bootstrap_minimum_groups_and_5pct_improvement_floor": (
                    "NOT_APPLICABLE_TO_USER_REQUESTED_SINGLE_BLOCK_ENGINEERING_CONFIRMATION;"
                    " no statistical/source-family generalization claim"
                ),
                "accuracy_override": (
                    "User's MAE strict improvement / RMSE nonworsening replaces R0 "
                    "stricter RMSE and relative-improvement floors; no +5% pooled RMSE "
                    "tolerance"
                ),
            },
            "confirmation_pass_budget": (
                "One assessment of one frozen candidate/block; if required by R0 "
                "technical/phase gates, preregister canonical+control64 and their "
                "deterministic repeats before opening; no alternate alpha, "
                "checkpoint, geometry or block"
            ),
            "no_adjustment_after_confirmation": True,
            "failure_action": "Record rejection/limitation, retain candidate unchanged, stop; no "
            "automatic retraining or production change",
        },
        "this_stage": {
            "TRAINING_STEPS": 0,
            "MODEL_FORWARDS": 0,
            "SCIENTIFIC_PIXEL_READS": 0,
            "ACQUISITION_ATTEMPTS": 0,
            "DOWNLOADS": 0,
            "PEC_REFERENCE_READS": 0,
            "I15_NEW_SCIENTIFIC_READS": 0,
            "PRODUCTION_CHANGE": False,
            "INTERVENTION_IMPLEMENTED": False,
        },
        "NEXT_STAGE": "S02_I16A_M3_SHRINKAGE_IMPLEMENTATION_AND_VALIDATION",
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
    require(not OUT.exists(), "DESIGN_OUTPUT_EXISTS_USE_VERIFY")
    auth = authenticate()
    contract = make_contract(auth)
    save("m3_intervention_authentication.json", auth)
    save("m3_intervention_contract.json", contract)
    decision = {
        "M3_INTERVENTION_DESIGN_STATUS": "PASS_DESIGN_ONLY",
        "BASELINE_HEAD": HEAD,
        "DIAGNOSIS_RESULT_SHA256": DIAGNOSIS_SHA,
        "SELECTED_INTERVENTION": CANDIDATE,
        "ALPHA": ALPHA,
        "PARENT_CANDIDATE": "M3_C2",
        "PARENT_EPOCH": 25,
        "PARENT_STEP": 150,
        "FROZEN_C2_CHECKPOINT": auth["checkpoint_path"],
        "FROZEN_C2_CHECKPOINT_SHA256": CHECKPOINT_SHA,
        "INDEPENDENT_VALIDATION": "PENDING",
        "ALPHA_SELECTED_FROM_EXPLORATORY_EVIDENCE": True,
        "PREVIOUS_CONFIRM_CONSUMED": True,
        "ORIGINAL_C2_REJECTION_REMAINS_VALID": True,
        "CALIBRATED_VARIANT_NOT_RETRAINED_CHECKPOINT": True,
        "SHRINKAGE_CANDIDATE_INDEPENDENTLY_VALIDATED": False,
        "ALPHA_FURTHER_OPTIMIZATION_ALLOWED": False,
        "G03_REQUIRED": False,
        "NEW_SOURCE_FAMILY_SEARCH_ALLOWED": False,
        "MAX_NEW_BLOCK_ATTEMPTS": 1,
        "TRAINING_STEPS": 0,
        "MODEL_FORWARDS": 0,
        "SCIENTIFIC_PIXEL_READS": 0,
        "ACQUISITION_ATTEMPTS": 0,
        "PEC_REFERENCE_READS": 0,
        "I15_NEW_SCIENTIFIC_READS": 0,
        "INTERVENTION_IMPLEMENTED": False,
        "PRODUCTION_CHANGE": False,
        "INTERVENTION_CONTRACT_SHA256": receipt(OUT / "m3_intervention_contract.json")["sha256"],
        "NEXT_STAGE": contract["NEXT_STAGE"],
    }
    seal(decision, auth["inputs"])
    print(
        json.dumps(
            {
                "status": decision["M3_INTERVENTION_DESIGN_STATUS"],
                "candidate": CANDIDATE,
                "alpha": ALPHA,
                "result_sha256": receipt(OUT / "result_manifest.json")["sha256"],
            }
        )
    )


def verify():
    baseline()
    manifest, decision = read(OUT / "result_manifest.json"), read(OUT / "decision.json")
    require(
        decision
        == {**manifest["decision"], RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
        "RESULT_SEAL_MISMATCH",
    )
    require(
        decision["DIAGNOSIS_RESULT_SHA256"] == DIAGNOSIS_SHA
        and decision["FROZEN_C2_CHECKPOINT_SHA256"] == CHECKPOINT_SHA,
        "ANCHOR_MISMATCH",
    )
    require(
        decision["SELECTED_INTERVENTION"] == CANDIDATE
        and decision["ALPHA"] == 0.25
        and decision["INDEPENDENT_VALIDATION"] == "PENDING",
        "DESIGN_IDENTITY_MISMATCH",
    )
    for path, expected in manifest["inputs"].items():
        require(receipt(path) == expected, f"INPUT_DRIFT: {path}")
    for name, expected in manifest["artifacts"].items():
        require(receipt(OUT / name) == expected, f"ARTIFACT_DRIFT: {name}")
    require(
        all(
            decision[k] == 0
            for k in (
                "TRAINING_STEPS",
                "MODEL_FORWARDS",
                "SCIENTIFIC_PIXEL_READS",
                "ACQUISITION_ATTEMPTS",
                "PEC_REFERENCE_READS",
                "I15_NEW_SCIENTIFIC_READS",
            )
        )
        and not decision["PRODUCTION_CHANGE"]
        and not decision["INTERVENTION_IMPLEMENTED"],
        "ISOLATION_FAILURE",
    )
    print(
        json.dumps(
            {
                "verify": "PASS",
                "status": decision["M3_INTERVENTION_DESIGN_STATUS"],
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
