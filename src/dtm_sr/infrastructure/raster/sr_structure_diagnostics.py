"""Streaming diagnostic summaries, declared processing grids and 1-D profiles."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from rasterio.crs import CRS
from rasterio.windows import Window

from dtm_sr.infrastructure.raster.sr_diagnostics import (
    FloatArray,
    StreamingStatistics,
    _read,
)

BORDERS = (0, 1, 2, 5, 10, 32)
THRESHOLDS = (1, 2, 5, 10, 20, 50)
ZERO_THRESHOLDS = (0.0, 0.001, 0.01, 0.05, 0.1)
SEAM_BOUNDS = (1, 2, 4, 8, 16)


def file_identity(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path.resolve()), "sha256": digest, "size_bytes": path.stat().st_size}


class Summary:
    """Reuse the established sampler/moments, with additional exact counters."""

    def __init__(self, sample_size: int, seed: int) -> None:
        self.stats = StreamingStatistics(sample_size=sample_size, seed=seed)
        self.above = np.zeros(len(THRESHOLDS), dtype=np.int64)
        self.zero = np.zeros(len(ZERO_THRESHOLDS), dtype=np.int64)
        self.negative = self.positive = self.negative50 = 0

    def update(self, values: FloatArray) -> None:
        values = values.ravel()
        self.stats.update(values)
        absolute = np.abs(values)
        self.above += [np.count_nonzero(absolute > t) for t in THRESHOLDS]
        self.zero += [np.count_nonzero(absolute <= t) for t in ZERO_THRESHOLDS]
        self.negative += int(np.count_nonzero(values < -1))
        self.positive += int(np.count_nonzero(values > 1))
        self.negative50 += int(np.count_nonzero(values < -50))

    def report(self) -> dict[str, Any]:
        n = self.stats.count
        base = self.stats.report() if n else {}
        quantiles = base.get("percentiles", {})
        return {
            "valid_pixel_count": n,
            "count": n,
            "mean_delta": base.get("mean"),
            "mean_abs_delta": base.get("mae_surface_difference"),
            "std_delta": base.get("std_population"),
            "rmse_surface_difference": base.get("rmse_surface_difference"),
            "min": base.get("min"),
            "max": base.get("max"),
            **{p: quantiles.get(p) for p in ("P05", "P50", "P95", "P99")},
            **{
                f"pct_abs_gt_{t}": 100 * int(c) / n if n else None
                for t, c in zip(THRESHOLDS, self.above, strict=True)
            },
            "count_delta_lt_minus_50": self.negative50,
            "pct_delta_lt_minus_1": 100 * self.negative / n if n else None,
            "pct_delta_gt_plus_1": 100 * self.positive / n if n else None,
            "zero_counts": [
                {
                    "absolute_threshold_inclusive_m": t,
                    "count": int(c),
                    "percent": 100 * int(c) / n if n else None,
                }
                for t, c in zip(ZERO_THRESHOLDS, self.zero, strict=True)
            ],
            "distribution": base.get("distribution", {"estimated": False, "sample_size": 0}),
        }


def interior_mask(window: Window, width: int, height: int, border: int) -> Any:
    r = np.arange(int(window.height))[:, None] + int(window.row_off)
    c = np.arange(int(window.width))[None, :] + int(window.col_off)
    return (r >= border) & (r < height - border) & (c >= border) & (c < width - border)


class ClassSummary:
    def __init__(self, labels: tuple[str, ...], capacity: int, seed: int) -> None:
        self.labels = labels
        self.groups = [Summary(capacity, seed + i) for i in range(len(labels))]

    def update(self, delta: FloatArray, classes: FloatArray, valid: Any) -> None:
        for i, group in enumerate(self.groups):
            group.update(delta[valid & (classes == i)])

    def report(self) -> dict[str, Any]:
        total = sum(s.stats.count for s in self.groups)
        return {
            "eligible_pixel_count": total,
            "classes": [
                {
                    "class": name,
                    "code": i,
                    "percent": 100 * s.stats.count / total if total else None,
                    **s.report(),
                }
                for i, (name, s) in enumerate(zip(self.labels, self.groups, strict=True))
            ],
        }


class ProcessingGrid:
    """Only evaluate explicit full-axis boundaries on the verified SR grid."""

    def __init__(self, path: Path | None, sr: Any) -> None:
        self.layers: dict[str, dict[str, Any]] = {}
        self.metadata: dict[str, Any] = {
            "status": "not_executed",
            "reason": "pipeline metadata not supplied",
        }
        if path is None:
            return
        if path.stat().st_size > 16_000_000:
            raise ValueError("Pipeline metadata exceeds 16 MB.")
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.metadata = {
            "status": "not_executed",
            "input": file_identity(path),
            "reason": "metadata lacks boundary geometry; sizes alone are insufficient",
        }
        grid = raw.get("diagnostic_processing_grid")
        if grid is None:
            return
        if (
            CRS.from_user_input(grid["crs"]) != sr.crs
            or grid["width"] != sr.width
            or grid["height"] != sr.height
            or list(sr.transform)[:6] != grid["transform"]
        ):
            raise ValueError("Pipeline metadata grid does not exactly identify the SR grid.")
        if grid.get("geometry_kind") != "full_axis_boundaries":
            raise ValueError(
                "Unsupported processing geometry; require explicit full_axis_boundaries."
            )
        for name in ("tiles", "chunks"):
            layer = grid.get("layers", {}).get(name)
            if layer is None:
                continue
            for key, size in (("x_edges_pixels", sr.width), ("y_edges_pixels", sr.height)):
                values = np.array(layer.get(key, []), dtype=float)
                if (
                    values.ndim != 1
                    or not np.isfinite(values).all()
                    or np.any((values <= 0) | (values >= size))
                ):
                    raise ValueError(
                        "Processing edges must be finite internal pixel-edge coordinates."
                    )
                layer[key] = sorted(set(values.tolist()))
            if not layer["x_edges_pixels"] and not layer["y_edges_pixels"]:
                raise ValueError("Processing layer contains no internal edges.")
            self.layers[name] = layer
        self.metadata.update(
            status="executed" if self.layers else "not_executed",
            geometry_kind="full_axis_boundaries",
            layers=self.layers,
            reason=None if self.layers else "no layers supplied",
        )

    def distances(self, name: str, window: Window) -> FloatArray:
        layer = self.layers[name]

        def nearest(values: FloatArray, edges: list[float]) -> FloatArray:
            if not edges:
                return np.full(values.shape, np.inf)
            edge: FloatArray = np.array(edges, dtype=np.float64)
            at = np.searchsorted(edge, values)
            return np.minimum(
                np.abs(values - edge[np.clip(at, 0, len(edge) - 1)]),
                np.abs(values - edge[np.clip(at - 1, 0, len(edge) - 1)]),
            )

        x = np.arange(int(window.width), dtype=float) + window.col_off + 0.5
        y = np.arange(int(window.height), dtype=float) + window.row_off + 0.5
        return np.minimum(
            nearest(x, layer["x_edges_pixels"])[None, :],
            nearest(y, layer["y_edges_pixels"])[:, None],
        )


def seam_classes(distance: FloatArray) -> FloatArray:
    """[0,1),[1,2),[2,4),[4,8),[8,16),[16,infinity)."""
    return np.searchsorted(SEAM_BOUNDS, distance, side="right").astype(float)


def directional_pairs(
    sr: Any, baseline: Any, window: Window
) -> tuple[FloatArray, Any, FloatArray, Any]:
    """Anchor pairs in core; right/bottom halo owns each cross-block pair exactly once."""
    h, w = int(window.height), int(window.width)
    expanded = Window(
        window.col_off,
        window.row_off,
        min(w + 1, sr.width - int(window.col_off)),
        min(h + 1, sr.height - int(window.row_off)),
    )
    left, lv = _read(sr, expanded)
    right, rv = _read(baseline, expanded)
    valid = lv & rv
    delta: FloatArray = np.zeros_like(left)
    delta[valid] = left[valid] - right[valid]
    nx, ny = min(w, delta.shape[1] - 1), min(h, delta.shape[0] - 1)
    dx = delta[:h, 1 : nx + 1] - delta[:h, :nx]
    dy = delta[1 : ny + 1, :w] - delta[:ny, :w]
    return dx, valid[:h, 1 : nx + 1] & valid[:h, :nx], dy, valid[1 : ny + 1, :w] & valid[:ny, :w]


def periodicity(sr: Any, baseline: Any, block_size: int, grid: ProcessingGrid) -> dict[str, Any]:
    """Five deterministic profiles per axis, <=8192 contiguous samples, no 2-D FFT."""
    profiles = []
    for axis, length, cross in (("row", sr.width, sr.height), ("column", sr.height, sr.width)):
        trim = min(32, max(0, length // 10))
        size = min(8192, length - 2 * trim)
        if size < 32:
            continue
        start = (length - size) // 2
        for index in sorted({int((cross - 1) * f) for f in (0.1, 0.3, 0.5, 0.7, 0.9)}):
            values = np.empty(size)
            valid = np.empty(size, dtype=bool)
            for offset in range(0, size, block_size):
                n = min(block_size, size - offset)
                window = (
                    Window(start + offset, index, n, 1)
                    if axis == "row"
                    else Window(index, start + offset, 1, n)
                )
                left, lv = _read(sr, window)
                right, rv = _read(baseline, window)
                values[offset : offset + n] = (left - right).ravel()
                valid[offset : offset + n] = (lv & rv).ravel()
            record: dict[str, Any] = {"axis": axis, "index": index, "start": start, "length": size}
            if not valid.all():
                profiles.append(
                    {**record, "status": "skipped", "reason": "invalid samples; no gap filling"}
                )
                continue
            t = np.arange(size)
            detrended = values - np.polyval(np.polyfit(t, values, 1), t)
            power = np.abs(np.fft.rfft(detrended * np.hanning(size))) ** 2
            periods = np.divide(
                size,
                np.arange(len(power)),
                out=np.full(len(power), np.inf),
                where=np.arange(len(power)) > 0,
            )
            usable = np.flatnonzero((periods >= 4) & (periods <= size / 4))
            peaks = sorted(usable, key=lambda i: (-power[i], int(i)))[:3]
            total = float(power[usable].sum())
            record.update(
                status="executed",
                residual_std=float(detrended.std()),
                peaks=[
                    {
                        "period_pixels": float(periods[i]),
                        "fraction_selected_band_power": float(power[i] / total),
                    }
                    for i in peaks
                ]
                if total > 1e-20
                else [],
            )
            compatible = []
            for layer_name, layer in grid.layers.items():
                edges = layer["x_edges_pixels" if axis == "row" else "y_edges_pixels"]
                if len(edges) < 3:
                    continue
                gaps = np.diff(edges)
                if not np.allclose(gaps, gaps[0], rtol=1e-6, atol=1e-6):
                    continue
                for peak in record["peaks"]:
                    if abs(peak["period_pixels"] / gaps[0] - 1) <= 0.05:
                        compatible.append(
                            {
                                "layer": layer_name,
                                "edge_spacing_pixels": float(gaps[0]),
                                "spectral_period_pixels": peak["period_pixels"],
                            }
                        )
            record["compatible_declared_edge_spacings_5pct"] = compatible
            profiles.append(record)
    executed = any(p["status"] == "executed" for p in profiles)
    return {
        "status": "executed" if executed else "not_executed",
        "reason": None if executed else "no complete valid profiles of at least 32 samples",
        "profiles": profiles,
        "method": "linear detrend + Hann + 1-D rFFT; three peaks, periods 4..length/4 pixels",
        "sampling": "fixed 10/30/50/70/90% positions; centered contiguous length <=8192",
        "processing_metadata_available": bool(grid.layers),
        "limitation": "exploratory peaks without significance test; terrain can produce peaks; "
        "no attribution to tile/chunk sizes without matched execution geometry",
    }
