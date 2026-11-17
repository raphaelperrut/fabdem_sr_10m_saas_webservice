"""Pragmatic Bogotá G03 qualification; immutable groups and no training."""

from __future__ import annotations

import argparse
import calendar
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import qualify_sr_m3_g03_south_america_source_route as r20

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03")
HEAD = "be11b96f9f4ec0fbf24dd7a7b13a2f36eb04867d"
R20_SHA = "8468ed9f774745a2d6352bd997e7097bbcc3d1c83492e36fafb3d28ec7a778a1"
SOURCE = "BOGOTA_MDT_2025_IDECA"
RESULT_KEY = "M3_G03_PRAGMATIC_RESULT_SHA256"
ALLOWED = {
    "docs/V1_1_S02_M3_G03_PRAGMATIC_TARGET_QUALIFICATION.md",
    "scripts/build_sr_m3_g03_pragmatic.py",
    "tests/unit/test_sr_m3_g03_pragmatic.py",
}
read, encode, receipt, require, save = r20.read, r20.encode, r20.receipt, r20.require, r20.save
CHANNELS = ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "B10 validity mask"]
ARTIFACTS = (
    "g03_r20_authentication.json",
    "g03_source_evidence.json",
    "g03_block_contract.json",
    "g03_vertical_decision.json",
    "g03_sentinel_selection.json",
    "g03_build_manifest.json",
    "g03_empirical_validation.json",
)
HARD_ISSUES = {
    "TARGET_NOT_BARE_EARTH",
    "INSUFFICIENT_TARGET_AREA_OR_RESOLUTION",
    "SCIENTIFIC_RASTER_INACCESSIBLE",
    "LICENSE_EXPLICITLY_INCOMPATIBLE",
    "VERTICAL_UNINTERPRETABLE",
    "VERTICAL_TRANSFORM_INFEASIBLE",
    "INSUFFICIENT_TARGET_SUPPORT",
    "INSUFFICIENT_FABDEM_SUPPORT",
    "INSUFFICIENT_SENTINEL_SUPPORT",
    "HARD_FAIL_VERTICAL_MISMATCH",
    "CORRUPT_OR_TECHNICAL_ERROR",
}
SOFT_ISSUES = {
    "APPROXIMATE_ACQUISITION_DATE",
    "INCOMPLETE_VERTICAL_REALIZATION",
    "INCOMPLETE_PRODUCTION_CHAIN",
    "PUBLIC_LICENSE_CONTRACT_NOT_RECONSTRUCTED",
    "OLD_SENTINEL_TEMPORAL_GATE_WAIVED",
    "INCOMPLETE_METADATA",
    "SENTINEL_CLOUD_ABOVE_30",
    "SLIGHT_SENTINEL_SUPPORT_SHORTFALL",
}


def classify_issue(code, detail):
    require(code in HARD_ISSUES | SOFT_ISSUES, "UNRECOGNIZED_ISSUE_CODE")
    require(bool(detail), "ISSUE_EVIDENCE_REQUIRED")
    return {
        "code": code,
        "classification": "HARD_FAIL" if code in HARD_ISSUES else "SOFT_UNCERTAINTY",
        "detail": detail,
    }


def calendar_year(value, offset):
    """Calendar-year bounds preserve month/day and clamp leap day explicitly."""
    year = value.year + offset
    return value.replace(year=year, day=min(value.day, calendar.monthrange(year, value.month)[1]))


def target_reference(interval=None, year=None):
    if interval:
        start, end = map(r20.instant, interval)
        require(start <= end, "INVALID_TARGET_DATE_INTERVAL")
        return start + (end - start) / 2
    require(year is not None, "TARGET_DATE_OR_YEAR_REQUIRED")
    start, end = datetime(year, 1, 1, tzinfo=UTC), datetime(year + 1, 1, 1, tzinfo=UTC)
    return start + (end - start) / 2


