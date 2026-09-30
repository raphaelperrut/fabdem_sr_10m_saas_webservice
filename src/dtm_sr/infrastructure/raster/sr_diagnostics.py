"""Read-only, blockwise comparison of SR and an externally supplied surface.

This module is deliberately not imported by the production inference pipeline.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.windows import Window

from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel

FloatArray = npt.NDArray[np.float64]
PERCENTILES = (1, 5, 50, 95, 99)
THRESHOLDS = (0.1, 0.5, 1.0)


class StreamingStatistics:
    """Exact streaming moments and bounded uniform priority-sample quantiles."""

    def __init__(self, *, sample_size: int = 200_000, seed: int = 42) -> None:
        if sample_size < 1 or seed < 0:
            raise ValueError("sample_size must be positive and seed must be nonnegative.")
        self.sample_size = sample_size
        self.seed = seed
        self.rng = np.random.Generator(np.random.PCG64(seed))
        self.sample: FloatArray = np.empty(0, dtype=np.float64)
        self.priorities: FloatArray = np.empty(0, dtype=np.float64)
        self.count = 0
        self.mean = 0.0
        self.m2 = 0.0
        self.absolute_sum = 0.0
        self.square_sum = 0.0
        self.minimum = math.inf
        self.maximum = -math.inf
        self.above = {str(t): 0 for t in THRESHOLDS}

    def update(self, values: FloatArray) -> None:
        """Consume finite values from one bounded block (no implicit masking)."""
        values = np.asarray(values, dtype=np.float64).ravel()
        if not np.isfinite(values).all():
            raise ValueError("Statistics require finite values.")
        size = int(values.size)
        if not size:
            return
        mean = float(values.mean())
        difference = mean - self.mean
        total = self.count + size
        self.m2 += float(np.sum((values - mean) ** 2)) + (difference**2 * self.count * size / total)
        self.mean += difference * size / total
        self.count = total
        absolute = np.abs(values)
        self.absolute_sum += float(absolute.sum())
        self.square_sum += float(np.dot(values, values))
        self.minimum = min(self.minimum, float(values.min()))
        self.maximum = max(self.maximum, float(values.max()))
        for threshold in THRESHOLDS:
            self.above[str(threshold)] += int(np.count_nonzero(absolute > threshold))

        # Independent random priorities: retain the k smallest globally. Every
        # valid pixel has equal inclusion probability, regardless of its block.
        priorities = np.concatenate((self.priorities, self.rng.random(size)))
        sample = np.concatenate((self.sample, values))
        if sample.size > self.sample_size:
            keep = np.argpartition(priorities, self.sample_size - 1)[: self.sample_size]
            priorities, sample = priorities[keep], sample[keep]
        self.priorities, self.sample = priorities, sample

    def report(self) -> dict[str, Any]:
        """Describe which statistics are exact and which are estimated."""
        if not self.count:
            raise ValueError("No valid pixels in common; no surface metrics can be computed.")
        quantiles = np.percentile(self.sample, PERCENTILES, method="linear")
        return {
            "valid_pixel_count": self.count,
            "min": self.minimum,
            "max": self.maximum,
            "mean": self.mean,
            "median": float(quantiles[2]),
            "std_population": math.sqrt(max(0.0, self.m2 / self.count)),
            "percentiles": {
                f"P{p:02d}": float(q) for p, q in zip(PERCENTILES, quantiles, strict=True)
            },
            "mae_surface_difference": self.absolute_sum / self.count,
            "rmse_surface_difference": math.sqrt(self.square_sum / self.count),
            "absolute_difference_gt_percent": {
                key: 100.0 * count / self.count for key, count in self.above.items()
            },
            "distribution": {
                "estimated": self.count > self.sample_size,
                "applies_to": ["median", "percentiles"],
                "method": "uniform_without_replacement_smallest_random_priorities",
                "quantile_method": "numpy.percentile_linear",
                "sample_size": int(self.sample.size),
                "sample_capacity": self.sample_size,
                "seed": self.seed,
                "generator": "PCG64",
                "population_size": self.count,
            },
        }


class ResidualDiagnosticObserver:
    """Explicit opt-in model decorator, for an isolated diagnostic harness only.

    Returns the delegate's very same output object. Never installed by production
    composition. Overlapping tile predictions count as distinct observations.
    """

    def __init__(
        self, model: SuperResolutionModel, *, sample_size: int = 200_000, seed: int = 42
    ) -> None:
        self.model = model
        self.statistics = StreamingStatistics(sample_size=sample_size, seed=seed)
        self.predictions = 0
        self.nonfinite_valid_observations = 0

    def predict(self, model_input: ModelInput) -> ModelOutput:
        """Observe unmerged raw model output using the current validity channel."""
        output = self.model.predict(model_input)
        mask_index = model_input.channel_order.index("nodata_mask")
        values = np.asarray(output.values, dtype=np.float64)
        valid = np.asarray(model_input.values[mask_index]) == 1
        finite = np.isfinite(values)
        self.nonfinite_valid_observations += int(np.count_nonzero(valid & ~finite))
        self.statistics.update(values[valid & finite])
        self.predictions += 1
        return output

    def report(self) -> dict[str, Any]:
        """Report raw output only; do not infer meters from checkpoint weights."""
        stats = self.statistics.report()
        stats.pop("mae_surface_difference")
        stats.pop("rmse_surface_difference")
        stats["absolute_raw_output_gt_percent"] = stats.pop("absolute_difference_gt_percent")
        return {
            "stage": "raw_network_output_before_tile_merge_rejection_rounding_and_composition",
            "unit": "network_output_unit_unverified_for_checkpoint",
            "denormalization": "none_in_current_runner",
            "mask": "current_input_contract_nodata_mask_equals_1",
            "prediction_calls": self.predictions,
            "nonfinite_valid_observations": self.nonfinite_valid_observations,
            "statistics": stats,
            "limitations": [
                "Counts are finite valid prediction observations, not unique spatial pixels; "
                "tile/chunk overlaps repeat pixels.",
                "This is neither the merged residual nor final COG minus elevation base.",
                "Thresholds 0.1, 0.5 and 1.0 use raw network units, not verified meters.",
                "No observations are captured for cached chunks that bypass predict.",
            ],
        }


def windows(width: int, height: int, block_size: int) -> Iterator[Window]:
    """Bound read size even when an input TIFF uses enormous native strips."""
    if block_size < 1:
        raise ValueError("block_size must be positive.")
    for row in range(0, height, block_size):
        for col in range(0, width, block_size):
            yield Window(col, row, min(block_size, width - col), min(block_size, height - row))


def _grid(dataset: Any) -> dict[str, Any]:
    nodata = dataset.nodata
    return {
        "crs": str(dataset.crs) if dataset.crs else None,
        "crs_wkt": dataset.crs.to_wkt() if dataset.crs else None,
        "resolution": list(dataset.res),
        "transform": list(dataset.transform)[:6],
        "width": dataset.width,
        "height": dataset.height,
        "bounds": list(dataset.bounds),
        "band_count": dataset.count,
        "dtype": dataset.dtypes[0],
        "nodata": nodata if nodata is None or math.isfinite(nodata) else str(nodata),
        "mask_flags": [flag.name for flag in dataset.mask_flag_enums[0]],
        "scale": dataset.scales[0],
        "offset": dataset.offsets[0],
        "unit": dataset.units[0] or dataset.tags(1).get("unit"),
        "area_or_point": dataset.tags().get("AREA_OR_POINT", "Area"),
    }


def validate_grids(sr: Any, baseline: Any) -> None:
    """Require identical georeferencing; deliberately no relative tolerance."""
    problems = []
    if sr.crs is None or baseline.crs is None or sr.crs != baseline.crs:
        problems.append(f"CRS: SR={sr.crs}, baseline={baseline.crs}")
    for name in ("res", "transform", "width", "height"):
        left, right = getattr(sr, name), getattr(baseline, name)
        if left != right:
            problems.append(f"{name}: SR={left}, baseline={right}")
    if sr.tags().get("AREA_OR_POINT", "Area") != baseline.tags().get("AREA_OR_POINT", "Area"):
        problems.append("AREA_OR_POINT pixel interpretation differs.")
    for label, dataset in (("SR", sr), ("baseline", baseline)):
        if dataset.count != 1:
            problems.append(f"{label}: expected one band, found {dataset.count}.")
        if np.dtype(dataset.dtypes[0]).kind not in "iuf":
            problems.append(f"{label}: expected real numeric elevations.")
        if (
            not all(math.isfinite(v) for v in dataset.transform)
            or dataset.transform.determinant == 0
        ):
            problems.append(f"{label}: invalid affine transform.")
        if dataset.scales[0] != 1 or dataset.offsets[0] != 0:
            problems.append(
                f"{label}: nonidentity scale/offset; supply physical elevations in meters."
            )
        unit = dataset.units[0] or dataset.tags(1).get("unit")
        if unit and unit.lower() not in {"m", "meter", "meters", "metre", "metres"}:
            problems.append(f"{label}: declared vertical unit {unit!r} is not meters.")
    if problems:
        raise ValueError(
            "Incompatible raster grids/encoding; no resampling performed:\n" + "\n".join(problems)
        )


def _read(dataset: Any, window: Window) -> tuple[FloatArray, npt.NDArray[np.bool_]]:
    values = dataset.read(1, window=window, out_dtype="float64")
    valid = (dataset.read_masks(1, window=window) > 0) & np.isfinite(values)
    # A dataset mask can take precedence over declared nodata in GDAL. Honor both.
    if dataset.nodata is not None:
        valid &= values != dataset.nodata
    return values, valid


def _identity(path: Path) -> dict[str, Any]:
    # Include mask/auxiliary sidecars: identical TIFF bytes alone are insufficient.
    with rasterio.open(path) as dataset:
        files = sorted({Path(p).resolve() for p in dataset.files} | {path.resolve()})
    identities = []
    for file in files:
        with file.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        identities.append({"path": str(file), "size_bytes": file.stat().st_size, "sha256": digest})
    return {"path": str(path.resolve()), "files": identities}


def compare_surfaces(
    sr_path: Path,
    baseline_path: Path,
    *,
    block_size: int = 512,
    sample_size: int = 200_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare input files read-only, using O(block_size² + sample_size) arrays."""
    if block_size < 1:
        raise ValueError("block_size must be positive.")
    stats = StreamingStatistics(sample_size=sample_size, seed=seed)
    sr_count = baseline_count = union_count = block_count = 0
    with rasterio.open(sr_path) as sr, rasterio.open(baseline_path) as baseline:
        validate_grids(sr, baseline)
        grids = {"sr": _grid(sr), "baseline": _grid(baseline)}
        for window in windows(sr.width, sr.height, block_size):
            left, left_valid = _read(sr, window)
            right, right_valid = _read(baseline, window)
            common = left_valid & right_valid
            sr_count += int(left_valid.sum())
            baseline_count += int(right_valid.sum())
            union_count += int((left_valid | right_valid).sum())
            with np.errstate(over="raise", invalid="raise"):
                stats.update(left[common] - right[common])
            block_count += 1
        total = sr.width * sr.height
    metrics = stats.report()
    metrics["coverage"] = {
        "total_grid_pixels": total,
        "sr_valid_pixels": sr_count,
        "baseline_valid_pixels": baseline_count,
        "union_valid_pixels": union_count,
        "common_valid_pixels": stats.count,
        "common_percent_of_grid": 100.0 * stats.count / total,
        "common_percent_of_valid_union": 100.0 * stats.count / union_count,
        "common_percent_of_sr_valid": 100.0 * stats.count / sr_count,
        "common_percent_of_baseline_valid": 100.0 * stats.count / baseline_count,
    }
    return {
        "schema_version": "sr-surface-diagnosis.v1",
        "definition": "delta = SR - external_baseline",
        "unit": "meter",
        "interpretation": "MAE/RMSE are differences between surfaces, not terrain accuracy errors.",
        "parameters": {
            "block_size": block_size,
            "sample_size": sample_size,
            "seed": seed,
            "grid_tolerance": 0,
            "resampling": "none",
            "block_order": "row_major_windows_then_row_major_valid_pixels",
        },
        "inputs": {"sr": _identity(sr_path), "baseline": _identity(baseline_path)},
        "grids": grids,
        "metrics": metrics,
        "processing": {"blocks_read": block_count, "max_window_pixels": block_size**2},
        "software": {
            "numpy": np.__version__,
            "rasterio": rasterio.__version__,
            "gdal": rasterio.__gdal_version__,
        },
        "limitations": [
            "No independent terrain reference: no accuracy or hydrological gain is established.",
            "Elevations must already use meters and a common vertical datum; untagged units and "
            "vertical datum equivalence cannot be verified automatically.",
            "Coverage is a pixel-count fraction (constant affine map-area), not geodesic area "
            "weighting for geographic grids.",
            "Median/percentiles are estimates when population exceeds sample capacity; "
            "all other statistics use every common valid pixel, with float64 arithmetic.",
            "Reproduce sampling with the same seed, block size, inputs and NumPy version.",
            "RAM arrays are bounded by block and sample sizes; GDAL may decode full native "
            "TIFF strips/blocks and uses its own cache. SHA256 adds sequential input reads.",
            "Inputs must remain unchanged during the diagnostic run.",
        ],
    }


