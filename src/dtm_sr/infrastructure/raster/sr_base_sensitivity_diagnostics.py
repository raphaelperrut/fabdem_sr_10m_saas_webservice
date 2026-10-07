"""S01-I05 forensic base provenance and deterministic bounded base uncertainty."""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import rasterio
from rasterio.windows import Window

from dtm_sr.domain.geospatial import GridSpec
from dtm_sr.infrastructure.raster import real_input_alignment as production
from dtm_sr.infrastructure.raster.sr_decomposition_diagnostics import (
    COMPONENTS,
    KNOWN_EXTREMES,
    SECTIONS,
    DecompositionSummary,
    ProductionBase,
    point_decomposition,
)
from dtm_sr.infrastructure.raster.sr_diagnostics import (
    FloatArray,
    StreamingStatistics,
    _grid,
    _identity,
    _read,
    validate_grids,
    windows,
)
from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import LABELS
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import file_identity, interior_mask
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import SourceTerrain, classify_terrain

HISTORICAL_EVIDENCE_SCHEMA = "sr-historical-base-evidence.v1"
EPSILONS = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 50.0)
STRUCTURAL_LIMITATION = (
    "Bounded base uncertainty preserves grid, footprint and eligible mask. "
    "Mask/extent/fill/repair errors change support or the operator and are not "
    "represented adequately by a small scalar metric envelope."
)


def primary_hash(identity: dict[str, Any]) -> str:
    path = Path(identity["path"]).resolve()
    return str(next(f["sha256"] for f in identity["files"] if Path(f["path"]).resolve() == path))


def validate_historical_artifact(
    evidence: dict[str, Any],
    identities: dict[str, Any],
    scale: float,
) -> dict[str, Any]:
    """An explicit artifact/role/job chain is required; matching settings are insufficient.

    This contract describes preserved evidence, never a flag authorizing an exact
    claim. Reconstructed/embedded chunk bases are not promoted by this adapter.
    """
    problems = []
    if evidence.get("schema_version") != HISTORICAL_EVIDENCE_SCHEMA:
        problems.append("not an explicit historical base evidence record")
    for key in ("sr", "source_dem"):
        if evidence.get(f"{key}_sha256") != primary_hash(identities[key]):
            problems.append(f"{key} hash does not identify analyzed input")
    if not evidence.get("job_id") or not evidence.get("code_revision"):
        problems.append("missing job ID / producing code revision")
    links = evidence.get("execution_artifacts", {})
    for role, expected_hash in (
        ("source_dem", primary_hash(identities["source_dem"])),
        ("observed_sr", primary_hash(identities["sr"])),
        ("composition_base", evidence.get("artifact_sha256")),
    ):
        link = links.get(role, {})
        if link.get("job_id") != evidence.get("job_id") or link.get("sha256") != expected_hash:
            problems.append(f"{role} execution artifact does not corroborate job/hash chain")
    if evidence.get("artifact_role") != "final_composition_base_before_residual":
        problems.append("artifact is not the documented base of final composition")
    if evidence.get("source_vertical_scale") != scale:
        problems.append("source scale not proved")
    if evidence.get("vertical_unit") != "m" or not evidence.get("preprocessing"):
        problems.append("physical meters / preprocessing not documented")
    if not evidence.get("mask_policy") or not evidence.get("nodata_policy"):
        problems.append("mask/nodata policy not documented")
    if not evidence.get("artifact_path") or problems:
        return {"status": "blocked", "reasons": problems or ["artifact path absent"]}
    path = Path(evidence["artifact_path"])
    try:
        identity = _identity(path)
        if primary_hash(identity) != evidence.get("artifact_sha256"):
            problems.append("historical artifact hash mismatch")
        with rasterio.open(path) as dataset, rasterio.open(identities["sr"]["path"]) as sr:
            band = evidence.get("base_band")
            if (
                not isinstance(band, int)
                or isinstance(band, bool)
                or not 1 <= band <= dataset.count
            ):
                problems.append("explicit base channel index absent/invalid")
            else:
                if dataset.descriptions[band - 1] != "dem_base":
                    problems.append("channel description does not identify dem_base")
                unit = dataset.units[band - 1] or dataset.tags(band).get("unit")
                if unit != "m" or dataset.scales[band - 1] != 1 or dataset.offsets[band - 1] != 0:
                    problems.append("base channel physical meter encoding unproved")
            if (
                dataset.crs != sr.crs
                or dataset.transform != sr.transform
                or dataset.shape != sr.shape
            ):
                problems.append("historical base not exactly on observed SR grid")
        return (
            {"status": "blocked", "reasons": problems}
            if problems
            else {
                "status": "exact_historical_artifact",
                "artifact": identity,
                "base_band": band,
                "evidence": evidence,
                "reason": (
                    "Explicit job/source/SR/artifact hash chain, final-base role, "
                    "channel units and exact grid verified."
                ),
            }
        )
    except (OSError, ValueError) as exc:
        return {"status": "blocked", "reasons": [str(exc)]}