def select_sentinel(items, footprint, reference):
    """Choose metadata before pixels; cloud fallback is explicit, never silent."""
    from shapely.geometry import shape

    lower, upper = calendar_year(reference, -3), calendar_year(reference, 3)
    eligible = []
    for item in items:
        props = item["properties"]
        timestamp = r20.instant(props["datetime"])
        cloud = props.get("eo:cloud_cover")
        if (
            item.get("collection") == "sentinel-2-l2a"
            and lower <= timestamp <= upper
            and all(k in item.get("assets", {}) for k in ("red", "green", "blue", "nir"))
            and isinstance(cloud, (int, float))
            and math.isfinite(cloud)
            and 0 <= cloud <= 100
            and shape(item["geometry"]).covers(footprint)
        ):
            eligible.append((abs((timestamp - reference).total_seconds()), cloud, item["id"], item))
    clear = [row for row in eligible if row[1] <= 30]
    chosen = (
        min(clear, key=lambda row: row[:3])
        if clear
        else (min(eligible, key=lambda row: (row[1], row[0], row[2])) if eligible else None)
    )
    return {
        "selected_item": chosen[3] if chosen else None,
        "window": [lower.isoformat(), upper.isoformat()],
        "reference": reference.isoformat(),
        "DELTA_DAYS": chosen[0] / 86400 if chosen else None,
        "CLOUD_COVER": chosen[1] if chosen else None,
        "cloud_fallback": bool(chosen and not clear),
        "pixel_validity_confirmation_required": bool(chosen),
        "eligible_count": len(eligible),
        "pixel_reads_during_selection": 0,
    }


def choose_block(domain, crs, *, availability=None, side=6400, spacing=100):
    """Geometry only. Rank boundary clearance then ascending northing/easting."""
    from shapely.geometry import box, mapping

    require(domain.is_valid and not domain.is_empty, "INVALID_TARGET_DOMAIN")
    usable = domain.intersection(availability) if availability is not None else domain
    xmin, ymin, xmax, ymax = usable.bounds
    candidates = []
    for y in range(
        math.ceil(ymin / spacing) * spacing,
        math.floor((ymax - side) / spacing) * spacing + 1,
        spacing,
    ):
        for x in range(
            math.ceil(xmin / spacing) * spacing,
            math.floor((xmax - side) / spacing) * spacing + 1,
            spacing,
        ):
            block = box(x, y, x + side, y + side)
            if usable.covers(block):
                candidates.append((-block.distance(usable.boundary), y, x))
    require(candidates, "NO_CONTINUOUS_6P4KM_BLOCK")
    negative_clearance, y, x = min(candidates)
    return {
        "status": "FROZEN",
        "BLOCK_ID": f"M3_G03_BOGOTA_MDT2025_E{x}_N{y}",
        "crs": crs,
        "bounds": [x, y, x + side, y + side],
        "shape": [640, 640],
        "resolution_m": 10,
        "side_m": side,
        "affine": [10, 0, x, 0, -10, y + side],
        "geometry": mapping(box(x, y, x + side, y + side)),
        "boundary_clearance_m": -negative_clearance,
        "search_spacing_m": spacing,
        "ranking": ["maximum_boundary_clearance", "northing_ascending", "easting_ascending"],
        "selection_inputs": ["target_domain_geometry", "data_availability_geometry", "coordinates"],
        "elevation_or_model_metrics_used": False,
    }


