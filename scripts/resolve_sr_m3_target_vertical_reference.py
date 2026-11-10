"""Resolve and seal R8 geodetic evidence without acquiring terrain data."""

from __future__ import annotations

import argparse
import io
import json
import sys
from math import floor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import design_sr_m3_fabdem_base_expansion as r7  # noqa: E402

r6, r5, r4, r3, r1, r0 = r7.r6, r7.r5, r7.r4, r7.r3, r7.r1, r7.r0
require, encode, digest = r7.require, r7.encode, r7.digest
HEAD = "bd19bfb04236aac0ea715b83a688e242e5dadd9c"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R8-target-vertical-reference-resolution/run01"
DATA = r4.r2.DATA / "S02-I16A-M3-R8/vertical_reference"
RESULT_KEY = "M3_TARGET_VERTICAL_REFERENCE_RESOLUTION_RESULT_SHA256"
RESULT_SHA = "a22485829ad805a570de6271735c527afa0b062b4402558cc0992b55ad39e4da"
RECEIPT = "vertical_model_download_receipt.json"
LINEAGE, MODELS, CONTRACT, VALIDATION, BUDGET = (
    "geobases_mapes_vertical_lineage.json",
    "vertical_geodetic_model_inventory.json",
    "mapes_to_egm2008_vertical_transform_contract.json",
    "mapes_to_egm2008_transform_validation.json",
    "mapes_to_egm2008_uncertainty_budget.json",
)
ARTIFACTS = {LINEAGE, MODELS, CONTRACT, VALIDATION, BUDGET, RECEIPT}
MAPES_ID = "08a00e1a-620e-11ea-8082-005056841014"
TARGET_ID = "9b67cc00-bf3d-4b12-b2ed-153fd919fd5d"
ISG = "https://new.isgeoid.polimi.it/Geoid/America/Brazil/"
MAPGEO_PAPER = "https://doi.org/10.1590/S1982-21702012000100006"
IBGE_MODEL = (
    "https://www.ibge.gov.br/geociencias/modelos-digitais-de-superficie/"
    "modelos-digitais-de-superficie/10855-modelo-de-ondulacao-geoidal.html"
)
IBGE_FTP = "https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_de_ondulacao_geoidal/"
NGA = "https://earth-info.nga.mil/?action=wgs84&dir=wgs84"
PROJ_README = "https://cdn.proj.org/us_nga_README.txt"
EPSG_REGISTRY = "https://epsg.org/"
TOLERANCE_M = 1e-5
RESEARCH_REUSE = "SUPPORTED_BY_EXPLICIT_DATASET_CATALOG_LICENSE"
OBSERVED_SHA = {
    "mapes_reference": "022744ea09f18b591bb61e2a1859414a0b1f3acfc6a50b099254ba1f4897bba7",
    "target_catalog": "8ccad88809da9aa645874a39057c24da768fe13e02311470841dacbc9be88796",
    "mapgeo_original": "fa58bcbecf17476050b25f45d977031765407b3de191e05f1a4e541f6ce62e2a",
    "mapgeo_isg": "324f832efc26d34977ba4561bd5cbadac0319fb139c13291cab739a612639590",
    "egm2008": "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a",
    "egm_readme": "73bf524a13a3b38b27ab3f1748128445aed1d247ab87e4312b84fa58a085ac12",
}
PROJ_DB = r0.ROOT / ".venv/Lib/site-packages/pyproj/proj_dir/share/proj/proj.db"
WCS = "https://ide.geobases.es.gov.br/geoserver/ows?" + urlencode(
    {
        "service": "WCS",
        "version": "2.0.1",
        "request": "DescribeCoverage",
        "coverageId": "geonode__mapes-2012-2015-mdt-es-sul-5m-epsg_31984",
    }
)
# Downloads are explicit, bounded, and restricted to documents and geodetic models.
PLANNED = {
    "mapes_reference": (
        "documentation/mapes_referencia_tecnica.pdf",
        r7.ES_SPEC,
        "IEMA / GeoBases",
        "Contrato 001/2012, Processo 54137624/2011",
        "PDF",
        "No separate license asserted",
    ),
    "target_catalog": (
        "documentation/geobases_sul_catalog.html",
        r6.MAPES_DTM,
        "GeoBases",
        "2026-06-08",
        "HTML",
        "Public Domain declared for the cataloged dataset",
    ),
    "mapgeo_original": (
        "mapgeo2010/MAPGEO2010.zip",
        ISG + "public/MAPGEO2010.zip",
        "ISG, author-deposited IBGE/EPUSP model",
        "1.0, DOI 10.5880/isg.2010.002",
        "ZIP",
        "CC BY 4.0",
    ),
    "mapgeo_isg": (
        "mapgeo2010/Brazil_2010_MAPGEO2010_gravG_20201228.isg",
        ISG + "public/Brazil_2010_MAPGEO2010_gravG_20201228.isg",
        "ISG, author-deposited IBGE/EPUSP model",
        "1.0, DOI 10.5880/isg.2010.002",
        "ISG text grid",
        "CC BY 4.0",
    ),
    "egm2008": (
        "egm2008/us_nga_egm08_25.tif",
        "https://cdn.proj.org/us_nga_egm08_25.tif",
        "NGA / OSGeo PROJ-data",
        "EGM2008, 2.5 arcmin PROJ-data grid",
        "GeoTIFF geoid grid",
        "Public Domain",
    ),
    "egm_readme": (
        "documentation/us_nga_README.txt",
        PROJ_README,
        "OSGeo PROJ-data",
        "NGA grid provenance",
        "text",
        "Provenance documentation",
    ),
}


def authenticate_head():
    git = r0.git
    require(git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "INDEX_CHANGED")


