"""Official IDEuy Montevideo MDT acquisition, deterministic G03 freeze and offline seal."""

from __future__ import annotations

import argparse
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import build_sr_m3_g03_pragmatic_second_candidate as second

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03-URUGUAY")
HEAD = "8f61559459ac9ac59ad0d3b6727821a1353ae14f"
SECOND_SHA = "e117fbca509449470f57a1f8396da6b9ac782830b1a3693e0c713ffb359a9f8e"
SOURCE = "URUGUAY_IDEUY_MONTEVIDEO_URBAN_MDT_1M"
GROUP = "M3_G03_URUGUAY_MONTEVIDEO_MDT2017"
RESULT_KEY = "M3_G03_PRAGMATIC_THIRD_RESULT_SHA256"
ALLOWED = {
    "docs/V1_1_S02_M3_G03_PRAGMATIC_THIRD_CANDIDATE.md",
    "scripts/build_sr_m3_g03_pragmatic_third_candidate.py",
    "tests/unit/test_sr_m3_g03_pragmatic_third_candidate.py",
}
ARTIFACTS = (
    "g03_uruguay_authentication.json",
    "g03_uruguay_source_evidence.json",
    "g03_uruguay_block_contract.json",
    "g03_uruguay_download_manifest.json",
    "g03_uruguay_sentinel_selection.json",
    "g03_uruguay_build_manifest.json",
    "g03_uruguay_empirical_validation.json",
    "g03_uruguay_vertical_decision.json",
)
read, encode, receipt, require, save = (
    second.read,
    second.encode,
    second.receipt,
    second.require,
    second.save,
)
CHANNELS = second.CHANNELS
aggregate_aligned_1m = second.aggregate_aligned_1m
assemble = second.assemble
select_sentinel = second.select_sentinel
target_reference = second.target_reference
GRID_URL = (
    "https://catalogodatos.gub.uy/dataset/e5e7ef3d-569d-4a86-98bb-4b2b7a037d35/"
    "resource/c3267e79-10b7-4c69-80be-060aa851dd10/download/mdt_urbana_grilla.geojson"
)
CATALOG_URL = "https://catalogodatos.gub.uy/dataset/ide-ortofotos-urbano"
SHEET_ATTEMPT_LABELS = (
    "J29A4O4_MDT_Remesa_01_MVD.tif",
    "retry_browser_ua_J29A4O4.tif",
    "retry_public_http_J29A4O4.tif",
    "central_J29C1M8.tif",
    "central_J29C1M5.tif",
    "central_J29C1M7.tif",
    "retry_tls12_J29A4O4.tif",
)


def choose_block(domain, crs, *, spacing=100):
    """Geometry only: maximum boundary clearance, then lexicographic (easting,northing)."""
    from shapely.geometry import box, mapping

    require(domain.is_valid and not domain.is_empty, "INVALID_COVERAGE_GEOMETRY")
    side = 6400
    xmin, ymin, xmax, ymax = domain.bounds
    best = None
    for x in range(
        math.ceil(xmin / spacing) * spacing,
        math.floor((xmax - side) / spacing) * spacing + 1,
        spacing,
    ):
        for y in range(
            math.ceil(ymin / spacing) * spacing,
            math.floor((ymax - side) / spacing) * spacing + 1,
            spacing,
        ):
            block = box(x, y, x + side, y + side)
            if domain.covers(block):
                key = (-block.distance(domain.boundary), x, y)
                if best is None or key < best:
                    best = key
    require(best is not None, "NO_CONTIGUOUS_6P4KM_INTERIOR")
    clearance, x, y = best
    return {
        "status": "FROZEN",
        "SOURCE_ID": SOURCE,
        "G03_ID": GROUP,
        "BLOCK_ID": f"{GROUP}_E{x}_N{y}",
        "crs": crs,
        "bounds": [x, y, x + side, y + side],
        "shape": [640, 640],
        "resolution_m": 10,
        "affine": [10, 0, x, 0, -10, y + side],
        "geometry": mapping(box(x, y, x + side, y + side)),
        "boundary_clearance_m": -clearance,
        "candidate_lattice_spacing_m": spacing,
        "ranking": ["maximum_boundary_clearance", "easting_ascending", "northing_ascending"],
        "selection_inputs": ["official_Montevideo_sheet_geometries", "coordinates"],
        "elevation_slope_residual_spectral_appearance_model_performance_used": False,
    }


