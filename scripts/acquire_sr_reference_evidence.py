#!/usr/bin/env python3
"""S02-I03 evidence acquisition, with immutable baseline and fail-closed gates.

No inference, training, empirical registration or vertical bias correction is
implemented. Public metadata fetching is bounded; elevation downloads and a
pilot are deliberately unavailable until an independently reviewed qualification
manifest exists. Every output is exclusive, never an update to an older stage.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

os.environ["GDAL_PAM_ENABLED"] = "NO"
os.environ["PROJ_NETWORK"] = "OFF"

import pyproj  # noqa: E402
import rasterio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/diagnostics/S02-I03-reference-acquisition"
HEAD = "1cf5d1924bdacc20c6498d48bc02f1bdcd01643a"
PIPELINE = "a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4"
CHECKPOINT = "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd"
SOURCE = Path("D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif")
SOURCE_SHA = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
MAIN = "dd292f0060d234f19fc1a9ac9302231aac763d01"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": sha(path), "bytes": path.stat().st_size}


def write(path, data):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def authenticate(require_manifest=True):
    if require_manifest and not (OUT / "manifest_before.json").is_file():
        raise ValueError("Phase-0 preservation manifest required before acquisition")
    refs = {
        ref: git("rev-parse", ref)
        for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1", "main", "v1.0.0^{}")
    }
    if git("branch", "--show-current") != "feature/hydrology-sr-v1.1":
        raise ValueError("Wrong branch")
    if refs != {
        "HEAD": HEAD,
        "origin/feature/hydrology-sr-v1.1": HEAD,
        "main": MAIN,
        "v1.0.0^{}": MAIN,
    }:
        raise ValueError("Protected Git identity mismatch")
    if sha(ROOT / "models/deepdem_model.ckpt") != CHECKPOINT:
        raise ValueError("Wrong checkpoint")
    if sha(SOURCE) != SOURCE_SHA:
        raise ValueError("Source identity mismatch")
    for base in (PIPELINE,):
        if git("diff", "--name-only", base, "--", "src", "models"):
            raise ValueError("Production differs from frozen scientific baseline")
    if git("ls-files", "--others", "--exclude-standard", "src", "models"):
        raise ValueError("Untracked production files")
    return refs


def initialize():
    if OUT.exists():
        raise FileExistsError("Output root already exists")
    refs = authenticate(require_manifest=False)
    protected = {ROOT / path for path in git("ls-files").splitlines()}
    for directory in (ROOT / "outputs/diagnostics").iterdir():
        if directory.name.startswith(("S01-", "S02-I01-", "S02-I02-")):
            protected.update(p for p in directory.rglob("*") if p.is_file())
    protected.update((SOURCE, Path(str(SOURCE) + ".aux.xml")))
    records = [identity(path) for path in sorted(protected)]
    versions = {}
    for package in ("rasterio", "numpy", "pyproj", "laspy", "pdal", "ruff"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "NOT_INSTALLED"
    OUT.mkdir(parents=True, exist_ok=False)
    write(
        OUT / "manifest_before.json",
        {
            "schema": "S02-I03-preservation.v1",
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "branch": git("branch", "--show-current"),
            "refs": refs,
            "SR_BASELINE_S02_V1_pipeline_SHA": PIPELINE,
            "checkpoint_SHA256": CHECKPOINT,
            "source_SHA256": SOURCE_SHA,
            "git_status_initial": git("status", "--short"),
            "environment": {
                "Python": platform.python_version(),
                "OS": platform.platform(),
                "packages": versions,
                "GDAL": rasterio.__gdal_version__,
                "PROJ": pyproj.proj_version_str,
                "PROJ_NETWORK": "OFF",
                "GDAL_PAM_ENABLED": "NO",
            },
            "protected": records,
            "script": identity(__file__),
            "scope": "Before new source search and external acquisition",
        },
    )


def inspect_source():
    authenticate()
    with rasterio.open(SOURCE) as ds:
        record = {
            **identity(SOURCE),
            "epistemic_class": "FACT",
            "crs": ds.crs.to_wkt(),
            "vertical_crs": None,
            "width": ds.width,
            "height": ds.height,
            "transform": list(ds.transform),
            "bounds": list(ds.bounds),
            "resolution": list(ds.res),
            "dtype": ds.dtypes,
            "nodata": ds.nodata,
            "scales": ds.scales,
            "offsets": ds.offsets,
            "units": ds.units,
            "tags": ds.tags(),
            "namespaced_tags": {ns: ds.tags(ns=ns) for ns in ds.tag_namespaces()},
            "band_tags": ds.tags(1),
            "mtime_utc": datetime.fromtimestamp(SOURCE.stat().st_mtime, UTC).isoformat(),
            "mtime_interpretation": "Filesystem timestamp, not acquisition epoch",
        }
    write(OUT / "source_metadata.json", record)


def search_source():
    """Bounded local documentary search, not historical SR reconstruction."""
    authenticate()
    inventory = read(ROOT / "outputs/diagnostics/S01-I08-historical-lineage/local_inventory.json")
    roots = inventory["roots"]
    terms = re.compile(
        r"mosaico_fathom_30m_3857|fathom|fabdem|copernicus|"
        r"egm2008|egm96|geoid|vertical.datum|gdalwarp|"
        r"gdalbuildvrt|gdal_translate|vshift|srcnodata|dstnodata",
        re.I,
    )
    skip = {
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
        "site-packages",
        "archived_git_objects",
        "diagnostics",
    }
    extensions = {
        ".py",
        ".txt",
        ".log",
        ".json",
        ".xml",
        ".vrt",
        ".ipynb",
        ".ps1",
        ".bat",
        ".cmd",
        ".sh",
        ".md",
        ".yml",
        ".yaml",
        ".qgs",
    }
    files, archives, matches, excluded = [], [], [], []
    seen = set()
    for root in roots:
        for directory, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip]
            for name in names:
                path = Path(directory) / name
                key = str(path.resolve()).casefold()
                if key in seen:
                    continue
                seen.add(key)
                if path.suffix.lower() in {".zip", ".qgz"}:
                    try:
                        with zipfile.ZipFile(path) as archive:
                            relevant = [
                                i.filename for i in archive.infolist() if terms.search(i.filename)
                            ]
                        archives.append(
                            {
                                **identity(path),
                                "matching_members": relevant,
                                "scope": "central directory only",
                            }
                        )
                    except (OSError, zipfile.BadZipFile) as exc:
                        excluded.append({"path": str(path), "reason": str(exc)})
                elif path.suffix.lower() in extensions:
                    if path.stat().st_size > 8_000_000:
                        excluded.append({"path": str(path), "reason": "text cap 8 MB"})
                        continue
                    try:
                        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                    except OSError as exc:
                        excluded.append({"path": str(path), "reason": str(exc)})
                        continue
                    hits = [
                        {"line": n, "text": line[:1600]}
                        for n, line in enumerate(lines, 1)
                        if terms.search(line)
                    ]
                    files.append(str(path))
                    if hits:
                        matches.append(
                            {
                                **identity(path),
                                "matches": hits[:100],
                                "total_matching_lines": len(hits),
                            }
                        )
    historical = []
    for name in (
        "powershell_history_matches.json",
        "qgis_processing_matches.json",
        "qgis_console_matches.json",
        "archive_discovery.json",
        "archived_git_search.json",
        "source_records_supplement.json",
    ):
        historical.append(identity(ROOT / "outputs/diagnostics/S01-I08-historical-lineage" / name))
    history = git(
        "log",
        "--all",
        "--format=%H %ad %s",
        "--date=iso-strict",
        "--regexp-ignore-case",
        "-G",
        terms.pattern,
        "--",
        "*.py",
        "*.md",
        "*.ipynb",
        "*.ps1",
        "*.sh",
        "*.xml",
        "*.vrt",
    )
    write(
        OUT / "source_identity_search.json",
        {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "roots": roots,
            "pattern": terms.pattern,
            "skip_directories": sorted(skip),
            "text_files_scanned": len(files),
            "scanned_files": files,
            "matches": matches,
            "archives": archives,
            "excluded": excluded,
            "git_all_refs_matching_commits": history.splitlines(),
            "prior_retained_history_evidence": historical,
            "scope_limit": (
                "Known corpus only; no email/account access; archives indexed, not executed"
            ),
            "epistemic_rule": (
                "A filename/path occurrence does not establish product identity or execution"
            ),
        },
    )


def fetch(plan_path):
    """Only public metadata, never a coverage/point cloud request."""
    authenticate()
    results_path = OUT / (Path(plan_path).stem + "_results.json")
    if results_path.exists():
        raise FileExistsError("Phase output already exists; refusing acquisition")
    plan = read(plan_path)
    target = OUT / "metadata"
    target.mkdir(exist_ok=True)
    results = []
    for item in plan:
        url, name = item["url"], item["name"]
        parsed = urlparse(url)
        if (
            item.get("kind") != "PUBLIC_METADATA"
            or parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or re.search(
                r"getcoverage|points:data|layers:data|/getdata|"
                r"\.(?:la[sz]|tiff?|h5|nc|zip)(?:[?]|$)",
                url,
                re.I,
            )
        ):
            raise ValueError("Metadata-only download policy")
        if Path(name).name != name or (target / name).exists():
            raise FileExistsError("Unsafe filename or overwrite")
        cap = min(item.get("max_bytes", 2_000_000), 5_000_000)
        entry = {**item, "timestamp_utc": datetime.now(UTC).isoformat()}
        try:
            request = Request(url, headers={"User-Agent": "SR-reference-evidence/1.0"})
            with urlopen(request, timeout=25) as response:
                content_type = response.headers.get("Content-Type", "").lower()
                if not any(t in content_type for t in ("html", "xml", "json", "pdf", "text/")):
                    raise ValueError("Response is not a supported metadata/document format")
                data = response.read(cap + 1)
                if len(data) > cap:
                    raise ValueError("Metadata exceeds registered byte cap")
                entry.update(
                    final_url=response.url,
                    status=response.status,
                    headers=dict(response.headers.items()),
                )
            with (target / name).open("xb") as stream:
                stream.write(data)
            entry.update(identity(target / name))
            entry["result"] = "DOWNLOADED_METADATA"
        except (OSError, ValueError) as exc:
            entry.update(result="FAILED_NO_FILE", reason=str(exc))
        results.append(entry)
    write(results_path, results)


def metadata_gate(candidate):
    required = (
        "provenance",
        "surface",
        "horizontal_frame",
        "vertical_frame",
        "units",
        "license",
        "quality",
        "epoch",
        "nodata",
        "support",
        "coverage",
        "temporal_control",
    )
    return (
        all(candidate.get(key) == "PASS" for key in required)
        and candidate.get("source_independence") in {"LIKELY", "CONFIRMED"}
        and candidate.get("training_independence") in {"LIKELY", "CONFIRMED"}
    )


def pilot_gate(baseline_frame, candidate):
    return (
        baseline_frame == "AUTHENTICATED"
        and metadata_gate(candidate)
        and candidate.get("qualification") == "QUALIFIED"
    )


def assess(plan_path):
    """Evaluate explicit, evidence-linked documentary checklists, not heights."""
    authenticate()
    plan = read(plan_path)
    result = []
    for candidate in plan["candidates"]:
        for evidence in candidate["evidence"]:
            if sha(evidence["path"]) != evidence["sha256"]:
                raise ValueError("Evidence identity changed")
        passed = metadata_gate(candidate["checklist"])
        result.append(
            {
                "id": candidate["id"],
                "REFERENCE_METADATA_GATE": "PASS" if passed else "FAIL",
                "classification": candidate["checklist"]["qualification"],
                "pilot_authorized": pilot_gate(
                    plan["baseline_vertical_frame"], candidate["checklist"]
                ),
                "failed_or_unresolved": {
                    k: v
                    for k, v in candidate["checklist"].items()
                    if v not in {"PASS", "LIKELY", "CONFIRMED", "QUALIFIED"}
                },
            }
        )
    # This version intentionally has no elevation downloader or pilot executor.
    write(
        OUT / "reference_metadata_gate.json",
        {
            "plan": identity(plan_path),
            "baseline_vertical_frame": plan["baseline_vertical_frame"],
            "candidates": result,
            "elevation_download_implemented": False,
            "pilot_execution_implemented": False,
            "decision_scope": "Qualification for absolute baseline elevation evaluation",
        },
    )


def preserve():
    refs = authenticate()
    before = read(OUT / "manifest_before.json")
    changed = [
        r["path"]
        for r in before["protected"]
        if not Path(r["path"]).is_file() or sha(r["path"]) != r["sha256"]
    ]
    if changed:
        raise ValueError(f"Protected files changed: {changed}")
    write(
        OUT / "manifest_after.json",
        {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "refs": refs,
            "protected_count": len(before["protected"]),
            "changed": changed,
            "checkpoint_SHA256": CHECKPOINT,
            "source_SHA256": SOURCE_SHA,
            "pipeline_SHA": PIPELINE,
            "production_diff": [],
            "git_status": git("status", "--short"),
            "script": identity(__file__),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase", choices=("init", "source", "search", "fetch", "assess", "preserve")
    )
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    if args.phase == "init":
        initialize()
    elif args.phase == "source":
        inspect_source()
    elif args.phase == "search":
        search_source()
    elif args.phase == "fetch":
        if args.plan is None:
            parser.error("fetch requires --plan")
        fetch(args.plan)
    elif args.phase == "assess":
        if args.plan is None:
            parser.error("assess requires --plan")
        assess(args.plan)
    else:
        preserve()


if __name__ == "__main__":
    main()
