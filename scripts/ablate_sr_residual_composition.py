#!/usr/bin/env python3
"""S02-I06: frozen-output amplitude/semantics and C0/C1/C2 counterfactuals only.

No forward, training, gain sweep or production writes. SciPy must be available
in the environment or in the output root's diagnostic-only dependencies folder.
Existing result files are never overwritten.
"""

from __future__ import annotations

import argparse
import gc
import inspect
import json
import os
import re
import sys
import time
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_name] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.warp import reproject  # noqa: E402

import ablate_sr_residual_rejection as i05  # noqa: E402
from dtm_sr.application.processing import tiling  # noqa: E402

a = i05.a
i04 = i05.i04
ROOT = a.ROOT
I05 = ROOT / "outputs/diagnostics/S02-I05-residual-rejection"
I07 = ROOT / "outputs/diagnostics/S01-I07-historical-divergence"
EXPECTED = "eef3497aac74fb5d7f65acd8b9f681c498a8b50a"
IDS = ("C0", "C1", "C2")
GAUSSIAN = {
    "sigma": 5,
    "mode": "reflect",
    "truncate": 4.0,
    "output": None,
    "order": 0,
    "axes": None,
    "radius": None,
}
SCIPY = None


def stats(x):
    return i05.distribution(x)


def ratio(numerator, denominator):
    return float(numerator / denominator) if denominator else None


def attenuation(value):
    if value is None:
        return {"ratio": None, "classification": "UNDEFINED_ZERO_DENOMINATOR"}
    reduction = 1 - value
    band = "SMALL" if reduction < 0.05 else "MODERATE" if reduction <= 0.25 else "LARGE"
    status = (
        "NO_ATTENUATION"
        if reduction <= 1e-12
        else "MINOR_ATTENUATION"
        if reduction < 0.05
        else "MATERIAL_ATTENUATION"
    )
    return {
        "ratio": value,
        "relative_reduction": reduction,
        "descriptive_band": band,
        "classification": status,
        "quality_gate": False,
    }


def definitions():
    return {
        "only_variable": "DOWNSTREAM_COMPOSITION; P fixed",
        "C0": "B + P, frozen P1/post50/source mask/round/export/chunk pipeline",
        "C1": "G5(B_current) + P; NOTEBOOK_SEMANTIC_COUNTERFACTUAL",
        "C2": "G5(B_current); TREND_ONLY_CONTROL, never production candidate",
        "gaussian": GAUSSIAN,
        "dtype": "B_current NPZ float64; SciPy default same-dtype intermediates float64",
        "NoData": (
            "literal captured B includes frozen invalid-fill zeros; source ma"
            "sk still applied. Report strict complete-valid kernel support se"
            "parately"
        ),
        "boundaries": "reflect at captured chunk extent; not a reconstruction of outside context",
        "attenuation": (
            "<5% SMALL; 5-25% MODERATE; >25% LARGE; <=0 no attenuation; descriptive only"
        ),
        "paired_supports": (
            "postguard compares valid A_local vs P at identical pixels; cance"
            "llation compares |merged P| to normalized weighted |raw|"
        ),
        "highpass_descriptor": {
            "balanced_signs": "minority sign fraction>=0.20",
            "small_local_mean": "for each 32/64/128 box, mean(abs(local mean P))/RMS(P)<=0.25",
            "high_frequency": "mean supported axial detrended Hann PSD fraction period<=32px>=0.50",
            "SUPPORTED": "all three properties in >=6/9 ROIs",
            "WEAKLY_SUPPORTED": "at least two properties in >=6/9 ROIs",
            "otherwise": "NOT_SUPPORTED; descriptor, never checkpoint provenance",
        },
        "spectral_descriptor": (
            "OBSERVED if at least three ROIs have |Spearman(P,channel)|>=0.30"
            "; WEAK if any>=0.10; otherwise NOT_DEMONSTRATED. Association onl"
            "y"
        ),
        "gates": (
            "frozen I01/I04 q and stencil limits, robust paired hydrology, pe"
            "r-axis seam envelopes; C1 integral intervention evaluated, never"
            " inherited"
        ),
        "selection": (
            "KEEP_CURRENT unless authenticated inverse transform or exception"
            "ally authenticated semantics with no severe regressions. Materia"
            "l smoothing with small P return rejects C1"
        ),
        "gain": (
            "NOT_AUTHORIZED unless authenticated/documented omitted inverse factor; no arbitrary K"
        ),
        "new_forwards": 0,
        "holdout_consumed": False,
    }


def scientific_libraries(out):
    global SCIPY
    dependency = out / "dependencies"
    if dependency.exists():
        sys.path.insert(0, str(dependency))
    import scipy
    from scipy import ndimage
    from scipy.stats import rankdata

    SCIPY = (ndimage, rankdata)
    return {
        "SciPy": scipy.__version__,
        "NumPy": np.__version__,
        "gaussian_source": a.identity(inspect.getfile(ndimage.gaussian_filter)),
        "gaussian_signature": str(inspect.signature(ndimage.gaussian_filter)),
        "gaussian_parameters": GAUSSIAN,
        "dependency_root": str(dependency),
        "production_environment_modified": False,
    }


def gaussian(z, sigma=5):
    return SCIPY[0].gaussian_filter(z, sigma=sigma, mode="reflect", truncate=4.0)


def correlation(x, y):
    x, y = np.asarray(x).ravel(), np.asarray(y).ravel()
    valid = np.isfinite(x) & np.isfinite(y)
    x, y = x[valid], y[valid]
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return {
            "n": len(x),
            "status": "UNDEFINED_CONSTANT_OR_EMPTY",
            "Pearson": None,
            "Spearman": None,
        }
    return {
        "n": len(x),
        "Pearson": float(np.corrcoef(x, y)[0, 1]),
        "Spearman": float(np.corrcoef(SCIPY[1](x), SCIPY[1](y))[0, 1]),
        "p_value": "NOT_REPORTED_SPATIALLY_DEPENDENT_OBSERVATIONS",
    }


