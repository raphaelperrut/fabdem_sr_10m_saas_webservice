"""Observe the real current pipeline; never reconstruct a historical forward."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import rasterio
from affine import Affine
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.warp import reproject
from rasterio.windows import Window

from dtm_sr.application.model_contracts import load_default_input_schema
from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel
from dtm_sr.application.workers.real_pipeline_execution import (
    RealPipelineExecutionConfig,
    RealPipelineExecutionRequest,
    finalize_residual_model_output,
)
from dtm_sr.domain import AreaOfInterest, GridSpec
from dtm_sr.infrastructure.raster.cog_exporter import CogExporter
from dtm_sr.infrastructure.raster.sr_base_sensitivity_diagnostics import markdown_table
from dtm_sr.infrastructure.raster.sr_decomposition_diagnostics import (
    ComponentStatistics,
    StreamingCorrelation,
)
from dtm_sr.infrastructure.raster.sr_diagnostics import _grid, _identity, windows
from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import LABELS
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import file_identity
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import SourceTerrain, classify_terrain
from dtm_sr.interfaces.local_pipeline import RealLocalPipelineConfig, _build_default_executor

REPLAY_STATUS = "exact_current_pipeline_replay"
LIMITATIONS = (
    "Current replay is not a historical reconstruction; Sentinel/grids/chunks can differ.",
    "ROIs do not establish global statistics or causal terrain effects.",
    "Failure to reproduce an artifact does not prove it never occurred.",
    "P_raw observations include repeated halo pixels and are not automatically applied.",
    "The pipeline treats raw network numbers as meters; training target units remain unproved.",
    "External B-spline is not truth; no altimetric accuracy or hydrologic quality conclusion.",
)


def grid_dict(grid: GridSpec) -> dict[str, Any]:
    return asdict(grid)


def grid_view(grid: GridSpec) -> Any:
    return SimpleNamespace(crs=grid.crs, transform=Affine(*grid.transform))


def json_metadata_default(value: Any) -> Any:
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Unexpected diagnostic metadata type: {type(value).__name__}")


def write_json(path: Path, payload: Any, *, exclusive: bool = True) -> None:
    with path.open("x" if exclusive else "w", encoding="utf-8") as stream:
        json.dump(
            payload,
            stream,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
            default=json_metadata_default,
        )
        stream.write("\n")


def tensor_hash(tensor: Any) -> str:
    array = np.ascontiguousarray(tensor)
    header = json.dumps(
        {"dtype": array.dtype.str, "shape": list(array.shape)}, sort_keys=True
    ).encode()
    return hashlib.sha256(header + b"\0" + array.tobytes()).hexdigest()


def save_tensor(
    path: Path, tensor: Any, names: tuple[str, ...], metadata: dict[str, Any]
) -> dict[str, Any]:
    array = np.asarray(tensor)
    if array.ndim != 4 or array.shape[0] != 1 or array.shape[1] != len(names):
        raise ValueError("Captured tensor must be exactly [1,C,H,W] with explicit channel order")
    with path.open("xb") as stream:
        np.savez_compressed(
            stream,
            tensor=array,
            channel_names=np.asarray(names),
            shape=np.asarray(array.shape, dtype="int64"),
            dtype=np.asarray(array.dtype.str),
            metadata_json=np.asarray(
                json.dumps(metadata, sort_keys=True, default=json_metadata_default)
            ),
        )
    return {
        "file": file_identity(path),
        "tensor_logical_sha256": tensor_hash(array),
        "tensor_data_sha256": hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest(),
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "channel_order": list(names),
    }


def load_captured_tensor(path: Path, expected_hash: str) -> tuple[Any, dict[str, Any]]:
    with np.load(path, allow_pickle=False) as archive:
        tensor = archive["tensor"].copy()
        metadata = json.loads(str(archive["metadata_json"]))
        if (
            tensor_hash(tensor) != expected_hash
            or list(tensor.shape) != archive["shape"].tolist()
            or tensor.dtype.str != str(archive["dtype"])
        ):
            raise ValueError("Captured tensor hash/shape/dtype mismatch")
        metadata["channel_order"] = archive["channel_names"].tolist()
    return tensor, metadata


def stage_statistics(
    values: Any, mask: Any | None = None, *, capacity: int = 200_000
) -> dict[str, Any]:
    array = np.asarray(values, dtype="float64")
    selected = np.ones(array.shape, dtype=bool) if mask is None else np.asarray(mask, dtype=bool)
    finite = np.isfinite(array) & selected
    accumulator = ComponentStatistics(capacity, 42)
    accumulator.update(array[finite])
    result = accumulator.report()
    result.update(
        selected_count=int(selected.sum()),
        nan_count=int((selected & np.isnan(array)).sum()),
        inf_count=int((selected & np.isinf(array)).sum()),
        count_exact_zero=int((selected & (array == 0)).sum()),
    )
    result["RMSE_against_zero"] = result["rmse"]
    return result


def difference_statistics(left: Any, right: Any, mask: Any | None = None) -> dict[str, Any]:
    left, right = np.asarray(left, dtype="float64"), np.asarray(right, dtype="float64")
    valid = np.isfinite(left) & np.isfinite(right)
    if mask is not None:
        valid &= np.asarray(mask, dtype=bool)
    stats = stage_statistics(left - right, valid)
    return {
        "count": stats["count"],
        "max_abs_difference": max(abs(stats["min"]), abs(stats["max"])) if stats["count"] else None,
        "mean_abs_difference": stats["mean_abs"],
        "rmse_difference": stats["rmse"],
        "exact_equal": bool(np.array_equal(left[valid], right[valid])) if stats["count"] else None,
    }


def closure_statistics(actual: Any, expected: Any, valid: Any) -> dict[str, Any]:
    diff = difference_statistics(actual, expected, valid)
    return {
        "count": diff["count"],
        "max_abs_closure_error": diff["max_abs_difference"],
        "mean_abs_closure_error": diff["mean_abs_difference"],
        "rmse_closure_error": diff["rmse_difference"],
    }


def write_stage_tiffs(
    folder: Path, grid: GridSpec, surfaces: Mapping[str, Any], masks: Mapping[str, Any]
) -> None:
    for suffix, data, dtype, nodata in (
        ("float", surfaces, "float32", float("nan")),
        ("masks", masks, "uint8", None),
    ):
        if not data:
            continue
        path = folder / f"stages_{suffix}.tif"
        if path.exists():
            raise ValueError("Diagnostic stage TIFF already exists")
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=grid.width,
            height=grid.height,
            count=len(data),
            dtype=dtype,
            nodata=nodata,
            crs=grid.crs,
            transform=Affine(*grid.transform),
            compress="DEFLATE",
        ) as writer:
            for band, (name, array) in enumerate(data.items(), 1):
                values = np.asarray(array, dtype=dtype)
                if values.shape != (grid.height, grid.width):
                    raise ValueError("Stage array does not match observed grid")
                writer.write(values, band)
                writer.set_band_description(band, name)
                writer.update_tags(
                    band, role="diagnostic_only", unit="m" if suffix == "float" else "binary_mask"
                )


def terrain_summary(
    source: Any, grid: GridSpec, scale: float, reference: dict[str, Any]
) -> dict[str, Any]:
    terrain = SourceTerrain(source, grid_view(grid), scale, (90, 300))
    limits = reference["terrain_classification_thresholds"]
    values = {name: ComponentStatistics(200_000, 42) for name in ("slope", "roughness")}
    counts = {
        name: np.zeros(len(LABELS[name]), dtype=np.int64)
        for name in ("curvature", "position_intermediate", "slope", "roughness", "valley_like")
    }
    zero = nonzero = 0
    for window in windows(grid.width, grid.height, 512):
        attrs = terrain.read(window)
        codes = classify_terrain(
            attrs,
            tuple(limits["curvature"]["threshold_values"]),
            tuple(limits["roughness"]["threshold_values"]),
            0.1,
        )
        for name, stats in values.items():
            stats.update(attrs[name][np.isfinite(attrs[name])])
        for name, histogram in counts.items():
            valid_codes = codes[name][np.isfinite(codes[name])].astype(int)
            histogram += np.bincount(valid_codes, minlength=len(histogram))
        zero += int((attrs["elevation"] == 0).sum())
        nonzero += int((np.isfinite(attrs["elevation"]) & (attrs["elevation"] != 0)).sum())
    return {
        "method": terrain.report(),
        "thresholds": limits,
        "mean_slope_degrees": values["slope"].report()["mean"],
        "median_slope_degrees": values["slope"].report()["P50"],
        "mean_roughness_m": values["roughness"].report()["mean"],
        "fractions": {
            name: {
                label: {
                    "count": int(count),
                    "percent": 100 * int(count) / int(hist.sum()) if hist.sum() else None,
                }
                for label, count in zip(LABELS[name], hist, strict=True)
            }
            for name, hist in counts.items()
        },
        "source_exact_zero_count": zero,
        "source_nonzero_count": nonzero,
    }


def source_window_copy(source: Any, window: Window, path: Path) -> dict[str, Any]:
    """Native samples/mask only: no resampling, scale, rounding or synthetic values."""
    if path.exists():
        raise ValueError("Native source window already exists")
    window = window.intersection(Window(0, 0, source.width, source.height))
    if window.width * window.height > 200_000:
        raise ValueError("Diagnostic native-source window exceeds bounded budget")
    values = source.read(1, window=window)
    mask = source.read_masks(1, window=window)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=int(window.width),
        height=int(window.height),
        count=1,
        dtype=source.dtypes[0],
        crs=source.crs,
        transform=source.window_transform(window),
        nodata=source.nodata,
        compress="DEFLATE",
    ) as writer:
        writer.write(values, 1)
        writer.write_mask(mask)
        writer.set_band_description(1, "native_source_window_unmodified")
    with rasterio.open(path) as copied:
        if not np.array_equal(values, copied.read(1), equal_nan=True) or not np.array_equal(
            mask, copied.read_masks(1)
        ):
            raise ValueError("Native window copy changed samples/mask")
    return {
        "window": [window.col_off, window.row_off, window.width, window.height],
        "identity": _identity(path),
        "samples_and_masks_exact_equal": True,
        "operation": "native window selection only; pipeline builds its own target grid",
    }


def roi_match(name: str, attrs: dict[str, Any], classes: dict[str, Any]) -> Any:
    nonzero = np.isfinite(attrs["elevation"]) & (attrs["elevation"] != 0)
    if name == "ocean_core":
        return attrs["elevation"] == 0
    if name == "flat_land":
        return nonzero & (classes["slope"] == 0) & (classes["roughness"] == 0)
    if name == "moderate_slope":
        return nonzero & (classes["slope"] == 2) & (classes["roughness"] == 1)
    if name == "steep_rough":
        return nonzero & (classes["slope"] == 4) & (classes["roughness"] == 2)
    return nonzero & (classes["valley_like"] == 1)


def select_rois(
    source: Any,
    historical: Any,
    scale: float,
    reference: dict[str, Any],
    seed: int,
    roi_pixels: int = 256,
) -> list[dict[str, Any]]:
    """Deterministic lattice, original classification/thresholds, no full-mosaic array."""
    if historical.width < 2048 or historical.height < 2048:
        raise ValueError("Real ROI lattice requires the supplied historical mosaic")
    terrain = SourceTerrain(source, historical, scale, (90, 300))
    thresholds = reference["terrain_classification_thresholds"]
    limits = (
        tuple(thresholds["curvature"]["threshold_values"]),
        tuple(thresholds["roughness"]["threshold_values"]),
    )
    points = [
        (row, col)
        for row in range(1024, historical.height - 1024, 768)
        for col in range(1024, historical.width - 1024, 768)
    ]
    order = np.random.default_rng(seed).permutation(len(points))
    candidates: dict[str, list[tuple[int, int]]] = {
        name: []
        for name in ("ocean_core", "flat_land", "moderate_slope", "steep_rough", "valley_like")
    }
    for index in order:
        row, col = points[int(index)]
        attrs = terrain.read(Window(col, row, 1, 1))
        classified = classify_terrain(attrs, *limits, 0.1)
        for name, selected in candidates.items():
            if len(selected) < 24 and bool(roi_match(name, attrs, classified)[0, 0]):
                selected.append((row, col))
        if all(len(v) == 24 for v in candidates.values()):
            break
    rois: list[dict[str, Any]] = []
    half = roi_pixels * 10 / 2
    for name, selected in candidates.items():
        best: dict[str, Any] | None = None
        for row, col in selected:
            attrs = terrain.read(Window(col - 128, row - 128, 256, 256))
            classified = classify_terrain(attrs, *limits, 0.1)
            score = float(roi_match(name, attrs, classified).mean())
            x, y = historical.xy(row, col)
            if name == "ocean_core":
                cc, rr = ~source.transform * (x, y)
                halo = Window(int(cc) - 110, int(rr) - 110, 221, 221)
                if not (
                    halo.col_off >= 0
                    and halo.row_off >= 0
                    and halo.col_off + halo.width <= source.width
                    and halo.row_off + halo.height <= source.height
                ):
                    continue
                raw = source.read(1, window=halo)
                if not bool((raw == 0).all()) or not bool(
                    (source.read_masks(1, window=halo) > 0).all()
                ):
                    continue
            if best is None or score > best["selection_fraction"]:
                lon, lat = Transformer.from_crs(
                    historical.crs, "EPSG:4326", always_xy=True
                ).transform(x, y)
                best = {
                    "name": name,
                    "center_historical_row_col": [row, col],
                    "center_xy": [x, y],
                    "center_lon_lat": [lon, lat],
                    "bounds": [x - half, y - half, x + half, y + half],
                    "crs": str(historical.crs),
                    "selection_fraction": score,
                    "selection_method": (
                        "seeded fixed lattice; exact I04 classes; highest matching fraction "
                        "among up to 24 candidates"
                    ),
                    "status": "selected",
                }
        rois.append(
            best
            or {
                "name": name,
                "status": "blocked",
                "reason": "No representative eligible ROI on deterministic lattice",
            }
        )
    for name, row, col in (
        ("historical_positive_extreme", 19961, 24909),
        ("historical_south_edge_interior", 22300, 15891),
        ("historical_south_edge_boundary", 22300, 15891),
    ):
        x, y = historical.xy(row, col)
        bottom, top = (
            (historical.bounds.bottom, historical.bounds.bottom + 2 * half)
            if name.endswith("boundary")
            else (y - half, y + half)
        )
        lon, lat = Transformer.from_crs(historical.crs, "EPSG:4326", always_xy=True).transform(x, y)
        rois.append(
            {
                "name": name,
                "status": "selected",
                "center_historical_row_col": [row, col],
                "center_xy": [x, y],
                "center_lon_lat": [lon, lat],
                "bounds": [x - half, bottom, x + half, top],
                "crs": str(historical.crs),
                "selection_method": "historical pixel center is spatial anchor only",
                "source_south_distance_map_units": y - source.bounds.bottom,
                "requested_anchor_role": "south_edge" if name.endswith("boundary") else "interior",
            }
        )
    terrestrial = next(r for r in rois if r["name"] == "moderate_slope")
    if terrestrial["status"] == "selected":
        x, y = terrestrial["center_xy"]
        cc, rr = ~source.transform * (x, y)
        # >10 arcmin width with current 10-unit target grid; native values retained.
        native_width = math.ceil((0.18 * 111319.49079327358) / abs(source.transform.a))
        native_height = max(1, math.ceil(roi_pixels * 10 / abs(source.transform.e)))
        c0 = min(max(0, int(cc) - native_width // 2), source.width - native_width)
        r0 = min(max(0, int(rr) - native_height // 2), source.height - native_height)
        bounds = rasterio.windows.bounds(
            Window(c0, r0, native_width, native_height), source.transform
        )
        rois.append(
            {
                **terrestrial,
                "name": "multichunk_control",
                "bounds": list(bounds),
                "crs": str(source.crs),
                "source_window": [c0, r0, native_width, native_height],
                "selection_method": (
                    "native window around moderate terrestrial selection >10 arcmin, "
                    "unchanged current "
                    "chunks/overlap; grid constructed from window dataset"
                ),
            }
        )
    else:
        rois.append(
            {
                "name": "multichunk_control",
                "status": "blocked",
                "reason": "No terrestrial selection available",
            }
        )
    return rois


class ObservedModel:
    """Only decorates the existing runner to associate hooks with its ModelInput."""

    def __init__(
        self, delegate: SuperResolutionModel, observer: ReplayObserver | None = None
    ) -> None:
        self.delegate, self.observer = delegate, observer

    def predict(self, model_input: ModelInput) -> ModelOutput:
        if self.observer is not None:
            self.observer.active_input = model_input
        try:
            return self.delegate.predict(model_input)
        finally:
            if self.observer is not None:
                self.observer.active_input = None


class ReplayObserver:
    """One ROI at a time; persist each forward immediately, retain no tensor list."""

    def __init__(
        self, folder: Path, provenance: dict[str, Any], max_pixels: int = 1_000_000
    ) -> None:
        self.folder, self.provenance, self.max_pixels = folder, provenance, max_pixels
        self.active_input: ModelInput | None = None
        self.chunk_index = 0
        self.forward_records: list[dict[str, Any]] = []
        self.chunk_records: list[dict[str, Any]] = []
        self.current: dict[str, Any] = {}
        self.raw_stats = ComponentStatistics(200_000, 42)
        self.raw_valid_stats = ComponentStatistics(200_000, 42)
        self.raw_nan = self.raw_inf = self.raw_total = self.raw_zero = 0
        self.max_forward_pixels = 0
        self.hooks: list[Any] = []
        self.pending: dict[str, Any] | None = None
        self.mosaic: dict[str, Any] = {}
        self.blend_records: list[dict[str, Any]] = []
        self.seam_stats = ComponentStatistics(200_000, 42)

    @property
    def chunk_folder(self) -> Path:
        path = self.folder / f"chunk_{self.chunk_index:05d}"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def attach(self, runner: Any) -> None:
        model = runner._load_model().model
        self.hooks = [
            model.register_forward_pre_hook(self.forward_input),
            model.register_forward_hook(self.forward_output),
        ]

    def close(self) -> None:
        for hook in self.hooks:
            hook.remove()
        self.hooks.clear()

    def forward_input(self, model: Any, args: tuple[Any, ...]) -> None:
        tensor = args[0]
        if self.active_input is None:
            raise ValueError("Forward not associated with the real model-level input")
        pixels = int(np.prod(tuple(tensor.shape)[-2:]))
        if pixels > self.max_pixels:
            raise ValueError("Forward exceeds diagnostic bounded memory budget")
        array = tensor.detach().cpu().numpy().copy()
        self.max_forward_pixels = max(self.max_forward_pixels, pixels)
        index = len(self.forward_records)
        folder = self.chunk_folder / "tiles" / f"forward_{index:05d}"
        folder.mkdir(parents=True, exist_ok=False)
        mi = self.active_input
        metadata = {
            **self.provenance,
            "grid": grid_dict(mi.target_grid),
            "schema_version": mi.schema_version,
            "model_id": mi.model_id,
            "model_version": mi.model_version,
            "input_metadata": dict(mi.metadata),
            "chunk_index": self.chunk_index,
            "forward_index": index,
        }
        manifest = save_tensor(folder / "input_tensor.npz", array, mi.channel_order, metadata)
        schema = load_default_input_schema()
        channels = []
        for index_channel, spec in enumerate(schema.channels):
            channels.append(
                {
                    "index_zero_based": index_channel,
                    "name": spec.name,
                    "schema_dtype": spec.dtype,
                    "tensor_dtype": str(array.dtype),
                    "unit": spec.unit,
                    "scale": dict(spec.scale),
                    **stage_statistics(array[0, index_channel]),
                }
            )
        record = {
            **metadata,
            **manifest,
            "folder": str(folder.resolve()),
            "device": str(tensor.device),
            "model_eval": not bool(model.training),
            "requires_grad": bool(tensor.requires_grad),
            "inference_mode_active": bool(
                getattr(sys.modules.get("torch"), "is_inference_mode_enabled", lambda: False)()
            ),
            "grad_enabled": bool(
                getattr(sys.modules.get("torch"), "is_grad_enabled", lambda: False)()
            ),
            "channels": channels,
        }
        # The hook never returns a replacement tensor.
        self.pending = {"record": record, "folder": folder, "mask": array[0, -1] == 1}

    def forward_output(self, _model: Any, _args: Any, output: Any) -> None:
        if self.pending is None:
            raise ValueError("Raw forward output without captured input")
        raw = output.detach().cpu().numpy().copy()
        record = self.pending["record"]
        folder = self.pending["folder"]
        mask = self.pending["mask"]
        if raw.shape != (1, 1, *mask.shape):
            raise ValueError("Raw output is not the expected exact [1,1,H,W]")
        values = raw[0, 0]
        finite = np.isfinite(values)
        self.raw_stats.update(values[finite].astype("float64"))
        self.raw_valid_stats.update(values[finite & mask].astype("float64"))
        self.raw_total += values.size
        self.raw_nan += int(np.isnan(values).sum())
        self.raw_inf += int(np.isinf(values).sum())
        self.raw_zero += int((values == 0).sum())
        with (folder / "model_output.npz").open("xb") as stream:
            np.savez_compressed(stream, P_raw=raw)
        record.update(
            output_shape=list(raw.shape),
            output_dtype=str(raw.dtype),
            raw_output_file=file_identity(folder / "model_output.npz"),
            raw_output_logical_sha256=tensor_hash(raw),
            P_raw=stage_statistics(values),
            P_raw_model_valid=stage_statistics(values, mask),
            mask_counts={
                "model_valid": int(mask.sum()),
                "model_invalid": int((~mask).sum()),
                "raw_finite_abs_gt_50": int((finite & (np.abs(values) > 50)).sum()),
                "raw_valid_abs_gt_50": int((mask & finite & (np.abs(values) > 50)).sum()),
            },
        )
        write_json(folder / "input_manifest.json", record)
        self.forward_records.append(record)
        input_grid = GridSpec(
            **{
                **record["grid"],
                "transform": tuple(record["grid"]["transform"]),
                "resolution": tuple(record["grid"]["resolution"]),
            }
        )
        write_stage_tiffs(folder, input_grid, {"P_raw": values}, {"model_mask": mask})
        if len(self.forward_records) == 1:
            (self.folder / "input_tensor.npz").hardlink_to(folder / "input_tensor.npz")
        self.pending = None

    def __call__(self, event: str, payload: Mapping[str, Any]) -> None:
        if event == "chunk_begin":
            self.chunk_index = payload["chunk"].index
        elif event == "input_stack":
            self.input_stack(payload)
        elif event == "local_composition":
            self.local_composition(payload)
        elif event == "tiled_result":
            plan = payload["result"].plan
            self.current["tile_plan"] = {
                "tile_count": plan.tile_count,
                "config": asdict(plan.config),
                "windows": [asdict(w) for w in plan.windows],
            }
        elif event == "local_export":
            self.local_export(payload)
        elif event == "mosaic_begin":
            self.mosaic_begin(payload)
        elif event == "chunk_blend":
            self.chunk_blend(payload)
        elif event == "mosaic_blended":
            self.mosaic["observed_blend"] = np.asarray(payload["mosaic"], dtype="float64").copy()
            self.mosaic["sum_weights_observed"] = np.asarray(
                payload["sum_weights"], dtype="float64"
            ).copy()
        elif event == "mosaic_repair":
            window = payload["window"]
            selected = np.asarray(payload["repair_mask"], dtype=bool)
            region = np.s_[
                int(window.row_off) : int(window.row_off + window.height),
                int(window.col_off) : int(window.col_off + window.width),
            ]
            self.mosaic["repair_mask"][region] |= selected
            self.mosaic["repair_reference"][region][selected] = np.asarray(payload["reference"])[
                selected
            ]
        elif event == "mosaic_pre_round":
            self.mosaic_pre_round(payload)
        elif event == "mosaic_export":
            self.finish_export(payload, self.folder, self.mosaic)

    def input_stack(self, payload: Mapping[str, Any]) -> None:
        result, scene = payload["stack_result"], payload["scene"]
        stack, sentinel = result.stack, result.sentinel2
        if stack.target_grid.width * stack.target_grid.height > self.max_pixels:
            raise ValueError("ROI/chunk stack exceeds explicit bounded budget")
        source_invalid = np.asarray(stack.invalid_mask, dtype=bool)
        spectral = {
            name: np.asarray(band.invalid_mask, dtype=bool)
            for name, band in sentinel.bands_by_channel.items()
        }
        self.current = {
            "grid": grid_dict(stack.target_grid),
            "scene": scene_dict(scene),
            "source_preprocessing": dict(result.fabdem.dem_base.metadata),
            "source_read_metadata": dict(result.fabdem.metadata),
            "sentinel_alignment": dict(sentinel.metadata),
            "channel_order": list(stack.channel_order),
            "captured_model_mask": np.asarray(
                stack.values[stack.channel_order.index("nodata_mask")], dtype="float64"
            ),
            "masks": {
                "source_valid_count": int((~source_invalid).sum()),
                "source_invalid_count": int(source_invalid.sum()),
                "source_nodata_declared": result.fabdem.raster_spec.nodata_policy.nodata_value,
                "zero_is_nodata": result.fabdem.dem_base.metadata["zero_is_nodata"],
                "spectral_invalid_counts": {
                    name: int(mask.sum()) for name, mask in spectral.items()
                },
                "spectral_invalid_but_dem_valid": {
                    name: int((mask & ~source_invalid).sum()) for name, mask in spectral.items()
                },
                "ndvi_invalid_count": int(np.asarray(sentinel.ndvi.mask, dtype=bool).sum()),
                "model_mask_semantics": (
                    "1 DEM-valid; 0 DEM-invalid; float32 at forward; no water/cloud classification"
                ),
            },
        }

    def local_composition(self, payload: Mapping[str, Any]) -> None:
        self.current["arrays"] = {
            key: np.asarray(payload[key], dtype="float64").copy()
            for key in ("B_current", "P_candidate", "A_local", "U", "C_rounded")
        }
        self.current["arrays"].update(
            {
                key: np.asarray(payload[key], dtype=bool).copy()
                for key in ("accepted", "rejected", "source_invalid")
            }
        )
        self.current["arrays"]["model_mask"] = self.current.pop("captured_model_mask")
        self.current["arrays"]["source_valid_mask"] = ~self.current["arrays"]["source_invalid"]
        self.current["threshold_m"] = payload["threshold_m"]
        self.current["rounding_decimals"] = payload["rounding_decimals"]
        self.current["rounding_dtype"] = payload["rounding_dtype"]

    def local_export(self, payload: Mapping[str, Any]) -> None:
        self.finish_export(payload, self.chunk_folder, self.current)
        arrays = self.current["arrays"]
        with (self.chunk_folder / "local_stages.npz").open("xb") as stream:
            np.savez_compressed(stream, **arrays)
        record = {key: value for key, value in self.current.items() if key != "arrays"}
        record["chunk_index"] = self.chunk_index
        record["stage_file"] = file_identity(self.chunk_folder / "local_stages.npz")
        write_json(self.chunk_folder / "stage_stats.json", record)
        self.chunk_records.append(record)
        self.current = {}

    def finish_export(
        self, payload: Mapping[str, Any], folder: Path, current: dict[str, Any]
    ) -> None:
        with MemoryFile(payload["export"].content) as memory, memory.open() as dataset:
            final = dataset.read(1, out_dtype="float64")
            output_valid = (
                (dataset.read_masks(1) > 0) & np.isfinite(final) & (final != dataset.nodata)
            )
        output_path = folder / "current_sr.tif"
        with output_path.open("xb") as stream:
            stream.write(payload["export"].content)
        arrays = current["arrays"]
        valid = output_valid & np.isfinite(arrays["U"])
        arrays["C_current"] = final
        arrays["Q_round"] = np.where(valid, final - arrays["U"], np.nan)
        arrays["output_valid"] = output_valid
        if "A_effective" not in arrays:
            arrays["A_effective"] = arrays["A_local"].copy()
        current["stats"] = {
            name: stage_statistics(array, valid)
            for name, array in arrays.items()
            if name
            in (
                "B_current",
                "P_candidate",
                "A_local",
                "A_effective",
                "A_model_effective",
                "U",
                "C_current",
                "Q_round",
                "Q_local_effective",
                "float32_blend_error",
            )
        }
        current["closure"] = {
            "composition": closure_statistics(
                arrays["U"], arrays["B_current"] + arrays["A_effective"], valid
            ),
            "rounding": closure_statistics(final, arrays["U"] + arrays["Q_round"], valid),
            "final_minus_base": closure_statistics(
                final - arrays["B_current"], arrays["A_effective"] + arrays["Q_round"], valid
            ),
        }
        current["rejection"] = {
            "candidate_valid_abs_gt_threshold": int(
                (valid & (np.abs(arrays.get("P_candidate", np.zeros(final.shape))) > 50)).sum()
            ),
            "rejected_count": int(arrays.get("rejected", np.zeros(final.shape, dtype=bool)).sum()),
            "accepted_count": int(arrays.get("accepted", valid).sum()),
            "post_model_masked_count": int(arrays.get("source_invalid", ~valid).sum()),
        }
        current["export_metadata"] = dict(payload["export"].metadata)
        current["output_file"] = file_identity(output_path)
        current["output_valid_count"] = int(output_valid.sum())
        current["output_invalid_count"] = int((~output_valid).sum())
        surfaces = {
            name: np.where(valid, array, np.nan)
            for name, array in arrays.items()
            if name
            in (
                "B_current",
                "P_candidate",
                "A_local",
                "A_effective",
                "A_model_effective",
                "U",
                "C_current",
                "Q_round",
                "Q_local_effective",
                "float32_blend_error",
            )
        }
        masks = {"output_valid_mask": output_valid}
        for name in (
            "accepted",
            "rejected",
            "source_invalid",
            "source_valid_mask",
            "model_mask",
            "repair_mask",
        ):
            if name in arrays:
                masks[name] = arrays[name]
        write_stage_tiffs(folder, payload["output"].target_grid, surfaces, masks)

    def mosaic_begin(self, payload: Mapping[str, Any]) -> None:
        grid = payload["grid"]
        if grid.width * grid.height > self.max_pixels:
            raise ValueError("Mosaic exceeds diagnostic bounded ROI budget")
        shape = (grid.height, grid.width)
        self.mosaic = {
            "grid": grid_dict(grid),
            "arrays": {},
            "base_sum": np.zeros(shape),
            "applied_sum": np.zeros(shape),
            "quant_sum": np.zeros(shape),
            "weight_sum": np.zeros(shape),
            "repair_reference": np.full(shape, np.nan),
            "repair_mask": np.zeros(shape, dtype=bool),
            "contribution_count": np.zeros(shape, dtype="uint16"),
        }

    def chunk_blend(self, payload: Mapping[str, Any]) -> None:
        index = int(Path(payload["path"]).stem.split("_")[-1])
        record = next(r for r in self.chunk_records if r["chunk_index"] == index)
        with np.load(
            self.folder / f"chunk_{index:05d}" / "local_stages.npz", allow_pickle=False
        ) as archive:
            source_base = archive["B_current"]
            source_applied = archive["A_local"]
            source_final = archive["C_current"]
        shape = np.asarray(payload["destination"]).shape
        mapped = []
        for source_array in (
            source_base,
            source_applied,
            source_final - (source_base + source_applied),
        ):
            dest = np.full(shape, np.nan)
            reproject(
                source=np.where(payload["source_valid"], source_array, np.nan),
                destination=dest,
                src_transform=Affine(*record["grid"]["transform"]),
                src_crs=record["grid"]["crs"],
                src_nodata=np.nan,
                dst_transform=payload["target_transform"],
                dst_crs=payload["target_crs"],
                dst_nodata=np.nan,
                resampling=rasterio.enums.Resampling.nearest,
            )
            mapped.append(dest)
        window = payload["window"]
        region = np.s_[
            int(window.row_off) : int(window.row_off + window.height),
            int(window.col_off) : int(window.col_off + window.width),
        ]
        valid = np.asarray(payload["valid"], dtype=bool)
        weights = np.asarray(payload["destination_weight"], dtype="float64")
        previous_weights = self.mosaic["weight_sum"][region]
        overlap = valid & (previous_weights > 0)
        if overlap.any():
            previous = self.mosaic["applied_sum"][region][overlap] / previous_weights[overlap]
            self.seam_stats.update(mapped[1][overlap] - previous)
        for key, source_array in zip(("base_sum", "applied_sum", "quant_sum"), mapped, strict=True):
            self.mosaic[key][region][valid] += source_array[valid] * weights[valid]
        self.mosaic["weight_sum"][region][valid] += weights[valid]
        self.mosaic["contribution_count"][region][valid] += 1
        self.blend_records.append(
            {
                "chunk_index": index,
                "window": [window.col_off, window.row_off, window.width, window.height],
                "near_zero_threshold_m": payload["near_zero_threshold"],
                "near_zero_edge_removed_count": int(
                    np.asarray(payload["near_zero_artifact"]).sum()
                ),
                "source_valid_count": int(np.asarray(payload["source_valid"]).sum()),
                "destination_valid_count": int(valid.sum()),
                "weight_statistics": stage_statistics(weights, valid),
            }
        )

    def mosaic_pre_round(self, payload: Mapping[str, Any]) -> None:
        weights = self.mosaic["weight_sum"]
        repair = self.mosaic["repair_mask"]
        covered = weights > 0
        terms = {
            key: np.divide(
                self.mosaic[source], weights, out=np.full(weights.shape, np.nan), where=covered
            )
            for key, source in (
                ("base", "base_sum"),
                ("applied", "applied_sum"),
                ("quant", "quant_sum"),
            )
        }
        observed = self.mosaic["observed_blend"]
        error = observed - (terms["base"] + terms["applied"] + terms["quant"])
        base = np.where(repair, self.mosaic["repair_reference"], terms["base"])
        applied = np.where(repair, 0, terms["applied"])
        quant = np.where(repair, 0, terms["quant"])
        error = np.where(repair, 0, error)
        u = np.asarray(payload["U"], dtype="float64").copy()
        valid = np.asarray(payload["output_valid"], dtype=bool)
        effective = np.where(valid, u - base, np.nan)
        self.mosaic["arrays"] = {
            "B_current": base,
            "A_effective": effective,
            "A_model_effective": applied,
            "Q_local_effective": quant,
            "float32_blend_error": error,
            "U": u,
            "repair_mask": repair.copy(),
        }
        self.mosaic["rounding_decimals"] = payload["rounding_decimals"]
        self.mosaic["rounding_dtype"] = payload["rounding_dtype"]
        self.mosaic["blend_check"] = {
            "U_identity": (
                "U = B_current + A_model_effective + Q_local_effective + "
                "float32_blend_error; repair uses observed reference and sets nonbase "
                "terms to zero"
            ),
            "A_effective_definition": (
                "U-B_current; includes local quantization and float32 blend, unlike the"
                " model-only weighted correction"
            ),
            "expanded_composition_closure": closure_statistics(
                u, base + applied + quant + error, valid
            ),
            "effective_minus_expected_weighted_model_correction": difference_statistics(
                effective, applied, valid
            ),
            "blend_float32_vs_expected_float64": difference_statistics(
                observed, terms["base"] + terms["applied"] + terms["quant"], covered
            ),
            "sum_weights_closure": difference_statistics(payload["sum_weights"], weights),
            "sum_weights": stage_statistics(weights),
            "overlap_pixels": int((self.mosaic["contribution_count"] > 1).sum()),
            "fallback_reference_repair_count": int(repair.sum()),
            "zero_contribution_count": int((~covered).sum()),
            "seam_correction_differences": self.seam_stats.report(),
            "chunks": self.blend_records,
        }


def scene_dict(scene: Any) -> dict[str, Any]:
    return {
        "item_id": scene.scene_id,
        "provider": scene.provider,
        "acquired_at": scene.acquired_at.isoformat(),
        "cloud_cover_percent": scene.cloud_cover_percent,
        "metadata": dict(scene.metadata),
        "assets": {
            key: {
                "uri": asset.uri,
                "band_id": asset.band_id,
                "resolution_m_declared": asset.resolution_m,
                "scale_factor_declared": asset.scale_factor,
                "nodata_declared": asset.nodata_value,
                "unit_declared": asset.unit,
                "metadata": dict(asset.metadata),
            }
            for key, asset in scene.bands.items()
        },
    }


def captured_tensor_replay(record: dict[str, Any], runner: Any) -> dict[str, Any]:
    folder = Path(record["folder"])
    tensor, metadata = load_captured_tensor(
        folder / "input_tensor.npz", record["tensor_logical_sha256"]
    )
    values = metadata["grid"]
    grid = GridSpec(
        **{
            **values,
            "transform": tuple(values["transform"]),
            "resolution": tuple(values["resolution"]),
        }
    )
    model_input = ModelInput(
        schema_version=metadata["schema_version"],
        model_id=metadata["model_id"],
        model_version=metadata["model_version"],
        target_grid=grid,
        values=tensor[0].tolist(),
        channel_order=tuple(metadata["channel_order"]),
        metadata=metadata["input_metadata"],
    )
    delivered = []

    def capture(_model: Any, args: Any) -> None:
        delivered.append(tensor_hash(args[0].detach().cpu().numpy()))

    handle = runner._load_model().model.register_forward_pre_hook(capture)
    try:
        result = runner.predict(model_input)
    finally:
        handle.remove()
    with np.load(folder / "model_output.npz", allow_pickle=False) as saved:
        original = saved["P_raw"][0, 0].astype("float64")
    comparison = difference_statistics(original, np.asarray(result.values, dtype="float64"))
    return {
        "mode": "captured_tensor_replay",
        "input_file": record["file"],
        "same_tensor_delivered": delivered == [record["tensor_logical_sha256"]],
        "checkpoint_sha256": result.metadata["checkpoint_sha256"],
        **comparison,
    }


def raw_effective_correlation(
    observer: ReplayObserver, grid: GridSpec, applied: Any, valid: Any
) -> dict[str, Any]:
    accumulator = StreamingCorrelation()
    target = Affine(*grid.transform)
    for record in observer.forward_records:
        tile = record["grid"]
        transform = Affine(*tile["transform"])
        col, row = ~target * (transform.c, transform.f)
        cc, rr = round(col), round(row)
        if (
            tile["crs"] != grid.crs
            or abs(col - cc) > 1e-4
            or abs(row - rr) > 1e-4
            or tuple(transform)[:2] != tuple(target)[:2]
            or transform.e != target.e
        ):
            return {
                "status": "not_executed",
                "reason": "raw and final grids are not pixel-compatible; no resampling invented",
            }
        if cc < 0 or rr < 0 or cc + tile["width"] > grid.width or rr + tile["height"] > grid.height:
            return {"status": "not_executed", "reason": "forward footprint outside final ROI"}
        folder = Path(record["folder"])
        with (
            np.load(folder / "model_output.npz", allow_pickle=False) as raw,
            np.load(folder / "input_tensor.npz", allow_pickle=False) as inputs,
        ):
            values = raw["P_raw"][0, 0].astype("float64")
            model_valid = inputs["tensor"][0, -1] == 1
        region = np.s_[rr : rr + tile["height"], cc : cc + tile["width"]]
        mask = (
            np.asarray(valid)[region]
            & model_valid
            & np.isfinite(values)
            & np.isfinite(np.asarray(applied)[region])
        )
        accumulator.update(values[mask], np.asarray(applied)[region][mask])
    return {
        "status": "executed",
        **accumulator.report(),
        "scope": (
            "pixel-compatible forward observations paired with final A_effective; "
            "halos/chunk overlaps repeat positions, not unique pixel statistics"
        ),
    }


def git_provenance() -> dict[str, Any]:
    root = Path(__file__).resolve().parents[4]

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", f"safe.directory={root.as_posix()}", *args],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.rstrip()

    branch = git("branch", "--show-current")
    if branch != "feature/hydrology-sr-v1.1":
        raise ValueError("Controlled replay requires feature/hydrology-sr-v1.1")
    dirty = git("status", "--porcelain")
    allowed = {
        "docs/INDEX.md",
        "docs/V1_1_S01_ANALYSIS_LOG.md",
        "docs/V1_1_S01_CONTROLLED_REPLAY.md",
        "scripts/diagnose_sr_controlled_replay.py",
        "src/dtm_sr/infrastructure/raster/sr_controlled_replay_diagnostics.py",
        "src/dtm_sr/infrastructure/raster/chunked_executor.py",
        "src/dtm_sr/application/workers/real_pipeline_execution.py",
        "tests/unit/test_sr_controlled_replay_diagnostics.py",
        "tests/fixtures/controlled_replay_pre_observer.py",
    }
    paths = [line[3:] for line in dirty.splitlines()]
    if set(paths) - allowed:
        raise ValueError(f"Working tree contains changes outside this I06: {set(paths) - allowed}")
    return {
        "branch": branch,
        "commit": git("rev-parse", "HEAD"),
        "main_commit": git("rev-parse", "main"),
        "v1_0_0_commit": git("rev-parse", "v1.0.0^{commit}"),
        "dirty_state": dirty,
        "dirty_paths": paths,
        "dirty_scope": "only own I06 code/docs, uncommitted",
        "code_files": [
            file_identity(root / path)
            for path in sorted(allowed)
            if (root / path).is_file() and path.endswith(".py")
        ],
    }


def probe_asset_headers(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    records = {}
    for scene in scenes:
        for band in scene["assets"].values():
            uri = band["uri"]
            if uri in records:
                continue
            try:
                with rasterio.open(uri) as dataset:
                    records[uri] = {
                        "crs": str(dataset.crs),
                        "resolution_native": list(dataset.res),
                        "dtype": dataset.dtypes[0],
                        "nodata": dataset.nodata,
                        "scales": list(dataset.scales),
                        "offsets": list(dataset.offsets),
                        "bounds": list(dataset.bounds),
                        "transform": list(dataset.transform)[:6],
                    }
            except (OSError, ValueError) as error:
                records[uri] = {
                    "metadata_probe_status": "blocked",
                    "reason": str(error),
                    "note": (
                        "original pipeline alignment succeeded; this is an additional "
                        "header-only probe"
                    ),
                }
    return records


def prove_unobserved_equivalence(
    result: Any, runner: Any, planner: Any, config: RealPipelineExecutionConfig
) -> dict[str, Any]:
    from dtm_sr.application.processing import TiledSuperResolutionRunner

    replay = TiledSuperResolutionRunner(runner, planner).predict(
        ModelInput.from_stack(result.stack)
    )
    output = finalize_residual_model_output(
        stack=result.stack,
        raw_output=replay.output,
        output_precision_decimals=config.output_precision_decimals,
        max_abs_residual_m=config.max_abs_residual_m,
    )
    export = CogExporter().export(output, filename=result.output_export.filename)
    with MemoryFile(export.content) as memory, memory.open() as dataset:
        after = dataset.read(1, out_dtype="float64")
    with MemoryFile(result.output_export.content) as memory, memory.open() as dataset:
        before = dataset.read(1, out_dtype="float64")
    return {
        "scope": (
            "same real acquired stack, same model/tiler/composition/export; second "
            "pass with no hooks and diagnostic_observer=None"
        ),
        "model_output_exact_equal": np.array_equal(
            np.asarray(result.model_output.values), np.asarray(output.values)
        ),
        "exported_pixels": difference_statistics(before, after),
        "export_bytes_exact_equal": result.output_export.content == export.content,
    }


def run_roi(
    roi: dict[str, Any],
    folder: Path,
    executor: Any,
    runner: Any,
    source_path: Path,
    scale: float,
    reference: dict[str, Any],
    provenance: dict[str, Any],
    config: RealPipelineExecutionConfig,
    *,
    tensor_replay: bool,
    regression: bool,
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=False)
    observer = ReplayObserver(folder, provenance, max_pixels=1_500_000)
    delegate = executor._delegate
    original_model = delegate._tiled_runner._model
    delegate._tiled_runner._model = ObservedModel(runner, observer)
    delegate._diagnostic_observer = observer
    executor._diagnostic_observer = observer
    input_path = source_path
    source_selection = None
    if "source_window" in roi:
        input_path = folder / "native_source_window.tif"
        with rasterio.open(source_path) as source:
            source_selection = source_window_copy(source, Window(*roi["source_window"]), input_path)
        processing_aoi = None
    else:
        processing_aoi = AreaOfInterest(bounds=tuple(roi["bounds"]), crs=roi["crs"])
    request = RealPipelineExecutionRequest(
        fabdem_path=input_path,
        job_id=f"S01-I06-{roi['name']}",
        correlation_id="controlled-current-replay",
        processing_aoi_override=processing_aoi,
        execution_config_override=config,
        output_filename="current_sr.tif",
    )
    try:
        observer.attach(runner)
        result = executor.execute(request)
    finally:
        observer.close()
        delegate._tiled_runner._model = original_model
        delegate._diagnostic_observer = None
        executor._diagnostic_observer = None
    grid = result.model_output.target_grid
    if observer.mosaic:
        final_record = {
            key: value
            for key, value in observer.mosaic.items()
            if key
            in (
                "grid",
                "stats",
                "closure",
                "rejection",
                "rounding_decimals",
                "rounding_dtype",
                "blend_check",
                "output_file",
                "output_valid_count",
                "output_invalid_count",
                "export_metadata",
            )
        }
        arrays = observer.mosaic["arrays"]
    else:
        final_record = observer.chunk_records[0]
        with np.load(folder / "chunk_00000" / "local_stages.npz", allow_pickle=False) as archive:
            arrays = {name: archive[name].copy() for name in archive.files}
        # Per-ROI artifacts keep the same exact single-chunk grid.
        for name in ("current_sr.tif", "stages_float.tif", "stages_masks.tif"):
            (folder / name).hardlink_to(folder / "chunk_00000" / name)
    final_record["rejection"] = {
        "scope": "local chunk candidate pixels; chunk overlaps repeat positions",
        "candidate_abs_gt_threshold": sum(
            c["rejection"]["candidate_valid_abs_gt_threshold"] for c in observer.chunk_records
        ),
        "rejected_count": sum(c["rejection"]["rejected_count"] for c in observer.chunk_records),
        "accepted_count": sum(c["rejection"]["accepted_count"] for c in observer.chunk_records),
        "masked_count": sum(
            c["rejection"]["post_model_masked_count"] for c in observer.chunk_records
        ),
    }
    replay_records = []
    if tensor_replay:
        for record in observer.forward_records:
            replay_records.append(captured_tensor_replay(record, runner))
    equivalence = (
        prove_unobserved_equivalence(result, runner, delegate._tiled_runner.planner, config)
        if regression and not observer.mosaic
        else None
    )
    scenes = [c["scene"] for c in observer.chunk_records]
    with rasterio.open(source_path) as source:
        terrain = terrain_summary(source, grid, scale, reference)
    anchor = None
    if roi["name"].startswith("historical_"):
        col, row = ~Affine(*grid.transform) * tuple(roi["center_xy"])
        cc, rr = int(math.floor(col)), int(math.floor(row))
        anchor = {
            "current_col": cc,
            "current_row": rr,
            "distance_to_output_south_pixels": grid.height - row,
            "interior_control_realized": row >= 32
            and grid.height - row >= 32
            and col >= 32
            and grid.width - col >= 32,
            "south_boundary_offset_from_historical_requested_map_units": Affine(*grid.transform).f
            - grid.height * grid.resolution[1]
            - roi["bounds"][1],
        }
        if 0 <= rr < grid.height and 0 <= cc < grid.width:
            anchor["values"] = {
                name: float(array[rr, cc]) if np.isfinite(array[rr, cc]) else None
                for name, array in arrays.items()
                if name
                in (
                    "B_current",
                    "P_candidate",
                    "A_local",
                    "A_effective",
                    "U",
                    "C_current",
                    "Q_round",
                )
            }
        else:
            anchor["status"] = "outside_current_output"
    raw = observer.raw_stats.report()
    raw.update(
        selected_count=observer.raw_total,
        nan_count=observer.raw_nan,
        inf_count=observer.raw_inf,
        count_exact_zero=observer.raw_zero,
        scope=(
            "all forward observations including repeated halos/chunks; unverified raw network unit"
        ),
    )
    record = {
        "name": roi["name"],
        "status": "succeeded",
        "provenance_status": REPLAY_STATUS,
        "selection": roi,
        "source_window_selection": source_selection,
        "target_grid": grid_dict(grid),
        "terrain": terrain,
        "Sentinel_items": scenes,
        "asset_source_headers": probe_asset_headers(scenes),
        "P_raw": raw,
        "P_raw_model_valid": observer.raw_valid_stats.report(),
        "final": final_record,
        "local_chunks": observer.chunk_records,
        "raw_forward_records": observer.forward_records,
        "corr_P_raw_A_effective": raw_effective_correlation(
            observer, grid, arrays["A_effective"], arrays["output_valid"]
        ),
        "tensor_replay": replay_records,
        "observer_equivalence": equivalence,
        "historical_anchor": anchor,
        "observer_memory": {
            "max_forward_pixels": observer.max_forward_pixels,
            "max_roi_or_chunk_pixels": observer.max_pixels,
            "retained_forward_tensor_count": 0,
            "full_historical_mosaic_allocated": False,
        },
    }
    write_json(
        folder / "input_manifest.json",
        {
            "schema_version": "controlled-replay-inputs.v1",
            "provenance_status": REPLAY_STATUS,
            "representative_input_tensor": (
                "input_tensor.npz is the first exact forward, not the untiled ROI stack"
            ),
            "target_grid": grid_dict(grid),
            "provenance": provenance,
            "selection": roi,
            "Sentinel_items": scenes,
            "forwards": [
                {
                    key: r[key]
                    for key in (
                        "file",
                        "tensor_logical_sha256",
                        "tensor_data_sha256",
                        "shape",
                        "dtype",
                        "channel_order",
                        "grid",
                        "chunk_index",
                        "folder",
                    )
                }
                for r in observer.forward_records
            ],
        },
    )
    write_json(folder / "stage_stats.json", record)
    return record


def diagnose_controlled_replay(
    source_dem_path: Path,
    historical_sr_path: Path,
    baseline_path: Path,
    checkpoint_path: Path,
    output_dir: Path,
    *,
    source_dem_vertical_scale: float,
    temporal_start: str,
    temporal_end: str,
    stac_api_url: str,
    stac_collection_id: str = "sentinel-2-l2a",
    max_cloud_cover: float = 30.0,
    device: str = "cpu",
    seed: int = 42,
    terrain_reference_path: Path = Path(
        "outputs/diagnostics/S01-I04-fathom/decomposition_diagnosis.json"
    ),
    roi_pixels: int = 256,
    only_rois: tuple[str, ...] | None = None,
    finalize_captured_run: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if finalize_captured_run:
        return finalize_saved_replay(output_dir)
    if device != "cpu":
        raise ValueError("This controlled local experiment requires explicit CPU, no automatic GPU")
    if (
        roi_pixels not in (256, 512)
        or seed < 0
        or not math.isfinite(source_dem_vertical_scale)
        or source_dem_vertical_scale <= 0
    ):
        raise ValueError("ROI size/seed/scale invalid")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("Replay output exists; never overwrite an earlier run")
    git = git_provenance()
    inputs = {
        "source_dem": _identity(source_dem_path),
        "sr": _identity(historical_sr_path),
        "baseline": _identity(baseline_path),
        "checkpoint": file_identity(checkpoint_path),
    }
    reference = json.loads(terrain_reference_path.read_text(encoding="utf-8"))
    for key in ("source_dem", "sr", "baseline"):
        if reference["inputs"][key] != inputs[key]:
            raise ValueError(
                f"I04 {key} input identity differs; fixed terrain classes cannot be reused"
            )
    if reference["parameters"]["source_dem_vertical_scale"] != source_dem_vertical_scale:
        raise ValueError("I04 terrain vertical scale differs")
    local_config = RealLocalPipelineConfig.from_values(
        fabdem_path=source_dem_path,
        checkpoint_path=checkpoint_path,
        output_dir=output_dir,
        device=device,
        temporal_start=temporal_start,
        temporal_end=temporal_end,
        max_cloud_cover_percent=max_cloud_cover,
        stac_api_url=stac_api_url,
        stac_collection_id=stac_collection_id,
        max_output_pixels=1_500_000,
    )
    execution_config = RealPipelineExecutionConfig(
        temporal_start=date.fromisoformat(temporal_start),
        temporal_end=date.fromisoformat(temporal_end),
        max_cloud_cover_percent=max_cloud_cover,
        dem_vertical_scale=source_dem_vertical_scale,
        max_output_pixels=1_500_000,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    if progress:
        progress("Selecting ROIs with unchanged I04 terrain classes")
    with rasterio.open(source_dem_path) as source, rasterio.open(historical_sr_path) as historical:
        rois = select_rois(
            source, historical, source_dem_vertical_scale, reference, seed, roi_pixels
        )
        profiles = {"source_dem": _grid(source), "historical_sr": _grid(historical)}
    if only_rois is not None:
        unknown = set(only_rois) - {r["name"] for r in rois}
        if unknown:
            raise ValueError(f"Unknown ROI names {unknown}")
        rois = [r for r in rois if r["name"] in only_rois]
    manifest = {
        "schema_version": "controlled-replay-manifest.v1",
        "started_at_utc": datetime.now(UTC).isoformat(),
        "inputs": inputs,
        "git": git,
        "profiles": profiles,
        "local_pipeline_configuration": local_config.as_dict(),
        "execution_configuration": {
            **asdict(execution_config),
            "temporal_start": temporal_start,
            "temporal_end": temporal_end,
        },
        "roi_selection": rois,
        "terrain_reference": file_identity(terrain_reference_path),
        "command": [sys.executable, *sys.argv],
        "provenance_status": REPLAY_STATUS,
        "historical_provenance": "approximate; no exact historical replay claimed",
    }
    write_json(output_dir / "replay_manifest.json", manifest)
    if progress:
        progress("Loading real checkpoint strictly on CPU")
    executor = _build_default_executor(local_config)
    runner = executor._delegate._tiled_runner._model
    inspection = runner.inspect_checkpoint().as_metadata()
    runner._load_model().model.eval()
    import torch

    torch.manual_seed(seed)
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    inspection.update(
        epoch=checkpoint.get("epoch"),
        global_step=checkpoint.get("global_step"),
        lightning_version=checkpoint.get("pytorch-lightning_version"),
        hyper_parameters_present="hyper_parameters" in checkpoint,
    )
    del checkpoint
    software = {
        "Python": platform.python_version(),
        "PyTorch": torch.__version__,
        "NumPy": np.__version__,
        "Rasterio": rasterio.__version__,
        "GDAL": rasterio.__gdal_version__,
        "device": device,
        "torch_num_threads": torch.get_num_threads(),
        "model_training": runner._load_model().model.training,
        "inference_context": "torch.inference_mode in unchanged PyTorchModelRunner.predict",
    }
    provenance = {
        "git": git,
        "inputs": inputs,
        "checkpoint": inspection,
        "software": software,
        "execution_configuration": manifest["execution_configuration"],
        "stac_endpoint": stac_api_url,
        "stac_collection": stac_collection_id,
        "temporal_start": temporal_start,
        "temporal_end": temporal_end,
        "cloud_filter_percent": max_cloud_cover,
        "local_inference_parameters": {
            "tile_size": local_config.tile_size,
            "tile_overlap": local_config.tile_overlap,
            "merge_strategy": executor._delegate._tiled_runner.planner.config.merge_strategy.value,
            "chunk_size_arc_minutes": local_config.chunk_size_arc_minutes,
            "chunk_overlap_arc_seconds": local_config.chunk_overlap_arc_seconds,
        },
    }
    records = []
    regression_done = False
    for roi in rois:
        if progress:
            progress(f"ROI {roi['name']}: running current real pipeline")
        if roi["status"] == "blocked":
            records.append(roi)
            continue
        try:
            result = run_roi(
                roi,
                output_dir / f"roi_{roi['name']}",
                executor,
                runner,
                source_dem_path,
                source_dem_vertical_scale,
                reference,
                provenance,
                execution_config,
                tensor_replay=roi["name"] in {"ocean_core", "flat_land", "steep_rough"},
                regression=not regression_done and roi["name"] != "multichunk_control",
            )
            regression_done |= result["observer_equivalence"] is not None
            records.append(result)
            if progress:
                raw_mae = result["P_raw"]["mean_abs"]
                applied_mae = result["final"]["stats"]["A_effective"]["mean_abs"]
                progress(
                    f"ROI {roi['name']}: succeeded; raw MAE={raw_mae}, effective MAE={applied_mae}"
                )
        except Exception as error:
            # External acquisition/model failures are scientific blocked outcomes;
            # no alternate provider, synthetic input or threshold repair is attempted.
            failure = (
                error.as_dict()
                if hasattr(error, "as_dict")
                else {
                    "type": type(error).__name__,
                    "message": str(error),
                    "code": str(getattr(error, "code", "")),
                    "details": dict(getattr(error, "details", {})),
                }
            )
            record = {
                "name": roi["name"],
                "status": "blocked",
                "selection": roi,
                "failure": failure,
                "provenance_status": "blocked",
                "no_alternate_data_or_inference": True,
            }
            write_json(output_dir / f"roi_{roi['name']}" / "blocked.json", record)
            records.append(record)
            if progress:
                progress(f"ROI {roi['name']}: blocked: {failure.get('message', failure)}")
    unchanged = {
        key: (
            _identity(Path(identity["path"])) == identity
            if key != "checkpoint"
            else file_identity(checkpoint_path) == identity
        )
        for key, identity in inputs.items()
    }
    if not all(unchanged.values()):
        raise ValueError("Source/checkpoint/historical inputs changed during execution")
    after = git_provenance()
    if any(after[key] != git[key] for key in ("branch", "commit", "main_commit", "v1_0_0_commit")):
        raise ValueError("Protected Git reference changed during replay")
    report = assemble_replay_report(manifest, records, inspection, software, unchanged)
    write_replay_reports(report, output_dir)
    return report


def assemble_replay_report(
    manifest: dict[str, Any],
    records: list[dict[str, Any]],
    inspection: dict[str, Any],
    software: dict[str, Any],
    unchanged: dict[str, bool],
) -> dict[str, Any]:
    """Build the same report from live records or authenticated captured records."""
    succeeded = sum(r["status"] == "succeeded" for r in records)
    report = {
        "schema_version": "controlled-pipeline-replay.v1",
        "status": "succeeded"
        if succeeded == len(records)
        else "partial"
        if succeeded
        else "blocked",
        "provenance_status": REPLAY_STATUS if succeeded else "blocked",
        "manifest": manifest,
        "checkpoint": inspection,
        "software": software,
        "input_immutability": unchanged,
        "protected_git_refs_unchanged": True,
        "channel_order": list(load_default_input_schema().channel_order),
        "mask_semantics": (
            "channel nodata_mask is DEM validity: 1 valid, 0 invalid; float32 in X,"
            " not ocean/cloud mask"
        ),
        "threshold": {
            "value": manifest["execution_configuration"]["max_abs_residual_m"],
            "comparator": "not finite OR abs(P_candidate)>threshold",
            "boundary_values": "+50 and -50 accepted at valid pixels",
            "rejected_action": "replace correction by 0, not clip",
            "stage": "after tile feather merge; raw forward tiles are not individually thresholded",
        },
        "stages": {
            "P_raw": "per forward, [1,1,H,W], unverified network unit; no inverse normalization",
            "P_candidate": "tiled merged residual, pixel-unique per local chunk",
            "A_local": "accepted candidate under exact production mask/threshold",
            "A_effective": (
                "single chunk: A_local; multichunk: U minus observed weighted/repaired "
                "base, includes local quantization and float32 blend"
            ),
            "Q_round": "C_current-U, final rounding/export only",
        },
        "ROIs": records,
        "limitations": list(LIMITATIONS),
        "finished_at_utc": datetime.now(UTC).isoformat(),
        "generated_root_products": [
            "controlled_replay.json",
            "controlled_replay.md",
            "replay_manifest.json",
        ],
    }
    report["anchor_observations"] = {
        r["name"]: captured_anchor_observations(r)
        for r in records
        if r["status"] == "succeeded" and r.get("historical_anchor")
    }
    south = {
        r["name"]: r for r in records if r["status"] == "succeeded" and "south_edge" in r["name"]
    }
    if len(south) == 2:
        report["south_edge_control_comparison"] = compare_stage_overlap(
            *[
                Path(south[name]["raw_forward_records"][0]["folder"]).parents[2]
                for name in ("historical_south_edge_interior", "historical_south_edge_boundary")
            ]
        )
    report["questions"] = replay_answers(report)
    return report


def captured_anchor_observations(roi: dict[str, Any]) -> dict[str, Any]:
    """Sample existing tensors/masks at an anchor; never execute another forward."""
    x, y = roi["selection"]["center_xy"]
    observations = []
    for forward in roi["raw_forward_records"]:
        g = forward["grid"]
        col, row = ~Affine(*g["transform"]) * (x, y)
        cc, rr = math.floor(col), math.floor(row)
        if not (0 <= cc < g["width"] and 0 <= rr < g["height"]):
            continue
        tensor, _ = load_captured_tensor(
            Path(forward["file"]["path"]), forward["tensor_logical_sha256"]
        )
        with np.load(forward["raw_output_file"]["path"], allow_pickle=False) as saved:
            value = float(saved["P_raw"][0, 0, rr, cc])
        observations.append(
            {
                "forward_index": forward["forward_index"],
                "chunk_index": forward["chunk_index"],
                "P_raw": value,
                "dem_base_channel": float(tensor[0, 0, rr, cc]),
                "model_mask_channel": float(tensor[0, -1, rr, cc]),
                "cell_center_xy": list(Affine(*g["transform"]) * (cc + 0.5, rr + 0.5)),
                "pixel_row_col": [rr, cc],
            }
        )
    masks = {}
    anchor = roi["historical_anchor"]
    if anchor.get("status") != "outside_current_output":
        folder = Path(roi["raw_forward_records"][0]["folder"]).parents[2]
        with rasterio.open(folder / "stages_masks.tif") as dataset:
            window = Window(anchor["current_col"], anchor["current_row"], 1, 1)
            masks = {
                name: int(dataset.read(index, window=window)[0, 0])
                for index, name in enumerate(dataset.descriptions, 1)
            }
    return {
        "sampling": "cell footprint containing spatial anchor; actual cell centers reported",
        "raw_forward_observations": observations,
        "output_cell_masks": masks,
        "anchor_in_output": anchor.get("status") != "outside_current_output",
    }


def compare_stage_overlap(first: Path, second: Path) -> dict[str, Any]:
    """Compare captured stages on their common lattice without resampling or inference."""
    with (
        rasterio.open(first / "stages_float.tif") as a,
        rasterio.open(second / "stages_float.tif") as b,
    ):
        if a.crs != b.crs or a.res != b.res:
            return {"status": "incompatible grids; no resampling performed"}
        offset = ~a.transform * (b.transform.c, b.transform.f)
        if any(abs(v - round(v)) > 1e-6 for v in offset):
            return {"status": "incompatible pixel lattice; no resampling performed"}
        bounds = (
            max(a.bounds.left, b.bounds.left),
            max(a.bounds.bottom, b.bounds.bottom),
            min(a.bounds.right, b.bounds.right),
            min(a.bounds.top, b.bounds.top),
        )
        if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            return {"status": "no spatial intersection"}
        wa, wb = (
            rasterio.windows.from_bounds(*bounds, transform=d.transform)
            .round_offsets()
            .round_lengths()
            for d in (a, b)
        )
        stages = {}
        for name in a.descriptions:
            if name in b.descriptions:
                stages[name] = difference_statistics(
                    a.read(a.descriptions.index(name) + 1, window=wa),
                    b.read(b.descriptions.index(name) + 1, window=wb),
                )
    mask_changes = {}
    with (
        rasterio.open(first / "stages_masks.tif") as a,
        rasterio.open(second / "stages_masks.tif") as b,
    ):
        for name in a.descriptions:
            if name in b.descriptions:
                left = a.read(a.descriptions.index(name) + 1, window=wa)
                right = b.read(b.descriptions.index(name) + 1, window=wb)
                mask_changes[name] = int((left != right).sum())
    return {
        "status": "same lattice overlap; float32 stage TIFF comparison",
        "bounds": list(bounds),
        "stages": stages,
        "mask_changed_counts": mask_changes,
        "scope": "common output cells only; excluded anchor cannot isolate interior versus edge",
    }


def finalize_saved_replay(output_dir: Path) -> dict[str, Any]:
    """Recover a missing report without acquiring data or repeating model inference."""
    if any(
        (output_dir / name).exists() for name in ("controlled_replay.json", "controlled_replay.md")
    ):
        raise ValueError("Final report exists; never overwrite an earlier report")
    manifest = json.loads((output_dir / "replay_manifest.json").read_text(encoding="utf-8"))
    current = git_provenance()
    for key in ("branch", "commit", "main_commit", "v1_0_0_commit"):
        if current[key] != manifest["git"][key]:
            raise ValueError("Protected Git reference differs from the captured run")
    unchanged = {
        key: (
            file_identity(Path(identity["path"])) == identity
            if key == "checkpoint"
            else _identity(Path(identity["path"])) == identity
        )
        for key, identity in manifest["inputs"].items()
    }
    if not all(unchanged.values()):
        raise ValueError("Captured-run input/checkpoint identity changed")
    records = []
    for selection in manifest["roi_selection"]:
        folder = output_dir / f"roi_{selection['name']}"
        record = json.loads((folder / "stage_stats.json").read_text(encoding="utf-8"))
        if record["name"] != selection["name"] or record["status"] != "succeeded":
            raise ValueError("Missing or unsuccessful captured ROI; no fabricated recovery")
        for forward in record["raw_forward_records"]:
            for identity in (forward["file"], forward["raw_output_file"]):
                if file_identity(Path(identity["path"])) != identity:
                    raise ValueError("Captured tensor/raw output file identity changed")
            tensor, _ = load_captured_tensor(
                Path(forward["file"]["path"]), forward["tensor_logical_sha256"]
            )
            for channel, stats in enumerate(forward["channels"]):
                stats["count_exact_zero"] = int((tensor[0, channel] == 0).sum())
        records.append(record)
    provenance = records[0]["raw_forward_records"][0]
    report = assemble_replay_report(
        manifest, records, provenance["checkpoint"], provenance["software"], unchanged
    )
    report["report_recovery"] = {
        "method": "authenticated stage_stats + exact saved tensor/raw file identities",
        "reason": "root Markdown serialization failed after all successful real ROI captures",
        "model_inference_repeated": False,
        "stac_acquisition_repeated": False,
        "captured_arrays_overwritten": False,
        "original_execution_code_files": manifest["git"]["code_files"],
        "report_finalization_code_files": current["code_files"],
        "finished_at_meaning": "report finalization time, not original forward time",
        "command": [sys.executable, *sys.argv],
    }
    write_replay_reports(report, output_dir)
    return report


def replay_answers(report: dict[str, Any]) -> dict[str, Any]:
    rois = {r["name"]: r for r in report["ROIs"]}

    def success(name: str) -> Any:
        roi = rois.get(name)
        return roi if roi and roi["status"] == "succeeded" else None

    ocean = success("ocean_core")
    ocean_answer: str | dict[str, Any] = (
        "D: blocked or not executed; the experiment cannot distinguish."
    )
    if ocean:
        raw = ocean["P_raw"]
        applied = ocean["final"]["stats"]["A_effective"]
        final = ocean["final"]["stats"]["C_current"]
        mask = ocean["local_chunks"][0]["masks"]
        ocean_answer = {
            "classification": (
                "A: approximately zero by abs<=0.01 criterion in pipeline numerical convention"
            )
            if raw["pct_abs_gt_0_01"] < 1
            else "B: nonzero signal discarded/masked"
            if applied["max"] == applied["min"] == 0 and mask["source_invalid_count"]
            else (
                "D: current nonzero signal may be applied; the historical ocean "
                "mechanism is not isolated by this ROI"
            ),
            "P_raw": raw,
            "A_effective": applied,
            "C_current": final,
            "mask_counts": mask,
            "spectral_input": (
                "per-forward channel statistics quantify RGB/NIR/NDVI values reaching "
                "the forward; no causal Sentinel attribution without forbidden ablation"
            ),
            "quantization": (
                "nonzero accepted corrections below rounding resolution can produce "
                "final zero without a mask"
            ),
        }
    terrain = {
        name: {
            "MAE_P_raw": roi["P_raw"]["mean_abs"],
            "MAE_A_effective": roi["final"]["stats"]["A_effective"]["mean_abs"],
            "terrain": roi["terrain"],
        }
        for name in ("flat_land", "moderate_slope", "steep_rough", "valley_like")
        if (roi := success(name))
    }
    ordered = [
        terrain[name] for name in ("flat_land", "moderate_slope", "steep_rough") if name in terrain
    ]
    trend = {
        key: all(a[key] < b[key] for a, b in zip(ordered, ordered[1:], strict=False))
        if len(ordered) == 3
        else None
        for key in ("MAE_P_raw", "MAE_A_effective")
    }
    positive = success("historical_positive_extreme")
    south = {
        name: roi["historical_anchor"]
        for name in ("historical_south_edge_interior", "historical_south_edge_boundary")
        if (roi := success(name))
    }
    multi = success("multichunk_control")
    return {
        "1": report["channel_order"],
        "2": report["mask_semantics"],
        "3": (
            "Exact float32 [1,7,H,W] tensors captured at the current module "
            "forward, one NPZ per tile/chunk; untiled stack is not mislabeled as X."
        ),
        "4": (
            "Raw network unit unverified from training; current pipeline interprets"
            " the unscaled numeric output as meters."
        ),
        "5": (
            "Raw tile outputs participate in feathering before candidate "
            "validation; not directly identical to applied residual."
        ),
        "6": (
            "No gain, offset or denormalization in model runner; tensor-to-grid "
            "conversion and tile merge precede P_candidate."
        ),
        "7": report["threshold"],
        "8": {
            r["name"]: {
                "raw_forward_abs_gt_50_count": sum(
                    f["mask_counts"]["raw_finite_abs_gt_50"] for f in r["raw_forward_records"]
                ),
                "candidate_rejection": r["final"]["rejection"],
            }
            for r in report["ROIs"]
            if r["status"] == "succeeded"
        },
        "9": (
            "Rejected valid-pixel correction becomes zero; source-invalid pixels "
            "are -9999 rather than base plus correction. Normal ModelOutput rejects"
            " NaN/Inf before composition."
        ),
        "10": report["stages"]["A_effective"],
        "11": {
            r["name"]: r["final"]["closure"] for r in report["ROIs"] if r["status"] == "succeeded"
        },
        "12": {
            r["name"]: r["final"]["stats"]["Q_round"]
            for r in report["ROIs"]
            if r["status"] == "succeeded"
        },
        "13": ocean_answer,
        "14": {
            "increasing_in_these_ROIs": trend["MAE_P_raw"],
            "measurements": terrain,
            "scope": (
                "consistent/inconsistent with previous pattern in these ROIs only, no "
                "global causal test"
            ),
        },
        "15": {
            "increasing_in_these_ROIs": trend["MAE_A_effective"],
            "scope": "same selected ROIs; no global statistical claim",
        },
        "16": {
            "current_anchor": positive["historical_anchor"],
            "current_raw_max": positive["P_raw"]["max"],
            "raw_abs_gt_50_count": positive["P_raw"]["count_abs_gt_50"],
            "large_positive_event_reproduced": False
            if positive["P_raw"]["max"] < 50
            and positive["final"]["stats"]["A_effective"]["max"] < 50
            else "see actual stages; presence alone does not authenticate historical cause",
            "raw_anchor_observations": report["anchor_observations"].get(positive["name"]),
            "historical_anchor_context": (
                "T~53.145443, effective R~69.730262 under approximate historical B; "
                "spatial anchor only"
            ),
        }
        if positive
        else "blocked/not executed",
        "17": (
            "A raw forward >+50 can influence an accepted merged candidate <=50. A "
            "merged candidate >+50 is replaced by zero. Rounding/base/chunk stages "
            "must not be equated to raw forward values."
        ),
        "18": {
            "anchors": south,
            "guaranteed_no_negative_correction_below_minus_100": {
                name: bool(
                    rois[name]["final"]["stats"]["A_effective"]["min"]
                    + rois[name]["final"]["stats"]["Q_round"]["min"]
                    > -100
                )
                for name in south
            },
            "raw_anchor_observations": {
                name: report["anchor_observations"].get(name) for name in south
            },
        }
        if south
        else "blocked/not executed",
        "19": {
            "comparison": report.get("south_edge_control_comparison"),
            "limitation": (
                "If interior_control_realized is false, source/grid construction lacks"
                " the required interior context. An excluded anchor cannot be used"
                " for interior-versus-edge isolation."
            ),
        },
        "20": multi["final"].get("blend_check") if multi else "blocked/not executed",
        "21": {
            r["name"]: r["tensor_replay"]
            for r in report["ROIs"]
            if r["status"] == "succeeded" and r["tensor_replay"]
        },
        "22": (
            "Direct current input/output/stage capture plus unchanged default-path "
            "regression; precise production masks, thresholds, merge, composition "
            "and quantization are observable for successful ROIs."
        ),
        "23": (
            "Historical Sentinel assets, original grids/chunks/masks/feathering and"
            " mosaic assembly remain unverified; current behavior cannot "
            "authenticate historical causes."
        ),
    }


def write_replay_reports(report: dict[str, Any], output_dir: Path) -> None:
    lines = [
        "# S01-I06 — Replay controlado da inferência",
        "",
        f"Status: {report['status']}; proveniência: {report['provenance_status']}.",
        "",
        (
            "Replay atual, sem reconstrução histórica. Estatísticas P_raw contam "
            "observações de forward com halos repetidos; A_effective usa pixels "
            "finais elegíveis. Unidades brutas do treino continuam não comprovadas."
        ),
        "",
        "## Resumo por ROI",
        "",
    ]
    lines += markdown_table(
        (
            "ROI",
            "Status",
            "MAE P_raw",
            "Min raw",
            "Max raw",
            "MAE A_effective",
            "Rejected",
            "Quantização max abs",
        ),
        [
            [
                r["name"],
                r["status"],
                r.get("P_raw", {}).get("mean_abs"),
                r.get("P_raw", {}).get("min"),
                r.get("P_raw", {}).get("max"),
                r.get("final", {}).get("stats", {}).get("A_effective", {}).get("mean_abs"),
                r.get("final", {}).get("rejection", {}).get("rejected_count"),
                max(
                    abs(r["final"]["stats"]["Q_round"]["min"]),
                    abs(r["final"]["stats"]["Q_round"]["max"]),
                )
                if r["status"] == "succeeded" and r["final"]["stats"]["Q_round"]["count"]
                else None,
            ]
            for r in report["ROIs"]
        ],
    )
    for roi in report["ROIs"]:
        lines += [f"## {roi['name']}", "", f"Status: {roi['status']}", ""]
        if roi["status"] != "succeeded":
            lines += [json.dumps(roi.get("failure", roi.get("reason")), ensure_ascii=False), ""]
            continue
        lines += [
            f"Seleção: {roi['selection']['selection_method']}",
            "",
            f"Coordenadas: {roi['selection'].get('center_lon_lat')}; "
            f"bounds: {roi['selection']['bounds']}",
            "",
            f"Grid atual: {roi['target_grid']}",
            "",
            f"Sentinel: {[s['item_id'] for s in roi['Sentinel_items']]}",
            "",
            f"Channel order: {report['channel_order']}",
            "",
            report["mask_semantics"],
            "",
            f"Mean slope: {roi['terrain']['mean_slope_degrees']}; "
            f"median slope: {roi['terrain']['median_slope_degrees']}; "
            f"mean roughness: {roi['terrain']['mean_roughness_m']}",
            "",
        ]
        lines += markdown_table(
            (
                "Stage",
                "Count",
                "Mean",
                "MAE",
                "RMSE contra zero",
                "Min",
                "Max",
                "P01",
                "P05",
                "P50",
                "P95",
                "P99",
            ),
            [
                [
                    name,
                    *[
                        stats.get(k)
                        for k in (
                            "count",
                            "mean",
                            "mean_abs",
                            "rmse",
                            "min",
                            "max",
                            "P01",
                            "P05",
                            "P50",
                            "P95",
                            "P99",
                        )
                    ],
                ]
                for name, stats in [("P_raw", roi["P_raw"]), *roi["final"]["stats"].items()]
            ],
        )
        replay_differences = [
            (r["exact_equal"], r["max_abs_difference"], r["same_tensor_delivered"])
            for r in roi["tensor_replay"]
        ]
        lines += [
            f"Rejeições/aceites: {roi['final']['rejection']}",
            "",
            f"Closure: {roi['final']['closure']}",
            "",
            f"Anchor atual: {roi['historical_anchor']}",
            "",
            f"Replay do tensor: {replay_differences}",
            "",
            (
                "Metadata completo de máscaras, canais, terrenos, assets, percentuais e"
                " closures no stage_stats.json da ROI."
            ),
            "",
        ]
        if "blend_check" in roi["final"]:
            lines += [
                "Decomposição multichunk e blend:",
                "",
                json.dumps(roi["final"]["blend_check"], ensure_ascii=False),
                "",
            ]
    lines += ["## Perguntas obrigatórias", ""]
    for key, value in report["questions"].items():
        answer = (
            json.dumps(value, ensure_ascii=False, default=json_metadata_default)
            if not isinstance(value, str)
            else value
        )
        lines += [
            f"{key}. {answer}",
            "",
        ]
    lines += ["## Limitações", "", *[f"- {v}" for v in report["limitations"]], ""]
    write_json(output_dir / "controlled_replay.json", report)
    with (output_dir / "controlled_replay.md").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines))
