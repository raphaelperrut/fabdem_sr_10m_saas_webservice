"""R20 metadata-only, sequential South America G03 route qualification.

Research is staged and append-only. Verification imports no network, raster or
model client and authenticates opaque historical bytes without decoding arrays.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

if __name__ == "__main__":
    sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-R20")
R19 = Path("D:/teste_fathom_SR/S02-I16A-M3-R19")
HEAD = "ef6dbc36c5bc607e9711f83fd299ad92e40710be"
R19_SHA = "186d2c81d00552eaa27269fe9c763fc8886f07e82d93981784207a4fd694d601"
RESULT_KEY = "M3_G03_SOUTH_AMERICA_SOURCE_ROUTE_RESULT_SHA256"
ORDER = ["BOGOTA_MDT_2025_IDECA", "MEDELLIN_DTM_2025", "URUGUAY_IDEUY_URBAN_MDT_2017_2018"]
SLUGS = ["bogota", "medellin", "uruguay"]
GATE_ORDER = [
    "Sentinel_metadata",
    "scientific_download",
    "dataset_license",
    "bare_earth",
    "continuous_area",
    "resolution",
    "acquisition_provenance",
    "horizontal_reference",
    "vertical_reference_realization",
    "EGM2008_route",
    "source_independence",
]
ALLOWED = {
    "docs/V1_1_S02_M3_G03_SOUTH_AMERICA_SOURCE_ROUTE_SELECTION.md",
    "scripts/qualify_sr_m3_g03_south_america_source_route.py",
    "tests/unit/test_sr_m3_g03_south_america_source_route.py",
}
ZERO_KEYS = [
    "TARGET_ELEVATION_PIXEL_READS",
    "FABDEM_ELEVATION_PIXEL_READS",
    "SENTINEL_SPECTRAL_PIXEL_READS",
    "REAL_MODEL_FORWARDS",
    "M3_TRAINING_STEPS",
    "G03_TARGET_DOWNLOAD_BYTES",
    "EMAILS_SENT",
    "MESSAGES_SENT",
    "PROVIDER_CONTACT_ACTIONS",
]
NEXT = dict(
    zip(
        ORDER,
        [
            "S02_I16A_M3_G03_BOGOTA_BLOCK_FREEZE_AND_BUILD",
            "S02_I16A_M3_G03_MEDELLIN_BLOCK_FREEZE_AND_BUILD",
            "S02_I16A_M3_G03_URUGUAY_BLOCK_FREEZE_AND_BUILD",
        ],
        strict=True,
    )
)
NEXT["NONE"] = "S02_I16A_M3_G03_GLOBAL_SOURCE_ROUTE_SELECTION"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def receipt(path):
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    require(
        (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
        "FILE_CHANGED_DURING_HASH",
    )
    return {"sha256": digest.hexdigest(), "bytes": after.st_size, "mtime_ns": after.st_mtime_ns}


def save(path, value):
    require(not path.exists(), f"IMMUTABLE_OUTPUT_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def check_receipts(closure):
    for index, (path, expected) in enumerate(closure.items(), 1):
        require(receipt(Path(path)) == expected, f"INPUT_DRIFT: {path}")
        if index % 2000 == 0:
            print(f"Authenticated {index}/{len(closure)}", flush=True)


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], cwd=ROOT, text=True
    ).strip()


def baseline():
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    changes = git("status", "--porcelain", "--untracked-files=all")
    require(all(line[3:] in ALLOWED for line in changes.splitlines()), "UNRELATED_WORKTREE_CHANGE")


def inherited_closure():
    require(receipt(R19 / "result_manifest.json")["sha256"] == R19_SHA, "R19_RESULT_DRIFT")
    manifest = read(R19 / "result_manifest.json")
    require(
        read(R19 / "decision.json")
        == {
            **manifest["decision"],
            "M3_G03_BRAZIL_SOURCE_ROUTE_RESULT_SHA256": R19_SHA,
        },
        "R19_DECISION_DRIFT",
    )
    closure = dict(manifest["inputs"])
    closure.update({(R19 / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    for name in ("result_manifest.json", "decision.json"):
        closure[(R19 / name).as_posix()] = receipt(R19 / name)
    return closure


def authenticate():
    baseline()
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    path = OUT / "m3_r19_authentication.json"
    closure = inherited_closure()
    if path.exists():
        auth = read(path)
        require(auth["closure"] == closure and auth["BASELINE_HEAD"] == HEAD, "AUTH_DRIFT")
        return auth
    # The inherited verifier authenticates G01/G02 and all earlier sealed inputs.
    import qualify_sr_m3_g03_brazil_source_route as r19

    decision = r19.verify()
    require(
        decision["SELECTED_SOURCE"] == "NONE" and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "R19_STATE_DRIFT",
    )
    auth = {
        "BASELINE_HEAD": HEAD,
        "R19_RESULT_SHA256": R19_SHA,
        "entry_worktree_clean_observed": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "scientific_array_decoding": False,
        "closure": closure,
    }
    save(path, auth)
    source = R19 / "m3_g03_frozen_sentinel_contract.json"
    save(
        OUT / "m3_g03_frozen_sentinel_contract.json",
        {
            "contract": read(source)["contract"],
            "inherited_from": source.as_posix(),
            "inherited_receipt": receipt(source),
            "rules_changed": False,
        },
    )
    return auth


def slug(candidate):
    require(candidate in ORDER, "UNAUTHORIZED_CANDIDATE")
    return SLUGS[ORDER.index(candidate)]


def sequence(candidate):
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    require((OUT / "m3_r19_authentication.json").exists(), "AUTHENTICATE_BEFORE_RESEARCH")
    slug(candidate)
    require(
        not (OUT / f"m3_g03_{slug(candidate)}_evidence.json").exists(), "CANDIDATE_ALREADY_CLOSED"
    )
    for prior in ORDER[: ORDER.index(candidate)]:
        path = OUT / f"m3_g03_{slug(prior)}_evidence.json"
        require(path.exists() and read(path)["status"] == "REJECTED", "FIXED_SEQUENCE_VIOLATION")


def public_url(candidate, url):
    host = urlparse(url).hostname or ""
    domains = [
        ("ideca.gov.co", "catastrobogota.gov.co", "datosabiertos.bogota.gov.co"),
        ("medellin.gov.co",),
        ("gub.uy", "ide.uy", "catalogodatos.gub.uy"),
    ][ORDER.index(candidate)]
    require(
        urlparse(url).scheme == "https"
        and any(host == d or host.endswith("." + d) for d in domains),
        "OFFICIAL_DOCUMENT_URL_REQUIRED",
    )
    lower = url.lower()
    require(
        not any(
            t in lower
            for t in (
                ".tif",
                ".jp2",
                ".zip",
                ".las",
                ".laz",
                ".img",
                ".nc",
                "getcoverage",
                "exportimage",
                "getmap",
                "getfeatureinfo",
                "/export",
                "/identify",
            )
        ),
        "SCIENTIFIC_OR_RENDER_ENDPOINT_FORBIDDEN",
    )


def fetch_evidence(candidate, url, label):
    """Only bounded official text/JSON/PDF documents. No arbitrary asset bodies."""
    sequence(candidate)
    public_url(candidate, url)
    require(Path(label).name == label and label not in ("", ".", ".."), "UNSAFE_LABEL")
    import requests

    path = OUT / "evidence" / slug(candidate) / label
    require(not path.exists(), "EVIDENCE_ALREADY_EXISTS")
    with requests.get(url, stream=True, allow_redirects=False, timeout=(20, 60)) as response:
        require(response.status_code == 200, f"DOCUMENT_HTTP_{response.status_code}")
        content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
        require(
            content_type.startswith("text/")
            or content_type
            in (
                "application/json",
                "application/pdf",
                "application/xml",
                "application/geo+json",
            ),
            "SCIENTIFIC_BINARY_CONTENT_FORBIDDEN",
        )
        body = bytearray()
        for chunk in response.iter_content(65536):
            body.extend(chunk)
            require(len(body) <= 16 * 1024 * 1024, "DOCUMENT_SIZE_LIMIT")
        require(
            not bytes(body).startswith((b"II*\x00", b"MM\x00*", b"PK\x03\x04")),
            "SCIENTIFIC_BINARY_MAGIC_FORBIDDEN",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(body)
        save(
            path.with_name(path.name + ".receipt.json"),
            {
                "url": url,
                "status": response.status_code,
                "content_type": content_type,
                "retrieved_utc": datetime.now(UTC).isoformat(),
                "file": receipt(path),
                "document_only": True,
            },
        )
    return path


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def capture_observation(candidate, url, label, observation):
    """Persist a public web-tool transcription, explicitly distinct from source bytes."""
    sequence(candidate)
    public_url(candidate, url)
    require(Path(label).name == label and label not in ("", ".", ".."), "UNSAFE_LABEL")
    path = OUT / "evidence" / slug(candidate) / label
    save(
        path,
        {
            "url": url,
            "observation": observation,
            "representation": "PUBLIC_WEB_TOOL_EXTRACT_NOT_ORIGINAL_HTTP_BYTES",
        },
    )
    save(
        path.with_name(path.name + ".receipt.json"),
        {
            "url": url,
            "file": receipt(path),
            "original_document_sha256": None,
            "transport": "public_web_search_or_open",
            "retrieved_utc": datetime.now(UTC).isoformat(),
            "hash_scope": "saved_observation_only",
            "document_only": True,
        },
    )
    return path


def temporal_gate(proof, contract):
    """An uncertain date envelope is never promoted to an exact flight interval."""
    if not proof.get("acquisition_envelope") or not proof.get("official_acquisition_evidence"):
        return {
            "status": "UNKNOWN",
            "blocker": "ACQUISITION_INTERVAL_NOT_AUTHENTICATED",
            "compatible": None,
            "item_query_performed": False,
            "items": [],
        }
    start, end = map(instant, proof["acquisition_envelope"])
    require(start <= end, "INVALID_ACQUISITION_INTERVAL")
    frozen_start, frozen_end = map(instant, contract["interval_utc"].split("/"))
    delta = timedelta(days=contract["maximum_absolute_offset_days"])
    # Conservative rejection: even ANY possible reference date in the envelope fails.
    empty = end + delta < frozen_start or start - delta > frozen_end
    return {
        "status": "FAIL" if empty else "UNKNOWN",
        "blocker": "FROZEN_OFFSET_WINDOW_NONINTERSECTION"
        if empty
        else "EXACT_ACQUISITION_AND_SENTINEL_ITEMS_NOT_AUTHENTICATED",
        "compatible": False if empty else None,
        "acquisition_envelope": proof["acquisition_envelope"],
        "envelope_is_exact_flight_interval": proof.get("exact_interval", False),
        "latest_possible_reference_plus_offset": (end + delta).isoformat(),
        "frozen_interval": contract["interval_utc"],
        "maximum_absolute_offset_days": contract["maximum_absolute_offset_days"],
        "all_possible_reference_dates_excluded": empty,
        "item_query_performed": False,
        "items": [],
        "spatial_compatibility": "NOT_REACHED",
        "spectral_pixel_reads": 0,
    }


def vertical_gate(metadata):
    require(not metadata.get("empirical_fit"), "EMPIRICAL_VERTICAL_FIT_FORBIDDEN")
    if not metadata.get("dataset_vertical_reference_evidence"):
        return "VERTICAL_REFERENCE_NOT_AUTHENTICATED"
    if not all(
        metadata.get(k)
        for k in (
            "height_type",
            "vertical_datum",
            "effective_realization",
            "dataset_realization_evidence",
        )
    ):
        return "VERTICAL_REALIZATION_AMBIGUOUS"
    if not metadata.get("reproducible_route") or not metadata.get("route_steps"):
        return "EGM2008_ROUTE_NOT_PROVEN"
    return "PASS"


def evaluate_gates(evaluator):
    """Lazy ordered gates: never invoke a downstream evaluator after a hard blocker."""
    gates = {}
    blocker = None
    for gate in GATE_ORDER:
        if blocker:
            gates[gate] = {"status": "NOT_REACHED", "blocker": None}
        else:
            row = evaluator(gate)
            require(row["status"] in ("PASS", "FAIL", "UNKNOWN"), "INVALID_GATE_STATUS")
            require(row["status"] == "PASS" or row.get("blocker"), "MISSING_BLOCKER")
            gates[gate] = row
            if row["status"] != "PASS":
                blocker = row["blocker"]
    return {
        "status": "REJECTED" if blocker else "QUALIFIED",
        "earliest_blocker": blocker,
        "gates": gates,
    }


def select_in_order(evaluator):
    evaluated = []
    for candidate in ORDER:
        evidence = evaluator(candidate)
        require(evidence["candidate"] == candidate, "CANDIDATE_IDENTITY_DRIFT")
        evaluated.append(evidence)
        if evidence["status"] == "QUALIFIED":
            require(
                set(evidence["gates"]) == set(GATE_ORDER)
                and all(evidence["gates"][g]["status"] == "PASS" for g in GATE_ORDER),
                "QUALIFIED_WITHOUT_ALL_GATES",
            )
            require(
                evidence["source_family_independent_of_GeoSampa"] is True,
                "GEOSAMPA_INDEPENDENCE_REQUIRED",
            )
            require(evidence["sentinel"]["compatible"] is True, "SENTINEL_PASS_REQUIRED")
            require(vertical_gate(evidence["vertical"]) == "PASS", "VERTICAL_PASS_REQUIRED")
            return candidate, evaluated
        require(evidence["status"] == "REJECTED", "INVALID_CANDIDATE_STATUS")
    return "NONE", evaluated


def record_temporal_rejection(candidate, proof):
    """Persist gate-one rejection; no later scientific/access/vertical gates are run."""
    sequence(candidate)
    contract = read(OUT / "m3_g03_frozen_sentinel_contract.json")["contract"]
    folder = OUT / "evidence" / slug(candidate)
    sources = {p.as_posix(): receipt(p) for p in sorted(folder.rglob("*")) if p.is_file()}
    require(sources and proof.get("sources"), "OFFICIAL_EVIDENCE_REQUIRED")
    for source in proof["sources"]:
        require(source["path"] in sources, "UNSEALED_SOURCE_REFERENCE")
        public_url(candidate, source["url"])
        require(
            read(Path(source["path"] + ".receipt.json"))["url"] == source["url"], "SOURCE_URL_DRIFT"
        )
    sentinel = temporal_gate(proof, contract)
    require(sentinel["status"] != "PASS", "USE_FULL_GATES_FOR_QUALIFIED_SOURCE")
    outcome = evaluate_gates(lambda name: sentinel if name == "Sentinel_metadata" else None)
    vertical = {
        "candidate": candidate,
        "status": "NOT_REACHED_AFTER_SENTINEL_BLOCKER",
        "height_type": None,
        "vertical_datum": None,
        "effective_realization": None,
        "dataset_vertical_reference_evidence": None,
        "dataset_realization_evidence": None,
        "reproducible_route": False,
        "route_steps": [],
        "empirical_fit": False,
        "EGM2008_route_status": "NOT_REACHED",
        "transformations_executed": 0,
        "horizontal_crs_does_not_authenticate_vertical": True,
    }
    vp = OUT / f"m3_g03_{slug(candidate)}_vertical_audit.json"
    save(vp, vertical)
    evidence = {
        "candidate": candidate,
        **outcome,
        "proof": proof,
        "sentinel": sentinel,
        "vertical": vertical,
        "vertical_audit": receipt(vp),
        "source_receipts": sources,
        "source_family_independent_of_GeoSampa": None,
        "independence_gate_status": "NOT_REACHED",
        **dict.fromkeys(ZERO_KEYS, 0),
    }
    save(OUT / f"m3_g03_{slug(candidate)}_evidence.json", evidence)
    print(candidate, outcome["earliest_blocker"], flush=True)
    return evidence


def build_decision(evaluated, selected, contract_sha):
    decision = {
        "M3_R20_STATUS": "NO_QUALIFIED_SOUTH_AMERICA_G03_SOURCE"
        if selected == "NONE"
        else "PASS_SOUTH_AMERICA_SOURCE_ROUTE_SELECTED",
        "BASELINE_HEAD": HEAD,
        "R19_RESULT_SHA256": R19_SHA,
        "CANDIDATE_ORDER": ORDER,
        "SELECTED_SOURCE": selected,
        "SELECTED_SOURCE_CONTRACT_SHA256": contract_sha,
        **dict.fromkeys(ZERO_KEYS, 0),
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "G03_GROUP_ELIGIBLE": False,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": NEXT[selected],
    }
    by_id = {e["candidate"]: e for e in evaluated}
    for candidate in ORDER:
        prefix = slug(candidate).upper()
        evidence = by_id.get(candidate)
        decision[prefix + "_STATUS"] = (
            evidence["status"] if evidence else "NOT_EVALUATED_AFTER_SELECTION"
        )
        decision[prefix + "_EARLIEST_BLOCKER"] = evidence["earliest_blocker"] if evidence else None
        decision[prefix + "_SENTINEL_METADATA_COMPATIBLE"] = (
            evidence["sentinel"]["compatible"] if evidence else None
        )
        decision[prefix + "_VERTICAL_REALIZATION"] = (
            evidence["vertical"].get("effective_realization") or "NOT_REACHED"
            if evidence
            else "NOT_EVALUATED_AFTER_SELECTION"
        )
    for field, candidate, gate in (
        ("BOGOTA_SCIENTIFIC_DOWNLOAD", ORDER[0], "scientific_download"),
        ("BOGOTA_LICENSE", ORDER[0], "dataset_license"),
        ("BOGOTA_EGM2008_ROUTE_STATUS", ORDER[0], "EGM2008_route"),
        ("URUGUAY_VERTICAL_REFERENCE", ORDER[2], "vertical_reference_realization"),
    ):
        e = by_id.get(candidate)
        decision[field] = e["gates"][gate]["status"] if e else "NOT_EVALUATED_AFTER_SELECTION"
    return decision


def seal():
    baseline()
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    auth = read(OUT / "m3_r19_authentication.json")
    selected, evaluated = select_in_order(lambda c: read(OUT / f"m3_g03_{slug(c)}_evidence.json"))
    selected_path = None
    if selected != "NONE":
        selected_path = OUT / "m3_g03_selected_south_america_source_contract.json"
        save(selected_path, selected_contract(evaluated[-1]))
    aggregate = {
        "CANDIDATE_ORDER": ORDER,
        "gate_order": GATE_ORDER,
        "evaluated_order": [e["candidate"] for e in evaluated],
        "selected_source": selected,
        "source_selection_only": True,
        "G03_built": False,
        "candidates": [
            {
                "candidate": e["candidate"],
                "status": e["status"],
                "earliest_blocker": e["earliest_blocker"],
                "evidence": receipt(OUT / f"m3_g03_{slug(e['candidate'])}_evidence.json"),
            }
            for e in evaluated
        ],
    }
    save(OUT / "m3_g03_south_america_candidate_evidence.json", aggregate)
    names = [
        "m3_r19_authentication.json",
        "m3_g03_frozen_sentinel_contract.json",
        "m3_g03_south_america_candidate_evidence.json",
    ]
    inputs = dict(auth["closure"])
    for e in evaluated:
        inputs.update(e["source_receipts"])
        names.extend(
            f"m3_g03_{slug(e['candidate'])}_{kind}.json" for kind in ("evidence", "vertical_audit")
        )
    for name in ALLOWED:
        inputs[(ROOT / name).as_posix()] = receipt(ROOT / name)
    if selected_path:
        names.append(selected_path.name)
    decision = build_decision(
        evaluated, selected, receipt(selected_path)["sha256"] if selected_path else None
    )
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_SOUTH_AMERICA_SOURCE_ROUTE.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {n: receipt(OUT / n) for n in names},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(decision["M3_R20_STATUS"], digest, flush=True)


def selected_contract(evidence):
    """A qualified route freezes public provenance; it does not build a block."""
    require(evidence["status"] == "QUALIFIED", "QUALIFIED_SOURCE_REQUIRED")
    return {
        "BASELINE_HEAD": HEAD,
        "R19_RESULT_SHA256": R19_SHA,
        "selected_source": evidence["candidate"],
        "route_selection_only": True,
        "G03_built": False,
        "SPLITS_ASSIGNED": False,
        "all_gates_pass": True,
        "candidate_evidence": receipt(OUT / f"m3_g03_{slug(evidence['candidate'])}_evidence.json"),
        "vertical": evidence["vertical"],
        "sentinel": evidence["sentinel"],
        "source_family_independent_of_GeoSampa": True,
    }


def verify(out=OUT):
    """Offline read-only identity, closure and decision verification; no scientific work."""
    baseline()
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    auth = read(out / "m3_r19_authentication.json")
    require(
        auth["BASELINE_HEAD"] == HEAD and auth["R19_RESULT_SHA256"] == R19_SHA,
        "AUTH_IDENTITY_DRIFT",
    )
    closure = inherited_closure()
    require(
        auth["closure"] == closure
        and all(manifest["inputs"].get(p) == v for p, v in closure.items()),
        "INHERITED_CLOSURE_DROPPED",
    )
    check_receipts(manifest["inputs"])
    check_receipts({(out / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    frozen = read(out / "m3_g03_frozen_sentinel_contract.json")
    require(
        frozen
        == {
            "contract": read(R19 / "m3_g03_frozen_sentinel_contract.json")["contract"],
            "inherited_from": (R19 / "m3_g03_frozen_sentinel_contract.json").as_posix(),
            "inherited_receipt": receipt(R19 / "m3_g03_frozen_sentinel_contract.json"),
            "rules_changed": False,
        },
        "FROZEN_SENTINEL_DRIFT",
    )
    selected, evaluated = select_in_order(lambda c: read(out / f"m3_g03_{slug(c)}_evidence.json"))
    selected_path = out / "m3_g03_selected_south_america_source_contract.json"
    contract_sha = receipt(selected_path)["sha256"] if selected != "NONE" else None
    require(
        decision == {**build_decision(evaluated, selected, contract_sha), RESULT_KEY: digest},
        "DECISION_STATE_DRIFT",
    )
    expected = {
        "m3_r19_authentication.json",
        "m3_g03_frozen_sentinel_contract.json",
        "m3_g03_south_america_candidate_evidence.json",
    }
    aggregate = read(out / "m3_g03_south_america_candidate_evidence.json")
    require(
        aggregate["CANDIDATE_ORDER"] == ORDER
        and aggregate["gate_order"] == GATE_ORDER
        and aggregate["evaluated_order"] == [e["candidate"] for e in evaluated]
        and aggregate["selected_source"] == selected
        and aggregate["G03_built"] is False,
        "AGGREGATE_DRIFT",
    )
    for e, summary in zip(evaluated, aggregate["candidates"], strict=True):
        vp = out / f"m3_g03_{slug(e['candidate'])}_vertical_audit.json"
        ep = out / f"m3_g03_{slug(e['candidate'])}_evidence.json"
        expected.update((vp.name, ep.name))
        require(
            summary
            == {
                "candidate": e["candidate"],
                "status": e["status"],
                "earliest_blocker": e["earliest_blocker"],
                "evidence": receipt(ep),
            },
            "CANDIDATE_SUMMARY_DRIFT",
        )
        require(
            read(vp) == e["vertical"] and receipt(vp) == e["vertical_audit"], "VERTICAL_AUDIT_DRIFT"
        )
        if e["gates"]["Sentinel_metadata"]["status"] != "PASS":
            temporal = temporal_gate(e["proof"], frozen["contract"])
            outcome = evaluate_gates(
                lambda name, row=temporal: row if name == "Sentinel_metadata" else None
            )
            require(
                all(e[k] == v for k, v in outcome.items()) and e["sentinel"] == temporal,
                "GATE_SEQUENCE_DRIFT",
            )
        require(all(e[k] == 0 for k in ZERO_KEYS), "SCIENTIFIC_OR_CONTACT_ACTIVITY")
        require(
            all(manifest["inputs"].get(p) == v for p, v in e["source_receipts"].items()),
            "EVIDENCE_CLOSURE_DROPPED",
        )
        require(e["proof"]["sources"], "MISSING_OFFICIAL_SOURCES")
        for source in e["proof"]["sources"]:
            public_url(e["candidate"], source["url"])
            path = Path(source["path"])
            require(path.as_posix() in e["source_receipts"], "SOURCE_RECEIPT_MISSING")
            source_receipt = read(path.with_name(path.name + ".receipt.json"))
            require(
                source_receipt["url"] == source["url"]
                and source_receipt["file"] == e["source_receipts"][path.as_posix()],
                "SOURCE_PROVENANCE_DRIFT",
            )
    if selected != "NONE":
        expected.add(selected_path.name)
        require(read(selected_path) == selected_contract(evaluated[-1]), "SELECTED_CONTRACT_DRIFT")
        require(aggregate["evaluated_order"][-1] == selected, "RESEARCH_AFTER_SELECTION")
    else:
        require(not selected_path.exists(), "UNEXPECTED_SELECTED_CONTRACT")
    require(set(manifest["artifacts"]) == expected, "ARTIFACT_SET_DRIFT")
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--seal", action="store_true")
    parser.add_argument("--candidate", choices=ORDER)
    parser.add_argument("--fetch-url")
    parser.add_argument("--label")
    args = parser.parse_args()
    if args.verify:
        require(
            not (args.authenticate or args.seal or args.fetch_url or args.candidate or args.label),
            "VERIFY_MUST_BE_EXCLUSIVE",
        )
        verify()
    elif args.authenticate:
        authenticate()
    elif args.seal:
        seal()
    elif args.fetch_url:
        require(args.candidate and args.label, "FETCH_ARGUMENTS_REQUIRED")
        baseline()
        fetch_evidence(args.candidate, args.fetch_url, args.label)
    else:
        parser.error("Choose --authenticate, --fetch-url, --seal or --verify")


if __name__ == "__main__":
    main()