def forensic_inventory(
    roots: tuple[Path, ...],
    identities: dict[str, Any],
    scale: float,
    *,
    exclude: Path | None = None,
) -> dict[str, Any]:
    """Catalog metadata/tags, not pixel arrays. Hash aliases only with compatible byte size.

    Derived diagnostic references are distinguished from historical job evidence.
    Large JSON/logs are explicitly skipped; a limited search is not proof of absence.
    """
    hashes = {primary_hash(value): key for key, value in identities.items()}
    names = {Path(value["path"]).name.lower(): key for key, value in identities.items()}
    sizes = {f["size_bytes"] for value in identities.values() for f in value["files"]}
    json_records: list[dict[str, Any]] = []
    rasters: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    evidence_records: list[dict[str, Any]] = []
    extensions: Counter[str] = Counter()
    total_bytes = 0
    for root in roots:
        if not root.exists():
            skipped.append({"path": str(root.resolve()), "reason": "search root absent"})
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or (exclude and path.resolve().is_relative_to(exclude.resolve())):
                continue
            if path.name.startswith(".S01-I05-"):
                continue
            size = path.stat().st_size
            total_bytes += size
            suffix = path.suffix.lower()
            extensions[suffix] += 1
            payload_metadata: dict[str, Any] = {}
            if path.name == "payload" and (path.parent / "metadata.json").exists():
                payload_metadata = json.loads((path.parent / "metadata.json").read_text())
                content_type = payload_metadata.get("content_type", "")
                suffix = (
                    ".tif"
                    if "image/tiff" in content_type
                    else ".json"
                    if "json" in content_type
                    else suffix
                )
            if suffix in {".json", ".log", ".txt", ".xml"}:
                if size > 16_000_000:
                    skipped.append(
                        {
                            "path": str(path.resolve()),
                            "reason": "text exceeds 16 MB",
                            "size_bytes": size,
                        }
                    )
                    continue
                try:
                    content = path.read_text(encoding="utf-8-sig")
                    data = json.loads(content) if suffix == ".json" else {}
                except (ValueError, UnicodeError, OSError) as exc:
                    skipped.append({"path": str(path.resolve()), "reason": str(exc)})
                    continue
                schema = data.get("schema_version") if isinstance(data, dict) else None
                matches = [
                    key for token, key in {**hashes, **names}.items() if token in content.lower()
                ]
                record = {
                    **file_identity(path),
                    "schema_version": schema,
                    "job_id": data.get("job_id") if isinstance(data, dict) else None,
                    "artifact_type": data.get("artifact_type") if isinstance(data, dict) else None,
                    "filename": data.get("filename") if isinstance(data, dict) else None,
                    "artifact_id": data.get("artifact_id") if isinstance(data, dict) else None,
                    "checksum_sha256": data.get("checksum_sha256")
                    if isinstance(data, dict)
                    else None,
                    "fabdem_sha256": data.get("fabdem_sha256") if isinstance(data, dict) else None,
                    "execution": data.get("execution") if isinstance(data, dict) else None,
                    "artifact_metadata": data.get("metadata") if isinstance(data, dict) else None,
                    "payload_metadata": payload_metadata or None,
                    "reference_matches": sorted(set(matches)),
                    "evidence_kind": "derived_diagnostic"
                    if schema and schema.startswith("sr-") and schema != HISTORICAL_EVIDENCE_SCHEMA
                    else "job_or_other_metadata",
                }
                if suffix == ".json" or matches:
                    json_records.append(record)
                if schema == HISTORICAL_EVIDENCE_SCHEMA:
                    claim = dict(data)
                    artifact_path = Path(claim.get("artifact_path", "."))
                    if not artifact_path.is_absolute():
                        claim["artifact_path"] = str((path.parent / artifact_path).resolve())
                    evidence_records.append(
                        {
                            "metadata": record,
                            **validate_historical_artifact(claim, identities, scale),
                        }
                    )
            elif suffix in {".tif", ".tiff", ".vrt"}:
                try:
                    with rasterio.open(path) as dataset:
                        grid = _grid(dataset)
                        record = {
                            "path": str(path.resolve()),
                            "size_bytes": size,
                            "mtime_ns": path.stat().st_mtime_ns,
                            "grid": grid,
                            "descriptions": list(dataset.descriptions),
                            "units": list(dataset.units),
                            "tags": dataset.tags(),
                            "band_tags": {
                                str(i): dataset.tags(i) for i in range(1, dataset.count + 1)
                            },
                            "base_channels_named": [
                                i
                                for i, name in enumerate(dataset.descriptions, 1)
                                if name == "dem_base"
                            ],
                            "artifact_metadata": payload_metadata or None,
                            "sr_geometry_match": False,
                        }
                    with rasterio.open(identities["sr"]["path"]) as sr:
                        record["sr_geometry_match"] = (
                            grid["crs"] == str(sr.crs)
                            and grid["transform"] == list(sr.transform)[:6]
                            and grid["width"] == sr.width
                            and grid["height"] == sr.height
                        )
                    if size in sizes or payload_metadata:
                        record["identity"] = _identity(path)
                        record["byte_identical_to"] = hashes.get(primary_hash(record["identity"]))
                        record["artifact_checksum_verified"] = (
                            primary_hash(record["identity"])
                            == payload_metadata.get("checksum_sha256")
                            if payload_metadata
                            else None
                        )
                    rasters.append(record)
                except (OSError, ValueError) as exc:
                    skipped.append({"path": str(path.resolve()), "reason": str(exc)})
    accepted = [
        record for record in evidence_records if record["status"] == "exact_historical_artifact"
    ]
    return {
        "status": "exact_historical_artifact" if accepted else "approximate",
        "search_roots": [str(root.resolve()) for root in roots],
        "file_counts_by_extension": dict(extensions),
        "total_bytes_in_inventory": total_bytes,
        "metadata_records": json_records,
        "raster_records": rasters,
        "historical_evidence_records": evidence_records,
        "accepted_historical_bases": accepted,
        "skipped_or_errors": skipped,
        "matching_policy": (
            "configuration similarity, bounds alone and derived diagnostic references "
            "do not prove execution identity"
        ),
        "reason": "Historical base artifact chain verified"
        if accepted
        else (
            "No preserved base with verified job/source/SR identity "
            "and final-composition role found within listed roots."
        ),
    }


def perturbed_components(
    c: FloatArray, q: FloatArray, b: FloatArray, error: FloatArray
) -> dict[str, FloatArray]:
    changed = b + error
    return {"B_star": changed, "I_star": changed - q, "R_star": c - changed, "T": c - q}


def critical_epsilon(higher: float | None, lower: float | None) -> float | None:
    return (
        (higher - lower) / 2
        if higher is not None and lower is not None and higher > lower
        else None
    )


def mae_envelope(mae_r: float | None, mae_i: float | None, epsilon: float) -> dict[str, Any]:
    if not math.isfinite(epsilon) or epsilon < 0:
        raise ValueError("epsilon must be finite and nonnegative")
    if mae_r is None or mae_i is None:
        return {
            "epsilon_m": epsilon,
            "lower_MAE_R": None,
            "upper_MAE_R": None,
            "lower_MAE_I": None,
            "upper_MAE_I": None,
            "R_MAE_guaranteed_greater_than_I": None,
        }
    return {
        "epsilon_m": epsilon,
        "lower_MAE_R": max(mae_r - epsilon, 0.0),
        "upper_MAE_R": mae_r + epsilon,
        "lower_MAE_I": max(mae_i - epsilon, 0.0),
        "upper_MAE_I": mae_i + epsilon,
        "R_MAE_guaranteed_greater_than_I": max(mae_r - epsilon, 0.0) > mae_i + epsilon,
    }


