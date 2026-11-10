"""Execute the frozen, development-only M2 merge and grid-phase evaluation."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import math
import sys
import traceback
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean

sys.dont_write_bytecode = True

import numpy as np

import design_sr_merge_gridlock_remediation as design
import evaluate_sr_tile_context_remediation as r1
from dtm_sr.application.processing.tiling import TileWindow

r0, diag, transfer = design.r0, r1.diag, r1.transfer
read, write, sha, require = r0.read, r0.write, r0.sha, r0.require
receipt, check = transfer.receipt, transfer.check_receipt
HEAD = "1e741f41d8302d16651c917393c16c9e2bc68d72"
R2_SHA = "4cdf3b9f16001f68df4af43b4caa6a9c8f7e1b4dba85b6b5312d0b6129542491"
OUT = r0.DIAGNOSTICS / "S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run01"
STORAGE = Path("D:/teste_fathom_SR/S02-I16A-R2-R1/run01")
REPORT = r0.ROOT / "docs/V1_1_S02_MERGE_GRIDLOCK_REMEDIATION_EVALUATION.md"
RUN01_OUT, RUN01_STORAGE, RUN01_REPORT = OUT, STORAGE, REPORT
RUN01_FAILURE_SEAL_SHA = "b0e9bbdac273e83e244f645535ec6b296544110a28200045704fc836764e9f11"
ATTEMPT = 1
TESTS = r0.ROOT / "tests/unit/test_sr_merge_gridlock_remediation_evaluation.py"
NAMES = (
    "R2_C0_CURRENT",
    "R2_M1_CENTER_VALID",
    "R2_M2_LINEAR_POU",
    "R2_M3_EXACT_COSINE_POU",
    "R2_P4_FOUR_PHASE_AVERAGE",
)
C0, CENTER, LINEAR, COSINE, P4 = NAMES
ORACLE = "R2_ORACLE_MONOLITHIC"
PHASES = dict(zip(("P0", "PX", "PY", "PXY"), design.PHASES, strict=True))
ISOLATION = {
    k: v
    for k, v in design.ISOLATION.items()
    if k not in ("REAL_MODEL_FORWARDS", "CANDIDATE_SELECTED")
}
RESULT_SHA_KEY = "MERGE_GRIDLOCK_REMEDIATION_RESULT_SHA256"
INTERPRETATION = {
    "merge": "Material: equal-ROI macro seam decrease >2q or fewer boundary-failing ROIs. "
    "A material change of either sign or any change in failed periodic endpoints "
    "supports a merge effect, independent of eligibility.",
    "phase": "For supported directional exact-frequency fits use P0/PX or P0/PY "
    "and the frozen R2-R0 classifier. A locked sensitive mode attenuating below "
    "one half in P4 supports grid lock. Weak/aliased modes stay inconclusive.",
    "oracle": "Strong persistence: both feasible oracle ROIs fail full Gate F and retain "
    "at least half of their C0 failed periodic endpoints at the same endpoints. "
    "Both passing indicates clean oracle. Mixed evidence routes to additional "
    "model-versus-inference diagnostics. Persistence is compatible with "
    "network, fixed inputs or their interaction.",
}


def authenticate_head():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(r0.git("rev-parse", "HEAD^") == design.HEAD, "WRONG_PARENT")
    require(not r0.git("--no-optional-locks", "diff", "HEAD", "--name-only"), "TRACKED_MUTATION")


def frozen_pairs(candidate):
    weights = candidate["weights"]
    pairs = np.asarray(weights["pairs_falling_rising"], dtype="<f8")
    require(pairs.shape == (32, 2) and (pairs > 0).all(), "POU_WEIGHT_SHAPE_OR_SIGN")
    require(np.array_equal(pairs.sum(axis=1), np.ones(32)), "POU_COMPLEMENT")
    require(
        hashlib.sha256(pairs.tobytes()).hexdigest() == weights["pairs_sha256_float64_le_row_major"],
        "POU_WEIGHT_SHA",
    )
    return pairs


def authenticate():
    """Authenticate frozen bytes and historic receipts without reading scientific arrays."""
    authenticate_head()
    contract = design.sealed(design.CONTRACT, R2_SHA)
    require(
        contract["R2_R0_STATUS"] == "PASS_DESIGN_ONLY"
        and contract["NEXT_STAGE"] == design.NEXT
        and contract["BASELINE_HEAD"] == design.HEAD
        and contract["ACTIVE_CANDIDATES"] == list(NAMES)
        and [c["id"] for c in contract["candidates"]] == list(NAMES)
        and contract["MONOLITHIC_ORACLE_ROIS"] == list(design.ORACLE_ROIS)
        and contract["P4_PHASES"] == [list(p) for p in PHASES.values()]
        and contract["SELECTION_RULE"] == design.SELECTION
        and contract["GATE_F_REQUIRED_PASS_ROIS"] == 9
        and contract["HYDRO_GUARDRAIL"] == r0.HYDRO
        and contract["ROI_NAMES"] == list(r0.ROI_NAMES)
        and contract["ROI_SUITE_ROLE"] == "DEVELOPMENT_DIAGNOSTIC_ONLY",
        "R2_CONTRACT_CONTENT",
    )
    require(all(contract[k] == v for k, v in design.ISOLATION.items()), "R2_ISOLATION_DRIFT")
    require(
        contract["EFFECTIVE_NORMALIZED_POU"]
        and not contract["CURRENT_MERGE_IS_EXACT_POU"]
        and contract["MERGE_IMPLEMENTATION_DEFECT"] == "NOT_SUPPORTED",
        "R2_COSINE_AUDIT",
    )
    require(
        contract["candidates"] == design.candidate_design(False)
        and contract["oracle"]["selection_pool"] is False,
        "R2_CANDIDATE_DRIFT",
    )
    for candidate in contract["candidates"][2:4]:
        frozen_pairs(candidate)
    provenance = contract["provenance"]
    old_contract_path = r0.OUT / r0.CONTRACT
    old_contract = design.sealed(old_contract_path, design.R0_SHA)
    require(
        contract["R0_CONTRACT_SHA256"] == design.R0_SHA
        and contract["M2_CHECKPOINT_SHA256"] == design.M2_SHA == sha(r0.CHECKPOINT)
        and (contract["M2_EPOCH"], contract["M2_GLOBAL_STEP"]) == (49, 3724),
        "R2_CHECKPOINT_OR_R0",
    )
    operators = {
        **old_contract["operator_source_sha256"],
        "scripts/design_sr_merge_gridlock_remediation.py": provenance["design_script_sha256"],
    }
    for path, digest in operators.items():
        require(sha(r0.ROOT / path) == digest, f"OPERATOR_DRIFT: {path}")
    r1_path = design.R1 / "result_manifest.json"
    historical = design.sealed(r1_path, design.R1_SHA)
    decision = historical["decision"]
    require(
        decision["I16A_R1_STATUS"] == contract["I16A_R1_STATUS"] == "PASS"
        and decision["TILE_CONTEXT_REMEDIATION_DECISION"] == "NO_ACCEPTABLE_CANDIDATE"
        and decision["SELECTED_CANDIDATE"] is None
        and contract["R1_RESULT_SHA256"] == design.R1_SHA
        and contract["H2_TILE_CONTEXT_FAILURE"] == "SUPPORTED"
        and contract["H2_REMEDIATION_RESPONSE"] == "NOT_SUPPORTED",
        "R1_DECISION_DRIFT",
    )
    require(
        read(design.R1 / "decision.json")
        == {**decision, "TILE_CONTEXT_REMEDIATION_RESULT_SHA256": design.R1_SHA},
        "R1_DECISION_RECEIPT",
    )
    run = design.Evidence(historical["artifacts"])
    execution_path = design.R1 / "execution_receipt.json"
    execution = run.json(execution_path)
    seal_path = r0.I16A / "final_seal.json"
    seal = design.sealed(seal_path, design.I16A_SEAL_SHA)
    known = {
        Path(a["path"]).resolve(): a
        for a in [*historical["artifacts"], *execution["historical_artifacts"], *seal["files"]]
    }
    # Limit the execution to authenticated C0 sources, inputs and frozen evaluation operators.
    c0 = design.R1 / design.C0
    requested = [
        execution_path,
        c0 / "summary.json",
        r0.I16A / "roi_manifest.json",
        r0.I16A / "model_audit_before.json",
        transfer.NORMALIZATION,
        transfer.SENTINEL_CONTRACT,
        Path(r1.__file__),
    ]
    for roi in r0.ROI_NAMES:
        folder = transfer.STORAGE / roi
        requested.extend(
            [
                r0.I16A / f"{roi}.json",
                c0 / f"{roi}.json",
                *(
                    folder / f
                    for f in (
                        "transfer_inputs.npz",
                        "B0.tif",
                        "LEGACY_RESIDUAL.tif",
                        "M2_raw_tiles.npz",
                        "M2_SR.tif",
                        "M2_RESIDUAL.tif",
                    )
                ),
            ]
        )
    artifacts = {}
    for path in requested:
        item = known[diag.assert_allowed(path)]
        check(item)
        artifacts[path.resolve()] = item
    sealed_outputs = [
        (design.OUT / "gate_f_decomposition.json", provenance["gate_f_decomposition_sha256"]),
        (design.OUT / "synthetic_merge_audit.json", provenance["synthetic_merge_audit_sha256"]),
    ]
    for path, digest in sealed_outputs:
        require(sha(path) == digest, f"R2_DESIGN_ARTIFACT_DRIFT: {path}")
    for path in [
        r1_path,
        design.R1 / "decision.json",
        seal_path,
        design.CONTRACT,
        old_contract_path,
        r0.CHECKPOINT,
        *(r0.ROOT / p for p in operators),
        *(p for p, _ in sealed_outputs),
    ]:
        artifacts[path.resolve()] = receipt(diag.assert_allowed(path))
    return contract, list(artifacts.values()), read(r0.I16A / "model_audit_before.json")["M2"]


def phase_windows(shape, phase):
    require(phase in PHASES.values(), "UNREGISTERED_PHASE")

    def spans(size, offset):
        edges = sorted({0, size, *range(offset, size, 128)})
        return zip(edges[:-1], edges[1:], strict=True)

    dx, dy = phase
    h, w = shape
    boxes = ((y0, y1, x0, x1) for y0, y1 in spans(h, dy) for x0, x1 in spans(w, dx))
    return [
        TileWindow(
            i,
            max(0, y0 - 16),
            min(h, y1 + 16),
            max(0, x0 - 16),
            min(w, x1 + 16),
            y0,
            y1,
            x0,
            x1,
            0,
        )
        for i, (y0, y1, x0, x1) in enumerate(boxes)
    ]


def covered_cores(tiles, shape):
    coverage = np.zeros(shape, np.uint8)
    for tile in tiles:
        coverage[design.region(tile, core=True)] += 1
    require(np.all(coverage == 1), "CORE_COVERAGE")


def merge_axis(support, core, size, pairs):
    positions = np.arange(support.start, support.stop)
    weights = np.ones(positions.size)
    if core.start > 0:
        band = positions < core.start + 16
        weights[band] = pairs[positions[band] - (core.start - 16), 1]
    if core.stop < size:
        band = positions >= core.stop - 16
        weights[band] = pairs[positions[band] - (core.stop - 16), 0]
    return weights


def merge_only(candidate, tiles, shape, limit=50):
    ordered = sorted(tiles, key=lambda pair: pair[0].index)
    windows, values = zip(*ordered, strict=True)
    covered_cores(windows, shape)
    if candidate["id"] == CENTER:
        mosaic, _ = design.core_mosaic(windows, values, shape)
        accepted = np.isfinite(mosaic) & (np.abs(mosaic) <= limit)
        return np.where(accepted, mosaic, 0), {
            "rejected": int((~accepted).sum()),
            "abstained": int((~accepted).sum()),
        }
    pairs = frozen_pairs(candidate)
    numerator, denominator, nominal = (np.zeros(shape) for _ in range(3))
    rejected = 0
    for tile, residual in ordered:
        support, core = design.region(tile), design.region(tile, core=True)
        weight = np.outer(
            *[
                merge_axis(s, c, size, pairs)
                for s, c, size in zip(support, core, shape, strict=True)
            ]
        )
        accepted = np.isfinite(residual) & (np.abs(residual) <= limit)
        rejected += int((~accepted).sum())
        nominal[support] += weight
        denominator[support] += np.where(accepted, weight, 0)
        numerator[support] += np.where(accepted, residual, 0) * weight
    error = float(np.abs(nominal - 1).max())
    require(error <= design.TOL, "NOMINAL_2D_POU")
    output = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator > 0)
    return output, {
        "rejected": rejected,
        "abstained": int((denominator == 0).sum()),
        "nominal_max_abs_sum_minus_one": error,
    }


def guarded_phase(residual, valid):
    require(np.isfinite(residual[valid]).all(), "NONFINITE_PHASE")
    rejected = valid & (np.abs(residual) > 50)
    return np.where(valid, np.where(rejected, 0, residual), np.nan), int(rejected.sum())


def phase_average(phases, valid):
    require(tuple(phases) == tuple(PHASES), "PHASE_SET_OR_ORDER")
    p0, px, py, pxy = phases.values()
    common = np.logical_and.reduce([np.isfinite(p) for p in phases.values()])
    require(np.array_equal(common, valid), "PHASE_COMMON_MASK_DRIFT")
    return np.where(common, ((p0 + px) + py + pxy) / 4, np.nan)


def primary_gate(row, residual, legacy, quantum):
    return r1.gate_f(row, residual, legacy, 128, quantum)


def boundary_diagnostics(field, phase):
    dx, dy = phase
    result = {
        axis: r1.SCIENCE.boundary_metrics(
            field, [c for c in range(offset, size, 128) if 2 <= c < size - 1], axis
        )
        for axis, size, offset in zip(("x", "y"), field.shape[::-1], (dx, dy), strict=True)
    }
    scores = [
        d["SEAM_SCORE_m_per_pixel"]
        for d in result.values()
        if d.get("SEAM_SCORE_m_per_pixel") is not None
    ]
    return {"axes": result, "max_supported_grouped_seam": max(scores, default=None)}


def support_preserved(gate, original):
    def endpoints(g):
        records = {}
        for label, group in g["axes"].items():
            coords = tuple(sorted(group["candidate"].get("coordinates_pixels", ())))
            records[label, "grouped", coords] = group
            for item in group["individual_boundaries"]:
                coords = tuple(sorted(item["candidate"]["coordinates_pixels"]))
                records[label, "individual", coords] = item
        return records

    old, new = endpoints(original), endpoints(gate)
    return (
        old.keys() == new.keys()
        and all(
            record["status"].startswith("NOT_ASSESSABLE")
            or not new[key]["status"].startswith("NOT_ASSESSABLE")
            for key, record in old.items()
        )
        and all(
            record.get("derivative_support") != "SUPPORTED"
            or new[key].get("derivative_support") == "SUPPORTED"
            for key, record in old.items()
        )
        and all(
            set(original["periodicity"]["modes"][axis]) - {"status"}
            <= set(gate["periodicity"]["modes"][axis])
            for axis in ("x", "y")
        )
    )


def row_diagnostics(data, residual, surface, gate, technical):
    source, base, valid = data["row"], data["base"], data["valid"]
    split = design.decompose(gate, valid.shape)
    return {
        "ROI": source["ROI"],
        "gate_f": gate,
        **{
            key: split[key]
            for key in (
                "BOUNDARY_GATE_STATUS",
                "PERIODICITY_GATE_STATUS",
                "GATE_F_FAILURE_CLASS",
                "periodicity_modes",
            )
        },
        "FULL_GATE_F_STATUS": gate["status"],
        "hydro": r1.hydro(base, surface, valid, 128),
        "structural": diag.structural(base, surface, source["grid"]),
        "residual": transfer.stats(residual[valid]),
        "technical": technical,
        "support_preserved": support_preserved(gate, data["c0"]["gate_f"]),
    }


def preflight(contract):
    data = {}
    c0 = design.R1 / design.C0
    for roi in r0.ROI_NAMES:
        row = read(r0.I16A / f"{roi}.json")
        old = read(c0 / f"{roi}.json")
        base, valid, legacy, inputs, digests = r1.load_roi(row)
        require(digests == contract["input_lock"]["input_digests_by_ROI"][roi], "C0_INPUT_DRIFT")
        require(digests == old["input_digests"], "R1_C0_INPUT_DRIFT")
        folder = transfer.STORAGE / roi
        paths = [folder / f for f in ("M2_SR.tif", "M2_RESIDUAL.tif")]
        surface, _ = diag.raster_values(paths[0])
        residual, _ = diag.raster_values(paths[1])
        technical = transfer.check_products(paths, row["grid"], valid)
        tiles = diag.load_tiles(roi, "M2")
        require(
            r1.tile_receipts(tiles)
            == r1.tile_receipts([(t, None) for t in phase_windows(valid.shape, PHASES["P0"])]),
            "C0_WINDOWS",
        )
        require(np.isfinite([a.min() for _, a in tiles]).all(), "C0_RAW_NONFINITE")
        merged, rejected, coverage = r1.merge_checked(tiles, valid.shape)
        phase0, post = guarded_phase(merged, valid)
        recomposed, _ = transfer.compose(base, phase0, valid)
        require(np.array_equal(recomposed, surface, equal_nan=True), "C0_SURFACE_DRIFT")
        require(np.array_equal(surface - base, residual, equal_nan=True), "C0_RESIDUAL_DRIFT")
        require(
            (rejected, post) == (old["rejected_premerge"], old["rejected_postmerge"]),
            "C0_REJECTION_DRIFT",
        )
        inputs.flags.writeable = False
        item = {
            "row": row,
            "c0": old,
            "base": base,
            "valid": valid,
            "legacy": legacy,
            "inputs": inputs,
            "tiles": tiles,
            "phase0": phase0,
            "residual0": residual,
            "raw_sha256": sha(folder / "M2_raw_tiles.npz"),
        }
        gate = old["gate_f"]
        split = design.decompose(gate, valid.shape)
        item["c0_result"] = {
            **old,
            **{
                k: split[k]
                for k in (
                    "BOUNDARY_GATE_STATUS",
                    "PERIODICITY_GATE_STATUS",
                    "GATE_F_FAILURE_CLASS",
                    "periodicity_modes",
                )
            },
            "FULL_GATE_F_STATUS": gate["status"],
            "residual": transfer.stats(residual[valid]),
            "technical": technical,
            "support_preserved": True,
            "raw_identity_sha256": item["raw_sha256"],
            "input_identity": "PASS",
            "coverage": coverage,
        }
        data[roi] = item
    return data


def write_products(folder, surface, residual, grid, valid):
    paths = [folder / f for f in ("M2_SR.tif", "M2_RESIDUAL.tif")]
    for path, values in zip(paths, (surface, residual), strict=True):
        transfer.write_tif(path, values, grid, valid)
    return transfer.check_products(paths, grid, valid)


def evaluate_product(data, applied, folder, quantum):
    base, valid, row = data["base"], data["valid"], data["row"]
    surface, post = transfer.compose(base, applied, valid)
    residual = surface - base
    technical = write_products(folder, surface, residual, row["grid"], valid)
    gate = primary_gate(row, residual, data["legacy"], quantum)
    result = row_diagnostics(data, residual, surface, gate, technical)
    require(result["support_preserved"], "FROZEN_GATE_F_SUPPORT_LOST")
    require(
        result["hydro"]["fixed_interior_mask_sha256"]
        == data["c0"]["hydro"]["fixed_interior_mask_sha256"],
        "HYDRO_MASK_DRIFT",
    )
    result["rejected_postmerge"] = post
    result["input_identity"] = "PASS"
    return result, residual


def residual_delta(a, b, valid):
    delta = a[valid] - b[valid]
    return {
        "changed_valid_pixels": int(np.count_nonzero(delta)),
        "mae_m": float(np.abs(delta).mean()),
        "max_abs_m": float(np.abs(delta).max()),
    }


def evaluate_merge(candidate, data, folder, quantum):
    shape = data["valid"].shape
    applied, metrics = merge_only(candidate, data["tiles"], shape)
    result, residual = evaluate_product(data, applied, folder, quantum)
    result["coverage"] = {"status": "PASS", "one_core_per_cell": True}
    result["raw_identity_sha256"] = data["raw_sha256"]
    result["raw_predictions_reused"] = True
    result["merge_vs_C0"] = residual_delta(residual, data["residual0"], data["valid"])
    result["merge_metrics"] = metrics
    result["external_edge"] = {
        "padding": False,
        "clipped_to_ROI": True,
        "valid_in_outer_16px": int(
            np.count_nonzero(data["valid"] & (diag.boundary_geometry(shape)["outer_distance"] < 16))
        ),
    }
    if data["row"]["ROI"] == "ocean_core":
        repeat, repeat_metrics = merge_only(candidate, reversed(data["tiles"]), shape)
        require(
            np.array_equal(applied, repeat) and metrics == repeat_metrics, "MERGE_NONDETERMINISM"
        )
        result["determinism"] = {"status": "PASS", "reverse_raw_replay": True, "max_abs_delta": 0}
    return result


def retry_source():
    seal_path = RUN01_OUT / "failure_seal.json"
    seal = design.sealed(seal_path, RUN01_FAILURE_SEAL_SHA)
    require(seal["status"] == "TECHNICAL_FAILURE", "RUN01_SEAL_STATUS")
    for item in seal["files"]:
        check(item)
    failure = read(RUN01_OUT / "decision.json")
    require(
        failure["R2_R1_STATUS"] == "TECHNICAL_FAILURE"
        and failure["R2_EXECUTION_ATTEMPT"] == 1
        and failure["stage"] == CENTER
        and failure["ROI"] == "multichunk_control"
        and failure["error"] == "FROZEN_GATE_F_SUPPORT_LOST"
        and failure["NEW_MODEL_FORWARDS"] == 0
        and failure["R2_CONTRACT_SHA256"] == R2_SHA,
        "RUN01_RETRY_SCOPE_DRIFT",
    )
    return receipt(seal_path)


def reuse_center(data, quantum):
    roi = data["row"]["ROI"]
    valid, base, row = data["valid"], data["base"], data["row"]
    folder = RUN01_STORAGE / CENTER / roi
    paths = [folder / name for name in ("M2_SR.tif", "M2_RESIDUAL.tif")]
    technical = transfer.check_products(paths, row["grid"], valid)
    surface, _ = diag.raster_values(paths[0])
    residual, _ = diag.raster_values(paths[1])
    require(np.array_equal(surface - base, residual, equal_nan=True), "RUN01_CENTER_RESIDUAL_DRIFT")
    metadata = RUN01_OUT / CENTER / f"{roi}.json"
    if metadata.exists():
        result = read(metadata)
        require(result["raw_identity_sha256"] == data["raw_sha256"], "RUN01_CENTER_RAW_DRIFT")
    else:
        require(roi == "multichunk_control", "UNEXPECTED_MISSING_RUN01_CENTER_METADATA")
        gate = primary_gate(row, residual, data["legacy"], quantum)
        result = row_diagnostics(data, residual, surface, gate, technical)
        covered_cores([tile for tile, _ in data["tiles"]], valid.shape)
        rejected = 0
        for tile, field in data["tiles"]:
            y, x = tile.core_row_offset, tile.core_col_offset
            core = field[y : y + tile.core_height, x : x + tile.core_width]
            rejected += int(np.count_nonzero(~np.isfinite(core) | (np.abs(core) > 50)))
        result.update(
            coverage={"status": "PASS", "one_core_per_cell": True},
            raw_identity_sha256=data["raw_sha256"],
            raw_predictions_reused=True,
            merge_vs_C0=residual_delta(residual, data["residual0"], valid),
            merge_metrics={"rejected": rejected, "abstained": rejected},
            external_edge={
                "padding": False,
                "clipped_to_ROI": True,
                "valid_in_outer_16px": int(
                    np.count_nonzero(
                        valid & (diag.boundary_geometry(valid.shape)["outer_distance"] < 16)
                    )
                ),
            },
            rejected_postmerge=0,
            input_identity="PASS",
        )
    require(support_preserved(result["gate_f"], data["c0"]["gate_f"]), "RUN01_CENTER_SUPPORT_LOST")
    require(
        result["hydro"]["fixed_interior_mask_sha256"]
        == data["c0"]["hydro"]["fixed_interior_mask_sha256"],
        "RUN01_CENTER_HYDRO_MASK_DRIFT",
    )
    return {**result, "run01_products": [receipt(path) for path in paths]}


def write_raw(folder, tiles):
    with (folder / "raw_tiles.npz").open("xb") as stream:
        np.savez_compressed(stream, **{f"tile_{w.index:05d}": p for w, p in tiles})
    write(folder / "tile_geometry.json", r1.tile_receipts(tiles))


def evaluate_phase(name, data, model, folder, counters):
    valid, row = data["valid"], data["row"]
    phase = PHASES[name]
    windows = phase_windows(valid.shape, phase)
    covered_cores(windows, valid.shape)
    roi = row["ROI"]
    key = f"{roi}/{name}"
    tiles = r1.predict(model, data["inputs"], windows, counters, key)
    write_raw(folder, tiles)
    merged, rejected, coverage = r1.merge_checked(tiles, valid.shape)
    residual, post = guarded_phase(merged, valid)
    path = folder / "M2_RESIDUAL.tif"
    transfer.write_tif(path, residual, row["grid"], valid)
    technical = transfer.check_products([path], row["grid"], valid)
    repeat_count = 0
    if roi == "ocean_core":
        repeat_key = key + "/determinism_reverse"
        repeat = r1.predict(model, data["inputs"], windows, counters, repeat_key, reverse=True)
        require(
            all(np.array_equal(a, b) for (_, a), (_, b) in zip(tiles, repeat, strict=True)),
            "P4_RAW_NONDETERMINISM",
        )
        again, again_rejected, _ = r1.merge_checked(repeat, valid.shape)
        require(
            np.array_equal(again, merged) and again_rejected == rejected, "P4_MERGE_NONDETERMINISM"
        )
        repeat_count = counters[repeat_key]
    details = {
        "phase_xy": list(phase),
        "new_forwards": counters[key],
        "determinism_repeat_forwards": repeat_count,
        "support_pixels": sum(t.input_height * t.input_width for t in windows),
        "rejected_premerge": rejected,
        "rejected_postmerge": post,
        "coverage": coverage,
        "technical": technical,
    }
    write(folder / "phase_receipt.json", details)
    return residual, details


def phase_response(data, diagnostics, quantum):
    grid = data["row"]["grid"]
    basis, _ = r1.SCIENCE.physical_geometry(grid)
    support = data["valid"].shape
    spectra = {
        name: design.decompose(
            {
                "axes": {},
                "status": frozen["status"],
                "periodicity": frozen,
            },
            support,
        )["periodicity_modes"]
        for name, field in diagnostics.items()
        for frozen in [r1.FROZEN.periodicity(data["legacy"], field, basis, quantum)]
    }
    result = {}
    for axis in ("x", "y"):
        shifted_axis = "PX" if axis == "x" else "PY"
        for period in design.PERIODS:
            name = f"{axis}/{period}"
            fit = {
                key: design.phase_coefficients(field, axis, period)
                for key, field in diagnostics.items()
            }
            phases = {k: design.phase_summary(v) if v is not None else None for k, v in fit.items()}
            source = spectra["P0"][name].get("candidate_amplitude_m")
            target = spectra["P4"][name].get("candidate_amplitude_m")
            base_fit, out_fit = phases["P0"], phases["P4"]
            fit_ratio = (
                out_fit["amplitude_m"] / base_fit["amplitude_m"]
                if base_fit and out_fit and base_fit["amplitude_m"] > 0
                else None
            )
            motion = {"classification": "UNSUPPORTED"}
            if fit["P0"] is not None and fit[shifted_axis] is not None:
                motion = design.phase_control_label(fit["P0"], fit[shifted_axis], period)
            expected = abs(math.cos(math.pi * 64 / period))
            matched = None
            if motion["classification"] == "LOCKED_TO_TILE_GRID" and fit_ratio is not None:
                matched = fit_ratio < 0.5
            result[name] = {
                "frozen_modes_by_phase": {key: spec[name] for key, spec in spectra.items()},
                "exact_fit_by_phase": phases,
                "P4_to_P0_frozen_amplitude": target / source
                if source and target is not None
                else None,
                "P4_to_P0_exact_fit_amplitude": fit_ratio,
                "ideal_grid_locked_gain": expected,
                "phase_motion_diagnostic": motion,
                "matches_sensitive_grid_locked_attenuation": matched,
            }
    return result


def evaluate_p4(data, model, folder, counters, quantum):
    old = data["c0"]
    phases = {"P0": data["phase0"]}
    phase_rows = {
        "P0": {
            "phase_xy": [0, 0],
            "new_forwards": 0,
            "determinism_repeat_forwards": 0,
            "historical_reuse": True,
            "support_pixels": sum(t.input_height * t.input_width for t, _ in data["tiles"]),
            "coverage": old["coverage"],
            "technical": old["technical"],
            "rejected_premerge": old["rejected_premerge"],
            "rejected_postmerge": old["rejected_postmerge"],
        },
    }
    for name in ("PX", "PY", "PXY"):
        target = folder / name
        target.mkdir()
        phases[name], phase_rows[name] = evaluate_phase(name, data, model, target, counters)
    applied = phase_average(phases, data["valid"])
    result, residual = evaluate_product(data, applied, folder, quantum)
    valid, base = data["valid"], data["base"]
    diagnostics = {k: transfer.compose(base, v, valid)[0] - base for k, v in phases.items()}
    diagnostics["P4"] = residual
    result["phase_modes"] = phase_response(data, diagnostics, quantum)
    result["phase_diagnostics"] = phase_rows
    result["descriptive_boundary_lines"] = {
        name: {
            "phase_on_own_lines": boundary_diagnostics(diagnostics[name], phase),
            "P4_on_phase_lines": boundary_diagnostics(residual, phase),
        }
        for name, phase in PHASES.items()
    }
    result["coverage"] = {
        "status": "PASS",
        "common_valid_pixels": int(valid.sum()),
        "excluded_valid_outer_edge_pixels": 0,
        "invalid_input_pixels": int((~valid).sum()),
        "padding": False,
    }
    result["P4_new_forwards_including_repeats"] = sum(
        phase["new_forwards"] + phase["determinism_repeat_forwards"]
        for phase in phase_rows.values()
    )
    if data["row"]["ROI"] == "ocean_core":
        require(old["determinism"]["status"] == "PASS", "C0_DETERMINISM")
        result["determinism"] = {"status": "PASS", "P0_historical": True, "reverse_phases": 3}
    return result


def evaluate_oracle(data, model, folder, counters, quantum):
    roi, shape = data["row"]["ROI"], data["valid"].shape
    require(roi in design.ORACLE_ROIS, "UNREGISTERED_ORACLE_ROI")
    if not diag.monolithic_possible(shape):
        return {
            "ROI": roi,
            "status": "NOT_ASSESSABLE",
            "shape": list(shape),
            "reason": "safe limit",
        }
    residual = diag.model_forward(model, data["inputs"], counters, f"{roi}/oracle")
    result, _ = evaluate_product(data, residual, folder, quantum)
    before = set(data["c0"]["gate_f"]["periodicity"]["failures"])
    after = set(result["gate_f"]["periodicity"]["failures"])
    return {
        **result,
        "status": "COMPLETE",
        "shape": list(shape),
        "selection_eligible": False,
        "no_internal_tiling": True,
        "retained_C0_failed_periodic_endpoints": sorted(before & after),
        "C0_failed_periodic_endpoints": len(before),
        "C0_FULL_GATE_F_STATUS": data["c0"]["gate_f"]["status"],
    }


def eligible(summary, contract):
    return (
        summary["TECHNICAL_ELIGIBILITY"]
        and summary["FULL_GATE_F_PASS_ROIS"] == contract["GATE_F_REQUIRED_PASS_ROIS"]
        and summary["BOUNDARY_FAIL_ROIS"] == summary["PERIODICITY_FAIL_ROIS"] == 0
        and all(summary[k] <= maximum for k, maximum in contract["HYDRO_GUARDRAIL"].items())
        and summary["NONFINITE_VALID_OUTPUT_COUNT"] == summary["NODATA_MISMATCH_PIXELS"] == 0
    )


def summarize(candidate, rows, contract):
    require({r["ROI"] for r in rows} == set(r0.ROI_NAMES) and len(rows) == 9, "INCOMPLETE_ROIS")
    boundary = Counter(r["BOUNDARY_GATE_STATUS"] for r in rows)
    periodic = Counter(r["PERIODICITY_GATE_STATUS"] for r in rows)
    failures = [mode for r in rows for mode in r["gate_f"]["periodicity"]["failures"]]
    pairs = {r["ROI"]: r["gate_f"]["matched_scores"] for r in rows}
    max_seam, mean_increase = r0.seam_rank(pairs) if all(pairs.values()) else (None, None)
    hydro = [r["hydro"] for r in rows]
    numbers = dict(
        zip(
            r0.HYDRO,
            (
                sum(h["new_pits"] for h in hydro),
                sum(h["downloss"] for h in hydro),
                sum(h["INTERIOR"]["new_pits"] for h in hydro),
                sum(h["INTERIOR"]["downloss"] for h in hydro),
            ),
            strict=True,
        )
    )
    technical_counts = {
        k: sum(r["technical"][k] for r in rows)
        for k in ("NONFINITE_VALID_OUTPUT_COUNT", "NODATA_MISMATCH_PIXELS")
    }
    deterministic = all(
        r["determinism"]["status"] == "PASS" for r in rows if r["ROI"] == "ocean_core"
    )
    coverage_ok = all(r["coverage"]["status"] == "PASS" for r in rows)
    inputs_ok = all(r["input_identity"] == "PASS" for r in rows)
    technical = (
        deterministic and coverage_ok and inputs_ok and all(r["support_preserved"] for r in rows)
    )
    full = {r["ROI"]: r["FULL_GATE_F_STATUS"] for r in rows}
    summary = {
        **numbers,
        **technical_counts,
        "BOUNDARY_PASS_ROIS": boundary["PASS"],
        "BOUNDARY_FAIL_ROIS": boundary["FAIL"],
        "BOUNDARY_NOT_ASSESSABLE_ROIS": boundary["NOT_ASSESSABLE"],
        "PERIODICITY_PASS_ROIS": periodic["PASS"],
        "PERIODICITY_FAIL_ROIS": periodic["FAIL"],
        "PERIODICITY_NOT_ASSESSABLE_ROIS": periodic["NOT_ASSESSABLE"],
        "PERIODICITY_FAILED_ENDPOINT_COUNT": len(failures),
        "PERIODICITY_UNSUPPORTED_ENDPOINT_COUNT": sum(
            m["status"] == "NOT_ASSESSABLE" for r in rows for m in r["periodicity_modes"].values()
        ),
        "periodicity_failures_by_period": {
            str(p): sum(f.endswith(f"/{p}") for f in failures) for p in design.PERIODS
        },
        "FULL_GATE_F_PASS_ROIS": sum(s == "PASS" for s in full.values()),
        "full_gate_f_by_roi": full,
        "GATE_E_PASS_ROIS": sum(h["Gate_E"] == "PASS" for h in hydro),
        "HYDRO_GUARDRAIL_ALL_FOUR_PASS": all(numbers[k] <= v for k, v in r0.HYDRO.items()),
        "TECHNICAL_ELIGIBILITY": technical and not any(technical_counts.values()),
        "OUTPUT_GRID_STATUS": "PASS",
        "COVERAGE_STATUS": "PASS" if coverage_ok else "FAIL",
        "DETERMINISM_STATUS": "PASS" if deterministic else "FAIL",
        "MODEL_AUTHENTICATION_STATUS": "PASS",
        "INPUT_IDENTITY_STATUS": "PASS" if inputs_ok else "FAIL",
        "equal_ROI_macro_boundary_seam_metric": max_seam,
        "equal_ROI_macro_total_Gate_F_seam_metric": mean_increase,
        "relative_network_inference_cost": candidate["network_cost_vs_C0"],
        "conceptual_departure_rank": candidate["conceptual_departure_rank"],
        "periodicity_failure_endpoint_count": len(failures),
        "total_new_pits_plus_downloss": sum(list(numbers.values())[:2]),
        "interior_new_pits_plus_downloss": sum(list(numbers.values())[2:]),
        "NEW_MODEL_FORWARDS": sum(r.get("P4_new_forwards_including_repeats", 0) for r in rows),
    }
    summary["CANDIDATE_ELIGIBLE"] = eligible(summary, contract)
    return summary


def select(summaries, contract):
    pool = [name for name in contract["ACTIVE_CANDIDATES"] if eligible(summaries[name], contract)]
    ranks = {name: [summaries[name][k] for k in contract["SELECTION_RULE"]] for name in pool}
    require(
        all(all(x is not None and math.isfinite(x) for x in rank) for rank in ranks.values()),
        "ELIGIBLE_RANK_MISSING",
    )
    ordered = sorted(pool, key=ranks.__getitem__)
    if len(ordered) > 1:
        require(ranks[ordered[0]] != ranks[ordered[1]], "FROZEN_TIE_NOT_RESOLVED")
    return {
        "ELIGIBLE_CANDIDATES": ordered,
        "R2_REMEDIATION_DECISION": "SELECTED" if ordered else "NO_ACCEPTABLE_CANDIDATE",
        "SELECTED_CANDIDATE": ordered[0] if ordered else None,
        "lexicographic_ranks": ranks,
    }


def interpretation(summaries, rows, oracles, quantum):
    c0 = summaries[C0]
    shifts = {
        name: {
            "boundary_fail_ROI_delta": s["BOUNDARY_FAIL_ROIS"] - c0["BOUNDARY_FAIL_ROIS"],
            "macro_boundary_delta_m_per_px": s["equal_ROI_macro_boundary_seam_metric"]
            - c0["equal_ROI_macro_boundary_seam_metric"],
            "periodic_fail_endpoint_delta": s["PERIODICITY_FAILED_ENDPOINT_COUNT"]
            - c0["PERIODICITY_FAILED_ENDPOINT_COUNT"],
        }
        for name, s in summaries.items()
        if name in (CENTER, LINEAR, COSINE)
    }
    center = shifts[CENTER]
    center_support = (
        center["boundary_fail_ROI_delta"] < 0
        or center["macro_boundary_delta_m_per_px"] < -2 * quantum
    )
    material = [
        name
        for name, v in shifts.items()
        if v["boundary_fail_ROI_delta"]
        or v["periodic_fail_endpoint_delta"]
        or abs(v["macro_boundary_delta_m_per_px"]) > 2 * quantum
    ]
    matches, locked, stationary = [], [], []
    for row in rows[P4]:
        for mode, record in row["phase_modes"].items():
            motion = record["phase_motion_diagnostic"]["classification"]
            if motion == "LOCKED_TO_TILE_GRID":
                locked.append([row["ROI"], mode])
            if motion == "NOT_LOCKED_TO_TILE_GRID":
                stationary.append([row["ROI"], mode])
            if record["matches_sensitive_grid_locked_attenuation"]:
                matches.append([row["ROI"], mode])
    assessable = [r for r in oracles if r["status"] == "COMPLETE"]
    clean = len(assessable) == 2 and all(r["FULL_GATE_F_STATUS"] == "PASS" for r in assessable)
    persistent = [
        r["ROI"]
        for r in assessable
        if r["FULL_GATE_F_STATUS"] == "FAIL"
        and r["C0_failed_periodic_endpoints"] > 0
        and 2 * len(r["retained_C0_failed_periodic_endpoints"]) >= r["C0_failed_periodic_endpoints"]
    ]
    return {
        "OVERLAP_BLEND_CONTRIBUTION": "SUPPORTED" if center_support else "WEAK",
        "MERGE_WEIGHT_SHAPE_CAUSAL": "SUPPORTED"
        if any(n in material for n in (LINEAR, COSINE))
        else "NOT_SUPPORTED",
        "H6_MERGE_OPERATOR_CAUSAL": "SUPPORTED" if material else "NOT_SUPPORTED",
        "H7_GRID_LOCKED_PERIODICITY": (
            "SUPPORTED"
            if matches and clean
            else "PARTIALLY_SUPPORTED"
            if matches or locked or clean
            else "UNRESOLVED"
        ),
        "H8_INTRINSIC_MODEL_PERIODICITY": (
            "SUPPORTED"
            if len(persistent) == 2
            else "PARTIALLY_SUPPORTED"
            if persistent
            else "NOT_SUPPORTED"
            if clean
            else "UNRESOLVED"
        ),
        "MODEL_INTRINSIC_FAILURE_EVIDENCE": "STRONG" if len(persistent) == 2 else "INCONCLUSIVE",
        "causal_evidence": {
            "merge_deltas": shifts,
            "material_merge_candidates": material,
            "locked_mode_matches": locked,
            "stationary_mode_matches": stationary,
            "sensitive_modes_with_P4_attenuation": matches,
            "oracle_clean": clean,
            "oracle_persistent_ROIs": persistent,
        },
    }


def next_stage(outcome, evidence, summaries):
    selected = outcome["SELECTED_CANDIDATE"]
    if selected:
        summary = summaries[selected]
        remains = bool(summary["interior_new_pits_plus_downloss"])
        if not remains and summary["GATE_E_PASS_ROIS"] == 9:
            return False, "S02_I16A_REMEDIATED_TRANSFER_CONFIRMATION_DESIGN"
        return remains, "S02_I16A_RESIDUAL_GEOMORPHOLOGY_REMEDIATION_DESIGN"
    if evidence["causal_evidence"]["oracle_clean"]:
        return True, "S02_I16A_INFERENCE_REMEDIATION_REDESIGN"
    if evidence["MODEL_INTRINSIC_FAILURE_EVIDENCE"] == "STRONG":
        return True, "S02_I16A_M3_RETRAINING_DESIGN"
    return True, "S02_I16A_ADDITIONAL_MODEL_VS_INFERENCE_DIAGNOSTICS"


def mean_or_none(values):
    usable = [v for v in values if v is not None]
    return fmean(usable) if usable else None


def display(value):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def table(headers, rows):
    return design.markdown_table(headers, [tuple(map(display, row)) for row in rows])


def make_report(result, summaries, rows, oracle, execution):
    prefix = "../outputs/diagnostics/" + OUT.parent.name + f"/{OUT.name}/"
    summary = table(
        [
            "Candidato",
            "Elegível",
            "Borda PASS",
            "PSD PASS",
            "F PASS",
            "PSD FAIL endpoints",
            "Costura macro (m/px)",
            "F seam macro / aumento vs LEGACY (m/px)",
            "Pits",
            "Perdas",
            "Pits int.",
            "Perdas int.",
            "E PASS",
            "Não finitos",
            "NoData",
            "Custo",
        ],
        [
            (
                n,
                *(
                    s[k]
                    for k in (
                        "CANDIDATE_ELIGIBLE",
                        "BOUNDARY_PASS_ROIS",
                        "PERIODICITY_PASS_ROIS",
                        "FULL_GATE_F_PASS_ROIS",
                        "PERIODICITY_FAILED_ENDPOINT_COUNT",
                        "equal_ROI_macro_boundary_seam_metric",
                        "equal_ROI_macro_total_Gate_F_seam_metric",
                        *r0.HYDRO,
                        "GATE_E_PASS_ROIS",
                        "NONFINITE_VALID_OUTPUT_COUNT",
                        "NODATA_MISMATCH_PIXELS",
                        "relative_network_inference_cost",
                    )
                ),
            )
            for n, s in summaries.items()
        ],
    )
    p4 = rows[P4]

    def attenuation(group, period):
        return mean_or_none(
            [
                m["P4_to_P0_frozen_amplitude"]
                for r in group
                for name, m in r["phase_modes"].items()
                if name.endswith(f"/{period}")
            ]
        )

    def phase_seam(row, phase):
        return row["descriptive_boundary_lines"][phase]["phase_on_own_lines"][
            "max_supported_grouped_seam"
        ]

    def oracle_amplitude(row, period):
        return mean_or_none(
            [
                m.get("candidate_amplitude_m")
                for key, m in row.get("periodicity_modes", {}).items()
                if key.endswith(f"/{period}")
            ]
        )

    periods = design.PERIODS
    frequency = table(
        ["Produto", "16", "32", "128", "160", "Unidade"],
        [
            *(
                (
                    n,
                    *(s["periodicity_failures_by_period"][str(p)] for p in periods),
                    "endpoints FAIL",
                )
                for n, s in summaries.items()
            ),
            ("P4 / P0", *(attenuation(p4, p) for p in periods), "razão média PSD"),
            *(
                (r["ROI"], *(oracle_amplitude(r, p) for p in periods), "amplitude média (m)")
                for r in oracle
            ),
        ],
    )
    p4_table = table(
        [
            "ROI",
            "P0",
            "PX",
            "PY",
            "PXY",
            "P4 C0 fixo",
            "16 razão",
            "32 razão",
            "128 razão",
            "160 razão",
            "Gate F",
        ],
        [
            (
                r["ROI"],
                *(phase_seam(r, p) for p in PHASES),
                r["gate_f"]["max_supported"],
                *(attenuation([r], p) for p in periods),
                r["FULL_GATE_F_STATUS"],
            )
            for r in p4
        ],
    )
    oracle_table = table(
        [
            "ROI",
            "F C0",
            "F mono",
            "16 m",
            "32 m",
            "128 m",
            "160 m",
            "Pits",
            "Perdas",
            "Endpoints C0 persistentes",
            "Interpretação",
        ],
        [
            (
                r["ROI"],
                r.get("C0_FULL_GATE_F_STATUS"),
                r.get("FULL_GATE_F_STATUS", r["status"]),
                *(oracle_amplitude(r, p) for p in periods),
                r.get("hydro", {}).get("new_pits"),
                r.get("hydro", {}).get("downloss"),
                len(r.get("retained_C0_failed_periodic_endpoints", [])),
                "Persistência no oráculo"
                if r["ROI"] in result["causal_evidence"]["oracle_persistent_ROIs"]
                else "Evidência limitada",
            )
            for r in oracle
        ],
    )
    detail = table(
        ["Candidato", "ROI", "Borda", "PSD", "F", "Costura (m/px)", "Modos FAIL", "Gate E"],
        [
            (
                n,
                r["ROI"],
                r["BOUNDARY_GATE_STATUS"],
                r["PERIODICITY_GATE_STATUS"],
                r["FULL_GATE_F_STATUS"],
                r["gate_f"]["max_supported"],
                ", ".join(r["gate_f"]["periodicity"]["failures"]) or "—",
                r["hydro"]["Gate_E"],
            )
            for n, group in rows.items()
            for r in group
        ],
    )
    forward_table = table(
        ["ROI", "P0", "PX", "PY", "PXY", "Repetições", "Total P4"],
        [
            (
                r["ROI"],
                *(r["phase_diagnostics"][p]["new_forwards"] for p in PHASES),
                sum(p["determinism_repeat_forwards"] for p in r["phase_diagnostics"].values()),
                r["P4_new_forwards_including_repeats"],
            )
            for r in p4
        ],
    )
    causal = result["causal_evidence"]
    merges = {c["id"]: c["merge"] for c in execution["candidates"]}
    merge_table = table(
        [
            "Candidato",
            "Tiles C0 idênticos",
            "Operador",
            "Costura macro",
            "PSD endpoints FAIL",
            "Hidro guardrail",
            "Efeito material",
        ],
        [
            (
                n,
                True,
                merges[n],
                summaries[n]["equal_ROI_macro_boundary_seam_metric"],
                summaries[n]["PERIODICITY_FAILED_ENDPOINT_COUNT"],
                summaries[n]["HYDRO_GUARDRAIL_ALL_FOUR_PASS"],
                n in causal["material_merge_candidates"],
            )
            for n in (C0, CENTER, LINEAR, COSINE)
        ],
    )
    hypotheses = table(
        ["Hipótese", "Evidência a favor", "Evidência contra ou limite", "Status"],
        [
            (
                "H6 merge",
                ", ".join(causal["material_merge_candidates"]) or "Nenhuma variante material",
                "O efeito em métricas é distinto da elegibilidade",
                result["H6_MERGE_OPERATOR_CAUSAL"],
            ),
            (
                "H7 grid-lock",
                f"{len(causal['locked_mode_matches'])} modos acompanharam a fase, "
                f"{len(causal['sensitive_modes_with_P4_attenuation'])} também atenuaram em P4",
                "16/32 são invariantes ao deslocamento ideal de 64 px; há bins compartilhados",
                result["H7_GRID_LOCKED_PERIODICITY"],
            ),
            (
                "H8 periodicidade intrínseca",
                ", ".join(causal["oracle_persistent_ROIs"]) or "—",
                "Dois oráculos com entradas fixas. A geografia também pode contribuir.",
                result["H8_INTRINSIC_MODEL_PERIODICITY"],
            ),
        ],
    )
    return f"""# S02-I16A-R2-R1 — Avaliação de merge e fase da grade

