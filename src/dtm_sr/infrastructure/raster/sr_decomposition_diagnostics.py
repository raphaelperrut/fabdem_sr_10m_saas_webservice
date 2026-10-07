"""S01-I04: bounded, read-only decomposition with an explicit production-base gate."""

from __future__ import annotations

import json
import math
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from rasterio.windows import Window

from dtm_sr.application.processing.grid_alignment import GridAlignmentService
from dtm_sr.domain.geospatial import GridSpec
from dtm_sr.infrastructure.raster import real_input_alignment as production
from dtm_sr.infrastructure.raster.sr_diagnostics import (
    GRID_ALIGNMENT_TOLERANCE_PIXELS,
    FloatArray,
    StreamingStatistics,
    _grid,
    _identity,
    _read,
    max_grid_corner_offset_pixels,
    validate_grids,
    windows,
)
from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import LABELS, _thresholds
from dtm_sr.infrastructure.raster.sr_spatial_diagnostics import native_block_feature
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import interior_mask
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import SourceTerrain, classify_terrain

COMPONENTS = {"T": "total", "I": "interpolation_component", "R": "effective_residual"}
THRESHOLDS = (0.01, 0.1, 0.5, 1, 2, 5, 10, 20, 50)
HIST_EDGES = (-20, -10, -5, -2, -1, -0.5, -0.1, -0.01, 0.01, 0.1, 0.5, 1, 2, 5, 10, 20)
GROUPS = {
    "dominance": ("residual_dominant", "interpolation_dominant", "comparable"),
    "direction": ("toward_baseline", "away_from_baseline", "unchanged"),
    "sign": ("reinforcing", "cancelling", "one_or_both_near_zero"),
}
SECTIONS = {
    "slope": "slope_decomposition",
    "roughness": "roughness_decomposition",
    "curvature": "curvature_decomposition",
    "position_intermediate": "terrain_position_decomposition",
    "combined": "combined_terrain_decomposition",
    "valley_like": "valley_like_decomposition",
}
RASTERS = {
    "B": "production_bilinear_base.tif",
    "R": "effective_deepdem_residual.tif",
    "I": "interpolation_component.tif",
}
KNOWN_EXTREMES = ((22300, 15891), (19961, 24909))


def threshold_key(value: float) -> str:
    return f"{value:g}".replace(".", "_")


def safe_ratio(numerator: float | None, denominator: float | None, epsilon: float) -> float | None:
    return (
        numerator / denominator
        if numerator is not None and denominator is not None and denominator > epsilon
        else None
    )


def interaction_classes(
    total: FloatArray, interpolation: FloatArray, residual: FloatArray, tolerance: float
) -> dict[str, Any]:
    """Strict inequalities, equality belongs to comparable/unchanged/near-zero."""
    ai, ar, at = np.abs(interpolation), np.abs(residual), np.abs(total)
    active = (ai > tolerance) & (ar > tolerance)
    same = np.signbit(interpolation) == np.signbit(residual)
    return {
        "dominance": np.where(ar > ai + tolerance, 0, np.where(ai > ar + tolerance, 1, 2)),
        "direction": np.where(at < ai - tolerance, 0, np.where(at > ai + tolerance, 1, 2)),
        "sign": np.where(active & same, 0, np.where(active & ~same, 1, 2)),
    }


def residual_histogram(values: FloatArray) -> Any:
    """Negative bins left-closed; center closed; positive bins right-closed."""
    codes = np.searchsorted(HIST_EDGES, values, side="right")
    positive = values >= 0.01
    codes[positive] = np.searchsorted(HIST_EDGES, values[positive], side="left")
    return np.bincount(codes, minlength=len(HIST_EDGES) + 1)


