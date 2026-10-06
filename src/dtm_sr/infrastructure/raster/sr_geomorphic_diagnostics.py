"""Independent S01-I03c analysis; never produces or consumes a float32 delta raster."""

from __future__ import annotations

import json
import math
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import rasterio

from dtm_sr.infrastructure.raster.sr_diagnostics import (
    GRID_ALIGNMENT_TOLERANCE_PIXELS,
    StreamingStatistics,
    _grid,
    _identity,
    _read,
    max_grid_corner_offset_pixels,
    validate_grids,
    windows,
)
from dtm_sr.infrastructure.raster.sr_drainage_diagnostics import ReferenceDrainage
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import (
    BORDERS,
    ClassSummary,
    ProcessingGrid,
    Summary,
    directional_pairs,
    interior_mask,
    periodicity,
    seam_classes,
)
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import SourceTerrain, classify_terrain

LABELS = {
    "slope": (
        "0_to_2_degrees",
        "2_to_5_degrees",
        "5_to_15_degrees",
        "15_to_30_degrees",
        "at_least_30_degrees",
    ),
    "position_local": ("relative_low", "neutral", "relative_high"),
    "position_intermediate": ("relative_low", "neutral", "relative_high"),
    "curvature": ("convex", "approximately_planar", "concave"),
    "roughness": ("low", "intermediate", "high"),
    "source_zero": ("exactly_zero", "near_zero_nonzero", "other"),
    "combined": (
        "relative_low_slope_below_5",
        "relative_low_slope_at_least_5",
        "neutral",
        "relative_high",
    ),
    "valley_like": ("other_terrain", "valley_like_context"),
}
SEAM_LABELS = ("0_to_1", "1_to_2", "2_to_4", "4_to_8", "8_to_16", "at_least_16")
RASTER_NAMES = {
    "slope": "terrain_slope_classes.tif",
    "position_intermediate": "terrain_position_classes.tif",
    "curvature": "terrain_curvature_classes.tif",
}


def _thresholds(
    source: SourceTerrain, sr: Any, baseline: Any, block_size: int, sample_size: int, seed: int
) -> dict[str, Any]:
    samples = {
        key: StreamingStatistics(sample_size=sample_size, seed=seed)
        for key in ("curvature", "roughness")
    }
    for window in windows(sr.width, sr.height, block_size):
        _, lv = _read(sr, window)
        _, rv = _read(baseline, window)
        common = lv & rv & interior_mask(window, sr.width, sr.height, 2)
        attributes = source.read(window)
        for key, sample in samples.items():
            values = attributes[key]
            sample.update(values[common & np.isfinite(values)])
    result = {}
    for key, sample in samples.items():
        limits = np.quantile(sample.sample, [1 / 3, 2 / 3]).tolist() if sample.count else [0.0, 0.0]
        if key == "curvature":
            limits = [min(0.0, limits[0]), max(0.0, limits[1])]
        result[key] = {
            "threshold_values": limits,
            "threshold_strategy": "sampled AOI interior terciles; curvature sign constrained",
            "sample_size": int(sample.sample.size),
            "population_size": sample.count,
            "estimated": sample.count > sample.sample_size,
            "seed": seed,
            "units": "1/m" if key == "curvature" else "meter",
        }
    return result


