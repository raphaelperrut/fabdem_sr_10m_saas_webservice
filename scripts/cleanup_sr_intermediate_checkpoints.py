#!/usr/bin/env python3
"""I13 phase00: only I12's exact intermediate M1 states, with additive tombstones."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

import cleanup_sr_diagnostics as c

ROOT = c.ROOT
HEAD = "d3efce9558f614a551634d19448e85a7a2cc39ad"
BASE = ROOT / "outputs/diagnostics/S02-I13-new-unseen-proxy-holdout"
OUTPUT = BASE / "cleanup"
CANDIDATES = ROOT / "outputs/diagnostics/S02-I12-cleanup/optional_large_candidates.json"
M1 = ROOT / "outputs/diagnostics/S02-I10-first-proxy-training/run01"
I12 = ROOT / "outputs/diagnostics/S02-I12-loss-design"
LOSS_SHA = "6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56"
HOLDOUT_SHA = "4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d"
REMOVED = "INTENTIONALLY_REMOVED_AFTER_I11_DIAGNOSIS"
COST = "LOSS_OF_REEXECUTABLE_INTERMEDIATE_EPOCH_STATE"
read, write, sha, identity, require = c.read, c.write, c.sha, c.identity, c.require


def key(path):
    return str(Path(path).absolute()).casefold()


def verify_records(value, tombstones=None, checked=None):
    """Accept missing bytes ONLY for an exact SHA/size-matched authorized tombstone.

    Historical manifests remain unchanged; this does not restore rerun capability.
    """
    tombstones = {} if tombstones is None else tombstones
    checked = {} if checked is None else checked
    if isinstance(value, dict):
        if "path" in value and "sha256" in value:
            p = Path(value["path"])
            k = key(p)
            expected = value["sha256"]
            if not p.exists():
                t = tombstones.get(k)
                require(t is not None and t["sha256"] == expected, f"missing evidence: {p}")
                require(t["classification_after"] == REMOVED, "invalid tombstone")
                require(value.get("bytes", t["bytes"]) == t["bytes"], "tombstone size")
                checked[k] = "AUTHORIZED_HISTORICAL_STATE_REMOVAL"
            else:
                if k not in checked:
                    checked[k] = sha(p)
                require(checked[k] == expected, f"hash mismatch: {p}")
                require(value.get("bytes", p.stat().st_size) == p.stat().st_size, "size mismatch")
        for v in value.values():
            verify_records(v, tombstones, checked)
    elif isinstance(value, list):
        for v in value:
            verify_records(v, tombstones, checked)
    return checked


def authenticate(tombstones=None, full=True, expected_head=HEAD):
    import train_sr_proxy_m1 as m1

    require(c.git("rev-parse", "HEAD") == expected_head, "BLOCKED_CONTRACT_MISMATCH: HEAD")
    require(c.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "branch")
    for ref in ("main", "origin/main", "v1.0.0^{}"):
        require(c.git("rev-parse", ref) == m1.design.PROTECTED, f"protected ref {ref}")
    c.git("cat-file", "-e", m1.design.HISTORICAL + "^{commit}")
    fixed = {
        M1 / "selected_checkpoint.pt": c.M1_SHA,
        M1 / "checkpoints/epoch30.pt": c.M1_SHA,
        ROOT / "models/deepdem_model.ckpt": m1.design.CHECKPOINT,
        m1.design.SOURCE: m1.design.SOURCE_HASH,
        I12 / "loss_contract_m2_v1.json": LOSS_SHA,
        I12 / "holdout_contract_v1.json": HOLDOUT_SHA,
        ROOT / "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run03/decision.json": (
            c.I11_DECISION_SHA
        ),
    }
    for p, expected in fixed.items():
        require(sha(p) == expected, f"BLOCKED_CONTRACT_MISMATCH: {p}")
    checked = {}
    for folder in (
        M1,
        M1.parent / "errata01-relative-mae",
        ROOT / "outputs/diagnostics/S02-I11-proxy-training-diagnosis/run03",
        I12,
    ):
        manifest = read(folder / "manifest_after.json")
        verify_records(manifest.get("files", []), tombstones, checked)
        verify_records(manifest.get("deliverables", []), tombstones, checked)
    data = m1.authenticate_inputs(full=full)
    require(read(I12 / "decision.json")["I12_STATUS"] == "PASS", "I12 not PASS")
    require(
        read(I12 / "holdout_contract_v1.json")["old_EVAL_status"]
        == "CONSUMED_BY_M1_ONE_SHOT_EVALUATION",
        "old EVAL consumption",
    )
    return {
        "HEAD": expected_head,
        "fixed_identities": [identity(p) for p in fixed],
        "historical_manifest_records_checked": len(checked),
        "authorized_missing_historical_states": sum(
            v == "AUTHORIZED_HISTORICAL_STATE_REMOVAL" for v in checked.values()
        ),
        "I09_full_authentication": full,
        "I09_checked_files": data["checked_files"],
        "SELECTED_M1_CHECKPOINT_PRESERVED": True,
        "LEGACY_CHECKPOINT_PRESERVED": True,
        "LOSS_CONTRACT_AUTHENTICATED": True,
        "HOLDOUT_CONTRACT_AUTHENTICATED": True,
        "git_status_short": c.git("status", "--short"),
    }


def eligible_rows(rows):
    return [
        r
        for r in rows
        if r.get("category") == "INTERMEDIATE_M1_CHECKPOINTS"
        and r.get("classification") == "OPTIONAL_LARGE_ARTIFACT"
    ]


def validate_candidate(row, tracked, root=ROOT, checkpoint_root=M1 / "checkpoints"):
    p = Path(row["path"])
    require(c.safe_root(p, root), "unsafe cleanup path")
    require(p.resolve().parent == checkpoint_root.resolve(), "not canonical intermediate directory")
    match = re.fullmatch(r"epoch(\d{2})\.pt", p.name)
    require(match is not None and 1 <= int(match[1]) < 30, "selected/canonical state protected")
    require(key(p) not in tracked and not row.get("tracked", False), "tracked file protected")
    require(
        row["classification"] == "OPTIONAL_LARGE_ARTIFACT"
        and row["category"] == "INTERMEDIATE_M1_CHECKPOINTS",
        "not authorized category",
    )
    require(p.stat().st_size == row["bytes"], "checkpoint size changed")
    actual = sha(p)
    require(actual in row["known_hashes"], "checkpoint SHA before delete")
    if "sha256" in row:
        require(actual == row["sha256"], "plan SHA before delete")
    return actual


def protected_snapshot():
    paths = {ROOT / p for p in c.git("ls-files", "-z").split("\0") if p}
    paths.update(p for p in c.walk_files(ROOT / "outputs") if not p.is_relative_to(BASE))
    result = []
    for i, p in enumerate(sorted(paths)):
        result.append({"path": str(p), "bytes": p.stat().st_size, "sha256": sha(p)})
        if i and i % 3000 == 0:
            print(f"protected snapshot: {i} files", flush=True)
    return result


def dry_run(out=OUTPUT):
    out.mkdir(parents=True, exist_ok=False)
    write(out / "started.json", {"utc": c.now(), "phase": "00", "script": identity(__file__)})
    auth = authenticate()
    write(out / "authentication_before.json", auth)
    # Authenticate the canonical candidate inventory against the sealed I12 manifest.
    manifest = read(I12 / "manifest_after.json")
    record = next(r for r in manifest["files"] if key(r["path"]) == key(CANDIDATES))
    verify_records(record)
    rows = eligible_rows(read(CANDIDATES))
    require(len(rows) == 22, "unexpected I12 intermediate checkpoint membership")
    tracked = c.tracked_paths()
    import torch  # Metadata only: no model, optimizer or state restoration.

    plan_rows = []
    for row in rows:
        actual = validate_candidate(row, tracked)
        state = torch.load(row["path"], map_location="cpu", weights_only=True, mmap=True)
        plan_rows.append(
            {
                **row,
                "sha256": actual,
                "filename": Path(row["path"]).name,
                "epoch": state["epoch"],
                "optimizer_steps": state["optimizer_steps"],
                "DEV_metric": state["best_dev_metric"],
                "logical_model_hash": state.get("parameter_sha256"),
                "classification_after": REMOVED,
                "scientific_cost": COST,
                "active_required_artifact": False,
                "active_required_check": "only selected_checkpoint.pt and canonical epoch30.pt; "
                "historical path audits retained with exact additive tombstones",
                "reason_for_deletion": "explicit I13 sections3-8 authorization; I11 derived "
                "diagnostics retained; no new epoch-state reruns required",
            }
        )
        del state
    snapshot = protected_snapshot()
    write(out / "protected_manifest_before.json", {"files": snapshot})
    total = sum(r["bytes"] for r in plan_rows)
    plan = {
        "schema": "S02-I13-CHECKPOINT-CLEANUP-PLAN-v1",
        "HEAD": HEAD,
        "candidate_inventory": identity(CANDIDATES),
        "files": plan_rows,
        "protected_manifest": identity(out / "protected_manifest_before.json"),
        "CHECKPOINT_CLEANUP_DRY_RUN_DELETED": 0,
        "CHECKPOINT_FILES_ELIGIBLE": len(rows),
        "CHECKPOINT_BYTES_ELIGIBLE": total,
        "CHECKPOINT_GIB_ELIGIBLE": total / c.GIB,
        "I12_REPORTED_INTERMEDIATE_CHECKPOINT_GIB": 6.01724468357861,
        "USER_ESTIMATED_CHECKPOINT_GIB": 6.92,
        "quota_chasing": False,
        "disk_free_before_bytes": shutil.disk_usage(ROOT).free,
    }
    path = out / "intermediate_checkpoint_cleanup_plan.json"
    write(path, plan)
    write(
        out / "dry_run_receipt.json",
        {"plan": identity(path), "deleted": 0, "utc": c.now(), "status": "PASS"},
    )
    print(
        json.dumps({"plan_sha256": sha(path), "files": len(rows), "GiB": total / c.GIB}), flush=True
    )


def apply(plan_sha256, category, out=OUTPUT):
    require(category == "intermediate-m1-checkpoints", "category required")
    target = out / "intermediate_checkpoint_deletion_manifest.json"
    require(
        not target.exists() and not (out / "deletion_events.jsonl").exists(), "refusing overwrite"
    )
    path = out / "intermediate_checkpoint_cleanup_plan.json"
    require(sha(path) == plan_sha256, "plan hash mismatch")
    plan = read(path)
    require(read(out / "dry_run_receipt.json")["plan"]["sha256"] == plan_sha256, "dry-run required")
    verify_records(plan["candidate_inventory"])
    verify_records(plan["protected_manifest"])
    expected = eligible_rows(read(CANDIDATES))
    require(
        {key(r["path"]) for r in plan["files"]} == {key(r["path"]) for r in expected},
        "exact I12 list required",
    )
    require(len(plan["files"]) == len(expected) == 22, "no duplicate or extra deletion")
    authenticate(full=False)
    tracked = c.tracked_paths()
    for row in plan["files"]:
        validate_candidate(row, tracked)
    events = []
    with (out / "deletion_events.jsonl").open("x", encoding="utf-8") as stream:
        for row in plan["files"]:
            validate_candidate(row, tracked)
            event = {**row, "utc": c.now(), "event": "UNLINK_INTENT"}
            stream.write(json.dumps(event) + "\n")
            stream.flush()
            Path(row["path"]).unlink()
            event = {**event, "event": "UNLINK_COMPLETED"}
            stream.write(json.dumps(event) + "\n")
            stream.flush()
            events.append(event)
    tombstones = {key(r["path"]): r for r in events}
    write(
        target,
        {
            "schema": "S02-I13-AUTHORIZED-TOMBSTONES-v1",
            "plan_sha256": plan_sha256,
            "files": events,
            "scientific_cost": COST,
            "old_manifests_modified": False,
            "CHECKPOINT_FILES_DELETED": len(events),
            "CHECKPOINT_GIB_DELETED": sum(r["bytes"] for r in events) / c.GIB,
            "disk_free_after_checkpoint_cleanup_bytes": shutil.disk_usage(ROOT).free,
        },
    )
    auth = authenticate(tombstones)
    verify_records(read(out / "protected_manifest_before.json"), tombstones)
    write(
        out / "cleanup_validation.json",
        {
            **auth,
            "CHECKPOINT_CLEANUP_STATUS": "PASS",
            "TRACKED_FILES_DELETED": 0,
            "protected_files_verified": len(read(out / "protected_manifest_before.json")["files"]),
            "deletion_manifest": identity(target),
            "utc": c.now(),
        },
    )
    print("CHECKPOINT_CLEANUP_STATUS=PASS", flush=True)


def load_tombstones(out=OUTPUT):
    manifest = read(out / "intermediate_checkpoint_deletion_manifest.json")
    plan = out / "intermediate_checkpoint_cleanup_plan.json"
    require(sha(plan) == manifest["plan_sha256"], "cleanup plan changed")
    require(
        read(out / "cleanup_validation.json")["CHECKPOINT_CLEANUP_STATUS"] == "PASS",
        "cleanup prerequisite",
    )
    rows = read(plan)["files"]
    require(
        {(r["path"], r["sha256"]) for r in rows}
        == {(r["path"], r["sha256"]) for r in manifest["files"]},
        "tombstone membership",
    )
    return {key(r["path"]): r for r in manifest["files"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    p.add_argument("--category")
    p.add_argument("--plan-sha256")
    args = p.parse_args()
    if args.dry_run:
        dry_run()
    else:
        apply(args.plan_sha256, args.category)


if __name__ == "__main__":
    main()