def write_reports(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Create new reports without overwriting any existing file or input."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = output_dir / "diagnosis.json", output_dir / "diagnosis.md"
    if any(path.exists() for path in (json_path, md_path)):
        raise ValueError("Report already exists; choose a new output directory.")
    metrics = report["metrics"]
    distribution = metrics["distribution"]
    lines = [
        "# Diagnóstico SR × interpolação externa",
        "",
        "Delta = MDT-SR − baseline externo, em metros.",
        "MAE e RMSE são diferenças entre superfícies; não medem acurácia contra o terreno real.",
        "",
        f"SR: `{report['inputs']['sr']['path']}`",
        f"Baseline: `{report['inputs']['baseline']['path']}`",
        "",
        "| Métrica | Valor |",
        "| --- | ---: |",
    ]
    for key, value in metrics.items():
        if not isinstance(value, dict):
            lines.append(f"| {key} | {value} |")
    for group in ("percentiles", "absolute_difference_gt_percent", "coverage"):
        lines.extend(f"| {group}.{k} | {v} |" for k, v in metrics[group].items())
    lines.extend(
        [
            "",
            "Mediana e percentis: " + ("**estimados**" if distribution["estimated"] else "exatos"),
            f"(amostra {distribution['sample_size']}/{distribution['population_size']}; "
            f"semente {distribution['seed']}; prioridades uniformes PCG64, sem reposição).",
            "Demais métricas usam todos os pixels válidos em comum; desvio-padrão populacional.",
            "Limiares são estritamente superiores (>) e expressos em metros.",
            "Cobertura principal: interseção / união válida; "
            "também há frações da grade e de cada raster.",
            "",
            "## Limitações",
            "",
            *[f"- {item}" for item in report["limitations"]],
            "",
            "Consulte diagnosis.json para grades, hashes, versões e parâmetros completos.",
        ]
    )
    payload = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    with json_path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    with md_path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    return json_path, md_path