def aggregate_aligned_1m(elevation, valid):
    """100 equal-area 1m cells per T10 cell, at least 95 observed cells."""
    import numpy as np

    require(elevation.shape == valid.shape and elevation.ndim == 2, "TARGET_SHAPE_MISMATCH")
    rows, cols = elevation.shape
    require(rows % 10 == 0 and cols % 10 == 0, "SOURCE_GRID_NOT_10X_ALIGNED")
    valid = valid & np.isfinite(elevation)
    counts = valid.reshape(rows // 10, 10, cols // 10, 10).sum(axis=(1, 3))
    sums = (
        np.where(valid, elevation, 0)
        .astype(np.float64)
        .reshape(rows // 10, 10, cols // 10, 10)
        .sum(axis=(1, 3))
    )
    target = np.divide(sums, counts, out=np.full(counts.shape, np.nan), where=counts >= 95)
    return target, counts / 100.0


def coverage_gate(target_valid, base_valid=None, spectral_valid=None):
    """Fractions use the entire frozen block, never an already reduced valid subset."""
    result = {"TARGET_VALID_FRACTION": float(target_valid.mean())}
    result["target_pass"] = result["TARGET_VALID_FRACTION"] >= 0.95
    for name, mask in (("FABDEM", base_valid), ("SENTINEL", spectral_valid)):
        result[name + "_VALID_FRACTION"] = float(mask.mean()) if mask is not None else None
    return result


def freeze_vertical(path, method):
    """Pin one documented method before any residual/FABDEM comparison."""
    require(
        method.get("classification") in ("PASS", "SOFT_UNCERTAINTY"), "VERTICAL_METHOD_UNUSABLE"
    )
    require(
        method.get("interpretation") and method.get("method") and method.get("evidence"),
        "MINIMAL_VERTICAL_INTERPRETATION_REQUIRED",
    )
    require(
        not any(
            method.get(k)
            for k in (
                "fabdem_fitting",
                "empirical_offset",
                "mean_median_correction",
                "plane_fit",
                "best_match_datum",
                "alternate_methods_selected_by_residual",
            )
        ),
        "FABDEM_BASED_VERTICAL_FITTING_FORBIDDEN",
    )
    save(
        path,
        {
            **method,
            "frozen_before_FABDEM_comparison": True,
            "alternative_transforms_tested": 0,
            "comparison_may_change_method": False,
        },
    )
    return receipt(path)


def assemble(target, base, base_valid, spectral):
    """Frozen M3 7-channel order, physical metre residual and B10-only channel 7."""
    import numpy as np

    require(target.shape == base.shape == base_valid.shape == spectral.shape[1:], "GRID_MISMATCH")
    require(spectral.shape[0] == 4, "FOUR_SPECTRAL_BANDS_REQUIRED")
    red, green, blue, nir = spectral
    ndvi = (nir - red) / (nir + red + 1e-6)
    stack = np.stack([base, red, green, blue, nir, ndvi, base_valid.astype(float)])
    truth_valid = np.isfinite(target) & base_valid & np.isfinite(spectral).all(axis=0)
    residual = np.where(truth_valid, target - base, np.nan)
    return stack, truth_valid, residual


def empirical_validation(target, base, base_valid, spectral, vertical_path, vertical_receipt):
    """Post-freeze diagnostic only; never choose or fit a transform from differences."""
    import numpy as np
    from scipy.ndimage import label

    require(receipt(vertical_path) == vertical_receipt, "VERTICAL_MUST_BE_FROZEN_BEFORE_COMPARISON")
    require(read(vertical_path)["frozen_before_FABDEM_comparison"], "VERTICAL_NOT_FROZEN")
    stack, truth, residual = assemble(target, base, base_valid, spectral)
    values = residual[truth]
    require(values.size > 0, "NO_JOINT_VALID_CELLS")

    def statistics(array):
        finite = array[np.isfinite(array)]
        return (
            {
                "min": float(finite.min()),
                "max": float(finite.max()),
                "mean": float(finite.mean()),
                "std": float(finite.std()),
            }
            if finite.size
            else None
        )

    def spatial(array):
        dx, dy = np.diff(array, axis=1) / 10, np.diff(array, axis=0) / 10
        differences = np.concatenate([dx[np.isfinite(dx)], dy[np.isfinite(dy)]])
        invalid = ~np.isfinite(array)
        components, count = label(invalid)
        sizes = np.bincount(components.ravel())[1:]
        return {
            "gradient_m_per_m": statistics(differences),
            "absolute_adjacent_jump_p99_m": float(np.quantile(np.abs(differences), 0.99) * 10)
            if differences.size
            else None,
            "nodata_components": int(count),
            "largest_nodata_component_cells": int(sizes.max()) if sizes.size else 0,
            "row_median": np.nanmedian(array, axis=1).tolist(),
            "column_median": np.nanmedian(array, axis=0).tolist(),
        }

    quantiles = dict(
        zip(
            ("p01", "p05", "p50", "p95", "p99"),
            map(float, np.quantile(values, [0.01, 0.05, 0.50, 0.95, 0.99])),
            strict=True,
        )
    )
    result = {
        **coverage_gate(np.isfinite(target), base_valid, np.isfinite(spectral).all(axis=0)),
        "T10": statistics(target),
        "B10": statistics(np.where(base_valid, base, np.nan)),
        "R_target": {
            "mean": float(values.mean()),
            "median": float(np.median(values)),
            "MAE": float(np.abs(values).mean()),
            "RMSE": float(np.sqrt((values**2).mean())),
            **quantiles,
        },
        "target_spatial": spatial(target),
        "residual_spatial": spatial(residual),
        "tensor_shape": list(stack.shape),
        "channels": CHANNELS,
        "vertical_contract": vertical_receipt,
        "vertical_fitting_performed": False,
        "diagnostics_only": True,
        "model_forwards": 0,
    }
    # A near-constant offset >=30m is a physical diagnostic failure, not a correction.
    result["gross_constant_vertical_mismatch"] = bool(
        abs(np.median(values)) >= 30 and np.quantile(values, 0.95) - np.quantile(values, 0.05) <= 10
    )
    return result


def baseline():
    require(r20.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    require(r20.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    changes = r20.git("status", "--porcelain", "--untracked-files=all")
    require(all(line[3:] in ALLOWED for line in changes.splitlines()), "UNRELATED_WORKTREE_CHANGE")


def inherited_closure():
    path = r20.OUT / "result_manifest.json"
    require(receipt(path)["sha256"] == R20_SHA, "R20_RESULT_DRIFT")
    manifest = read(path)
    require(
        read(r20.OUT / "decision.json") == {**manifest["decision"], r20.RESULT_KEY: R20_SHA},
        "R20_DECISION_DRIFT",
    )
    closure = dict(manifest["inputs"])
    closure.update({(r20.OUT / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    for name in ("result_manifest.json", "decision.json"):
        closure[(r20.OUT / name).as_posix()] = receipt(r20.OUT / name)
    return closure


def authenticate():
    baseline()
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    closure = inherited_closure()
    path = OUT / "g03_r20_authentication.json"
    if path.exists():
        value = read(path)
        require(value["closure"] == closure and value["BASELINE_HEAD"] == HEAD, "AUTH_DRIFT")
        return value
    # R20 is a historical sealed result. Its baseline guard is replaced only in
    # memory by the new independently enforced HEAD/branch guard, never on disk.
    old_guard = r20.baseline
    try:
        r20.baseline = baseline
        decision = r20.verify()
    finally:
        r20.baseline = old_guard
    require(
        decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2 and not decision["SPLITS_ASSIGNED"],
        "INHERITED_GROUP_STATE_DRIFT",
    )
    value = {
        "BASELINE_HEAD": HEAD,
        "R20_RESULT_SHA256": R20_SHA,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "closure": closure,
        "historical_policy_preserved": True,
        "new_policy": (
            "Pragmatic qualification; Sentinel +/-3 calendar years; documentary gaps are soft."
        ),
    }
    save(path, value)
    return value


def research_guard():
    baseline()
    require((OUT / "g03_r20_authentication.json").exists(), "AUTHENTICATE_BEFORE_RESEARCH")
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")


def probe_access(url, label, *, method="GET"):
    """Save actual HTTP evidence or exact transport failure, without invented status codes."""
    from urllib.parse import urlparse

    import requests

    research_guard()
    host = urlparse(url).hostname or ""
    require(
        urlparse(url).scheme == "https"
        and any(
            host == d or host.endswith("." + d)
            for d in (
                "ideca.gov.co",
                "catastrobogota.gov.co",
                "bogota.gov.co",
                "element84.com",
            )
        ),
        "UNAUTHORIZED_SOURCE_HOST",
    )
    require(Path(label).name == label and label not in ("", ".", ".."), "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    record_path = path.with_name(path.name + ".receipt.json")
    require(not path.exists() and not record_path.exists(), "EVIDENCE_ALREADY_EXISTS")
    row = {
        "url": url,
        "method": method,
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "timeout_seconds": [10, 30],
        "anonymous": True,
        "status": None,
        "file": None,
        "error_type": None,
        "error": None,
    }
    try:
        with requests.request(
            method, url, stream=True, timeout=(10, 30), allow_redirects=True
        ) as response:
            row.update(
                {
                    "status": response.status_code,
                    "resolved_url": response.url,
                    "headers": dict(response.headers),
                }
            )
            body = bytearray()
            if method != "HEAD":
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    require(len(body) <= 16 * 1024 * 1024, "METADATA_SIZE_LIMIT")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            row["file"] = receipt(path)
    except requests.RequestException as error:
        row.update(
            {
                "error_type": type(error).__name__,
                "error": str(error),
                "network_failure_is_not_documentary_uncertainty": True,
            }
        )
    save(record_path, row)
    print("ACCESS", label, row["status"], row["error_type"], flush=True)
    return row


def capture_public_observation(label, url, observation):
    """A web-tool transcription is hashed as a transcription, never as original HTTP bytes."""
    research_guard()
    require(Path(label).name == label, "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    save(
        path,
        {
            "url": url,
            "representation": "PUBLIC_WEB_TOOL_OBSERVATION",
            "observation": observation,
            "original_document_sha256": None,
            "retrieved_utc": datetime.now(UTC).isoformat(),
        },
    )
    return path


def access_failure_evidence(out=OUT):
    """A real acquisition transport failure, not missing provenance, binds this run."""
    control = read(out / "evidence/network_control_earthsearch.json.receipt.json")
    require(
        control["status"] == 200 and control["error_type"] is None,
        "NETWORK_CONTROL_NOT_AUTHENTICATED",
    )
    names = [
        "ckan_package.json",
        "ckan_resource.json",
        "arcgis_directory.json",
        "ideca_product.html",
        "ckan_resource_download_attempt.bin",
    ]
    probes = [read(out / "evidence" / (n + ".receipt.json")) for n in names]
    require(
        all(
            p["status"] is None and p["error_type"] == "ConnectTimeout" and p["file"] is None
            for p in probes
        ),
        "ACTUAL_ACCESS_FAILURE_REQUIRED",
    )
    require(
        "944b3f75-1caa-4103-ae24-2a557ab26b6b/download" in probes[-1]["url"],
        "DATASET_DOWNLOAD_ATTEMPT_REQUIRED",
    )
    return {
        "classification": "HARD_FAIL",
        "code": "SCIENTIFIC_RASTER_INACCESSIBLE",
        "scope": "TECHNICAL_ACQUISITION_FAILURE_FROM_EXECUTION_HOST_IN_THIS_RUN",
        "network_control_http_status": 200,
        "failed_probe_count": len(probes),
        "failed_urls": [p["url"] for p in probes],
        "transport_errors": [p["error_type"] for p in probes],
        "physical_dataset_unsuitability_claimed": False,
        "not_a_documentary_rejection": True,
        "scientific_target_bytes_obtained": 0,
        "detail": (
            "Real GET connections to the official catalog APIs, GIS directory, product page and "
            "resource download entry time out while Earth Search responds HTTP 200. No scientific "
            "height raster is obtainable through the available source access routes in this run. "
            "This is an execution/access failure, not proof that the original dataset is "
            "unsuitable or unavailable to every user. "
            "The WMS-only listing alone is not a hard fail."
        ),
    }


def rejection_decision(source):
    hard = [i for i in source["issues"] if i["classification"] == "HARD_FAIL"]
    soft = [i for i in source["issues"] if i["classification"] == "SOFT_UNCERTAINTY"]
    require(
        hard and all(i["code"] in HARD_ISSUES for i in hard), "DOCUMENTARY_ONLY_REJECTION_FORBIDDEN"
    )
    return {
        "M3_G03_PRAGMATIC_STATUS": "REJECT_BOGOTA_TARGET",
        "BASELINE_HEAD": HEAD,
        "R20_RESULT_SHA256": R20_SHA,
        "SOURCE_ID": SOURCE,
        "G03_ID": None,
        "BLOCK_ID": None,
        "TARGET_DATE_OR_INTERVAL": source["TARGET_DATE_OR_INTERVAL"],
        "SENTINEL_ITEM_ID": None,
        "SENTINEL_DATETIME": None,
        "SENTINEL_DELTA_DAYS": None,
        "LICENSE_STATUS": source["license"]["status"],
        "VERTICAL_STATUS": "NOT_REACHED",
        "VERTICAL_METHOD": None,
        "TARGET_VALID_FRACTION": None,
        "FABDEM_VALID_FRACTION": None,
        "SENTINEL_VALID_FRACTION": None,
        **dict.fromkeys(
            (
                "RESIDUAL_MEAN_M",
                "RESIDUAL_MEDIAN_M",
                "RESIDUAL_MAE_M",
                "RESIDUAL_RMSE_M",
                "RESIDUAL_P01_M",
                "RESIDUAL_P99_M",
            ),
            None,
        ),
        "HARD_FAIL_COUNT": len(hard),
        "SOFT_UNCERTAINTY_COUNT": len(soft),
        "EARLIEST_HARD_FAIL": hard[0]["code"],
        "FAILURE_SCOPE": source["access_failure"]["scope"],
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "PRODUCTION_CHANGE": False,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G03_BUILT": False,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "REAL_MODEL_FORWARDS": 0,
        "M3_TRAINING_STEPS": 0,
        "OPTIMIZER_STEPS": 0,
        "TARGET_ELEVATION_PIXEL_READS": 0,
        "FABDEM_ELEVATION_PIXEL_READS": 0,
        "SENTINEL_SPECTRAL_PIXEL_READS": 0,
        "SCIENTIFIC_TARGET_DOWNLOAD_BYTES": 0,
        "EMAILS_SENT": 0,
        "MESSAGES_SENT": 0,
        "PROVIDER_CONTACT_ACTIONS": 0,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "NEXT_STAGE": "S02_I16A_M3_G03_PRAGMATIC_SECOND_CANDIDATE",
    }


def seal_access_rejection():
    """Stop before inventing a block, vertical method, pixels or empirical results."""
    research_guard()
    source = read(OUT / "g03_source_evidence.json")
    require(source["access_failure"] == access_failure_evidence(), "ACCESS_EVIDENCE_DRIFT")
    decision = rejection_decision(source)
    save(
        OUT / "g03_block_contract.json",
        {
            "status": "NOT_FROZEN_SOURCE_ACQUISITION_FAILED",
            "BLOCK_ID": None,
            "required_side_m": 6400,
            "required_shape": [640, 640],
            "required_resolution_m": 10,
            "actual_bounds": None,
            "actual_crs": None,
            "scientific_evaluation_before_freeze": False,
            "selection_policy": [
                "coverage",
                "boundary_distance",
                "data_availability",
                "deterministic_northing_easting_order",
            ],
            "elevation_or_model_metrics_used": False,
        },
    )
    save(
        OUT / "g03_vertical_decision.json",
        {
            "status": "NOT_REACHED_SOURCE_ACQUISITION_FAILED",
            "classification": None,
            "height_type": None,
            "vertical_datum": None,
            "realization": None,
            "method": None,
            "frozen": False,
            "transformations_executed": 0,
            "FABDEM_comparisons": 0,
            "FABDEM_fitting": False,
            "empirical_offset": False,
            "metadata_gap_alone_would_not_reject": True,
        },
    )
    reference = target_reference(year=2025)
    save(
        OUT / "g03_sentinel_selection.json",
        {
            "status": "NOT_REACHED_SOURCE_ACQUISITION_FAILED",
            "selected_item_id": None,
            "SENTINEL_DATETIME": None,
            "DELTA_DAYS": None,
            "CLOUD_COVER": None,
            "collection": "sentinel-2-l2a",
            "product": "L2A",
            "bands": ["B04", "B03", "B02", "B08"],
            "asset_keys": ["red", "green", "blue", "nir"],
            "reference": reference.isoformat(),
            "policy_window": [
                calendar_year(reference, -3).isoformat(),
                calendar_year(reference, 3).isoformat(),
            ],
            "old_R20_temporal_hard_gate_applied": False,
            "cloud_preference_max_percent": 30,
            "cloud_fallback_requires_pixel_validity": True,
            "joint_support_preference": 0.95,
            "reflectance_factor_once": 0.0001,
            "reflectance_offset": 0,
            "ndvi": "(NIR - Red) / (NIR + Red + 1e-6)",
            "alignment": "M3 frozen bilinear alignment directly to target grid",
            "channel7": "B10 validity only",
            "catalog_requests": 0,
            "spectral_pixel_reads": 0,
            "network_control_is_not_scene_search": True,
        },
    )
    save(
        OUT / "g03_build_manifest.json",
        {
            "status": "NOT_BUILT_SOURCE_ACQUISITION_FAILED",
            "G03_BUILT": False,
            "channels": CHANNELS,
            "expected_tensor_shape": [7, 640, 640],
            "actual_tensor_shape": None,
            "target_outputs": {},
            "fabdem_outputs": {},
            "sentinel_outputs": {},
            "tensor_outputs": {},
            "target_required_cell_support": 0.95,
            "target_required_block_support": 0.95,
            "FABDEM_policy": {
                "release": "V1-2",
                "reference": "EGM2008 metres",
                "resampling": "R4 strict bilinear directly to T10",
                "decode_scale": 1,
                "round_decimals": None,
                "minimum_valid_fraction": 0.95,
            },
            "scientific_pixel_reads": 0,
            "model_forwards": 0,
            "training_steps": 0,
            "deterministic_real_rebuild": "NOT_REACHED_NO_SOURCE_RASTER",
        },
    )
    save(
        OUT / "g03_empirical_validation.json",
        {
            "status": "NOT_RUN_SOURCE_ACQUISITION_FAILED",
            "T10": None,
            "B10": None,
            "R_target": None,
            "gradient_statistics": None,
            "local_discontinuities": None,
            "nodata_topology": None,
            "visual_review": "NOT_RUN_NO_SCIENTIFIC_OUTPUTS",
            "physical_suitability_decision": "NOT_EVALUATED",
            "vertical_comparisons": 0,
            "no_fabricated_empirical_metrics": True,
        },
    )
    auth = read(OUT / "g03_r20_authentication.json")
    inputs = dict(auth["closure"])
    for path in sorted((OUT / "evidence").rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    for name in sorted(ALLOWED):
        inputs[(ROOT / name).as_posix()] = receipt(ROOT / name)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_PRAGMATIC.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(decision["M3_G03_PRAGMATIC_STATUS"], digest, flush=True)


def verify(out=OUT):
    """Offline read-only authentication of saved bytes; no scientific recomputation."""
    baseline()
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    auth = read(out / "g03_r20_authentication.json")
    closure = inherited_closure()
    require(
        auth["BASELINE_HEAD"] == HEAD
        and auth["R20_RESULT_SHA256"] == R20_SHA
        and auth["closure"] == closure
        and all(manifest["inputs"].get(p) == v for p, v in closure.items()),
        "INHERITED_AUTH_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    r20.check_receipts(manifest["inputs"])
    r20.check_receipts({(out / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    source = read(out / "g03_source_evidence.json")
    require(source["SOURCE_ID"] == SOURCE, "SOURCE_IDENTITY_DRIFT")
    require(
        source["access_failure"] == access_failure_evidence(out), "TECHNICAL_FAILURE_EVIDENCE_DRIFT"
    )
    require(decision == {**rejection_decision(source), RESULT_KEY: digest}, "DECISION_STATE_DRIFT")
    block = read(out / "g03_block_contract.json")
    vertical = read(out / "g03_vertical_decision.json")
    sentinel = read(out / "g03_sentinel_selection.json")
    build = read(out / "g03_build_manifest.json")
    empirical = read(out / "g03_empirical_validation.json")
    require(
        block["BLOCK_ID"] is None
        and block["actual_bounds"] is None
        and not block["elevation_or_model_metrics_used"],
        "UNSUPPORTED_BLOCK_FREEZE",
    )
    require(
        vertical["method"] is None
        and vertical["transformations_executed"] == 0
        and vertical["FABDEM_comparisons"] == 0
        and not vertical["FABDEM_fitting"],
        "VERTICAL_ACTIVITY_DRIFT",
    )
    require(
        sentinel["selected_item_id"] is None
        and sentinel["catalog_requests"] == 0
        and not sentinel["old_R20_temporal_hard_gate_applied"]
        and sentinel["spectral_pixel_reads"] == 0,
        "SENTINEL_ACTIVITY_DRIFT",
    )
    require(
        not build["G03_BUILT"]
        and build["actual_tensor_shape"] is None
        and build["channels"] == CHANNELS
        and build["scientific_pixel_reads"] == 0,
        "BUILD_ACTIVITY_DRIFT",
    )
    require(
        empirical["T10"] is None
        and empirical["B10"] is None
        and empirical["R_target"] is None
        and empirical["physical_suitability_decision"] == "NOT_EVALUATED",
        "FABRICATED_METRICS",
    )
    for path in (out / "evidence").glob("*.receipt.json"):
        row = read(path)
        if row["file"]:
            data_path = path.with_name(path.name.removesuffix(".receipt.json"))
            require(
                manifest["inputs"].get(data_path.as_posix()) == row["file"],
                "HTTP_BODY_RECEIPT_DRIFT",
            )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--seal-access-rejection", action="store_true")
    parser.add_argument("--probe-url")
    parser.add_argument("--label")
    args = parser.parse_args()
    if args.verify:
        require(
            not (args.authenticate or args.seal_access_rejection or args.probe_url or args.label),
            "VERIFY_MUST_BE_EXCLUSIVE",
        )
        verify()
    elif args.authenticate:
        authenticate()
    elif args.seal_access_rejection:
        seal_access_rejection()
    elif args.probe_url:
        require(args.label, "PROBE_LABEL_REQUIRED")
        probe_access(args.probe_url, args.label)
    else:
        parser.error("Choose an action")


if __name__ == "__main__":
    main()