def authenticate():
    """Follow the tracked R7 seal through its exact input closure."""
    authenticate_head()
    receipts = {}

    def seal(path, sha=None, size=None):
        info = r1.receipt(r3.safe_path(path))
        require(sha is None or sha == info["sha256"], f"SHA_DRIFT: {path.name}")
        require(size is None or size == info["bytes"], f"SIZE_DRIFT: {path.name}")
        receipts[path] = info

    def read(path):
        data = r3.safe_path(path).read_bytes()
        require(digest(data) == receipts[path]["sha256"], f"READ_DRIFT: {path.name}")
        return json.loads(data)

    path = r7.OUT / "decision.json"
    seal(path)
    prior = read(path)
    sha = prior[r7.RESULT_KEY]
    require(sha == r7.RESULT_SHA, "UNEXPECTED_R7_RESULT_HASH")
    path = r7.OUT / "result_manifest.json"
    seal(path, sha)
    manifest = read(path)
    require(
        prior == {**manifest["decision"], r7.RESULT_KEY: sha}
        and prior["M3_R7_STATUS"] == "PASS_CONDITIONAL_EXPANSION_DESIGN"
        and prior["SELECTED_EXPANSION_SCENARIO"] == "E2_GEOBASES_ES_TARGETED"
        and prior["SELECTED_NEW_TILE_COUNT"] == 1
        and prior["SELECTED_NEW_TILE_IDS"] == ["S021W041"]
        and prior["SELECTED_NEW_ARCHIVE_COUNT"] == prior["SELECTED_EXPECTED_DOWNLOAD_BYTES"] == 0
        and prior["POTENTIAL_INDEPENDENT_GROUP_COUNT_AFTER_EXPANSION"] == 1
        and not prior["ACQUISITION_AUTHORIZED"],
        "R7_SCOPE_DRIFT",
    )
    require(set(manifest["artifacts"]) == r7.ARTIFACTS, "R7_ARTIFACTS_DRIFT")
    for name, info in manifest["artifacts"].items():
        seal(r7.OUT / name, info["sha256"], info["bytes"])
    for name, info in manifest["inputs"].items():
        seal(r0.ROOT / Path(name), info["sha256"], info["bytes"])
    for root, stage, expected in (
        (r0.OUT, "M3_R0_STATUS", "PASS_DESIGN_ONLY"),
        (r3.OUT, "M3_R3_STATUS", "PASS_AUTHENTICATED_RESEARCH_BASE"),
        (r4.OUT, "M3_R4_STATUS", "PASS_DESIGN_ONLY"),
        (r5.OUT, "M3_R5_STATUS", "BLOCKED_MULTIPLE_CONSTRAINTS"),
        (r6.OUT, "M3_R6_STATUS", "BLOCKED_MULTIPLE_CONSTRAINTS"),
    ):
        path = root / "decision.json"
        if root == r0.OUT:
            doc = read(root / "m3_retraining_design.json")["decision"]
        elif root == r3.OUT:
            doc = read(root / "result_manifest.json")["decision"]
        else:
            doc = read(path)
        require(doc[stage] == expected, f"PRIOR_STATUS_DRIFT: {stage}")
        if root in (r5.OUT, r6.OUT):
            require(doc["INDEPENDENT_ELIGIBLE_GROUP_COUNT"] == 0, "PRIOR_GROUP_COUNT_DRIFT")
    r3_manifest = read(r3.OUT / "result_manifest.json")
    for name, info in r3_manifest["files"].items():
        if Path(name) in receipts:
            require(receipts[Path(name)] == info, "R3_ORIGINAL_FILE_RECEIPT_DRIFT")
    r4_decision = read(r4.OUT / "decision.json")
    hashes = {name: r4_decision[f"{Path(name).stem.upper()}_SHA256"] for name in r5.R4_HASHES}
    require(
        all(receipts[r4.OUT / name]["sha256"] == value for name, value in hashes.items())
        and r4_decision["M3_PRIMARY_BASE_TERRAIN"] == "FABDEM_V1_2"
        and r4_decision["FABDEM_VERTICAL_REFERENCE"] == "EGM2008"
        and r4_decision["FABDEM_PHYSICAL_UNIT"] == "meters"
        and r4_decision["DEPLOYMENT_INPUT_MATCH"] is False,
        "R4_SEMANTICS_DRIFT",
    )
    r6_sha = read(r6.OUT / "decision.json")[r6.RESULT_KEY]
    require(
        r6_sha
        == prior["M3_R6_RESULT_SHA256"]
        == receipts[r6.OUT / "result_manifest.json"]["sha256"]
        == r6.RESULT_SHA,
        "R6_HASH_DRIFT",
    )
    contract = read(r7.OUT / r7.CONTRACT)
    scenario = next(
        row for row in contract["scenarios"] if row["id"] == prior["SELECTED_EXPANSION_SCENARIO"]
    )
    cores = sorted(tuple(row["origin_m"]) for row in scenario["sentinel"]["per_block_catalog"])
    require(
        len(set(cores)) == scenario["potential_blocks"] == len(cores) == 8
        and scenario["planning_area"] == "SOUTH_EXCLUSIVE_CATALOG_ENVELOPE"
        and scenario["window_crs"] == "EPSG:31984"
        and scenario["new_tile_ids"] == ["S021W041"]
        and scenario["all_required_archives"] == ["S30W050-S20W040_FABDEM_V1-2.zip"],
        "R7_WINDOW_DRIFT",
    )
    return {
        "receipts": receipts,
        "r7_sha": sha,
        "r6_sha": r6_sha,
        "hashes": hashes,
        "scenario": scenario["id"],
        "cores": cores,
    }


def artifact_path(key):
    return r3.safe_path(DATA / PLANNED[key][0])