class ProductionBase:
    """Invoke the production preparation helper on each target window, without inference.

    Calling that helper proves the algorithm, not the historical artifact path.
    Missing execution identity, original grid transforms and chunk masks prohibit
    an exact-production claim. Unsupported helper geometry fails closed.
    """

    def __init__(
        self, source: Any, target: Any, scale: float, zero_is_nodata: bool, require_exact: bool
    ) -> None:
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("Source vertical scale must be finite and positive.")
        if source.count != 1 or source.crs is None or source.crs != target.crs:
            raise ValueError("Base reconstruction blocked: require one-band source in SR CRS.")
        for dataset in (source, target):
            a = dataset.transform
            if a.b != 0 or a.d != 0 or a.a <= 0 or a.e >= 0:
                raise ValueError(
                    "Base reconstruction blocked: production helper requires north-up grids."
                )
        if any(t > s for t, s in zip(target.res, source.res, strict=True)):
            raise ValueError(
                "Base reconstruction blocked: one native halo is unverified for downsampling."
            )
        self.source, self.target, self.scale, self.zero_is_nodata = (
            source,
            target,
            scale,
            zero_is_nodata,
        )
        current = (
            GridAlignmentService()
            .build_target_grid(production._raster_spec_from_dataset(source))
            .grid
        )
        self.provenance = {
            "status": "approximate",
            "source_function/module": (
                "dtm_sr.infrastructure.raster.real_input_alignment._read_preprocessed_fabdem_band"
            ),
            "source_function": "_read_preprocessed_fabdem_band",
            "source_module": "dtm_sr.infrastructure.raster.real_input_alignment",
            "source_vertical_scale": scale,
            "target_crs": str(target.crs),
            "target_transform": list(target.transform)[:6],
            "target_width": target.width,
            "target_height": target.height,
            "current_production_target_grid": {
                "crs": current.crs,
                "transform": list(current.transform),
                "width": current.width,
                "height": current.height,
            },
            "target_matches_current_full_production_grid": (
                list(current.transform) == list(target.transform)[:6]
                and current.width == target.width
                and current.height == target.height
            ),
            "resampling_method": "production rasterio.warp.reproject bilinear; source only",
            "rounding_policy": (
                "source float32 * explicit scale, numpy.round(2) before bilinear; "
                "B not rounded afterward"
            ),
            "mask_policy": (
                "production read_masks + finite + declared nodata; nearest validity; "
                "intersection with C/Q validity"
            ),
            "nodata_policy": "production float32 warp sentinel -3.4028235e38; invalid B -> NaN",
            "zero_is_nodata": zero_is_nodata,
            "chunk_policy": "bounded diagnostic windows; historical spatial chunks unknown",
            "overlap_policy": "production one-native-pixel source halo; historical overlap unknown",
            "feather_policy": (
                "not reconstructed: historical composed-chunk weights/validity/repair unknown"
            ),
            "algorithm_evidence": "direct invocation of unchanged production helper",
            "execution_evidence": None,
            "reason": (
                "No verified input/output job identity or original transformation history; "
                "composed chunk mosaic and repair cannot be reconstructed from final C alone."
            ),
        }
        if require_exact:
            raise ValueError(
                "Exact production base cannot be established: " + self.provenance["reason"]
            )

    def read(self, window: Window) -> tuple[FloatArray, Any]:
        affine = self.target.window_transform(window)
        grid = GridSpec(
            crs=str(self.target.crs),
            transform=tuple(affine)[:6],
            width=int(window.width),
            height=int(window.height),
            resolution=self.target.res,
        )
        values, invalid = production._read_preprocessed_fabdem_band(
            dataset=self.source,
            target_grid=grid,
            vertical_scale=self.scale,
            zero_is_nodata=self.zero_is_nodata,
        )
        return np.asarray(values, dtype=np.float64), ~np.asarray(invalid, dtype=bool)


class ComponentStatistics:
    def __init__(self, capacity: int, seed: int) -> None:
        self.stats = StreamingStatistics(sample_size=capacity, seed=seed)
        self.above = np.zeros(len(THRESHOLDS), dtype=np.int64)
        self.exact_zero = self.negative50 = 0

    def update(self, values: FloatArray) -> None:
        self.stats.update(values)
        absolute = np.abs(values)
        self.above += [np.count_nonzero(absolute > t) for t in THRESHOLDS]
        self.exact_zero += int(np.count_nonzero(values == 0))
        self.negative50 += int(np.count_nonzero(values < -50))

    def report(self) -> dict[str, Any]:
        n = self.stats.count
        raw = self.stats.report() if n else {}
        absolute_quantiles = (
            np.percentile(np.abs(self.stats.sample), [50, 95, 99]) if n else [None] * 3
        )
        return {
            "count": n,
            "mean": raw.get("mean"),
            "mean_abs": raw.get("mae_surface_difference"),
            "std_population": raw.get("std_population"),
            "rmse": raw.get("rmse_surface_difference"),
            "min": raw.get("min"),
            "max": raw.get("max"),
            **{f"P{p:02}": raw.get("percentiles", {}).get(f"P{p:02}") for p in (1, 5, 50, 95, 99)},
            **{
                f"abs_P{p}": float(v) if v is not None else None
                for p, v in zip((50, 95, 99), absolute_quantiles, strict=True)
            },
            **{
                f"pct_abs_gt_{threshold_key(t)}": 100 * int(c) / n if n else None
                for t, c in zip(THRESHOLDS, self.above, strict=True)
            },
            **{
                f"count_abs_gt_{threshold_key(t)}": int(c)
                for t, c in zip(THRESHOLDS, self.above, strict=True)
            },
            "pct_exact_zero": 100 * self.exact_zero / n if n else None,
            "count_lt_minus_50": self.negative50,
            "distribution": raw.get("distribution", {"estimated": False, "sample_size": 0}),
        }