def bounds_for_summary(summary: dict[str, Any], epsilons: tuple[float, ...]) -> dict[str, Any]:
    return {
        "count": summary["count"],
        "MAE_R": summary["mean_abs_R"],
        "MAE_I": summary["mean_abs_I"],
        "epsilon_critical_mae": critical_epsilon(summary["mean_abs_R"], summary["mean_abs_I"]),
        "critical_operator": "epsilon < critical (strict); equality not guaranteed",
        "envelopes": [
            mae_envelope(summary["mean_abs_R"], summary["mean_abs_I"], e) for e in epsilons
        ],
    }


def ordering_bounds(
    lower: dict[str, Any], higher: dict[str, Any], epsilons: tuple[float, ...]
) -> dict[str, Any]:
    lo, hi = lower["mean_abs_R"], higher["mean_abs_R"]
    return {
        "lower_class": lower["class"],
        "higher_class": higher["class"],
        "MAE_R_lower_class": lo,
        "MAE_R_higher_class": hi,
        "epsilon_critical_ordering": critical_epsilon(hi, lo),
        "envelopes": [
            {
                "epsilon_m": e,
                "lower_bound_higher_class": max(hi - e, 0) if hi is not None else None,
                "upper_bound_lower_class": lo + e if lo is not None else None,
                "ordering_guaranteed": max(hi - e, 0) > lo + e
                if lo is not None and hi is not None
                else None,
            }
            for e in epsilons
        ],
    }


def terrain_envelopes(reference: dict[str, Any], epsilons: tuple[float, ...]) -> dict[str, Any]:
    result = {}
    for key, section in SECTIONS.items():
        groups = reference[section]["classes"]
        if [group["class"] for group in groups] != list(LABELS[key]):
            raise ValueError("Reference terrain classes differ from I03c/I04")
        pairs = (
            [(i, i + 1) for i in range(len(groups) - 1)]
            if key in {"slope", "roughness"}
            else [(i, j) for i in range(len(groups)) for j in range(i + 1, len(groups))]
        )
        contrasts = []
        for i, j in pairs:
            low, high = groups[i], groups[j]
            if (
                key not in {"slope", "roughness"}
                and low["mean_abs_R"] is not None
                and high["mean_abs_R"] is not None
                and low["mean_abs_R"] > high["mean_abs_R"]
            ):
                low, high = high, low
            contrasts.append(ordering_bounds(low, high, epsilons))
        result[section.replace("decomposition", "sensitivity")] = {
            "classes": [
                {"class": group["class"], **bounds_for_summary(group, epsilons)} for group in groups
            ],
            "class_contrasts": contrasts,
            "all_adjacent_ordering": [
                {
                    "epsilon_m": e,
                    "guaranteed": all(
                        pair["envelopes"][n]["ordering_guaranteed"] is True for pair in contrasts
                    ),
                }
                for n, e in enumerate(epsilons)
            ]
            if key in {"slope", "roughness"}
            else None,
            "end_to_end_contrast": ordering_bounds(groups[0], groups[-1], epsilons)
            if key in {"slope", "roughness"}
            else None,
        }
    return result


class GuaranteeCounts:
    """Exact strict threshold counts in O(block + number of epsilons), no samples."""

    def __init__(self, epsilons: tuple[float, ...], tolerance: float) -> None:
        self.epsilons, self.tolerance = epsilons, tolerance
        self.count = 0
        self.counts = {
            key: np.zeros(len(epsilons), dtype=np.int64)
            for key in ("residual", "interpolation", "away", "toward")
        }

    def update(self, total: FloatArray, interpolation: FloatArray, residual: FloatArray) -> None:
        ai, ar, at = np.abs(interpolation), np.abs(residual), np.abs(total)
        self.count += int(total.size)
        for key, margin, factor in (
            ("residual", ar - ai, 2),
            ("interpolation", ai - ar, 2),
            ("away", at - ai, 1),
            ("toward", ai - at, 1),
        ):
            thresholds = np.array(self.epsilons) * factor + self.tolerance
            codes = np.searchsorted(thresholds, margin, side="left")
            bins = np.bincount(codes, minlength=len(thresholds) + 1)
            self.counts[key] += np.cumsum(bins[::-1])[::-1][1:]

    def report(self) -> list[dict[str, Any]]:
        rows = []
        labels = {
            "residual": "guaranteed_residual_dominant",
            "interpolation": "guaranteed_interpolation_dominant",
            "away": "guaranteed_away_from_baseline",
            "toward": "guaranteed_toward_baseline",
        }
        for i, epsilon in enumerate(self.epsilons):
            row: dict[str, Any] = {"epsilon_m": epsilon, "count": self.count}
            for family, names in (
                ("dominance", ("residual", "interpolation")),
                ("baseline_direction", ("away", "toward")),
            ):
                counts = {labels[name]: int(self.counts[name][i]) for name in names}
                counts["not_guaranteed"] = self.count - sum(counts.values())
                row[family] = {
                    key: {"count": n, "percent": 100 * n / self.count if self.count else None}
                    for key, n in counts.items()
                }
            rows.append(row)
        return rows


def minimum_base_correction(residual: FloatArray, limit: float) -> FloatArray:
    """Minimum |e| to reach |R-e|<=limit; infimum for the strict '<' requirement."""
    if not math.isfinite(limit) or limit < 0:
        raise ValueError("residual limit must be finite and nonnegative")
    return np.maximum(np.abs(residual) - limit, 0.0)


def correction_distribution(stats: StreamingStatistics, limit: float) -> dict[str, Any]:
    sample = minimum_base_correction(stats.sample, limit)
    quantiles = np.percentile(sample, [50, 95, 99]) if stats.count else [None] * 3
    return {
        "residual_limit_m": limit,
        "operator": "abs(R_star) <= limit; strict below uses infimum",
        "count": stats.count,
        **{
            f"P{p}": float(v) if v is not None else None
            for p, v in zip((50, 95, 99), quantiles, strict=True)
        },
        "max": max(stats.maximum - limit, 0.0) if stats.count else None,
        "distribution": stats.report()["distribution"] if stats.count else {"estimated": False},
    }


class HistoricalBase:
    def __init__(self, dataset: Any, band: int) -> None:
        self.dataset, self.band = dataset, band

    def read(self, window: Window) -> tuple[FloatArray, Any]:
        values = self.dataset.read(self.band, window=window, out_dtype="float64")
        valid = (self.dataset.read_masks(self.band, window=window) > 0) & np.isfinite(values)
        nodata = self.dataset.nodatavals[self.band - 1]
        if nodata is not None:
            valid &= values != nodata
        return values, valid