## 1. Objetivo

Avaliar merge e origem da grade com o mesmo M2 e as mesmas entradas.

## 2. Baseline

HEAD e origin local autenticados em `{HEAD}`. R1 PASS, `NO_ACCEPTABLE_CANDIDATE`,
SHA-256 `{design.R1_SHA}`. Todos os tratamentos históricos reduziram o p95 bruto
e aumentaram a costura nas linhas C0. H2 contexto SUPPORTED, geometria isolada NOT_SUPPORTED.

## 3. Contrato R2

SHA-256 `{R2_SHA}`. O R0 anterior mantém SHA-256 `{design.R0_SHA}`.
A soma dos pesos efetivos do cosseno atual é unitária. Defeito de implementação NOT_SUPPORTED.

## 4. Recibo de execução

Tentativa exclusiva {execution["R2_R1_EXECUTION_ATTEMPT"]} emitida em
{execution["issued_utc"]} antes do primeiro forward.
[Recibo e locks]({prefix}execution_receipt.json)

## 5. M2

Checkpoint `{design.M2_SHA}`, epoch 49, global step 3724, experimental proxy.
CPU determinística, `eval()`, `no_grad()`. Estado antes e depois idêntico.

## 6. ROIs

As nove ROIs I16A permanecem `DEVELOPMENT_DIAGNOSTIC_ONLY`. O oráculo tem duas ROIs.