class StreamingCorrelation:
    """Parallel centered covariance merge; no cancellation from large offsets."""

    def __init__(self) -> None:
        self.count = 0
        self.origin = np.zeros(2)
        self.mean = np.zeros(2)
        self.moment = np.zeros((2, 2))

    def update(self, x: FloatArray, y: FloatArray) -> None:
        if not x.size:
            return
        values = np.column_stack((x, y))
        if not self.count:
            self.origin = values[0].copy()
        values -= self.origin
        mean = values.mean(axis=0)
        centered = values - mean
        difference = mean - self.mean
        total = self.count + x.size
        self.moment += centered.T @ centered + np.outer(difference, difference) * (
            self.count * x.size / total
        )
        self.mean += difference * (x.size / total)
        self.count = int(total)

    def report(self) -> dict[str, Any]:
        denominator = math.sqrt(max(0.0, float(self.moment[0, 0] * self.moment[1, 1])))
        return {
            "count": self.count,
            "pearson": float(np.clip(self.moment[0, 1] / denominator, -1, 1))
            if denominator > 0
            else None,
        }


class DecompositionSummary:
    def __init__(self, capacity: int, seed: int, tolerance: float, epsilon: float = 1e-12) -> None:
        self.components = {key: ComponentStatistics(capacity, seed) for key in COMPONENTS}
        self.tolerance, self.epsilon = tolerance, epsilon
        self.counts = {key: np.zeros(3, dtype=np.int64) for key in GROUPS}
        self.sign_sums = np.zeros((3, 3))
        self.cross_sum = self.closure_abs_sum = self.closure_square_sum = self.closure_max = 0.0
        self.histogram = np.zeros(17, dtype=np.int64)
        self.correlations = {
            key: StreamingCorrelation()
            for key in ("I_T", "R_T", "I_R", "abs_I_abs_T", "abs_R_abs_T")
        }

    def update(self, total: FloatArray, interpolation: FloatArray, residual: FloatArray) -> None:
        for key, values in zip(COMPONENTS, (total, interpolation, residual), strict=True):
            self.components[key].update(values)
        if not total.size:
            return
        classes = interaction_classes(total, interpolation, residual, self.tolerance)
        for key, codes in classes.items():
            self.counts[key] += np.bincount(codes, minlength=3)
        for i in range(3):
            selected = classes["sign"] == i
            self.sign_sums[i] += [
                np.abs(v[selected]).sum() for v in (interpolation, residual, total)
            ]
        closure = total - (interpolation + residual)
        self.closure_abs_sum += float(np.abs(closure).sum())
        self.closure_square_sum += float(np.dot(closure, closure))
        self.closure_max = max(self.closure_max, float(np.abs(closure).max()))
        self.cross_sum += float(np.dot(interpolation, residual))
        self.histogram += residual_histogram(residual)
        for key, x, y in (
            ("I_T", interpolation, total),
            ("R_T", residual, total),
            ("I_R", interpolation, residual),
            ("abs_I_abs_T", np.abs(interpolation), np.abs(total)),
            ("abs_R_abs_T", np.abs(residual), np.abs(total)),
        ):
            self.correlations[key].update(x, y)

    def report(self) -> dict[str, Any]:
        n = self.components["T"].stats.count
        components = {k: v.report() for k, v in self.components.items()}
        result: dict[str, Any] = {"count": n, **{COMPONENTS[k]: v for k, v in components.items()}}
        for key, labels in GROUPS.items():
            result[key] = {
                label: {"count": int(count), "percent": 100 * int(count) / n if n else None}
                for label, count in zip(labels, self.counts[key], strict=True)
            }
            result.update(
                {f"pct_{label}": value["percent"] for label, value in result[key].items()}
            )
        for index, label in enumerate(GROUPS["sign"]):
            count = int(self.counts["sign"][index])
            result["sign"][label].update(
                {
                    f"mean_abs_{k}": float(v / count) if count else None
                    for k, v in zip(("I", "R", "T"), self.sign_sums[index], strict=True)
                }
            )
        for key, component in components.items():
            result[f"mean_abs_{key}"] = component["mean_abs"]
            result[f"rmse_{key}"] = component["rmse"]
            result[f"mean_{key}"] = component["mean"]
        result["direction"].update(
            mean_abs_I=result["mean_abs_I"],
            mean_abs_T=result["mean_abs_T"],
            delta_mean_abs=result["mean_abs_T"] - result["mean_abs_I"] if n else None,
        )
        result["residual_to_interpolation_mae_ratio"] = safe_ratio(
            result["mean_abs_R"], result["mean_abs_I"], self.epsilon
        )
        result["residual_to_total_mae_ratio"] = safe_ratio(
            result["mean_abs_R"], result["mean_abs_T"], self.epsilon
        )
        quadratic: dict[str, Any] = {
            f"mean_{k}_squared": v.stats.square_sum / n if n else None
            for k, v in self.components.items()
        }
        cross = 2 * self.cross_sum / n if n else None
        quadratic["two_mean_I_times_R"] = cross
        quadratic["closure_error"] = (
            quadratic["mean_T_squared"]
            - (quadratic["mean_I_squared"] + quadratic["mean_R_squared"] + cross)
            if n
            else None
        )
        for name, value in (
            ("I_squared", quadratic["mean_I_squared"]),
            ("R_squared", quadratic["mean_R_squared"]),
            ("cross", cross),
        ):
            quadratic[f"{name}_fraction_of_T_squared"] = safe_ratio(
                value, quadratic["mean_T_squared"], self.epsilon
            )
        result["quadratic_decomposition"] = quadratic
        result["decomposition_closure"] = {
            "count": n,
            "max_abs_error": self.closure_max if n else None,
            "mean_abs_error": self.closure_abs_sum / n if n else None,
            "rmse_error": math.sqrt(self.closure_square_sum / n) if n else None,
        }
        result["correlations"] = {k: v.report() for k, v in self.correlations.items()}
        result["effective_residual_histogram"] = histogram_report(self.histogram, n)
        result["abs_R_P50"], result["abs_R_P95"] = (
            components["R"]["abs_P50"],
            components["R"]["abs_P95"],
        )
        return result