def download_plan(inputs):
    rows = {}
    for key, (_, url, authority, version, format_name, license_name) in PLANNED.items():
        with urlopen(Request(url, method="HEAD"), timeout=25) as response:
            size = response.headers.get("Content-Length")
            etag = response.headers.get("ETag")
            final_url = response.url
        rows[key] = {
            "authority": authority,
            "artifact_name": artifact_path(key).name,
            "version": version,
            "source": url,
            "head_final_url": final_url,
            "expected_bytes": int(size) if size else None,
            "etag": etag,
            "format": format_name,
            "license": license_name,
            "destination": artifact_path(key).as_posix(),
            "purpose": "R8 lineage evidence or geoid component validation only",
        }
    return {
        "head": HEAD,
        "r7_result_sha256": inputs["r7_sha"],
        "artifacts": rows,
        "PEC_REFERENCE_VALUES_BLINDED": True,
        "I15_CLOSED": True,
        "M3_CONFIRM_SCIENTIFIC_READS": 0,
        "validation_preregistration": {
            "point_rule": "centres of all eight fixed R7 cores; check corners for coverage",
            "core_origins_epsg31984_m": inputs["cores"],
            "synthetic_ellipsoidal_height_m": 100.0,
            "numerical_tolerance_m": TOLERANCE_M,
        },
    }


def acquire_geodetic(inputs):
    path = r3.safe_path(DATA / RECEIPT)
    if path.exists():
        plan = r3.read(path)
    else:
        plan = download_plan(inputs)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(encode(plan))
    require(
        plan["head"] == HEAD
        and plan["r7_result_sha256"] == inputs["r7_sha"]
        and set(plan["artifacts"]) == set(PLANNED),
        "DOWNLOAD_RECEIPT_DRIFT",
    )
    for key, row in plan["artifacts"].items():
        destination = artifact_path(key)
        require(
            row["source"] == PLANNED[key][1] and row["destination"] == destination.as_posix(),
            "DOWNLOAD_SCOPE_DRIFT",
        )
        if destination.exists():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as staging:
            pending = Path(staging) / destination.name
            with urlopen(row["source"], timeout=90) as response, pending.open("xb") as stream:
                require(response.url == row["head_final_url"], "DOWNLOAD_REDIRECT_DRIFT")
                require(
                    not row["etag"] or response.headers.get("ETag") == row["etag"], "ETAG_DRIFT"
                )
                count = r6.bounded_copy(response, stream, 90_000_000)
                require(
                    not row["expected_bytes"] or count == row["expected_bytes"],
                    "DOWNLOAD_SIZE_DRIFT",
                )
            pending.rename(destination)
    return plan


def geodetic_receipts(receipts):
    path = r3.safe_path(DATA / RECEIPT)
    receipts[path] = r1.receipt(path)
    for key, expected in OBSERVED_SHA.items():
        path = artifact_path(key)
        receipts[path] = r1.authenticated_file(path, expected)
    path = r3.safe_path(PROJ_DB)
    receipts[path] = r1.receipt(path)


def grade(evidence, *, empirical_fit=False):
    require(not empirical_fit, "EMPIRICAL_TARGET_BASE_FIT_FORBIDDEN")
    native = evidence.get("native_vertical_reference")
    if not native or native == "EPSG:31984":
        return "V0"
    mathematical = (
        "source_height_type",
        "mapgeo2010_version_bound_to_source",
        "source_sign_resolved",
        "frame_operation_3d",
        "tide_compatible",
        "target_sign_resolved",
    )
    if evidence.get("lineage") != "L3" or not all(evidence.get(key) for key in mathematical):
        return "V1"
    reproducible = (
        "mapgeo2010_artifact_authenticated",
        "mapgeo2010_interpolation_reproducible",
        "egm2008_provenance_authenticated",
        "domain_valid",
        "independent_validation_pass",
    )
    return "V3" if all(evidence.get(key) for key in reproducible) else "V2"


def require_historical_model(name):
    require(name == "MAPGEO2010", "HISTORICAL_MAPGEO2010_SUBSTITUTION_FORBIDDEN")


def recover_ellipsoidal(height_m, undulation_m):
    return height_m + undulation_m


def to_gravity_height(ellipsoidal_m, undulation_m):
    return ellipsoidal_m - undulation_m


def service_description():
    from xml.etree import ElementTree

    with urlopen(WCS, timeout=25) as response:
        data = response.read(100_001)
    require(len(data) <= 100_000, "WCS_DESCRIPTION_LIMIT")
    root = ElementTree.fromstring(data)
    require(root.tag.endswith("}CoverageDescriptions"), "WRONG_WCS_RESPONSE")
    envelope = root.find(".//{*}Envelope")
    return {
        "url": WCS,
        "sha256": digest(data),
        "crs": envelope.get("srsName"),
        "crs_dimension": envelope.get("srsDimension"),
        "offset_vectors": [row.text.strip() for row in root.findall(".//{*}offsetVector")],
        "range_fields": [row.get("name") for row in root.findall(".//{*}field")],
        "range_units": [row.get("code") for row in root.findall(".//{*}uom")],
        "valid_target_fraction": None,
    }


