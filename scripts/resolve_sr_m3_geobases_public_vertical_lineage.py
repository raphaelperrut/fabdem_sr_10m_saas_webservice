"""Seal R9 public evidence only; offline verification never acquires scientific data."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import resolve_sr_m3_target_vertical_reference as r8  # noqa: E402

r7, r6, r5, r4, r3, r1, r0 = r8.r7, r8.r6, r8.r5, r8.r4, r8.r3, r8.r1, r8.r0
require, encode, digest = r8.require, r8.encode, r8.digest
HEAD = "dd39891e6aaa848dd5438f88ea54c70fa822da25"
TARGET_ID = "9b67cc00-bf3d-4b12-b2ed-153fd919fd5d"
NORTH_ID = "d5ca9fb3-fc4f-43d6-8770-faafb9c16fd7"
TITLE = "IEMA - MAPES 2012-2015 - MDT - ES - 5 METROS - SUL"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R9-geobases-public-vertical-lineage-evidence/run01"
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R9")
RESULT_KEY = "M3_GEOBASES_PUBLIC_VERTICAL_LINEAGE_RESULT_SHA256"
RESULT_SHA = "ee83209d62aabbab1d0a0172802f47514bf26384bac6175f27e5104841ca3d16"
PUBLIC = "geobases_vertical_lineage_public_evidence.json"
LINEAGE = "geobases_5m_source_vertical_lineage.json"
PROCESS = "geobases_5m_processing_artifact_audit.json"
SOURCES = "geobases_mapes_altimetric_source_audit.json"
ARTIFACTS = {PUBLIC, LINEAGE, PROCESS, SOURCES}
BLOCKED = "BLOCKED_PUBLIC_EVIDENCE_INSUFFICIENT"
PASS = "PASS_L3_VERTICAL_LINEAGE_RESOLVED"
CONFLICT = "BLOCKED_CONFLICTING_VERTICAL_EVIDENCE"
L2 = "L2_ALTIMETRIC_SOURCE_LINKED"
L3 = "L3_VERTICAL_VALUES_PRESERVED_OR_TRANSFORM_DOCUMENTED"
STRATEGY = "S02_I16A_M3_TARGET_SOURCE_STRATEGY_DECISION"
FINALIZE = "S02_I16A_M3_GEOBASES_EGM2008_TRANSFORM_FINALIZATION"
MISSING = (
    "No authoritative public artifact inspected establishes whether the Z values of "
    f"GeoBases resource {TARGET_ID} preserve the original MAPES Imbituba/MAPGEO2010 "
    "vertical reference or underwent a later vertical transformation during generation "
    "of the 5m raster."
)
ZERO_KEYS = (
    "EMAILS_SENT",
    "MESSAGES_SENT",
    "PROVIDER_REQUESTS_CREATED",
    "PROVIDER_CONTACT_ACTIONS",
    "TARGET_RASTER_DOWNLOADS",
    "NEW_FABDEM_DOWNLOADS",
    "NEW_FABDEM_EXTRACTIONS",
    "SENTINEL_DOWNLOADS",
    "PEC_REFERENCE_ELEVATION_READS",
    "I15_TARGET_READS",
    "M3_CONFIRM_SCIENTIFIC_READS",
    "REAL_MODEL_FORWARDS",
    "REAL_MODEL_TRAINING_STEPS",
    "SCIENTIFIC_OPTIMIZER_STEPS",
    "RASTER_REPROCESSING",
    "HEIGHT_COMPARISONS",
)
LOCKS = {
    **r5.LOCKS,
    **dict.fromkeys(ZERO_KEYS, 0),
    "EXTERNAL_CONTACT_ALLOWED": False,
    "EXTERNAL_CONTACT_REQUIRED": False,
    "EXTERNAL_CONTACT_ATTEMPTED": False,
    "EXTERNAL_RESPONSE_DEPENDENCY": False,
    "NORMALIZATION_COMPUTED": False,
    "TARGET_SCALE_COMPUTED": False,
    "T10_MATERIALIZED": False,
    "B10_MATERIALIZED": False,
    "R_TARGET_COMPUTED": False,
}
GRADES = {
    "E0_NONE",
    "E1_INDIRECT_OFFICIAL_METADATA",
    "E2_OFFICIAL_PROCESS_DESCRIPTION",
    "E3_OFFICIAL_PROCESS_ARTIFACT",
    "E4_OFFICIAL_RESOURCE_SPECIFIC_TECHNICAL_DOCUMENT",
    "E5_OFFICIAL_RESOURCE_SPECIFIC_PROCESS_MANIFEST",
}
NS = {"gmd": "http://www.isotc211.org/2005/gmd", "gco": "http://www.isotc211.org/2005/gco"}


class Text(HTMLParser):
    """Extract visible metadata without interpreting scripts or template instructions."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links, self.hidden = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag == "a" and not self.hidden:
            self.links.append(dict(attrs).get("href", ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def html(path):
    parser = Text()
    parser.feed(path.read_text(encoding="utf-8"))
    return " ".join(" ".join(parser.parts).split()), parser.links


def authenticate_head(*, initial=False):
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    if initial:
        allowed = {
            "docs/V1_1_S02_M3_GEOBASES_PUBLIC_VERTICAL_LINEAGE_EVIDENCE.md",
            "scripts/resolve_sr_m3_geobases_public_vertical_lineage.py",
            "tests/unit/test_sr_m3_geobases_public_vertical_lineage.py",
        }
        rows = r0.git("status", "--porcelain").splitlines()
        require(all(row.startswith("?? ") and row[3:] in allowed for row in rows), "DIRTY_BASELINE")


def authenticate():
    """Authenticate R8's seal and relevant prior closure, without reading terrain pixels."""
    authenticate_head()
    receipts = {}

    def seal(path, expected=None):
        path = r3.safe_path(path)
        info = r1.receipt(path)
        if expected:
            require(all(info[k] == expected[k] for k in ("bytes", "sha256")), "INPUT_DRIFT")
        receipts[path] = info

    seal(r8.OUT / "decision.json")
    prior = r3.read(r8.OUT / "decision.json")
    sha = prior[r8.RESULT_KEY]  # Read from the sealed decision, never report prose.
    seal(r8.OUT / "result_manifest.json")
    require(
        sha == receipts[r8.OUT / "result_manifest.json"]["sha256"] == r8.RESULT_SHA, "R8_HASH_DRIFT"
    )
    manifest = r3.read(r8.OUT / "result_manifest.json")
    require(prior == {**manifest["decision"], r8.RESULT_KEY: sha}, "R8_DECISION_DRIFT")
    require(set(manifest["artifacts"]) == r8.ARTIFACTS, "R8_ARTIFACT_SET_DRIFT")
    for name, info in manifest["artifacts"].items():
        seal(r8.OUT / name, info)
    # Terrain, archives of terrain, and checkpoints stay opaque; their inherited
    # receipts remain in the authenticated R8 manifest. No scientific values read.
    opaque = []
    for name, info in manifest["inputs"].items():
        path = r0.ROOT / Path(name)
        if path.suffix.lower() in {".tif", ".zip", ".rar", ".ckpt"} and not path.is_relative_to(
            r8.DATA
        ):
            opaque.append(name)
            continue
        seal(path, info)
    require(
        prior["M3_R8_STATUS"] == "BLOCKED_SOURCE_VERTICAL_LINEAGE"
        and prior["GEOBASES_5M_VERTICAL_LINEAGE_GRADE"] == L2
        and prior["GEOBASES_NATIVE_VERTICAL_GRADE"] == "V0"
        and prior["GEOBASES_EGM2008_COMPATIBILITY"] == "PARTIAL"
        and prior["MAPGEO2010_ARTIFACT_STATUS"].startswith("AUTHENTICATED")
        and prior["EGM2008_MODEL_STATUS"].startswith("AUTHENTICATED"),
        "R8_STATE_DRIFT",
    )
    r7d = r3.read(r7.OUT / "decision.json")
    require(
        r7d[r7.RESULT_KEY]
        == prior["M3_R7_RESULT_SHA256"]
        == receipts[r7.OUT / "result_manifest.json"]["sha256"]
        == r7.RESULT_SHA,
        "R7_HASH_DRIFT",
    )
    require(
        r7d["M3_R7_STATUS"] == "PASS_CONDITIONAL_EXPANSION_DESIGN"
        and r7d["SELECTED_EXPANSION_SCENARIO"] == "E2_GEOBASES_ES_TARGETED"
        and r7d["SELECTED_NEW_TILE_IDS"] == ["S021W041"]
        and r7d["SELECTED_NEW_ARCHIVE_COUNT"] == 0
        and prior["R7_FROZEN_CORE_COUNT"] == 8,
        "R7_STATE_DRIFT",
    )
    contract = r3.read(r7.OUT / r7.CONTRACT)
    scenario = next(
        s for s in contract["scenarios"] if s["id"] == r7d["SELECTED_EXPANSION_SCENARIO"]
    )
    require(
        len({tuple(s["origin_m"]) for s in scenario["sentinel"]["per_block_catalog"]}) == 8,
        "R7_CORE_DRIFT",
    )
    r4d = r3.read(r4.OUT / "decision.json")
    for key, value in {
        "M3_PRIMARY_BASE_TERRAIN": "FABDEM_V1_2",
        "FABDEM_VERTICAL_REFERENCE": "EGM2008",
        "FABDEM_PHYSICAL_UNIT": "meters",
        "DEPLOYMENT_INPUT_MATCH": False,
    }.items():
        require(r4d[key] == value, "R4_CONTRACT_DRIFT")
    for name in r5.R4_HASHES:
        require(
            r4d[f"{Path(name).stem.upper()}_SHA256"] == receipts[r4.OUT / name]["sha256"],
            "R4_HASH_DRIFT",
        )
    require(
        receipts[r0.OUT / "m3_retraining_design.json"]["sha256"]
        == r1.DESIGN_SHA
        == "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
        and r3.read(r0.OUT / "m3_retraining_design.json")["decision"]["M3_R0_STATUS"]
        == "PASS_DESIGN_ONLY",
        "R0_DRIFT",
    )
    require(
        receipts[r3.OUT / "result_manifest.json"]["sha256"]
        == r3.RESULT_SHA
        == "792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33"
        and r3.read(r3.OUT / "result_manifest.json")["decision"]["M3_R3_STATUS"]
        == "PASS_AUTHENTICATED_RESEARCH_BASE",
        "R3_DRIFT",
    )
    return receipts, prior, opaque


def evaluate(evidence, *, empirical_fit=False):
    """Conservative public-evidence gate; synthetic fixtures never enter the live seal."""
    require(not empirical_fit, "EMPIRICAL_TARGET_BASE_FIT_FORBIDDEN")
    bound = [
        e
        for e in evidence
        if e.get("official") is True
        and e.get("public") is True
        and e.get("authenticated") is True
        and e.get("resource_id") == TARGET_ID
        and e.get("evidence_grade") in GRADES - {"E0_NONE", "E1_INDIRECT_OFFICIAL_METADATA"}
    ]
    explicit = [
        e
        for e in bound
        if e.get("published_vertical_statement") is True
        and e.get("vertical_reference") not in {None, "", "SIRGAS2000", "EPSG:31984", "metres"}
    ]
    refs = {e["vertical_reference"] for e in explicit}
    if len(refs) > 1:
        return {
            "status": CONFLICT,
            "lineage": L2,
            "vertical_reference": None,
            "v3": False,
            "conflicts": sorted(refs),
        }
    for e in explicit:
        sources = e.get("sources", [])
        valid_sources = len(sources) == 2 and {s.get("family") for s in sources} == {
            "contour",
            "spot_height",
        }
        valid_sources = valid_sources and all(
            s.get("dataset_id")
            and s.get("version")
            and s.get("z_field")
            and s.get("vertical_authenticated") is True
            and s.get("vertical_reference")
            for s in sources
        )
        if not valid_sources or len({s["vertical_reference"] for s in sources}) != 1:
            continue
        preserved = (
            e.get("direct_z_interpolation") is True
            and e.get("vertical_operation") == "NONE"
            and e["vertical_reference"] == sources[0]["vertical_reference"]
        )
        operation = e.get("operation", {})
        transformed = (
            e.get("vertical_operation") == "DOCUMENTED_TRANSFORM"
            and all(
                operation.get(k) for k in ("source", "destination", "model", "version", "workflow")
            )
            and operation["source"] == sources[0]["vertical_reference"]
            and operation["destination"] == e["vertical_reference"]
        )
        strong = e["evidence_grade"] in GRADES - {
            "E0_NONE",
            "E1_INDIRECT_OFFICIAL_METADATA",
            "E2_OFFICIAL_PROCESS_DESCRIPTION",
        }
        if strong and (preserved or transformed):
            # R9 does not accept/finalize the independent 3D bridge or V3.
            return {
                "status": PASS,
                "lineage": L3,
                "vertical_reference": e["vertical_reference"],
                "v3": False,
                "height_type": e.get("height_type", "UNRESOLVED"),
            }
    return {"status": BLOCKED, "lineage": L2, "vertical_reference": None, "v3": False}


def public_inventory(receipts):
    """Inspect only the bounded, already-downloaded official metadata snapshot."""
    receipt_path = r3.safe_path(DATA / "acquisition_receipt.json")
    receipts[receipt_path] = r1.receipt(receipt_path)
    acquisition = r3.read(receipt_path)
    rows = []
    for name, item in sorted(acquisition.items()):
        path = r3.safe_path(DATA / name)
        require(path == Path(item["path"]) and path.is_relative_to(DATA), "PUBLIC_PATH_DRIFT")
        require(
            item["url"].startswith(
                ("https://ide.geobases.es.gov.br/", "https://geobases.es.gov.br/")
            ),
            "PUBLIC_AUTHORITY_DRIFT",
        )
        info = r1.receipt(path)
        require(info == {k: item[k] for k in info}, "PUBLIC_RECEIPT_DRIFT")
        receipts[path] = info
        text = path.read_text(encoding="utf-8")
        failure = any(
            marker in text
            for marker in ("ExceptionReport", "Server Error", "Ocorreu um problema ao carregar")
        )
        specific = name in {
            "public_metadata/target_detail.html",
            "public_metadata/target_layer.html",
            "public_metadata/target_iso.xml",
        }
        rows.append(
            {
                **item,
                "name": name,
                "resource_id": TARGET_ID if specific else None,
                "resource_specific": specific,
                "official": True,
                "public": True,
                "authenticated": True,
                "epistemic_class": "FACT",
                "evidence_grade": "E0_NONE"
                if failure
                else (
                    "E2_OFFICIAL_PROCESS_DESCRIPTION"
                    if specific
                    else "E1_INDIRECT_OFFICIAL_METADATA"
                ),
                "retrieval_status": "SERVICE_ERROR" if failure else "RETRIEVED",
                "relevant_statement": "Service failure; no scientific claim."
                if failure
                else (
                    (
                        "Metadata links MAPES altimetric features to interpolation; no "
                        "explicit vertical preservation."
                    )
                    if specific
                    else (
                        "Source catalog, field schema or project link; no raster-bound "
                        "vertical chain."
                    )
                ),
                "changes_L2": False,
            }
        )
    text, _ = html(DATA / "public_metadata/target_detail.html")
    require(
        TARGET_ID in text
        and TITLE in text
        and "EPSG:31984" in text
        and "LinearNDInterpolator" in text
        and "NearestNDInterpolator" in text,
        "TARGET_METADATA_DRIFT",
    )
    return {
        "artifacts": rows,
        "prior_authoritative_evidence": {
            "resource_id": r8.MAPES_ID,
            "authority": "IEMA / GeoBases",
            "grade": "E2_OFFICIAL_PROCESS_DESCRIPTION",
            "source": r8.PLANNED["mapes_reference"][1],
            "sha256": r8.OBSERVED_SHA["mapes_reference"],
            "classification": "FACT",
            "scope": "Historical survey/control only; R8 evidence reused.",
        },
        "search_date": "2026-11-11",
        "search_queries": [
            'site:ide.geobases.es.gov.br "9b67cc00-bf3d-4b12-b2ed-153fd919fd5d"',
            'site:geobases.es.gov.br "LinearNDInterpolator"',
            'site:es.gov.br "LinearNDInterpolator"',
            'site:es.gov.br "mapes" "github"',
            'site:ide.geobases.es.gov.br MAPES "CURVAS DE NÍVEL"',
            'site:ide.geobases.es.gov.br "PONTOS COTADOS" "Cota"',
            'site:es.gov.br "MDT" "5" "Imbituba"',
        ],
        "search_result": "No resource-bound process implementation or vertical manifest located.",
        "stop_reason": (
            "Identified official resource and source links inspected or "
            "recorded unavailable; no remaining linked processing-code path."
        ),
        "coverage_limit": (
            "Search absence is not proof that an unpublished or unindexed artifact does not exist."
        ),
    }


def source_audit():
    rows = []
    for family in ("Curva_de_Nivel", "Pontos_Cotados"):
        for part in ("01", "02", "03"):
            layer = f"{family}_ES_Parte_{part}"
            text, links = html(DATA / f"source_layer_metadata/{layer}_detail.html")
            contour = family == "Curva_de_Nivel"
            match = re.search(r"Identificador ([0-9a-f-]{36})", text)
            schema_path = DATA / f"source_layer_metadata/{layer}_schema.xml"
            schema = ET.parse(schema_path)
            fields = [
                {"name": e.get("name"), "type": e.get("type")}
                for e in schema.findall(
                    ".//{http://www.w3.org/2001/XMLSchema}sequence/"
                    "{http://www.w3.org/2001/XMLSchema}element"
                )
            ]
            region = {"01": "NORTE", "02": "SUDOESTE", "03": "CENTRO-SUL"}[part]
            row = {
                "layer": layer,
                "family": "contour" if contour else "spot_height",
                "resource_id": match[1] if match else None,
                "title": f"IEMA - {'CURVA DE NÍVEL' if contour else 'PONTOS COTADOS'}"
                f" ES {part} ({region})",
                "publication": "2023-05-05" if contour else None,
                "survey_period": "2012-2015 (project family)",
                "horizontal_crs": "EPSG:31984" if contour else "UNRESOLVED_IN_LAYER_METADATA",
                "z_field": "Cota" if contour else "cota",
                "z_field_type": "integer per official description; XSD unavailable"
                if contour
                else "xsd:double",
                "z_storage": "attribute documented; geometry Z and generator selection unconfirmed",
                "fields": fields,
                "z_unit": "metres (project context; exact input version unbound)",
                "height_type": "orthometric per catalog terminology" if contour else "UNRESOLVED",
                "vertical_reference": "UNRESOLVED_FOR_EXACT_GENERATOR_INPUT",
                "vertical_realization": "UNRESOLVED",
                "geoid_model": "UNRESOLVED_FOR_EXACT_INPUT",
                "source_reprocessing": "UNRESOLVED",
                "exact_generator_input": False,
                "input_binding": (
                    "UNRESOLVED: raster metadata names families, not input IDs/versions/fields"
                ),
                "evidence_grade": "E1_INDIRECT_OFFICIAL_METADATA",
                "epistemic_class": "FACT",
                "metadata_status": "RETRIEVED" if contour else "HTTP_500_ON_LINKED_LAYER_PAGES",
                "official_process_links": [h for h in links if "/documents/" in h],
                "regional_role": "NORTH inventory only; not substituted for South"
                if part == "01"
                else "Candidate South input; exact membership unproven",
            }
            require(not contour or row["resource_id"], "CONTOUR_METADATA_UNREADABLE")
            rows.append(row)
    return {
        "datasets": rows,
        "exact_contour_input_ids": None,
        "exact_spot_height_input_ids": None,
        "source_consistency": "UNRESOLVED",
        "evidence_limit": (
            "Schema field names do not establish vertical datum or prove "
            "generator input membership."
        ),
    }


def collect(receipts, prior):
    public = public_inventory(receipts)
    sources = source_audit()
    # No synthetic evidence is supplied by acquisition. Public metadata lacks
    # the required explicit statement, source authentication and process binding.
    result = evaluate(public["artifacts"])
    prior_lineage = r3.read(r8.OUT / r8.LINEAGE)
    chain = [
        {
            **row,
            "epistemic_class": "FACT" if row["state"] == "PROVEN" else "UNRESOLVED",
            "R8_state": row["state"],
            "R9_state": row["state"],
            "progress": "UNCHANGED",
        }
        for row in prior_lineage["chain"]
    ]
    # Expose both feature families separately; neither is a version-bound input.
    restitution = chain[3]
    chain[3:4] = [
        {
            **restitution,
            "to": "MAPES contour Z attributes",
            "R9_evidence": "Contour catalog Cota terminology",
        },
        {
            **restitution,
            "to": "MAPES spot-height Z attributes",
            "R9_evidence": "WFS cota field schema only",
        },
    ]
    chain.append(
        {
            "from": "5m MDT generation",
            "to": "Published South raster vertical values",
            "state": "UNRESOLVED",
            "R8_state": "UNRESOLVED",
            "R9_state": "UNRESOLVED",
            "epistemic_class": "UNRESOLVED",
            "progress": "UNCHANGED",
            "fact": (
                "Catalog identity proven; execution/output manifest "
                "and vertical preservation absent."
            ),
        }
    )
    lineage = {
        "resource_id": TARGET_ID,
        "chain": chain,
        "lineage_grade": result["lineage"],
        "survey_reference": prior_lineage["survey_reference"],
        "published_vertical_reference": "UNRESOLVED",
        "published_height_type": "UNRESOLVED",
        "missing_statement": MISSING,
        "preservation_hypothesis": {
            "epistemic_class": "HYPOTHESIS",
            "claim": "Interpolation may preserve source vertical semantics; not established.",
        },
        "subquestions": dict.fromkeys(
            [
                "A_contour_Z_direct",
                "B_spot_height_Z_direct",
                "C_vertical_values_preserved",
                "D_exact_vertical_transform",
                "E_datum_surface_height_realization_model",
                "F_published_vertical_system",
                "G_2026_vertical_operation",
            ],
            "UNRESOLVED",
        ),
        "H_public_process_artifact": "NOT_LOCATED_IN_INSPECTED_PUBLIC_SOURCES",
        "R8_progress": dict.fromkeys(prior_lineage["unresolved"], "UNCHANGED"),
        "additional_source_metadata": (
            "PARTIALLY_RESOLVED: contour IDs/terminology and spot cota "
            "schema; exact input membership unresolved"
        ),
        "independent_3d_bridge": prior["SIRGAS2000_TO_WGS84_BRIDGE_STATUS"],
    }
    iso = ET.parse(DATA / "public_metadata/target_iso.xml")
    audit = {
        "resource_id": TARGET_ID,
        "status": "PUBLIC_DESCRIPTION_ONLY_IMPLEMENTATION_NOT_LOCATED",
        "authority": "GeoBases / IEMA",
        "version_date": "2026-06-08 publication; execution version unknown",
        "repository": None,
        "commit": None,
        "filename": None,
        "code_sha256": None,
        "input_layers": "MAPES contour and spot-height families; exact versions unbound",
        "input_Z_fields": "UNRESOLVED; candidates Cota and cota do not prove selection",
        "horizontal_operation": "Output EPSG:31984; source operations undocumented",
        "vertical_operation": "UNRESOLVED",
        "output_dtype": "UNRESOLVED: copied slope Byte note",
        "NoData": "UNRESOLVED: 255 mentioned in copied slope note",
        "output_unit": "metres per catalog",
        "output_raster": TARGET_ID,
        "evidence_grade": "E2_OFFICIAL_PROCESS_DESCRIPTION",
        "L3_impact": False,
        "algorithm": {
            "block_pixels": [2000, 2000],
            "buffer_m": 250,
            "interpolation": "SciPy LinearNDInterpolator; NearestNDInterpolator at outer edges",
            "tiling_pixels": [512, 512],
            "compression": "DEFLATE zlevel=9 PREDICTOR=2",
        },
        "metadata_date_stamp": iso.findtext(".//gmd:dateStamp/gco:DateTime", namespaces=NS)
        or iso.findtext(".//gmd:dateStamp/gco:Date", namespaces=NS),
        "metadata_history": (
            "Current ISO snapshot inspected; no public revision/process-history link located"
        ),
        "anomalies": [
            "South metadata describes clipping North of Rio Doce",
            "Elevation description includes slope UInt8 conversion",
        ],
        "conflicting_vertical_evidence": [],
        "anomaly_interpretation": (
            "Metadata quality limitations; no two explicit vertical "
            "references asserted, so no datum conflict adjudicated."
        ),
    }
    decision = {
        **LOCKS,
        "M3_R9_STATUS": result["status"],
        "BASELINE_HEAD": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "M3_R8_RESULT_SHA256": prior[r8.RESULT_KEY],
        "M3_R7_RESULT_SHA256": r3.read(r7.OUT / "decision.json")[r7.RESULT_KEY],
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "M3_R4_CONTRACT_HASHES": {n: receipts[r4.OUT / n]["sha256"] for n in r5.R4_HASHES},
        "TARGET_RESOURCE_ID": TARGET_ID,
        "TARGET_RESOURCE_TITLE": TITLE,
        "TARGET_PUBLICATION_DATE": "2026-06-08",
        "TARGET_HORIZONTAL_CRS": "EPSG:31984",
        "TARGET_RESOLUTION_M": 5,
        "TARGET_PHYSICAL_UNIT": "metres",
        "TARGET_LICENSE": "Public Domain",
        "R8_VERTICAL_LINEAGE_GRADE": L2,
        "PUBLIC_EVIDENCE_ARTIFACT_COUNT": len(public["artifacts"]),
        "NEW_RESOURCE_SPECIFIC_EVIDENCE_COUNT": sum(
            r["resource_specific"] for r in public["artifacts"]
        ),
        "NEW_L3_QUALIFYING_EVIDENCE_COUNT": 0,
        "MAPES_CONTROL_VERTICAL_REFERENCE_STATUS": "AUTHENTICATED_R8_IMBITUBA_MAPGEO2010",
        "MAPES_CONTOUR_DATASET_ID": None,
        "MAPES_SPOT_HEIGHT_DATASET_ID": None,
        "MAPES_CONTOUR_CANDIDATE_DATASET_IDS": [
            r["resource_id"]
            for r in sources["datasets"]
            if r["family"] == "contour" and "Parte_01" not in r["layer"]
        ],
        "MAPES_CONTOUR_VERTICAL_REFERENCE_STATUS": (
            "ORTHOMETRIC_TERMINOLOGY_DOCUMENTED_EXACT_INPUT_REALIZATION_UNRESOLVED"
        ),
        "MAPES_SPOT_HEIGHT_VERTICAL_REFERENCE_STATUS": (
            "FIELD_SCHEMA_ONLY_EXACT_INPUT_REFERENCE_UNRESOLVED"
        ),
        "GEOBASES_5M_PROCESSING_ARTIFACT_STATUS": audit["status"],
        "GEOBASES_5M_VERTICAL_TRANSFORMATION_STATUS": "UNRESOLVED",
        "GEOBASES_5M_VERTICAL_LINEAGE_GRADE": result["lineage"],
        "GEOBASES_NATIVE_VERTICAL_REFERENCE": "UNRESOLVED",
        "GEOBASES_NATIVE_HEIGHT_TYPE": "UNRESOLVED",
        "GEOBASES_NATIVE_VERTICAL_GRADE": "V0_UNRESOLVED",
        "GEOBASES_EGM2008_COMPATIBILITY": "PARTIAL",
        "SIRGAS2000_TO_WGS84_BRIDGE_STATUS": prior["SIRGAS2000_TO_WGS84_BRIDGE_STATUS"],
        "MAPGEO2010_ARTIFACT_STATUS": prior["MAPGEO2010_ARTIFACT_STATUS"],
        "EGM2008_MODEL_STATUS": prior["EGM2008_MODEL_STATUS"],
        "R7_FROZEN_CORE_COUNT": 8,
        "R7_SCENARIO_SEALED_ID": "E2_GEOBASES_ES_TARGETED",
        "ACCEPTED_SCENARIO_ALIAS": "E2_GEOBASES_ES_SUL",
        "VERTICAL_TRANSFORM_EXECUTABLE": False,
        "V3": False,
        "NEXT_STAGE": STRATEGY,
    }
    return {PUBLIC: public, LINEAGE: lineage, PROCESS: audit, SOURCES: sources}, decision


def seal_run(receipts, artifacts, decision, opaque):
    require(not OUT.exists(), "OUTPUT_ALREADY_EXISTS")
    files = {n: encode(v) for n, v in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_geobases_public_vertical_lineage.v1",
            "inputs": {p.as_posix(): i for p, i in receipts.items()},
            "opaque_inherited_inputs_not_read": opaque,
            "artifacts": {n: r5.file_seal(b) for n, b in files.items()},
            "decision": decision,
        }
    )
    decision = {**decision, RESULT_KEY: digest(manifest)}
    files.update({"result_manifest.json": manifest, "decision.json": encode(decision)})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT.parent) as tmp:
        pending = Path(tmp) / "run01"
        pending.mkdir()
        for name, data in files.items():
            (pending / name).write_bytes(data)
        r4.check_preserved(receipts)
        authenticate_head()
        pending.rename(OUT)
    return decision