class LegacyBase:
    """Historical read_fabdem at 7d154d9: existing helper, bilinear then scale."""

    def __init__(self, source: Any, target: Any, scale: float) -> None:
        self.source, self.target, self.scale = source, target, scale

    def read(self, window: Window) -> tuple[FloatArray, Any]:
        grid = GridSpec(
            crs=str(self.target.crs),
            transform=tuple(self.target.window_transform(window))[:6],
            width=int(window.width),
            height=int(window.height),
            resolution=self.target.res,
        )
        values, invalid = production._reproject_dataset_band(
            dataset=self.source,
            target_grid=grid,
            src_nodata=self.source.nodata,
            resampling="bilinear",
            step=production.RasterAlignmentStep.READ_FABDEM,
            code=production.RasterAlignmentErrorCode.FABDEM_OPEN_FAILED,
        )
        # Historical tuples multiply Python floats AFTER float32 resampling; no round.
        return np.asarray(values, dtype=np.float64) * self.scale, ~np.asarray(invalid, dtype=bool)


LEGACY_EVIDENCE: dict[str, Any] = {
    "name": "historical_bilinear_then_scale_7d154d9",
    "why_plausible": (
        "read_fabdem in parent of 83ee3e3 (7d154d9, 2026-08-18) used bilinear "
        "then vertical_scale; code is preserved in Git"
    ),
    "code_source": "7d154d9:src/dtm_sr/infrastructure/raster/real_input_alignment.py::read_fabdem",
    "shared_helpers": (
        "current _reproject_dataset_band and _read_dataset_band_same_crs, "
        "unchanged algorithm inspected against that revision"
    ),
    "parameters": {
        "resampling": "bilinear",
        "warp_dtype": "float32",
        "scale_dtype": "Python float / float64",
        "rounding": "none",
        "mask": "historical nodata/finitude; same-CRS read path has no separate read_masks",
    },
    "historical_execution_status": (
        "unverified; candidate operator on observed SR grid, "
        "not reconstruction of historical chunks/mosaic"
    ),
}


def validate_reference(
    path: Path, identities: dict[str, Any], scale: float, block_size: int, seed: int
) -> dict[str, Any]:
    if path.stat().st_size > 16_000_000:
        raise ValueError("Reference diagnosis exceeds 16 MB")
    reference = json.loads(path.read_text(encoding="utf-8"))
    if reference.get("schema_version") != "sr-decomposition-diagnosis.v1":
        raise ValueError("Reference must be an I04 decomposition diagnosis")
    for key in identities:
        recorded = reference["inputs"][key]
        expected = identities[key]
        if Path(recorded["path"]).resolve() != Path(expected["path"]).resolve() or sorted(
            (Path(f["path"]).name, f["sha256"], f["size_bytes"]) for f in recorded["files"]
        ) != sorted(
            (Path(f["path"]).name, f["sha256"], f["size_bytes"]) for f in expected["files"]
        ):
            raise ValueError(f"Reference {key} identity/sidecars differ")
    parameters = reference["parameters"]
    if (
        parameters["source_dem_vertical_scale"] != scale
        or parameters["block_size"] != block_size
        or parameters["seed"] != seed
        or parameters["base_zero_is_nodata"]
    ):
        raise ValueError("Reference scale/window/seed/zero policy differ from reference B path")
    if reference["base_reconstruction"]["source_function"] != "_read_preprocessed_fabdem_band":
        raise ValueError("Unsupported reference base algorithm")
    return dict(reference)


