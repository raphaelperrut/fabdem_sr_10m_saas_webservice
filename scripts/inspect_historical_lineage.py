"""Read-only I08 provenance audit; no training, preprocessing, or model forward."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/diagnostics/S01-I08-historical-lineage"
TERMS = (
    "version_5",
    "epoch=14-step=195",
    "input.tif",
    "target.tif",
    "McKinley",
    "SRTM90",
    "S2_SR_HARMONIZED",
    "DeepDEMRefinement",
    "Trainer(max_epochs",
    "save_checkpoint",
    "load_from_checkpoint",
    "mosaico_fathom",
    "gdalwarp",
    "gdalbuildvrt",
    "gdal_translate",
    "fathomdem_sr10m_sc",
)
SKIP = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "site-packages",
}
TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".ipynb",
    ".ps1",
    ".sh",
    ".toml",
    ".vrt",
    ".xml",
    ".qgs",
    ".log",
    ".csv",
}
EXTERNAL_ROOTS = (
    Path("D:/teste_fathom_SR"),
    Path("D:/fabdem_saas/fabdem"),
    Path("D:/fabdem_saas/fabdem_sr_10m_saas_webservice-main"),
    Path("D:/var"),
    Path("C:/Users/perrut/OneDrive/Documentos/Asimov/GitHub/dem_superresolution"),
    Path("C:/Users/perrut/OneDrive/Documentos/fathomdem_teste"),
)


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path: Path, origin: str) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "origin": origin,
        "sha256": file_hash(path),
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "mtime_utc": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        "class": "FACT",
        "claimed_relation": None,
        "authenticated_relation": "observed bytes only; no execution inferred",
    }


def write_json(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def git(*args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT, input=stdin)


def text_hits(text: str) -> list[dict[str, Any]]:
    rows = []
    for i, line in enumerate(text.splitlines(), 1):
        terms = [t for t in TERMS if t.lower() in line.lower()]
        if terms:
            rows.append(
                {"line": i, "terms": terms, "text": line[:2000], "line_truncated": len(line) > 2000}
            )
    return rows


def notebook_record(data: bytes, origin: str, blob: str | None = None) -> dict[str, Any]:
    nb = json.loads(data)
    cells = [
        {
            "index": i,
            "type": c["cell_type"],
            "execution_count": c.get("execution_count"),
            "outputs": c.get("outputs", []),
            "source": "".join(c.get("source", [])),
        }
        for i, c in enumerate(nb["cells"])
    ]
    semantic = json.dumps([c["source"] for c in cells], ensure_ascii=False).encode()
    return {
        "origin": origin,
        "sha256": hashlib.sha256(data).hexdigest(),
        "git_blob": blob
        or hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest(),
        "size_bytes": len(data),
        "cell_count": len(cells),
        "cells": cells,
        "semantic_source_sha256": hashlib.sha256(semantic).hexdigest(),
        "preserved_outputs_count": sum(len(c["outputs"]) for c in cells),
        "class": "FACT",
        "execution_link": "not authenticated from source alone",
    }


def audit_git(output: Path) -> None:
    entries = {}
    for line in git("rev-list", "--objects", "--all", "--reflog").decode().splitlines():
        sha, _, name = line.partition(" ")
        entries[sha] = name
    checked = git("cat-file", "--batch-check", stdin=("\n".join(entries) + "\n").encode())
    blobs = [
        (sha, int(size), entries[sha])
        for sha, kind, size in (line.split() for line in checked.decode().splitlines())
        if kind == "blob"
    ]
    hits, notebooks, candidates, exclusions = [], [], [], []
    # Batch retrieval avoids repeatedly traversing commit trees and duplicate blobs.
    selected = [b for b in blobs if b[1] <= 8_000_000]
    payload = git("cat-file", "--batch", stdin=("\n".join(b[0] for b in selected) + "\n").encode())
    offset = 0
    for sha, size, name in selected:
        end = payload.index(b"\n", offset)
        header = payload[offset:end].decode().split()
        assert header == [sha, "blob", str(size)]
        data = payload[end + 1 : end + 1 + size]
        offset = end + size + 2
        if re.search(
            r"\.ipynb$|\.ckpt$|input\.tif$|target\.tif$|hparams|tfevents|version_5", name, re.I
        ):
            candidates.append(
                {
                    "path": name,
                    "git_blob": sha,
                    "size_bytes": size,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "class": "FACT",
                }
            )
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            exclusions.append({"blob": sha, "path": name, "reason": "binary blob"})
            continue
        matched = text_hits(text)
        if matched:
            hits.append(
                {
                    "path": name,
                    "git_blob": sha,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "size_bytes": size,
                    "matches": matched,
                }
            )
        if name.endswith(".ipynb"):
            notebooks.append(notebook_record(data, f"git:{sha}:{name}", sha))
    for sha, size, name in blobs:
        if size > 8_000_000:
            exclusions.append(
                {"blob": sha, "path": name, "reason": "large binary candidate", "size": size}
            )
    write_json(
        output / "git_search.json",
        {
            "refs": git("show-ref").decode(),
            "reflogs": git("reflog", "--all", "--format=%H %gD %gs").decode(),
            "commits": git("log", "--all", "--reflog", "--format=%H %aI %s").decode(),
            "commit_count": len(git("rev-list", "--all", "--reflog").splitlines()),
            "object_count": len(entries),
            "blob_count": len(blobs),
            "text_hits": hits,
            "named_candidates": candidates,
            "exclusions": exclusions,
            "notebook_history": git(
                "log", "--all", "--reflog", "--format=%H %aI %s", "--", "models/DEM_SuperRes.ipynb"
            ).decode(),
            "notebooks": notebooks,
        },
    )
    print(f"Git: {len(blobs)} unique blobs, {len(notebooks)} notebook variants", flush=True)


def raster_header(path: Path) -> dict[str, Any]:
    with rasterio.open(path) as ds:
        return {
            "path": str(path),
            "shape": [ds.height, ds.width],
            "count": ds.count,
            "crs": str(ds.crs),
            "transform": list(ds.transform)[:6],
            "bounds": list(ds.bounds),
            "resolution": list(ds.res),
            "dtype": list(ds.dtypes),
            "nodata": ds.nodata
            if ds.nodata is None or math.isfinite(ds.nodata)
            else {"nonfinite": str(ds.nodata)},
            "scales": list(ds.scales),
            "offsets": list(ds.offsets),
            "units": list(ds.units),
            "descriptions": list(ds.descriptions),
            "mask_flags": [[str(x) for x in f] for f in ds.mask_flag_enums],
            "tags": ds.tags(),
            "class": "FACT",
            "training_class": "CANDIDATE_ONLY",
        }


def audit_local(output: Path) -> None:
    catalog, hits, notebooks, rasters, errors = [], [], [], [], []
    roots = (ROOT, *EXTERNAL_ROOTS)
    for root in roots:
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP]
            if Path(folder).is_relative_to(output):
                dirs[:] = []
                continue
            for name in names:
                p = Path(folder) / name
                if name.startswith(".env") or name.endswith(".pyc"):
                    continue
                try:
                    info = identity(p, str(root))
                    catalog.append(info)
                    if p.suffix.lower() == ".ipynb":
                        notebooks.append(notebook_record(p.read_bytes(), str(p)))
                    if p.suffix.lower() in {".tif", ".tiff", ".vrt"}:
                        rasters.append(raster_header(p))
                    if (
                        p.suffix.lower() in TEXT_SUFFIXES or name == "payload"
                    ) and p.stat().st_size <= 8_000_000:
                        try:
                            matched = text_hits(p.read_text(encoding="utf-8"))
                        except (UnicodeDecodeError, ValueError):
                            matched = []
                        if matched:
                            hits.append(
                                {
                                    "path": str(p),
                                    "sha256": info["sha256"],
                                    "matches": matched,
                                    "scope": "derived_diagnostic"
                                    if p.is_relative_to(ROOT / "outputs")
                                    else "source_or_metadata",
                                }
                            )
                except (OSError, rasterio.errors.RasterioError, ValueError) as exc:
                    errors.append({"path": str(p), "error": str(exc)})
        print(f"Local corpus catalogued: {root}", flush=True)
    archives = list((ROOT.parent).glob("fabdem_sr*.zip"))
    archives += [Path("D:/fabdem_saas/fabdem_sr_10m_saas_webservice-main.zip")]
    archives += list(EXTERNAL_ROOTS[4].glob("*.zip"))
    archive_reports = []
    for p in archives:
        ar = identity(p, "known local backup")
        ar["entries"] = []
        with zipfile.ZipFile(p) as z:
            for entry in z.infolist():
                if entry.is_dir():
                    continue
                name = entry.filename
                er: dict[str, Any] = {
                    "path": name,
                    "size_bytes": entry.file_size,
                    "zip_timestamp_unzoned": entry.date_time,
                    "crc32": entry.CRC,
                }
                if not SKIP.intersection(Path(name).parts) and not Path(name).name.startswith(
                    ".env"
                ):
                    with z.open(entry) as stream:
                        er["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
                    if name.endswith(".ipynb"):
                        notebooks.append(notebook_record(z.read(entry), f"zip:{p}!/{name}"))
                    if entry.file_size <= 8_000_000 and Path(name).suffix in TEXT_SUFFIXES:
                        try:
                            matched = text_hits(z.read(entry).decode("utf-8"))
                        except UnicodeDecodeError:
                            matched = []
                        if matched:
                            er["matches"] = matched
                ar["entries"].append(er)
        archive_reports.append(ar)
        print(f"Archive inspected without extraction: {p.name}", flush=True)
    write_json(
        output / "local_inventory.json",
        {
            "roots": list(map(str, roots)),
            "files": catalog,
            "file_count": len(catalog),
            "text_matches": hits,
            "notebooks": notebooks,
            "raster_headers": rasters,
            "archive_reports": archive_reports,
            "errors": errors,
        },
    )


def array_fingerprint(value: Any) -> dict[str, Any]:
    a = np.ascontiguousarray(value)
    header = json.dumps({"dtype": a.dtype.str, "shape": list(a.shape)}, sort_keys=True).encode()
    finite = a[np.isfinite(a)].astype("float64")
    return {
        "shape": list(a.shape),
        "dtype": str(a.dtype),
        "min": float(finite.min()) if finite.size else None,
        "max": float(finite.max()) if finite.size else None,
        "mean": float(finite.mean()) if finite.size else None,
        "std": float(finite.std()) if finite.size else None,
        "zeros": int((a == 0).sum()),
        "nan_count": int(np.isnan(a).sum()),
        "inf_count": int(np.isinf(a).sum()),
        "logical_sha256": hashlib.sha256(header + b"\0" + a.tobytes()).hexdigest(),
    }


def audit_checkpoint(output: Path) -> None:
    import torch

    torch.set_num_threads(1)
    checkpoint = ROOT / "models/deepdem_model.ckpt"
    before = identity(checkpoint, "accepted checkpoint")
    raw = torch.load(checkpoint, map_location="cpu", weights_only=True)
    leaves: list[dict[str, str]] = []
    tensors: list[dict[str, Any]] = []

    def summarize(value: Any, path: str) -> Any:
        if torch.is_tensor(value):
            fp = array_fingerprint(value.detach().cpu().numpy())
            tensors.append({"serialized_path": path, **fp})
            return {"tensor": fp}
        if isinstance(value, dict):
            return {str(k): summarize(v, path + "/" + str(k)) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [summarize(v, path + "/" + str(i)) for i, v in enumerate(value)]
        if isinstance(value, str):
            leaves.append({"serialized_path": path, "value": value})
        if isinstance(value, float) and not math.isfinite(value):
            return {"nonfinite_float": str(value)}
        if value is None or isinstance(value, (str, float, int, bool)):
            return value
        return {"type": type(value).__name__, "repr": repr(value)}

    structured = summarize(raw, "checkpoint")
    state = raw["state_dict"]
    bn = {
        k: array_fingerprint(v.numpy())
        for k, v in state.items()
        if any(s in k for s in ("running_mean", "running_var", "num_batches_tracked"))
    }
    assert file_hash(checkpoint) == before["sha256"]
    write_json(
        output / "checkpoint_full_metadata.json",
        {
            "identity": before,
            "top_level_keys": list(raw),
            "serialized_structure": structured,
            "string_leaves": leaves,
            "tensor_fingerprints": tensors,
            "batchnorm": bn,
            "state_key_count": len(state),
            "state_keys": list(state),
            "top_level_absent": [
                k
                for k in (
                    "hyper_parameters",
                    "datamodule_hyper_parameters",
                    "datamodule_state_dict",
                    "dataset",
                    "config",
                    "git_sha",
                )
                if k not in raw
            ],
            "software_torch_runtime": torch.__version__,
            "weights_only": True,
            "forward_executed": False,
            "training_executed": False,
            "bytes_unchanged": True,
        },
    )
    print(f"Checkpoint: {len(tensors)} tensors fingerprinted; no forward", flush=True)


def audit_jobs(output: Path) -> None:
    descriptors, metadata, manifests = [], [], []
    for root in (ROOT / "var", EXTERNAL_ROOTS[2] / "var", EXTERNAL_ROOTS[1]):
        for p in root.rglob("*.json"):
            data = read_json(p)
            if p.name == "metadata.json" and "artifact_id" in data:
                record = {"descriptor": identity(p, "job storage"), "data": data}
                payload = p.with_name("payload")
                if payload.exists():
                    record["payload"] = identity(payload, "job payload")
                    record["checksum_match"] = (
                        record["payload"]["sha256"] == data["checksum_sha256"]
                    )
                    if data.get("content_type", "").startswith("application/json"):
                        record["payload_json"] = read_json(payload)
                        if data.get("artifact_type") == "metadata":
                            metadata.append(
                                {
                                    "path": str(payload),
                                    "sha256": record["payload"]["sha256"],
                                    "data": record["payload_json"],
                                }
                            )
                else:
                    record["payload_absent"] = True
                descriptors.append(record)
            elif p.name == "manifest.json":
                manifests.append({"identity": identity(p, "chunk manifest"), "data": data})
            elif p.name == "metadata.json":
                metadata.append({"path": str(p), "sha256": file_hash(p), "data": data})
    db = Path("D:/var/dtm_sr/jobs-ui-real.db")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        tables = {
            t: [dict(r) for r in connection.execute("SELECT * FROM " + t)]
            for t in ("jobs", "job_artifacts", "job_events")
        }
    write_json(
        output / "job_records.json",
        {
            "descriptors": descriptors,
            "metadata": metadata,
            "chunk_manifests": manifests,
            "external_job_db": identity(db, "read-only SQLite"),
            "database_tables": tables,
        },
    )
    print(f"Jobs: {len(descriptors)} descriptors; {len(manifests)} caches", flush=True)


def verify_preservation(output: Path) -> None:
    before = read_json(output / "preservation_before.json")
    verified = {}
    for group in (
        "preserved_I06",
        "preserved_I07",
        "tracked_before",
        "source_and_reference_inputs",
    ):
        for record in before[group]:
            p = Path(record["path"])
            if (
                not p.is_file()
                or p.stat().st_size != record["size_bytes"]
                or file_hash(p) != record["sha256"]
            ):
                raise ValueError("Preservation failed: " + str(p))
        verified[group] = len(before[group])
    assert file_hash(Path(before["checkpoint"]["path"])) == before["checkpoint"]["sha256"]
    refs = {r: git("rev-parse", r).decode().strip() for r in before["refs"]}
    assert refs == before["refs"]
    assert git("branch", "--show-current").decode().strip() == before["branch"]
    assert not git("diff")
    assert not git("diff", "--cached")
    write_json(
        output / "preservation_after.json",
        {
            "verified_groups": verified,
            "refs": refs,
            "branch": before["branch"],
            "checkpoint_unchanged": True,
            "tracked_files_unchanged": True,
            "git_status": git("status", "--short").decode(),
            "new_files": git("ls-files", "--others", "--exclude-standard").decode().splitlines(),
            "completed_at_utc": datetime.now(UTC).isoformat(),
        },
    )
    print("Preservation verified; no preexisting tracked file changed", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", choices=("git", "local", "checkpoint", "jobs", "verify"), required=True
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not (args.output_dir / "preservation_before.json").is_file():
        raise ValueError("Phase 0 preservation snapshot is mandatory")
    stages = {
        "git": audit_git,
        "local": audit_local,
        "checkpoint": audit_checkpoint,
        "jobs": audit_jobs,
        "verify": verify_preservation,
    }
    stages[args.stage](args.output_dir)


if __name__ == "__main__":
    main()
