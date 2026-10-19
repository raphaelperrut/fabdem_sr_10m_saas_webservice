#!/usr/bin/env python3
"""S02-I07: captured RGB/NIR float32 x10000, real forward, frozen downstream.

Two explicit phases permit analytical repair without repeating any forward.
Every result is exclusive-created. No training, gain or production writes.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.dont_write_bytecode = True
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.warp import reproject  # noqa: E402

import ablate_sr_residual_composition as i06  # noqa: E402
from dtm_sr.application.model_contracts import (  # noqa: E402
    EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER as ORDER,
)
from dtm_sr.application.processing import tiling  # noqa: E402
from dtm_sr.application.processing.residual_acceptance import (  # noqa: E402
    DEFAULT_MAX_ABS_RESIDUAL_M as LIMIT,
)

a, i04, i05 = i06.a, i06.i04, i06.i05
ROOT = a.ROOT
EXPECTED = "4e4c608e8dcf0492c29b8ceb63080713eaeb0d83"
I06 = ROOT / "outputs/diagnostics/S02-I06-residual-composition"
OUTPUT = ROOT / "outputs/diagnostics/S02-I07-spectral-domain"
SPECTRAL = (1, 2, 3, 4)
FIXED = (0, 5, 6)
FEATURES = (
    "elevation",
    "slope",
    "roughness",
    "curvature",
    "tpi_local",
    "tpi_intermediate",
    "local_relief_3x3",
    "gradient",
)


def contract():
    """Freeze all decision rules before executing either representation."""
    return {
        "hypothesis": "HYPOTHESIS_S02_I07",
        "S0": "CURRENT_SCALED_REFLECTANCE: authenticated captured float32 tensor",
        "S1": "DN_LIKE_SCALE_COUNTERFACTUAL: float32 multiplication on indices1:5 only",
        "factor": 10000,
        "changed_channels": list(ORDER[1:5]),
        "fixed_channels": [ORDER[k] for k in FIXED],
        "channel_order": list(ORDER),
        "NDVI_recomputed": False,
        "mask_inverted": False,
        "clipping": False,
        "composition": "B+P",
        "merge": "COSINE_FEATHER",
        "rejection": "PREMERGE_DROP_50_PLUS_POST_50",
        "threshold_m": LIMIT,
        "forwards": {"S0": 126, "S1": 378, "total": 504},
        "S0_barrier": "all126 delivered tensors and raw predictions exact, all9 C exact, before S1",
        "highpass_descriptor": a.read(I06 / "composition_definitions.json")["highpass_descriptor"],
        "magnitude_bands": "ratio<1.25 SMALL; 1.25<=ratio<=2 MODERATE; ratio>2 LARGE; not quality",
        "B": {
            "UNSTABLE_GUARD_DOMINATED": "DEM-valid raw fraction abs>50 strictly>0.01",
            "EXTREME_MAGNITUDE_SHIFT": "DEM-valid raw fraction abs>10 strictly>0.10",
            "systematic_abstention": "fraction valid merged pixels with zero accepted weight >0.01",
            "nonfinite": "any new nonfinite -> reject",
        },
        "D": {
            "preservation": "report frozen I01/I04 bounds, not a requirement of equality",
            "technical_severe": (
                "for any numeric frozen D bound, >10% complete pixels exceed 10*bound"
            ),
            "primary_metrics": ["slope", "curvature", "roughness", "local_relief_3x3", "gradient"],
            "note": "predeclared safety extension for integral intervention; not an accuracy gate",
        },
        "E": "frozen robust pit/downstream zero allowance per ROI; generalized if >=3/9 ROIs fail",
        "F": (
            "frozen I04 seam/derivative/bin/mode bounds; "
            "any supported failure prevents strong adoption"
        ),
        "ocean_control": "frozen I01 WATER mean_abs_C ceiling, no new universal water mask",
        "flat_control": (
            "roughness P95 > S0 P95+q OR any frozen robust hydrology failure -> degraded"
        ),
        "structural_improvement": (
            "at least two properties gained in aggregate ROI counts, or >=3 ROIs gain a property"
        ),
        "classification_priority": [
            "A/B fail -> DN_LIKE_REJECTED_UNSTABLE",
            (
                "ocean/flat fail OR generalized E OR any D severe/F fail "
                "-> DN_LIKE_REJECTED_STRUCTURAL_REGRESSION"
            ),
            (
                "all controls pass; highpass improves to SUPPORTED, E no failures "
                "-> DN_LIKE_STRONGLY_SUPPORTED_TECHNICAL"
            ),
            "controls pass and structural_improvement -> DN_LIKE_TECHNICALLY_PLAUSIBLE",
            "otherwise DN_LIKE_AMPLITUDE_ONLY_RESPONSE",
        ],
        "production": (
            "diagnostic phase never changes production; "
            "even strong result requires separate adoption"
        ),
        "next_stage": {
            "rejected": "MODEL_RETRAINING_DESIGN",
            "strong": "DN_LIKE_PRODUCTION_ADOPTION",
            "plausible": "SPECTRAL_DOMAIN_DEEP_DIVE",
            "amplitude_only": "MODEL_RETRAINING_OR_CHECKPOINT_REPLACEMENT",
        },
        "claims": "SPECTRAL_INPUT_DOMAIN_CAUSAL_ABLATION_TECHNICAL_ONLY",
        "not_historical_input": True,
        "truth_used": False,
        "gain_tested": False,
    }


def intervene(captured, order=ORDER):
    """Only four spectral bands; copy and operate in float32, never reconstruct NDVI."""
    x = np.asarray(captured)
    if tuple(order) != ORDER or x.dtype != np.float32 or x.ndim != 4 or x.shape[:2] != (1, 7):
        raise ValueError(
            "requires captured float32 NCHW, batch1, authenticated seven-channel order"
        )
    if not np.isfinite(x).all():
        raise ValueError("nonfinite captured input")
    y = x.copy()
    with np.errstate(over="ignore", invalid="ignore"):
        np.multiply(y[:, 1:5], np.float32(10000), out=y[:, 1:5])
    if not np.isfinite(y).all():
        raise ValueError("nonfinite spectral intervention")
    if y[:, FIXED].tobytes() != x[:, FIXED].tobytes():
        raise ValueError("fixed channels changed")
    return y


def input_stats(x):
    v = np.asarray(x).ravel()
    finite = v[np.isfinite(v)]
    result = a.stats(v)
    result["nonfinite"] = int(v.size - finite.size)
    result["P99.9"] = float(np.percentile(finite, 99.9)) if finite.size >= 1000 else None
    result["counts_gt"] = {
        str(t): int((finite > t).sum()) for t in (1000, 5000, 10000, 15000, 20000)
    }
    return result


def raw_stats(x):
    result = i06.stats(x)
    finite = np.asarray(x).ravel()
    finite = finite[np.isfinite(finite)]
    result["counts_abs_gt_m"].update({str(t): int((np.abs(finite) > t).sum()) for t in (0.25, 100)})
    return result


def exclusive_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        np.savez_compressed(stream, **arrays)


def read_npz(path):
    with np.load(path, allow_pickle=False) as archive:
        return {k: archive[k] for k in archive.files}


def roi_names():
    return [r["name"] for r in a.read(i04.BASE / "roi_manifest.json")["ROIs"]]


class CapturedIntervention:
    """Real adapter and actual PyTorch hooks authenticate the delivered tensor/output."""

    def __init__(self, runner, forwards, out, variant, repeat, name, chunk, journal):
        self.runner, self.forwards, self.out = runner, forwards, out
        self.variant, self.repeat, self.name, self.chunk = variant, repeat, name, chunk
        self.journal = journal
        self.rows, self.predictions = [], []

    def predict(self, model_input):
        f = self.forwards[len(self.rows)]
        captured, _ = i04.load_captured_tensor(Path(f["file"]["path"]), f["tensor_logical_sha256"])
        assembled = np.asarray([model_input.values], dtype=np.float32)
        if assembled.tobytes() != captured.tobytes() or model_input.channel_order != ORDER:
            raise ValueError("tiled S0 input differs from authenticated captured tensor")
        delivered = (
            captured if self.variant == "S0" else intervene(captured, model_input.channel_order)
        )
        digest = i04.tensor_hash(delivered)
        channel_hashes = [i05.logical_hash(delivered[:, k]) for k in range(7)]
        row = {
            "ROI": self.name,
            "chunk": self.chunk,
            "tile": len(self.rows),
            "variant": self.variant,
            "repeat": self.repeat,
            "shape": list(delivered.shape),
            "dtype": str(delivered.dtype),
            "channel_order": list(model_input.channel_order),
            "input_logical_sha256": digest,
            "S0_logical_sha256": f["tensor_logical_sha256"],
            "channel_hashes": channel_hashes,
            "DEM_UNCHANGED": captured[:, 0].tobytes() == delivered[:, 0].tobytes(),
            "NDVI_UNCHANGED": captured[:, 5].tobytes() == delivered[:, 5].tobytes(),
            "MASK_UNCHANGED": captured[:, 6].tobytes() == delivered[:, 6].tobytes(),
            "input_channel_statistics": {
                key: input_stats(delivered[:, k]) for k, key in enumerate(ORDER)
            },
        }
        if self.variant == "S1" and self.repeat == 1:
            input_path = (
                self.out
                / "S1_inputs"
                / self.name
                / f"chunk_{self.chunk:05d}_tile_{len(self.rows):05d}.npz"
            )
            exclusive_npz(input_path, tensor=delivered)
            row["input_file"] = a.identity(input_path)
        mi = replace(model_input, values=delivered[0].tolist())
        observed = {}

        def before_forward(_module, args):
            actual = args[0].detach().cpu().numpy()
            if actual.dtype != np.float32 or actual.tobytes() != delivered.tobytes():
                raise ValueError("actual adapter delivery differs from the registered intervention")
            self.journal.write(
                json.dumps(
                    {
                        k: row[k]
                        for k in (
                            "ROI",
                            "chunk",
                            "tile",
                            "variant",
                            "repeat",
                            "input_logical_sha256",
                        )
                    }
                )
                + "\n"
            )
            self.journal.flush()
            observed["started"] = time.perf_counter()

        def after_forward(_module, _args, output):
            observed["kernel_seconds"] = time.perf_counter() - observed["started"]
            observed["raw"] = output.detach().cpu().numpy().copy()

        module = self.runner._load_model().model
        pre, post = (
            module.register_forward_pre_hook(before_forward),
            module.register_forward_hook(after_forward),
        )
        start = time.perf_counter()
        try:
            output = self.runner.predict(mi)
        finally:
            pre.remove()
            post.remove()
        row["adapter_seconds_including_validation_hooks"] = time.perf_counter() - start
        row["kernel_seconds"] = observed["kernel_seconds"]
        raw = observed["raw"]
        if raw.shape != (1, 1, *delivered.shape[2:]) or not np.isfinite(raw).all():
            raise ValueError("nonfinite or incompatible raw model output")
        if not np.array_equal(raw[0, 0].astype(float), np.asarray(output.values)):
            raise ValueError("adapter altered raw output")
        if output.metadata["checkpoint_sha256"] != a.CHECKPOINT:
            raise ValueError("checkpoint identity changed")
        if self.variant == "S0":
            expected = read_npz(Path(f["raw_output_file"]["path"]))["P_raw"]
            if raw.dtype != expected.dtype or raw.tobytes() != expected.tobytes():
                raise ValueError("P_RAW_S0_EXACT=false; S1 prohibited")
            row["INPUT_TENSOR_S0_EXACT"] = row["P_RAW_S0_EXACT"] = True
        path = (
            self.out
            / f"{self.variant}_{self.repeat}"
            / self.name
            / f"raw_chunk_{self.chunk:05d}_tile_{len(self.rows):05d}.npz"
        )
        if self.variant == "S1" and self.repeat > 1:
            previous = self.out / "S1_1" / self.name / path.name
            if raw.tobytes() != read_npz(previous)["P_raw"].tobytes():
                raise ValueError("S1 raw deterministic repeat is not exact")
        exclusive_npz(path, P_raw=raw)
        row.update(
            output_logical_sha256=i04.tensor_hash(raw),
            output_file=a.identity(path),
            statistics=raw_stats(raw),
            pixels=int(raw[0, 0].size),
            deterministic_exact=True,
        )
        self.rows.append(row)
        self.predictions.append(raw[0, 0].astype(float))
        return output


def product_pass(name, record, data, runner, out, variant, repeat, journal):
    start = time.perf_counter()
    folder = out / f"{variant}_{repeat}" / name
    ps, trends, observations, chunk_rows = [], [], [], []
    for index, (chunk, original) in enumerate(zip(record["local_chunks"], data, strict=True)):
        mi, forwards = i04.reconstructed_input(record, index)
        model = CapturedIntervention(runner, forwards, out, variant, repeat, name, index, journal)
        planner = tiling.TilePlanner(
            tiling.TilePlannerConfig(
                **{**chunk["tile_plan"]["config"], "merge_strategy": "cosine_feather"},
            )
        )
        start_chunk = time.perf_counter()
        result = tiling.TiledSuperResolutionRunner(model, planner).predict(
            mi, max_abs_residual_m=LIMIT
        )
        elapsed = time.perf_counter() - start_chunk
        if len(model.rows) != len(forwards):
            raise ValueError("forward count/geometry changed")
        p = np.asarray(result.output.values)
        changed = {
            **original,
            "tiles": [
                (w, raw) for (w, _), raw in zip(original["tiles"], model.predictions, strict=True)
            ],
        }
        exact, _, rejected = i06.production_merge(changed)
        if not np.array_equal(p, exact):
            raise ValueError("real tiled merge differs from frozen scalar production merge")
        with np.load(I06 / f"{name}_chunk_{index:05d}.npz") as arc:
            trends.append(arc["T5_B"])
            if variant == "S0" and not np.array_equal(p, arc["P_candidate"]):
                raise ValueError("S0 merged output not exact to I06")
        ps.append(p)
        exclusive_npz(folder / f"chunk_{index:05d}_prediction.npz", P_candidate=p)
        observations.extend(model.rows)
        chunk_rows.append(
            {
                "chunk": index,
                "tiles": len(model.rows),
                "tiled_runner_seconds": elapsed,
                "P_candidate": raw_stats(p),
                "P1_rejected_raw": rejected,
                "NO_ACCEPTED_MODEL_PREDICTION": int(
                    result.output.metadata.get("NO_ACCEPTED_MODEL_PREDICTION", 0)
                ),
            }
        )
    product = i06.compose(name, record, data, ps, trends, "C0", folder / "product")
    integrity = i06.integrity(name, product)
    if integrity["status"] != "PASS" or (variant == "S0" and not integrity["baseline_array_exact"]):
        raise ValueError("product integrity / S0 baseline equality failed")
    for index, local in enumerate(product["locals"]):
        exclusive_npz(folder / f"chunk_{index:05d}_local.npz", **local)
        chunk_rows[index]["postguard_rejected"] = int(np.asarray(local["rejected"]).sum())
    exclusive_npz(
        folder / "product_arrays.npz",
        **{
            k: product[k]
            for k in (
                "C",
                "B",
                "U",
                "A_effective",
                "P_final_weighted",
                "valid",
                "raw_final",
            )
        },
    )
    if variant == "S1" and repeat > 1:
        original = read_npz(out / "S1_1" / name / "product_arrays.npz")
        if not all(np.array_equal(original[k], product[k], equal_nan=True) for k in original):
            raise ValueError("S1 downstream repeat is not exact")
    cost = {
        "ROI": name,
        "variant": variant,
        "repeat": repeat,
        "seconds": time.perf_counter() - start,
        "kernel_seconds": sum(x["kernel_seconds"] for x in observations),
        "forwards": len(observations),
        "chunks": chunk_rows,
        "A": integrity,
        "memory": a.memory(),
    }
    a.write(folder / "pass.json", cost)
    a.write(folder / "forward_manifest.json", {"rows": observations})
    return observations, cost


def verify_preservation(before):
    if a.refs() != before["git"] or before["git"]["HEAD"] != EXPECTED:
        raise ValueError("baseline refs differ")
    changed = [p["path"] for p in before["protected_files"] if a.sha(p["path"]) != p["sha256"]]
    if changed:
        raise ValueError("protected file changed: " + repr(changed[:5]))


def forwards(out):
    if (out / "intervention_contract.json").exists():
        raise FileExistsError("forward phase already started; refusing overwrite/new forwards")
    before = a.read(out / "manifest_before.json")
    verify_preservation(before)
    a.write(out / "intervention_contract.json", contract())
    with (out / "executed_forwards.py").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(Path(__file__).read_text(encoding="utf-8"))
    software = i06.scientific_libraries(I06)
    a.torch.set_num_threads(1)
    a.torch.set_num_interop_threads(1)
    a.torch.manual_seed(42)
    runner = a.PyTorchModelRunner(
        config=a.PyTorchModelRunnerConfig(
            checkpoint_path=ROOT / "models/deepdem_model.ckpt",
            device="cpu",
            architecture="deepdem-smp-unet-resnet34",
        )
    )
    started = time.perf_counter()
    runner._load_model()
    a.write(
        out / "environment.json",
        {
            **software,
            "torch": a.torch.__version__,
            "threads": a.torch.get_num_threads(),
            "interop_threads": a.torch.get_num_interop_threads(),
            "seed": 42,
            "model": dict(runner._load_model().inspection.metadata),
            "inference_mode": True,
        },
    )
    rows, costs = [], []
    with (out / "forward_starts.jsonl").open("x", encoding="utf-8") as journal:
        for variant, repeats in (("S0", (1,)), ("S1", (1, 2, 3))):
            if variant == "S1":
                if len(rows) != 126 or not all(r["P_RAW_S0_EXACT"] for r in rows):
                    raise ValueError("S0 authentication barrier failed; S1 prohibited")
                a.write(
                    out / "S0_replay_exact.json",
                    {
                        "S0_REPLAY_EXACT": True,
                        "INPUT_TENSOR_S0_EXACT": True,
                        "P_RAW_S0_EXACT": True,
                        "forwards": 126,
                        "ROIs": [{"ROI": c["ROI"], "A": c["A"], "C_exact": True} for c in costs],
                    },
                )
                print("S0 BARRIER PASSED: 126 exact tensors/raws; nine exact products", flush=True)
            for repeat in repeats:
                for name in roi_names():
                    print(
                        f"{variant} repeat{repeat}: {name}; completed forwards={len(rows)}",
                        flush=True,
                    )
                    record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
                    i04.authenticate(record)
                    data = i04.load_chunks(record, a.I06 / ("roi_" + name))
                    found, cost = product_pass(
                        name, record, data, runner, out, variant, repeat, journal
                    )
                    rows.extend(found)
                    costs.append(cost)
                    gc.collect()
    if len(rows) != 504 or sum(x["variant"] == "S1" for x in rows) != 378:
        raise ValueError("principal forward budget mismatch")
    a.write(
        out / "forward_complete.json",
        {
            "complete": True,
            "S0_forwards": 126,
            "S1_forwards": 378,
            "new_forwards": 504,
            "seconds_including_model_load_capture_and_IO": time.perf_counter() - started,
            "memory": a.memory(),
            "passes": costs,
            "source": a.identity(out / "executed_forwards.py"),
        },
    )
    print("FORWARDS COMPLETE: 504; S1 raw and downstream repeat exact", flush=True)


def magnitude_band(value):
    return (
        "SMALL_RESPONSE"
        if value < 1.25
        else "MODERATE_RESPONSE"
        if value <= 2
        else "LARGE_RESPONSE"
    )


def stability(valid_raw, *, nonfinite=0, abstention_fraction=0):
    x = np.asarray(valid_raw)
    if nonfinite or not np.isfinite(x).all():
        return "UNSTABLE"
    if np.mean(np.abs(x) > 50) > 0.01:
        return "UNSTABLE_GUARD_DOMINATED"
    if np.mean(np.abs(x) > 10) > 0.10:
        return "EXTREME_MAGNITUDE_SHIFT"
    if abstention_fraction > 0.01:
        return "UNSTABLE_SYSTEMATIC_ABSTENTION"
    return "GUARD_ACTIVE" if (np.abs(x) > 50).any() else "STABLE"


def delta_stats(old, new):
    old, new = np.asarray(old), np.asarray(new)
    common = np.isfinite(old) & np.isfinite(new)
    x, y = old[common], new[common]
    result = raw_stats(y - x)
    result.update(
        changed_pixels=int((x != y).sum()),
        changed_fraction=float((x != y).mean()) if x.size else None,
        sign_change_fraction=float((np.sign(x) != np.sign(y)).mean()) if x.size else None,
        strict_sign_reversal_fraction=float((x * y < 0).mean()) if x.size else None,
        S0_S1_correlation=i06.correlation(x, y),
    )
    return result


def load_product(out, name, variant, chunks, repeat=1):
    folder = out / f"{variant}_{repeat}" / name
    product = read_npz(folder / "product_arrays.npz")
    product["locals"] = [
        read_npz(folder / f"chunk_{index:05d}_local.npz") for index in range(chunks)
    ]
    product["export_path"] = str(folder / "product/C_candidate.tif")
    return product


def candidate_data(out, name, data, variant="S1", repeat=1):
    result = []
    for index, chunk in enumerate(data):
        tiles = []
        for window, _ in chunk["tiles"]:
            raw = read_npz(
                out
                / f"{variant}_{repeat}"
                / name
                / f"raw_chunk_{index:05d}_tile_{window.index:05d}.npz"
            )["P_raw"]
            tiles.append((window, raw[0, 0].astype(float)))
        result.append({**chunk, "tiles": tiles})
    return result


def project(values, source_grid, target_grid):
    dest = np.full((target_grid["height"], target_grid["width"]), np.nan)
    reproject(
        source=np.asarray(values, dtype=float),
        destination=dest,
        src_transform=Affine(*source_grid["transform"]),
        src_crs=source_grid["crs"],
        dst_transform=Affine(*target_grid["transform"]),
        dst_crs=target_grid["crs"],
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=rasterio.enums.Resampling.nearest,
    )
    return dest


def final_regions(record, data, current, groups):
    shape = current["C"].shape
    distance, overlap = np.full(shape, np.inf), np.zeros(shape, dtype=bool)
    classes = {}
    for chunk, d, strata in zip(record["local_chunks"], data, groups, strict=True):
        mapped = project(d["distance"], chunk["grid"], record["target_grid"])
        distance = np.minimum(distance, np.where(np.isfinite(mapped), mapped, np.inf))
        coverage = project(d["coverage"], chunk["grid"], record["target_grid"])
        overlap |= coverage > 1
        for key, value in strata.items():
            mapped = project(value, chunk["grid"], record["target_grid"])
            old = classes.setdefault(key, np.full(shape, np.nan))
            usable = np.isnan(old) & np.isfinite(mapped)
            old[usable] = mapped[usable]
    rr, cc = np.indices(shape)
    external = np.minimum.reduce([rr, cc, shape[0] - 1 - rr, shape[1] - 1 - cc])
    valid = current["valid"]
    invalid_distance = (
        i06.SCIPY[0].distance_transform_edt(valid) if (~valid).any() else np.full(shape, np.inf)
    )
    chunk_distance = np.full(shape, np.inf)
    if len(data) > 1:
        for axis, coords in (("x", cc), ("y", rr)):
            for border in i04.chunk_coordinates(record, axis):
                chunk_distance = np.minimum(chunk_distance, np.abs(coords - border))
    masks = {
        "all": valid,
        "tile_boundary_at": valid & (distance == 0),
        "tile_1_to_2": valid & (distance >= 1) & (distance <= 2),
        "tile_3_to_16": valid & (distance >= 3) & (distance <= 16),
        "tile_17_to_32": valid & (distance >= 17) & (distance <= 32),
        "interior_gt32": valid & (distance > 32),
        "overlap": valid & overlap,
        "single_coverage": valid & ~overlap,
        "external_edge_le32": valid & (external <= 32),
        "invalid_boundary_le16": valid & (invalid_distance <= 16),
        "source_zero": valid & (current["B"] == 0),
        "chunk_boundary_le32": valid & (chunk_distance <= 32),
    }
    for key, value in classes.items():
        for label in np.unique(value[np.isfinite(value)]):
            masks[f"stratum/{key}/{int(label)}"] = valid & (value == label)
    return masks


def raw_comparisons(name, record, before, after, tensors, groups):
    rows, sensitivity, all_old, all_new, valid_new = [], [], [], [], []
    spectral_names = ("red_S0", "green_S0", "blue_S0", "nir_S0", "ndvi_S0")
    for index, (chunk, old, new, channels, strata) in enumerate(
        zip(
            record["local_chunks"],
            before,
            after,
            tensors,
            groups,
            strict=True,
        )
    ):
        valid = old["arrays"]["source_valid_mask"]
        attrs, _ = a.derived(np.where(valid, old["arrays"]["B_current"], np.nan), chunk["grid"])
        feature_rows = {key: [] for key in (*FEATURES, *spectral_names)}
        delta_valid, chunk_old, chunk_new = [], [], []
        for (w, p0), (_, p1) in zip(old["tiles"], new["tiles"], strict=True):
            region = np.s_[w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end]
            rv, distance, coverage = valid[region], old["distance"][region], old["coverage"][region]
            masks = {
                "all": np.ones(rv.shape, dtype=bool),
                "DEM_valid": rv,
                "overlap": rv & (coverage > 1),
                "single_coverage": rv & (coverage == 1),
                "at": rv & (distance == 0),
                "1_to_2": rv & (distance >= 1) & (distance <= 2),
                "3_to_16": rv & (distance >= 3) & (distance <= 16),
                "17_to_32": rv & (distance >= 17) & (distance <= 32),
                "interior_gt32": rv & (distance > 32),
            }
            for key, values in strata.items():
                labels = values[region]
                for label in np.unique(labels[np.isfinite(labels)]):
                    masks[f"stratum/{key}/{int(label)}"] = rv & (labels == label)
            rows.append(
                {
                    "ROI": name,
                    "chunk": index,
                    "tile": w.index,
                    "delta": delta_stats(p0, p1),
                    "regions": {key: delta_stats(p0[m], p1[m]) for key, m in masks.items()},
                }
            )
            for key in FEATURES:
                feature_rows[key].append(attrs[key][region].ravel())
            for ci, key in zip((1, 2, 3, 4, 5), spectral_names, strict=True):
                feature_rows[key].append(channels[ci][region].ravel())
            delta_valid.append(np.where(rv, p1 - p0, np.nan).ravel())
            valid_new.append(p1[rv])
            chunk_old.append(p0.ravel())
            chunk_new.append(p1.ravel())
        x0, x1 = np.concatenate(chunk_old), np.concatenate(chunk_new)
        all_old.append(x0)
        all_new.append(x1)
        sensitivity.append(
            {
                "ROI": name,
                "chunk": index,
                "delta": delta_stats(x0, x1),
                "relationships": i06.relationships(
                    np.concatenate(delta_valid),
                    {k: np.concatenate(v) for k, v in feature_rows.items()},
                ),
                "interpretation": (
                    "response to joint spectral-scale intervention; not feature importance"
                ),
            }
        )
    return (
        {
            "ROI": name,
            "tiles": rows,
            "delta": delta_stats(np.concatenate(all_old), np.concatenate(all_new)),
        },
        sensitivity,
        np.concatenate(all_old),
        np.concatenate(all_new),
        np.concatenate(valid_new),
    )


def geomorphic_intervention(current, candidate, grid, regions, q=0.01):
    metrics = i04.geomorphology(
        current["C"], candidate["C"], grid, q, np.zeros(current["valid"].shape, dtype=bool)
    )
    before, _ = a.derived(current["C"], grid)
    after, _ = a.derived(candidate["C"], grid)
    basis = np.asarray(metrics["geometry"]["basis_m"])
    failures = []
    for key, row in metrics["metrics"].items():
        delta = after[key] - before[key]
        if key == "aspect":
            delta = (delta + 180) % 360 - 180
            delta[(before["slope"] < 2) | (after["slope"] < 2)] = np.nan
        row["by_stratum"] = {
            k: a.stats(delta[m]) for k, m in regions.items() if k.startswith("stratum/")
        }
        finite = np.isfinite(delta)
        if finite.any():
            position = np.unravel_index(np.nanargmax(np.abs(delta)), delta.shape)
            row["max_abs_location_row_col"] = [int(v) for v in position]
        limit = row["limit"]
        if key in contract()["D"]["primary_metrics"] and isinstance(limit, (int, float)):
            ry, rx = (
                (
                    int(np.ceil(90 / np.linalg.norm(basis[:, 1]))),
                    int(np.ceil(90 / np.linalg.norm(basis[:, 0]))),
                )
                if key == "roughness"
                else (1, 1)
            )
            support = i04.complete_footprint(current["valid"] & candidate["valid"], ry, rx) & finite
            fraction = (
                float((np.abs(delta[support]) > 10 * limit + 1e-10).mean())
                if support.any()
                else None
            )
            row["technical_fraction_exceeding_10_times_q_bound"] = fraction
            if fraction is not None and fraction > 0.10:
                failures.append(key)
    metrics["frozen_preservation_status"] = metrics["status"]
    metrics["status"] = "FAIL_SEVERE_INTERVENTION" if failures else "PASS_TECHNICAL_ENVELOPE"
    metrics["technical_failures"] = failures
    metrics["equality_required"] = False
    return metrics


def hp_classification(rows):
    full = sum(r["properties_met"] == 3 for r in rows)
    weak = sum(r["properties_met"] >= 2 for r in rows)
    return "SUPPORTED" if full >= 6 else "WEAKLY_SUPPORTED" if weak >= 6 else "NOT_SUPPORTED"


def compute_comparison(complete, rows):
    pairs = []
    for baseline in (r for r in rows if r["variant"] == "S0"):
        repeats = [
            r["kernel_seconds"]
            for r in rows
            if r["variant"] == "S1"
            and (r["ROI"], r["chunk"], r["tile"])
            == (baseline["ROI"], baseline["chunk"], baseline["tile"])
        ]
        pairs.append(
            {
                "ROI": baseline["ROI"],
                "chunk": baseline["chunk"],
                "tile": baseline["tile"],
                "pixels": baseline["pixels"],
                "S0_kernel_seconds": baseline["kernel_seconds"],
                "S1_kernel_seconds": repeats,
                "S1_median": float(np.median(repeats)),
                "ratio": float(np.median(repeats) / baseline["kernel_seconds"]),
            }
        )
    t0, t1 = sum(r["S0_kernel_seconds"] for r in pairs), sum(r["S1_median"] for r in pairs)
    by_roi = [
        {
            "ROI": name,
            "S0_seconds": sum(r["S0_kernel_seconds"] for r in pairs if r["ROI"] == name),
            "S1_median_seconds": sum(r["S1_median"] for r in pairs if r["ROI"] == name),
        }
        for name in roi_names()
    ]
    return {
        "new_forwards": 504,
        "S0_forwards": 126,
        "S1_forwards": 378,
        "forward_phase": complete,
        "paired_tiles": pairs,
        "per_ROI": by_roi,
        "kernel_ratio_S1_median_over_S0": t1 / t0,
        "S0_seconds_per_input_megapixel": t0 / (sum(r["pixels"] for r in pairs) / 1e6),
        "S1_seconds_per_input_megapixel": t1 / (sum(r["pixels"] for r in pairs) / 1e6),
        "investigate_gt10pct": t1 / t0 > 1.10,
        "measurement": (
            "actual module pre/post hooks; serialization/validation excluded from kernel time"
        ),
        "limitation": (
            "S0 once per tile, S1 three times; "
            "cold/warm, shape and scheduling confounding documented"
        ),
    }


def analyze(out):
    if (out / "decision.json").exists():
        raise FileExistsError("analysis complete; refusing overwrite")
    started = time.perf_counter()
    frozen = a.read(out / "intervention_contract.json")
    if frozen != contract():
        raise ValueError("preregistered contract changed")
    complete = a.read(out / "forward_complete.json")
    if (
        complete["new_forwards"] != 504
        or not a.read(out / "S0_replay_exact.json")["S0_REPLAY_EXACT"]
    ):
        raise ValueError("requires authenticated S0 and three complete S1 passes")
    verify_preservation(a.read(out / "manifest_before.json"))
    i06.scientific_libraries(I06)
    all_manifests = [
        row
        for cost in complete["passes"]
        for row in a.read(
            out / f"{cost['variant']}_{cost['repeat']}" / cost["ROI"] / "forward_manifest.json"
        )["rows"]
    ]
    for row in all_manifests:
        if a.sha(row["output_file"]["path"]) != row["output_file"]["sha256"]:
            raise ValueError("new forward output capture changed")
    responses, deltas, sensitivities, inputs, merged, compositions = [], [], [], [], [], []
    terrains, hps, hpbs, geoms, hydros, seams, lfs, deterministic = [], [], [], [], [], [], [], []
    global_raw = {"S0": [], "S1": [], "S1_valid": []}
    global_p, global_h = {"S0": [], "S1": []}, []
    channels_global = {label: {key: [] for key in ORDER} for label in ("S0", "S1")}
    for name in roi_names():
        print("Analytical controls S0/S1: " + name, flush=True)
        record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
        data = i04.load_chunks(record, a.I06 / ("roi_" + name))
        candidate = candidate_data(out, name, data)
        products = {label: load_product(out, name, label, len(data)) for label in ("S0", "S1")}
        groups = [i05.strata_for_chunk(name, chunk) for chunk in record["local_chunks"]]
        tensors, spectral_raw = i06.tile_tensor(record, data)
        scaled_tensors = [intervene(x[None])[0] for x in tensors]
        scaled_spectral = [
            np.concatenate(
                [
                    scaled[
                        :, w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end
                    ].reshape(7, -1)
                    for w, _ in d["tiles"]
                ],
                axis=1,
            )
            for scaled, d in zip(scaled_tensors, data, strict=True)
        ]
        for label, raw_channels in (("S0", spectral_raw), ("S1", scaled_spectral)):
            local_inputs = {key: [] for key in ORDER}
            for index, d in enumerate(data):
                for w, _ in d["tiles"]:
                    if label == "S1":
                        delivered = read_npz(
                            out / "S1_inputs" / name / f"chunk_{index:05d}_tile_{w.index:05d}.npz"
                        )["tensor"]
                        expected = scaled_tensors[index][
                            :,
                            w.input_row_start : w.input_row_end,
                            w.input_col_start : w.input_col_end,
                        ][None]
                        if delivered.tobytes() != expected.tobytes():
                            raise ValueError("S1 tensor capture altered")
            for channel_values in raw_channels:
                for ci, key in enumerate(ORDER):
                    channels_global[label][key].append(channel_values[ci])
                    local_inputs[key].append(channel_values[ci])
            inputs.append(
                {
                    "ROI": name,
                    "variant": label,
                    "channels": {
                        key: input_stats(np.concatenate(v)) for key, v in local_inputs.items()
                    },
                }
            )
        delta, sensitive, r0, r1, rv = raw_comparisons(
            name, record, data, candidate, tensors, groups
        )
        deltas.append(delta)
        sensitivities.extend(sensitive)
        global_raw["S0"].append(r0)
        global_raw["S1"].append(r1)
        global_raw["S1_valid"].append(rv)
        magnitude = float(np.abs(r1).mean() / np.abs(r0).mean())
        responses.append(
            {
                "ROI": name,
                "S0": raw_stats(r0),
                "S1": raw_stats(r1),
                "RAW_MAGNITUDE_RATIO": magnitude,
                "band": magnitude_band(magnitude),
            }
        )
        ps, trends = [], []
        for index, d in enumerate(data):
            ps.append(products["S1"]["locals"][index]["P_candidate"])
            trend = read_npz(I06 / f"{name}_chunk_{index:05d}.npz")["T5_B"]
            trends.append(trend)
            valid = d["arrays"]["source_valid_mask"]
            global_h.append((d["arrays"]["B_current"] - trend)[valid])
            for label in ("S0", "S1"):
                global_p[label].append(products[label]["locals"][index]["P_candidate"].ravel())
            merged.append(
                {
                    "ROI": name,
                    "chunk": index,
                    "S0": raw_stats(products["S0"]["locals"][index]["P_candidate"]),
                    "S1": raw_stats(ps[-1]),
                    "delta": delta_stats(products["S0"]["locals"][index]["P_candidate"], ps[-1]),
                    "P1_rejected": sum(
                        c["P1_rejected_raw"]
                        for cost in complete["passes"]
                        if cost["variant"] == "S1" and cost["repeat"] == 1 and cost["ROI"] == name
                        for c in cost["chunks"]
                        if c["chunk"] == index
                    ),
                    "postguard_rejected": int(products["S1"]["locals"][index]["rejected"].sum()),
                }
            )
        _, territory, _, hp_pair, _ = i06.analyze_roi(
            name, record, candidate, ps, trends, products["S1"], scaled_tensors, scaled_spectral
        )
        terrains.append(
            {
                "ROI": name,
                "S1": territory,
                "S0_source": a.identity(I06 / "terrain_relationships.json"),
            }
        )
        hpbs.append(
            {
                "ROI": name,
                "S1": hp_pair,
                "S0": next(
                    r
                    for r in a.read(I06 / "base_highpass_analysis.json")["ROIs"]
                    if r["ROI"] == name
                ),
            }
        )
        basis, _ = a.physical_geometry(record["target_grid"])
        hp_row = {"ROI": name}
        for label, product in products.items():
            properties = i06.highpass_properties(
                product["P_final_weighted"],
                np.where(product["valid"], product["B"], 0),
                product["valid"],
                basis,
            )
            hp_row[label] = properties
            if label == "S0":
                expected_hp = next(
                    r for r in a.read(I06 / "highpass_semantics.json")["ROIs"] if r["ROI"] == name
                )
                if properties != {k: v for k, v in expected_hp.items() if k != "ROI"}:
                    raise ValueError("S0 highpass descriptor differs from frozen I06")
        hps.append(hp_row)
        regions = final_regions(record, data, products["S0"], groups)
        geom = geomorphic_intervention(
            products["S0"], products["S1"], record["target_grid"], regions
        )
        hydro = i04.hydrology_gate(
            products["S0"]["C"], products["S1"]["C"], 0.01, i04.map_stitching(record, data)
        )
        seam = i06.stitching(record, data, products["S0"], products["S1"])
        geoms.append({"ROI": name, **geom})
        hydros.append({"ROI": name, **hydro})
        seams.append({"ROI": name, **seam})
        lfs.append(
            {
                "ROI": name,
                **{
                    label: {str(s): i06.low_frequency(p, s) for s in (5, 10, 20)}
                    for label, p in products.items()
                },
            }
        )
        compositions.append(
            {
                "ROI": name,
                "A": i06.integrity(name, products["S1"]),
                "delta_C": delta_stats(products["S0"]["C"], products["S1"]["C"]),
                "regions": {
                    key: {
                        "delta_C": delta_stats(products["S0"]["C"][m], products["S1"]["C"][m]),
                        "C_S1_minus_B": raw_stats((products["S1"]["C"] - products["S1"]["B"])[m]),
                    }
                    for key, m in regions.items()
                },
                "C_S0_minus_B": raw_stats(products["S0"]["C"] - products["S0"]["B"]),
                "C_S1_minus_B": raw_stats(products["S1"]["C"] - products["S1"]["B"]),
                "PSD": {
                    label: {
                        "surface": i06.spectrum(p["C"], basis),
                        "C_minus_B": i06.spectrum(p["C"] - p["B"], basis),
                    }
                    for label, p in products.items()
                },
            }
        )
        for repeat in (2, 3):
            repeated = load_product(out, name, "S1", len(data), repeat)
            exact = all(
                np.array_equal(products["S1"][key], repeated[key], equal_nan=True)
                for key in ("C", "B", "U", "A_effective", "P_final_weighted", "valid")
            )
            deterministic.append({"ROI": name, "repeat": repeat, "exact": exact})
            if not exact:
                raise ValueError("S1 downstream not deterministic")
    arrays = {k: np.concatenate(v) for k, v in global_raw.items()}
    global_magnitude = float(np.abs(arrays["S1"]).mean() / np.abs(arrays["S0"]).mean())
    rejected = sum(r["P1_rejected"] for r in merged)
    post_rejected = sum(r["postguard_rejected"] for r in merged)
    abstained = sum(
        c["NO_ACCEPTED_MODEL_PREDICTION"]
        for cost in complete["passes"]
        if cost["variant"] == "S1" and cost["repeat"] == 1
        for c in cost["chunks"]
    )
    state = stability(arrays["S1_valid"], abstention_fraction=abstained / arrays["S1_valid"].size)
    hp_status = {label: hp_classification([r[label] for r in hps]) for label in ("S0", "S1")}
    ocean = next(r for r in compositions if r["ROI"] == "ocean_core")
    ceiling = a.read(i04.BASE / "acceptance_gates.json")["WATER"]["ceiling_mean_abs_C_m"]
    ocean_ok = ocean["C_S1_minus_B"]["mean_abs"] <= ceiling
    flat_geom = next(r for r in geoms if r["ROI"] == "flat_land")
    flat_hydro = next(r for r in hydros if r["ROI"] == "flat_land")
    rough = flat_geom["metrics"]["roughness"]
    flat_ok = (
        rough["candidate"]["P95"] <= rough["baseline"]["P95"] + 0.01
        and flat_hydro["status"] == "PASS"
    )
    failures = {
        "D": [r["ROI"] for r in geoms if r["technical_failures"]],
        "E": [r["ROI"] for r in hydros if r["status"] == "FAIL"],
        "F": [r["ROI"] for r in seams if r["status"] == "FAIL"],
    }
    gain_properties = sum(r["S1"]["properties_met"] - r["S0"]["properties_met"] for r in hps)
    roi_gains = sum(r["S1"]["properties_met"] > r["S0"]["properties_met"] for r in hps)
    structural = gain_properties >= 2 or roi_gains >= 3
    gate_a = all(r["A"]["status"] == "PASS" for r in compositions) and all(
        r["exact"] for r in deterministic
    )
    if not gate_a or state not in ("STABLE", "GUARD_ACTIVE"):
        classification, next_stage = "DN_LIKE_REJECTED_UNSTABLE", "MODEL_RETRAINING_DESIGN"
    elif not ocean_ok or not flat_ok or len(failures["E"]) >= 3 or failures["D"] or failures["F"]:
        classification, next_stage = (
            "DN_LIKE_REJECTED_STRUCTURAL_REGRESSION",
            "MODEL_RETRAINING_DESIGN",
        )
    elif (
        hp_status["S1"] == "SUPPORTED"
        and hp_status["S0"] != "SUPPORTED"
        and not failures["E"]
        and state == "STABLE"
    ):
        classification, next_stage = (
            "DN_LIKE_STRONGLY_SUPPORTED_TECHNICAL",
            "DN_LIKE_PRODUCTION_ADOPTION",
        )
    elif structural:
        classification, next_stage = "DN_LIKE_TECHNICALLY_PLAUSIBLE", "SPECTRAL_DOMAIN_DEEP_DIVE"
    else:
        classification, next_stage = (
            "DN_LIKE_AMPLITUDE_ONLY_RESPONSE",
            "MODEL_RETRAINING_OR_CHECKPOINT_REPLACEMENT",
        )
    mean_h = float(np.abs(np.concatenate(global_h)).mean())
    hp_ratios = {
        label: float(np.abs(np.concatenate(global_p[label])).mean() / mean_h)
        for label in ("S0", "S1")
    }
    decision = {
        "S0_REPLAY_EXACT": True,
        "SPECTRAL_INTERVENTION": "RGB_NIR_X10000_ONLY",
        "NDVI_UNCHANGED": all(r["NDVI_UNCHANGED"] for r in all_manifests),
        "MASK_UNCHANGED": all(r["MASK_UNCHANGED"] for r in all_manifests),
        "DEM_UNCHANGED": all(r["DEM_UNCHANGED"] for r in all_manifests),
        "S1_DETERMINISM": "EXACT_THREE_REPETITIONS",
        "RAW_MEAN_ABS_S0": float(np.abs(arrays["S0"]).mean()),
        "RAW_MEAN_ABS_S1": float(np.abs(arrays["S1"]).mean()),
        "RAW_MAGNITUDE_RATIO": global_magnitude,
        "RAW_MAGNITUDE_BAND": magnitude_band(global_magnitude),
        "RAW_MAX_ABS_S1": float(np.abs(arrays["S1"]).max()),
        "P1_REJECTED_RAW_COUNT": rejected,
        "POSTGUARD_REJECTED_COUNT": post_rejected,
        "OUTPUT_STABILITY": state,
        "HIGH_PASS_LIKE_OUTPUT_S0": hp_status["S0"],
        "HIGH_PASS_LIKE_OUTPUT_S1": hp_status["S1"],
        "MODEL_TO_BASE_HIGHPASS_RATIO_S0": hp_ratios["S0"],
        "MODEL_TO_BASE_HIGHPASS_RATIO_S1": hp_ratios["S1"],
        "OCEAN_CONTROL": "PASS_FROZEN_CEILING" if ocean_ok else "FAIL_FROZEN_CEILING",
        "FLAT_CONTROL": "PASS" if flat_ok else "FAIL_ROUGHNESS_OR_ROBUST_HYDROLOGY",
        "GATE_A": "PASS" if gate_a else "FAIL",
        "GATE_D": {"technical_fail_ROIs": failures["D"], "equality_required": False},
        "GATE_E": {"fail_ROIs": failures["E"], "generalized": len(failures["E"]) >= 3},
        "GATE_F": {"fail_ROIs": failures["F"], "unsupported_endpoints": "N/A; never zero PASS"},
        "LOW_FREQUENCY_RESPONSE": "MEASURED_SIGMA_5_10_20_STRICT_AND_EDGE_SUPPORTS",
        "SPECTRAL_DOMAIN_CLASSIFICATION": classification,
        "SPECTRAL_DOMAIN_DECISION": "DN_LIKE_REQUIRES_SEPARATE_PRODUCTION_ADOPTION"
        if "PLAUSIBLE" in classification or "STRONGLY_SUPPORTED" in classification
        else "KEEP_CURRENT_REFLECTANCE",
        "PRODUCTION_CHANGE": False,
        "NEW_FORWARDS": 504,
        "CLAIM_SCOPE": "SPECTRAL_INPUT_DOMAIN_CAUSAL_ABLATION_TECHNICAL_ONLY",
        "NEXT_STAGE": next_stage,
        "next_stage_started": False,
        "ROI_consistency": {
            "magnitude_increases": sum(r["RAW_MAGNITUDE_RATIO"] > 1 for r in responses),
            "highpass_properties_improve": roi_gains,
            "aggregate_highpass_property_gain": gain_properties,
        },
        "checkpoint_unit": "UNRESOLVED",
        "training_domain_authenticated": False,
        "holdout_consumed": False,
        "gain_tested": False,
    }
    payloads = {
        "raw_response": {
            "ROIs": responses,
            "S0": raw_stats(arrays["S0"]),
            "S1": raw_stats(arrays["S1"]),
        },
        "raw_delta": {"ROIs": deltas, "global": delta_stats(arrays["S0"], arrays["S1"])},
        "spectral_sensitivity": {"rows": sensitivities},
        "merged_response": {
            "rows": merged,
            "P1_rejected": rejected,
            "postguard_rejected": post_rejected,
            "no_accepted_prediction": abstained,
        },
        "composition_response": {"ROIs": compositions, "NoData_is_not_water": True},
        "terrain_response": {"ROIs": terrains},
        "base_highpass_relationship": {
            "ROIs": hpbs,
            "global_ratio": hp_ratios,
            "mean_abs_H_B": mean_h,
        },
        "highpass_semantics": {
            "ROIs": hps,
            "classification": hp_status,
            "frozen_descriptor": frozen["highpass_descriptor"],
        },
        "geomorphology": {"ROIs": geoms},
        "hydrology": {"ROIs": hydros},
        "stitching": {"ROIs": seams},
        "low_frequency_drift": {"ROIs": lfs},
        "determinism": {
            "status": "EXACT_THREE_REPETITIONS",
            "downstream": deterministic,
            "raw_forward_comparisons": 252,
            "new_forwards": 0,
        },
        "output_stability": {
            "status": state,
            "DEM_valid_raw": raw_stats(arrays["S1_valid"]),
            "fraction_abs_gt50": float((np.abs(arrays["S1_valid"]) > 50).mean()),
            "fraction_abs_gt10": float((np.abs(arrays["S1_valid"]) > 10).mean()),
            "no_accepted_prediction": abstained,
            "preregistered": frozen["B"],
        },
        "S1_tensor_manifest": {
            "rows": [r for r in all_manifests if r["variant"] == "S1" and r["repeat"] == 1]
        },
        "compute": compute_comparison(complete, all_manifests),
        "decision": decision,
    }
    for label in ("S0", "S1"):
        payloads[label + "_input_statistics"] = {
            "global_repeated_tile_support": {
                key: input_stats(np.concatenate(v)) for key, v in channels_global[label].items()
            },
            "ROIs": [r for r in inputs if r["variant"] == label],
            "tiles": [
                {k: r[k] for k in ("ROI", "chunk", "tile", "input_channel_statistics")}
                for r in all_manifests
                if r["variant"] == label and r["repeat"] == 1
            ],
        }
    for name in payloads:
        if (out / (name + ".json")).exists():
            raise FileExistsError("analysis result exists; refusing overwrite: " + name)
    for name, payload in payloads.items():
        a.write(out / (name + ".json"), payload)
    a.write(
        out / "analysis_complete.json",
        {
            "analysis_seconds": time.perf_counter() - started,
            "memory": a.memory(),
            "new_forwards": 0,
            "script": a.identity(__file__),
        },
    )
    print(json.dumps(decision, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--phase", choices=("all", "forwards", "analyze"), default="all")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output directory must remain under workspace diagnostics")
    if args.phase in ("all", "forwards"):
        forwards(out)
    if args.phase in ("all", "analyze"):
        analyze(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