def histogram_report(counts: Any, total: int) -> dict[str, Any]:
    bounds = (None, *HIST_EDGES, None)
    return {
        "domain_count": total,
        "interval_policy": (
            "negative [lower,upper); central [-0.01,+0.01]; "
            "positive (lower,upper]; unbounded tails strict"
        ),
        "bins": [
            {
                "lower": bounds[i],
                "upper": bounds[i + 1],
                "lower_inclusive": 0 < i <= 8,
                "upper_inclusive": 8 <= i < 16,
                "count": int(c),
                "percent": 100 * int(c) / total if total else None,
            }
            for i, c in enumerate(counts)
        ],
    }


def point_decomposition(
    row: int, col: int, c: float, q: float, b: float, tolerance: float
) -> dict[str, Any]:
    total, interpolation, residual = c - q, b - q, c - b
    classes = interaction_classes(
        np.array([total]), np.array([interpolation]), np.array([residual]), tolerance
    )
    return {
        "row": row,
        "col": col,
        "status": "executed",
        "C": c,
        "Q": q,
        "B": b,
        "T": total,
        "I": interpolation,
        "R": residual,
        **{key: GROUPS[key][int(value[0])] for key, value in classes.items()},
    }


def block_properties(
    total: FloatArray, interpolation: FloatArray, residual: FloatArray, tolerance: float
) -> dict[str, Any]:
    """Exact block aggregates without allocating samplers or retaining pixel records."""
    n = int(total.size)
    props: dict[str, Any] = {"valid_count": n}
    for key, values in zip(COMPONENTS, (total, interpolation, residual), strict=True):
        props.update(
            {
                f"mean_{key}": float(values.mean()) if n else None,
                f"mean_abs_{key}": float(np.abs(values).mean()) if n else None,
                f"rmse_{key}": float(np.sqrt(np.mean(values**2))) if n else None,
            }
        )
    classes = interaction_classes(total, interpolation, residual, tolerance)
    for key, labels in GROUPS.items():
        for code, label in enumerate(labels):
            props[f"pct_{label}"] = (
                100 * int(np.count_nonzero(classes[key] == code)) / n if n else None
            )
    for t in (1, 2, 5):
        props[f"pct_abs_R_gt_{t}"] = (
            100 * int(np.count_nonzero(np.abs(residual) > t)) / n if n else None
        )
    return props