def required_sheets(features, block_geometry):
    """Positive-area intersection excludes neighbouring sheets that only touch an edge."""
    from shapely.geometry import shape

    return sorted(
        [f for f in features if shape(f["geometry"]).intersection(block_geometry).area > 1e-6],
        key=lambda f: str(f["id"]),
    )


def freeze_identity_vertical(path, evidence, *, units="metre", consistent=True):
    require(
        evidence and units in ("metre", "metres", "meter", "meters", "m") and consistent,
        "NATIVE_EGM2008_DOCUMENTATION_OR_UNITS_INCONSISTENT",
    )
    save(
        path,
        {
            "status": "PASS",
            "height_type": "orthometric",
            "vertical_reference": "EGM2008",
            "units": "metres",
            "method": "identity; official native EGM2008 orthometric heights",
            "official_evidence": evidence,
            "source_files_consistent_with_documentation": True,
            "FABDEM_fitting": False,
            "empirical_offset": False,
            "alternate_methods": [],
            "frozen_before_FABDEM_comparison": True,
            "frozen_before_FABDEM_comparison_receipt": None,
        },
    )
    return receipt(path)


def assemble_frozen(target, base, valid, spectral, vertical_path, vertical_receipt):
    require(
        receipt(vertical_path) == vertical_receipt,
        "VERTICAL_FREEZE_REQUIRED_BEFORE_FABDEM_COMPARISON",
    )
    contract = read(vertical_path)
    require(
        contract["vertical_reference"] == "EGM2008"
        and not contract["FABDEM_fitting"]
        and not contract["empirical_offset"]
        and not contract["alternate_methods"],
        "FABDEM_VERTICAL_FITTING_FORBIDDEN",
    )
    return assemble(target, base, valid, spectral)


def baseline():
    git = second.bogota.r20.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(
        all(
            line[3:] in ALLOWED
            for line in git("status", "--porcelain", "--untracked-files=all").splitlines()
        ),
        "UNRELATED_WORKTREE_CHANGE",
    )