def native_lineage():
    catalog = artifact_path("target_catalog").read_text(encoding="utf-8")
    require(
        all(
            word in catalog
            for word in (TARGET_ID, "LinearNDInterpolator", "Public Domain", "31984")
        ),
        "OFFICIAL_TARGET_CATALOG_EVIDENCE_DRIFT",
    )
    chain = (
        (
            "MAPES supplemental HV control",
            "Imbituba-reference documentation",
            "PROVEN",
            "PDF p. 11",
            "UTM/SIRGAS2000 with Imbituba vertical reference for supplemental control.",
        ),
        (
            "Processed GNSS",
            "Physical heights from MAPGEO2010",
            "PROVEN",
            "PDF p. 14",
            "Conversion from geometric heights to heights described as orthometric.",
        ),
        (
            "Ground control",
            "Aerotriangulation and stereo terrain modelling",
            "PROVEN",
            "PDF pp. 14–16 and 21–23",
            "Adjustment and terrain restitution used field control.",
        ),
        (
            "Adjusted block",
            "Terrain, breaklines, contours and spot heights",
            "SUPPORTED",
            "PDF pp. 21–24",
            "Terrain editing and altimetric restitution documented for the project.",
        ),
        (
            "MAPES contours and spot heights",
            "GeoBases South 5 m derivative",
            "PROVEN",
            "GeoBases exact 2026 product, Data Quality",
            "Delaunay LinearNDInterpolator and nearest-neighbor behavior at outer edges.",
        ),
        (
            "Source altitude attributes",
            "Preserved Z and vertical realization in exact raster",
            "UNRESOLVED",
            "2026 catalog and WCS metadata",
            "Release-bound Z input fields, operations and vertical reference are absent.",
        ),
    )
    return {
        "source": {
            "id": TARGET_ID,
            "title": "IEMA - MAPES 2012-2015 - MDT - ES - 5 METROS - SUL",
            "publisher": "IEMA / GeoBases Espírito Santo",
            "publication_date": "2026-06-08",
            "product_type": "terrain DTM from MAPES contours and spot heights",
            "resolution_m": 5.0,
            "horizontal_crs": "EPSG:31984",
            "physical_elevation_unit": "metre (catalog; raw delivery uninspected)",
            "dataset_license": "Public Domain",
            "research_training_reuse": RESEARCH_REUSE,
            "production_or_weight_rights": "NOT_ASSESSED_FOR_COMBINED_TRAINING_STACK",
            "catalog_url": r6.MAPES_DTM,
            "catalog_sha256": OBSERVED_SHA["target_catalog"],
            "wcs_describe_coverage": service_description(),
        },
        "survey_reference": {
            "technical_reference_resource_id": MAPES_ID,
            "pdf_url": r7.ES_SPEC,
            "pdf_sha256": OBSERVED_SHA["mapes_reference"],
            "contract": "001/2012",
            "tender": "002/2011",
            "process": "54137624/2011",
            "vertical_reference": "Marégrafo de Imbituba-SC",
            "height_type_terminology": "altitudes ortométricas",
            "model": "MAPGEO2010",
            "grade": "V1",
        },
        "chain": [
            dict(zip(("from", "to", "state", "locator", "fact"), row, strict=True)) for row in chain
        ],
        "lineage_grade": "L2_ALTIMETRIC_SOURCE_LINKED",
        "inference": "Preservation of source vertical reference is plausible but unproven.",
        "unresolved": [
            "Bind exact input altitude fields and processing version to the exact raster.",
            "Confirm absence of vertical reprocessing or document all operations.",
            "Resolve copied northern-clipping and slope-encoding notes in South product metadata.",
            "Reconcile catalog metre semantics with generic WCS GRAY_INDEX radiometric label.",
            "Confirm exact MAPGEO2010 build, adjustment, height type, epoch and tide convention.",
        ],
        "provider_request_unsent": (
            "Para o MDT MAPES 2012–2015 ES Sul 5 m, UUID " + TARGET_ID + ", confirmem a "
            "versão e as camadas/campos de Z das curvas e pontos cotados. Os valores preservam "
            "Imbituba e MAPGEO2010? Qual versão, realização, época, tipo de altitude, unidade, "
            "maré permanente, sinal e ajustes foram usados? Houve mudança para MAPGEO2015, "
            "REALT-2018, hgeoHNOR2020, EGM96, EGM2008 ou outro sistema? Solicitamos o script ou "
            "manifesto versionado, identidade do GeoTIFF e esclarecimento das notas de recorte "
            "Norte, declividade e GRAY_INDEX no serviço do produto Sul."
        ),
    }


def mapgeo_grids():
    import numpy as np
    from affine import Affine

    require_historical_model("MAPGEO2010")
    header, numbers = artifact_path("mapgeo_isg").read_text(encoding="latin1").split("end_of_head")
    require(
        all(
            marker in header
            for marker in ("MAPGEO2010", "GRS80", "SIRGAS 2000", "4989", "492", "540")
        ),
        "ISG_GRID_IDENTITY_DRIFT",
    )
    isg = np.fromstring(numbers.split("\n", 1)[1], sep=" ").reshape(492, 540)
    with ZipFile(artifact_path("mapgeo_original"), "r") as archive:
        require(archive.namelist() == ["MAPGEO2010_SIRGAS.txt"], "UNEXPECTED_MAPGEO_MEMBER")
        raw = archive.read("MAPGEO2010_SIRGAS.txt")
    original = np.loadtxt(io.BytesIO(raw)).reshape(492, 540, 3)
    step = 1 / 12
    affine = Affine(step, 0, -75, 0, -step, 6)
    expected_longitude = 285 + (np.arange(540) + 0.5) * step
    expected_latitude = 6 - (np.arange(492) + 0.5) * step
    require(
        np.max(np.abs(original[:, :, 0] - expected_longitude)) < 1e-7
        and np.max(np.abs(original[:, :, 1] - expected_latitude[:, None])) < 1e-7,
        "MAPGEO_GRID_COORDINATE_ORDER_DRIFT",
    )
    require(np.array_equal(original[:, :, 2], isg), "MAPGEO_REPRESENTATIONS_DISAGREE")
    return isg, original[:, :, 2], affine, digest(raw)


def interpolation_window(bounds, affine, width, height):
    left, bottom, right, top = bounds
    inverse = ~affine
    u0, v0 = inverse * (left, top)
    u1, v1 = inverse * (right, bottom)
    c0, c1 = floor(u0 - 0.5), floor(u1 - 0.5) + 2
    r0, r1 = floor(v0 - 0.5), floor(v1 - 0.5) + 2
    require(0 <= c0 < c1 <= width and 0 <= r0 < r1 <= height, "OUTSIDE_GEOID_GRID_SUPPORT")
    return c0, r0, c1, r1