def verify_run(receipts, *, out=OUT, expected_sha=RESULT_SHA):
    names = ARTIFACTS | {"decision.json", "result_manifest.json"}
    require({p.name for p in out.iterdir()} == names, "R9_FILE_SET_DRIFT")
    sealed = {out / n: r1.receipt(r3.safe_path(out / n)) for n in names}
    manifest = r3.read(out / "result_manifest.json")
    sha = sealed[out / "result_manifest.json"]["sha256"]
    require(sha == expected_sha, "R9_HASH_DRIFT")
    decision = r3.read(out / "decision.json")
    require(decision == {**manifest["decision"], RESULT_KEY: sha}, "R9_DECISION_DRIFT")
    require(manifest["schema"] == "m3_geobases_public_vertical_lineage.v1", "R9_SCHEMA_DRIFT")
    require(set(manifest["artifacts"]) == ARTIFACTS, "R9_ARTIFACT_SET_DRIFT")
    for n, info in manifest["artifacts"].items():
        require(
            all(info[k] == sealed[out / n][k] for k in ("bytes", "sha256")), "R9_ARTIFACT_DRIFT"
        )
    for name, info in manifest["inputs"].items():
        path = r3.safe_path(Path(name))
        current = r1.receipt(path)
        require(current == info, "R9_INPUT_RECEIPT_DRIFT")
        if path in receipts:
            require(receipts[path] == info, "R9_CLOSURE_DRIFT")
        receipts[path] = current
    require(all(decision[k] == v for k, v in LOCKS.items()), "R9_SCOPE_DRIFT")
    # Recompute scientific conclusions from the frozen public snapshot.
    artifacts, fresh = collect(receipts, r3.read(r8.OUT / "decision.json"))
    require(fresh == manifest["decision"], "R9_RECOMPUTED_DECISION_DRIFT")
    require(
        all(encode(v) == (out / n).read_bytes() for n, v in artifacts.items()),
        "R9_RECOMPUTED_ARTIFACT_DRIFT",
    )
    r4.check_preserved({**receipts, **sealed})
    authenticate_head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "sealed_artifact_count": len(sealed),
        "authenticated_entry_count": len(receipts),
        "hash_preservation": True,
        "size_preservation": True,
        "mtime_preservation": True,
        "external_contact_count": 0,
        **dict.fromkeys(
            (
                "WEB_REQUESTS",
                "DOWNLOADS",
                "SOURCE_MUTATIONS",
                "TARGET_DOWNLOADS",
                "FABDEM_DOWNLOADS",
                "FABDEM_EXTRACTIONS",
                "MODEL_FORWARDS",
                "TRAINING_STEPS",
                "PEC_READS",
                "I15_READS",
                "CONFIRM_SCIENTIFIC_READS",
            ),
            0,
        ),
        **{k: LOCKS[k] for k in ZERO_KEYS},
        "M3_R9_STATUS": decision["M3_R9_STATUS"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", action="store_true", help="Strictly offline, read-only verification."
    )
    args = parser.parse_args()
    try:
        authenticate_head(initial=not args.verify)
        receipts, prior, opaque = authenticate()
        if args.verify:
            result = verify_run(receipts)
        else:
            artifacts, decision = collect(receipts, prior)
            result = seal_run(receipts, artifacts, decision, opaque)
        print(encode(result).decode(), end="")
    except (OSError, ValueError, KeyError, RuntimeError, ET.ParseError) as exc:
        print(
            json.dumps({"M3_R9_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
