"""Seal the directed R6 target delivery, datum and coverage investigation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import requalify_sr_m3_target_sources as r5  # noqa: E402

r0, r1, r3, r4 = r5.r0, r5.r1, r5.r3, r5.r4
require, encode, digest = r5.require, r5.encode, r5.digest
HEAD = "abaa89b723c01ad2019a5afeb30e03d556c76cfb"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R6-target-source-blocker-resolution/run01"
DATA = r4.r2.DATA / "S02-I16A-M3-R6"
RESULT_KEY = "M3_TARGET_SOURCE_BLOCKER_RESOLUTION_RESULT_SHA256"
RESULT_SHA = "6e38e28c166bb685720936e2be5f095b85e278dc904c7f7792fd1d56bfa21916"
ARTIFACTS = (
    "target_source_blocker_matrix.json",
    "sigsc_target_source_resolution.json",
    "target_vertical_reference_resolution.json",
    "directed_alternative_source_audit.json",
    "authenticated_target_coverage_audit.json",
    "resolved_target_group_feasibility.json",
)
SIGSC = "https://sigsc.sc.gov.br"
SIGSC_METADATA = SIGSC + "/1_Metadados_Matriciais_v1.pdf"
SIGSC_NOTE = (
    SIGSC + "/3_Nota_Explicativa_Metodologia%20de%20Consolidacao_do_Aerolavantamento-SC_v1.pdf"
)
SIGSC_WCS = (
    SIGSC + "/sigserver/SIGSC/wcs?service=WCS&version=2.0.1"
    "&request=DescribeCoverage&coverageId=SIGSC__MDT-2012"
)
GEOLAB = "https://geolab.faed.udesc.br/index.php/downloads/download-mdt"
TCE = "https://consulta.tce.sc.gov.br/RelatoriosDecisao/Voto/3356198.HTM"
MPSC = "https://www.mpsc.mp.br/documents/d/guest/i-parecer-2021-001-cme-etsa"
IBGE = "https://www.ibge.gov.br/geociencias/"
MID = IBGE + "cartas-e-mapas/folhas-topograficas/31409-mapa-indice-digital.html"
MID_ZIP = (
    "https://geoftp.ibge.gov.br/cartas_e_mapas/mapa_indice_digital/"
    "mapa_indice_digital_5ed_2021/mapa_indice_digital_5ed_2021.zip"
)
HGEO = (
    IBGE + "modelos-digitais-de-superficie/modelos-digitais-de-superficie/"
    "31283-hgeohnor2020-modeloconversaoaltitudesgeometricasgnss-datumverticalsgb.html"
)
REALT = (
    IBGE + "informacoes-sobre-posicionamento-geodesico/rede-geodesica/16283-rede-altimetrica.html"
)
BLUMENAU = "https://geo.blumenau.sc.gov.br"
MUNICIPAL_INDEX = BLUMENAU + "/server/rest/services/voo/Articulacao_5000_2022/MapServer/0"
BLUMENAU_ID = "SG-22-Z-B-IV-2-NE-E-III"
BLUMENAU_ARCHIVE_SHA = "22e5fd0848e7d85fd6fce6e2bfe456e6758bbfeef5957d88bfce01dbf7f191dc"
BLUMENAU_RASTER_SHA = "e46992a2d4b45bf25e6c12fc4464c50bbea7a0f4c43c7183d9cec9eef5a68dab"
MID_ZIP_SHA = "1712286d12c851ba175baf0d480f60690b492b9feb3130d21e808161daf4e37d"
MAPES = "https://geobases.es.gov.br/links-para-mapes1215"
MAPES_DTM = (
    "https://ide.geobases.es.gov.br/layers/mapes-2012-2015-mdt-es-sul-5m-epsg_31984:"
    "geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail"
)
PE3D = "https://www.srhs.pe.gov.br/programas-acoes/pe3d"
GEOSAMPA = (
    "https://download.geosampa.prefeitura.sp.gov.br/PaginasPublicas/"
    "downloadArquivo.aspx?arq=tutorial_mapa.pdf&arqTipo=TUTORIAL&orig=DownloadTutorial"
)
SIGSC_METADATA_FIELDS = {
    "product": "Modelo Digital do Terreno do Estado de Santa Catarina",
    "survey": "2010–2012 statewide aerophotogrammetry",
    "publication": "2016-05-20",
    "horizontal_crs": "EPSG:31982",
    "terrain": "BARE_EARTH_DTM",
    "resolution_m": 1.0,
    "published_altimetric_precision_m": 1.0,
    "format": "TIFF",
    "index_scale": "1:50,000",
}
BRIDGE_FIELDS = (
    "source_vertical_reference",
    "source_realization",
    "height_type",
    "horizontal_reference",
    "frame_transformation",
    "ellipsoid",
    "source_separation_model",
    "egm2008_model",
    "tide_system_compatibility",
    "sign_convention",
    "units",
    "interpolation",
    "model_versions",
    "grid_sha256",
    "formula",
    "direction",
    "domain",
    "uncertainty",
    "independent_validation",
)


def authenticate_head():
    git = r0.git
    require(git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "INDEX_CHANGED")


def authenticate():
    """Authenticate R5 and its exact input closure without calling historical HEAD guards."""
    authenticate_head()
    receipts = {}

    def seal(path, sha=None):
        path = r3.safe_path(path)
        info = r1.receipt(path)
        require(sha is None or info["sha256"] == sha, f"SHA_MISMATCH: {path.name}")
        receipts[path] = info
        return info

    def read(path, sha=None):
        if path not in receipts or sha is not None:
            seal(path, sha)
        data = r3.safe_path(path).read_bytes()
        require(digest(data) == receipts[path]["sha256"], f"INPUT_CHANGED_DURING_READ: {path.name}")
        return json.loads(data)

    r5_manifest = read(r5.OUT / "result_manifest.json", r5.RESULT_SHA)
    prior = read(r5.OUT / "decision.json")
    require(prior == {**r5_manifest["decision"], r5.RESULT_KEY: r5.RESULT_SHA}, "R5_DECISION_DRIFT")
    require(
        prior["M3_R5_STATUS"] == "BLOCKED_MULTIPLE_CONSTRAINTS"
        and prior["INDEPENDENT_ELIGIBLE_GROUP_COUNT"] == 0
        and all(not prior[f"{role}_FEASIBLE"] for role in ("TRAIN", "DEV", "CONFIRM")),
        "WRONG_R5_STATE",
    )
    require(set(r5_manifest["artifacts"]) == set(r5.ARTIFACTS), "R5_ARTIFACT_SET_DRIFT")
    r5_artifacts = {}
    for name, expected in r5_manifest["artifacts"].items():
        path = r5.OUT / name
        r5_artifacts[name] = read(path, expected["sha256"])
        require(receipts[path]["bytes"] == expected["bytes"], "R5_ARTIFACT_SIZE_DRIFT")
    r4_receipt = read(r4.OUT / "decision.json", r5.R4_DECISION_SHA)
    hashes = {name: r4_receipt[f"{Path(name).stem.upper()}_SHA256"] for name in r5.R4_HASHES}
    require(hashes == prior["M3_R4_CONTRACT_SHA256_BY_FILENAME"], "R4_CONTRACT_HASH_CHAIN_DRIFT")
    overlay, grid, provenance = (read(r4.OUT / name, sha) for name, sha in hashes.items())
    require(
        r4_receipt["M3_R4_STATUS"] == "PASS_DESIGN_ONLY"
        and r4_receipt["M3_PRIMARY_BASE_TERRAIN"] == "FABDEM_V1_2"
        and r4_receipt["FABDEM_PROVENANCE_GRADE"] == "B4_RESEARCH_BASE_FULLY_QUALIFIED"
        and r4_receipt["FABDEM_AUTHENTICATED_TILE_COUNT"] == 12
        and r4_receipt["FABDEM_VERTICAL_REFERENCE"] == "EGM2008"
        and r4_receipt["FABDEM_PHYSICAL_UNIT"] == "meters"
        and r4_receipt["DEPLOYMENT_INPUT_MATCH"] is False
        and grid["FABDEM_DECODE_SCALE"] == 1.0
        and grid["round_decimals"] is None
        and overlay["sentinel"]["minimum_pixelwise_joint_valid_percent"] == 95,
        "WRONG_R4_BASE",
    )
    design = read(r0.OUT / "m3_retraining_design.json", r1.DESIGN_SHA)
    require(design["decision"]["M3_R0_STATUS"] == "PASS_DESIGN_ONLY", "WRONG_R0_STATUS")
    for name in ("m3_data_requirements.json", "m3_selection_contract.json"):
        seal(r0.OUT / name, design["contracts_sha256"][name])
    r3_manifest = read(r3.OUT / "result_manifest.json", r3.RESULT_SHA)
    require(
        r3_manifest["decision"]["M3_R3_STATUS"] == "PASS_AUTHENTICATED_RESEARCH_BASE",
        "WRONG_R3_STATUS",
    )
    tiles = read(r3.OUT / r4.TILES, provenance["source_set"]["manifest_sha256"])
    scope = read(r3.OUT / r3.RECEIPT, provenance["source_set"]["scope_sha256"])
    r3.check_scope(scope)
    require(
        sorted(tile["tile_id"] for tile in tiles["tiles"])
        == provenance["source_set"]["tile_ids"]
        == scope["FABDEM_V12_INTERSECTING_TILE_IDS"]
        and len(tiles["tiles"]) == 12
        and set(tiles["archives"]) == set(r3.ARCHIVES),
        "WRONG_FABDEM_TILE_SET",
    )
    r1_manifest = read(r1.OUT / "result_manifest.json", r1.EXPECTED_RESULT_SHA)
    for name in r5.R1_ARTIFACTS:
        seal(r1.OUT / name, r1_manifest["artifacts"][name]["sha256"])
    for tile in tiles["tiles"]:
        path = r3.terrain_path(Path(tile["destination"]), r3.official_filename(tile["tile_id"]))
        require(path.name == tile["filename"], "WRONG_TILE_FILENAME")
        require(seal(path) == r3_manifest["files"][str(path)] == tile["file"], "R3_TILE_DRIFT")
    for name, archive in tiles["archives"].items():
        path = r3.terrain_path(Path(archive["source"]["destination"]), name)
        require(seal(path) == r3_manifest["files"][str(path)] == archive["file"], "R3_ZIP_DRIFT")
    for path in (r1.FATHOM, r0.ROOT / "models/deepdem_model.ckpt"):
        require(seal(path) == r3_manifest["inputs"][str(path)], "PRODUCTION_RECEIPT_DRIFT")
    closure = {path: info for path, info in receipts.items() if path.parent != r5.OUT}
    require(r5.seal_inputs(closure) == r5_manifest["inputs"], "R5_INPUT_CLOSURE_DRIFT")
    return {
        "receipts": receipts,
        "r4_hashes": hashes,
        "r5": prior,
        "r5_artifacts": r5_artifacts,
        "grid": grid,
        "tiles": tiles["tiles"],
        "splits": read(r0.OUT / "m3_data_requirements.json")["splits"],
        "footprints": read(r1.OUT / "source_footprints.geojson"),
        "sentinel_catalog": read(r1.OUT / "fathom_sentinel_overlap_audit.json")["catalog"],
    }


def vertical_grade(reference, *, authority=False, bridge=None, empirical_fit=False):
    require(not empirical_fit, "EMPIRICAL_VERTICAL_FIT_FORBIDDEN")
    if not authority or not reference or reference == "EPSG:31982":
        return "V0_UNRESOLVED"
    if not bridge:
        return "V1_DATUM_IDENTIFIED"
    if reference == "EGM2008" and all(
        bridge.get(key) for key in ("source_realization", "height_type", "units", "evidence")
    ):
        return "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY"
    if bridge.get("egm2008_model") and bridge.get("source_separation_model"):
        if all(bridge.get(key) for key in BRIDGE_FIELDS):
            return "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY"
        return "V2_TRANSFORM_PATH_IDENTIFIED"
    return "V1_DATUM_IDENTIFIED"


def license_grade(
    *, free_access=False, research_terms=False, training_terms=False, forbidden=False
):
    if forbidden:
        return "L4_INCOMPATIBLE"
    if training_terms:
        return "L3_RESEARCH_TRAINING_EXPLICIT"
    if research_terms:
        return "L2_RESEARCH_REUSE_SUPPORTED"
    return "L1_FREE_ACCESS_ONLY" if free_access else "L0_UNKNOWN"


def prescreen(overlap_m2, meters, terrain, access):
    return overlap_m2 > 0 and meters is not None and 0 < meters <= 10 and terrain and access


def eligible_group(evidence):
    return (
        evidence["footprint_kind"] == "AUTHENTICATED_RASTER_VALID_COVERAGE"
        and evidence["vertical_grade"] == "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY"
        and evidence["license_grade"]
        in {"L2_RESEARCH_REUSE_SUPPORTED", "L3_RESEARCH_TRAINING_EXPLICIT"}
        and evidence["sufficient_contiguous_area"]
        and r5.meets_support(evidence["fabdem_fraction"])
        and r5.meets_support(evidence["sentinel_fraction"])
    )


def public_bytes(url, *, limit=2_000_000):
    with urlopen(
        Request(url, headers={"User-Agent": "M3-R6 official metadata audit"}), timeout=25
    ) as response:
        data = response.read(limit + 1)
    require(len(data) <= limit, "PUBLIC_METADATA_SIZE_LIMIT")
    return data


def base_footprint(tiles):
    from affine import Affine
    from shapely.geometry import box
    from shapely.ops import unary_union

    boxes = []
    for tile in tiles:
        raster = tile["raster"]
        affine = Affine(*raster["transform"])
        left, top = affine * (0, 0)
        right, bottom = affine * (raster["width"], raster["height"])
        boxes.append(box(left, bottom, right, top))
    return unary_union(boxes)


def area_m2(geometry):
    return r5.project(geometry, "EPSG:4326", "EPSG:6933").area


def nominal_sheets(index_zip, clip):
    """Use actual IBGE index IDs. This index has no SIGSC delivery or pixel-validity claims."""
    from shapely import from_wkb

    with index_zip.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    require(sha == MID_ZIP_SHA, "IBGE_NOMINAL_INDEX_HASH_CHANGED")
    with TemporaryDirectory() as scratch, ZipFile(index_zip) as archive:
        names = archive.namelist()
        require(names == ["mapa_indice_digital_v2021.gpkg"], "UNEXPECTED_IBGE_ARCHIVE")
        path = Path(archive.extract(names[0], scratch))
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            sheets = {}
            for table in (
                "Folhas Topográficas Editoradas_50k",
                "Folhas Topográficas Fotolitos_50k",
                "Folhas Topográficas Vetoriais_50k",
            ):
                rows = db.execute(f'SELECT MI, "Indice de Nomenclatura", geom FROM "{table}"')
                for mi, name, data in rows:
                    if not name or not data:
                        continue
                    flags = (data[3] >> 1) & 7
                    geom = from_wkb(data[8 + (0, 32, 48, 48, 64)[flags] :])
                    if geom.intersection(clip).area > 0:
                        entry = sheets.setdefault(name, {"sheet_id": name, "mi": mi, "layers": []})
                        if table not in entry["layers"]:
                            entry["layers"].append(table)
    return {
        "source": MID_ZIP,
        "zip_sha256": sha,
        "kind": "IBGE_NOMINAL_50K_SHEETS_NOT_SIGSC_DELIVERY_INDEX",
        "selection": "Positive area in SC administrative extent and frozen native FABDEM footprint",
        "ids": sorted(sheets),
        "sheets": [sheets[key] for key in sorted(sheets)],
        "official_sigsc_downloadable_ids": None,
    }


def sigsc_audit(inputs, extent, index_zip):
    from xml.etree import ElementTree

    from shapely.geometry import shape

    public_page = public_bytes(SIGSC + "/download/")
    geolab_page = public_bytes(GEOLAB)
    metadata = public_bytes(SIGSC_WCS)
    xml = ElementTree.fromstring(metadata)
    sc = next(
        shape(row["geometry"])
        for row in inputs["footprints"]["features"]
        if row["properties"]["source_id"] == "SIGSC_MDT"
    )
    require(b"/download/oauth2/authorization/wso2" in public_page, "SIGSC_LOGIN_EVIDENCE_CHANGED")
    require(b"autenticado" in geolab_page.lower(), "GEOLAB_LOGIN_EVIDENCE_CHANGED")
    wcs_units = [item.get("code") for item in xml.findall(".//{*}uom")]
    wcs_fields = [item.get("name") for item in xml.findall(".//{*}field")]
    return {
        **SIGSC_METADATA_FIELDS,
        "family": "SIGSC_STATEWIDE",
        "authority": [
            {"level": "A1", "url": SIGSC_METADATA, "locator": "pages 6–7"},
            {"level": "A1", "url": SIGSC_NOTE, "locator": "Relatório de Produção Final, Engemap"},
            {"level": "A2", "url": TCE, "locator": "REP 09/00619694 / Concorrência 0010/2009"},
            {"level": "A3", "url": MPSC, "locator": "Parecer 1/2021, pp. 16, 31, 61"},
            {"level": "A1", "url": GEOLAB, "locator": "2026 adapted distribution"},
        ],
        "contract": "005/2010, SDS / Engemap-Hipparkhos, signed 2010-01-12",
        "production_report": (
            "Referenced by SIGSC and MPSC. Full technical report and control-point "
            "annexes not located in the consulted public records."
        ),
        "provider_delivery_status": "BLOCKED_AUTHENTICATED_SHEET_SELECTOR",
        "public_selector": {"url": SIGSC + "/download/", "sha256": digest(public_page)},
        "geolab_selector": {"url": GEOLAB, "sha256": digest(geolab_page)},
        "wcs": {
            "url": SIGSC_WCS,
            "sha256": digest(metadata),
            "fields": wcs_fields,
            "units": wcs_units,
            "status": "SERVICE_DESCRIPTION_NOT_NATIVE_MDT_SHEET",
        },
        "nominal_index": nominal_sheets(index_zip, extent.intersection(sc)),
        "portal_access_status": "FREE_WITH_AUTHENTICATION",
        "dataset_license_status": "SCIENTIFIC_PURPOSE_STATED_NO_REUSE_TERMS_FOR_DELIVERY",
        "training_reuse_status": "UNCONFIRMED",
        "model_artifact_redistribution_status": "UNRESOLVED",
        "license_grade": license_grade(free_access=True),
        "real_tiff_ids": [],
        "authenticated_target_files": [],
        "vertical_units_file_encoding": None,
        "nodata": None,
    }


def municipal_sheet(extent):
    from shapely.geometry import Polygon, mapping

    query = urlencode(
        {
            "where": f"folha='{BLUMENAU_ID}'",
            "outFields": "folha,mdt_raster",
            "returnGeometry": "true",
            "outSR": "31982",
            "f": "json",
        }
    )
    url = f"{MUNICIPAL_INDEX}/query?{query}"
    raw = public_bytes(url)
    data = json.loads(raw)
    require(data["spatialReference"]["wkid"] == 31982, "WRONG_MUNICIPAL_SHEET_CRS")
    require(len(data["features"]) == 1, "AMBIGUOUS_MUNICIPAL_SHEET")
    feature = data["features"][0]
    attributes = feature["attributes"]
    uri = attributes["mdt_raster"]
    parsed = urlsplit(uri)
    filename = f"{BLUMENAU_ID}_MDT_raster.rar"
    require(
        attributes["folha"] == BLUMENAU_ID
        and parsed.scheme == "https"
        and parsed.netloc == "geo.blumenau.sc.gov.br"
        and parsed.path == f"/voo/{filename}"
        and not parsed.query
        and not parsed.fragment,
        "UNEXPECTED_OFFICIAL_MUNICIPAL_ARCHIVE",
    )
    rings = feature["geometry"]["rings"]
    require(len(rings) == 1, "UNEXPECTED_MUNICIPAL_SHEET_GEOMETRY")
    polygon = r5.project(Polygon(rings[0]), "EPSG:31982", "EPSG:4326")
    overlap = area_m2(polygon.intersection(extent))
    # The 1:5,000 LiDAR MDT is a plausible <=10 m source. Native spacing is read from the TIFF.
    require(overlap > 0, "MUNICIPAL_SHEET_OUTSIDE_FROZEN_DOMAIN")
    return {
        "sheet_id": BLUMENAU_ID,
        "official_index_url": url,
        "index_record_sha256": digest(raw),
        "official_archive": uri,
        "filename": filename,
        "nominal_sheet_wgs84": mapping(polygon),
        "nominal_overlap_m2": overlap,
    }


def sample_paths():
    directory = r3.safe_path(DATA / "other")
    return (
        directory / "blumenau_download_receipt.json",
        directory / f"{BLUMENAU_ID}_MDT_raster.rar",
        directory / "blumenau_sample.tif",
    )


def bounded_copy(source, destination, limit):
    count = 0
    while chunk := source.read(1_048_576):
        count += len(chunk)
        require(count <= limit, "BOUNDED_SAMPLE_SIZE_EXCEEDED")
        destination.write(chunk)
    return count


def acquire_municipal_sample(sheet, inputs):
    receipt, archive, raster = sample_paths()
    with urlopen(Request(sheet["official_archive"], method="HEAD"), timeout=25) as response:
        size = int(response.headers["Content-Length"])
        etag = response.headers["ETag"]
        require(response.url == sheet["official_archive"], "MUNICIPAL_ARCHIVE_REDIRECT")
    require(0 < size <= 25_000_000 and etag, "MUNICIPAL_ARCHIVE_PRECHECK_FAILED")
    plan = {
        **sheet,
        "head": HEAD,
        "r5_result_sha256": inputs["r5"][r5.RESULT_KEY],
        "r4_migration_sha256": inputs["r4_hashes"][r4.MIGRATION],
        "source_family": "BLUMENAU_MUNICIPAL_LIDAR_2022_2023",
        "purpose": "One technical municipal DTM sheet, not SIGSC statewide delivery",
        "destination": archive.as_posix(),
        "expected_count": 1,
        "expected_bytes": size,
        "etag": etag,
        "PEC_REFERENCE_VALUES_BLINDED": True,
        "I15_CLOSED": True,
        "M3_CONFIRM_SCIENTIFIC_READS": 0,
    }
    receipt.parent.mkdir(parents=True, exist_ok=True)
    if receipt.exists():
        require(r3.safe_path(receipt).read_bytes() == encode(plan), "MUNICIPAL_RECEIPT_DRIFT")
    else:
        with receipt.open("xb") as stream:
            stream.write(encode(plan))
    with TemporaryDirectory(dir=receipt.parent) as staging:
        staging = Path(staging)
        if not archive.exists():
            temp = staging / archive.name
            request = Request(sheet["official_archive"], headers={"If-Match": etag})
            with urlopen(request, timeout=30) as response, temp.open("xb") as stream:
                require(
                    response.url == sheet["official_archive"] and response.headers["ETag"] == etag,
                    "MUNICIPAL_OBJECT_CHANGED",
                )
                require(bounded_copy(response, stream, size) == size, "MUNICIPAL_ARCHIVE_TRUNCATED")
            temp.rename(archive)
        require(r3.safe_path(archive).stat().st_size == size, "MUNICIPAL_ARCHIVE_SIZE_CHANGED")
        members = subprocess.check_output(
            ["tar.exe", "-tf", str(archive)],
            text=True,
            encoding="utf-8",
            timeout=30,
        ).splitlines()
        tiffs = [name for name in members if name.lower().endswith((".tif", ".tiff"))]
        require(len(tiffs) == 1 and not tiffs[0].startswith("-"), "EXPECTED_ONE_MUNICIPAL_TIFF")
        if not raster.exists():
            temp = staging / raster.name
            with temp.open("xb") as stream:
                subprocess.run(
                    ["tar.exe", "-xOf", str(archive), "--", tiffs[0]],
                    stdout=stream,
                    check=True,
                    timeout=60,
                )
            require(0 < temp.stat().st_size <= 250_000_000, "MUNICIPAL_TIFF_SIZE_LIMIT")
            temp.rename(raster)
    sample_receipts(inputs["receipts"])
    return plan, tiffs[0], raster


def sample_receipts(receipts):
    receipt, archive, raster = sample_paths()
    receipts[receipt] = r1.receipt(r3.safe_path(receipt))
    for path, sha in ((archive, BLUMENAU_ARCHIVE_SHA), (raster, BLUMENAU_RASTER_SHA)):
        receipts[path] = r1.authenticated_file(r3.safe_path(path), sha)


def audit_raster(path, member, plan, inputs):
    import numpy as np
    import rasterio
    from rasterio.features import shapes
    from shapely.geometry import box, mapping, shape
    from shapely.ops import unary_union

    safe = r5.qualification_path(path, None, "technical_support")
    with rasterio.open(safe, "r") as dataset:
        require(
            dataset.driver == "GTiff"
            and dataset.count == 1
            and 0 < dataset.width * dataset.height <= 80_000_000
            and dataset.crs is not None
            and dataset.crs.is_projected,
            "UNSUPPORTED_MUNICIPAL_TIFF",
        )
        data = dataset.read(1, masked=True)
        mask = ~np.ma.getmaskarray(data) & np.isfinite(data.data)
        raster_crs = dataset.crs.to_string()
        footprint = box(*dataset.bounds)
        parts = [
            shape(geometry)
            for geometry, _ in shapes(
                mask.astype("uint8"),
                mask=mask,
                transform=dataset.transform,
                connectivity=4,
            )
        ]
        valid = unary_union(parts)
        report = {
            "sheet_id": plan["sheet_id"],
            "official_filename": member,
            "official_object": plan["official_archive"],
            "local_path": path.as_posix(),
            "file": inputs["receipts"][path],
            "driver": dataset.driver,
            "dtype": dataset.dtypes[0],
            "width": dataset.width,
            "height": dataset.height,
            "crs": raster_crs,
            "crs_wkt": dataset.crs.to_wkt(),
            "dataset_tags": dataset.tags(),
            "band_tags": dataset.tags(1),
            "transform": list(dataset.transform)[:6],
            "pixel_size": list(dataset.res),
            "nodata": dataset.nodata,
            "mask_flags": [flag.name for flag in dataset.mask_flag_enums[0]],
            "units": dataset.units[0],
            "scale": dataset.scales[0],
            "offset": dataset.offsets[0],
            "valid_pixels": int(mask.sum()),
            "total_pixels": mask.size,
            "valid_fraction": float(mask.mean()),
            "contiguous_valid_component_count": len(parts),
            "largest_valid_component_m2": max((part.area for part in parts), default=0),
            "min_max_for_technical_sanity": (
                [float(data.data[mask].min()), float(data.data[mask].max())] if mask.any() else None
            ),
        }
    footprint, valid = (r5.project(geom, raster_crs, "EPSG:4326") for geom in (footprint, valid))
    extent = base_footprint(inputs["tiles"])
    report.update(
        {
            "footprint_kind": "AUTHENTICATED_RASTER_VALID_COVERAGE",
            "footprint_wgs84": mapping(footprint),
            "valid_footprint_wgs84": mapping(valid),
            "footprint_area_m2": area_m2(footprint),
            "valid_area_m2": area_m2(valid),
            "fabdem_intersecting_footprint_area_m2": area_m2(footprint.intersection(extent)),
            "fabdem_intersecting_valid_area_m2": area_m2(valid.intersection(extent)),
        }
    )
    if valid.area > 0:
        with ExitStack() as stack:
            fabdem = r5.FabdemMask(inputs["tiles"], inputs["grid"], stack)
            report["fabdem"], report["sentinel"] = r5.probe_domain(
                {"id": "BLUMENAU_MDT_2022_2023", "horizontal_crs": raster_crs},
                valid,
                inputs["sentinel_catalog"],
                fabdem,
            )
    return report


def directed_alternatives(inputs, extent, sample):
    from shapely.geometry import box, shape

    footprints = {
        row["properties"]["source_id"]: shape(row["geometry"])
        for row in inputs["footprints"]["features"]
    }
    # Official MAPES technical-reference bounds, in the stated SIRGAS 2000 / UTM 24S.
    es = r5.project(box(190000, 7640000, 440000, 8030000), "EPSG:31984", "EPSG:4326")
    descriptions = [
        (
            "GEOBASES_ES_MAPES",
            es,
            "Official IEMA project envelope",
            [MAPES, MAPES_DTM],
            5.0,
            "CONTOUR_DERIVED_DTM",
            "PUBLIC_DOWNLOAD",
            "Public Domain in the exact 5 m layer catalog",
            "L2_RESEARCH_REUSE_SUPPORTED",
        ),
        (
            "PE3D_MDT",
            footprints["PE3D_MDT"],
            "IBGE state limit for official statewide program",
            [PE3D],
            None,
            "DTM_PROGRAM_RELEASE",
            "FREE_WITH_REGISTRATION",
            "Training terms for the raster not assessed after zero overlap",
            "L1_FREE_ACCESS_ONLY",
        ),
        (
            "GEOSAMPA_MDT",
            footprints["GEOSAMPA_LIDAR_2017"],
            "Publisher municipal survey envelope for 2017 acquisition",
            [GEOSAMPA],
            None,
            "MUNICIPAL_LIDAR_DTM",
            "MUNICIPAL_DOWNLOAD_PORTAL",
            "Raster terms unverified. GPLv3 in the LAZ catalog is specific to that product.",
            "L0_UNKNOWN",
        ),
    ]
    rows = {}
    for name, geom, kind, urls, meters, terrain, access, terms, grade in descriptions:
        overlap = area_m2(geom.intersection(extent))
        require(overlap == 0.0, f"DIRECTED_SCREEN_REQUIRES_REVIEW: {name}")
        rows[name] = {
            "authority_urls": urls,
            "footprint_evidence": kind,
            "overlap_m2": overlap,
            "native_resolution_m": meters,
            "terrain": terrain,
            "portal_access_status": access,
            "dataset_license_status": terms,
            "license_grade": grade,
            "training_reuse_status": "SUPPORTED_AT_CATALOG_LEVEL"
            if grade.startswith("L2")
            else "UNCONFIRMED",
            "model_artifact_redistribution_status": "UNRESOLVED",
            "vertical_grade": "V0_UNRESOLVED",
            "downloaded_target_files": 0,
            "status": "OUTSIDE_FROZEN_BASE_DOMAIN",
            "next_action": "Revisit only under a separate FABDEM base expansion design.",
        }
    rows["BLUMENAU_MDT_2022_2023"] = {
        "authority_urls": [BLUMENAU, MUNICIPAL_INDEX],
        "footprint_evidence": "Authenticated native TIFF valid pixels, one rural sheet",
        "overlap_m2": sample["fabdem_intersecting_valid_area_m2"],
        "native_resolution_m": max(sample["pixel_size"]),
        "terrain": "MUNICIPAL_LIDAR_DTM",
        "portal_access_status": "PUBLIC_DIRECT_DOWNLOAD",
        "dataset_license_status": "PUBLIC_ACCESS_NO_AUTHENTICATED_TRAINING_TERMS",
        "license_grade": "L1_FREE_ACCESS_ONLY",
        "training_reuse_status": "UNCONFIRMED",
        "model_artifact_redistribution_status": "UNRESOLVED",
        "vertical_grade": "V0_UNRESOLVED",
        "downloaded_target_files": 1,
        "status": "SHEET_AUTHENTICATED_GROUP_UNQUALIFIED",
        "next_action": "Obtain delivery datum, applicable reuse terms and multi-sheet extent.",
    }
    return rows


def vertical_audit(alternatives):
    sigsc_native = "Imbituba (family-level identification from MPSC)"
    bridge = {
        "source_vertical_reference": sigsc_native,
        "source_realization": None,
        "height_type": None,
        "horizontal_reference": "SIRGAS 2000 / UTM 22S",
        "ellipsoid": "GRS80 for SIRGAS 2000; WGS 84 for the PROJ EGM2008 operation",
        "source_separation_model": "IBGE hgeoHNOR2020, conditional on REALT-2018-compatible H^N",
        "egm2008_model": "NGA EGM2008 2.5 arc-minute, PROJ us_nga_egm08_25.tif",
        "tide_system_compatibility": None,
        "sign_convention": "IBGE H^N = h_SIRGAS - eta; NGA H_EGM2008 = h_WGS84 - N",
        "units": "metres",
        "interpolation": None,
        "model_versions": ["hgeoHNOR2020", "EGM2008 PROJ-data release 2020-01-24"],
        "grid_sha256": None,
        "formula": "h_SIRGAS = H^N_REALT2018 + eta; then H_EGM2008 = h_WGS84 - N",
        "direction": "Source physical heights through a validated 3D frame step to EGM2008",
        "domain": "Must be limited to valid regions of both grids and the validated realization.",
        "uncertainty": None,
        "independent_validation": None,
    }
    return {
        "SIGSC_STATEWIDE": {
            "native_vertical_reference": sigsc_native,
            "evidence": {"url": MPSC, "locator": "Parecer 1/2021, p. 31, Imagem 7"},
            "grade": vertical_grade(sigsc_native, authority=True),
            "delivery_vertical_reference": None,
            "realization": None,
            "height_type": None,
            "eligible": False,
            "bridge_hypothesis": bridge,
            "bridge_hypothesis_grade_if_source_is_realt2018": vertical_grade(
                sigsc_native,
                authority=True,
                bridge=bridge,
            ),
            "bridge_blockers": [
                "Bind the height type and adjustment to the exact issued TIFF.",
                "Obtain an authoritative pre-REALT-2018 to REALT-2018 step if applicable.",
                "Document SIRGAS/WGS84 3D frame and permanent-tide compatibility.",
                "Seal grids, interpolation, model uncertainty and independent benchmark checks.",
            ],
            "authorities": [HGEO, REALT, "https://cdn.proj.org/us_nga_README.txt"],
            "empirical_fit": False,
            "transform_executed": False,
        },
        **{
            name: {
                "grade": row["vertical_grade"],
                "eligible": False,
                "native_vertical_reference": None,
                "realization": None,
                "height_type": None,
                "empirical_fit": False,
                "transform_executed": False,
                "note": (
                    "GeoTIFF has only horizontal EPSG:31982 and metre band units."
                    if name == "BLUMENAU_MDT_2022_2023"
                    else "Stopped at the first geographic gate; exact raster datum "
                    "not authenticated."
                ),
            }
            for name, row in alternatives.items()
        },
    }


def geographical_independence(left, right):
    from shapely.geometry import shape

    a, b = (
        r5.project(shape(row["footprint_wgs84"]), "EPSG:4326", "EPSG:31982")
        for row in (left, right)
    )
    return a.distance(b) >= r5.BUFFER_M


def assembly(groups, splits):
    # R6 reports geographic and family independence separately. The inherited R0 split
    # still requires geographically isolated source groups and an independent confirmatory set.
    from itertools import combinations

    candidates = [row for row in groups if eligible_group(row)]
    best = next(
        (
            subset
            for size in range(len(candidates), 0, -1)
            for subset in combinations(candidates, size)
            if all(geographical_independence(a, b) for a, b in combinations(subset, 2))
        ),
        (),
    )
    minimum = {role: splits[f"min_{role.lower()}_groups"] for role in ("TRAIN", "DEV", "CONFIRM")}
    split = r5.split_feasibility(candidates, minimum, splits["min_blocks_each_of_dev_and_confirm"])
    return {
        "groups": groups,
        "geographic_group_count": len(best),
        "source_family_count": len({row["source_family"] for row in best}),
        "eligible_group_ids": [row["group_id"] for row in best],
        "minimum_geographic_groups": 3,
        "minimum_source_families": 2,
        "confirm_distinct_family_preferred": True,
        "geographic_buffer_m": r5.BUFFER_M,
        "r0_split": split,
    }


def matrix(alternatives):
    def row(family, blocker, found, state, action):
        return {
            "family": family,
            "r5_blocker": blocker,
            "r6_evidence_sought": blocker,
            "evidence_found": found,
            "progress": state,
            "blocker_resolved": state == "RESOLVED",
            "new_blocker": state == "NEW_BLOCKER",
            "final_status": "CLOSED_AT_RECORDED_SCOPE"
            if state == "RESOLVED"
            else "OPEN_OR_EXCLUDED",
            "next_concrete_action": action,
        }

    sc = "SIGSC_STATEWIDE"
    bl = "BLUMENAU_MDT_2022_2023"
    return [
        row(
            sc,
            "Vertical reference",
            "MPSC identifies Imbituba for the 2013 SDS MDT.",
            "PARTIALLY_RESOLVED",
            "Bind realization, height type and geoid to exact released sheets.",
        ),
        row(
            sc,
            "Delivery and actual coverage",
            "IBGE nominal index, public WCS range description.",
            "PARTIALLY_RESOLVED",
            "Obtain signed-in provider sheet manifest and sample receipts.",
        ),
        row(
            sc,
            "Authenticated selector access",
            "Public selectors require Gov.br or UDESC login.",
            "NEW_BLOCKER",
            "Request release index and links through the official custodian.",
        ),
        row(
            sc,
            "Dataset license",
            "Metadata states free access and scientific purpose.",
            "UNCHANGED",
            "Obtain terms that apply to the specific distributed TIFFs.",
        ),
        row(
            sc,
            "Native units and NoData",
            "The WCS declares a radiometric GRAY_INDEX.",
            "UNCHANGED",
            "Read authentic sheet bytes and provider encoding documentation.",
        ),
        row(
            sc,
            "Actual FABDEM/Sentinel and role capacity",
            "R5 administrative probes only.",
            "UNCHANGED",
            "Measure on authenticated, valid target coverage.",
        ),
        row(
            "FLORIPA_MDT_LEAD",
            "Independent delivery",
            "IPUF product traces to statewide SDS.",
            "UNCHANGED",
            "Keep within SIGSC until an independent delivery is authenticated.",
        ),
        row(
            bl,
            "Native delivery, resolution, units and NoData for one sheet",
            "Public index, archive and GeoTIFF matched. 0.5 m, metre, NoData −32767.",
            "RESOLVED",
            "Keep the seal. Obtain remaining delivery metadata for a larger extent.",
        ),
        row(
            bl,
            "Actual raster coverage and base/spectral support for one sheet",
            "Measured on the valid TIFF footprint. Both gates reached 100% within that footprint.",
            "RESOLVED",
            "Retain the single-sheet scope and test a larger contiguous delivery later.",
        ),
        row(
            bl,
            "Native vertical reference",
            "GeoTIFF provides only horizontal CRS and band units.",
            "UNCHANGED",
            "Obtain documented vertical reference and realization from municipality.",
        ),
        row(
            bl,
            "Research-training license",
            "Public direct access, no delivery-specific terms.",
            "UNCHANGED",
            "Obtain permission or source-specific published reuse terms.",
        ),
        row(
            bl,
            "Contiguous area",
            "Largest valid component is smaller than one R0 block.",
            "NEW_BLOCKER",
            "Require a contiguous multi-sheet target area before role assignment.",
        ),
        row(
            "DUNES_BRA",
            "Frozen published footprint support",
            "R5 remains 9.67% FABDEM / 31.74% Sentinel.",
            "UNCHANGED",
            "Deprioritize unless an authoritative materially different footprint appears.",
        ),
        row(
            "GAROPABA_SFM_2019",
            "Terrain and independence",
            "Existing R5 DSM and overlapping dunes.",
            "UNCHANGED",
            "Keep excluded; no new search or download under R6.",
        ),
        *[
            row(
                name,
                "Geographic feasibility",
                f"{item['footprint_evidence']}; zero overlap.",
                "UNCHANGED" if name != "GEOBASES_ES_MAPES" else "NEW_BLOCKER",
                item["next_action"],
            )
            for name, item in alternatives.items()
            if name != bl
        ],
    ]


def collect(inputs, index_zip):
    prior = inputs["r5"]
    base_audit, sentinel_audit = (
        inputs["r5_artifacts"][name]["sources"] for name in r5.ARTIFACTS[3:5]
    )
    extent = base_footprint(inputs["tiles"])
    sigsc = sigsc_audit(inputs, extent, index_zip)
    sigsc["r5_observations"] = {
        source: {
            "fabdem": base_audit[source]["strict_valid_fraction"],
            "sentinel": sentinel_audit[source]["joint_valid_fraction"],
            "scope": base_audit[source]["measurement_scope"],
        }
        for source in ("SIGSC_MDT", "FLORIPA_MDT_LEAD")
    }
    plan, member, path = acquire_municipal_sample(municipal_sheet(extent), inputs)
    sample = audit_raster(path, member, plan, inputs)
    require(
        prescreen(
            sample["fabdem_intersecting_valid_area_m2"], max(sample["pixel_size"]), True, True
        ),
        "MUNICIPAL_SAMPLE_NO_LONGER_MEETS_TECHNICAL_PRESCREEN",
    )
    alternatives = directed_alternatives(inputs, extent, sample)
    vertical = vertical_audit(alternatives)
    rows = matrix(alternatives)
    dunes = {
        "fabdem": base_audit["DUNES_BRA"]["strict_valid_fraction"],
        "sentinel": sentinel_audit["DUNES_BRA"]["joint_valid_fraction"],
        "status": "DEPRIORITIZED",
        "scope": base_audit["DUNES_BRA"]["measurement_scope"],
    }
    require(
        not r5.meets_support(dunes["fabdem"]) and not r5.meets_support(dunes["sentinel"]),
        "R5_DUNES_OBSERVATION_CHANGED",
    )
    source = "BLUMENAU_MDT_2022_2023"
    group = {
        "group_id": BLUMENAU_ID,
        "source_family": "BLUMENAU_MUNICIPAL_LIDAR_2022_2023",
        "acquisition_identity": "BLUMENAU_MUNICIPAL_LIDAR_2022_2023",
        "footprint_kind": sample["footprint_kind"],
        "footprint_wgs84": sample["valid_footprint_wgs84"],
        "target_valid_area_m2": sample["valid_area_m2"],
        "fabdem_fraction": sample["fabdem"]["strict_valid_fraction"],
        "sentinel_fraction": sample["sentinel"]["joint_valid_fraction"],
        "vertical_grade": vertical[source]["grade"],
        "license_grade": alternatives[source]["license_grade"],
        "sufficient_contiguous_area": sample["largest_valid_component_m2"] >= 40_960_000,
        "qualified_usable_area_km2": 0,
        "qualified_blocks": 0,
        "possible_roles": [],
    }
    group["eligible"] = eligible_group(group)
    sigsc_group = {
        "group_id": "SC_STATE_AEROPHOTOGRAMMETRY_2010_2012",
        "source_family": "SIGSC_STATEWIDE",
        "acquisition_identity": "SIGSC_STATEWIDE",
        "member_candidates": ["SIGSC_MDT", "FLORIPA_MDT_LEAD"],
        "footprint_kind": "NO_AUTHENTICATED_DELIVERY",
        "footprint_wgs84": None,
        "target_valid_area_m2": None,
        "fabdem_fraction": None,
        "sentinel_fraction": None,
        "vertical_grade": vertical["SIGSC_STATEWIDE"]["grade"],
        "license_grade": sigsc["license_grade"],
        "sufficient_contiguous_area": False,
        "eligible": False,
        "possible_roles": [],
    }
    groups = assembly([sigsc_group, group], inputs["splits"])
    count = groups["geographic_group_count"]
    families = groups["source_family_count"]
    roles = groups["r0_split"]
    if count >= 3 and families >= 2 and roles["simultaneous_feasibility"]:
        status, stage = (
            "PASS_TARGET_GROUPS_QUALIFIED",
            "CORPUS_DESIGN_AND_MATERIALIZATION_PREREGISTRATION",
        )
    elif count:
        status, stage = "PARTIAL_PROGRESS_TARGET_GROUPS_LT3", "TARGET_SOURCE_COMPLETION"
    else:
        status, stage = "BLOCKED_MULTIPLE_CONSTRAINTS", "FABDEM_BASE_EXPANSION_DESIGN"
    resolved = sum(row["blocker_resolved"] for row in rows)
    sigsc["provider_question"] = (
        "Para o MDT SIGSC 2010–2012, contrato 005/2010, quais folhas GeoTIFF "
        "e hashes correspondem à entrega de 2016 e à adaptação GeoLab 2026? "
        "Favor enviar índice, footprints, manifesto, CRS horizontal, datum e realização "
        "vertical, tipo de altitude, vínculo Imbituba/SGB/RNs e ajuste, modelo geoidal "
        "aplicado e versão, unidades, escala, offset, NoData e licença para pesquisa "
        "e treinamento de modelos, distinguindo redistribuição de rasters e pesos."
    )
    coverage = {
        "SIGSC_STATEWIDE": {
            "status": "AUTHENTICATED_SHEETS_UNAVAILABLE",
            "actual_file_count": 0,
            "actual_raster_union_area_m2": None,
            "fabdem_intersecting_target_area_m2": None,
            "target_valid_area_m2": None,
            "contiguous_components": None,
            "fabdem_strict_valid_fraction": None,
            "sentinel_joint_valid_fraction": None,
        },
        source: {
            "scope": "ONE_OFFICIAL_SHEET",
            "download_receipt": plan,
            "archive_sha256": BLUMENAU_ARCHIVE_SHA,
            "tiff": sample,
        },
        "DUNES_BRA": dunes,
        "support_thresholds": {"fabdem": r5.MIN_FRACTION, "sentinel_joint": r5.MIN_FRACTION},
    }
    decision = {
        "M3_R6_STATUS": status,
        "BASELINE_HEAD": HEAD,
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "M3_R4_MIGRATION_CONTRACT_SHA256": inputs["r4_hashes"][r4.MIGRATION],
        "M3_R5_RESULT_SHA256": prior[r5.RESULT_KEY],
        "M3_PRIMARY_BASE_TERRAIN": prior["M3_PRIMARY_BASE_TERRAIN"],
        "R5_ELIGIBLE_GROUP_COUNT": prior["INDEPENDENT_ELIGIBLE_GROUP_COUNT"],
        "R5_TARGET_SOURCE_CANDIDATE_COUNT": prior["TARGET_SOURCE_CANDIDATE_COUNT"],
        "R5_TARGET_GROUP_COUNT": prior["TARGET_GROUP_COUNT"],
        "R6_ELIGIBLE_GROUP_COUNT": count,
        "R6_RESOLVED_BLOCKER_COUNT": resolved,
        "R6_REMAINING_BLOCKER_COUNT": len(rows) - resolved,
        "R6_NEW_AUTHENTICATED_TARGET_FILES": 1,
        "R6_NEW_RESOLVED_DATUM_SOURCES": 0,
        "R6_NEW_FAMILY_LEVEL_DATUM_IDENTIFICATIONS": 1,
        "SIGSC_SOURCE_STATUS": "BLOCKED_DELIVERY_DATUM_LICENSE",
        "SIGSC_ACTUAL_TARGET_FILES_AUTHENTICATED": 0,
        "SIGSC_ACTUAL_TARGET_COVERAGE_STATUS": "UNAUTHENTICATED_NO_NATIVE_DELIVERY",
        "SIGSC_VERTICAL_REFERENCE_STATUS": "IMBITUBA_FAMILY_EVIDENCE_EXACT_DELIVERY_UNRESOLVED",
        "SIGSC_VERTICAL_COMPATIBILITY_GRADE": vertical["SIGSC_STATEWIDE"]["grade"],
        "SIGSC_LICENSE_GRADE": sigsc["license_grade"],
        "SIGSC_FABDEM_SUPPORT": None,
        "SIGSC_SENTINEL_JOINT_VALIDITY": None,
        "ALTERNATIVE_SOURCE_FAMILIES_SCREENED": len(alternatives),
        "ALTERNATIVE_SOURCE_FAMILIES_OVERLAPPING_FABDEM": sum(
            row["overlap_m2"] > 0 for row in alternatives.values()
        ),
        "NEW_ELIGIBLE_SOURCE_FAMILIES": sorted(
            {row["source_family"] for row in groups["groups"] if row["eligible"]}
        ),
        "NEW_ELIGIBLE_GROUP_IDS": groups["eligible_group_ids"],
        "INDEPENDENT_ELIGIBLE_GROUP_COUNT": count,
        "INDEPENDENT_SOURCE_FAMILY_COUNT": families,
        **{f"{role}_FEASIBLE": roles[f"{role}_FEASIBLE"] for role in ("TRAIN", "DEV", "CONFIRM")},
        "TARGET_VERTICAL_COMPATIBILITY_STATUS": "NO_V3_COMPATIBLE_DELIVERY",
        "TARGET_LICENSE_STATUS": "NO_TRAINING_REUSE_FOR_OVERLAPPING_AUTHENTICATED_DELIVERY",
        "TARGET_PROVENANCE_STATUS": "ONE_MUNICIPAL_SHEET_AUTHENTICATED",
        "TARGET_COVERAGE_STATUS": "MUNICIPAL_SAMPLE_ONLY_NO_GROUP_SIZED_VALID_COVERAGE",
        "FABDEM_SUPPORT_STATUS": "PASS_BLUMENAU_SAMPLE_ONLY_SIGSC_UNMEASURED",
        "SENTINEL_JOINT_VALIDITY_STATUS": "PASS_BLUMENAU_SAMPLE_ONLY_SIGSC_UNMEASURED",
        "VERTICAL_DATUM_INVARIANT_TARGET_DESIGN_WORTH_INVESTIGATING": False,
        "DUNES_BRA_CURRENT_PUBLISHED_FOOTPRINT_STATUS": dunes["status"],
        **r5.LOCKS,
        "NEXT_STAGE": "S02_I16A_M3_" + stage,
    }
    artifacts = dict(
        zip(
            ARTIFACTS,
            (
                {
                    "rows": rows,
                    "counting_scope": "Rows, with partial resolutions and exclusions still open.",
                },
                sigsc,
                vertical,
                {"families": alternatives},
                coverage,
                groups,
            ),
            strict=True,
        )
    )
    return artifacts, decision


def seal_run(out, inputs, artifacts, decision):
    require(not out.exists() and set(artifacts) == set(ARTIFACTS), "R6_OUTPUT_STATE")
    files = {name: encode(value) for name, value in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_target_source_blocker_resolution.v1",
            "inputs": r5.seal_inputs(inputs["receipts"]),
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
        r4.check_preserved(inputs["receipts"])
        authenticate_head()
        pending.rename(out)
    return decision


def verify_run(out, receipts, *, expected_sha=RESULT_SHA):
    names = set(ARTIFACTS) | {"result_manifest.json", "decision.json"}
    require({path.name for path in out.iterdir()} == names, "R6_OUTPUT_FILE_SET_DRIFT")
    sealed = {out / name: r1.receipt(r3.safe_path(out / name)) for name in names}
    manifest_path = out / "result_manifest.json"
    manifest = r3.read(r3.safe_path(manifest_path))
    sha = sealed[manifest_path]["sha256"]
    decision = r3.read(r3.safe_path(out / "decision.json"))
    require(sha == expected_sha, "R6_RESULT_HASH_CHANGED")
    require(
        manifest["schema"] == "m3_target_source_blocker_resolution.v1"
        and decision == {**manifest["decision"], RESULT_KEY: sha}
        and decision["BASELINE_HEAD"] == HEAD,
        "R6_RESULT_DRIFT",
    )
    require(manifest["inputs"] == r5.seal_inputs(receipts), "R6_INPUT_CLOSURE_DRIFT")
    require(
        manifest["artifacts"]
        == {
            name: {key: sealed[out / name][key] for key in ("bytes", "sha256")}
            for name in ARTIFACTS
        },
        "R6_ARTIFACT_SEAL_DRIFT",
    )
    coverage_path = out / "authenticated_target_coverage_audit.json"
    coverage = r3.read(r3.safe_path(coverage_path))
    tiff = coverage["BLUMENAU_MDT_2022_2023"]["tiff"]
    require(receipts[sample_paths()[2]] == tiff["file"], "MUNICIPAL_TIFF_RECEIPT_DRIFT")
    r4.check_preserved({**receipts, **sealed})
    authenticate_head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "NEW_EXTRACTIONS": 0,
        "RASTER_REPROCESSING": 0,
        "DATUM_TRANSFORM_EXECUTION": 0,
        "MODEL_FORWARDS": 0,
        "TRAINING_STEPS": 0,
        "PEC_READS": 0,
        "I15_READS": 0,
        "CONFIRM_SCIENTIFIC_READS": 0,
        "SOURCE_MUTATIONS": 0,
        "sealed_artifact_count": len(sealed),
        "authenticated_input_file_count": len(receipts),
        "hash_size_mtime_preserved": True,
        "M3_R6_STATUS": decision["M3_R6_STATUS"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", action="store_true", help="Authenticate sealed inputs and outputs."
    )
    parser.add_argument(
        "--ibge-index",
        type=Path,
        default=Path(gettempdir()) / "m3-r6-ibge-mid-2021.zip",
        help="Path to the published IBGE 2021 vector index ZIP for collection.",
    )
    args = parser.parse_args()
    try:
        out = r3.safe_path(OUT)
        require(out.is_dir() if args.verify else not out.exists(), "WRONG_OUTPUT_STATE")
        inputs = authenticate()
        if args.verify:
            sample_receipts(inputs["receipts"])
            result = verify_run(out, inputs["receipts"])
        else:
            artifacts, decision = collect(inputs, args.ibge_index)
            result = seal_run(out, inputs, artifacts, decision)
        print(encode(result).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(
            json.dumps({"M3_R6_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