def diagnose_base_sensitivity(
    sr_path: Path,
    baseline_path: Path,
    source_dem_path: Path,
    output_dir: Path,
    *,
    source_dem_vertical_scale: float,
    reference_diagnosis_path: Path,
    block_size: int = 512,
    sample_size: int = 200_000,
    seed: int = 42,
    epsilons: tuple[float, ...] = EPSILONS,
    tolerance: float = 0.01,
    search_roots: tuple[Path, ...] = (Path("var/artifacts"), Path("var/cache"), Path("outputs")),
    test_legacy_base: bool = False,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """A forensic gate first; then one bounded pixel pass, reusing verified I04 class moments."""
    if block_size < 1 or sample_size < 1 or seed < 0:
        raise ValueError("block/sample sizes must be positive; seed nonnegative")
    if (
        not epsilons
        or tuple(sorted(set(epsilons))) != epsilons
        or not all(math.isfinite(e) and e >= 0 for e in epsilons)
    ):
        raise ValueError("epsilons must be finite, nonnegative and strictly increasing")
    if (
        not math.isfinite(tolerance)
        or tolerance < 0
        or not math.isfinite(source_dem_vertical_scale)
        or source_dem_vertical_scale <= 0
    ):
        raise ValueError("tolerance/scale invalid")
    if source_dem_path.resolve() in {sr_path.resolve(), baseline_path.resolve()}:
        raise ValueError("source DEM must be original input")
    names = ("base_provenance_and_sensitivity.json", "base_provenance_and_sensitivity.md")
    if any((output_dir / name).exists() for name in names):
        raise ValueError("Output already exists; choose a new directory")
    identities = {
        "sr": _identity(sr_path),
        "baseline": _identity(baseline_path),
        "source_dem": _identity(source_dem_path),
    }
    audit = forensic_inventory(
        search_roots, identities, source_dem_vertical_scale, exclude=output_dir
    )
    prior = validate_reference(
        reference_diagnosis_path, identities, source_dem_vertical_scale, block_size, seed
    )
    if prior["parameters"]["decomposition_equality_tolerance_m"] != tolerance:
        raise ValueError("Reference decomposition tolerance differs")
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".base-sensitivity-", dir=output_dir) as temporary:
        folder = Path(temporary)
        with ExitStack() as stack:
            sr = stack.enter_context(rasterio.open(sr_path))
            baseline = stack.enter_context(rasterio.open(baseline_path))
            source = stack.enter_context(rasterio.open(source_dem_path))
            validate_grids(sr, baseline)
            reconstruction = ProductionBase(source, sr, source_dem_vertical_scale, False, False)
            base: ProductionBase | HistoricalBase = reconstruction
            recovered = audit["accepted_historical_bases"]
            if len({primary_hash(item["artifact"]) for item in recovered}) > 1:
                raise ValueError("Historical base blocked: conflicting exact artifact claims")
            if recovered:
                item = recovered[0]
                dataset = stack.enter_context(rasterio.open(item["artifact"]["path"]))
                base = HistoricalBase(dataset, item["base_band"])
            reference_provenance = recovered[0] if recovered else reconstruction.provenance
            summaries = {
                key: DecompositionSummary(sample_size, seed, tolerance)
                for key in ("global", "interior_border_2")
            }
            guarantees = {key: GuaranteeCounts(epsilons, tolerance) for key in summaries}
            last_rows = {
                row: StreamingStatistics(sample_size=sample_size, seed=seed)
                for row in sorted({max(0, sr.height - 2), sr.height - 1})
            }
            points: dict[tuple[int, int], dict[str, Any]] = {
                p: {"row": p[0], "col": p[1], "status": "outside_grid"} for p in KNOWN_EXTREMES
            }
            exact_terrain = (
                SourceTerrain(source, sr, source_dem_vertical_scale, (90, 300))
                if recovered
                else None
            )
            exact_ocean = DecompositionSummary(sample_size, seed, tolerance) if recovered else None
            exact_classes = (
                {
                    key: [
                        DecompositionSummary(max(1, sample_size // 64), seed, tolerance)
                        for _ in LABELS[key]
                    ]
                    for key in SECTIONS
                }
                if recovered
                else {}
            )
            legacy = LegacyBase(source, sr, source_dem_vertical_scale) if test_legacy_base else None
            legacy_summaries = (
                {key: DecompositionSummary(sample_size, seed, tolerance) for key in summaries}
                if legacy
                else {}
            )
            differences = (
                {key: StreamingStatistics(sample_size=sample_size, seed=seed) for key in summaries}
                if legacy
                else {}
            )
            variant_coverage = (
                {
                    key: {
                        "included_only_by_variant_mask": 0,
                        "excluded_by_variant_mask": 0,
                        "matched_count": 0,
                    }
                    for key in summaries
                }
                if legacy
                else {}
            )
            common_cq = blocks = 0
            total_blocks = math.ceil(sr.width / block_size) * math.ceil(sr.height / block_size)
            for window in windows(sr.width, sr.height, block_size):
                c, cv = _read(sr, window)
                q, qv = _read(baseline, window)
                b, bv = base.read(window)
                common = cv & qv
                common_cq += int(common.sum())
                valid = common & bv
                masks = {
                    "global": valid,
                    "interior_border_2": valid & interior_mask(window, sr.width, sr.height, 2),
                }
                t, i, r = (np.zeros(c.shape) for _ in range(3))
                with np.errstate(over="raise", invalid="raise"):
                    t[valid], i[valid], r[valid] = (
                        c[valid] - q[valid],
                        b[valid] - q[valid],
                        c[valid] - b[valid],
                    )
                for domain, mask in masks.items():
                    summaries[domain].update(t[mask], i[mask], r[mask])
                    guarantees[domain].update(t[mask], i[mask], r[mask])
                rows = np.arange(int(window.height))[:, None] + int(window.row_off)
                for row, stats in last_rows.items():
                    stats.update(np.abs(r[valid & (rows == row)]))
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
                                tolerance,
                            )
                            if valid[rr, cc]
                            else {"row": row, "col": col, "status": "invalid"}
                        )
                if exact_terrain:
                    thresholds = prior["terrain_classification_thresholds"]
                    attributes = exact_terrain.read(window)
                    terrain_classes = classify_terrain(
                        attributes,
                        tuple(thresholds["curvature"]["threshold_values"]),
                        tuple(thresholds["roughness"]["threshold_values"]),
                        0.1,
                    )
                    if exact_ocean:
                        ocean_mask = masks["interior_border_2"] & (attributes["elevation"] == 0)
                        exact_ocean.update(t[ocean_mask], i[ocean_mask], r[ocean_mask])
                    for key, groups in exact_classes.items():
                        for code, group in enumerate(groups):
                            mask = masks["interior_border_2"] & (terrain_classes[key] == code)
                            group.update(t[mask], i[mask], r[mask])
                if legacy:
                    alternate, av = legacy.read(window)
                    variant_valid = common & av
                    for domain, ref_mask in masks.items():
                        inside = interior_mask(
                            window, sr.width, sr.height, 2 if domain == "interior_border_2" else 0
                        )
                        variant_mask = variant_valid & inside
                        matched = ref_mask & variant_mask
                        variant_coverage[domain]["matched_count"] += int(matched.sum())
                        variant_coverage[domain]["excluded_by_variant_mask"] += int(
                            (ref_mask & ~variant_mask).sum()
                        )
                        variant_coverage[domain]["included_only_by_variant_mask"] += int(
                            (variant_mask & ~ref_mask).sum()
                        )
                        differences[domain].update(alternate[matched] - b[matched])
                        legacy_summaries[domain].update(
                            c[variant_mask] - q[variant_mask],
                            alternate[variant_mask] - q[variant_mask],
                            c[variant_mask] - alternate[variant_mask],
                        )
                blocks += 1
                if progress:
                    progress(blocks, total_blocks)
            computed = {key: group.report() for key, group in summaries.items()}
            if not computed["global"]["count"]:
                raise ValueError("No valid C/Q/B pixels")
            # Aggregated I04 terrain results are reused only after byte/sidecar/parameter checks
            # AND a fresh full population verification of the reconstructed B metrics.
            comparison = {}
            for domain, old_key in (
                ("global", "global_decomposition"),
                ("interior_border_2", "interior_border_2"),
            ):
                old, new = prior[old_key], computed[domain]
                comparison[domain] = {
                    f"delta_MAE_{key}": new[f"mean_abs_{key}"] - old[f"mean_abs_{key}"]
                    if old["count"] and new["count"]
                    else None
                    for key in COMPONENTS
                }
                comparison[domain].update(
                    {
                        f"delta_RMSE_{key}": new[f"rmse_{key}"] - old[f"rmse_{key}"]
                        if old["count"] and new["count"]
                        else None
                        for key in COMPONENTS
                    }
                )
                comparison[domain].update(prior_count=old["count"], current_count=new["count"])
                if not recovered and (
                    new["count"] != old["count"]
                    or any(
                        not math.isclose(
                            new[f"mean_abs_{key}"],
                            old[f"mean_abs_{key}"],
                            abs_tol=1e-12,
                            rel_tol=1e-12,
                        )
                        for key in COMPONENTS
                        if old["count"]
                    )
                ):
                    raise ValueError(
                        "Reconstructed B population/moments differ from verified I04; "
                        "class moments cannot be reused"
                    )
            terrain_reference = dict(prior)
            if recovered:
                for key, section in SECTIONS.items():
                    terrain_reference[section] = {
                        "classes": [
                            {"class": label, **group.report()}
                            for label, group in zip(LABELS[key], exact_classes[key], strict=True)
                        ]
                    }
            terrain = terrain_envelopes(terrain_reference, epsilons)
            point_reports = []
            for point in points.values():
                record = dict(point)
                if point["status"] == "executed":
                    record["minimum_abs_base_error_to_make_R_zero"] = abs(point["R"])
                    record["signed_base_error_to_make_R_zero"] = point["R"]
                    record["minimum_corrections"] = {
                        str(limit): float(minimum_base_correction(np.array([point["R"]]), limit)[0])
                        for limit in (50, 10, 1)
                    }
                point_reports.append(record)
            variants = []
            if legacy:
                variants.append(
                    {
                        **LEGACY_EVIDENCE,
                        "parameters": {
                            **LEGACY_EVIDENCE["parameters"],
                            "source_vertical_scale": source_dem_vertical_scale,
                            "target_grid": _grid(sr),
                            "block_size": block_size,
                        },
                        "coverage": variant_coverage,
                        "difference_from_reference_B": {
                            key: difference_report(stats) for key, stats in differences.items()
                        },
                        "decomposition": {
                            key: summary.report() for key, summary in legacy_summaries.items()
                        },
                    }
                )
            ocean_prior = prior["source_zero_decomposition"]["source_dem_zero_interior"]
            if exact_ocean:
                ocean_prior = exact_ocean.report()
                ocean_prior["pct_R_exact_zero"] = ocean_prior["effective_residual"][
                    "pct_exact_zero"
                ]
            report = {
                "schema_version": "sr-base-provenance-and-sensitivity.v1",
                "definition": {
                    "B_star": "B+e",
                    "I_star": "I+e",
                    "R_star": "R-e",
                    "T": "C-Q invariant",
                    "uncertainty": (
                        "bounded base uncertainty: |e|<=epsilon; deterministic, "
                        "not a probability distribution"
                    ),
                },
                "inputs": identities,
                "reference_diagnosis": {
                    "identity": file_identity(reference_diagnosis_path),
                    "validation": (
                        "input TIFF+sidecar hashes, paths, scale, helper, windows, seed "
                        "and tolerance; fresh full-domain B moment check"
                    ),
                },
                "historical_base_provenance": {
                    "status": reference_provenance["status"],
                    "justification": audit["reason"],
                    "selected_base": reference_provenance,
                    "forensic_search": audit,
                },
                "parameters": {
                    "block_size": block_size,
                    "sample_size": sample_size,
                    "seed": seed,
                    "epsilons_m": list(epsilons),
                    "tolerance_m": tolerance,
                    "source_dem_vertical_scale": source_dem_vertical_scale,
                    "test_legacy_base": test_legacy_base,
                },
                "coverage": {
                    "common_C_Q_count": common_cq,
                    "eligible_C_Q_B_count": computed["global"]["count"],
                    "excluded_by_base": common_cq - computed["global"]["count"],
                },
                "reference_decomposition": computed,
                "comparison_with_I04": comparison,
                "mae_sensitivity": {
                    key: bounds_for_summary(summary, epsilons) for key, summary in computed.items()
                },
                "pixel_robustness": {key: counts.report() for key, counts in guarantees.items()},
                "inequalities": {
                    "residual": "|R|-|I|>2*epsilon+tolerance",
                    "interpolation": "|I|-|R|>2*epsilon+tolerance",
                    "away": "|T|>|I|+epsilon+tolerance",
                    "toward": "|T|<max(|I|-epsilon,0)-tolerance",
                    "not_guaranteed": "class could change; no claim that it changed",
                },
                "terrain_sensitivity": terrain,
                "terrain_method": {
                    "origin": "verified I04 class moments"
                    if not recovered
                    else "same SourceTerrain/classify_terrain, original source",
                    "thresholds": prior["terrain_classification_thresholds"],
                    "domain": "interior border=2; same per-attribute support as I04",
                },
                "ocean_analysis": {
                    "proxy": "source_dem == 0",
                    "scope": (
                        "user-established proxy of water/ocean for this specific Fathom mosaic only"
                    ),
                    "reference": bounds_for_summary(ocean_prior, epsilons),
                    "pct_R_exact_zero_reference": ocean_prior["pct_R_exact_zero"],
                    "exact_zero_robustness": (
                        "For any epsilon>0, exact R=0 is not guaranteed "
                        "by a continuous envelope alone"
                    ),
                    "continuous_uncertainty": (
                        "metric bounds conditional on unchanged validity/support"
                    ),
                    "structural_uncertainty": STRUCTURAL_LIMITATION,
                    "reference_origin": "fresh historical artifact B analysis"
                    if recovered
                    else "verified I04 approximate B",
                },
                "known_extremes": point_reports,
                "last_rows_correction_requirements": {
                    str(row): [correction_distribution(stats, limit) for limit in (50, 20, 10, 5)]
                    for row, stats in last_rows.items()
                },
                "empirical_variants": variants,
                "structural_uncertainty": {
                    "limitation": STRUCTURAL_LIMITATION,
                    "current_production_grid_matches_sr": reconstruction.provenance[
                        "target_matches_current_full_production_grid"
                    ],
                    "historical_raster_count": len(audit["raster_records"]),
                    "eligible_mask_exclusions": common_cq - computed["global"]["count"],
                    "specific_historical_mask_or_extent_error_proved": False,
                },
                "processing": {
                    "blocks": blocks,
                    "max_target_window_pixels": block_size**2,
                    "full_rasters_materialized": False,
                    "no_new_TIFFs": True,
                },
                "software": {
                    "numpy": np.__version__,
                    "rasterio": rasterio.__version__,
                    "gdal": rasterio.__gdal_version__,
                },
                "limitations": [
                    STRUCTURAL_LIMITATION,
                    "No Gaussian/probabilistic assumption; epsilon values are conditional "
                    "hypothetical bounds, not estimated historical error magnitudes.",
                    "R remains an effective residual relative to the selected base, "
                    "not an isolated raw DeepDEM contribution.",
                    "Historical code candidate does not reproduce unknown original target grid, "
                    "chunks, feathering, repair or later reprojection.",
                    "Priority-sample quantiles are estimated only when count exceeds capacity; "
                    "maxima/counts/moments use every eligible pixel.",
                    "For strict |R*|<limit, required correction values are infima; "
                    "at/above threshold a strictly larger error is required.",
                    "Bounded block/sample arrays exclude GDAL cache and strip decoding; "
                    "files must remain unchanged during the run.",
                ],
                "generated_products": list(names),
            }
            report["questions"] = sensitivity_answers(report)
        write_sensitivity_reports(report, folder)
        for name in names:
            (output_dir / name).hardlink_to(folder / name)
    return report