def _answers(report: dict[str, Any]) -> dict[str, str]:
    borders = report["border_sensitivity"]
    values = {k: v["rmse_surface_difference"] for k, v in borders.items()}
    b2 = borders["2"]
    zero = report["delta_zero_analysis"]["global"]
    direction = report["directional_structure_analysis"]["interior_border_2"]
    answers = {
        "1": f"RMSE por borda simétrica: {values} m.",
        "2": (
            f"Border=2: {b2['count_delta_lt_minus_50']} pixels delta<-50; "
            f"{b2['pct_abs_gt_50']}% com |delta|>50."
        ),
        "3": (
            f"Border=2: |delta|>1/2/5 m = "
            f"{b2['pct_abs_gt_1']}/{b2['pct_abs_gt_2']}/{b2['pct_abs_gt_5']}%."
        ),
        "4": f"Delta exatamente zero: {zero[0]['count']} pixels, {zero[0]['percent']}%.",
        "5": (
            "Consultar geomorphic_blocks.geojson: zero exato e quase zero separados; o stretch "
            "visual não define uma classe."
        ),
        "11": "Sem geometria de execução verificável; não se atribuem padrões a seams.",
        "12": (
            f"Interior border=2: média |dx|={direction['dx']['mean_abs_delta']}, "
            f"|dy|={direction['dy']['mean_abs_delta']} m/pixel adjacente; ver percentis "
            f"amostrados."
        ),
        "13": (
            "Perfis 1-D exploratórios no relatório; picos espectrais não identificam por si só "
            "a grade de processamento."
        ),
        "14": (
            "Atribuição causal permanece inconclusiva; associações com terreno e processamento "
            "podem coexistir."
        ),
        "15": "Drenagem independente não fornecida; análise não executada.",
    }
    for question, section in (
        ("6", "slope_analysis"),
        ("7", "terrain_position_analysis"),
        ("8", "curvature_analysis"),
        ("9", "roughness_analysis"),
        ("10", "source_dem_near_zero_analysis"),
    ):
        item = report[section]
        if item["status"] != "executed":
            answers[question] = "MDT original não fornecido; associação com terreno não executada."
        else:
            classes = item.get("classes", item.get("intermediate", {}).get("classes", []))
            answers[question] = (
                "Média |delta| por classe (associação descritiva, não causal): "
                + str({c["class"]: c["mean_abs_delta"] for c in classes})
            )
    if report["seam_distance_analysis"]["status"] == "executed":
        answers["11"] = "Comparação near_seam (<2 pixels) versus interior (>=16): " + str(
            {
                key: {
                    c["class"]: {"count": c["count"], "mae": c["mean_abs_delta"]}
                    for c in value["classes"]
                }
                for key, value in report["seam_distance_analysis"]["contrasts"].items()
            }
        )
    if report["reference_drainage_analysis"]["status"] == "executed":
        answers["15"] = "Média |delta| por distância à drenagem: " + str(
            {
                c["class"]: c["mean_abs_delta"]
                for c in report["reference_drainage_analysis"]["classes"]
            }
        )
    rmse2 = b2["rmse_surface_difference"]
    rmse32 = borders["32"]["rmse_surface_difference"]
    if rmse2 and rmse32 is not None:
        answers["1"] += f" Mudança relativa border=2 para 32: {100 * (rmse32 / rmse2 - 1):.6f}%."
    answers["1"] += " Excluindo somente últimas linhas: " + str(
        {n: s["rmse_surface_difference"] for n, s in report["last_rows_only_sensitivity"].items()}
    )
    uniform = report["delta_zero_analysis"].get("block_uniformity")
    if uniform is not None:
        answers["5"] = (
            f"De {uniform['block_count']} blocos: {uniform['all_exact_zero']} inteiramente zero; "
            f"{uniform['at_least_99pct_exact_zero']} com >=99% zero; "
            f"{uniform['at_least_99pct_abs_le_0_1']} com >=99% em |delta|<=0.1 m. "
            "O mapa distingue localização dessas áreas; não identifica sua causa."
        )
    peaks = {
        f"{p['axis']}:{p['index']}": [v["period_pixels"] for v in p.get("peaks", [])]
        for p in report["periodicity_analysis"]["profiles"]
    }
    answers["13"] = f"Picos exploratórios por perfil, em pixels: {peaks}. " + answers["13"]
    return answers