def bilinear_at(data, u, v):
    c, r = floor(u), floor(v)
    dx, dy = u - c, v - r
    return float(
        (1 - dy) * ((1 - dx) * data[r, c] + dx * data[r, c + 1])
        + dy * ((1 - dx) * data[r + 1, c] + dx * data[r + 1, c + 1])
    )


def operation_evidence():
    import pyproj
    from pyproj.crs.coordinate_operation import CoordinateOperation
    from pyproj.transformer import AreaOfInterest, TransformerGroup

    require(
        not pyproj.network.is_network_enabled()
        and Path(pyproj.datadir.get_data_dir()) / "proj.db" == PROJ_DB,
        "OFFLINE_PROJ_DB_REQUIRED",
    )
    op = CoordinateOperation.from_epsg(15894)
    group = TransformerGroup(
        4989,
        4979,
        always_xy=True,
        allow_ballpark=False,
        area_of_interest=AreaOfInterest(-41.1, -21.1, -40.7, -20.6),
    )
    require(len(group.transformers) == 1, "REVIEW_NEW_EPSG_FRAME_CANDIDATES")
    candidate = group.transformers[0]
    egm = CoordinateOperation.from_epsg(3858)
    return {
        "software": {
            "pyproj": pyproj.__version__,
            "PROJ": pyproj.proj_version_str,
            "EPSG": pyproj.database.get_database_metadata("EPSG.VERSION"),
        },
        "source_3d_crs": "EPSG:4989 SIRGAS 2000 / GRS80",
        "target_3d_crs": "EPSG:4979 WGS 84 ensemble",
        "source_frame_reference_epoch": "SIRGAS2000 reference epoch 2000.4",
        "mapes_observation_epoch": "2012–2015 campaign, release-specific coordinate epochs pending",
        "target_wgs84_realization_and_epoch": None,
        "candidate": {
            "id": "EPSG:15894",
            "name": op.name,
            "method": op.method_name,
            "accuracy_m": op.accuracy,
            "definition": op.to_json_dict(),
            "proj_3d_candidate_pipeline": candidate.definition,
            "proj_3d_candidate_accuracy_m": candidate.accuracy,
            "note": "EPSG 2D-domain approximation. PROJ promotes it to a noop.",
        },
        "approved_3d_bridge": False,
        "bridge_status": "NO_ACCEPTED_REALIZATION_AWARE_3D_OPERATION",
        "destination": {
            "crs": "EPSG:3855",
            "operation": "EPSG:3858",
            "accuracy_m": egm.accuracy,
            "definition": egm.to_json_dict(),
        },
    }


def validate_components(inputs, plan):
    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import Window

    registered = plan["validation_preregistration"]
    require(
        registered["core_origins_epsg31984_m"] == [list(row) for row in inputs["cores"]]
        and registered["numerical_tolerance_m"] == TOLERANCE_M
        and registered["synthetic_ellipsoidal_height_m"] == 100.0,
        "VALIDATION_PREREGISTRATION_DRIFT",
    )
    isg, original, src_affine, member_sha = mapgeo_grids()
    unproject = Transformer.from_crs(31984, 4674, always_xy=True, allow_ballpark=False)
    # This sub-operation treats lon/lat as synthetic WGS84 inputs. It never converts MAPES heights.
    path = artifact_path("egm2008")
    pipeline = (
        "+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad "
        f"+step +proj=vgridshift +grids={path.as_posix()} +multiplier=-1 "
        "+step +proj=unitconvert +xy_in=rad +xy_out=deg"
    )
    vertical = Transformer.from_pipeline(pipeline)
    results = []
    with rasterio.open(path, "r") as dst:
        tags = dst.tags()
        require(
            tags["target_crs_epsg_code"] == "3855"
            and tags["TYPE"] == "VERTICAL_OFFSET_GEOGRAPHIC_TO_VERTICAL"
            and tags["AREA_OR_POINT"] == "Point"
            and dst.units == ("metre",)
            and dst.res == (1 / 24, 1 / 24),
            "EGM2008_GRID_METADATA_DRIFT",
        )
        for x, y in inputs["cores"]:
            bounds = unproject.transform_bounds(x, y, x + 6400, y + 6400, densify_pts=21)
            sc0, sr0, sc1, sr1 = interpolation_window(bounds, src_affine, 540, 492)
            source_support = isg[sr0:sr1, sc0:sc1]
            require(
                np.isfinite(source_support).all() and (source_support != -9999).all(),
                "MAPGEO_CORE_GRID_NODATA",
            )
            tc0, tr0, tc1, tr1 = interpolation_window(bounds, dst.transform, dst.width, dst.height)
            target_support = dst.read(
                1,
                window=Window(tc0, tr0, tc1 - tc0, tr1 - tr0),
                masked=True,
            )
            require(
                not np.ma.getmaskarray(target_support).any()
                and np.isfinite(target_support.data).all(),
                "EGM2008_CORE_GRID_NODATA",
            )
            lon, lat = unproject.transform(x + 3200, y + 3200, errcheck=True)
            u, v = ~src_affine * (lon, lat)
            source_n = bilinear_at(isg, u - 0.5, v - 0.5)
            source_n_original = bilinear_at(original, u - 0.5, v - 0.5)
            u, v = ~dst.transform * (lon, lat)
            target_n = bilinear_at(
                target_support.data.astype("float64"),
                u - 0.5 - tc0,
                v - 0.5 - tr0,
            )
            _, _, computed = vertical.transform(lon, lat, 100.0, errcheck=True)
            difference = abs(computed - to_gravity_height(100.0, target_n))
            require(
                abs(source_n - source_n_original) <= TOLERANCE_M and difference <= TOLERANCE_M,
                "NUMERICAL_GEOID_COMPONENT_VALIDATION_FAILED",
            )
            results.append(
                {
                    "core_origin_epsg31984_m": [x, y],
                    "dense_boundary_bounds_lon_lat": list(bounds),
                    "center_lon_lat": [lon, lat],
                    "mapgeo2010_N_m": source_n,
                    "mapgeo_original_N_m": source_n_original,
                    "egm2008_N_m_at_synthetic_wgs84_point": target_n,
                    "egm2008_H_m_for_synthetic_h_100": computed,
                    "egm2008_manual_vs_proj_abs_difference_m": difference,
                    "both_geoid_grids_have_valid_interpolation_support": True,
                }
            )
    return {
        "preregistration": registered,
        "all_eight_cores_within_both_geoid_grid_domains": len(results) == 8,
        "approved_3d_frame_domain": None,
        "model_domain_coordinate_method": (
            "Inverse EPSG:31984 UTM to SIRGAS2000 longitude/latitude. EGM2008 uses these "
            "numbers only as synthetic WGS84 inputs, without asserting frame equivalence."
        ),
        "mapgeo_original_member_sha256": member_sha,
        "mapgeo_original_and_isg_nodes_exactly_equal": int(isg.size),
        "egm2008_grid_tags": tags,
        "egm2008_component_pipeline": pipeline,
        "max_egm2008_component_difference_m": max(
            row["egm2008_manual_vs_proj_abs_difference_m"] for row in results
        ),
        "core_results": results,
        "geoid_component_validation": "PASS",
        "full_target_transform_validation": "NOT_RUN_NO_L3_OR_APPROVED_3D_BRIDGE",
        "station_or_online_calculator_used": False,
        "terrain_elevations_compared": False,
    }