## 7. Gate F decomposto

Comparações congeladas com LEGACY em linhas C0 e linhas históricas extras, com
primeiras diferenças, derivada, contraste e suporte. PSD em 16/32/128/160 px por eixo.
Endpoints sem suporte continuam explícitos. A aprovação exige o Gate F completo.

## 8. C0

Foram reutilizados tiles, residual, Gate F/E e diagnóstico estrutural. Reconstrução
de C0 e P0 conferiu com os produtos selados. F 0/9, borda FAIL 9/9, PSD FAIL 7/9.

## 9. CENTER_VALID

Cores contíguos aceitos uma vez, com `16:144` no tile completo e recorte externo por
offset. Zero forwards novos. Na tentativa 2, os rasters de run01 são reutilizados
e o suporte Gate F é conferido por eixo, tipo de comparação e coordenadas.
A cobertura externa por ROI está nos JSONs.

## 10. LINEAR_POU

Pares lineares complementares autenticados pelo hash dos bytes binário64.
Mesmos tiles, com normalização após a rejeição congelada. Zero forwards novos.

## 11. EXACT_COSINE_POU

Cosseno complementar congelado em 32 amostras e diferente do cosseno atual.
Mesmos tiles e zero forwards novos.

## 12. P4

P0 reutilizado. PX, PY e PXY preservaram a geometria e mudaram somente a origem da grade.
Média aritmética na interseção das quatro máscaras, igual à C0.
Nenhum pixel externo válido excluído.
Custo nominal 4×, antes de overhead, usado apenas no desempate.