def diagnose_geomorphology(
    sr_path: Path,
    baseline_path: Path,
    output_dir: Path,
    *,
    source_dem_path: Path | None = None,
    source_dem_vertical_scale: float = 1.0,
    source_near_zero_tolerance: float = 0.1,
    pipeline_metadata_path: Path | None = None,
    reference_drainage_path: Path | None = None,
    block_size: int = 512,
    sample_size: int = 200_000,
    seed: int = 42,
    write_terrain_classes: bool = False,
    write_seam_classes: bool = False,
    terrain_radii_m: tuple[float, float] = (90.0, 300.0),
) -> dict[str, Any]:
    """Two terrain passes or one source-free pass; only new reports/category rasters."""
    if block_size < 1 or sample_size < 1 or seed < 0:
        raise ValueError("block_size/sample_size must be positive; seed nonnegative.")
    if not math.isfinite(source_near_zero_tolerance) or source_near_zero_tolerance < 0:
        raise ValueError("source-near-zero-tolerance must be finite and nonnegative.")
    if not math.isfinite(source_dem_vertical_scale) or source_dem_vertical_scale <= 0:
        raise ValueError("source-dem-vertical-scale must be finite and positive.")
    if (
        not all(math.isfinite(r) and r > 0 for r in terrain_radii_m)
        or terrain_radii_m[0] >= terrain_radii_m[1]
    ):
        raise ValueError("Terrain radii must be positive, finite and increasing.")
    if source_dem_path is not None and source_dem_path.resolve() in {
        sr_path.resolve(),
        baseline_path.resolve(),
    }:
        raise ValueError("Source DEM must be the original input, not SR or baseline.")
    if write_terrain_classes and source_dem_path is None:
        raise ValueError("Terrain class rasters require the original source DEM.")
    names = ["geomorphic_diagnosis.json", "geomorphic_diagnosis.md", "geomorphic_blocks.geojson"]
    if write_terrain_classes:
        names.extend(RASTER_NAMES.values())
    if write_seam_classes:
        names.append("processing_seam_distance_classes.tif")
    if any((output_dir / name).exists() for name in names):
        raise ValueError("Geomorphic output already exists; choose a new output directory.")
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".geomorphic-", dir=output_dir) as temporary:
        folder = Path(temporary)
        with ExitStack() as stack:
            sr = stack.enter_context(rasterio.open(sr_path))
            baseline = stack.enter_context(rasterio.open(baseline_path))
            validate_grids(sr, baseline)
            grid = ProcessingGrid(pipeline_metadata_path, sr)
            if write_seam_classes and not grid.layers:
                raise ValueError(
                    "Seam class raster requires validated processing boundary metadata."
                )
            source = None
            thresholds: dict[str, Any] = {}
            source_grid = None
            if source_dem_path is not None:
                dataset = stack.enter_context(rasterio.open(source_dem_path))
                source_grid = _grid(dataset)
                source = SourceTerrain(dataset, sr, source_dem_vertical_scale, terrain_radii_m)
                thresholds = _thresholds(source, sr, baseline, block_size, sample_size, seed)
            drainage = (
                ReferenceDrainage(reference_drainage_path, sr) if reference_drainage_path else None
            )
            borders = {b: Summary(sample_size, seed) for b in BORDERS}
            last_rows = {n: Summary(sample_size, seed) for n in (1, 2)}
            per_class_capacity = max(1, sample_size // 64)
            terrain = (
                {k: ClassSummary(v, per_class_capacity, seed) for k, v in LABELS.items()}
                if source
                else {}
            )
            seams = {
                name: ClassSummary(SEAM_LABELS, per_class_capacity, seed) for name in grid.layers
            }
            contrasts = {
                name: ClassSummary(("near_seam_lt_2", "interior_ge_16"), per_class_capacity, seed)
                for name in grid.layers
            }
            distances = ClassSummary(
                ("0_to_20", "20_to_50", "50_to_100", "100_to_250", "at_least_250"),
                per_class_capacity,
                seed,
            )
            directions = {
                domain: {axis: Summary(sample_size, seed) for axis in ("dx", "dy")}
                for domain in ("global", "interior_border_2")
            }
            writers: dict[str, Any] = {}
            profile = {
                "driver": "GTiff",
                "width": sr.width,
                "height": sr.height,
                "crs": sr.crs,
                "transform": sr.transform,
                "count": 1,
                "dtype": "uint8",
                "nodata": 255,
                "tiled": True,
                "blockxsize": 512,
                "blockysize": 512,
                "compress": "DEFLATE",
                "predictor": 2,
                "BIGTIFF": "IF_SAFER",
            }
            raster_names = dict(RASTER_NAMES) if write_terrain_classes else {}
            if write_seam_classes:
                raster_names["seams"] = "processing_seam_distance_classes.tif"
            for key, name in raster_names.items():
                writer = stack.enter_context(rasterio.open(folder / name, "w", **profile))
                writer.update_tags(
                    class_legend=json.dumps(
                        dict(enumerate(SEAM_LABELS if key == "seams" else LABELS[key]))
                    ),
                    nodata_class="255",
                    source="explicit pipeline metadata" if key == "seams" else "original DEM only",
                    transfer="nearest source cell",
                    resampling_sr_baseline="none",
                )
                writers[key] = writer
            blocks = stack.enter_context(
                (folder / "geomorphic_blocks.geojson").open("x", encoding="utf-8")
            )
            blocks.write(
                '{"type":"FeatureCollection","crs":'
                + json.dumps({"type": "name", "properties": {"name": str(sr.crs)}})
                + ',"features":['
            )
            block_count = 0
            uniform_blocks = {
                "all_exact_zero": 0,
                "at_least_99pct_exact_zero": 0,
                "at_least_99pct_abs_le_0_1": 0,
            }
            for window in windows(sr.width, sr.height, block_size):
                left, lv = _read(sr, window)
                right, rv = _read(baseline, window)
                valid = lv & rv
                delta = np.zeros(left.shape)
                with np.errstate(over="raise", invalid="raise"):
                    delta[valid] = left[valid] - right[valid]
                for border, summary in borders.items():
                    summary.update(
                        delta[valid & interior_mask(window, sr.width, sr.height, border)]
                    )
                rows = np.arange(int(window.height))[:, None] + window.row_off
                for n, summary in last_rows.items():
                    summary.update(delta[valid & (rows < sr.height - n)])
                interior = valid & interior_mask(window, sr.width, sr.height, 2)
                classification: dict[str, Any] = {}
                if source:
                    attributes = source.read(window)
                    classification = classify_terrain(
                        attributes,
                        tuple(thresholds["curvature"]["threshold_values"]),
                        tuple(thresholds["roughness"]["threshold_values"]),
                        source_near_zero_tolerance,
                    )
                    for key, class_summary in terrain.items():
                        class_summary.update(delta, classification[key], interior)
                nearest = np.full(delta.shape, np.inf)
                for name, seam_summary in seams.items():
                    distance = grid.distances(name, window)
                    nearest = np.minimum(nearest, distance)
                    seam_summary.update(delta, seam_classes(distance), interior)
                    group = np.where(distance < 2, 0, np.where(distance >= 16, 1, np.nan))
                    contrasts[name].update(delta, group, interior)
                if grid.layers:
                    classification["seams"] = seam_classes(nearest)
                if drainage:
                    distances.update(delta, drainage.classes(sr, window), interior)
                for key, writer in writers.items():
                    classes = classification[key]
                    output = np.full(delta.shape, 255, dtype=np.uint8)
                    finite = np.isfinite(classes) & valid
                    output[finite] = classes[finite].astype(np.uint8)
                    writer.write(output, 1, window=window)
                dx, vx, dy, vy = directional_pairs(sr, baseline, window)
                local_direction = {}
                for axis, diff, pairs in (("dx", dx, vx), ("dy", dy, vy)):
                    absolute = np.abs(diff[pairs])
                    directions["global"][axis].update(absolute)
                    rr, cc = np.mgrid[: diff.shape[0], : diff.shape[1]]
                    rr, cc = rr + int(window.row_off), cc + int(window.col_off)
                    inside = (
                        (rr >= 2)
                        & (cc >= 2)
                        & (rr + (axis == "dy") < sr.height - 2)
                        & (cc + (axis == "dx") < sr.width - 2)
                    )
                    directions["interior_border_2"][axis].update(np.abs(diff[pairs & inside]))
                    local_direction[f"mean_abs_{axis}"] = (
                        float(absolute.mean()) if absolute.size else None
                    )
                selected = delta[valid]
                absolute = np.abs(selected)
                count = selected.size
                props = {
                    "row": int(window.row_off),
                    "column": int(window.col_off),
                    "width": int(window.width),
                    "height": int(window.height),
                    "valid_count": int(count),
                    "mean_delta": float(selected.mean()) if count else None,
                    "mean_abs_delta": float(absolute.mean()) if count else None,
                    "std_delta": float(selected.std()) if count else None,
                    "rmse_difference": float(np.sqrt(np.mean(selected**2))) if count else None,
                    "max_abs_delta": float(absolute.max()) if count else None,
                    "pct_delta_exact_zero": 100 * int(np.count_nonzero(selected == 0)) / count
                    if count
                    else None,
                    "pct_abs_delta_le_001": 100 * int(np.count_nonzero(absolute <= 0.01)) / count
                    if count
                    else None,
                    "pct_abs_delta_le_01": 100 * int(np.count_nonzero(absolute <= 0.1)) / count
                    if count
                    else None,
                    **{
                        f"pct_abs_gt_{t}": 100 * int(np.count_nonzero(absolute > t)) / count
                        if count
                        else None
                        for t in (1, 2, 5, 10)
                    },
                    **local_direction,
                }
                if count:
                    zero_pct = props["pct_delta_exact_zero"]
                    near_zero_pct = props["pct_abs_delta_le_01"]
                    assert zero_pct is not None
                    assert near_zero_pct is not None
                    uniform_blocks["all_exact_zero"] += int(zero_pct == 100)
                    uniform_blocks["at_least_99pct_exact_zero"] += int(zero_pct >= 99)
                    uniform_blocks["at_least_99pct_abs_le_0_1"] += int(near_zero_pct >= 99)
                c, r, w, h = window.col_off, window.row_off, window.width, window.height
                ring = [
                    sr.transform * p
                    for p in ((c, r), (c + w, r), (c + w, r + h), (c, r + h), (c, r))
                ]
                feature = {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                    "properties": props,
                }
                blocks.write(("," if block_count else "") + json.dumps(feature, allow_nan=False))
                block_count += 1
            blocks.write("]}\n")
            if not borders[0].stats.count:
                raise ValueError("No valid pixels in common.")
            skipped = {"status": "not_executed", "reason": "original source DEM not supplied"}

            def section(key: str) -> dict[str, Any]:
                return {"status": "executed", **terrain[key].report()} if source else dict(skipped)

            report: dict[str, Any] = {
                "schema_version": "sr-geomorphic-diagnosis.v1",
                "definition": "delta = SR - external baseline, float64",
                "inputs": {"sr": _identity(sr_path), "baseline": _identity(baseline_path)},
                "input_source_dem": {
                    "status": "supplied",
                    "identity": _identity(source_dem_path),
                    "grid": source_grid,
                }
                if source_dem_path
                else skipped,
                "source_dem_scaling": {
                    "factor": source_dem_vertical_scale,
                    "operation": "raw elevation * explicit factor",
                    "zero_is_nodata": "not changed; declared masks/nodata respected",
                },
                "parameters": {
                    "block_size": block_size,
                    "sample_size": sample_size,
                    "per_class_sample_capacity": per_class_capacity,
                    "seed": seed,
                    "source_near_zero_tolerance_m": source_near_zero_tolerance,
                    "terrain_radii_requested_m": terrain_radii_m,
                },
                "grids": {"sr": _grid(sr), "baseline": _grid(baseline)},
                "grid_alignment": {
                    "grid_alignment_tolerance_pixels": GRID_ALIGNMENT_TOLERANCE_PIXELS,
                    "maximum_grid_corner_offset_pixels": max_grid_corner_offset_pixels(
                        sr, baseline
                    ),
                    "resampling": "none",
                },
                "border_sensitivity": {str(b): s.report() for b, s in borders.items()},
                "last_rows_only_sensitivity": {str(n): s.report() for n, s in last_rows.items()},
                "delta_zero_analysis": {
                    "global": borders[0].report()["zero_counts"],
                    "interior_border_2": borders[2].report()["zero_counts"],
                    "block_field_thresholds_m": {
                        "pct_abs_delta_le_001": 0.01,
                        "pct_abs_delta_le_01": 0.1,
                    },
                    "block_uniformity": {"block_count": block_count, **uniform_blocks},
                },
                "terrain_method": source.report() if source else skipped,
                "terrain_classification_thresholds": thresholds,
                "slope_analysis": section("slope"),
                "terrain_position_analysis": {
                    "status": "executed",
                    "local": terrain["position_local"].report(),
                    "intermediate": terrain["position_intermediate"].report(),
                }
                if source
                else skipped,
                "curvature_analysis": section("curvature"),
                "roughness_analysis": section("roughness"),
                "source_dem_near_zero_analysis": section("source_zero"),
                "combined_terrain_analysis": section("combined"),
                "valley_like_context_analysis": section("valley_like"),
                "association_domain": (
                    "common valid interior border=2, independently masked for each attribute; "
                    "percent denominator = eligible per analysis"
                ),
                "reference_drainage_analysis": {**drainage.description, **distances.report()}
                if drainage
                else {"status": "not_executed", "reason": "external reference not supplied"},
                "processing_grid_analysis": grid.metadata,
                "seam_distance_analysis": {
                    "status": "executed" if seams else "not_executed",
                    "layers": {k: v.report() for k, v in seams.items()},
                    "contrasts": {k: v.report() for k, v in contrasts.items()},
                    "intervals": (
                        "[0,1),[1,2),[2,4),[4,8),[8,16),[16,infinity); centers to internal edges"
                    ),
                },
                "directional_structure_analysis": {
                    domain: {axis: s.report() for axis, s in axes.items()}
                    for domain, axes in directions.items()
                },
                "periodicity_analysis": periodicity(sr, baseline, block_size, grid),
                "spatial_blocks": {
                    "path": "geomorphic_blocks.geojson",
                    "count": block_count,
                    "crs_format": "native CRS legacy GeoJSON for QGIS",
                },
                "generated_products": names,
                "software": {
                    "numpy": np.__version__,
                    "rasterio": rasterio.__version__,
                    "gdal": rasterio.__gdal_version__,
                },
                "observations": [],
                "interpretations": [],
                "open_hypotheses": [
                    (
                        "Terrain association, processing structure and boundary artifacts can "
                        "coexist; no independent terrain truth."
                    ),
                    (
                        "Neither zero elevation, negative TPI nor concavity identifies water "
                        "or channels."
                    ),
                ],
                "limitations": [
                    (
                        "Exact counts/moments use all eligible pixels with float64 arithmetic; "
                        "quantiles use bounded PCG64 samples."
                    ),
                    (
                        "Directional statistics are elevation differences between adjacent "
                        "grid indices, not per-meter derivatives."
                    ),
                    (
                        "Class associations are descriptive, not controlled causal "
                        "comparisons; native source resolution limits terrain interpretation."
                    ),
                    (
                        "No float32 delta was generated/read; existing spatial products and "
                        "historical diagnosis were not overwritten."
                    ),
                    (
                        "Memory O(block squared + source patch plus halo + sample_size + "
                        "bounded vector input); GDAL cache is additional."
                    ),
                ],
            }
            report["questions"] = _answers(report)
            report["observations"] = [report["questions"][k] for k in ("1", "2", "3", "4", "12")]
            report["interpretations"] = [
                "Associations describe differences between surfaces, never terrain accuracy.",
                "No unique geomorphic or processing cause is selected automatically.",
            ]
        write_geomorphic_reports(report, folder)
        for name in names:
            (output_dir / name).hardlink_to(folder / name)
    return report


def write_geomorphic_reports(report: dict[str, Any], folder: Path) -> None:
    lines = [
        "# Diagnóstico geomorfológico SR × baseline",
        "",
        "Diferenças entre superfícies; não são erros contra terreno real.",
        "",
        "## Sensibilidade à borda",
        "",
        "| Borda | Válidos | RMSE | MAE | Min | Max | % abs>1 | % abs>5 | % abs>50 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for border, s in report["border_sensitivity"].items():
        lines.append(
            f"| {border} | "
            + " | ".join(
                str(s[k])
                for k in (
                    "count",
                    "rmse_surface_difference",
                    "mean_abs_delta",
                    "min",
                    "max",
                    "pct_abs_gt_1",
                    "pct_abs_gt_5",
                    "pct_abs_gt_50",
                )
            )
            + " |"
        )
    lines += ["", "## Perguntas obrigatórias", ""]
    lines += [f"{k}. {v}" for k, v in sorted(report["questions"].items(), key=lambda p: int(p[0]))]
    lines += [
        "",
        "## Associações por classe",
        "",
        "Domínio: interior border=2; percentuais relativos aos elegíveis de cada análise.",
        "",
    ]
    sections = [
        "slope_analysis",
        "curvature_analysis",
        "roughness_analysis",
        "source_dem_near_zero_analysis",
        "combined_terrain_analysis",
        "valley_like_context_analysis",
        "reference_drainage_analysis",
    ]
    for key in sections:
        item = report[key]
        lines += [f"### {key}", "", f"Estado: {item['status']}", ""]
        if item["status"] == "executed":
            lines += [
                "| Classe | Count | MAE | RMSE | P05 | P50 | P95 | % abs>1 | % abs>5 |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for c in item["classes"]:
                lines.append(
                    f"| {c['class']} | "
                    + " | ".join(
                        str(c[k])
                        for k in (
                            "count",
                            "mean_abs_delta",
                            "rmse_surface_difference",
                            "P05",
                            "P50",
                            "P95",
                            "pct_abs_gt_1",
                            "pct_abs_gt_5",
                        )
                    )
                    + " |"
                )
        lines.append("")
    for key in ("observations", "interpretations", "open_hypotheses", "limitations"):
        lines += [f"## {key}", "", *[f"- {v}" for v in report[key]], ""]
    lines += [
        (
            "Percentis são estimativas quando a população excede a amostra; consultar "
            "distribution em cada grupo."
        ),
        "JSON contém todas as tabelas, limiares, métodos, perfis, máscaras, hashes e parâmetros.",
        "SR e baseline não foram reamostrados. Produtos float32 anteriores não foram recriados.",
    ]
    with (folder / "geomorphic_diagnosis.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
    with (folder / "geomorphic_diagnosis.md").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