def inventory(inputs, plan, validation, operation):
    return {
        "artifacts": {
            key: {**row, "receipt": inputs["receipts"][artifact_path(key)]}
            for key, row in plan["artifacts"].items()
        },
        "mapgeo2010": {
            "status": "AUTHENTICATED_AUTHOR_DEPOSITED_V1_0",
            "doi": "10.5880/isg.2010.002",
            "grid_resolution_arcmin": 5,
            "extent_reference": "GRS80 / SIRGAS2000, lon/lat, metre undulations",
            "original_member": "MAPGEO2010_SIRGAS.txt",
            "original_member_sha256": validation["mapgeo_original_member_sha256"],
            "interpolation": "Bilinear, used by the authors in 2012 validation",
            "version_history": "v1.0 Jun 2010; v1.1 Feb 2015 removed SAD69 options/grid",
            "exact_mapes_executable_build": None,
            "historical_ibge_download_search": IBGE_FTP,
            "zero_degree_term": "Published grid already incorporates the -0.41 m convention.",
            "tide": "Tide-free model per authors §4; ISG header leaves tide unspecified.",
            "authority_urls": [ISG + "brazil2010_g.html", MAPGEO_PAPER, IBGE_MODEL],
        },
        "egm2008": {
            "status": "AUTHENTICATED_NGA_DERIVED_PROJ_GRID",
            "model_id": "NGA EGM2008 / PROJ us_nga_egm08_25.tif",
            "vertical_crs": "EPSG:3855",
            "operation": "EPSG:3858",
            "resolution_arcmin": 2.5,
            "published_sha256": OBSERVED_SHA["egm2008"],
            "published_checksum_source": "https://cdn.proj.org/files.geojson",
            "tide": "EPSG:3858 lists the WGS84 TideFree NGA source grid.",
            "authorities": [NGA, PROJ_README, EPSG_REGISTRY],
        },
        "epsg_proj": {
            **operation,
            "proj_db_path": PROJ_DB.as_posix(),
            "proj_db_receipt": inputs["receipts"][PROJ_DB],
        },
    }


def uncertainty():
    return {
        "status": "OPEN_NOT_STATISTICALLY_COMPOSABLE",
        "combined_uncertainty_m": None,
        "components": [
            {
                "term": "MAPES GNSS control",
                "value_m": 0.5,
                "kind": "Required absolute accuracy",
                "scope": "Geometric GNSS height, technical reference p. 14; not a variance.",
            },
            {
                "term": "Original MAPES MDT",
                "value_m": 1.6,
                "kind": "Reported upper RMSE",
                "scope": "Original orthometric control check, p. 23; not the 2026 derivative.",
            },
            {
                "term": "MAPGEO2010",
                "value_m": 0.28,
                "kind": "Published national GPS/leveling RMS",
                "scope": "Model validation, not a local independent uncertainty estimate.",
            },
            {
                "term": "Source realization, tide and sign",
                "value_m": None,
                "kind": "Unresolved",
                "scope": "Potential systematic error; no documented source-release binding.",
            },
            {
                "term": "SIRGAS2000 to WGS84",
                "value_m": 1.0,
                "kind": "EPSG:15894 nominal accuracy",
                "scope": "2D-domain approximation, no defensible 3D-height bound.",
            },
            {
                "term": "EGM2008 grid",
                "value_m": 1.0,
                "kind": "EPSG:3858 operation metadata",
                "scope": "Not a locally measured or statistically independent geoid uncertainty.",
            },
            {
                "term": "Geoid interpolation",
                "value_m": TOLERANCE_M,
                "kind": "Numerical tolerance only",
                "scope": "Cross-implementation reproduction; "
                "interpolation model error remains open.",
            },
            {
                "term": "2026 DTM generation",
                "value_m": None,
                "kind": "Unresolved",
                "scope": "Exact delivery validation and interpolation uncertainty unavailable.",
            },
        ],
    }