{forward_table}

## 13. Oráculo monolítico

{oracle_table}

## 14. Resultados de borda e Gate F

{summary}

{detail}

## 15. Periodicidade

{frequency}

A tabela mostra amplitudes/razões médias entre eixos suportados.
Cada endpoint, eixo, fase e amplitude está nos diagnósticos por ROI.

## 16. Comparação causal de merge

{merge_table}

Cada ROI registra o mesmo hash do arquivo de tiles C0 nas três variantes,
a diferença pixel a pixel contra o residual C0 e os endpoints antes da seleção.

## 17. Resposta de frequência P4

{p4_table}

P0/PX/PY/PXY exibem o máximo agrupado nas suas linhas. P4 exibe o máximo
congelado de C0. As linhas deslocadas são apenas diagnósticas. O modelo
ideal de translação mantém 16/32 px, cancela 128 px e retém cerca de 31% em 160 px.
As razões PSD também refletem a resolução dos bins, inclusive quando 128 e 160 compartilham um bin.

## 18. Interpretação do oráculo

Persistência forte foi definida como FAIL em ambas as ROIs com retenção de pelo
menos metade dos endpoints periódicos reprovados em C0. ROIs persistentes
observadas: {", ".join(causal["oracle_persistent_ROIs"]) or "nenhuma"}.