def paired_highpass(p, h):
    valid = np.isfinite(p) & np.isfinite(h)
    x, y = h[valid], p[valid]
    cx, cy = x - x.mean(), y - y.mean()
    slope = ratio(float(cx @ cy), float(cx @ cx))
    nonzero = (x != 0) & (y != 0)
    strong = (np.abs(x) > 0.01) & (np.abs(y) > 0.01)
    return {
        "correlation": correlation(y, x),
        "cosine_similarity": ratio(float(x @ y), float(np.linalg.norm(x) * np.linalg.norm(y))),
        "sign_agreement_nonzero": float((np.sign(x[nonzero]) == np.sign(y[nonzero])).mean())
        if nonzero.any()
        else None,
        "sign_agreement_both_abs_gt_quantum": float(
            (np.sign(x[strong]) == np.sign(y[strong])).mean()
        )
        if strong.any()
        else None,
        "sign_supported_n": int(nonzero.sum()),
        "strong_sign_n": int(strong.sum()),
        "descriptive_regression_P_a_HB_plus_b": {
            "a": slope,
            "b": float(y.mean() - slope * x.mean()) if slope is not None else None,
        },
        "R_scale_std_P_over_HB": ratio(float(y.std()), float(x.std())),
        "R_abs_meanabs_P_over_HB": ratio(float(np.abs(y).mean()), float(np.abs(x).mean())),
        "HIGH_PASS_TO_MODEL_RATIO": ratio(float(np.abs(x).mean()), float(np.abs(y).mean())),
        "regression_is_gain_source": False,
    }


def checkpoint_contract(out):
    checkpoint = ROOT / "models/deepdem_model.ckpt"
    if a.sha(checkpoint) != a.CHECKPOINT:
        raise ValueError("checkpoint mismatch")
    raw = a.torch.load(checkpoint, map_location="cpu", weights_only=True)
    metadata = {
        k: v
        for k, v in raw.items()
        if k not in ("state_dict", "optimizer_states", "loops", "callbacks")
    }
    state = raw["state_dict"]
    searched = (
        "target_scale",
        "output_scale",
        "residual_scale",
        "normalization",
        "mean",
        "std",
        "sigma",
        "highpass",
        "gaussian",
        "target",
        "dem",
        "elevation",
        "unit",
    )
    matches = {term: [key for key in state if term in key.lower()] for term in searched}
    result = {
        "checkpoint": a.identity(checkpoint),
        "checkpoint_keys": list(raw),
        "metadata": metadata,
        "state_keys": [
            {"key": k, "shape": list(v.shape), "dtype": str(v.dtype)} for k, v in state.items()
        ],
        "search_terms": list(searched),
        "state_key_matches": matches,
        "hyperparameters": "ABSENT",
        "dataset_metadata": "ABSENT",
        "loss_metadata": "ABSENT",
        "target_scale": "NOT_FOUND",
        "output_scale": "NOT_FOUND",
        "residual_scale": "NOT_FOUND",
        "normalizer_note": (
            "encoder BN running_mean/running_var are network buffers, not aut"
            "henticated input/target normalizers"
        ),
        "CHECKPOINT_OUTPUT_UNIT": "UNRESOLVED",
        "CHECKPOINT_TARGET_SEMANTICS": "UNRESOLVED",
    }
    del raw, state
    gc.collect()
    runner = a.PyTorchModelRunner(
        config=a.PyTorchModelRunnerConfig(
            checkpoint_path=checkpoint, device="cpu", architecture="deepdem-smp-unet-resnet34"
        )
    )
    loaded = runner._load_model()
    result["runtime_reconstructed_final_head"] = str(loaded.model.segmentation_head)
    result["output_activation"] = "Identity in reconstructed runtime; no unit inferred from weights"
    result["architecture_config"] = dict(loaded.inspection.metadata)
    result["new_forwards"] = 0
    del loaded, runner
    gc.collect()
    a.write(out / "checkpoint_output_contract.json", result)
    return result