def inherited_closure():
    path = second.OUT / "result_manifest.json"
    require(receipt(path)["sha256"] == SECOND_SHA, "MEDELLIN_RESULT_DRIFT")
    manifest = read(path)
    old = read(second.OUT / "decision.json")
    require(
        old == {**manifest["decision"], second.RESULT_KEY: SECOND_SHA}, "MEDELLIN_DECISION_DRIFT"
    )
    require(
        old["M3_G03_PRAGMATIC_STATUS"] == "REJECT_MEDELLIN_TARGET"
        and old["EARLIEST_HARD_FAIL"] == "SCIENTIFIC_RASTER_INACCESSIBLE"
        and old["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "HISTORICAL_FAILURE_REINTERPRETED",
    )
    closure = dict(manifest["inputs"])
    closure.update({(second.OUT / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    for directory in (second.bogota.OUT, second.OUT):
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                expected = receipt(path)
                require(
                    path.as_posix() not in closure or closure[path.as_posix()] == expected,
                    "HISTORICAL_FILE_DRIFT",
                )
                closure[path.as_posix()] = expected
    return closure


def authenticate():
    baseline()
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    closure = inherited_closure()
    path = OUT / "g03_uruguay_authentication.json"
    if path.exists():
        value = read(path)
        require(value["closure"] == closure and value["BASELINE_HEAD"] == HEAD, "AUTH_DRIFT")
        return value
    guard = second.baseline
    try:
        second.baseline = baseline
        second.verify()
    finally:
        second.baseline = guard
    value = {
        "BASELINE_HEAD": HEAD,
        "MEDELLIN_RESULT_SHA256": SECOND_SHA,
        "BOGOTA_RESULT_SHA256": second.BOGOTA_SHA,
        "BOGOTA_UNCHANGED": True,
        "MEDELLIN_UNCHANGED": True,
        "historical_failures_remain_access_failures_only": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "PRODUCTION_CHANGE": False,
        "closure": closure,
    }
    save(path, value)
    return value


def research_guard():
    baseline()
    require((OUT / "g03_uruguay_authentication.json").exists(), "AUTHENTICATE_BEFORE_RESEARCH")
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")


def official_url(url):
    parsed = urlparse(url)
    host = parsed.hostname or ""
    require(
        parsed.scheme == "https"
        and any(host == d or host.endswith("." + d) for d in ("gub.uy", "ide.uy")),
        "OFFICIAL_URUGUAY_SOURCE_REQUIRED",
    )


def selected_sheet_request(url, block):
    """Only planned sheets may be acquired; normalize the explicit public HTTP retry."""
    normalized = url.replace("http://", "https://", 1)
    matches = [f for f in block["selected_sheets"] if f["properties"]["mdt_geotiff"] == normalized]
    require(len(matches) == 1, "SCIENTIFIC_SHEET_NOT_IN_FROZEN_BLOCK")
    return matches[0]["id"]


def fetch(
    url,
    label,
    *,
    control=False,
    max_bytes=32 * 1024 * 1024,
    headers=None,
    public_http_retry=False,
    tls12=False,
):
    """Persist actual responses/failures. Scientific sheets use a separate larger bound."""
    import requests

    research_guard()
    if control:
        require(url == "https://earth-search.aws.element84.com/v1/", "UNAUTHORIZED_CONTROL")
    elif public_http_retry:
        require(
            url.startswith("http://visualizador.ide.uy/descargas/datos/"), "UNAUTHORIZED_HTTP_RETRY"
        )
        block = read(OUT / "g03_uruguay_block_contract.json")
        require(
            url.replace("http://", "https://", 1)
            in {f["properties"]["mdt_geotiff"] for f in block["selected_sheets"]},
            "HTTP_RETRY_NOT_A_FROZEN_SELECTED_SHEET",
        )
    else:
        official_url(url)
    sheet_id = None
    if urlparse(url).path.lower().endswith((".tif", ".tiff")):
        require(
            (OUT / "g03_uruguay_block_contract.json").exists(),
            "FREEZE_BLOCK_BEFORE_SHEET_ACQUISITION",
        )
        sheet_id = selected_sheet_request(url, read(OUT / "g03_uruguay_block_contract.json"))
    require(Path(label).name == label and label not in ("", ".", ".."), "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    rp = path.with_name(path.name + ".receipt.json")
    require(not path.exists() and not rp.exists(), "EVIDENCE_ALREADY_EXISTS")
    row = {
        "url": url,
        "method": "GET",
        "control_only": control,
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "status": None,
        "file": None,
        "error_type": None,
        "error": None,
        "timeout_seconds": [15, 90],
        "request_headers": headers or {},
        "public_http_retry": public_http_retry,
        "tls12_compatibility": tls12,
        "certificate_verification": True,
        "frozen_selected_sheet_id": sheet_id,
    }
    session = requests.Session()
    if tls12:
        import ssl

        class TLS12Adapter(requests.adapters.HTTPAdapter):
            def init_poolmanager(self, *args, **kwargs):
                context = ssl.create_default_context()
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                context.maximum_version = ssl.TLSVersion.TLSv1_2
                kwargs["ssl_context"] = context
                return super().init_poolmanager(*args, **kwargs)

        session.mount("https://", TLS12Adapter())
    try:
        with session.get(
            url, stream=True, timeout=(15, 90), allow_redirects=False, headers=headers
        ) as response:
            row.update(
                {
                    "status": response.status_code,
                    "headers": dict(response.headers),
                    "resolved_url": response.url,
                }
            )
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                require(len(body) <= max_bytes, "ACQUISITION_SIZE_BOUND_EXCEEDED")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            row["file"] = receipt(path)
    except requests.RequestException as error:
        row.update({"error_type": type(error).__name__, "error": str(error)})
    finally:
        session.close()
    save(rp, row)
    print("FETCH", label, row["status"], row["error_type"], row["file"], flush=True)
    return path, row


def freeze_montevideo_block():
    """Read only official index properties and XY geometry; no elevation access."""
    import pyproj
    import shapely
    from shapely.geometry import mapping, shape
    from shapely.ops import transform, unary_union

    research_guard()
    grid_path = OUT / "evidence/mdt_urbana_grilla.geojson"
    grid = read(grid_path)
    require(grid["crs"]["properties"]["name"].endswith("CRS84"), "GRID_CRS_NOT_AUTHENTICATED")
    original = [f for f in grid["features"] if f["properties"]["localidad"] == "MVD"]
    require(
        original and all(f["properties"]["remesa"] == "01" for f in original),
        "MONTEVIDEO_REMESA_IDENTITY_MISMATCH",
    )
    require(
        len({f["properties"]["nombre_hoja"] for f in original}) == len(original),
        "DUPLICATE_SHEET_ID",
    )
    operation = pyproj.Transformer.from_crs(
        "OGC:CRS84", "EPSG:5382", always_xy=True, allow_ballpark=False
    )
    features = []
    for f in original:
        properties = f["properties"]
        official_url(properties["mdt_geotiff"])
        geometry = transform(operation.transform, shapely.force_2d(shape(f["geometry"])))
        require(geometry.is_valid and not geometry.is_empty, "INVALID_PROJECTED_SHEET")
        features.append(
            {
                "id": properties["nombre_hoja"],
                "properties": properties,
                "geometry": mapping(geometry),
            }
        )
    domain = unary_union([shape(f["geometry"]) for f in features])
    block = choose_block(domain, "EPSG:5382")
    sheets = required_sheets(features, shape(block["geometry"]))
    require(
        unary_union([shape(f["geometry"]) for f in sheets]).covers(shape(block["geometry"])),
        "SELECTED_SHEETS_DO_NOT_COVER_BLOCK",
    )
    block.update(
        {
            "official_grid": {"path": grid_path.as_posix(), **receipt(grid_path)},
            "global_grid_feature_count": len(grid["features"]),
            "Montevideo_current_grid_count": len(original),
            "historical_RU01_report_sheet_count": 485,
            "sheet_count_difference_status": "SOFT_UNCERTAINTY_USE_ACTUAL_CURRENT_GRID_GEOMETRY",
            "Montevideo_projected_domain": mapping(domain),
            "domain_area_m2": domain.area,
            "horizontal_index_operation": operation.description,
            "selected_sheet_count": len(sheets),
            "selected_sheets": sheets,
            "source_pixel_reads_at_freeze": 0,
            "FABDEM_pixel_reads_at_freeze": 0,
            "Sentinel_pixel_reads_at_freeze": 0,
        }
    )
    save(OUT / "g03_uruguay_block_contract.json", block)
    print(
        "BLOCK_FROZEN",
        block["BLOCK_ID"],
        block["bounds"],
        "sheets",
        len(sheets),
        "clearance",
        block["boundary_clearance_m"],
        flush=True,
    )
    return block


def capture_observation(label, url, observation):
    research_guard()
    official_url(url)
    require(Path(label).name == label, "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    save(
        path,
        {
            "url": url,
            "representation": "PUBLIC_WEB_TOOL_OBSERVATION_NOT_ORIGINAL_DOCUMENT_BYTES",
            "original_document_sha256": None,
            "retrieved_utc": datetime.now(UTC).isoformat(),
            "observation": observation,
        },
    )
    return path


def sheet_attempts(out=OUT):
    block = read(out / "g03_uruguay_block_contract.json")
    result = []
    for name in SHEET_ATTEMPT_LABELS:
        path = out / "evidence" / (name + ".receipt.json")
        row = read(path)
        result.append(
            {
                "receipt_path": path.as_posix(),
                "receipt": receipt(path),
                "response": row,
                "sheet_id": selected_sheet_request(row["url"], block),
            }
        )
    return result


def access_failure(out=OUT):
    attempts = sheet_attempts(out)
    https = [a for a in attempts if a["response"]["url"].startswith("https://")]
    require(
        len(https) == 6
        and all(
            a["response"]["status"] is None
            and a["response"]["file"] is None
            and a["response"]["error_type"]
            in {"ConnectionError", "ReadTimeout", "ConnectTimeout", "SSLError"}
            for a in https
        ),
        "ACTUAL_SCIENTIFIC_SHEET_ACCESS_FAILURE_REQUIRED",
    )
    redirect = [a for a in attempts if a["response"]["url"].startswith("http://")]
    require(
        len(redirect) == 1
        and redirect[0]["response"]["status"] == 302
        and redirect[0]["response"]["file"]["bytes"] == 0
        and redirect[0]["response"]["headers"]["Location"] == https[0]["response"]["url"],
        "HTTP_REDIRECT_EVIDENCE_DRIFT",
    )
    for name in ("mdt_urbana_grilla.geojson", "official_catalog_package.json"):
        row = read(out / "evidence" / (name + ".receipt.json"))
        require(
            row["status"] == 200 and row["file"]["bytes"] > 0,
            "OFFICIAL_GRID_OR_CATALOG_NOT_OBTAINED",
        )
    return {
        "code": "SCIENTIFIC_RASTER_INACCESSIBLE",
        "classification": "HARD_FAIL",
        "scope": "NECESSARY_OFFICIAL_FROZEN_BLOCK_TIFFS_NOT_OBTAINABLE_IN_THIS_EXECUTION",
        "scientific_sheet_attempts": len(attempts),
        "distinct_requested_sheets": 4,
        "scientific_sheets_obtained": 0,
        "scientific_raster_bytes_obtained": 0,
        "grid_and_catalog_downloaded": True,
        "documentary_issue_used_as_hard_fail": False,
        "physical_terrain_quality_claimed_bad": False,
        "detail": (
            "Six HTTPS requests for four necessary planned MDT sheets ended without a response "
            "body, with connection errors or read timeouts. A public HTTP retry returned an empty "
            "302 redirect to the same failing HTTPS file. A browser-directory fallback also timed "
            "out. No source TIFF was obtained; no physical-quality conclusion follows."
        ),
    }


def finalize_failed_downloads():
    """Save the 72-sheet plan and every actual failure; do not fabricate file sizes/hashes."""
    from shapely.geometry import shape
    from shapely.ops import unary_union

    research_guard()
    failure = access_failure()
    block = read(OUT / "g03_uruguay_block_contract.json")
    central_ids = {"J29C1M8", "J29C1M5", "J29C1M7"}
    central = [shape(f["geometry"]) for f in block["selected_sheets"] if f["id"] in central_ids]
    require(len(central) == 3, "CENTRAL_SHEET_IDENTITY_DRIFT")
    unavailable_area = unary_union(central).intersection(shape(block["geometry"])).area
    attempts = sheet_attempts()
    value = {
        "status": "FAILED_NECESSARY_SCIENTIFIC_SHEET_ACCESS",
        "access_failure": failure,
        "block_contract": receipt(OUT / "g03_uruguay_block_contract.json"),
        "planned_sheet_count": len(block["selected_sheets"]),
        "planned_sheets": [
            {
                "id": f["id"],
                "url": f["properties"]["mdt_geotiff"],
                "file_name": f["properties"]["mdt_geotiff"].rsplit("/", 1)[-1],
                "actual_scientific_file_size": None,
                "actual_scientific_file_sha256": None,
            }
            for f in block["selected_sheets"]
        ],
        "attempts": attempts,
        "scientific_sheets_obtained": [],
        "scientific_download_bytes": 0,
        "not_every_planned_sheet_was_requested": True,
        "stop_reason": (
            "Common official file origin failed for the first planned and three central sheets, "
            "including retries; no TIFF body obtained."
        ),
        "three_unavailable_central_sheet_ids": sorted(central_ids),
        "unavailable_central_sheet_geometric_area_m2": unavailable_area,
        "unavailable_central_sheet_geometric_fraction": unavailable_area / 40960000,
        "best_possible_geometric_fraction_without_these_three_sheets": 1
        - unavailable_area / 40960000,
        "area_bounds_are_not_measured_target_validity": True,
        "hash_scope": (
            "exact grid/catalog bytes and attempt receipts; "
            "null hashes for unobtained original TIFFs"
        ),
    }
    save(OUT / "g03_uruguay_download_manifest.json", value)
    return value


def rejection_decision(source, block):
    hard = [i for i in source["issues"] if i["classification"] == "HARD_FAIL"]
    soft = [i for i in source["issues"] if i["classification"] == "SOFT_UNCERTAINTY"]
    require(
        hard == [source["access_failure"]] and hard[0]["code"] == "SCIENTIFIC_RASTER_INACCESSIBLE",
        "DOCUMENTARY_ONLY_REJECTION_FORBIDDEN",
    )
    return {
        "M3_G03_PRAGMATIC_STATUS": "REJECT_URUGUAY_MONTEVIDEO_TARGET",
        "BASELINE_HEAD": HEAD,
        "SOURCE_ID": SOURCE,
        "G03_ID": None,
        "CANDIDATE_G03_ID": GROUP,
        "BLOCK_ID": block["BLOCK_ID"],
        "BOGOTA_RESULT_SHA256": second.BOGOTA_SHA,
        "MEDELLIN_RESULT_SHA256": SECOND_SHA,
        "TARGET_DATE_OR_INTERVAL": {"month": "2017-07", "reference_utc": "2017-07-16T12:00:00Z"},
        "TARGET_DATE_STATUS": "DOCUMENTED_MONTH_OPERATIONAL_MIDPOINT",
        "LICENSE_STATUS": "PASS_DAG_URUGUAY_OFFICIAL_CATALOG",
        "DOCUMENTED_VERTICAL_REFERENCE": "EGM2008 orthometric metres",
        "VERTICAL_STATUS": "NOT_REACHED_DOWNLOADED_FILE_CONSISTENCY",
        "VERTICAL_METHOD": None,
        "SENTINEL_ITEM_ID": None,
        "SENTINEL_DATETIME": None,
        "SENTINEL_DELTA_DAYS": None,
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
                "RESIDUAL_P05_M",
                "RESIDUAL_P50_M",
                "RESIDUAL_P95_M",
                "RESIDUAL_P99_M",
            ),
            None,
        ),
        "HARD_FAIL_COUNT": len(hard),
        "SOFT_UNCERTAINTY_COUNT": len(soft),
        "EARLIEST_HARD_FAIL": hard[0]["code"],
        "FAILURE_SCOPE": hard[0]["scope"],
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "PRODUCTION_CHANGE": False,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "BOGOTA_UNCHANGED": True,
        "MEDELLIN_UNCHANGED": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "G03_BUILT": False,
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
        "NEXT_STAGE": "S02_I16A_M3_G03_PRAGMATIC_FOURTH_CANDIDATE",
    }


def stopped_artifacts():
    reference = target_reference(["2017-07-01T00:00:00Z", "2017-08-01T00:00:00Z"])
    return {
        "g03_uruguay_vertical_decision.json": {
            "status": "NOT_REACHED_FILE_CONSISTENCY_CHECK",
            "documented_height_type": "orthometric",
            "documented_reference": "EGM2008",
            "documented_units": "metres",
            "planned_method": "identity in native EGM2008 orthometric metres",
            "actual_method_frozen": False,
            "downloaded_files_consistent": None,
            "FABDEM_fitting": False,
            "empirical_offset": False,
            "FABDEM_comparisons": 0,
        },
        "g03_uruguay_sentinel_selection.json": {
            "status": "NOT_REACHED_SCIENTIFIC_TARGET_ACQUISITION_FAILED",
            "selected_item_id": None,
            "datetime": None,
            "delta_days": None,
            "cloud_cover": None,
            "collection": "sentinel-2-l2a",
            "product": "L2A",
            "bands": ["B04", "B03", "B02", "B08"],
            "asset_keys": ["red", "green", "blue", "nir"],
            "target_month": "2017-07",
            "reference": reference.isoformat(),
            "allowed_window": [
                second.bogota.calendar_year(reference, -3).isoformat(),
                second.bogota.calendar_year(reference, 3).isoformat(),
            ],
            "ranking": [
                "full_coverage",
                "cloud_at_most_30_preferred",
                "absolute_temporal_delta",
                "cloud",
                "lexicographic_id",
            ],
            "cloud_fallback_requires_pixel_support": True,
            "old_R20_temporal_rejection_applied": False,
            "reflectance_factor_once": 0.0001,
            "reflectance_offset": 0,
            "ndvi": "(NIR - Red) / (NIR + Red + 1e-6)",
            "channel7": "B10 validity only",
            "alignment": "frozen M3 direct bilinear to target grid",
            "scene_queries": 0,
            "pixel_reads": 0,
        },
        "g03_uruguay_build_manifest.json": {
            "status": "NOT_BUILT_NECESSARY_MDT_TIFFS_INACCESSIBLE",
            "G03_BUILT": False,
            "expected_tensor_shape": [7, 640, 640],
            "actual_tensor_shape": None,
            "channels": CHANNELS,
            "source_mosaic": None,
            "T10": None,
            "B10": None,
            "spectral": None,
            "tensor": None,
            "residual": None,
            "target_required_valid_fraction": 0.95,
            "target_local_support": 0.95,
            "large_gap_filling": False,
            "FABDEM_release": "V1-2",
            "FABDEM_sampling": "M3/R4 strict bilinear direct to T10",
            "FABDEM_decode_scale": 1,
            "FABDEM_round_decimals": None,
            "FABDEM_required_valid_fraction": 0.95,
            "real_source_deterministic_rebuild": "NOT_REACHED_NO_SCIENTIFIC_TIFFS",
            "scientific_pixel_reads": 0,
            "model_forwards": 0,
            "training_steps": 0,
        },
        "g03_uruguay_empirical_validation.json": {
            "status": "NOT_RUN_NO_SCIENTIFIC_OUTPUTS",
            "TARGET_VALID_FRACTION": None,
            "FABDEM_VALID_FRACTION": None,
            "SENTINEL_VALID_FRACTION": None,
            "T10": None,
            "B10": None,
            "residual": None,
            "gradients": None,
            "discontinuities": None,
            "nodata_topology": None,
            "mosaic_artifacts": None,
            "visual_inspection": "NOT_RUN",
            "physical_quality": "NOT_EVALUATED",
            "FABDEM_comparisons": 0,
            "fabricated_scientific_results": False,
        },
    }


def seal_access_rejection():
    research_guard()
    source = read(OUT / "g03_uruguay_source_evidence.json")
    block = read(OUT / "g03_uruguay_block_contract.json")
    download = read(OUT / "g03_uruguay_download_manifest.json")
    require(
        source["SOURCE_ID"] == SOURCE and source["access_failure"] == access_failure(),
        "SOURCE_ACCESS_EVIDENCE_DRIFT",
    )
    require(
        download["access_failure"] == source["access_failure"]
        and download["block_contract"] == receipt(OUT / "g03_uruguay_block_contract.json"),
        "DOWNLOAD_BLOCK_EVIDENCE_DRIFT",
    )
    for name, value in stopped_artifacts().items():
        save(OUT / name, value)
    auth = read(OUT / "g03_uruguay_authentication.json")
    inputs = dict(auth["closure"])
    for path in sorted((OUT / "evidence").rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    for name in sorted(ALLOWED):
        inputs[(ROOT / name).as_posix()] = receipt(ROOT / name)
    decision = rejection_decision(source, block)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_PRAGMATIC_THIRD.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(decision["M3_G03_PRAGMATIC_STATUS"], digest, flush=True)


def verify(out=OUT):
    """Offline read-only saved-byte authentication; no raster reads or scientific rebuild."""
    baseline()
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    auth = read(out / "g03_uruguay_authentication.json")
    closure = inherited_closure()
    require(
        auth["BASELINE_HEAD"] == HEAD
        and auth["MEDELLIN_RESULT_SHA256"] == SECOND_SHA
        and auth["closure"] == closure
        and all(manifest["inputs"].get(p) == v for p, v in closure.items()),
        "INHERITED_CLOSURE_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    second.bogota.r20.check_receipts(manifest["inputs"])
    second.bogota.r20.check_receipts(
        {(out / n).as_posix(): v for n, v in manifest["artifacts"].items()}
    )
    block = read(out / "g03_uruguay_block_contract.json")
    source = read(out / "g03_uruguay_source_evidence.json")
    download = read(out / "g03_uruguay_download_manifest.json")
    require(
        source["SOURCE_ID"] == SOURCE and source["access_failure"] == access_failure(out),
        "ACCESS_FAILURE_DRIFT",
    )
    require(
        decision == {**rejection_decision(source, block), RESULT_KEY: digest},
        "DECISION_STATE_DRIFT",
    )
    require(
        download["attempts"] == sheet_attempts(out)
        and download["scientific_sheets_obtained"] == []
        and download["scientific_download_bytes"] == 0
        and download["block_contract"] == receipt(out / "g03_uruguay_block_contract.json"),
        "DOWNLOAD_MANIFEST_DRIFT",
    )
    require(
        block["selected_sheet_count"]
        == len(block["selected_sheets"])
        == download["planned_sheet_count"]
        and all(
            block[k] == 0
            for k in (
                "source_pixel_reads_at_freeze",
                "FABDEM_pixel_reads_at_freeze",
                "Sentinel_pixel_reads_at_freeze",
            )
        ),
        "BLOCK_OR_FREEZE_ACTIVITY_DRIFT",
    )
    for name, expected in stopped_artifacts().items():
        require(read(out / name) == expected, f"UNREACHED_SCIENTIFIC_STAGE_DRIFT: {name}")
    for path in (out / "evidence").glob("*.receipt.json"):
        row = read(path)
        if row["file"]:
            data_path = path.with_name(path.name.removesuffix(".receipt.json"))
            require(
                manifest["inputs"].get(data_path.as_posix()) == row["file"],
                "HTTP_BODY_RECEIPT_DRIFT",
            )
    for item in source["public_observations"]:
        value = read(Path(item["path"]))
        official_url(value["url"])
        require(
            value["original_document_sha256"] is None
            and manifest["inputs"].get(item["path"])
            == {k: item[k] for k in ("sha256", "bytes", "mtime_ns")},
            "PUBLIC_OBSERVATION_HASH_SCOPE_DRIFT",
        )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--freeze-block", action="store_true")
    parser.add_argument("--seal-access-rejection", action="store_true")
    args = parser.parse_args()
    if args.verify:
        require(
            not (args.authenticate or args.freeze_block or args.seal_access_rejection),
            "VERIFY_MUST_BE_EXCLUSIVE",
        )
        verify()
    elif args.authenticate:
        authenticate()
    elif args.freeze_block:
        freeze_montevideo_block()
    elif args.seal_access_rejection:
        seal_access_rejection()
    else:
        parser.error("Choose an action")


if __name__ == "__main__":
    main()