def difference_report(stats: StreamingStatistics) -> dict[str, Any]:
    if not stats.count:
        return {
            "count": 0,
            "MAE": None,
            "RMSE": None,
            "abs_P95": None,
            "abs_P99": None,
            "max_abs": None,
        }
    data = stats.report()
    return {
        "count": stats.count,
        "MAE": data["mae_surface_difference"],
        "RMSE": data["rmse_surface_difference"],
        "abs_P95": float(np.percentile(np.abs(stats.sample), 95)),
        "abs_P99": float(np.percentile(np.abs(stats.sample), 99)),
        "max_abs": max(abs(stats.minimum), abs(stats.maximum)),
        "distribution": data["distribution"],
    }


def sensitivity_answers(report: dict[str, Any]) -> dict[str, str]:
    provenance = report["historical_base_provenance"]
    mae = report["mae_sensitivity"]["interior_border_2"]
    terrain = report["terrain_sensitivity"]

    def ordered(section: str) -> str:
        item = terrain[section]
        critical = [pair["epsilon_critical_ordering"] for pair in item["class_contrasts"]]
        guaranteed = [
            row["epsilon_m"] for row in item["all_adjacent_ordering"] if row["guaranteed"]
        ]
        return (
            f"Full adjacent ordering guaranteed for tested epsilon={guaranteed}; "
            f"strict critical thresholds={critical}."
        )

    valley = terrain["valley_like_sensitivity"]["class_contrasts"][0]
    extreme = report["known_extremes"][0]
    row_corrections = {
        row: {
            "limit_m": items[0]["residual_limit_m"],
            "correction_P50_m": items[0]["P50"],
            "correction_P95_m": items[0]["P95"],
            "correction_max_m": items[0]["max"],
        }
        for row, items in report["last_rows_correction_requirements"].items()
    }
    variant_effects = []
    reference_inner = report["reference_decomposition"]["interior_border_2"]
    for variant in report["empirical_variants"]:
        inner = variant["decomposition"]["interior_border_2"]
        effect = {
            "name": variant["name"],
            "base_difference": variant["difference_from_reference_B"]["interior_border_2"],
            "MAE_R": inner["mean_abs_R"],
            "MAE_I": inner["mean_abs_I"],
            "delta_MAE_R": inner["mean_abs_R"] - reference_inner["mean_abs_R"]
            if inner["count"] and reference_inner["count"]
            else None,
            "delta_MAE_I": inner["mean_abs_I"] - reference_inner["mean_abs_I"]
            if inner["count"] and reference_inner["count"]
            else None,
            "pct_residual_dominant": inner["pct_residual_dominant"],
            "MAE_R_greater_than_I": inner["mean_abs_R"] > inner["mean_abs_I"]
            if inner["count"]
            else None,
            "mask_coverage": variant["coverage"]["interior_border_2"],
        }
        variant_effects.append(effect)
    return {
        "1": "Yes, a verified historical base artifact was found"
        if provenance["status"] == "exact_historical_artifact"
        else "No exact historical B found within audited roots.",
        "2": provenance["status"],
        "3": provenance["justification"]
        + "; producing grid/chunks/masks/feather/repair and mosaic transformation "
        "history remain unverified."
        if provenance["status"] == "approximate"
        else "Not applicable to approximate B: the selected artifact passed the historical gate.",
        "4": f"MAE_R>MAE_I guaranteed for epsilon<{mae['epsilon_critical_mae']} m (strict).",
        "5": str(
            {
                row["epsilon_m"]: row["dominance"]["guaranteed_residual_dominant"]["percent"]
                for row in report["pixel_robustness"]["interior_border_2"]
            }
        ),
        "6": ordered("slope_sensitivity"),
        "7": ordered("roughness_sensitivity"),
        "8": (
            f"Valley R ordering strictly guaranteed for "
            f"epsilon<{valley['epsilon_critical_ordering']} m; no accuracy claim."
        )
        if valley["epsilon_critical_ordering"] is not None
        and valley["lower_class"] == "valley_like_context"
        else "A smaller valley R is not guaranteed: class ordering/support is insufficient.",
        "9": str(
            {
                key: extreme.get(key)
                for key in (
                    "minimum_abs_base_error_to_make_R_zero",
                    "signed_base_error_to_make_R_zero",
                    "minimum_corrections",
                )
            }
        ),
        "10": f"Required corrections to reach the first tabulated limit: {row_corrections}. "
        "Small metric errors cannot explain residuals requiring corrections larger than "
        "the assumed bound; structural fill/footprint changes are outside small envelopes.",
        "11": "Current production grid matches observed SR="
        f"{report['structural_uncertainty']['current_production_grid_matches_sr']}; "
        "a specific historical mask/extent/fill error has not been proved. "
        + STRUCTURAL_LIMITATION,
        "12": f"Measured candidate effects in the interior: {variant_effects}. "
        "These values assess the aggregate R>I and pixel dominance conclusions; "
        "candidate terrain class associations were not separately recomputed. "
        "Candidate identity does not establish historical execution."
        if variant_effects
        else "No variant tested; no arbitrary reconstruction variant was invented.",
    }


