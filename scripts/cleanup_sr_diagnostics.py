#!/usr/bin/env python3
"""I12 phase00: inventoried, hash-pinned SAFE cleanup; OPTIONAL is never deleted."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["GDAL_PAM_ENABLED"] = "NO"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/diagnostics/S02-I12-cleanup"
HEAD = "4b5d2c1ee3aa022d9cf9f99e78a3abe28259a936"
M1_SHA = "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e"
I11_DECISION_SHA = "fbb04822e2754327206206b12c370d52602480694bd755aedeee3ebf9f7cdb5d"
CLASSES = ("PRESERVE_ALWAYS", "SAFE_TO_DELETE", "OPTIONAL_LARGE_ARTIFACT", "UNKNOWN_PRESERVE")
CACHES = (".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__")
GIB = 1024**3


def now():
    return datetime.now(UTC).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, obj):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    path = Path(path).resolve()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha(path)}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def git(*args, root=ROOT):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def tracked_paths(root=ROOT):
    return {
        str((root / p).resolve()).casefold()
        for p in git("ls-files", "-z", root=root).split("\0")
        if p
    }


def safe_root(path, root=ROOT):
    """Resolve each target, reject links/junctions and all non-authorized roots."""
    original = Path(os.path.abspath(path))
    resolved_root = root.resolve()
    if not original.is_relative_to(resolved_root):
        return False
    for p in (original, *original.parents):
        if p == resolved_root:
            break
        if is_link(p):
            return False
    resolved = original.resolve()
    return resolved.is_relative_to(resolved_root / "outputs/diagnostics") or any(
        resolved.is_relative_to(resolved_root / name) for name in CACHES
    )


def is_link(path):
    if path.is_symlink():
        return True
    # Python3.11 has no Path.is_junction; this checks Windows mount-point reparse tags.
    return path.exists() and getattr(path.lstat(), "st_reparse_tag", 0) == 0xA0000003


def walk_files(folder):
    """No following directory links; every deletion later uses a single unlink."""
    if not folder.exists():
        return
    for parent, directories, files in os.walk(folder, followlinks=False):
        directories[:] = [d for d in directories if not is_link(Path(parent) / d)]
        for name in files:
            yield Path(parent) / name


def path_key(value, root=ROOT):
    if not isinstance(value, str) or not re.match(r"^(?:[A-Za-z]:[/\\]|outputs[/\\])", value):
        return None
    value = value.replace("\\", "/")
    if value.startswith("outputs/"):
        value = str(root).replace("\\", "/") + "/" + value
    return os.path.normpath(value).replace("\\", "/").casefold()


def reference_index(files, root=ROOT):
    keys = {path_key(str(p.absolute()), root): p for p in files}
    graph, references, hashes = defaultdict(set), defaultdict(set), defaultdict(set)
    decisions, reports = set(), set()

    def visit(obj, source_key, source_relative):
        if isinstance(obj, dict):
            key = path_key(obj.get("path"), root)
            if key and isinstance(obj.get("sha256"), str):
                hashes[key].add(obj["sha256"])
            for value in obj.values():
                visit(value, source_key, source_relative)
        elif isinstance(obj, list):
            for value in obj:
                visit(value, source_key, source_relative)
        elif isinstance(obj, str):
            key = path_key(obj, root)
            if key in keys:
                graph[source_key].add(key)
                references[key].add(source_relative)
                if "decision" in Path(source_relative).name:
                    decisions.add(key)

    for p in files:
        source_key, source_relative = path_key(str(p.absolute()), root), str(p.relative_to(root))
        if p.suffix.lower() == ".json":
            with contextlib.suppress(json.JSONDecodeError, UnicodeError):
                visit(read(p), source_key, source_relative)
        elif p.suffix.lower() == ".jsonl":
            for line in p.read_text(encoding="utf-8").splitlines():
                with contextlib.suppress(json.JSONDecodeError):
                    visit(json.loads(line), source_key, source_relative)
    # Match literal complete paths and basename mentions in scientific reports.
    documents = list((root / "docs").glob("*.md")) + [p for p in files if p.suffix == ".md"]
    report_text = [
        (p, p.read_text(encoding="utf-8", errors="replace").replace("\\", "/")) for p in documents
    ]
    by_name = defaultdict(list)
    for key, p in keys.items():
        by_name[p.name].append(key)
    for source, text in report_text:
        words = set(re.findall(r"[A-Za-z0-9_.-]+\.[A-Za-z0-9]+", text))
        for name in words & by_name.keys():
            for key in by_name[name]:
                reports.add(key)
                references[key].add(str(source.relative_to(root)))
    queue = deque(path_key(str(p.absolute()), root) for p in files if p.name == "active_run.json")
    active = set(queue)
    while queue:
        for key in graph[queue.popleft()]:
            if key not in active:
                active.add(key)
                queue.append(key)
    return {
        "active": active,
        "reports": reports,
        "decisions": decisions,
        "references": references,
        "known_hashes": hashes,
    }


def classify(path, tracked=False, active=False, referenced=False, root=ROOT):
    """Positive SAFE proof is restricted to unreferenced root compiler/test caches."""
    if tracked or not safe_root(path, root):
        return "PRESERVE_ALWAYS", "tracked_or_outside_authorized_roots", None
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    parts = rel.split("/")
    if parts[0] in CACHES:
        if referenced or active:
            return "PRESERVE_ALWAYS", "cache_path_has_provenance_reference", None
        return "SAFE_TO_DELETE", "reconstructible_root_tool_cache_no_reference", "ROOT_TOOL_CACHE"
    if "S02-I12-cleanup" in parts:
        return "PRESERVE_ALWAYS", "cleanup_audit_never_delete", None
    if "S02-I09-proxy-corpus" in parts and "run05" in parts:
        if "sentinel_shared_assets" in parts:
            return (
                "PRESERVE_ALWAYS",
                "raw_assets_required_by_current_full_I09_authentication",
                "SENTINEL_RAW_SOURCE_CACHE",
            )
        return "PRESERVE_ALWAYS", "frozen_I09_corpus_and_loader_dependencies", None
    if "S02-I10-first-proxy-training" in parts:
        if (
            "checkpoints" in parts
            and re.fullmatch(r"epoch\d+\.pt", path.name)
            and path.name != "epoch30.pt"
        ):
            return (
                "OPTIONAL_LARGE_ARTIFACT",
                "historical_trained_state_explicit_I12_section14; "
                "deletion_would_reduce_epoch_reproducibility_and_break_old_path_hash_audits",
                "INTERMEDIATE_M1_CHECKPOINTS",
            )
        return "PRESERVE_ALWAYS", "M1_selected_epoch30_eval_and_errata_evidence", None
    if "S02-I11-proxy-training-diagnosis" in parts:
        if "run03" in parts:
            return "PRESERVE_ALWAYS", "active_I11_final_evidence", None
        if "run02" in parts and path.name.startswith("pred_"):
            return (
                "PRESERVE_ALWAYS",
                "active_I11_prediction_reuse_source_path_dependency",
                "HISTORICAL_PREDICTIONS_PRESERVED",
            )
        if any(r in parts for r in ("run01", "run02")) and path.suffix == ".npy":
            category = (
                "HISTORICAL_PREDICTIONS"
                if path.name.startswith("pred_")
                else "HISTORICAL_I11_INTERMEDIATES"
            )
            return (
                "OPTIONAL_LARGE_ARTIFACT",
                "historical_array_path_has_audit_provenance; never_SAFE_even_if_byte_identical",
                category,
            )
        return "PRESERVE_ALWAYS", "I11_lineage_and_interpretation_revision_metadata", None
    if active or referenced:
        return "PRESERVE_ALWAYS", "active_or_report_or_decision_provenance", None
    if path.suffix.lower() in (".json", ".jsonl", ".md"):
        return "PRESERVE_ALWAYS", "scientific_metadata_and_hash_manifests", None
    return (
        "UNKNOWN_PRESERVE",
        "no_positive_proof_of_reconstructibility_and_no_path_dependency",
        None,
    )


def metrics(root=ROOT):
    disk = shutil.disk_usage(root)
    output_bytes = sum(p.stat().st_size for p in walk_files(root / "outputs") if p.is_file())
    diag_bytes = sum(
        p.stat().st_size for p in walk_files(root / "outputs/diagnostics") if p.is_file()
    )
    return {
        "DISK_TOTAL_BYTES": disk.total,
        "DISK_FREE_BYTES": disk.free,
        "PROJECT_OUTPUT_BYTES": output_bytes,
        "DIAGNOSTICS_BYTES": diag_bytes,
        "GiB": {
            "disk_total": disk.total / GIB,
            "disk_free": disk.free / GIB,
            "project_outputs": output_bytes / GIB,
            "diagnostics": diag_bytes / GIB,
        },
    }


def inventory(root=ROOT):
    files = list(walk_files(root / "outputs/diagnostics"))
    for name in CACHES:
        files.extend(walk_files(root / name))
    tracked = tracked_paths(root)
    index = reference_index(files, root)
    records = []
    for p in sorted(files):
        key = path_key(str(p.absolute()), root)
        relative = p.absolute().relative_to(root).as_posix()
        references = sorted(index["references"][key])
        active = key in index["active"]
        cls, reason, category = classify(
            p, str(p.absolute()).casefold() in tracked, active, bool(references), root
        )
        stat = p.stat()
        record = {
            "path": str(p.absolute()),
            "relative_path": relative,
            "bytes": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "mtime_utc": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
            "extension": p.suffix,
            "parent_experiment": relative.split("/")[2]
            if relative.startswith("outputs/diagnostics/")
            else relative.split("/")[0],
            "run": next((x for x in p.parts if re.fullmatch(r"run\d+", x)), None),
            "tracked": str(p.absolute()).casefold() in tracked,
            "referenced_by_active_manifest": active,
            "referenced_by_report": key in index["reports"],
            "referenced_by_decision": key in index["decisions"],
            "references": references,
            "known_hashes": sorted(index["known_hashes"][key]),
            "classification": cls,
            "reason": reason,
            "category": category,
        }
        if cls == "SAFE_TO_DELETE":
            record["sha256"] = sha(p)
        records.append(record)
    return records


def critical_authenticate():
    """Phase00 preservation guard, not the phase01 scientific design."""
    import train_sr_proxy_m1 as m1

    require(git("rev-parse", "HEAD") == HEAD, "BLOCKED_IDENTITY_MISMATCH_HEAD")
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "BLOCKED_BRANCH")
    for ref in ("main", "origin/main", "v1.0.0^{}"):
        require(git("rev-parse", ref) == m1.design.PROTECTED, "BLOCKED_PROTECTED_REF")
    git("cat-file", "-e", m1.design.HISTORICAL + "^{commit}")
    require(sha(m1.design.SOURCE) == m1.design.SOURCE_HASH, "BLOCKED_SOURCE_HASH")
    require(
        sha(ROOT / "models/deepdem_model.ckpt") == m1.design.CHECKPOINT, "BLOCKED_LEGACY_CHECKPOINT"
    )
    run = m1.OUTPUT / "run01"
    require(sha(run / "selected_checkpoint.pt") == M1_SHA, "BLOCKED_M1_CHECKPOINT")
    data = m1.authenticate_inputs(full=True)
    i11 = ROOT / "outputs/diagnostics/S02-I11-proxy-training-diagnosis"
    for folder in (run, m1.OUTPUT / "errata01-relative-mae", i11 / "run03"):
        manifest = read(folder / "manifest_after.json")
        m1.verify_records(manifest["files"] + manifest["deliverables"])
    for parent in (m1.OUTPUT, i11):
        m1.verify_records(read(parent / "active_run.json"))
    require(sha(i11 / "run03/decision.json") == I11_DECISION_SHA, "BLOCKED_I11_DECISION")
    decision = read(i11 / "run03/decision.json")
    require(
        decision["M1_RESULT"] == "REJECT_PROXY"
        and decision["NEXT_TRAINING_HYPOTHESIS"] == "CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL",
        "BLOCKED_SCIENTIFIC_STATE",
    )
    paths = [
        m1.design.SOURCE,
        ROOT / "models/deepdem_model.ckpt",
        run / "selected_checkpoint.pt",
        i11 / "run03/decision.json",
        *[Path(data["pointer"][k]["path"]) for k in m1.EXPECTED_HASHES],
    ]
    return {
        "HEAD": HEAD,
        "identities": [identity(p) for p in paths],
        "I09_full_authentication": True,
        "I10_I11_full_manifest_authentication": True,
        "TRAIN_DEV_loadable_shards": 43,
        "all63_shards_checked": len(data["shards"]),
        "checked_nested_files": data["checked_files"],
        "M1_RESULT": "REJECT_PROXY",
        "I11_HYPOTHESIS": decision["NEXT_TRAINING_HYPOTHESIS"],
    }


def directory_inventory(records):
    groups = defaultdict(lambda: {"classes": set(), "bytes": 0, "files": 0})
    for r in records:
        parent = Path(r["path"]).parent
        boundaries = {ROOT / "outputs/diagnostics", *[ROOT / n for n in CACHES]}
        while parent != ROOT and parent.is_relative_to(ROOT):
            g = groups[str(parent)]
            g["classes"].add(r["classification"])
            g["bytes"] += r["bytes"]
            g["files"] += 1
            if parent in boundaries:
                break
            parent = parent.parent
    result = []
    for path, group in sorted(groups.items()):
        classes = group.pop("classes")
        cls = (
            "PRESERVE_ALWAYS"
            if "PRESERVE_ALWAYS" in classes
            else (next(iter(classes)) if len(classes) == 1 else "UNKNOWN_PRESERVE")
        )
        result.append(
            {
                "path": path,
                **group,
                "classification": cls,
                "reason": "aggregate descendant classifications; "
                "directories are never recursively removed",
            }
        )
    return result


def dry_run(out=OUTPUT):
    require(not (out / "cleanup_plan.json").exists(), "REFUSING_OVERWRITE")
    out.mkdir(parents=True, exist_ok=True)
    require(git("rev-parse", "HEAD") == HEAD, "BLOCKED_HEAD")
    before = metrics()
    records = inventory()
    write(out / "directory_inventory_before.json", directory_inventory(records))
    write(out / "inventory_before.json", {"utc": now(), "metrics": before, "files": records})
    write(out / "top_100_largest_files.json", sorted(records, key=lambda r: -r["bytes"])[:100])
    sizes = defaultdict(int)
    for r in records:
        sizes[r["parent_experiment"]] += r["bytes"]
    write(out / "size_by_experiment.json", dict(sorted(sizes.items(), key=lambda r: -r[1])))
    names = dict(
        zip(
            CLASSES,
            (
                "protected_paths.json",
                "safe_delete_candidates.json",
                "optional_large_candidates.json",
                "unknown_preserve.json",
            ),
            strict=True,
        )
    )
    for cls, name in names.items():
        write(out / name, [r for r in records if r["classification"] == cls])
    tracked = [identity(p) for p in sorted(tracked_paths())]
    # Windows resolves normalized case; inventory retains canonical spelling.
    write(out / "tracked_before.json", tracked)
    plan = {
        "schema": "S02-I12-CLEANUP-PLAN-v1",
        "HEAD": HEAD,
        "git_status": git("status", "--short"),
        "script": identity(__file__),
        "inventory": identity(out / "inventory_before.json"),
        "tracked_snapshot": identity(out / "tracked_before.json"),
        "authorized_roots": [str(ROOT / "outputs/diagnostics"), *[str(ROOT / c) for c in CACHES]],
        "candidates": [r for r in records if r["classification"] == "SAFE_TO_DELETE"],
        "DRY_RUN_DELETED_FILES": 0,
        "optional_deletion_permitted": False,
    }
    write(out / "cleanup_plan.json", plan)
    write(out / "cleanup_plan_seal.json", identity(out / "cleanup_plan.json"))
    print(
        json.dumps(
            {
                "DRY_RUN_DELETED_FILES": 0,
                "SAFE_DELETE_FILES": len(plan["candidates"]),
                "SAFE_DELETE_GIB": sum(r["bytes"] for r in plan["candidates"]) / GIB,
                "plan_sha256": sha(out / "cleanup_plan.json"),
            }
        ),
        flush=True,
    )


def validate_plan(out, expected_sha=None):
    seal = read(out / "cleanup_plan_seal.json")
    require(sha(out / "cleanup_plan.json") == seal["sha256"], "BLOCKED_FROZEN_PLAN_HASH")
    require(expected_sha is None or expected_sha == seal["sha256"], "BLOCKED_PINNED_PLAN_HASH")
    plan = read(out / "cleanup_plan.json")
    require(plan["script"]["sha256"] == sha(__file__), "BLOCKED_SCRIPT_CHANGED")
    require(plan["HEAD"] == git("rev-parse", "HEAD") == HEAD, "BLOCKED_HEAD")
    require(plan["git_status"] == git("status", "--short"), "BLOCKED_GIT_STATUS_CHANGED")
    require(
        sha(out / "inventory_before.json") == plan["inventory"]["sha256"],
        "BLOCKED_INVENTORY_CHANGED",
    )
    require(
        sha(out / "tracked_before.json") == plan["tracked_snapshot"]["sha256"],
        "BLOCKED_TRACKED_SNAPSHOT_CHANGED",
    )
    return plan, seal["sha256"]


def validate_candidate(record, tracked, root=ROOT):
    path = Path(record["path"])
    require(record["classification"] == "SAFE_TO_DELETE", "BLOCKED_NON_SAFE_CLASS")
    require(
        safe_root(path, root) and str(path.resolve()).casefold() not in tracked,
        "BLOCKED_DELETE_SCOPE",
    )
    require(path.is_file(), "BLOCKED_NONFILE")
    stat = path.stat()
    require(
        stat.st_size == record["bytes"]
        and stat.st_mtime_ns == record["mtime_ns"]
        and sha(path) == record["sha256"],
        "BLOCKED_CANDIDATE_CHANGED",
    )
    cls, _, _ = classify(path, root=root)
    require(cls == "SAFE_TO_DELETE", "BLOCKED_CLASSIFICATION")
    return path


def apply_safe(out=OUTPUT, expected_sha=None):
    require(not (out / "deletion_manifest.json").exists(), "REFUSING_OVERWRITE")
    plan, digest = validate_plan(out, expected_sha)
    before_guard = critical_authenticate()
    write(out / "critical_authentication_before_apply.json", before_guard)
    tracked = tracked_paths()
    candidates = [validate_candidate(r, tracked) for r in plan["candidates"]]
    deleted = []
    for record, path in zip(plan["candidates"], candidates, strict=True):
        validate_candidate(record, tracked_paths())
        event = {**record, "timestamp": now(), "dry_run_plan_hash": digest}
        with (out / "deletion_events.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps({**event, "status": "PREPARED"}) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        path.unlink()
        deleted.append(event)
        with (out / "deletion_events.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps({**event, "status": "DELETED"}) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    write(
        out / "deletion_manifest.json",
        {
            "dry_run_plan_hash": digest,
            "files": deleted,
            "DELETED_BYTES": sum(r["bytes"] for r in deleted),
            "DELETED_GIB": sum(r["bytes"] for r in deleted) / GIB,
        },
    )
    after_guard = critical_authenticate()
    require(before_guard == after_guard, "FAILED_CRITICAL_PRESERVATION")
    for r in read(out / "tracked_before.json"):
        require(
            Path(r["path"]).exists() and sha(r["path"]) == r["sha256"],
            "FAILED_TRACKED_PRESERVATION",
        )
    require(git("status", "--short") == plan["git_status"], "FAILED_GIT_STATUS_PRESERVATION")
    after = metrics()
    write(out / "inventory_after.json", {"utc": now(), "metrics": after, "files": inventory()})
    before = read(out / "inventory_before.json")["metrics"]
    optional = read(out / "optional_large_candidates.json")
    groups = defaultdict(lambda: {"FILE_COUNT": 0, "TOTAL_BYTES": 0})
    all_records = read(out / "inventory_before.json")["files"]
    for r in optional:
        groups[r["category"]]["FILE_COUNT"] += 1
        groups[r["category"]]["TOTAL_BYTES"] += r["bytes"]
    for group in groups.values():
        group["TOTAL_GIB"] = group["TOTAL_BYTES"] / GIB
        group["REPRODUCIBILITY_COST"] = (
            "loss of retrospective reconstruction/epoch or path-hash auditing;"
            " separate approval and manifest migration required"
        )
    raw = [r for r in all_records if r["category"] == "SENTINEL_RAW_SOURCE_CACHE"]
    write(
        out / "sentinel_raw_cache_audit.json",
        {
            "bytes": sum(r["bytes"] for r in raw),
            "classification": "PRESERVE_ALWAYS",
            "aligned_shards_supply_future_loader_channels": True,
            "STAC_ID_URL_ETAG_SHA_preserved": True,
            "training_loader_reads_raw_COGs": False,
            "mandatory_full_I09_authentication_reads_raw_bytes": True,
            "evidence": "train_sr_proxy_m1.authenticate_inputs(full=True) verifies "
            "sentinel_source_cache_manifest.json recursively",
            "optional_eligibility_all_conditions_met": False,
            "potential_future_cost": "loss_of_offline_raw_reproducibility; "
            "remote availability is not guaranteed",
        },
    )
    result = {
        "CLEANUP_STATUS": "PASS",
        "DISK_TOTAL_BYTES": before["DISK_TOTAL_BYTES"],
        "DISK_FREE_BEFORE_BYTES": before["DISK_FREE_BYTES"],
        "DISK_FREE_AFTER_BYTES": after["DISK_FREE_BYTES"],
        "PROJECT_OUTPUT_BYTES_BEFORE": before["PROJECT_OUTPUT_BYTES"],
        "PROJECT_OUTPUT_BYTES_AFTER": after["PROJECT_OUTPUT_BYTES"],
        "DIAGNOSTICS_BYTES_BEFORE": before["DIAGNOSTICS_BYTES"],
        "DIAGNOSTICS_BYTES_AFTER": after["DIAGNOSTICS_BYTES"],
        "DISK_FREE_BEFORE_GIB": before["GiB"]["disk_free"],
        "DISK_FREE_AFTER_GIB": after["GiB"]["disk_free"],
        "DIAGNOSTICS_BEFORE_GIB": before["GiB"]["diagnostics"],
        "DIAGNOSTICS_AFTER_GIB": after["GiB"]["diagnostics"],
        "SAFE_DELETE_FILES": len(deleted),
        "SAFE_DELETE_GIB": sum(r["bytes"] for r in deleted) / GIB,
        "DELETED_BYTES": sum(r["bytes"] for r in deleted),
        "DELETED_GIB": sum(r["bytes"] for r in deleted) / GIB,
        "OPTIONAL_LARGE_FILES": len(optional),
        "OPTIONAL_LARGE_GIB": sum(r["bytes"] for r in optional) / GIB,
        "SENTINEL_RAW_CACHE_GIB": sum(r["bytes"] for r in raw) / GIB,
        "INTERMEDIATE_CHECKPOINTS_GIB": groups["INTERMEDIATE_M1_CHECKPOINTS"]["TOTAL_BYTES"] / GIB,
        "HISTORICAL_PREDICTIONS_GIB": groups["HISTORICAL_PREDICTIONS"]["TOTAL_BYTES"] / GIB,
        "CRITICAL_IDENTITIES_PRESERVED": True,
        "GIT_TRACKED_FILES_DELETED": 0,
        "SOURCE_FILES_DELETED": 0,
        "ACTIVE_TRAIN_DEV_SHARDS_DELETED": 0,
        "DRY_RUN_DELETED_FILES": 0,
        "optional_categories": dict(groups),
        "post_apply_authentication": after_guard,
        "disk_note": "free space changes also reflect audit outputs and unrelated "
        "OS/OneDrive activity; deleted bytes are exact logical file sizes",
    }
    write(out / "cleanup_validation.json", result)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("post_apply_authentication", "optional_categories")
            }
        ),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--class", dest="cleanup_class", choices=("safe",), default="safe")
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    if args.dry_run:
        dry_run()
    else:
        apply_safe(expected_sha=args.plan_sha256)


if __name__ == "__main__":
    main()