def collect(inputs, plan):
    lineage = native_lineage()
    op = operation_evidence()
    validation = validate_components(inputs, plan)
    models = inventory(inputs, plan, validation, op)
    survey = lineage["survey_reference"]
    vertical_grade = grade({"native_vertical_reference": None, "lineage": "L2"})
    contract = {
        "status": "BLOCKED_HYPOTHESIS_ONLY",
        "native_m": True,
        "fathom_scale_and_rounding_applied": False,
        "empirical_fit": False,
        "target_vertical_crs": "EPSG:3855",
        "exact_target_native_vertical_reference": None,
        "steps": [
            {
                "input": "EPSG:31984 x/y",
                "output": "EPSG:4674 lon/lat",
                "model": "Inverse SIRGAS2000 UTM zone 24S; horizontal grid query only",
                "component_reproducible": True,
            },
            {
                "input": "H_MAPGEO2010, if authenticated",
                "output": "EPSG:4989 h",
                "model": "Author-deposited MAPGEO2010 v1.0, candidate for historical processing",
                "formula": "h = H + N; N is geoid above ellipsoid",
                "component_reproducible": True,
                "source_binding_resolved": False,
                "artifact_sha256": OBSERVED_SHA["mapgeo_isg"],
            },
            {
                "input": "EPSG:4989",
                "output": "EPSG:4979",
                "model": "No accepted 3D operation",
                "component_reproducible": False,
                "candidate_id": "EPSG:15894",
            },
            {
                "input": "EPSG:4979 h",
                "output": "EPSG:3855 H",
                "model": "EPSG:3858, NGA-derived PROJ 2.5 arcmin grid",
                "formula": "H = h - N",
                "component_reproducible": True,
                "artifact_sha256": OBSERVED_SHA["egm2008"],
            },
        ],
        "sign_evidence": {
            "ibge_convention": "H = h - N",
            "mapes_report": "PDF p. 23 says 'somando' without defining the signed correction.",
            "exact_source_direction_and_sign": "UNRESOLVED",
        },
        "tide": {
            "mapgeo2010_model": "TIDE_FREE_PER_AUTHORS",
            "source_height_realization": "UNRESOLVED",
            "egm2008_model": "TIDE_FREE_SOURCE_FOR_EPSG_3858",
            "compatibility": "UNRESOLVED_FOR_EXACT_DELIVERY",
        },
        "end_to_end_executable": False,
        "blockers": [
            "Exact GeoBases South raster vertical lineage below L3.",
            "Confirm source sign, adjustment, height type, tide and MAPGEO2010 build.",
            "Qualify a realization-aware SIRGAS2000 to WGS84 3D operation and uncertainty.",
        ],
    }
    decision = {
        "M3_R8_STATUS": "BLOCKED_SOURCE_VERTICAL_LINEAGE",
        "BASELINE_HEAD": HEAD,
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "M3_R4_MIGRATION_CONTRACT_SHA256": inputs["hashes"][r4.MIGRATION],
        "M3_R5_RESULT_SHA256": r5.RESULT_SHA,
        "M3_R6_RESULT_SHA256": inputs["r6_sha"],
        "M3_R7_RESULT_SHA256": inputs["r7_sha"],
        "R7_SCENARIO_SEALED_ID": inputs["scenario"],
        "R8_REQUEST_SCENARIO_ALIAS": "E2_GEOBASES_ES_SUL",
        "M3_PRIMARY_BASE_TERRAIN": "FABDEM_V1_2",
        "DEPLOYMENT_INPUT_MATCH": False,
        "TARGET_SOURCE_ID": TARGET_ID,
        "TARGET_SOURCE_PRODUCT": lineage["source"]["title"],
        "TARGET_SOURCE_RESOLUTION_M": 5.0,
        "TARGET_SOURCE_HORIZONTAL_CRS": "EPSG:31984",
        "TARGET_SOURCE_PHYSICAL_UNIT": "metres (catalog)",
        "TARGET_SOURCE_LICENSE": "Public Domain",
        "GEOBASES_RESEARCH_TRAINING_LICENSE_STATUS": RESEARCH_REUSE,
        "MAPES_TECHNICAL_REFERENCE_AUTHENTICATED": True,
        "MAPES_SURVEY_VERTICAL_REFERENCE": survey["vertical_reference"],
        "MAPES_SURVEY_HEIGHT_TYPE": survey["height_type_terminology"],
        "MAPES_SURVEY_VERTICAL_GRADE": "V1",
        "MAPES_VERTICAL_MODEL": "MAPGEO2010",
        "MAPES_VERTICAL_MODEL_VERSION": "v1.0 recovered; exact MAPES build unconfirmed",
        "MAPGEO2010_ARTIFACT_STATUS": models["mapgeo2010"]["status"],
        "MAPGEO2010_ARTIFACT_SHA256": OBSERVED_SHA["mapgeo_isg"],
        "GEOBASES_5M_VERTICAL_LINEAGE_GRADE": lineage["lineage_grade"],
        "GEOBASES_NATIVE_VERTICAL_GRADE": vertical_grade,
        "SIRGAS2000_TO_WGS84_BRIDGE_STATUS": op["bridge_status"],
        "EGM2008_MODEL_STATUS": models["egm2008"]["status"],
        "EGM2008_MODEL_ID": models["egm2008"]["model_id"],
        "EGM2008_MODEL_SHA256": OBSERVED_SHA["egm2008"],
        "TIDE_SYSTEM_COMPATIBILITY_STATUS": contract["tide"]["compatibility"],
        "VERTICAL_TRANSFORM_FORMULA_STATUS": contract["status"],
        "VERTICAL_TRANSFORM_EXECUTABLE": False,
        "VERTICAL_TRANSFORM_VALIDATION_STATUS": validation["full_target_transform_validation"],
        "VERTICAL_TRANSFORM_UNCERTAINTY_STATUS": "OPEN_NOT_STATISTICALLY_COMPOSABLE",
        "GEOBASES_EGM2008_COMPATIBILITY": "PARTIAL",
        "MAPES_TO_EGM2008_TRANSFORM_CONTRACT_SHA256": digest(encode(contract)),
        "R7_FROZEN_CORE_COUNT": 8,
        "ALL_R7_CORES_WITHIN_MODEL_DOMAIN": validation[
            "all_eight_cores_within_both_geoid_grid_domains"
        ],
        "NEW_FABDEM_DOWNLOADS": 0,
        "NEW_FABDEM_EXTRACTIONS": 0,
        "TARGET_RASTER_DOWNLOADS": 0,
        "SENTINEL_DOWNLOADS": 0,
        "SENTINEL_JOINT_VALIDITY": "UNMEASURED_FOR_EIGHT_REAL_CORES",
        "GEOBASES_TARGET_VALID_FRACTION": None,
        **r5.LOCKS,
        "NEXT_STAGE": "S02_I16A_M3_GEOBASES_PROVIDER_VERTICAL_LINEAGE_EVIDENCE",
    }
    return {
        LINEAGE: lineage,
        MODELS: models,
        CONTRACT: contract,
        VALIDATION: validation,
        BUDGET: uncertainty(),
        RECEIPT: plan,
    }, decision