## 19. Guardrails hidrológicos

Limites inclusivos 757/757/148/148. Cada ROI conferiu o hash da máscara interior C0.
O guardrail é secundário; os JSONs incluem contagens próximas à costura e Gate E.

## 20. Estrutura

Slope, roughness, curvature e local relief 3×3 foram comparados a B0 pelos operadores
congelados, com uso descritivo.

## 21. Residuais

Os JSONs por ROI registram média, média absoluta, desvio-padrão, percentis,
mínimo, máximo e frações acima de 0,25/0,5/1/2/5/10/50 m.

## 22. Elegibilidade técnica

Cobertura, grid, NoData, finitude, entrada e suporte congelado foram conferidos.
Ocean_core repetiu os três forwards de fase em ordem inversa e os merges
foram acumulados na ordem canônica. Os replays de merge também conferiram.

## 23. Elegibilidade científica

Exige aprovação técnica, Gate F completo 9/9 e quatro guardrails.
Oráculo fora da seleção.

## 24. Seleção lexicográfica

Usa as sete chaves exatas do contrato. Sem combinação ponderada.
Seleção: {result["SELECTED_CANDIDATE"] or "nenhuma"}.

## 25. Matriz de hipóteses

{hypotheses}

## 26. I15 e referência

I15 fechado, referência PEC cega, zero downloads, leituras de alvo e passos de otimizador.

