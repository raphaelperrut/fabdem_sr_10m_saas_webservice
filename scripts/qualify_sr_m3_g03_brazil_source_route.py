"""R19: qualify the fixed Brazilian G03 source routes using metadata only."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import build_sr_m3_g03_route_reassessment as r18

requests = r18.requests

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R19")
OUT = DATA
HEAD = "48cd184b6e3a2e7ec7902f20e7581a571ef381e0"
R18_SHA = "888e23874dbfda6e7e35b96235920e91fb6b3157a2296eafde9beec813701122"
RESULT_KEY = "M3_G03_BRAZIL_SOURCE_ROUTE_RESULT_SHA256"
ORDER = ["FORTALEZA_MDT_2023_IDE_SEFIN", "RIO_MDT_LIDAR_2019_IPP", "INDAIATUBA_LIDAR_MDT"]
ALLOWED = {
    "docs/V1_1_S02_M3_G03_BRAZIL_SOURCE_ROUTE_SELECTION.md",
    "scripts/qualify_sr_m3_g03_brazil_source_route.py",
    "tests/unit/test_sr_m3_g03_brazil_source_route.py",
}
read, encode, receipt, require, save = r18.read, r18.encode, r18.receipt, r18.require, r18.save
GATE_ORDER = [
    "public_access",
    "dataset_license",
    "bare_earth",
    "continuous_area",
    "resolution",
    "acquisition_interval",
    "horizontal_reference",
    "vertical_reference",
    "vertical_realization",
    "EGM2008_route",
    "Sentinel_metadata",
    "source_independence",
]
ARTIFACTS = (
    "m3_r18_authentication.json",
    "m3_g03_frozen_sentinel_contract.json",
    "m3_g03_brazil_source_candidate_evidence.json",
    *[
        f"m3_g03_{city}_{kind}.json"
        for city in ("fortaleza", "rio", "indaiatuba")
        for kind in ("evidence", "vertical_audit")
    ],
)


def candidate_slug(candidate):
    require(candidate in ORDER, "UNAUTHORIZED_CANDIDATE")
    return ("fortaleza", "rio", "indaiatuba")[ORDER.index(candidate)]


def research_sequence(candidate):
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_EXISTS_USE_VERIFY")
    require((OUT / "m3_r18_authentication.json").exists(), "AUTHENTICATE_BEFORE_RESEARCH")
    index = ORDER.index(candidate) if candidate in ORDER else -1
    require(index >= 0, "UNAUTHORIZED_CANDIDATE")
    for prior in ORDER[:index]:
        path = OUT / f"m3_g03_{candidate_slug(prior)}_evidence.json"
        require(path.exists() and read(path)["status"] == "REJECTED", "FIXED_SEQUENCE_VIOLATION")


def fetch_evidence(candidate, url, label, *, params=None, head=False):
    """Retrieve bounded documents/catalog metadata; binary elevation bodies are forbidden."""
    research_sequence(candidate)
    parsed = urlparse(url)
    require(parsed.scheme == "https", "HTTPS_REQUIRED")
    lower = parsed.path.lower()
    query = (parsed.query + str(params or {})).lower()
    forbidden = (".tif", ".tiff", ".jp2", ".las", ".laz", ".zip", ".img", ".nc")
    require(
        head
        or (
            not lower.endswith(forbidden)
            and "getcoverage" not in query
            and "/exportimage" not in lower
            and "/mapserver/export" not in lower
        ),
        "SCIENTIFIC_BINARY_DOWNLOAD_FORBIDDEN",
    )
    require(Path(label).name == label, "UNSAFE_EVIDENCE_LABEL")
    path = DATA / "evidence" / candidate_slug(candidate) / label
    rp = path.with_name(path.name + ".receipt.json")
    if rp.exists():
        row = read(rp)
        require(
            row["url"] == url
            and row["params"] == params
            and row["head_only"] == head
            and row["file"] == receipt(path),
            "EVIDENCE_CACHE_DRIFT",
        )
        return path
    require(not path.exists(), "UNSEALED_EVIDENCE_FILE")
    headers = {"User-Agent": "Mozilla/5.0 (compatible; public-metadata-audit/1.0)"}
    response = requests.request(
        "HEAD" if head else "GET",
        url,
        params=params,
        stream=True,
        allow_redirects=True,
        timeout=(30, 120),
        headers=headers,
    )
    content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
    require(
        head
        or (
            not content_type.startswith("image/")
            and content_type
            not in {
                "application/zip",
                "application/octet-stream",
                "application/x-zip-compressed",
                "application/x-las",
                "application/x-laz",
                "application/x-netcdf",
            }
        ),
        "SCIENTIFIC_BINARY_CONTENT_FORBIDDEN",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    if head:
        path.write_bytes(encode(dict(response.headers)))
    else:
        size = 0
        with path.open("xb") as stream:
            for chunk in response.iter_content(65536):
                size += len(chunk)
                require(size <= 16 * 1024 * 1024, "DOCUMENT_SIZE_LIMIT_EXCEEDED")
                stream.write(chunk)
    save(
        rp,
        {
            "url": url,
            "params": params,
            "resolved_url": response.url,
            "status": response.status_code,
            "head_only": head,
            "retrieved_utc": datetime.now(UTC).isoformat(),
            "file": receipt(path),
            "content_type": response.headers.get("Content-Type"),
            "content_length": response.headers.get("Content-Length"),
            "request_headers": headers,
        },
    )
    response.close()
    print("EVIDENCE", candidate_slug(candidate), label, response.status_code, flush=True)
    return path


def vertical_gate(metadata):
    """A horizontal CRS or an Imbituba label alone cannot establish a height realization."""
    require(metadata.get("empirical_fit", False) is False, "EMPIRICAL_VERTICAL_FIT_FORBIDDEN")
    if not metadata.get("dataset_vertical_reference_evidence"):
        return "VERTICAL_REFERENCE_NOT_AUTHENTICATED"
    if not metadata.get("dataset_realization_evidence") or not metadata.get("height_type"):
        return "VERTICAL_REALIZATION_AMBIGUOUS"
    if not metadata.get("reproducible_route") or not metadata.get("route_steps"):
        return "EGM2008_ROUTE_NOT_PROVEN"
    return "PASS"


def evaluate_gates(gates):
    require(set(gates) == set(GATE_ORDER), "INCOMPLETE_GATE_SET")
    failed = [g for g in GATE_ORDER if gates[g]["status"] != "PASS"]
    return {
        "status": "REJECTED" if failed else "QUALIFIED",
        "earliest_blocker": gates[failed[0]]["blocker"] if failed else None,
        "nonpassing_gates": failed,
    }


def select_in_order(evaluator):
    """Never evaluate or substitute a later source after an earlier qualified source."""
    evaluated = []
    for candidate in ORDER:
        evidence = evaluator(candidate)
        require(evidence["candidate"] == candidate, "CANDIDATE_IDENTITY_DRIFT")
        evaluated.append(evidence)
        if evidence["status"] == "QUALIFIED":
            require(
                all(evidence["gates"][g]["status"] == "PASS" for g in GATE_ORDER),
                "QUALIFIED_WITHOUT_ALL_GATES",
            )
            return candidate, evaluated
    return "NONE", evaluated


def sentinel_summary(candidate, acquisition_interval):
    folder = DATA / "evidence" / candidate_slug(candidate)
    pages = sorted(p for p in folder.glob("sentinel_aug2026*.json") if ".receipt." not in p.name)
    require(pages, "SENTINEL_METADATA_QUERY_REQUIRED")
    items = [item for p in pages for item in read(p).get("features", [])]
    require(len({item["id"] for item in items}) == len(items), "DUPLICATE_SENTINEL_METADATA")
    require(
        not any(link["rel"] == "next" for link in read(pages[-1]).get("links", [])),
        "INCOMPLETE_SENTINEL_METADATA",
    )
    contract = read(OUT / "m3_g03_frozen_sentinel_contract.json")["contract"]
    temporal = (
        r18.sentinel_temporal_eligibility(*acquisition_interval, contract, {"items": items})
        if acquisition_interval
        else None
    )
    return {
        "collection": contract["collection"],
        "queried_interval": contract["interval_utc"],
        "pages": [{"path": p.as_posix(), **receipt(p)} for p in pages],
        "item_count": len(items),
        "temporal": temporal,
        "compatible": bool(temporal["eligible"]) if temporal else None,
        "spatial_compatibility": "NOT_REACHED_WITHOUT_TEMPORAL_ELIGIBILITY",
        "items": [
            {
                "id": i["id"],
                "datetime": i["properties"]["datetime"],
                "cloud_percent": i["properties"].get("eo:cloud_cover"),
                "geometry": i["geometry"],
                "assets_present": [a for a in contract["asset_keys"] if a in i["assets"]],
            }
            for i in items
        ],
        "spectral_pixel_reads": 0,
        "ranking_changed": False,
    }


def persist_candidate(candidate, facts, gates, vertical, spectral):
    research_sequence(candidate)
    outcome = evaluate_gates(gates)
    slug = candidate_slug(candidate)
    vertical_result = {
        "candidate": candidate,
        **vertical,
        "gate_result": vertical_gate(vertical),
        "EGM2008_route_status": "PASS" if vertical_gate(vertical) == "PASS" else "NOT_PROVEN",
        "transformations_executed": 0,
    }
    save(OUT / f"m3_g03_{slug}_vertical_audit.json", vertical_result)
    folder = DATA / "evidence" / slug
    evidence = {
        "candidate": candidate,
        **outcome,
        "facts": facts,
        "gates": gates,
        "sentinel": spectral,
        "source_family_independent_of_GeoSampa": gates["source_independence"]["status"] == "PASS",
        "source_receipts": {
            p.as_posix(): receipt(p) for p in sorted(folder.rglob("*")) if p.is_file()
        },
        "vertical_audit": receipt(OUT / f"m3_g03_{slug}_vertical_audit.json"),
        "TARGET_ELEVATION_PIXEL_READS": 0,
        "FABDEM_ELEVATION_PIXEL_READS": 0,
        "SENTINEL_SPECTRAL_PIXEL_READS": 0,
    }
    save(OUT / f"m3_g03_{slug}_evidence.json", evidence)
    print("CANDIDATE", candidate, outcome, flush=True)
    return evidence


def baseline():
    git = r18.r17.r16.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    require(
        all(
            line[3:] in ALLOWED
            for line in git("status", "--porcelain", "--untracked-files=all").splitlines()
        ),
        "UNRELATED_WORKTREE_CHANGE",
    )


def inherited_closure():
    manifest = read(r18.OUT / "result_manifest.json")
    closure = dict(manifest["inputs"])
    closure.update({(r18.OUT / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    for name in ("result_manifest.json", "decision.json"):
        closure[(r18.OUT / name).as_posix()] = receipt(r18.OUT / name)
    return closure


def authenticate():
    require(receipt(r18.OUT / "result_manifest.json")["sha256"] == R18_SHA, "R18_RESULT_DRIFT")
    path = OUT / "m3_r18_authentication.json"
    if path.exists():
        value = read(path)
        require(
            value["closure"] == inherited_closure() and value["BASELINE_HEAD"] == HEAD,
            "INHERITED_AUTHENTICATION_DRIFT",
        )
        return value
    decision = r18.verify()
    require(
        decision["M3_R18_STATUS"] == r18.STATUS and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "R18_STATUS_DRIFT",
    )
    value = {
        "BASELINE_HEAD": HEAD,
        "R18_RESULT_SHA256": R18_SHA,
        "entry_worktree_clean_observed": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "scientific_array_decoding": False,
        "closure": inherited_closure(),
    }
    save(path, value)
    contract_path = r18.OUT / "m3_g03_frozen_sentinel_contract.json"
    contract = read(contract_path)
    save(
        OUT / "m3_g03_frozen_sentinel_contract.json",
        {
            "contract": contract,
            "inherited_from": contract_path.as_posix(),
            "inherited_receipt": receipt(contract_path),
            "rules_changed": False,
        },
    )
    return value


def seal_result(auth):
    def evaluate(candidate):
        return read(OUT / f"m3_g03_{candidate_slug(candidate)}_evidence.json")

    selected, evaluated = select_in_order(evaluate)
    for e in evaluated:
        require(
            receipt(OUT / f"m3_g03_{candidate_slug(e['candidate'])}_vertical_audit.json")
            == e["vertical_audit"],
            "CANDIDATE_VERTICAL_AUDIT_DRIFT",
        )
    selected_contract = None
    if selected != "NONE":
        record = evaluated[-1]
        require(
            record["source_family_independent_of_GeoSampa"] and record["sentinel"]["compatible"],
            "SELECTED_SOURCE_NOT_QUALIFIED",
        )
        audit = read(OUT / f"m3_g03_{candidate_slug(selected)}_vertical_audit.json")
        require(audit["gate_result"] == "PASS", "SELECTED_VERTICAL_ROUTE_UNPROVEN")
        selected_contract = OUT / "m3_g03_selected_brazil_source_contract.json"
        save(
            selected_contract,
            {
                "BASELINE_HEAD": HEAD,
                "R18_RESULT_SHA256": R18_SHA,
                "selected_source": selected,
                "route_selection_only": True,
                "G03_built": False,
                "candidate_evidence": receipt(
                    OUT / f"m3_g03_{candidate_slug(selected)}_evidence.json"
                ),
                "all_gates_pass": True,
                "SPLITS_ASSIGNED": False,
            },
        )
    aggregate = {
        "CANDIDATE_ORDER": ORDER,
        "gate_order": GATE_ORDER,
        "evaluated_order": [e["candidate"] for e in evaluated],
        "selected_source": selected,
        "source_selection_only": True,
        "candidates": [
            {
                "candidate": e["candidate"],
                "status": e["status"],
                "earliest_blocker": e["earliest_blocker"],
                "evidence": receipt(OUT / f"m3_g03_{candidate_slug(e['candidate'])}_evidence.json"),
            }
            for e in evaluated
        ],
    }
    save(OUT / "m3_g03_brazil_source_candidate_evidence.json", aggregate)
    by_id = {e["candidate"]: e for e in evaluated}
    c1 = by_id[ORDER[0]]
    v1 = read(OUT / "m3_g03_fortaleza_vertical_audit.json")
    next_stages = {
        "NONE": "S02_I16A_M3_G03_BRAZIL_SOURCE_ROUTE_REASSESSMENT",
        ORDER[0]: "S02_I16A_M3_G03_FORTALEZA_BLOCK_FREEZE_AND_BUILD",
        ORDER[1]: "S02_I16A_M3_G03_RIO_BLOCK_FREEZE_AND_BUILD",
        ORDER[2]: "S02_I16A_M3_G03_INDAIATUBA_BLOCK_FREEZE_AND_BUILD",
    }
    decision = {
        "M3_R19_STATUS": "NO_QUALIFIED_BRAZIL_G03_SOURCE"
        if selected == "NONE"
        else "PASS_BRAZIL_SOURCE_ROUTE_SELECTED",
        "BASELINE_HEAD": HEAD,
        "R18_RESULT_SHA256": R18_SHA,
        "CANDIDATE_ORDER": ORDER,
        "FORTALEZA_VERTICAL_REALIZATION": v1["effective_realization"],
        "FORTALEZA_EGM2008_ROUTE_STATUS": v1["EGM2008_route_status"],
        "FORTALEZA_SENTINEL_METADATA_COMPATIBLE": c1["sentinel"]["compatible"],
        "SELECTED_SOURCE": selected,
        "SELECTED_SOURCE_CONTRACT_SHA256": receipt(selected_contract)["sha256"]
        if selected_contract
        else None,
        "TARGET_ELEVATION_PIXEL_READS": 0,
        "FABDEM_ELEVATION_PIXEL_READS": 0,
        "SENTINEL_SPECTRAL_PIXEL_READS": 0,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G03_GROUP_ELIGIBLE": False,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        **dict.fromkeys(r18.r17.ZERO_KEYS, 0),
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": next_stages[selected],
    }
    for candidate in ORDER:
        slug = candidate_slug(candidate).upper()
        e = by_id.get(candidate)
        decision[f"{slug}_STATUS"] = e["status"] if e else "NOT_EVALUATED_AFTER_SELECTION"
        decision[f"{slug}_EARLIEST_BLOCKER"] = e["earliest_blocker"] if e else None
    inputs = dict(auth["closure"])
    for e in evaluated:
        inputs.update(e["source_receipts"])
    script = ROOT / "scripts/qualify_sr_m3_g03_brazil_source_route.py"
    inputs[script.as_posix()] = receipt(script)
    r18.r17.r16.check_receipts(inputs, "R19_FINAL_G01_G02_R18_EVIDENCE_PRESERVATION")
    names = [name for name in ARTIFACTS if (OUT / name).exists()]
    if selected_contract:
        names.append(selected_contract.name)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_BRAZIL_SOURCE_ROUTE.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in names},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(decision["M3_R19_STATUS"], digest, flush=True)


def verify(out=OUT):
    """Offline authentication of exact bytes; no acquisition or scientific recomputation."""
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    require(
        decision["BASELINE_HEAD"] == HEAD
        and decision["R18_RESULT_SHA256"] == R18_SHA
        and decision["CANDIDATE_ORDER"] == ORDER,
        "DECISION_IDENTITY_DRIFT",
    )
    r18.r17.r16.check_receipts(
        {(out / n).as_posix(): v for n, v in manifest["artifacts"].items()}, "R19_ARTIFACT_DRIFT"
    )
    r18.r17.r16.check_receipts(manifest["inputs"], "R19_INPUT_DRIFT")
    auth = read(out / "m3_r18_authentication.json")
    require(
        all(manifest["inputs"].get(p) == v for p, v in auth["closure"].items()),
        "INHERITED_CLOSURE_DROPPED",
    )
    require(
        decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
        and not decision["SPLITS_ASSIGNED"]
        and decision["G01_UNCHANGED"]
        and decision["G02_UNCHANGED"]
        and not decision["G03_GROUP_ELIGIBLE"],
        "GROUP_ELIGIBILITY_DRIFT",
    )
    require(
        all(
            decision[k] == 0
            for k in (
                *r18.r17.ZERO_KEYS,
                "TARGET_ELEVATION_PIXEL_READS",
                "FABDEM_ELEVATION_PIXEL_READS",
                "SENTINEL_SPECTRAL_PIXEL_READS",
            )
        )
        and not decision["EXTERNAL_CONTACT_ALLOWED"]
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_DRIFT",
    )
    require(
        all(decision[f"{g}_SPLIT"] == "UNASSIGNED" for g in ("G01", "G02", "G03")), "SPLIT_DRIFT"
    )
    aggregate = read(out / "m3_g03_brazil_source_candidate_evidence.json")
    expected = {
        "m3_r18_authentication.json",
        "m3_g03_frozen_sentinel_contract.json",
        "m3_g03_brazil_source_candidate_evidence.json",
    }
    for candidate in aggregate["evaluated_order"]:
        for kind in ("evidence", "vertical_audit"):
            expected.add(f"m3_g03_{candidate_slug(candidate)}_{kind}.json")
    if decision["SELECTED_SOURCE"] != "NONE":
        expected.add("m3_g03_selected_brazil_source_contract.json")
    require(set(manifest["artifacts"]) == expected, "ARTIFACT_SET_DRIFT")
    require(
        aggregate["evaluated_order"] == ORDER[: len(aggregate["evaluated_order"])],
        "CANDIDATE_ORDER_DRIFT",
    )
    if decision["SELECTED_SOURCE"] == "NONE":
        require(
            decision["M3_R19_STATUS"] == "NO_QUALIFIED_BRAZIL_G03_SOURCE"
            and all(
                read(out / f"m3_g03_{candidate_slug(c)}_evidence.json")["status"] == "REJECTED"
                for c in ORDER
            ),
            "UNSUPPORTED_ZERO_CANDIDATE_DECISION",
        )
        require(
            not (out / "m3_g03_selected_brazil_source_contract.json").exists(),
            "UNEXPECTED_SELECTED_CONTRACT",
        )
    else:
        selected = decision["SELECTED_SOURCE"]
        path = out / "m3_g03_selected_brazil_source_contract.json"
        e = read(out / f"m3_g03_{candidate_slug(selected)}_evidence.json")
        require(
            decision["M3_R19_STATUS"] == "PASS_BRAZIL_SOURCE_ROUTE_SELECTED"
            and receipt(path)["sha256"] == decision["SELECTED_SOURCE_CONTRACT_SHA256"]
            and read(path)["selected_source"] == selected
            and aggregate["evaluated_order"][-1] == selected
            and e["source_family_independent_of_GeoSampa"]
            and all(e["gates"][g]["status"] == "PASS" for g in GATE_ORDER),
            "SELECTED_SOURCE_CONTRACT_DRIFT",
        )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--candidate", choices=ORDER)
    parser.add_argument("--fetch-url")
    parser.add_argument("--label")
    parser.add_argument("--head", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_EXISTS_USE_VERIFY")
    baseline()
    auth = authenticate()
    if args.fetch_url:
        require(args.candidate and args.label, "FETCH_ARGUMENTS_REQUIRED")
        fetch_evidence(args.candidate, args.fetch_url, args.label, head=args.head)
        return
    if not args.authenticate:
        seal_result(auth)


if __name__ == "__main__":
    main()