def training_contract(out, before):
    notebook = ROOT / "models/DEM_SuperRes.ipynb"
    content = a.read(notebook)
    cells = []
    for index, cell in enumerate(content["cells"]):
        source = "".join(cell.get("source", []))
        if cell["cell_type"] == "code" and index in (5, 7, 8, 9, 10):
            cells.append(
                {
                    "cell_index_zero_based": index,
                    "source": source,
                    "classification": "FACT_DOCUMENTAL",
                }
            )
    terms = re.compile(
        (
            "target_scale|output_scale|residual_scale|denormaliz|inverse_tran"
            "sform|gaussian_filter|sigma\\s*=\\s*5|high.?pass|HR\\s*-|hr\\s*-|res"
            "idual|SRTM|normalization"
        ),
        re.I,
    )
    searched = []
    for item in before["protected_files"]:
        path = Path(item["path"])
        if path.suffix.lower() not in (".py", ".json", ".md", ".ipynb", ".yaml", ".yml", ".toml"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        matches = list(terms.finditer(text))
        if matches:
            searched.append(
                {
                    "path": str(path),
                    "sha256": item["sha256"],
                    "matches": len(matches),
                    "first_contexts": [
                        text[max(0, m.start() - 50) : m.end() + 100] for m in matches[:6]
                    ],
                }
            )
    prior = a.read(I07 / "historical_divergence.json")
    controls = []
    for roi in prior["rois"]:
        for chunk in roi["chunks"]:
            for variant in ("mask_only", "dn_only"):
                if variant in chunk["variants"]:
                    controls.append(
                        {
                            "ROI": roi["name"],
                            "chunk": chunk["chunk"],
                            "variant": variant,
                            "raw_delta": chunk["variants"][variant][
                                "raw_delta_all_forward_observations"
                            ],
                        }
                    )
    result = {
        "notebook": a.identity(notebook),
        "cells": cells,
        "NOTEBOOK_TARGET_SEMANTICS": "FACT_DOCUMENTAL",
        "CHECKPOINT_WAS_TRAINED_EXACTLY_THIS_WAY": "NOT_AUTHENTICATED",
        "documentary_graph": [
            "SRTM cubic + Sentinel read() DN-like + NDVI + invalid=1 mask -> stack",
            "HR -> gaussian_filter(sigma5) -> target HR-trend -> target.tif",
            (
                "input/target crops -> float32 -> augmentation -> ToTensorV2 -> U"
                "net activation=None -> L1Loss"
            ),
            "inference float32 stack -> G5(input[0]) + residual_pred -> synth_dem",
        ],
        "documentary_caveats": [
            (
                "notebook max_epochs=5; checkpoint epoch=15/global_step=195; no a"
                "uthenticated execution binding"
            ),
            (
                "target writer inherits Sentinel profile dtype; actual training t"
                "arget artifacts/units not authenticated"
            ),
            "notebook source SRTM differs from current Fathom; not a historical reconstruction",
        ],
        "authenticated_corpus_search": searched,
        "inverse_output_transform_factor": "NONE_AUTHENTICATED_OR_UNEQUIVOCALLY_DOCUMENTED",
        "GAIN_ABLATION": "NOT_AUTHORIZED",
        "I07_reused_source": a.identity(I07 / "historical_divergence.json"),
        "I07_reused_controls": controls,
        "I07_new_forwards": 0,
        "I07_scope": (
            "DN-only changes raw output materially on its three tested ROIs; "
            "not reproducing C_hist does not refute input-domain sensitivity"
        ),
    }
    a.write(out / "training_artifact_contract.json", result)
    return result


def tile_tensor(record, data):
    chunks = []
    raw_spectral = []
    for index, d in enumerate(data):
        shape = d["arrays"]["B_current"].shape
        values = np.full((7, *shape), np.nan, dtype=np.float32)
        covered = np.zeros(shape, dtype=bool)
        raw_channels = []
        forwards = [f for f in record["raw_forward_records"] if f["chunk_index"] == index]
        for f, (w, _) in zip(forwards, d["tiles"], strict=True):
            tensor, _ = i04.load_captured_tensor(
                Path(f["file"]["path"]), f["tensor_logical_sha256"]
            )
            region = np.s_[w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end]
            old = covered[region]
            if old.any() and not np.array_equal(
                values[:, region[0], region[1]][:, old], tensor[0][:, old]
            ):
                raise ValueError("overlapping input tensors disagree")
            values[:, region[0], region[1]] = tensor[0]
            covered[region] = True
            raw_channels.append(tensor[0].reshape(7, -1))
        if not covered.all():
            raise ValueError("input tensor coverage incomplete")
        chunks.append(values)
        raw_spectral.append(np.concatenate(raw_channels, axis=1))
    return chunks, raw_spectral


def production_merge(d):
    shape = d["arrays"]["B_current"].shape
    merged = [[0.0] * shape[1] for _ in range(shape[0])]
    weights = [[0.0] * shape[1] for _ in range(shape[0])]
    rejected = 0
    for w, p in d["tiles"]:
        rejected += tiling._merge_tile_output(
            merged,
            weights,
            p.tolist(),
            w,
            tiling.TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=50,
        )
    p = np.asarray(tiling._finalize_merge(merged, weights, empty_as_zero=True))
    weighted_abs, _ = i05.merge_policy([(w, np.abs(x)) for w, x in d["tiles"]], shape, "P1", tiling)
    return p, weighted_abs, rejected


def map_final_footprint(final, grid, chunk_grid, window=None):
    inverse = ~Affine(*grid["transform"])
    transform = Affine(*chunk_grid["transform"])
    r0, c0, r1, c1 = (
        (0, 0, chunk_grid["height"], chunk_grid["width"])
        if window is None
        else (
            window.input_row_start,
            window.input_col_start,
            window.input_row_end,
            window.input_col_end,
        )
    )
    x0, y0 = inverse * (transform * (c0, r0))
    x1, y1 = inverse * (transform * (c1, r1))
    cols = np.arange(grid["width"]) + 0.5
    rows = np.arange(grid["height"]) + 0.5
    support = (
        (rows[:, None] >= min(y0, y1))
        & (rows[:, None] < max(y0, y1))
        & (cols[None, :] >= min(x0, x1))
        & (cols[None, :] < max(x0, x1))
    )
    return final[support]


def compose(name, record, data, ps, trends, label, destination):
    destination.mkdir(parents=True, exist_ok=False)
    locals_new = []
    paths = []
    for index, (chunk, d, p, trend) in enumerate(
        zip(record["local_chunks"], data, ps, trends, strict=True)
    ):
        base = d["arrays"]["B_current"] if label == "C0" else trend
        applied = p if label != "C2" else np.zeros(p.shape)
        local = i04.local_downstream(applied, {**d["arrays"], "B_current": base}, chunk)
        locals_new.append(local)
        path = destination / f"chunk_{index:05d}.tif"
        i05.write_cog(path, local["C_current"], chunk["grid"])
        paths.append(path)
    if len(paths) == 1:
        final = locals_new[0]["C_current"].copy()
        u = locals_new[0]["U"]
        base = data[0]["arrays"]["B_current"].copy()
        model = ps[0].copy() if label != "C2" else np.zeros(base.shape)
    else:
        final, u, base, model = mosaic_terms(paths, record, data, ps, label, name)
    valid = np.isfinite(final) & (final != -9999)
    final_masked = np.where(valid, final, np.nan)
    base = np.where(valid, base, np.nan)
    effective = np.where(valid, u - base, np.nan)
    i05.write_cog(destination / "C_candidate.tif", final, record["target_grid"])
    return {
        "export_path": str(destination / "C_candidate.tif"),
        "C": final_masked,
        "B": base,
        "U": np.where(valid, u, np.nan),
        "A_effective": effective,
        "P_final_weighted": np.where(valid, model, np.nan),
        "valid": valid,
        "locals": locals_new,
        "raw_final": final,
    }


def mosaic_terms(paths, record, data, ps, label, name):
    from dtm_sr.application.processing.spatial_chunking import (
        SpatialChunkPlanner,
        SpatialChunkPlannerConfig,
    )
    from dtm_sr.domain import AreaOfInterest
    from dtm_sr.infrastructure.raster.chunked_executor import _mosaic_outputs

    meta = record["final"]["export_metadata"]["source_metadata"]["spatial_chunking"]
    aoi = AreaOfInterest(bounds=tuple(meta["source_aoi"]["bounds"]), crs="EPSG:4326")
    config = SpatialChunkPlannerConfig(
        chunk_size_arc_minutes=meta["chunk_size_arc_minutes"],
        overlap_arc_seconds=meta["overlap_arc_seconds"],
    )
    chunks = SpatialChunkPlanner(config).plan(aoi)
    grid = record["target_grid"]
    shape = (grid["height"], grid["width"])
    sums = {k: np.zeros(shape) for k in ("base", "model", "weights")}
    repair = np.zeros(shape, dtype=bool)
    reference = np.full(shape, np.nan)
    observed = {}

    def observer(event, payload):
        if event == "chunk_blend":
            index = int(Path(payload["path"]).stem.split("_")[-1])
            chunk = record["local_chunks"][index]
            window = payload["window"]
            region = np.s_[
                int(window.row_off) : int(window.row_off + window.height),
                int(window.col_off) : int(window.col_off + window.width),
            ]
            valid = payload["valid"]
            weights = payload["destination_weight"].astype(float)
            for key, values in (
                ("base", data[index]["arrays"]["B_current"]),
                ("model", ps[index] if label != "C2" else np.zeros(ps[index].shape)),
            ):
                destination = np.full(weights.shape, np.nan)
                reproject(
                    source=np.where(payload["source_valid"], values, np.nan),
                    destination=destination,
                    src_transform=Affine(*chunk["grid"]["transform"]),
                    src_crs=chunk["grid"]["crs"],
                    src_nodata=np.nan,
                    dst_transform=payload["target_transform"],
                    dst_crs=payload["target_crs"],
                    dst_nodata=np.nan,
                    resampling=rasterio.enums.Resampling.nearest,
                )
                sums[key][region][valid] += destination[valid] * weights[valid]
            sums["weights"][region][valid] += weights[valid]
        elif event == "mosaic_repair":
            w = payload["window"]
            region = np.s_[
                int(w.row_off) : int(w.row_off + w.height),
                int(w.col_off) : int(w.col_off + w.width),
            ]
            mask = payload["repair_mask"]
            repair[region] |= mask
            reference[region][mask] = payload["reference"][mask]
        elif event == "mosaic_pre_round":
            observed["U"] = np.asarray(payload["U"], dtype=float).copy()

    source = a.I06 / ("roi_" + name) / "native_source_window.tif"
    if not source.exists():
        source = Path(
            a.read(i04.BASE / "manifest_before.json")["input_paths"]["source_dem"]["path"]
        )
    output = _mosaic_outputs(
        paths,
        chunks,
        "deepdem-fabdem-s2-v0",
        "0.1.0-experimental",
        aoi,
        a.grid_obj(grid),
        config,
        reference_dem_path=source,
        dem_vertical_scale=0.01,
        dem_zero_is_nodata=False,
        output_precision_decimals=2,
        diagnostic_observer=observer,
    )
    base = np.divide(
        sums["base"], sums["weights"], out=np.full(shape, np.nan), where=sums["weights"] > 0
    )
    model = np.divide(
        sums["model"], sums["weights"], out=np.full(shape, np.nan), where=sums["weights"] > 0
    )
    base[repair] = reference[repair]
    model[repair] = 0
    return np.asarray(output.values, dtype=float), observed["U"], base, model


def integrity(name, product):
    with rasterio.open(I05 / "production" / name / "P1_1/C_candidate.tif") as src:
        old = src.read(1).astype(float)
        valid = src.read_masks(1) > 0
        g = src.crs, src.transform, src.shape
    with rasterio.open(product["export_path"]) as src:
        candidate_grid = src.crs, src.transform, src.shape
        exported_valid = src.read_masks(1) > 0
        exported = src.read(1).astype(float)
    result = {
        "new_nonfinite": int((valid & ~np.isfinite(product["raw_final"])).sum()),
        "invalid_to_valid_leak": int((~valid & product["valid"]).sum()),
        "valid_to_invalid_loss": int((valid & ~product["valid"]).sum()),
        "shape_difference": int(old.shape != product["raw_final"].shape),
        "CRS_difference": int(g[0] != candidate_grid[0]),
        "transform_difference": int(g[1] != candidate_grid[1]),
        "exported_shape_difference": int(g[2] != candidate_grid[2]),
        "export_array_difference": int(not np.array_equal(exported, product["raw_final"])),
        "export_mask_difference": int(not np.array_equal(exported_valid, product["valid"])),
    }
    result["status"] = "PASS" if not any(result.values()) else "REJECT"
    result["baseline_array_exact"] = bool(np.array_equal(old, product["raw_final"]))
    result["baseline_grid"] = str(g)
    result["candidate_grid"] = str(candidate_grid)
    return result


def relationships(residual, features):
    return {
        key: {
            "signed": correlation(residual, value),
            "magnitude": correlation(np.abs(residual), value),
        }
        for key, value in features.items()
    }


def spectrum(z, basis):
    result = a.frequencies(z, basis)
    for values in result["axis"].values():
        if "psd" not in values:
            continue
        frequencies = np.asarray(values["frequencies_cycles_pixel"])
        psd = np.asarray(values["psd"])
        values["high_frequency_fraction_period_le32px"] = ratio(
            float(psd[frequencies >= 1 / 32].sum()), float(psd[1:].sum())
        )
        index = int(np.argmin(np.abs(frequencies - 1 / 160)))
        values["periods_pixels"]["160"] = {
            "nearest_frequency_cycles_pixel": float(frequencies[index]),
            "power_fraction": ratio(float(psd[index]), float(psd[1:].sum())),
        }
    return result


def highpass_properties(p, base, valid, basis):
    x = np.where(valid, p, np.nan)
    rms = stats(x).get("rms", 0)
    local = {}
    for width in (32, 64, 128):
        sums = SCIPY[0].uniform_filter(
            np.where(valid, p, 0).astype(float), size=width, mode="reflect"
        )
        counts = SCIPY[0].uniform_filter(valid.astype(float), size=width, mode="reflect")
        support = valid & (counts >= 1 - 1e-12)
        mean = np.where(support, sums, np.nan)
        s = stats(mean)
        local[str(width)] = {
            "local_mean": s,
            "mean_abs_local_mean_over_RMS": ratio(s.get("mean_abs", 0), rms),
        }
    spec = spectrum(x, basis)
    hf = [
        v["high_frequency_fraction_period_le32px"]
        for v in spec["axis"].values()
        if v.get("high_frequency_fraction_period_le32px") is not None
    ]
    raw = stats(x)
    signs = min(raw.get("positive_fraction", 0), raw.get("negative_fraction", 0))
    properties = {
        "balanced_signs": signs >= 0.20,
        "small_local_mean": all(
            v["mean_abs_local_mean_over_RMS"] is not None
            and v["mean_abs_local_mean_over_RMS"] <= 0.25
            for v in local.values()
        ),
        "high_frequency": bool(hf and np.mean(hf) >= 0.50),
    }
    return {
        "local_means": local,
        "signs": raw,
        "PSD": spec,
        "properties": properties,
        "properties_met": sum(properties.values()),
        "mean_supported_HF_fraction": float(np.mean(hf)) if hf else None,
        "P_vs_base_highpass": paired_highpass(x, np.where(valid, base - gaussian(base), np.nan)),
    }


def low_frequency(product, sigma):
    valid = product["valid"]
    c = gaussian(np.where(valid, product["C"], 0), sigma)
    b = gaussian(np.where(valid, product["B"], 0), sigma)
    support = i04.complete_footprint(valid, 4 * sigma, 4 * sigma)
    diff = c - b
    return {
        "strict_complete_valid_support": stats(diff[support]),
        "valid_including_frozen_zero_fill_edges": stats(diff[valid]),
        "sigma_px": sigma,
        "note": "invalid fill cannot influence strict support; reflects only captured extent",
    }


def compare_structure(current, candidate, grid, q):
    geom = i04.geomorphology(
        current["C"], candidate["C"], grid, q, np.zeros(current["valid"].shape, dtype=bool)
    )
    geom["evaluation_scope"] = (
        "INTEGRAL_INTERVENTION; same frozen q propagation, all complete valid footprints"
    )
    delta = candidate["C"] - current["C"]
    geom["global_change"] = stats(delta)
    geom["fraction_abs_change_gt_q"] = float((np.abs(delta[current["valid"]]) > q).mean())
    if geom["status"] == "FAIL":
        geom["status"] = "FAIL_PRESERVATION_MATERIAL_INTERVENTION"
    hydro = i04.hydrology_gate(
        current["C"], candidate["C"], q, np.ones(current["valid"].shape, dtype=bool)
    )
    return geom, hydro


def stitching(record, data, current, candidate):
    q = 0.01
    tiles = []
    for index, (_chunk, d, old, new) in enumerate(
        zip(record["local_chunks"], data, current["locals"], candidate["locals"], strict=True)
    ):
        valid = d["arrays"]["output_valid"]
        base = d["arrays"]["B_current"]
        old_res = np.where(valid, old["C_current"] - base, np.nan)
        new_res = np.where(valid, new["C_current"] - base, np.nan)
        for axis, size in (("x", base.shape[1]), ("y", base.shape[0])):
            coordinates = list(range(128, size, 128))
            tiles.append(
                {
                    "chunk": index,
                    "axis": axis,
                    **i04.seam_comparison(
                        a.boundary_metrics(old_res, coordinates, axis),
                        a.boundary_metrics(new_res, coordinates, axis),
                        q,
                    ),
                }
            )
    chunks = []
    if len(data) > 1:
        for axis in ("x", "y"):
            coords = i04.chunk_coordinates(record, axis)
            chunks.append(
                {
                    "axis": axis,
                    **i04.seam_comparison(
                        a.boundary_metrics(current["C"] - current["B"], coords, axis),
                        a.boundary_metrics(candidate["C"] - current["B"], coords, axis),
                        q,
                    ),
                }
            )
    basis, _ = a.physical_geometry(record["target_grid"])
    periodic = i04.periodicity(current["C"] - current["B"], candidate["C"] - current["B"], basis, q)
    failed = any(x["status"] == "FAIL" for x in tiles + chunks) or periodic["status"] == "FAIL"
    return {
        "status": "FAIL" if failed else "PASS_SUPPORTED_ENDPOINTS",
        "tiles": tiles,
        "chunks": chunks,
        "periodicity": periodic,
    }


def stage_record(raw, p, local, effective, final):
    s = {
        "P_raw": stats(raw),
        "P_candidate": stats(p),
        "A_local": stats(local),
        "A_effective": stats(effective),
        "C_minus_B": stats(final),
    }
    s["ratios"] = {
        "MERGE_ATTENUATION": attenuation(
            ratio(s["P_candidate"].get("mean_abs", 0), s["P_raw"].get("mean_abs", 0))
        ),
        "LOCAL_ACCEPTANCE_ATTENUATION": attenuation(
            ratio(s["A_local"].get("mean_abs", 0), s["P_candidate"].get("mean_abs", 0))
        ),
        "FINAL_EFFECTIVE_ATTENUATION": attenuation(
            ratio(s["A_effective"].get("mean_abs", 0), s["P_candidate"].get("mean_abs", 0))
        ),
        "FINAL_TO_RAW": attenuation(
            ratio(s["C_minus_B"].get("mean_abs", 0), s["P_raw"].get("mean_abs", 0))
        ),
    }
    return s


def analyze_roi(name, record, data, ps, trends, current, tensors, raw_channels):
    stage_chunks, stage_tiles = [], []
    raw_values, p_values, local_values = [], [], []
    raw_terrain, merged_terrain, raw_spec = {}, {}, {}
    raw_signed, merged_signed = [], []
    stratum_rows = []
    base_h, p_h = [], []
    for index, (chunk, d, p, trend, local, channels, raw_ch) in enumerate(
        zip(
            record["local_chunks"],
            data,
            ps,
            trends,
            current["locals"],
            tensors,
            raw_channels,
            strict=True,
        )
    ):
        valid = d["arrays"]["source_valid_mask"]
        base = d["arrays"]["B_current"]
        attrs, _ = a.derived(np.where(valid, base, np.nan), chunk["grid"])
        features = {
            key: attrs[key]
            for key in (
                "elevation",
                "slope",
                "roughness",
                "curvature",
                "tpi_local",
                "tpi_intermediate",
                "local_relief_3x3",
                "gradient",
            )
        }
        groups = i05.strata_for_chunk(name, chunk)
        stratum_rows.append(
            {
                "chunk": index,
                "groups": {
                    key: {
                        str(int(value)): {
                            "P_candidate": stats(np.where(valid & (classes == value), p, np.nan))
                        }
                        for value in np.unique(classes[np.isfinite(classes)])
                    }
                    for key, classes in groups.items()
                },
            }
        )
        r = np.concatenate([x.ravel() for _, x in d["tiles"]])
        raw_values.append(r)
        p_values.append(p.ravel())
        local_values.append(np.where(valid, local["A_local"], np.nan).ravel())
        merged_signed.append(np.where(valid, p, np.nan).ravel())
        for key, value in features.items():
            merged_terrain.setdefault(key, []).append(value.ravel())
        raw_features = {key: [] for key in features}
        raw_valid = []
        raw_strata = {key: [] for key in groups}
        for w, raw in d["tiles"]:
            region = np.s_[w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end]
            rv = valid[region]
            raw_valid.append(np.where(rv, raw, np.nan).ravel())
            for key, value in features.items():
                raw_features[key].append(value[region].ravel())
            for key, classes in groups.items():
                raw_strata[key].append(classes[region].ravel())
            tile = stage_record(
                raw,
                p[region],
                np.where(rv, local["A_local"][region], np.nan),
                map_final_footprint(
                    current["A_effective"], record["target_grid"], chunk["grid"], w
                ),
                map_final_footprint(
                    current["C"] - current["B"], record["target_grid"], chunk["grid"], w
                ),
            )
            stage_tiles.append({"chunk": index, "tile": w.index, "stages": tile})
        for key, values in raw_features.items():
            raw_terrain.setdefault(key, []).append(np.concatenate(values))
        raw_signed.append(np.concatenate(raw_valid))
        for key, values in raw_strata.items():
            v = np.concatenate(values)
            stratum_rows[-1]["groups"][key].update(
                {
                    str(int(value)): {
                        **stratum_rows[-1]["groups"][key][str(int(value))],
                        "P_raw": stats(np.where(v == value, raw_signed[-1], np.nan)),
                    }
                    for value in np.unique(v[np.isfinite(v)])
                }
            )
        for ci, key in enumerate(record["local_chunks"][index]["channel_order"]):
            if ci in (1, 2, 3, 4, 5):
                raw_spec.setdefault(key, []).append(raw_ch[ci])
                dr, dc = np.gradient(channels[ci].astype(float))
                grad = np.hypot(dr, dc)
                raw_spec.setdefault(key + "_gradient_per_pixel", []).append(
                    np.concatenate(
                        [
                            grad[
                                w.input_row_start : w.input_row_end,
                                w.input_col_start : w.input_col_end,
                            ].ravel()
                            for w, _ in d["tiles"]
                        ]
                    )
                )
        stage_chunks.append(
            {
                "chunk": index,
                "stages": stage_record(
                    r,
                    p,
                    np.where(valid, local["A_local"], np.nan),
                    map_final_footprint(
                        current["A_effective"], record["target_grid"], chunk["grid"]
                    ),
                    map_final_footprint(
                        current["C"] - current["B"], record["target_grid"], chunk["grid"]
                    ),
                ),
                "POSTGUARD_COMMON_VALID_RATIO": ratio(
                    float(np.mean(np.abs(local["A_local"][valid]))),
                    float(np.mean(np.abs(p[valid]))),
                ),
            }
        )
        base_h.append(np.where(valid, base - trend, np.nan).ravel())
        p_h.append(np.where(valid, p, np.nan).ravel())
    raw = np.concatenate(raw_values)
    p = np.concatenate(p_values)
    local = np.concatenate(local_values)
    stages = stage_record(raw, p, local, current["A_effective"], current["C"] - current["B"])
    raw_sign = np.concatenate(raw_signed)
    merged_sign = np.concatenate(merged_signed)
    terrain = {
        "P_raw": relationships(raw_sign, {k: np.concatenate(v) for k, v in raw_terrain.items()}),
        "P_candidate": relationships(
            merged_sign, {k: np.concatenate(v) for k, v in merged_terrain.items()}
        ),
        "frozen_native_strata": stratum_rows,
        "metric_grid": (
            "terrain attributes of B_current on frozen model grid, physical S"
            "02 stencils; strata remain native frozen S02"
        ),
    }
    spectral = relationships(raw_sign, {k: np.concatenate(v) for k, v in raw_spec.items()})
    highpass = paired_highpass(np.concatenate(p_h), np.concatenate(base_h))
    highpass["H_B"] = stats(np.concatenate(base_h))
    highpass["P_candidate_common_support"] = stats(np.concatenate(p_h))
    return (
        {"stages": stages, "chunks": stage_chunks, "tiles": stage_tiles},
        terrain,
        spectral,
        highpass,
        {
            "P_raw": raw,
            "P_candidate": p,
            "A_local": local,
            "A_effective": current["A_effective"].ravel(),
            "C_minus_B": (current["C"] - current["B"]).ravel(),
            "H_B": np.concatenate(base_h),
        },
    )


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output-dir must be under workspace diagnostics")
    if (out / "composition_definitions.json").exists():
        parser.error("output results exist; refusing overwrite")
    if not (out / "manifest_before.json").exists():
        parser.error("requires preserved clean published baseline manifest before diagnostics")
    before = a.read(out / "manifest_before.json")
    if before["git"]["HEAD"] != EXPECTED or a.refs() != before["git"]:
        parser.error("productive baseline refs mismatch")
    changed = [p["path"] for p in before["protected_files"] if a.sha(p["path"]) != p["sha256"]]
    if changed:
        parser.error("protected baseline files changed")
    software = scientific_libraries(out)
    a.write(out / "composition_definitions.json", definitions())
    a.write(out / "software.json", software)
    a.torch.set_num_threads(1)
    a.torch.set_num_interop_threads(1)
    a.torch.manual_seed(42)
    checkpoint = checkpoint_contract(out)
    training_contract(out, before)
    stages, terrain, spectral, hb, properties, input_rows = [], [], [], [], [], []
    common_model_values = []
    global_stages = {
        key: [] for key in ("P_raw", "P_candidate", "A_local", "A_effective", "C_minus_B", "H_B")
    }
    input_global = {
        key: [] for key in ("dem_base", "red", "green", "blue", "nir", "ndvi", "nodata_mask")
    }
    names = [s["name"] for s in a.read(i04.BASE / "roi_manifest.json")["ROIs"]]
    exact = []
    for name in names:
        print("C0 replay + amplitude/relationships/highpass: " + name, flush=True)
        record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
        i04.authenticate(record)
        data = i04.load_chunks(record, a.I06 / ("roi_" + name))
        tensors, raw_channels = tile_tensor(record, data)
        ps, trends, cancel = [], [], []
        for index, d in enumerate(data):
            p, weighted_abs, rejected = production_merge(d)
            with np.load(I05 / f"{name}_chunk_{index:05d}_baseline.npz") as archive:
                if not np.array_equal(p, archive["P_candidate"]):
                    raise ValueError("productive P differs from frozen I05")
            if rejected:
                raise ValueError("unexpected threshold activity")
            trend = gaussian(d["arrays"]["B_current"])
            if not np.array_equal(trend, gaussian(d["arrays"]["B_current"])):
                raise ValueError("Gaussian not deterministic")
            ps.append(p)
            trends.append(trend)
            valid = d["arrays"]["source_valid_mask"]
            common_model_values.append(np.where(valid, p, np.nan).ravel())
            cancel.append(
                {
                    "chunk": index,
                    "paired_cancellation_ratio": ratio(
                        float(np.mean(np.abs(p[valid]))), float(np.mean(weighted_abs[valid]))
                    ),
                    "valid_fill_B": stats(d["arrays"]["B_current"][~valid]),
                    "H_B_strict_20px": stats(
                        (d["arrays"]["B_current"] - trend)[i04.complete_footprint(valid, 20, 20)]
                    ),
                }
            )
            for ci, key in enumerate(record["local_chunks"][index]["channel_order"]):
                input_global[key].append(raw_channels[index][ci])
            with (out / f"{name}_chunk_{index:05d}.npz").open("xb") as stream:
                np.savez_compressed(stream, P_candidate=p, T5_B=trend)
        c0 = compose(name, record, data, ps, trends, "C0", out / "C0" / name)
        gate = integrity(name, c0)
        if not gate["baseline_array_exact"] or gate["status"] != "PASS":
            raise ValueError("C0 does not exactly reconstruct I05")
        with (out / f"{name}_baseline_arrays.npz").open("xb") as stream:
            np.savez_compressed(
                stream,
                **{k: c0[k] for k in ("C", "B", "U", "A_effective", "P_final_weighted", "valid")},
            )
        s, t, sp, h, arrays = analyze_roi(name, record, data, ps, trends, c0, tensors, raw_channels)
        s.update(ROI=name, matched_cancellation=cancel)
        stages.append(s)
        terrain.append({"ROI": name, **t})
        spectral.append({"ROI": name, "relationships": sp})
        hb.append({"ROI": name, **h})
        for key, value in arrays.items():
            global_stages[key].append(value)
        valid = c0["valid"]
        basis, _ = a.physical_geometry(record["target_grid"])
        # Native local high-pass output descriptor, weighted P on final grid.
        p_final = np.where(valid, c0["P_final_weighted"], np.nan)
        base_fill = np.where(valid, c0["B"], 0)
        props = highpass_properties(p_final, base_fill, valid, basis)
        properties.append({"ROI": name, **props})
        input_rows.append(
            {
                "ROI": name,
                "channels": {
                    key: {
                        "dtype": "float32 delivered to network",
                        "statistics": stats(np.concatenate([r[ci] for r in raw_channels])),
                    }
                    for ci, key in enumerate(record["local_chunks"][0]["channel_order"])
                },
            }
        )
        exact.append({"ROI": name, "P_candidate_exact": True, "C0_array_exact": True, "A": gate})
    global_arrays = {k: np.concatenate(v) for k, v in global_stages.items()}
    global_common_model = np.concatenate(common_model_values)
    postguard_ratio = ratio(
        stats(global_arrays["A_local"])["mean_abs"], stats(global_common_model)["mean_abs"]
    )
    if postguard_ratio != 1.0:
        raise ValueError("postguard unexpectedly attenuates frozen normal predictions")
    global_summary = stage_record(
        *(global_arrays[k] for k in ("P_raw", "P_candidate", "A_local", "A_effective", "C_minus_B"))
    )
    a.write(
        out / "residual_stage_magnitude.json",
        {
            "global": global_summary,
            "ROIs": stages,
            "units": "raw output units unresolved; pipeline interprets them as meters",
            "supports": (
                "raw repeated tile footprints; P local chunk pixels; A_local comm"
                "on DEM-valid; final unique valid pixels; stage ratios descriptiv"
                "e, not all paired"
            ),
        },
    )
    a.write(
        out / "stage_attenuation.json",
        {
            "global": global_summary["ratios"],
            "POSTGUARD_COMMON_VALID_RATIO": postguard_ratio,
            "raw_to_merged_is_unpaired": True,
            "ROIs": [
                {
                    "ROI": s["ROI"],
                    "ratios": s["stages"]["ratios"],
                    "matched_cancellation": s["matched_cancellation"],
                }
                for s in stages
            ],
        },
    )
    a.write(out / "terrain_relationships.json", {"ROIs": terrain, "accuracy_claim": False})
    spectral_observed = sum(
        any(
            abs(v["signed"]["Spearman"] or 0) >= 0.30
            for key, v in r["relationships"].items()
            if "gradient" not in key
        )
        for r in spectral
    )
    spectral_weak = any(
        abs(v["signed"]["Spearman"] or 0) >= 0.10
        for r in spectral
        for key, v in r["relationships"].items()
        if "gradient" not in key
    )
    a.write(
        out / "spectral_relationships.json",
        {
            "ROIs": spectral,
            "SPECTRAL_RESPONSE": "OBSERVED"
            if spectral_observed >= 3
            else "WEAK"
            if spectral_weak
            else "NOT_DEMONSTRATED",
            "interpretation": (
                "association on fixed inputs, never causal feature importance; I0"
                "7 numerical-domain interventions reused separately"
            ),
        },
    )
    a.write(
        out / "input_domain_contract.json",
        {
            "ROIs": input_rows,
            "global_repeated_forward_support": {
                k: {"dtype": "float32", "statistics": stats(np.concatenate(v))}
                for k, v in input_global.items()
            },
            "notebook_comparison": {
                "DEM": (
                    "current Fathom versus documentary SRTM; metric convention plausi"
                    "ble, not authenticated training units"
                ),
                "RGB_NIR": (
                    "current physical reflectance scaling 0.0001; notebook read DN-li"
                    "ke without scaling"
                ),
                "NDVI": (
                    "common floating scalar may algebraically cancel; dtype/offset/in"
                    "valid behavior not authenticated"
                ),
                "mask": "current 1 DEM-valid; notebook 1 DEM-invalid",
            },
            "inputs_modified": False,
        },
    )
    a.write(
        out / "base_highpass_analysis.json",
        {
            "ROIs": hb,
            "global_H_B": stats(global_arrays["H_B"]),
            "global_HIGH_PASS_TO_MODEL_RATIO": ratio(
                stats(global_arrays["H_B"])["mean_abs"], global_summary["P_candidate"]["mean_abs"]
            ),
            "zero_H_B_denominator": "ratios null for flat ocean, never infinity/zero fabricated",
        },
    )
    n_supported = sum(p["properties_met"] == 3 for p in properties)
    n_weak = sum(p["properties_met"] >= 2 for p in properties)
    hp_status = (
        "SUPPORTED" if n_supported >= 6 else "WEAKLY_SUPPORTED" if n_weak >= 6 else "NOT_SUPPORTED"
    )
    a.write(
        out / "highpass_semantics.json",
        {
            "ROIs": properties,
            "HIGH_PASS_LIKE_OUTPUT": hp_status,
            "properties_all_three_ROIs": n_supported,
            "properties_at_least_two_ROIs": n_weak,
            "checkpoint_provenance_inferred": False,
        },
    )
    a.write(
        out / "baseline_reconstruction_exact.json", {"BASELINE_REMERGE_EXACT": True, "ROIs": exact}
    )
    # Every baseline/high-pass characterization is complete before C1/C2 execution.
    scorecards, geoms, hydros, seams, lfs = [], [], [], [], []
    for name in names:
        print("C0/C1/C2 structural counterfactuals: " + name, flush=True)
        record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
        data = i04.load_chunks(record, a.I06 / ("roi_" + name))
        ps, trends = [], []
        for index in range(len(data)):
            with np.load(out / f"{name}_chunk_{index:05d}.npz") as archive:
                ps.append(archive["P_candidate"])
                trends.append(archive["T5_B"])
        c0 = compose(name, record, data, ps, trends, "C0", out / "C0_repeat" / name)
        basis, _ = a.physical_geometry(record["target_grid"])
        for label in IDS:
            product = (
                c0
                if label == "C0"
                else compose(name, record, data, ps, trends, label, out / label / name)
            )
            repeated = compose(
                name, record, data, ps, trends, label, out / (label + "_determinism") / name
            )
            deterministic = all(
                np.array_equal(product[k], repeated[k], equal_nan=True)
                for k in ("C", "B", "U", "A_effective", "valid")
            )
            if not deterministic:
                raise ValueError("composition replay non-deterministic")
            gate = integrity(name, product)
            geom, hydro = compare_structure(c0, product, record["target_grid"], 0.01)
            seam = stitching(record, data, c0, product)
            freq = {
                "surface": spectrum(product["C"], basis),
                "C_minus_B": spectrum(product["C"] - product["B"], basis),
            }
            trend_final = gaussian(np.where(product["valid"], product["B"], 0))
            row = {
                "ROI": name,
                "composition": label,
                "A": gate,
                "D": geom["status"],
                "E": hydro["status"],
                "F": seam["status"],
                "C_minus_B": stats(product["C"] - product["B"]),
                "C_minus_T5_B": stats(product["C"] - trend_final),
                "candidate_minus_C0": stats(product["C"] - c0["C"]),
                "PSD": freq,
                "deterministic_exact": deterministic,
                "ocean_proxy": name == "ocean_core",
                "outer_edge_change": a.outer_metrics(product["C"] - c0["C"]),
                "invalid_edge_change": a.invalid_edge_metrics(
                    product["C"] - c0["C"], product["valid"]
                ),
            }
            scorecards.append(row)
            geoms.append({"ROI": name, "composition": label, **geom})
            hydros.append({"ROI": name, "composition": label, **hydro})
            seams.append({"ROI": name, "composition": label, **seam})
            lfs.append(
                {
                    "ROI": name,
                    "composition": label,
                    "scales": {str(s): low_frequency(product, s) for s in (5, 10, 20)},
                }
            )
    a.write(out / "composition_scorecard.json", {"rows": scorecards, "truth_reference": None})
    a.write(out / "geomorphology.json", {"rows": geoms})
    a.write(out / "hydrology.json", {"rows": hydros})
    a.write(out / "stitching.json", {"rows": seams})
    a.write(
        out / "low_frequency_drift.json",
        {"rows": lfs, "quality_ranking_from_smaller_LF_delta": False},
    )
    c1 = [r for r in scorecards if r["composition"] == "C1"]
    decision = {
        "RAW_MEAN_ABS": global_summary["P_raw"]["mean_abs"],
        "MERGED_MEAN_ABS": global_summary["P_candidate"]["mean_abs"],
        "EFFECTIVE_MEAN_ABS": global_summary["A_effective"]["mean_abs"],
        "MERGE_ATTENUATION": global_summary["ratios"]["MERGE_ATTENUATION"],
        "POSTGUARD_ATTENUATION": postguard_ratio,
        "FINAL_ATTENUATION": global_summary["ratios"]["FINAL_EFFECTIVE_ATTENUATION"],
        "CHECKPOINT_OUTPUT_UNIT": checkpoint["CHECKPOINT_OUTPUT_UNIT"],
        "CHECKPOINT_TARGET_SEMANTICS": checkpoint["CHECKPOINT_TARGET_SEMANTICS"],
        "HIGH_PASS_B_MEAN_ABS": stats(global_arrays["H_B"])["mean_abs"],
        "MODEL_TO_BASE_HIGHPASS_RATIO": ratio(
            global_summary["P_candidate"]["mean_abs"], stats(global_arrays["H_B"])["mean_abs"]
        ),
        "HIGH_PASS_LIKE_OUTPUT": hp_status,
        "NOTEBOOK_COMPOSITION_STATUS": "REJECT_COUNTERFACTUAL_MATERIAL_CHANGE"
        if any(r["D"] != "PASS" or r["E"] == "FAIL" or r["F"] == "FAIL" for r in c1)
        else "REQUIRES_FURTHER_VALIDATION_UNAUTHENTICATED",
        "GAIN_ABLATION": "NOT_AUTHORIZED",
        "GAIN_SOURCE": None,
        "COMPOSITION_DECISION": "KEEP_CURRENT_B_PLUS_P",
        "SMALL_RESIDUAL_ORIGIN": "MODEL_FORWARD_ON_CURRENT_INPUT_DOMAIN",
        "PRODUCTION_CHANGE": False,
        "GATE_A": "PASS_ALL_COMPOSITIONS"
        if all(r["A"]["status"] == "PASS" for r in scorecards)
        else "CANDIDATE_FAILURE",
        "GATE_D": {"C0": "PASS", "C1": [r["ROI"] for r in c1 if r["D"] != "PASS"]},
        "GATE_E": {"C0": "PASS", "C1": [r["ROI"] for r in c1 if r["E"] == "FAIL"]},
        "GATE_F": {
            "C0": "PASS_SUPPORTED_ENDPOINTS",
            "C1": [r["ROI"] for r in c1 if r["F"] == "FAIL"],
        },
        "DETERMINISM": "EXACT_OFFLINE_REPLAY",
        "NEXT_STAGE": "SPECTRAL_INPUT_DOMAIN_ABLATION",
        "next_stage_started": False,
        "CLAIM_SCOPE": "DIAGNOSTIC_CAUSAL_LOCALIZATION_AND_STRUCTURAL_COUNTERFACTUALS_ONLY",
        "new_forwards": 0,
        "holdout_consumed": False,
        "hypotheses": {
            "H1": "small numerical raw output observed conditional on current inputs",
            "H2": "UNRESOLVED: no authenticated output unit or inverse scale",
            "H3": "documentary highpass/trend formula, checkpoint linkage NOT_AUTHENTICATED",
            "H4": (
                "documentary spectral scale mismatch, I07 sensitivity reused; cau"
                "sal source of weak amplitude not established"
            ),
        },
    }
    a.write(out / "decision.json", decision)
    a.write(
        out / "compute.json",
        {
            "analysis_wall_seconds": time.perf_counter() - started,
            "memory": a.memory(),
            "new_forwards": 0,
            "training_runs": 0,
            "production_change": False,
            "production_runtime_comparison": "NOT_APPLICABLE_DIAGNOSTIC_ONLY",
        },
    )
    changed = [p["path"] for p in before["protected_files"] if a.sha(p["path"]) != p["sha256"]]
    a.write(
        out / "analysis_manifest_after.json",
        {
            "finished_utc": a.now(),
            "git": a.refs(),
            "protected_changed": changed,
            "preservation_pass": not changed and a.refs() == before["git"],
            "checkpoint": a.identity(ROOT / "models/deepdem_model.ckpt"),
            "script": a.identity(__file__),
            "new_forwards": 0,
            "memory": a.memory(),
        },
    )
    if changed:
        raise ValueError("preservation failed")
    print(json.dumps(decision, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
