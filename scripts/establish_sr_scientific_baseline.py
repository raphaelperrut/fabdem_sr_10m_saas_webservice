#!/usr/bin/env python3
"""Freeze S02 scientific diagnostics from authenticated I06 captures; no production writes.

Offline: no STAC requests, new references, training, or candidate selection. All
resampling is explicit in resampling.json. Existing output directories are refused.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

os.environ["GDAL_PAM_ENABLED"] = "NO"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["GDAL_NUM_THREADS"] = "1"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import torch  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.warp import reproject  # noqa: E402
from rasterio.windows import Window, from_bounds  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dtm_sr.application.processing.tiling import (  # noqa: E402
    TileMergeStrategy,
    TileWindow,
    _finalize_merge,
    _merge_tile_output,
)
from dtm_sr.domain import GridSpec  # noqa: E402
from dtm_sr.infrastructure.raster.real_input_alignment import (  # noqa: E402
    _read_preprocessed_fabdem_band,
)
from dtm_sr.infrastructure.raster.sr_controlled_replay_diagnostics import (  # noqa: E402
    captured_tensor_replay,
    load_captured_tensor,
)
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import (  # noqa: E402
    SourceTerrain,
    classify_terrain,
    physical_basis,
    terrain_attributes,
)
from dtm_sr.ml.pytorch_model_runner import (  # noqa: E402
    PyTorchModelRunner,
    PyTorchModelRunnerConfig,
)

EXPECTED = "a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4"
PROTECTED = "dd292f0060d234f19fc1a9ac9302231aac763d01"
CHECKPOINT = "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd"
I06 = ROOT / "outputs/diagnostics/S01-I06-controlled-replay"
RASTER = {".tif", ".tiff", ".vrt", ".img", ".asc", ".dem"}
DATA = RASTER | {".gpkg", ".shp", ".geojson", ".las", ".laz", ".h5", ".hdf5", ".nc", ".csv"}
SKIP = {".git", ".venv", "node_modules", "__pycache__", "archived_git_objects"}


def now():
    return datetime.now(UTC).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    serialized = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(serialized)
        stream.write("\n")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": sha(path), "bytes": path.stat().st_size}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def refs():
    return {
        "branch": git("branch", "--show-current"),
        **{
            r: git("rev-parse", r)
            for r in ("HEAD", "origin/feature/hydrology-sr-v1.1", "main", "v1.0.0^{}")
        },
    }


def stats(values):
    x = np.asarray(values, dtype=np.float64).ravel()
    nonfinite = int((~np.isfinite(x)).sum())
    x = x[np.isfinite(x)]
    if not x.size:
        return {"n": 0, "nonfinite_excluded": nonfinite}
    q = np.percentile(x, [1, 5, 50, 95, 99])
    result = dict(zip(("P01", "P05", "P50", "P95", "P99"), map(float, q), strict=True))
    return {
        "n": int(x.size),
        "nonfinite_excluded": nonfinite,
        "mean": float(x.mean()),
        "mean_abs": float(np.abs(x).mean()),
        "std": float(x.std()),
        "rms": float(np.sqrt(np.mean(x * x))),
        "min": float(x.min()),
        "max": float(x.max()),
        "max_abs": float(np.abs(x).max()),
        "NMAD": float(1.4826 * np.median(np.abs(x - np.median(x)))),
        "positive_fraction": float((x > 0).mean()),
        "negative_fraction": float((x < 0).mean()),
        "zero_fraction": float((x == 0).mean()),
        "exceedance_fraction_m": {
            str(t): float((np.abs(x) > t).mean()) for t in (0.25, 0.5, 1, 2, 5, 10)
        },
        **result,
    }


def corr(x, y):
    valid = np.isfinite(x) & np.isfinite(y)
    a, b = np.asarray(x)[valid], np.asarray(y)[valid]
    if a.size < 3 or a.std() == 0 or b.std() == 0:
        return {"n": int(a.size), "pearson": None, "status": "UNDEFINED_CONSTANT_OR_EMPTY"}
    return {"n": int(a.size), "pearson": float(np.corrcoef(a, b)[0, 1])}


def bands(path):
    with rasterio.open(path) as src:
        return {k: src.read(i + 1).astype(np.float64) for i, k in enumerate(src.descriptions)}


def grid_obj(values):
    return GridSpec(
        **{
            **values,
            "transform": tuple(values["transform"]),
            "resolution": tuple(values["resolution"]),
        }
    )


def classify_path(path, source, comparator, historical):
    s = str(path).lower()
    if path == source or "native_source_window" in s or "_fabdem_v1" in s:
        return "SOURCE_DEM", "SOURCE_INPUT_NOT_TRUTH"
    if path == comparator:
        return "INTERPOLATION_BASELINE", "COMPARATOR_ONLY"
    if path == historical or "s01-i08" in s:
        return "HISTORICAL_ARTIFACT", "HISTORICAL_ARTIFACT_NOT_TRUTH"
    if "current_sr.tif" in s or "real_pipeline_chunks" in s:
        return "SR_OUTPUT", "PIPELINE_OUTPUT_NOT_TRUTH"
    if any(
        v in s
        for v in ("fill", "noflow", "drn_", "flowacc", "d8pointer", "extractstream", "breach")
    ):
        return "ANCILLARY_DATA", "DERIVED_HYDROLOGY_NOT_TRUTH"
    if "stages_" in s or "diagnostic" in s or "tests" in path.parts:
        return "ANCILLARY_DATA", "DIAGNOSTIC_OR_SYNTHETIC_NOT_TRUTH"
    if "sr_10m" in s or "sr10m" in s or "sr_11m" in s or "fabdem_10m" in s:
        return "HISTORICAL_ARTIFACT", "HISTORICAL_ARTIFACT_NOT_TRUTH"
    return "UNKNOWN", "UNVALIDATED_NOT_TRUTH"


def inventory(roots, output, inputs):
    found, access = set(), []
    for root in roots:
        root = Path(root)
        access.append({"root": str(root), "exists": root.exists()})
        if not root.exists():
            continue
        for directory, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and Path(directory) / d != output)
            for name in files:
                p = (Path(directory) / name).resolve()
                if p.suffix.lower() in DATA:
                    found.add(p)
    records = []
    for i, path in enumerate(sorted(found)):
        if i % 75 == 0:
            print(f"inventory {i}/{len(found)}", flush=True)
        record = identity(path)
        category, classification = classify_path(path, *inputs)
        record.update(
            category=category,
            classification=classification,
            origin="local existing file; path is not proof of provenance",
            nominal_original_resolution=None,
            epoch=None,
            vertical_unit=None,
            provenance_quality="not independently validated",
        )
        record["pipeline_relation"] = {
            "SOURCE_DEM": "input elevation; not an independent target",
            "SR_OUTPUT": "SR output/cached chunk; only I06 current_sr belongs to frozen scorecard",
            "INTERPOLATION_BASELINE": "existing interpolation comparator, never truth",
            "HISTORICAL_ARTIFACT": "historical spatial/technical evidence only",
            "ANCILLARY_DATA": "diagnostic, synthetic or derived auxiliary data",
            "UNKNOWN": "relationship not authenticated",
        }[category]
        if path.is_relative_to(I06):
            record["generation_run"] = "I06 capture 2026-10-08; source epoch not established"
            record["origin"] = "instrumented unchanged current pipeline; see I06 replay manifest"
            if path.name == "current_sr.tif":
                record["vertical_unit"] = "meter in pipeline operational convention"
        if path.suffix.lower() in RASTER:
            try:
                with rasterio.open(path) as ds:
                    record.update(
                        crs=str(ds.crs),
                        transform=list(ds.transform)[:6],
                        width=ds.width,
                        height=ds.height,
                        resolution=list(ds.res),
                        bounds=list(ds.bounds),
                        dtype=list(ds.dtypes),
                        nodata=(
                            str(ds.nodata)
                            if ds.nodata is not None and not math.isfinite(ds.nodata)
                            else ds.nodata
                        ),
                        scales=list(ds.scales),
                        offsets=list(ds.offsets),
                        units=list(ds.units),
                        bands=list(ds.descriptions),
                        mask_flags=[[v.name for v in f] for f in ds.mask_flag_enums],
                    )
                if path == inputs[0]:
                    record.update(
                        vertical_unit="meter only after explicit factor 0.01",
                        origin="Fathom mosaic supplied to S01, acquisition epoch unknown",
                        nominal_original_resolution="declared ~30 m; grid 32.1342873857 units",
                    )
            except (OSError, ValueError, rasterio.errors.RasterioError) as exc:
                record["metadata_error"] = str(exc)
        else:
            record["metadata_status"] = "non-raster; no valid elevation reference provenance"
        records.append(record)
    return {
        "roots": access,
        "records": records,
        "counts": dict(Counter(r["category"] for r in records)),
        "INDEPENDENT_ELEVATION_REFERENCE": "NOT_AVAILABLE",
        "scope": (
            "existing workspace and all seven known I08 roots; not a whole-machine or cloud search"
        ),
    }


def physical_geometry(grid):
    transform = Affine(*grid["transform"])
    basis = physical_basis(grid["crs"], transform, grid["width"] / 2, grid["height"] / 2)
    variation = max(
        float(
            np.linalg.norm(physical_basis(grid["crs"], transform, c, r) - basis)
            / np.linalg.norm(basis)
        )
        for c, r in ((0, 0), (grid["width"], grid["height"]))
    )
    if variation > 0.01:
        raise ValueError("Physical metric varies >1%; subdivision required")
    return basis, variation


def derived(z, grid):
    basis, variation = physical_geometry(grid)
    a = terrain_attributes(z, basis, (90, 300))
    dr, dc = np.gradient(z)
    inv = np.linalg.inv(basis)
    east, north = inv[0, 0] * dc + inv[1, 0] * dr, inv[0, 1] * dc + inv[1, 1] * dr
    aspect = np.degrees(np.arctan2(-east, -north)) % 360
    aspect[~np.isfinite(a["slope"])] = np.nan
    a["aspect"] = aspect
    a["gradient"] = np.hypot(east, north)
    # 3x3 local relief, complete valid stencil only, no padding inventions.
    patches = np.lib.stride_tricks.sliding_window_view(z, (3, 3))
    relief = np.full(z.shape, np.nan)
    relief[1:-1, 1:-1] = patches.max(axis=(-2, -1)) - patches.min(axis=(-2, -1))
    a["local_relief_3x3"] = relief
    return a, {"basis_m": basis.tolist(), "max_relative_variation": variation}


def hydro(z, quantum=0.01):
    # Only fully supported 3x3 cells: no routing, no filled surface used as truth.
    patch = np.lib.stride_tricks.sliding_window_view(z, (3, 3))
    v = np.isfinite(patch).all(axis=(-2, -1))
    center = z[1:-1, 1:-1]
    neighbors = patch.reshape(*center.shape, 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    drop = center - neighbors.min(axis=-1)
    pit_depth = neighbors.min(axis=-1) - center
    n = int(v.sum())
    return {
        "classification": "HYDROLOGIC_CONSISTENCY",
        "n": n,
        "strict_local_pit_cells": int((v & (pit_depth > 0)).sum()),
        "pit_cells_gt_quantum": int((v & (pit_depth > quantum)).sum()),
        "pit_depth_to_lowest_neighbor_m": stats(pit_depth[v & (pit_depth > 0)]),
        "strict_downslope_fraction": float((drop[v] > 0).mean()) if n else None,
        "downslope_gt_quantum_fraction": float((drop[v] > quantum).mean()) if n else None,
        "flat_3x3_range_le_quantum_fraction": float(
            ((patch.max(axis=(-2, -1)) - patch.min(axis=(-2, -1)))[v] <= quantum).mean()
        )
        if n
        else None,
        "depression_count_depth_volume": "UNAVAILABLE_NO_VALIDATED_FILL_ENGINE",
        "D8_Dinf_accumulation_connectivity": "UNAVAILABLE_NO_MATCHED_CURRENT_INFRASTRUCTURE",
    }


def frequencies(z, basis):
    # Full valid rows/columns only: no zero filling across NoData.
    spectra = {}
    for name, a, spacing in (
        ("x", z, np.linalg.norm(basis[:, 0])),
        ("y", z.T, np.linalg.norm(basis[:, 1])),
    ):
        a = a[np.isfinite(a).all(axis=1)]
        if not a.size:
            spectra[name] = {"status": "NO_COMPLETE_TRANSECT"}
            continue
        n = a.shape[1]
        t = np.arange(n) - (n - 1) / 2
        a = a - a.mean(axis=1, keepdims=True)
        a -= ((a @ t) / (t @ t))[:, None] * t
        taper = np.hanning(n)
        psd = np.mean(np.abs(np.fft.rfft(a * taper, axis=1)) ** 2, axis=0) / (taper @ taper)
        f = np.fft.rfftfreq(n)
        total = float(psd[1:].sum())
        periods = {}
        for period in (16, 32, 128):
            i = int(np.argmin(np.abs(f - 1 / period)))
            periods[str(period)] = {
                "nearest_frequency_cycles_pixel": float(f[i]),
                "power_fraction": float(psd[i] / total) if total else 0.0,
            }
        spectra[name] = {
            "complete_transects": len(a),
            "spacing_m": float(spacing),
            "high_frequency_fraction_period_le_4px": float(psd[f >= 0.25].sum() / total)
            if total
            else 0.0,
            "total_detrended_energy": total,
            "periods_pixels": periods,
            "psd": psd.tolist(),
            "frequencies_cycles_pixel": f.tolist(),
        }
    pairs = np.isfinite(z[:, 1:]) & np.isfinite(z[:, :-1])
    return {
        "method": (
            "axis PSD, linear detrend, Hann, complete transects only; no radial isotropy claim"
        ),
        "axis": spectra,
        "lag1_x": corr(z[:, 1:][pairs], z[:, :-1][pairs]),
        "chunk_period": "UNRESOLVED: ROI has only two chunks, no periodic inference",
    }


def boundary_metrics(residual, coordinates, axis):
    a = residual if axis == "x" else residual.T
    # Coordinates are integer boundary indices between c-1 and c.
    coords = sorted({int(c) for c in coordinates if 2 <= c < a.shape[1] - 1})
    if not coords:
        return {"status": "NO_SUPPORTED_BOUNDARY", "n": 0}
    jump = np.abs(np.diff(a, axis=1))
    indices = np.arange(1, a.shape[1])
    distance = np.min(np.abs(indices[:, None] - np.array(coords)), axis=1)
    bins = {
        name: stats(jump[:, mask])
        for name, mask in (
            ("at", distance == 0),
            ("1_to_2", (distance >= 1) & (distance <= 2)),
            ("3_to_16_feather_context", (distance >= 3) & (distance <= 16)),
            ("17_to_32", (distance >= 17) & (distance <= 32)),
            ("interior_gt32", distance > 32),
        )
    }
    control = bins["interior_gt32"]
    excess = (
        max(0.0, bins["at"]["mean"] - control["mean"]) if control["n"] and bins["at"]["n"] else None
    )
    derivative = np.abs(a[:, np.array(coords) + 1] - 2 * a[:, coords] + a[:, np.array(coords) - 1])
    return {
        "coordinates_pixels": coords,
        "distance_distributions": bins,
        "SEAM_SCORE_m_per_pixel": excess,
        "definition": "max(0, mean abs delta residual at boundary - mean abs delta residual >32px)",
        "first_derivative_jump_m_per_pixel": stats(derivative),
        "n": bins["at"]["n"],
        "causality": "boundary association, not proof of tiling cause",
    }


def outer_metrics(residual):
    rr, cc = np.indices(residual.shape)
    h, w = residual.shape
    dist = np.minimum.reduce((rr, cc, h - 1 - rr, w - 1 - cc))
    result = {
        str(i): stats(residual[(dist >= lo) & (dist < hi)])
        for i, (lo, hi) in enumerate(((0, 1), (1, 3), (3, 17), (17, 33), (33, max(h, w))))
    }
    result["bins_pixels"] = ["0", "1-2", "3-16", "17-32", ">32"]
    return result


def invalid_edge_metrics(residual, valid):
    """Chebyshev distance bands to recorded invalid output cells, without infilling."""
    expanded = ~valid
    previous = expanded.copy()
    result = {}
    for distance in range(1, 33):
        padded = np.pad(expanded, 1, constant_values=False)
        expanded = np.lib.stride_tricks.sliding_window_view(padded, (3, 3)).any(axis=(-2, -1))
        if distance in (1, 2, 16, 32):
            result[str(distance)] = stats(residual[valid & expanded & ~previous])
            previous = expanded.copy()
    result["interior_gt32"] = stats(residual[valid & ~expanded])
    return result


def resample_roi(path, grid, method, scale=1.0, prepared=False):
    transform = Affine(*grid["transform"])
    bounds = rasterio.transform.array_bounds(grid["height"], grid["width"], transform)
    with rasterio.open(path) as src:
        if str(src.crs) != grid["crs"]:
            raise ValueError("Explicit same-CRS resampling only in this benchmark")
        win = from_bounds(*bounds, transform=src.transform)
        c, r = math.floor(win.col_off) - 3, math.floor(win.row_off) - 3
        win = Window(
            c,
            r,
            math.ceil(win.col_off + win.width) - c + 3,
            math.ceil(win.row_off + win.height) - r + 3,
        )
        raw = src.read(1, window=win, boundless=True, fill_value=np.nan, out_dtype="float32")
        valid = src.read_masks(1, window=win, boundless=True) > 0
        raw = raw * scale
        if prepared:
            raw = np.round(raw, 2)
        raw[~valid | ~np.isfinite(raw)] = np.nan
        dst = np.full((grid["height"], grid["width"]), np.nan, dtype=np.float64)
        reproject(
            raw,
            dst,
            src_transform=src.window_transform(win),
            src_crs=src.crs,
            src_nodata=np.nan,
            dst_transform=transform,
            dst_crs=grid["crs"],
            dst_nodata=np.nan,
            resampling=method,
            num_threads=1,
        )
    return dst


def memory():
    if os.name != "nt":
        return {"status": "UNAVAILABLE_NON_WINDOWS"}

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (k, ctypes.c_size_t)
            for k in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
            )
        ]

    values = Counters()
    values.cb = ctypes.sizeof(values)
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi")
    ok = psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(values), values.cb
    )
    return (
        {
            "working_set_bytes": int(values.WorkingSetSize),
            "peak_working_set_bytes_process_lifetime": int(values.PeakWorkingSetSize),
        }
        if ok
        else {"status": "UNAVAILABLE"}
    )


def self_check():
    rr, cc = np.indices((80, 80))
    z = 2.0 * cc + 3.0 * rr
    d = terrain_attributes(z, np.eye(2), (3, 10))
    assert np.allclose(d["slope"][1:-1, 1:-1], np.degrees(np.arctan(np.sqrt(13))))
    assert np.nanmax(np.abs(d["curvature"])) == 0
    h = hydro(z)
    assert h["strict_local_pit_cells"] == 0
    pit = np.zeros((9, 9))
    pit[4, 4] = -1
    assert hydro(pit)["strict_local_pit_cells"] == 1
    seam = np.zeros((80, 80))
    seam[:, 40:] = 0.2
    assert abs(boundary_metrics(seam, [40], "x")["SEAM_SCORE_m_per_pixel"] - 0.2) < 1e-12
    assert stats([1, 2, 3])["n"] == 3
    assert abs((359 - 1 + 180) % 360 - 180) == 2
    return {
        "analytic_plane": "PASS",
        "single_pit": "PASS",
        "known_step_seam": "PASS",
        "circular_aspect": "PASS",
        "finite_statistics": "PASS",
    }


def measure_roi(selection, out, runner, source_path, comparator, thresholds):
    start, cpu = time.perf_counter(), time.process_time()
    folder = I06 / ("roi_" + selection["name"])
    record = read(folder / "stage_stats.json")
    if sha(folder / "current_sr.tif") != record["final"]["output_file"]["sha256"]:
        raise ValueError("Frozen export differs from I06 output hash")
    grid = record["target_grid"]
    surfaces = bands(folder / "stages_float.tif")
    masks = bands(folder / "stages_masks.tif")
    valid = masks["output_valid_mask"] > 0
    with rasterio.open(folder / "current_sr.tif") as dataset:
        exported = dataset.read(1)
        declared_valid = dataset.read_masks(1) > 0
        if not np.array_equal(declared_valid & np.isfinite(exported), valid):
            raise ValueError("Captured export and diagnostic validity disagree")
        if not np.array_equal(exported[valid], surfaces["C_current"][valid]):
            raise ValueError("Captured export and diagnostic elevation disagree")
    base, current = (np.where(valid, surfaces[k], np.nan) for k in ("B_current", "C_current"))
    residual = current - base
    with (
        rasterio.open(source_path) as source,
        rasterio.open(folder / "current_sr.tif") as target,
    ):
        terrain_reader = SourceTerrain(source, target, 0.01, (90, 300))
        attrs = terrain_reader.read(Window(0, 0, target.width, target.height))
        terrain_method = terrain_reader.report()
    classes = classify_terrain(
        attrs,
        tuple(thresholds["curvature"]["threshold_values"]),
        tuple(thresholds["roughness"]["threshold_values"]),
        0.01,
    )
    strata = {}
    for kind, values in classes.items():
        strata[kind] = {
            str(int(k)): {
                "count": int((values == k).sum()),
                "C_minus_B": stats(residual[(values == k) & valid]),
            }
            for k in np.unique(values[np.isfinite(values)])
        }
    # Elevation classes are fixed physical intervals, never candidate quantiles.
    strata["elevation_m"] = {
        f"{lo}:{hi}": stats(
            residual[(attrs["elevation"] >= lo) & (attrs["elevation"] < hi) & valid]
        )
        for lo, hi in ((-10000, 0), (0, 50), (50, 200), (200, 500), (500, 1000), (1000, 10000))
    }
    base_a, physical = derived(base, grid)
    curr_a, _ = derived(current, grid)
    geomorphology = {}
    for k in base_a:
        if k == "elevation":
            continue
        diff = curr_a[k] - base_a[k]
        if k == "aspect":
            diff = (diff + 180) % 360 - 180
            diff[(base_a["slope"] < 2) | (curr_a["slope"] < 2)] = np.nan
        geomorphology[k] = {
            "source_resampled": stats(base_a[k]),
            "SR": stats(curr_a[k]),
            "circular_difference" if k == "aspect" else "difference": stats(diff),
        }
    basis = np.asarray(physical["basis_m"])
    # Frozen same-grid comparator, without pretending it is native independent truth.
    spline = resample_roi(comparator, grid, rasterio.enums.Resampling.bilinear)
    bilinear = resample_roi(source_path, grid, rasterio.enums.Resampling.bilinear, 0.01, True)
    sr_comparators = {
        "C_minus_B_current": stats(residual),
        "C_minus_bilinear_diagnostic": stats(current - bilinear),
        "C_minus_existing_bspline_explicitly_aligned": stats(current - spline),
        "B_current_minus_bilinear_diagnostic": stats(base - bilinear),
    }
    replay, raw, raw_features, local_stats = [], [], {}, []
    timings, local_seams, source_checks = [], [], []
    for chunk_index, chunk in enumerate(record["local_chunks"]):
        cf = folder / f"chunk_{chunk_index:05d}"
        if sha(cf / "local_stages.npz") != chunk["stage_file"]["sha256"]:
            raise ValueError("Frozen local stages differ from I06 hash")
        local = np.load(cf / "local_stages.npz", allow_pickle=False)
        cg = chunk["grid"]
        ch, cw = cg["height"], cg["width"]
        merged = [[0.0] * cw for _ in range(ch)]
        counts = [[0.0] * cw for _ in range(ch)]
        tensor_grid = np.full((7, ch, cw), np.nan, dtype=np.float32)
        covered = np.zeros((ch, cw), dtype=bool)
        input_coverage_count = np.zeros((ch, cw), dtype=np.uint16)
        lv = local["output_valid"].astype(bool)
        chunk_raw = []
        with rasterio.open(source_path) as source:
            view = SimpleNamespace(crs=cg["crs"], transform=Affine(*cg["transform"]))
            native = SourceTerrain(source, view, 0.01, (90, 300)).read(Window(0, 0, cw, ch))
        with rasterio.open(
            source_path if "source_window" not in selection else folder / "native_source_window.tif"
        ) as source:
            b, invalid = _read_preprocessed_fabdem_band(
                dataset=source, target_grid=grid_obj(cg), vertical_scale=0.01, zero_is_nodata=False
            )
        b = np.asarray(b)
        good = ~np.asarray(invalid)
        source_checks.append(
            {
                "max_abs_B_difference_m": float(np.max(np.abs(b[good] - local["B_current"][good]))),
                "valid_mask_equal": bool(np.array_equal(good, local["source_valid_mask"])),
            }
        )
        for f in [f for f in record["raw_forward_records"] if f["chunk_index"] == chunk_index]:
            # Authenticate compressed file bytes AND logical tensor before inference.
            if sha(f["file"]["path"]) != f["file"]["sha256"]:
                raise ValueError("Changed frozen tensor")
            if sha(f["raw_output_file"]["path"]) != f["raw_output_file"]["sha256"]:
                raise ValueError("Changed frozen raw output")
            tensor, _ = load_captured_tensor(Path(f["file"]["path"]), f["tensor_logical_sha256"])
            a = tensor[0]
            w = f["input_metadata"]["tile_input_window"]
            region = np.s_[
                w["input_row_start"] : w["input_row_end"], w["input_col_start"] : w["input_col_end"]
            ]
            overlap = covered[region]
            if overlap.any() and not np.array_equal(
                tensor_grid[:, region[0], region[1]][:, overlap], a[:, overlap]
            ):
                raise ValueError("Captured overlapping inputs disagree")
            tensor_grid[:, region[0], region[1]] = a
            covered[region] = True
            input_coverage_count[region] += 1
            t0 = time.perf_counter()
            first = captured_tensor_replay(f, runner)
            timings.append(time.perf_counter() - t0)
            second = captured_tensor_replay(f, runner)
            replay.append(
                {
                    "forward": f["forward_index"],
                    "chunk": chunk_index,
                    "first": first,
                    "repeat_exact": second["exact_equal"],
                }
            )
            if not first["exact_equal"] or not second["exact_equal"]:
                raise ValueError("Current model does not reproduce frozen P_raw")
            with np.load(f["raw_output_file"]["path"]) as archive:
                p = archive["P_raw"][0, 0].astype(np.float64)
            raw.append(p.ravel())
            chunk_raw.append(p.ravel())
            for i, name in enumerate(f["channel_order"]):
                raw_features.setdefault(name, [[], []])
                raw_features[name][0].append(p.ravel())
                raw_features[name][1].append(a[i].ravel())
            for name in ("slope", "roughness", "curvature"):
                raw_features.setdefault(name, [[], []])
                raw_features[name][0].append(np.where(a[6] > 0, p, np.nan).ravel())
                raw_features[name][1].append(native[name][region].ravel())
            window = TileWindow(**{**w, "index": f["forward_index"], "estimated_memory_bytes": 0})
            _merge_tile_output(merged, counts, p.tolist(), window, TileMergeStrategy.FEATHER)
        if not covered.all():
            raise ValueError("Frozen tensors do not cover chunk")
        candidate = np.asarray(_finalize_merge(merged, counts))
        if not np.array_equal(candidate, local["P_candidate"]):
            raise ValueError("Current merge differs from frozen candidate")
        local_residual = np.where(lv, local["C_current"] - local["B_current"], np.nan)
        corrections = {}
        for name in ("P_candidate", "A_local", "A_effective"):
            x = np.where(lv, local[name], np.nan)
            corrections[name] = {
                "stats": stats(x),
                "correlations": {
                    name: corr(x, tensor_grid[i]) for i, name in enumerate(chunk["channel_order"])
                },
            }
        corrections["P_raw_vs_terrain"] = "forward observations, repeated halo/chunk support"
        for name in ("P_candidate", "A_local", "A_effective"):
            corrections[name]["correlations"].update(
                {
                    k: corr(np.where(lv, local[name], np.nan), native[k])
                    for k in ("slope", "roughness", "curvature")
                }
            )
        local_stats.append(
            {
                "chunk": chunk_index,
                "corrections": corrections,
                "threshold_rejected": int(local["rejected"].sum()),
                "threshold_denominator": int((local["accepted"] | local["rejected"]).sum()),
                "spectral_masks": chunk["masks"],
                "P_raw": stats(np.concatenate(chunk_raw)),
                "overlap_C_minus_B": stats(local_residual[input_coverage_count > 1]),
                "single_coverage_C_minus_B": stats(local_residual[input_coverage_count == 1]),
                "local_invalid_to_valid_leak": int((local["source_invalid"] & lv).sum()),
            }
        )
        for axis, size in (("x", cw), ("y", ch)):
            local_seams.append(
                {
                    "chunk": chunk_index,
                    "axis": axis,
                    **boundary_metrics(local_residual, range(128, size, 128), axis),
                }
            )
        local.close()
    chunk_seams = []
    if len(record["local_chunks"]) > 1:
        # Expanded footprint borders and overlap centers are derived from saved chunk grids.
        inv = ~Affine(*grid["transform"])
        for axis in ("x", "y"):
            coords = []
            intervals = []
            for chunk in record["local_chunks"]:
                cg = chunk["grid"]
                tr = Affine(*cg["transform"])
                c0, r0 = inv * (tr.c, tr.f)
                c1, r1 = inv * (tr * (cg["width"], cg["height"]))
                lo, hi = (c0, c1) if axis == "x" else (r0, r1)
                intervals.append((min(lo, hi), max(lo, hi)))
                coords.extend((round(lo), round(hi)))
            for i, a in enumerate(intervals):
                for b in intervals[i + 1 :]:
                    if np.allclose(a, b, rtol=0, atol=1e-6):
                        # Identical y footprints do not create a y chunk boundary.
                        continue
                    lo, hi = max(a[0], b[0]), min(a[1], b[1])
                    if hi > lo:
                        coords.append(round((lo + hi) / 2))
            chunk_seams.append({"axis": axis, **boundary_metrics(residual, coords, axis)})
    raw_all = np.concatenate(raw)
    wall, process = time.perf_counter() - start, time.process_time() - cpu
    valid_zero = valid & (attrs["elevation"] == 0)
    quantum = max(0.01, float(np.spacing(np.float32(np.nanmax(np.abs(base))))) * 2)
    result = {
        "name": selection["name"],
        "grid": grid,
        "requested_bbox": selection["bounds"],
        "effective_bbox": list(
            rasterio.transform.array_bounds(
                grid["height"], grid["width"], Affine(*grid["transform"])
            )
        ),
        "selection_reason": selection["selection_method"],
        "frozen_selection": selection,
        "split": "REGRESSION_ONLY",
        "independent_reference": None,
        "native_terrain": {
            "method": terrain_method,
            "attributes": {k: stats(v) for k, v in attrs.items()},
        },
        "physical_geometry": physical,
        "strata": strata,
        "geomorphology": geomorphology,
        "comparators": sr_comparators,
        "correction": {
            "P_raw": stats(raw_all),
            "A_effective": stats(np.where(valid, surfaces["A_effective"], np.nan)),
            "C_final_minus_B_base": stats(residual),
            "local_chunks": local_stats,
            "P_raw_channel_correlations": {
                k: corr(np.concatenate(v[0]), np.concatenate(v[1])) for k, v in raw_features.items()
            },
        },
        "hydrology": {"B_current": hydro(base), "SR": hydro(current)},
        "frequency": {
            "residual": frequencies(residual, basis),
            "laplacian_energy_SR": float(np.nanmean(curr_a["curvature"] ** 2)),
            "laplacian_energy_B": float(np.nanmean(base_a["curvature"] ** 2)),
        },
        "tile_seams": local_seams,
        "chunk_seams": chunk_seams,
        "outer_edge": outer_metrics(residual),
        "invalid_edge": invalid_edge_metrics(residual, valid),
        "mask_water_zero": {
            "pixels": int(valid.size),
            "output_valid": int(valid.sum()),
            "output_invalid": int((~valid).sum()),
            "new_nonfinite_in_declared_valid": int((declared_valid & ~np.isfinite(exported)).sum()),
            "valid_source_elevation_zero": int(valid_zero.sum()),
            "C_minus_B_on_valid_zero": stats(residual[valid_zero]),
            "C_on_valid_zero": stats(current[valid_zero]),
            "valid_zero_fraction": float(valid_zero.mean()),
            "source_nodata": None,
            "water_truth": "UNAVAILABLE",
            "known_ocean_proxy": selection["name"] == "ocean_core",
            "masks": {k: int((v > 0).sum()) for k, v in masks.items()},
            "source_checks": source_checks,
            "multichunk_mask_caveat": (
                "final expected footprint preservation uses I06 captured masks; no new water mask"
            ),
        },
        "replay": replay,
        "precision_quantum_m": quantum,
        "cost": {
            "diagnostic_wall_seconds": wall,
            "diagnostic_cpu_seconds": process,
            "cpu_one_core_utilization_fraction": process / wall,
            "first_forward_replay_seconds": sum(timings),
            "replay_seconds_per_output_megapixel": sum(timings) / (valid.size / 1e6),
            "forwards_per_pipeline_pass": len(raw),
            "forwards_executed_two_repeats": 2 * len(raw),
            "tiles": len(raw),
            "chunks": len(record["local_chunks"]),
            "export_bytes": (folder / "current_sr.tif").stat().st_size,
            "memory": memory(),
            "GPU_usage": "NO_CUDA_DEVICE",
            "end_to_end_pipeline_latency": "UNAVAILABLE_OFFLINE_CAPTURE_REPLAY",
            "scope": (
                "I/O, DTO validation and replay runner; repeat two excluded from first "
                "replay timer; model preloaded"
            ),
        },
    }
    write(out / (selection["name"] + ".json"), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if out.exists():
        parser.error("output-dir exists; refusing overwrite")
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output-dir must be under workspace outputs/diagnostics")
    before = refs()
    if (
        before["branch"] != "feature/hydrology-sr-v1.1"
        or before["HEAD"] != EXPECTED
        or before["origin/feature/hydrology-sr-v1.1"] != EXPECTED
        or before["main"] != PROTECTED
        or before["v1.0.0^{}"] != PROTECTED
    ):
        parser.error("baseline git gate failed")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    np.random.seed(42)
    manifest = read(I06 / "replay_manifest.json")
    checkpoint = ROOT / "models/deepdem_model.ckpt"
    if sha(checkpoint) != CHECKPOINT:
        parser.error("checkpoint gate failed")
    out.mkdir(parents=True, exist_ok=False)
    frozen = {
        "baseline_id": "SR_BASELINE_S02_V1",
        "started_utc": now(),
        "git": before,
        "checkpoint": identity(checkpoint),
        "script": identity(__file__),
        "software": {
            "Python": platform.python_version(),
            "PyTorch": torch.__version__,
            "NumPy": np.__version__,
            "Rasterio": rasterio.__version__,
            "GDAL": rasterio.__gdal_version__,
        },
        "hardware": {
            "CPU": platform.processor(),
            "logical_CPUs": os.cpu_count(),
            "platform": platform.platform(),
            "cuda_available": torch.cuda.is_available(),
        },
        "threads": {
            "torch": torch.get_num_threads(),
            "torch_interop": torch.get_num_interop_threads(),
            **{
                k: os.environ[k]
                for k in (
                    "OMP_NUM_THREADS",
                    "MKL_NUM_THREADS",
                    "OPENBLAS_NUM_THREADS",
                    "GDAL_NUM_THREADS",
                )
            },
        },
        "seed": 42,
        "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
        "config": manifest["execution_configuration"],
        "local_pipeline_config": manifest["local_pipeline_configuration"],
        "capture_manifest": identity(I06 / "replay_manifest.json"),
        "input_paths": manifest["inputs"],
        "capture_timestamp": manifest["started_at_utc"],
        "provenance_mode": "authenticated_I06_captures_plus_current_CPU_replay_not_new_STAC_run",
        "git_status_before": git("status", "--short"),
    }
    write(out / "manifest_before.json", frozen)
    print("manifest_before written; hashing preservation inventory", flush=True)
    protected = sorted(
        {
            p
            for d in (ROOT / "outputs/diagnostics").glob("S01-*")
            for p in d.rglob("*")
            if p.is_file()
        }
    )
    protected += [ROOT / p for p in git("ls-files").splitlines() if not p.startswith(("models/",))]
    preserve = [identity(p) for p in protected]
    write(out / "preservation_before.json", preserve)
    old_code = []
    for f in manifest["git"]["code_files"]:
        p = Path(f["path"])
        if p.name in {"real_pipeline_execution.py", "chunked_executor.py"}:
            old_code.append({"path": str(p), "same_as_executed_I06": sha(p) == f["sha256"]})
    changed = git(
        "diff", "--name-only", manifest["git"]["commit"], "HEAD", "--", "src"
    ).splitlines()
    allowed = {
        "src/dtm_sr/application/workers/real_pipeline_execution.py",
        "src/dtm_sr/infrastructure/raster/chunked_executor.py",
        "src/dtm_sr/infrastructure/raster/sr_controlled_replay_diagnostics.py",
    }
    if set(changed) - allowed or not all(v["same_as_executed_I06"] for v in old_code):
        raise ValueError("Captured production code no longer matches baseline")
    write(
        out / "capture_compatibility.json",
        {
            "core_code": old_code,
            "changed_since_committed_I06_parent": changed,
            "explanation": (
                "I06 capture included uncommitted observer instrumentation whose exact "
                "two production file hashes match HEAD"
            ),
        },
    )
    inputs = tuple(
        Path(manifest["inputs"][k]["path"]).resolve() for k in ("source_dem", "baseline", "sr")
    )
    for k in ("source_dem", "baseline", "sr"):
        for f in manifest["inputs"][k]["files"]:
            if sha(f["path"]) != f["sha256"]:
                raise ValueError("I06 source/comparator bytes changed")
    roots = read(ROOT / "outputs/diagnostics/S01-I08-historical-lineage/local_inventory.json")[
        "roots"
    ]
    inv = inventory(roots, out, inputs)
    write(out / "data_inventory.json", inv)
    selections = manifest["roi_selection"]
    write(
        out / "roi_manifest.json",
        {
            "frozen_before_measurement_utc": now(),
            "ROIs": selections,
            "EVALUATION_SPLIT": "INSUFFICIENT_DATA",
            "use": "technical regression corpus; source strata macro reporting",
            "independence": (
                "moderate ROI overlaps multichunk; south controls overlap; same "
                "source/geographic region"
            ),
            "additional_ROIs": (
                "none: existing native terrain strata assessed without splitting "
                "autocorrelated tiles into independent samples"
            ),
        },
    )
    write(
        out / "resampling.json",
        {
            "B_current": (
                "captured production bilinear, source float32*0.01 then round(2), "
                "nearest validity; re-read current helper verifies every local chunk"
            ),
            "bilinear_diagnostic": (
                "same scale/round, 3 native-cell halo, GDAL bilinear onto each saved "
                "current output grid; float64 destination; not asserted identical to "
                "production"
            ),
            "existing_bspline": (
                "existing approximately 11.20588-unit grid to current 10-unit EPSG:3857"
                " grid by explicit bilinear; this additional alignment limits "
                "interpretation"
            ),
            "terrain_strata": (
                "native SourceTerrain, physical radii 90/300m rounded up, nearest "
                "native attributes only"
            ),
            "cubic_new": (
                "UNAVAILABLE_NOT_ADDED; use existing labelled B-spline comparator with "
                "unverified generating parameters"
            ),
            "no_silent_resampling": True,
        },
    )
    write(out / "analytic_checks.json", self_check())
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig(
            checkpoint_path=checkpoint, device="cpu", architecture="deepdem-smp-unet-resnet34"
        )
    )
    model_start = time.perf_counter()
    runner._load_model()
    load_seconds = time.perf_counter() - model_start
    thresholds = read(I06 / "roi_ocean_core/stage_stats.json")["terrain"]["thresholds"]
    write(out / "terrain_thresholds.json", thresholds)
    results = []
    for selection in selections:
        print("measuring " + selection["name"], flush=True)
        results.append(measure_roi(selection, out, runner, inputs[0], inputs[1], thresholds))
    scorecard = []
    for r in results:
        q = r["precision_quantum_m"]
        scorecard.append(
            {
                "ROI": r["name"],
                "valid_pixels": r["mask_water_zero"]["output_valid"],
                "C_minus_B": r["comparators"]["C_minus_B_current"],
                "tile_seams": r["tile_seams"],
                "chunk_seams": r["chunk_seams"],
                "cost": r["cost"],
                "gates_numeric": {
                    "precision_m": q,
                    "max_abs_final_correction_preservation_m": r["comparators"][
                        "C_minus_B_current"
                    ]["max_abs"]
                    + q,
                    "seam_allowance_m_per_pixel": 2 * q,
                    "severe_stratum_change_allowance_mean_abs_m": q,
                    "water_mean_abs_ceiling_m": r["mask_water_zero"]["C_on_valid_zero"].get(
                        "mean_abs", 0
                    )
                    + q,
                },
                "altimetry_accuracy": "UNAVAILABLE_NO_INDEPENDENT_REFERENCE",
            }
        )
    write(
        out / "scorecard.json",
        {
            "baseline": "SR_BASELINE_S02_V1",
            "ROIs": scorecard,
            "quality_main_gate": (
                "NOT_ASSESSABLE; absolute scientific improvement blocked until "
                "independent reference or preregistered external endpoint"
            ),
            "aggregation": (
                "report every ROI and fixed stratum; water/zero separately; equal ROI "
                "descriptive macro only, never independent-sample CI"
            ),
            "model_preload_seconds": load_seconds,
        },
    )
    # Full rehash of previous stages and all tracked content, no metadata-only shortcut.
    changed_protected = [f["path"] for f in preserve if sha(f["path"]) != f["sha256"]]
    changed_inputs = [r["path"] for r in inv["records"] if sha(r["path"]) != r["sha256"]]
    after = {
        "finished_utc": now(),
        "git": refs(),
        "checkpoint": identity(checkpoint),
        "protected_files_count": len(preserve),
        "protected_changed": changed_protected,
        "inventory_changed": changed_inputs,
        "git_status_after": git("status", "--short"),
        "outputs": [identity(p) for p in sorted(out.iterdir()) if p.is_file()],
    }
    after["preservation_pass"] = (
        not changed_protected
        and not changed_inputs
        and refs() == before
        and after["checkpoint"]["sha256"] == CHECKPOINT
    )
    write(out / "manifest_after.json", after)
    lines = [
        "# SR_BASELINE_S02_V1 — measured scorecard",
        "",
        "No independent elevation truth; all differences below are diagnostic.",
        "",
        "| ROI | valid pixels | mean abs C-B (m) | max abs C-B (m) | forward replay (s) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in results:
        s = r["comparators"]["C_minus_B_current"]
        lines.append(
            f"| {r['name']} | {s['n']} | {s['mean_abs']:.9f} | {s['max_abs']:.9f} | "
            f"{r['cost']['first_forward_replay_seconds']:.3f} |"
        )
    lines.extend(
        [
            "",
            f"Preservation: {after['preservation_pass']}",
            "",
            "Details: per-ROI JSON, scorecard.json, roi_manifest.json, data_inventory.json, "
            "manifests and resampling.json.",
        ]
    )
    (out / "benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not after["preservation_pass"]:
        raise ValueError("Preservation failed")
    print(f"completed {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