def diagnose_decomposition(
    sr_path: Path,
    baseline_path: Path,
    source_dem_path: Path,
    output_dir: Path,
    *,
    source_dem_vertical_scale: float,
    block_size: int = 512,
    sample_size: int = 200_000,
    seed: int = 42,
    decomposition_equality_tolerance: float = 0.01,
    ratio_epsilon: float = 1e-12,
    base_zero_is_nodata: bool = False,
    require_exact_production_base: bool = False,
    write_bilinear_base_raster: bool = False,
    write_effective_residual_raster: bool = False,
    write_interpolation_component_raster: bool = False,
    known_extremes: tuple[tuple[int, int], ...] = KNOWN_EXTREMES,
) -> dict[str, Any]:
    """Two passes reuse I03c terrain thresholds; no input mutation or full-raster arrays."""
    import rasterio

    if block_size < 1 or sample_size < 1 or seed < 0:
        raise ValueError("block_size/sample_size must be positive and seed nonnegative.")
    if not math.isfinite(decomposition_equality_tolerance) or decomposition_equality_tolerance < 0:
        raise ValueError("Decomposition tolerance must be finite and nonnegative.")
    if not math.isfinite(ratio_epsilon) or ratio_epsilon <= 0:
        raise ValueError("Ratio epsilon must be finite and positive.")
    if source_dem_path.resolve() in {sr_path.resolve(), baseline_path.resolve()}:
        raise ValueError("Source DEM must be the original input, not SR/baseline.")
    raster_names = {
        k: RASTERS[k]
        for k, flag in zip(
            RASTERS,
            (
                write_bilinear_base_raster,
                write_effective_residual_raster,
                write_interpolation_component_raster,
            ),
            strict=True,
        )
        if flag
    }
    names = [
        "decomposition_diagnosis.json",
        "decomposition_diagnosis.md",
        "decomposition_blocks.geojson",
        *raster_names.values(),
    ]
    if any((output_dir / name).exists() for name in names):
        raise ValueError("Decomposition output already exists; choose a new directory.")
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".decomposition-", dir=output_dir) as temporary:
        folder = Path(temporary)
        with ExitStack() as stack:
            sr = stack.enter_context(rasterio.open(sr_path))
            baseline = stack.enter_context(rasterio.open(baseline_path))
            source = stack.enter_context(rasterio.open(source_dem_path))
            validate_grids(sr, baseline)
            base = ProductionBase(
                source,
                sr,
                source_dem_vertical_scale,
                base_zero_is_nodata,
                require_exact_production_base,
            )
            terrain = SourceTerrain(source, sr, source_dem_vertical_scale, (90.0, 300.0))
            thresholds = _thresholds(terrain, sr, baseline, block_size, sample_size, seed)
            capacity = max(1, sample_size // 64)

            def summary(size: int = capacity) -> DecompositionSummary:
                return DecompositionSummary(
                    size, seed, decomposition_equality_tolerance, ratio_epsilon
                )

            domains = {
                key: summary(sample_size)
                for key in (
                    "global",
                    "interior_border_2",
                    "source_dem_zero_global",
                    "source_dem_nonzero_global",
                    "source_dem_zero_interior",
                    "source_dem_nonzero_interior",
                )
            }
            classes = {key: [summary() for _ in LABELS[key]] for key in SECTIONS}
            last_rows = {
                row: summary(sample_size) for row in sorted({max(0, sr.height - 2), sr.height - 1})
            }
            negative_tail = summary(sample_size)
            points: dict[tuple[int, int], dict[str, Any]] = {
                p: {"row": p[0], "col": p[1], "status": "outside_grid"} for p in known_extremes
            }
            writers = {}
            for key, name in raster_names.items():
                writer = stack.enter_context(
                    rasterio.open(
                        folder / name,
                        "w",
                        driver="GTiff",
                        width=sr.width,
                        height=sr.height,
                        count=1,
                        crs=sr.crs,
                        transform=sr.transform,
                        dtype="float32",
                        nodata=float("nan"),
                        tiled=True,
                        blockxsize=512,
                        blockysize=512,
                        compress="DEFLATE",
                        predictor=3,
                        BIGTIFF="IF_SAFER",
                    )
                )
                writer.update_tags(
                    base_reconstruction_status="approximate",
                    definition=key,
                    AREA_OR_POINT=sr.tags().get("AREA_OR_POINT", "Area"),
                )
                writers[key] = writer
            blocks = stack.enter_context(
                (folder / "decomposition_blocks.geojson").open("x", encoding="utf-8")
            )
            blocks.write(
                '{"type":"FeatureCollection","crs":'
                + json.dumps({"type": "name", "properties": {"name": str(sr.crs)}})
                + ',"features":['
            )
            block_count = excluded_by_base = common_cq_count = 0
            for window in windows(sr.width, sr.height, block_size):
                c, cv = _read(sr, window)
                q, qv = _read(baseline, window)
                b, bv = base.read(window)
                valid = cv & qv & bv
                common_cq_count += int(np.count_nonzero(cv & qv))
                excluded_by_base += int(np.count_nonzero(cv & qv & ~bv))
                total, interpolation, residual = (np.zeros(c.shape) for _ in range(3))
                with np.errstate(over="raise", invalid="raise"):
                    total[valid], interpolation[valid], residual[valid] = (
                        c[valid] - q[valid],
                        b[valid] - q[valid],
                        c[valid] - b[valid],
                    )

                def update(
                    group: DecompositionSummary,
                    mask: Any,
                    total: FloatArray = total,
                    interpolation: FloatArray = interpolation,
                    residual: FloatArray = residual,
                ) -> None:
                    group.update(total[mask], interpolation[mask], residual[mask])

                interior = valid & interior_mask(window, sr.width, sr.height, 2)
                update(domains["global"], valid)
                update(domains["interior_border_2"], interior)
                attrs = terrain.read(window)
                for label, mask in (
                    ("zero", attrs["elevation"] == 0),
                    ("nonzero", np.isfinite(attrs["elevation"]) & (attrs["elevation"] != 0)),
                ):
                    update(domains[f"source_dem_{label}_global"], valid & mask)
                    update(domains[f"source_dem_{label}_interior"], interior & mask)
                classification = classify_terrain(
                    attrs,
                    tuple(thresholds["curvature"]["threshold_values"]),
                    tuple(thresholds["roughness"]["threshold_values"]),
                    0.1,
                )
                for key, groups in classes.items():
                    for code, group in enumerate(groups):
                        update(group, interior & (classification[key] == code))
                rows = np.arange(int(window.height))[:, None] + int(window.row_off)
                for row, group in last_rows.items():
                    update(group, valid & (rows == row))
                update(negative_tail, valid & (rows >= sr.height - 2) & (total < -50))
                for row, col in points:
                    if (
                        window.row_off <= row < window.row_off + window.height
                        and window.col_off <= col < window.col_off + window.width
                    ):
                        rr, cc = row - int(window.row_off), col - int(window.col_off)
                        points[row, col] = (
                            point_decomposition(
                                row,
                                col,
                                float(c[rr, cc]),
                                float(q[rr, cc]),
                                float(b[rr, cc]),
                                decomposition_equality_tolerance,
                            )
                            if valid[rr, cc]
                            else {"row": row, "col": col, "status": "invalid"}
                        )
                props = block_properties(
                    total[valid],
                    interpolation[valid],
                    residual[valid],
                    decomposition_equality_tolerance,
                )
                props.update(
                    row=int(window.row_off),
                    column=int(window.col_off),
                    width=int(window.width),
                    height=int(window.height),
                )
                write_block_feature(blocks, sr, window, props, block_count == 0)
                for key, writer in writers.items():
                    values = {"B": b, "I": interpolation, "R": residual}[key]
                    if np.any(np.abs(values[valid]) > np.finfo(np.float32).max):
                        raise ValueError("Diagnostic raster values exceed float32.")
                    writer.write(
                        np.where(valid, values, np.nan).astype("float32"), 1, window=window
                    )
                block_count += 1
            blocks.write("]}\n")
            if not domains["global"].components["T"].stats.count:
                raise ValueError("No eligible pixels in common with reconstructed base.")
            domain_reports = {k: v.report() for k, v in domains.items()}
            global_report, interior_report = (
                domain_reports["global"],
                domain_reports["interior_border_2"],
            )
            identities = {
                "sr": _identity(sr_path),
                "baseline": _identity(baseline_path),
                "source_dem": _identity(source_dem_path),
            }
            base.provenance.update(
                source_dem_path=identities["source_dem"]["path"],
                source_dem_sha256=next(
                    f["sha256"]
                    for f in identities["source_dem"]["files"]
                    if f["path"] == identities["source_dem"]["path"]
                ),
                source_dem_identity=identities["source_dem"],
            )
            report = {
                "schema_version": "sr-decomposition-diagnosis.v1",
                "definition": {
                    "C": "observed SR",
                    "Q": "external B-spline",
                    "B": (
                        "production helper bilinear reconstruction "
                        "(approximate execution provenance)"
                    ),
                    "T": "C-Q",
                    "I": "B-Q",
                    "R": "C-B effective_residual; not raw_network_residual",
                    "identity": "T=I+R; algebraic closure does not validate B",
                },
                "inputs": identities,
                "production_base_provenance": base.provenance,
                "base_reconstruction": base.provenance,
                "grids": {
                    "sr": _grid(sr),
                    "baseline": _grid(baseline),
                    "source_dem": _grid(source),
                },
                "grid_alignment": {
                    "resampling": "none for C/Q",
                    "grid_alignment_tolerance_pixels": GRID_ALIGNMENT_TOLERANCE_PIXELS,
                    "maximum_grid_corner_offset_pixels": max_grid_corner_offset_pixels(
                        sr, baseline
                    ),
                },
                "parameters": {
                    "block_size": block_size,
                    "sample_size": sample_size,
                    "per_class_sample_capacity": capacity,
                    "seed": seed,
                    "decomposition_equality_tolerance_m": decomposition_equality_tolerance,
                    "ratio_epsilon": ratio_epsilon,
                    "source_dem_vertical_scale": source_dem_vertical_scale,
                    "base_zero_is_nodata": base_zero_is_nodata,
                    "raster_flags": dict(
                        zip(
                            RASTERS,
                            (
                                write_bilinear_base_raster,
                                write_effective_residual_raster,
                                write_interpolation_component_raster,
                            ),
                            strict=True,
                        )
                    ),
                },
                "coverage": {
                    "common_C_Q_count": common_cq_count,
                    "excluded_by_base_validity": excluded_by_base,
                    "eligible_C_Q_B_count": global_report["count"],
                },
                "decomposition_closure": global_report["decomposition_closure"],
                "global_decomposition": global_report,
                "interior_border_2": interior_report,
                "quadratic_decomposition": {
                    k: v["quadratic_decomposition"] for k, v in domain_reports.items()
                },
                "correlations": {k: v["correlations"] for k, v in domain_reports.items()},
                "dominance_analysis": {k: v["dominance"] for k, v in domain_reports.items()},
                "baseline_direction_analysis": {
                    k: v["direction"] for k, v in domain_reports.items()
                },
                "sign_interaction_analysis": {k: v["sign"] for k, v in domain_reports.items()},
                "known_extremes_decomposition": list(points.values()),
                "last_rows_decomposition": {
                    str(row): group.report() for row, group in last_rows.items()
                },
                "last_rows_negative_T_lt_minus_50": negative_tail.report(),
                "source_zero_decomposition": {
                    k: source_zero_report(v)
                    for k, v in domain_reports.items()
                    if k.startswith("source_dem_")
                },
                "terrain_method": terrain.report(),
                "terrain_classification_thresholds": thresholds,
                "association_domain": (
                    "C/Q/B-valid interior border=2, independently masked for each native "
                    "terrain attribute; thresholds reuse I03c C/Q-valid interior method"
                ),
                **{
                    section: {
                        "classes": [
                            {"class": label, **group.report()}
                            for label, group in zip(LABELS[key], classes[key], strict=True)
                        ]
                    }
                    for key, section in SECTIONS.items()
                },
                "effective_residual_histogram": {
                    k: v["effective_residual_histogram"] for k, v in domain_reports.items()
                },
                "spatial_blocks": {
                    "path": "decomposition_blocks.geojson",
                    "count": block_count,
                    "crs_format": "native CRS legacy GeoJSON for QGIS; not RFC 7946",
                },
                "generated_products": names,
                "software": {
                    "numpy": np.__version__,
                    "rasterio": rasterio.__version__,
                    "gdal": rasterio.__gdal_version__,
                },
                "observations": [],
                "interpretations": [
                    "Numerical dominance is relative to reconstructed B; "
                    "no isolated DeepDEM contribution is proved.",
                    "Toward/away external baseline does not measure accuracy.",
                ],
                "open_hypotheses": [
                    "Historical chunk geometry, masks, repair and prior SR reprojection "
                    "may contribute to C-B."
                ],
                "limitations": [
                    base.provenance["reason"],
                    "Source scale explicit; zero_is_nodata is a reconstruction assumption, "
                    "not recovered execution metadata.",
                    "No independent terrain truth; correlation is not causality; "
                    "source zero is not water; valley_like_context is not a channel.",
                    "Quadratic ratios may be negative or exceed one; not causal percentages. "
                    "MAE ratios are not additive fractions; denominator <= epsilon -> null.",
                    "Counts/moments use all eligible pixels in float64; percentiles including "
                    "abs_R use bounded uniform samples, not significance tests.",
                    "RAM O(block squared + native source patch/halo + bounded samples); "
                    "GDAL cache/strip decoding additional. No full input/residual arrays.",
                    "B validity can reduce population; report coverage separately "
                    "from historical T metrics.",
                    "Effective residual includes all post-network transformations "
                    "and base reconstruction mismatch.",
                ],
            }
            report["questions"] = decomposition_answers(report)
            report["observations"] = list(report["questions"].values())
        write_decomposition_reports(report, folder)
        for name in names:
            (output_dir / name).hardlink_to(folder / name)
    return report


def source_zero_report(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        **summary,
        **{
            f"pct_{key}_exact_zero": summary[name]["pct_exact_zero"]
            for key, name in COMPONENTS.items()
        },
        **{
            f"pct_abs_R_gt_{threshold_key(t)}": summary["effective_residual"][
                f"pct_abs_gt_{threshold_key(t)}"
            ]
            for t in (0.01, 0.1, 1)
        },
    }


def write_block_feature(
    stream: Any, sr: Any, window: Window, props: dict[str, Any], first: bool
) -> None:
    stream.write(
        ("" if first else ",")
        + json.dumps(native_block_feature(sr, window, props), allow_nan=False)
    )


def decomposition_answers(report: dict[str, Any]) -> dict[str, str]:
    inside = report["interior_border_2"]
    answers = {}
    for question, key in (("1", "I"), ("2", "R"), ("3", "T")):
        answers[question] = (
            f"Interior: MAE {key}={inside[f'mean_abs_{key}']} m; RMSE={inside[f'rmse_{key}']} m."
        )
    answers["4"] = f"|R|>|I|+tolerance: {inside['pct_residual_dominant']}%."
    answers["5"] = f"Toward baseline: {inside['pct_toward_baseline']}%; não significa mais correto."
    answers["6"] = f"Away from baseline: {inside['pct_away_from_baseline']}%; não significa pior."
    answers["7"] = (
        f"Reforço={inside['pct_reinforcing']}%; cancelamento={inside['pct_cancelling']}%."
    )
    answers["8"] = (
        str(inside["quadratic_decomposition"]) + "; razões diagnósticas, não percentuais causais."
    )
    for question, section in (
        ("9", "slope_decomposition"),
        ("10", "roughness_decomposition"),
        ("11", "curvature_decomposition"),
    ):
        answers[question] = (
            "MAE por classe (T/I/R): "
            + str(
                {
                    c["class"]: [c[f"mean_abs_{k}"] for k in COMPONENTS]
                    for c in report[section]["classes"]
                }
            )
            + ". Associação descritiva relativa a B reconstruída."
        )
    zero = report["source_zero_decomposition"]["source_dem_zero_interior"]
    answers["12"] = (
        f"Source==0 interior: MAE R={zero['mean_abs_R']}; "
        f"R==0 {zero['pct_R_exact_zero']}%; |R|>0.01 {zero['pct_abs_R_gt_0_01']}%."
    )
    for question, index in (("13", 0), ("15", 1)):
        points = report["known_extremes_decomposition"]
        point = points[index] if len(points) > index else {"status": "not_supplied"}
        answers[question] = str(point)
    tail = report["last_rows_negative_T_lt_minus_50"]
    answers["14"] = (
        f"Últimas duas linhas, T<-50: {tail['count']} pixels; "
        f"MAE T/I/R={[tail[f'mean_abs_{k}'] for k in COMPONENTS]}; "
        f"dominância I={tail['pct_interpolation_dominant']}%, "
        f"R={tail['pct_residual_dominant']}%."
    )
    valley = report["valley_like_decomposition"]["classes"][1]
    answers["16"] = (
        f"Valley-like: MAE T/I/R={[valley[f'mean_abs_{k}'] for k in COMPONENTS]}; "
        f"cancelamento {valley['pct_cancelling']}%; reforço {valley['pct_reinforcing']}%."
    )
    return answers


def write_decomposition_reports(report: dict[str, Any], folder: Path) -> None:
    lines = [
        "# S01-I04 — Decomposição bilinear × residual efetivo × B-spline",
        "",
        "T=C-Q; I=B-Q; R=C-B; T=I+R (float64, metros).",
        "",
        f"**Base: {report['base_reconstruction']['status']}**. "
        f"{report['base_reconstruction']['reason']}",
        "",
        "R é effective_residual relativo à base reconstruída; "
        "não comprova contribuição isolada do DeepDEM.",
        "",
        "## Proveniência",
        "",
    ]
    lines += [f"- {key}: {value}" for key, value in report["production_base_provenance"].items()]
    lines += [
        "",
        "## Global e interior",
        "",
        "| Domínio | Count | Componente | MAE | RMSE | Média | Std | P01 | P05 | P50 | P95 | P99 |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for domain in ("global_decomposition", "interior_border_2"):
        for key, name in COMPONENTS.items():
            s = report[domain][name]
            lines.append(
                f"| {domain} | {s['count']} | {key} | "
                + " | ".join(
                    str(s[k])
                    for k in (
                        "mean_abs",
                        "rmse",
                        "mean",
                        "std_population",
                        "P01",
                        "P05",
                        "P50",
                        "P95",
                        "P99",
                    )
                )
                + " |"
            )
    lines += ["", "## Perguntas científicas", ""]
    lines += [
        f"{k}. {v}" for k, v in sorted(report["questions"].items(), key=lambda item: int(item[0]))
    ]
    for section in SECTIONS.values():
        lines += [
            "",
            f"## {section}",
            "",
            "| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | "
            "% R dominante | % toward | % away | % reforço | % cancela | P50 abs R | P95 abs R |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | "
            "---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for c in report[section]["classes"]:
            lines.append(
                f"| {c['class']} | "
                + " | ".join(
                    str(c[k])
                    for k in (
                        "count",
                        "mean_abs_T",
                        "mean_abs_I",
                        "mean_abs_R",
                        "rmse_T",
                        "rmse_I",
                        "rmse_R",
                        "pct_residual_dominant",
                        "pct_toward_baseline",
                        "pct_away_from_baseline",
                        "pct_reinforcing",
                        "pct_cancelling",
                        "abs_R_P50",
                        "abs_R_P95",
                    )
                )
                + " |"
            )
    lines += [
        "",
        "## Últimas linhas",
        "",
        "| Linha | Count | MAE T | MAE I | MAE R | abs T>50 | abs I>50 | abs R>50 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row, s in report["last_rows_decomposition"].items():
        lines.append(
            f"| {row} | {s['count']} | {s['mean_abs_T']} | {s['mean_abs_I']} | "
            f"{s['mean_abs_R']} | {s['total']['count_abs_gt_50']} | "
            f"{s['interpolation_component']['count_abs_gt_50']} | "
            f"{s['effective_residual']['count_abs_gt_50']} |"
        )
    for key in ("interpretations", "open_hypotheses", "limitations"):
        lines += ["", f"## {key}", "", *[f"- {value}" for value in report[key]]]
    lines += [
        "",
        "JSON contém limiares, histogramas, percentis absolutos das linhas, "
        "domínios zero/não zero, sinais, correlações, razões e hashes completos. "
        "Percentis são amostrados quando a população "
        "excede a capacidade. SR e Q não foram reamostrados.",
        "",
    ]
    with (folder / "decomposition_diagnosis.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
    with (folder / "decomposition_diagnosis.md").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines))