def seal_run(out, receipts, artifacts, decision):
    require(not out.exists() and set(artifacts) == ARTIFACTS, "R8_OUTPUT_STATE")
    files = {name: encode(value) for name, value in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_target_vertical_reference_resolution.v1",
            "inputs": r5.seal_inputs(receipts),
            "artifacts": {name: r5.file_seal(data) for name, data in files.items()},
            "decision": decision,
        }
    )
    decision = {**decision, RESULT_KEY: digest(manifest)}
    files.update({"result_manifest.json": manifest, "decision.json": encode(decision)})
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        pending = Path(staging) / out.name
        pending.mkdir()
        for name, data in files.items():
            (pending / name).write_bytes(data)
        r4.check_preserved(receipts)
        authenticate_head()
        pending.rename(out)
    return decision


def verify_run(out, receipts, *, expected_sha=RESULT_SHA):
    names = ARTIFACTS | {"result_manifest.json", "decision.json"}
    require({path.name for path in out.iterdir()} == names, "R8_OUTPUT_FILE_SET_DRIFT")
    sealed = {out / name: r1.receipt(r3.safe_path(out / name)) for name in names}

    def read(name):
        path = out / name
        data = r3.safe_path(path).read_bytes()
        require(digest(data) == sealed[path]["sha256"], "R8_FILE_CHANGED_DURING_READ")
        return json.loads(data)

    manifest = read("result_manifest.json")
    decision = read("decision.json")
    sha = sealed[out / "result_manifest.json"]["sha256"]
    require(sha == expected_sha, "R8_RESULT_HASH_DRIFT")
    require(
        manifest["schema"] == "m3_target_vertical_reference_resolution.v1"
        and decision == {**manifest["decision"], RESULT_KEY: sha}
        and decision["BASELINE_HEAD"] == HEAD
        and decision["MAPES_TO_EGM2008_TRANSFORM_CONTRACT_SHA256"]
        == sealed[out / CONTRACT]["sha256"],
        "R8_RESULT_DRIFT",
    )
    require(manifest["inputs"] == r5.seal_inputs(receipts), "R8_INPUT_CLOSURE_DRIFT")
    require(
        manifest["artifacts"]
        == {
            name: {key: sealed[out / name][key] for key in ("bytes", "sha256")}
            for name in ARTIFACTS
        },
        "R8_ARTIFACT_SEAL_DRIFT",
    )
    model_audit = read(MODELS)
    for key, item in model_audit["artifacts"].items():
        require(item["receipt"] == receipts[artifact_path(key)], "GEODETIC_FILE_RECEIPT_DRIFT")
    require(
        model_audit["epsg_proj"]["proj_db_receipt"] == receipts[PROJ_DB],
        "EPSG_PROJ_DATABASE_RECEIPT_DRIFT",
    )
    r4.check_preserved({**receipts, **sealed})
    authenticate_head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        **dict.fromkeys(
            (
                "WEB_REQUESTS",
                "DOWNLOADS",
                "NEW_GEODETIC_ARTIFACT_DOWNLOADS",
                "TARGET_DOWNLOADS",
                "FABDEM_EXTRACTIONS",
                "SENTINEL_DOWNLOADS",
                "RASTER_REPROCESSING",
                "MODEL_FORWARDS",
                "TRAINING_STEPS",
                "PEC_READS",
                "I15_READS",
                "M3_CONFIRM_SCIENTIFIC_READS",
                "SOURCE_MUTATIONS",
            ),
            0,
        ),
        "sealed_artifact_count": len(sealed),
        "authenticated_entry_count": len(receipts),
        "hash_preserved": True,
        "size_preserved": True,
        "mtime_preserved": True,
        "M3_R8_STATUS": decision["M3_R8_STATUS"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Verify existing seals offline.")
    args = parser.parse_args()
    try:
        out = r3.safe_path(OUT)
        require(out.is_dir() if args.verify else not out.exists(), "WRONG_OUTPUT_STATE")
        inputs = authenticate()
        if args.verify:
            geodetic_receipts(inputs["receipts"])
            result = verify_run(out, inputs["receipts"])
        else:
            plan = acquire_geodetic(inputs)
            geodetic_receipts(inputs["receipts"])
            artifacts, decision = collect(inputs, plan)
            result = seal_run(out, inputs["receipts"], artifacts, decision)
        print(encode(result).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(
            json.dumps({"M3_R8_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