def markdown_table(columns: tuple[str, ...], rows: list[list[Any]]) -> list[str]:
    def display(value: Any) -> str:
        return f"{value:.9g}" if isinstance(value, float) else str(value)

    return [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
        *["| " + " | ".join(display(v) for v in row) + " |" for row in rows],
        "",
    ]


def write_sensitivity_reports(report: dict[str, Any], folder: Path) -> None:
    provenance = report["historical_base_provenance"]
    audit = provenance["forensic_search"]
    lines = [
        "# S01-I05 — Proveniência e sensibilidade da base B",
        "",
        f"Provenance status: **{provenance['status']}**.",
        provenance["justification"],
        "",
        "B*=B+e; I*=I+e; R*=R-e; T=C-Q invariável.",
        "Bounded base uncertainty |e|<=epsilon; limites determinísticos, "
        "não distribuição probabilística.",
        "",
        "## Busca forense",
        "",
        f"Rasters examinados: {len(audit['raster_records'])}; "
        f"JSON/text metadata: {len(audit['metadata_records'])}; "
        f"erros/skips: {len(audit['skipped_or_errors'])}.",
        "Configuração semelhante, bounds ou relatórios diagnósticos derivados "
        "não provam identidade da execução.",
        "",
        "## Limites MAE e robustez por pixel",
        "",
        "MAE lower=max(MAE-epsilon,0); upper=MAE+epsilon. R>I somente quando lower_R>upper_I.",
        *[f"- {k}: {v}" for k, v in report["inequalities"].items()],
        "",
    ]
    for domain, rows in report["pixel_robustness"].items():
        bounds = report["mae_sensitivity"][domain]
        lines += [
            f"### {domain}",
            "",
            f"epsilon crítico MAE (estrito): {bounds['epsilon_critical_mae']} m.",
            "",
        ]
        lines += markdown_table(
            (
                "epsilon m",
                "MAE R lower",
                "R upper",
                "I lower",
                "I upper",
                "R>I garantido",
                "% R dom garantido",
                "% I dom garantido",
                "% não garantido",
                "% away garantido",
                "% toward garantido",
                "% direção não garantida",
            ),
            [
                [
                    row["epsilon_m"],
                    *(
                        bound[k]
                        for k in (
                            "lower_MAE_R",
                            "upper_MAE_R",
                            "lower_MAE_I",
                            "upper_MAE_I",
                            "R_MAE_guaranteed_greater_than_I",
                        )
                    ),
                    row["dominance"]["guaranteed_residual_dominant"]["percent"],
                    row["dominance"]["guaranteed_interpolation_dominant"]["percent"],
                    row["dominance"]["not_guaranteed"]["percent"],
                    row["baseline_direction"]["guaranteed_away_from_baseline"]["percent"],
                    row["baseline_direction"]["guaranteed_toward_baseline"]["percent"],
                    row["baseline_direction"]["not_guaranteed"]["percent"],
                ]
                for row, bound in zip(rows, bounds["envelopes"], strict=True)
            ],
        )
    lines += [
        "## Terreno",
        "",
        "Classes e suporte da S01-I03c/I04; sem forçar ordenação de categorias próximas.",
        "",
    ]
    for section, item in report["terrain_sensitivity"].items():
        lines += [f"### {section}", ""]
        lines += markdown_table(
            ("Classe", "Count", "MAE R", "MAE I", "epsilon crítico R>I"),
            [
                [c["class"], c["count"], c["MAE_R"], c["MAE_I"], c["epsilon_critical_mae"]]
                for c in item["classes"]
            ],
        )
        for c in item["classes"]:
            lines += [f"Classe {c['class']}: intervalos em metros.", ""]
            lines += markdown_table(
                ("epsilon", "R lower", "R upper", "I lower", "I upper", "R>I garantido"),
                [
                    [
                        e[k]
                        for k in (
                            "epsilon_m",
                            "lower_MAE_R",
                            "upper_MAE_R",
                            "lower_MAE_I",
                            "upper_MAE_I",
                            "R_MAE_guaranteed_greater_than_I",
                        )
                    ]
                    for e in c["envelopes"]
                ],
            )
        lines += markdown_table(
            (
                "Classe menor R",
                "Classe maior R",
                "epsilon crítico ordenação",
                "epsilons testados garantidos",
            ),
            [
                [
                    p["lower_class"],
                    p["higher_class"],
                    p["epsilon_critical_ordering"],
                    [e["epsilon_m"] for e in p["envelopes"] if e["ordering_guaranteed"]],
                ]
                for p in item["class_contrasts"]
            ],
        )
    lines += [
        "## Oceanos",
        "",
        report["ocean_analysis"]["scope"],
        "",
        report["ocean_analysis"]["exact_zero_robustness"],
        "",
        STRUCTURAL_LIMITATION,
        "",
    ]
    ocean = report["ocean_analysis"]["reference"]
    lines += markdown_table(
        ("epsilon", "MAE R lower", "MAE R upper"),
        [[e["epsilon_m"], e["lower_MAE_R"], e["upper_MAE_R"]] for e in ocean["envelopes"]],
    )
    lines += ["## Extremos e últimas linhas", ""]
    lines += markdown_table(
        ("Linha/coluna", "R m", "Erro abs para R=0", "Para abs R<=50", "<=10", "<=1"),
        [
            [
                f"{p['row']}/{p['col']}",
                p.get("R"),
                p.get("minimum_abs_base_error_to_make_R_zero"),
                *(p.get("minimum_corrections", {}).get(str(limit)) for limit in (50, 10, 1)),
            ]
            for p in report["known_extremes"]
        ],
    )
    lines += markdown_table(
        ("Linha", "Limiar R", "Count", "Correção P50", "P95", "P99", "Max"),
        [
            [row, *(e[k] for k in ("residual_limit_m", "count", "P50", "P95", "P99", "max"))]
            for row, items in report["last_rows_correction_requirements"].items()
            for e in items
        ],
    )
    lines += [
        "Valores são mínimos para <=limiar; para estritamente abaixo representam ínfimos. "
        "Quantis amostrados somente se count>capacidade.",
        "",
        "## Variantes empíricas",
        "",
    ]
    for variant in report["empirical_variants"]:
        lines += [
            variant["name"],
            "",
            variant["why_plausible"],
            "",
            variant["historical_execution_status"],
            "",
        ]
        lines += markdown_table(
            (
                "Domínio",
                "MAE Bv-B",
                "RMSE",
                "P95 abs",
                "P99 abs",
                "Max abs",
                "MAE Rv",
                "MAE Iv",
                "RMSE Rv",
                "% Rv dominante",
            ),
            [
                [
                    domain,
                    *(diff[k] for k in ("MAE", "RMSE", "abs_P95", "abs_P99", "max_abs")),
                    *(
                        variant["decomposition"][domain][k]
                        for k in ("mean_abs_R", "mean_abs_I", "rmse_R", "pct_residual_dominant")
                    ),
                ]
                for domain, diff in variant["difference_from_reference_B"].items()
            ],
        )
    lines += [
        "## Perguntas obrigatórias",
        "",
        *[f"{k}. {v}" for k, v in report["questions"].items()],
        "",
        "## Limitações",
        "",
        *[f"- {v}" for v in report["limitations"]],
        "",
        "JSON contém inventário, hashes, contagens por epsilon, variantes, "
        "políticas e todas as precisões completas.",
        "",
    ]
    with (folder / "base_provenance_and_sensitivity.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
    with (folder / "base_provenance_and_sensitivity.md").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines))