## 27. Produção

Checkpoint de produção, API, tiler, merge e configuração preservados.
I16B e I16C bloqueados.

## 28. Validação

[Validação pré-execução]({prefix}pre_execution_validation.json) e
[manifesto selado]({prefix}result_manifest.json). `--verify` confere
hash, tamanho e mtime por leitura.

## 29. Limites

Os resultados medem remediação na suite de desenvolvimento. O oráculo não
estabelece generalização nem atribuição exclusiva à rede.

## 30. Decisão

`{result["R2_R1_STATUS"]}` · `{result["R2_REMEDIATION_DECISION"]}`.
Forwards novos totais {result["NEW_MODEL_FORWARDS"]}. SHA-256 do resultado
`{result[RESULT_SHA_KEY]}`. [Decisão JSON]({prefix}decision.json)

## 31. Próxima etapa

`{result["NEXT_STAGE"]}`.
"""


def finalize(contract, summaries, rows, oracle, execution, counters):
    outcome = select(summaries, contract)
    evidence = interpretation(summaries, rows, oracle, contract["GATE_F"]["quantum_m"])
    remains, stage = next_stage(outcome, evidence, summaries)
    result = {
        "R2_R1_STATUS": "PASS",
        "BASELINE_HEAD": HEAD,
        "R2_CONTRACT_SHA256": R2_SHA,
        "R1_RESULT_SHA256": design.R1_SHA,
        "M2_CHECKPOINT_SHA256": design.M2_SHA,
        "R2_EXECUTION_ATTEMPT": execution["R2_R1_EXECUTION_ATTEMPT"],
        "ROI_COUNT": 9,
        "ACTIVE_CANDIDATES": list(NAMES),
        "ORACLE_STATUS": {r["ROI"]: r["status"] for r in oracle},
        "CANDIDATE_RESULTS": {n: receipt(OUT / n / "summary.json") for n in NAMES},
        **outcome,
        **evidence,
        "BOUNDARY_RESULTS": {
            n: {r["ROI"]: r["BOUNDARY_GATE_STATUS"] for r in group} for n, group in rows.items()
        },
        "PERIODICITY_RESULTS": {
            n: {
                "by_roi": {r["ROI"]: r["PERIODICITY_GATE_STATUS"] for r in rows[n]},
                "failed_endpoints": s["PERIODICITY_FAILED_ENDPOINT_COUNT"],
                "unsupported_endpoints": s["PERIODICITY_UNSUPPORTED_ENDPOINT_COUNT"],
            }
            for n, s in summaries.items()
        },
        "HYDRO_RESULTS": {n: {k: s[k] for k in r0.HYDRO} for n, s in summaries.items()},
        "INTRINSIC_RESIDUAL_GEOMORPHOLOGY_REMAINS": remains,
        "NEXT_STAGE": stage,
        "NEW_MODEL_FORWARDS": sum(counters.values()),
        "forward_counts": counters,
        **ISOLATION,
    }
    package = OUT / "result_manifest.json"
    artifacts = [
        receipt(path)
        for root in (OUT, STORAGE)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    ]
    write(package, {"decision": result, "artifacts": artifacts})
    result = {**result, RESULT_SHA_KEY: sha(package)}
    with REPORT.open("xb") as stream:
        stream.write(make_report(result, summaries, rows, oracle, execution).encode("utf-8"))
    write(OUT / "decision.json", result)
    write(
        OUT / "final_seal.json",
        {
            "files": [
                receipt(p)
                for p in (
                    package,
                    REPORT,
                    OUT / "decision.json",
                )
            ]
        },
    )
    return result


def execute(validation_path):
    require(ATTEMPT == 2, "RUN01_PRESERVED_USE_AUTHORIZED_ATTEMPT_2")
    require(
        not OUT.exists() and not STORAGE.exists() and not REPORT.exists(),
        "REFUSE_EXISTING_EXCLUSIVE_RUN",
    )
    validation = read(validation_path)
    require(
        validation["status"] == "PASS"
        and validation["code_sha256"] == sha(Path(__file__))
        and validation["tests_sha256"] == sha(TESTS),
        "PRE_EXECUTION_VALIDATION_REQUIRED",
    )
    contract, sources, audit = authenticate()
    previous = retry_source()
    data = preflight(contract)
    quantum = contract["GATE_F"]["quantum_m"]
    center_rows = {roi: reuse_center(d, quantum) for roi, d in data.items()}
    c0_rows = [d["c0_result"] for d in data.values()]
    c0 = summarize(contract["candidates"][0], c0_rows, contract)
    require(
        c0["FULL_GATE_F_PASS_ROIS"] == 0
        and c0["BOUNDARY_FAIL_ROIS"] == 9
        and c0["PERIODICITY_FAIL_ROIS"] == 7
        and c0["GATE_E_PASS_ROIS"] == 1
        and c0["TECHNICAL_ELIGIBILITY"]
        and all(c0[k] == v for k, v in r0.HYDRO.items()),
        "C0_SCIENTIFIC_BASELINE_DRIFT",
    )
    execution = {
        "R2_R1_EXECUTION_ATTEMPT": ATTEMPT,
        "RUN01_FAILURE_SEAL": previous,
        "RUN01_REAL_MODEL_FORWARDS": 0,
        "RUN01_CENTER_REUSED_ROIS": list(center_rows),
        "issued_utc": datetime.now(UTC).isoformat(),
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN_TRACKING_HEAD": HEAD,
        "R2_CONTRACT_SHA256": R2_SHA,
        "R1_RESULT_SHA256": design.R1_SHA,
        "M2_CHECKPOINT_SHA256": design.M2_SHA,
        "checkpoint_audit": audit,
        "candidates": contract["candidates"],
        "ROI_NAMES": contract["ROI_NAMES"],
        "ROI_SUITE_ROLE": contract["ROI_SUITE_ROLE"],
        "ROI_manifest": next(a for a in sources if Path(a["path"]).name == "roi_manifest.json"),
        "inputs": contract["input_lock"],
        "GATE_F": contract["GATE_F"],
        "HYDRO_GUARDRAIL": contract["HYDRO_GUARDRAIL"],
        "hydro_domain": contract["hydro_domain"],
        "SELECTION_RULE": contract["SELECTION_RULE"],
        "P4_PHASES": contract["P4_PHASES"],
        "MONOLITHIC_ORACLE_ROIS": contract["MONOLITHIC_ORACLE_ROIS"],
        "reference_lock": contract["reference_lock"],
        "production_isolation": contract["production_isolation"],
        "interpretation_rules": INTERPRETATION,
        "sources": sources,
        "script": receipt(Path(__file__)),
        "tests": receipt(TESTS),
        **ISOLATION,
    }
    counters = {}
    current, roi = "EXCLUSIVE_RUN_CREATION", None
    # Create external storage first so a denied write cannot accidentally start a run.
    STORAGE.mkdir(parents=True, exist_ok=False)
    OUT.mkdir(parents=True, exist_ok=False)
    try:
        current = "EXECUTION_RECEIPT"
        write(OUT / "pre_execution_validation.json", validation)
        execution_path = OUT / "execution_receipt.json"
        write(execution_path, execution)
        execution_identity = receipt(execution_path)
        rows, summaries = {C0: c0_rows}, {C0: c0}
        baseline = OUT / C0
        baseline.mkdir()
        for r in c0_rows:
            write(baseline / f"{r['ROI']}.json", r)
        write(baseline / "summary.json", c0)
        model = state = None
        for candidate in contract["candidates"][1:]:
            current = candidate["id"]
            if current == P4:
                model = r1.load_m2(audit)
                state = r1.state_fingerprint(model)
                write(OUT / "model_state_before.json", state)
                check(execution_identity)
            (OUT / current).mkdir()
            rows[current] = []
            for roi, d in data.items():
                print(f"{current} {roi}", flush=True)
                if current == CENTER:
                    row = center_rows[roi]
                else:
                    folder = STORAGE / current / roi
                    folder.mkdir(parents=True)
                    row = (
                        evaluate_p4(d, model, folder, counters, quantum)
                        if current == P4
                        else evaluate_merge(candidate, d, folder, quantum)
                    )
                rows[current].append(row)
                write(OUT / current / f"{roi}.json", row)
            summaries[current] = summarize(candidate, rows[current], contract)
            write(OUT / current / "summary.json", summaries[current])
        current = ORACLE
        (OUT / ORACLE).mkdir()
        oracles = []
        for roi in contract["MONOLITHIC_ORACLE_ROIS"]:
            folder = STORAGE / ORACLE / roi
            folder.mkdir(parents=True)
            print(f"{current} {roi}", flush=True)
            result = evaluate_oracle(data[roi], model, folder, counters, quantum)
            write(OUT / ORACLE / f"{roi}.json", result)
            oracles.append(result)
        current, roi = "FINAL_AUTHENTICATION", None
        require(state == r1.state_fingerprint(model), "M2_STATE_MUTATION")
        write(OUT / "model_state_after.json", state)
        require(
            summaries[P4]["NEW_MODEL_FORWARDS"]
            == sum(n for k, n in counters.items() if not k.endswith("/oracle")),
            "FORWARD_ACCOUNTING_DRIFT",
        )
        check(execution_identity)
        for item in [*sources, execution["script"], execution["tests"]]:
            check(item)
        require(retry_source() == previous, "RUN01_PRESERVATION_DRIFT")
        authenticate_head()
        result = finalize(contract, summaries, rows, oracles, execution, counters)
    except (Exception, KeyboardInterrupt) as exc:
        failure = {
            "R2_R1_STATUS": "TECHNICAL_FAILURE",
            "R2_EXECUTION_ATTEMPT": ATTEMPT,
            "BASELINE_HEAD": HEAD,
            "R2_CONTRACT_SHA256": R2_SHA,
            "stage": current,
            "ROI": roi,
            "NEW_MODEL_FORWARDS": sum(counters.values()),
            "forward_counts": counters,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "RETRY_REQUIRES_EXPLICIT_AUTHORIZATION": True,
            **ISOLATION,
        }
        write(OUT / "technical_failure.json", failure)
        if not (OUT / "decision.json").exists():
            write(OUT / "decision.json", failure)
        raise
    return result


def verification_summary(count, historical_count, **details):
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "MODEL_FORWARDS": 0,
        "DOWNLOADS": 0,
        "REFERENCE_READS": 0,
        "I15_READS": 0,
        "SCIENTIFIC_RECOMPUTATIONS": 0,
        "SEALED_FILE_COUNT": count,
        "AUTHENTICATED_HISTORICAL_FILE_COUNT": historical_count,
        "HASH_SIZE_MTIME_PRESERVATION": "PASS",
        **details,
    }


def verify_failure(historical, failure):
    seal_path = OUT / "failure_seal.json"
    seal = read(seal_path)
    require(seal["status"] == "TECHNICAL_FAILURE", "FAILURE_SEAL_STATUS")
    require(
        failure["RETRY_REQUIRES_EXPLICIT_AUTHORIZATION"]
        and failure == read(OUT / "technical_failure.json"),
        "TECHNICAL_FAILURE_DECISION_DRIFT",
    )
    actual = {p.resolve() for root in (OUT, STORAGE) for p in root.rglob("*") if p.is_file()}
    actual.discard(seal_path.resolve())
    actual.add(REPORT.resolve())
    require(
        {Path(a["path"]).resolve() for a in seal["files"]} == actual
        and len(seal["files"]) == len(actual),
        "FAILURE_INVENTORY_DRIFT",
    )
    for item in seal["files"]:
        check(item)
    execution = read(OUT / "execution_receipt.json")
    require(execution["sources"] == historical, "HISTORICAL_SOURCE_RECEIPT_DRIFT")
    require(execution["R2_CONTRACT_SHA256"] == R2_SHA, "FAILED_EXECUTION_CONTRACT_DRIFT")
    for key in ("script", "tests"):
        original = execution[key]
        archived = OUT / "attempt_source" / Path(original["path"]).name
        check({**original, "path": str(archived.resolve())})
    return verification_summary(
        len(actual),
        len(historical),
        VERIFIED_RUN_STATUS="TECHNICAL_FAILURE",
        ATTEMPT_NEW_MODEL_FORWARDS=failure["NEW_MODEL_FORWARDS"],
        FAILURE_SEAL_SHA256=sha(seal_path),
    )


def verify():
    contract, historical, _ = authenticate()
    result = read(OUT / "decision.json")
    if result["R2_R1_STATUS"] == "TECHNICAL_FAILURE":
        return verify_failure(historical, result)
    seal = read(OUT / "final_seal.json")
    package = OUT / "result_manifest.json"
    final_paths = {p.resolve() for p in (package, REPORT, OUT / "decision.json")}
    require(
        {Path(a["path"]).resolve() for a in seal["files"]} == final_paths, "FINAL_SEAL_INVENTORY"
    )
    for item in seal["files"]:
        check(item)
    manifest = read(package)
    digest = sha(package)
    require(result == {**manifest["decision"], RESULT_SHA_KEY: digest}, "DECISION_DRIFT")
    require(
        result["R2_R1_STATUS"] == "PASS" and digest in REPORT.read_text(encoding="utf-8"),
        "RUN_NOT_SEALED",
    )
    expected = {Path(a["path"]).resolve() for a in manifest["artifacts"]}
    actual = {
        path.resolve() for root in (OUT, STORAGE) for path in root.rglob("*") if path.is_file()
    } - {p.resolve() for p in (package, OUT / "decision.json", OUT / "final_seal.json")}
    require(
        expected == actual and len(expected) == len(manifest["artifacts"]), "RUN_INVENTORY_DRIFT"
    )
    for item in manifest["artifacts"]:
        check(item)
    execution = read(OUT / "execution_receipt.json")
    require(execution["sources"] == historical, "HISTORICAL_SOURCE_RECEIPT_DRIFT")
    require(
        execution["R2_CONTRACT_SHA256"] == R2_SHA
        and execution["candidates"] == contract["candidates"],
        "EXECUTION_RECEIPT_DRIFT",
    )
    for key in ("script", "tests"):
        check(execution[key])
    if execution.get("R2_R1_EXECUTION_ATTEMPT") == 2:
        require(execution["RUN01_FAILURE_SEAL"] == retry_source(), "RUN01_PRESERVATION_DRIFT")
    return verification_summary(
        len(expected) + len(final_paths), len(historical), **{RESULT_SHA_KEY: digest}
    )


def configure_attempt(attempt):
    global ATTEMPT, OUT, STORAGE, REPORT
    ATTEMPT = attempt
    OUT = RUN01_OUT.with_name(f"run{attempt:02d}")
    STORAGE = RUN01_STORAGE.with_name(OUT.name)
    REPORT = RUN01_REPORT if attempt == 1 else RUN01_REPORT.with_stem(RUN01_REPORT.stem + "_RUN02")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--execute", type=Path, metavar="VALIDATION_RECEIPT")
    action.add_argument("--verify", action="store_true")
    parser.add_argument("--attempt", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    configure_attempt(args.attempt)
    result = verify() if args.verify else execute(args.execute)
    print(r0.encode(result).decode().strip())


if __name__ == "__main__":
    main()
