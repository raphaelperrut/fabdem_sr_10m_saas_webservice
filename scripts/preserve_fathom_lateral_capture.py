"""R4: water-only lateral repair using the unmodified benchmark D8."""

import io
import json
import subprocess
import sys
import time
from collections import Counter
from unittest.mock import patch

import numpy as np
import rasterio
import shapely as sh
from scipy.ndimage import binary_dilation

sys.dont_write_bytecode = True
import remediate_fathom_drainage as m  # noqa: E402

r = m.r
sha, read, check = r.sha, r.read, r.check
OUT = r.e.BASE / "S02-I17-R4-LATERAL-CAPTURE-PRESERVATION"
HEAD = "caa6759e4b5652b4dd44c90c310425ffd265d757"
PREV = "6ecf2a5de7f4355a2b315cba24e4c602c2a5c36c5748c0a3bc928086c17b1b08"
TEST = r.e.ROOT / "tests/unit/test_fathom_lateral_capture.py"
MODES = ["B0", "HF", "standalone", "R4"]


def save(name, data):
    with (OUT / name).open("x") as fp:
        json.dump(data, fp, sort_keys=True, indent=2, allow_nan=False, default=lambda x: x.item())


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=r.e.ROOT).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "head",
    )
    seal = read(m.OUT / "result_manifest.json")
    check(
        sha(m.OUT / "result_manifest.json") == PREV
        and read(m.OUT / "decision.json") == dict(seal["decision"], RESULT_SHA256=PREV),
        "R3",
    )
    pins = read(m.OUT / "authentication.json")["pins"]
    pins.update({str(m.OUT / k): v for k, v in seal["files"].items()})
    cfg = read(m.OUT / "configuration.json")
    pins[m.__file__] = cfg["script"]
    pins[str(m.TEST)] = cfg["tests"]
    for k, v in pins.items():
        check(sha(k) == v, k)
    return pins


def data():
    surf, args = m.context()
    args["width"] = args["labels"].shape[1]
    args["flat"] = args["labels"].ravel()
    args["geom"] = r.geometry_info(args["features"], args["zone"], args["tr"])
    args["bank"] = binary_dilation(args["labels"] > 0, np.ones((3, 3))).ravel() & (
        args["flat"] == 0
    )
    args["roots"] = {
        int(k): v for k, v in read(m.OUT / "diagnosis.json")["accepted_outlets"].items()
    }
    z = load("standalone", args)
    outside = args["labels"] == 0
    check(np.array_equal(z[outside], surf["B0"][outside], equal_nan=True), "R3 outside")
    return {"B0": surf["B0"], "HF": surf["integrated"], "standalone": z}, args


def load(name, args):
    with rasterio.open(m.OUT / (name + ".tif")) as ds:
        check(
            ds.shape == args["labels"].shape
            and ds.transform == args["tr"]
            and ds.crs.to_epsg() == 32722,
            name,
        )
        return ds.read(1)


def cached(key, args):
    codes = load(key + "_direction", args).ravel()
    w = args["width"]
    offsets = np.zeros(256, np.int32)
    offsets[1:9] = [dy * w + dx for dy, dx in r.DIRS]
    d = np.arange(len(codes), dtype=np.int32) + offsets[codes]
    acc = load(key + "_area_m2", args).ravel() // 100
    check(np.array_equal(acc, r.accumulation(d, codes != 255)), "R3 accumulation")
    closed = load(key + "_closed", args).ravel() == 1
    return links(d, acc, closed, args)


def links(d, acc, closed, args):
    first, hit = r.targets(d, args["flat"], args["zone"], args["outlet"].ravel(), args["features"])
    return {"d": d, "acc": acc, "closed": closed, "first": first, "hit": hit}


def attribution(ref, new, lab):
    dry = lab == 0
    f = ref["first"]
    g = new["first"]
    return {
        "lost": dry & (f > 0) & (g == 0),
        "gained": dry & (f == 0) & (g > 0),
        "switched": dry & (f > 0) & (g > 0) & (f != g),
    }


def contact_maps(ref, new, lab):
    d = ref["d"]
    bank = r.terminal(d, (lab[d] > 0) | (lab > 0))
    divergence = r.terminal(d, (d != new["d"]) | (lab > 0))
    end = r.terminal(new["d"], np.zeros(lab.size, bool))
    return bank, divergence, end


def classify(ids, args, base, stand, donor):
    lab = args["flat"]
    water = base["d"][donor]
    unit = lab[water]
    if unit not in args["roots"]:
        return "unknown_outlet"
    if stand[water] <= stand[donor]:
        return "no_direct_rise"
    return "blocked_contact"


def diagnose():
    pins = auth()
    surfaces, args = data()
    b = surfaces["B0"].ravel()
    z = surfaces["standalone"].ravel()
    lab = args["flat"]
    ref = cached("B0", args)
    old = cached("standalone", args)
    baseline = read(m.OUT / "metrics.json")
    for key, row in [("B0", ref), ("standalone", old)]:
        dry = (lab == 0) & (row["first"] > 0)
        river_codes = [k for k, (_, u) in args["features"].items() if u.line is not None]
        hits = int((np.isin(lab, river_codes) & row["hit"]).sum())
        for area in r.AREAS:
            q = baseline[key][str(area)]["pooled"]
            check(
                dry.sum() * 100 == q["contributing_m2"] and hits == q["d8_connected_cells"],
                "receiver replay",
            )
            src = np.flatnonzero((args["zone"].ravel() > 0) & (row["acc"] >= area // 100))
            src = src[row["d"][src] != src]
            s, dist, _ = args["geom"]
            check(np.nanmedian(dist[src]) == q["centerline_m"]["median"], "axis replay")
            count = 0
            for k, (_, u) in args["features"].items():
                if u.line is None:
                    continue
                i = src[(lab[src] == k) & (lab[row["d"][src]] == k)]
                count += sum(
                    bool(((s[i] < t) & (s[row["d"][i]] >= t)).any())
                    for t in np.arange(40, u.line.length, 40)
                )
            check(count == q["crossed"], "station replay")
    changes = attribution(ref, old, lab)
    ids = np.flatnonzero(changes["lost"])
    bank, div, end = contact_maps(ref, old, lab)
    blocked = args["bank"] & old["closed"] & ~ref["closed"]
    check(blocked.sum() == 55 and changes["switched"].sum() == 20, "denominators")
    mapped = r.p.water_polygons(r.p.sources())
    mapped_flags = np.zeros_like(lab, bool)
    points = np.unique(np.r_[ids, bank[ids]])
    mapped_flags[points] = sh.contains_xy(mapped, *r.xy(points, args["tr"], args["width"]).T)
    groups = []
    for i, n in Counter(bank[ids]).most_common():
        subset = ids[bank[ids] == i]
        j = int(ref["d"][i])
        code = int(lab[j])
        groups.append(
            {
                "bank": int(i),
                "water": j,
                "code": code,
                "way": args["features"][code][1].name,
                "cells": n,
                "mapped_water": int(mapped_flags[subset].sum()),
                "donor_in_mapped_water": bool(mapped_flags[i]),
                "R3_terminal": int(end[i]),
                "land_m": b[i],
                "B0_contact_m": b[j],
                "R3_contact_m": z[j],
                "proxy_hits_B0": int(ref["hit"][subset].sum()),
                "closed_bank": bool(blocked[i]),
                "xy": r.xy(np.array([i]), args["tr"], args["width"])[0].tolist(),
                "cause": classify(subset, args, ref, z, i),
            }
        )
    check(sum(g["cells"] for g in groups) == len(ids), "duplicate attribution")
    OUT.mkdir()
    save("authentication.json", {"head": HEAD, "previous": PREV, "pins": pins})
    save("bottlenecks.json", groups)
    save(
        "diagnosis.json",
        {
            "counts": {k: int(v.sum()) for k, v in changes.items()},
            "b0_entries": len(groups),
            "first_divergences": len(set(div[ids])),
            "terminals": len(set(end[ids])),
            "mapped_river_pixels": int(mapped_flags[ids].sum()),
            "closed_land": int(blocked.sum()),
            "closed_direct": int(blocked[bank[ids]].sum()),
            "closed_terminal": int(old["closed"][end[ids]].sum()),
            "terminal_totals": {str(k): v for k, v in Counter(end[ids]).items()},
            "upstream_by_first_divergence": {str(k): v for k, v in Counter(div[ids]).items()},
        },
    )
    np.savez_compressed(
        OUT / "lost_paths.npz",
        source=ids,
        first_divergence=div[ids],
        bank=bank[ids],
        water=ref["d"][bank[ids]],
        R3_terminal=end[ids],
        B0_terminal=r.terminal(ref["d"], np.zeros(lab.size, bool))[ids],
        mapped=mapped_flags[ids],
        B0_receiver=ref["d"],
        R3_receiver=old["d"],
    )
    print(Counter(g["cause"] for g in groups), flush=True)


CONFIG = {
    "policy": "One pass by decreasing uniquely assigned gross loss then row-major bank cell. "
    "Only confirmed R3 proxy reaches, raised B0 contacts, no changes to land or pools. "
    "Seek least total lowering on an existing nonascending water path, then shortest path. "
    "Contact cap is bank height or one R3 float32 step below for previously descending entries. "
    "Never cut contact below B0. Use at most one precision step of fall"
    " per cell while headroom remains. "
    "Outlet cannot fall below its unchanged receiving cell. No alternate path trials.",
    "screening": "Require restored same-unit D8 entry and exit, no new closed land o"
    "r new cross-unit diversion, "
    "no loss of already preserved first contacts, no loss of certified "
    "tributaries or newly recovered exit paths. "
    "Abstain without directional evidence. Stop after one visit per entry.",
    "validity": "Reference lateral recovery means same B0 first unit and D8 path to"
    " that unit's accepted "
    "internal proxy continuing through the original exterior band. Report mapped water separately.",
    "pass_rule": "No unsupported deficit on eligible contacts, new closed land, chan"
    "ged destination, lost tributary, "
    "lost physical route, cycle, altered land or float32 graph drift. P"
    "reserve R3 D8 count and stations, "
    "median distance and in-mask share within 1e-8, no more components "
    "or internal terminal segments "
    "than R3 and no more extra parallel crossings than B0 at any threshold. "
    "Partial for positive valid recovery with no incremental closed land, cross-unit switches, "
    "physical losses or lost B0 tributaries. Otherwise reject.",
    "areas_m2": r.AREAS,
    "vertical_tolerance_m": 1e-8,
    "offsets_m": [-800, 800],
    "partitions": [7, 128],
    "quantum": read(m.OUT / "precision.json")["quantum"]
    if (m.OUT / "precision.json").exists()
    else {},
}


def freeze():
    check(auth() == read(OUT / "authentication.json")["pins"], "prior drift")
    save(
        "configuration.json",
        {
            "policy": CONFIG,
            "script": sha(__file__),
            "test": sha(TEST),
            "inputs": {
                k: sha(OUT / k)
                for k in (
                    "authentication.json",
                    "diagnosis.json",
                    "bottlenecks.json",
                    "lost_paths.npz",
                )
            },
        },
    )
    save("freeze.json", {"sha256": sha(OUT / "configuration.json")})


def sealed():
    check(sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"], "config drift")
    c = read(OUT / "configuration.json")
    check(sha(TEST) == c["test"] and sha(__file__) == c["script"], "source drift")
    for k, v in c["inputs"].items():
        check(sha(OUT / k) == v, k)
    check(auth() == read(OUT / "authentication.json")["pins"], "prior drift")


def proposal(g, z, b, args, old):
    """No lateral lowering through an unsupported cut or an uphill step."""
    k, i, j = g["code"], g["bank"], g["water"]
    root = args["roots"][k]
    q = CONFIG["quantum"][str(k)]
    floor = min(z[root], z[old["d"][root]])
    cap = max(b[j], z[i] - q if b[j] < b[i] else z[i])
    if cap < floor or cap > z[i] or z[j] <= z[i]:
        return None
    parent, _, _ = m.tree(z, args["flat"], root, args["width"], args["geom"], cap)
    if j not in parent:
        return None
    ids = np.array(m.trace(parent, j))
    # Parent tree is acyclic. Stop declining at the existing outlet level or lower cap.
    bottom = min(cap, z[root])
    limits = np.maximum(bottom, cap - np.arange(len(ids)) * q)
    heights = np.minimum(z[ids], limits)
    check((np.diff(heights) <= 0).all() and heights[-1] >= floor, "continuity")
    return ids, heights


def graph(z, args):
    d, _, closed = r.route(z.reshape(args["labels"].shape))
    first, hit = r.targets(d, args["flat"], args["zone"], args["outlet"].ravel(), args["features"])
    return {"d": d, "closed": closed, "first": first, "hit": hit}


def reaches(d, start, root, band):
    path = m.trace(d, start)
    return root in path and 2 in band[path[path.index(root) :]]


def screen(g, trial, cur, ref, args, protected):
    f = ref["first"]
    first = trial["first"]
    prior = cur["first"]
    lab = args["flat"]
    dry = lab == 0
    d = trial["d"]
    k = g["code"]
    if first[g["bank"]] != k:
        return "entry_not_restored"
    band = args["outlet"].ravel()
    for i in [g["bank"], g["water"]]:
        if not reaches(d, i, args["roots"][k], band):
            return "no_verified_exit"
    if np.any(dry & trial["closed"] & ~cur["closed"]):
        return "new_closed_land"
    if np.any(dry & (prior > 0) & (first != prior) & (first != f)):
        return "lost_or_switched"
    if np.any(dry & (f > 0) & (first > 0) & (first != f) & (prior != first)):
        return "capture"
    if np.any(dry & (prior == f) & (f > 0) & cur["hit"] & ~trial["hit"]):
        return "lost_connection"
    for i, code in protected:
        if not reaches(d, i, args["roots"][code], band):
            return "lost_protected_exit"
    return "accepted"


def repair(b, stand, args, ref, old):
    groups = sorted(read(OUT / "bottlenecks.json"), key=lambda g: (-g["cells"], g["bank"]))
    protected = [
        (g["id"], int(args["flat"][g["contact"]])) for g in read(m.OUT / "diagnosis.json")["donors"]
    ]
    z = stand.copy()
    cur = old
    logs = []
    for n, g in enumerate(groups):
        i, j, k = g["bank"], g["water"], g["code"]
        log = {"bank": i, "code": k, "cells": g["cells"]}
        logs.append(log)
        if g["cause"] != "blocked_contact":
            log["result"] = g["cause"]
            continue
        if cur["first"][i] == k and cur["hit"][i]:
            log["result"] = "already_connected"
            continue
        change = proposal(g, z, b, args, old)
        if change is None:
            log["result"] = "no_safe_headroom_or_path"
            continue
        ids, h = change
        trial = z.copy()
        trial[ids] = h
        candidate = graph(trial, args)
        reason = screen(g, candidate, cur, ref, args, protected)
        log.update(result=reason, modified=int(np.sum(z[ids] != h)))
        if reason == "accepted":
            protected.extend([(i, k), (j, k)])
            z, cur = trial, candidate
            log.update(path=ids.tolist(), levels=h.tolist())
        if n % 20 == 0:
            print(n, reason, flush=True)
    return z, logs


def replay(b, stand, args, old, logs, offset):
    z = stand + offset
    lookup = {g["bank"]: g for g in read(OUT / "bottlenecks.json")}
    for item in logs:
        if item["result"] == "accepted":
            ids, h = proposal(lookup[item["bank"]], z, b + offset, args, old)
            check(ids.tolist() == item["path"], "geometry drift")
            z[ids] = h
    return z


def surface(name, z, args, dtype="float64"):
    path = OUT / (name + ".tif")
    a = z.reshape(args["labels"].shape)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        crs=32722,
        width=a.shape[1],
        height=a.shape[0],
        transform=args["tr"],
        dtype=dtype,
        count=1,
        compress="deflate",
        predictor=3,
        nodata=np.nan,
        tiled=True,
    ) as ds:
        ds.write(a.astype(dtype), 1)
    with rasterio.open(path) as ds:
        out = ds.read(1)
    check(np.array_equal(out, a.astype(dtype), equal_nan=True), "serialization")
    return out.astype(float).ravel()


def category(first, after, lab):
    return (lab == 0) & (first > 0) & (after == 0)


def inventory(ref, old, new, args):
    lab = args["flat"]
    dry = lab == 0
    before = ref["first"]
    lost = category(before, old["first"], lab)
    f = new["first"]
    recover = lost & (f == before)
    connected = np.zeros_like(lost)
    for k, root in args["roots"].items():
        if reaches(new["d"], root, root, args["outlet"].ravel()):
            hit = r.terminal(new["d"], np.arange(lab.size) == root) == root
            connected |= recover & (before == k) & hit
    mapped = np.zeros_like(lost)
    with np.load(OUT / "lost_paths.npz") as data:
        mapped[data["source"]] = data["mapped"]
    return {
        "B0_lost": dry & (before > 0) & (f == 0),
        "recovered": recover,
        "valid": connected,
        "terrestrial_valid": connected & ~mapped,
        "not_restored": lost & ~recover,
        "gained_vs_B0": dry & (before == 0) & (f > 0),
        "switched": dry & (before > 0) & (f > 0) & (f != before),
        "incremental_loss": dry & (old["first"] > 0) & (f == 0),
        "incremental_gain": dry & (old["first"] == 0) & (f > 0),
        "closed_bank": args["bank"] & new["closed"] & ~ref["closed"],
        "new_closed_vs_R3": dry & new["closed"] & ~old["closed"],
        "terminal_bank": args["bank"]
        & new["closed"]
        & ~ref["closed"]
        & (new["d"] == np.arange(lab.size)),
    }


def quantify(maps, args, ref, new):
    result = {}
    for code, (_, u) in args["features"].items():
        result[u.name] = {}
        for key, mask in maps.items():
            if "closed" in key or key == "terminal_bank":
                region = binary_dilation(args["labels"] == code, np.ones((3, 3))).ravel()
            elif key in ("gained_vs_B0", "incremental_gain"):
                region = new["first"] == code
            else:
                region = ref["first"] == code
            result[u.name][key] = int((region & mask).sum())
    return {"features": result, "pooled": {k: int(v.sum()) for k, v in maps.items()}}


def balance(args, maps, logs, ref, old, new):
    with np.load(OUT / "lost_paths.npz") as data:
        bank = data["bank"]
        source = data["source"]
    report = []
    reasons = Counter()
    lookup = {item["bank"]: item for item in logs}
    for g in read(OUT / "bottlenecks.json"):
        ids = source[bank == g["bank"]]
        status = lookup[g["bank"]]["result"]
        remainder = int(maps["not_restored"][ids].sum())
        reasons[status] += remainder
        report.append(
            dict(
                g,
                result=status,
                remaining=remainder,
                recovered=len(ids) - remainder,
                verified=int(maps["valid"][ids].sum()),
                R4_path=m.trace(new["d"], g["bank"]),
            )
        )
    check(sum(reasons.values()) == maps["not_restored"].sum(), "balance")
    save("balance.json", {"remaining_by_reason": reasons, "entries": report})


def original_info(key, cached_row, surface, args):
    row = dict(cached_row)
    row["good"], row["external"] = r.flat_physical(
        surface, args["labels"], args["boxes"], args["features"], args["tr"]
    )
    row["edge"] = r.directions(surface)[1]
    row["stop"] = r.terminal(row["d"], np.zeros(surface.size, bool))
    return row


def decision(rows, summary, stress):
    failures = []
    for key in ("closed_bank", "switched", "incremental_loss"):
        if summary[key]:
            failures.append(key)
    if summary["valid"] != summary["recovered"]:
        failures.append("unverified_recovery")
    if not stress["float32"]["same_graph"]:
        failures.append("float32")
    safe = not summary["new_closed_vs_R3"]
    for area in map(str, r.AREAS):
        s, b, x = [rows[k][area]["pooled"] for k in ("standalone", "B0", "R4")]
        for k in ("lost_connected_inbound", "physical_exit_losses", "physical_external_losses"):
            if x[k]:
                failures.append(area + "_" + k)
                safe = False
        for k in ("components", "internal_terminal_segments"):
            if x[k] > s[k]:
                failures.append(area + "_" + k)
        for k in ("crossed", "d8_connected_cells"):
            if x[k] < s[k]:
                failures.append(area + "_" + k)
        if x["inside_fraction"] + 1e-8 < s["inside_fraction"]:
            failures.append(area + "_share")
        if x["centerline_m"]["median"] > s["centerline_m"]["median"] + 1e-8:
            failures.append(area + "_distance")
        if x["extra_parallel"] > b["extra_parallel"]:
            failures.append(area + "_parallel")
    if summary["not_restored"]:
        failures.append("unresolved_B0_entries")
    if not failures:
        return "PASS_STANDALONE_FUNCTIONAL_PILOT", []
    if safe and summary["valid"]:
        return "PARTIAL_LATERAL_RECOVERY", failures
    return "REJECT_LATERAL_REMEDIATION", failures


def numeric(z, reference, args, ref):
    shape = args["labels"].shape
    single = surface("R4_float32", z, args, "float32")
    rounded = z.copy()
    wet = args["flat"] > 0
    rounded[wet] = np.round(z[wet], 2)
    stress = {}
    for key, v in [("float32", single), ("water_round2", rounded)]:
        row = graph(v, args)
        acc = r.accumulation(row["d"], np.isfinite(v))
        stream = io.StringIO()
        row["acc"] = acc
        info = original_info(key, row, v.reshape(shape), args)
        metrics, _ = m.measure(info, ref, args, args["geom"], key, stream)
        stress[key] = {
            "same_graph": np.array_equal(row["d"], reference["d"]),
            "changed_receivers": int((row["d"] != reference["d"]).sum()),
            "changed_accumulation": int((acc != reference["acc"]).sum()),
            "changed_first": int((row["first"] != reference["first"]).sum()),
            "changed_hits": int((row["hit"] != reference["hit"]).sum()),
            "exact_land": np.array_equal(v[~wet], z[~wet], equal_nan=True),
            "max_error_m": float(np.nanmax(abs(v - z))),
            "metrics": metrics,
        }
    return stress


def run():
    sealed()
    started = time.perf_counter()
    surfaces, args = data()
    shape = args["labels"].shape
    b = surfaces["B0"].ravel()
    z = surfaces["standalone"].ravel()
    lab = args["flat"]
    rows = {k: cached(k, args) for k in surfaces}
    ref, old = rows["B0"], rows["standalone"]
    tic = time.perf_counter()
    corrected, logs = repair(b, z, args, ref, old)
    duration = time.perf_counter() - tic
    save("interventions.json", logs)
    print("stopped", Counter(i["result"] for i in logs), flush=True)
    permitted = np.isin(lab, list(args["roots"]))
    check(np.array_equal(z[~permitted], corrected[~permitted], equal_nan=True), "scope")
    check(np.array_equal(np.isfinite(z), np.isfinite(corrected)), "validity")
    check(
        np.array_equal(corrected, replay(b, z, args, old, logs, 0), equal_nan=True), "determinism"
    )
    errors = {}
    for c in CONFIG["offsets_m"]:
        moved = replay(b, z, args, old, logs, c)
        errors[str(c)] = float(np.nanmax(abs(moved - c - corrected)))
        check(errors[str(c)] <= CONFIG["vertical_tolerance_m"], "translation")
    new = graph(corrected, args)
    new["acc"] = r.accumulation(new["d"], np.isfinite(corrected))
    valid = np.isfinite(corrected)
    check((corrected[new["d"][valid]] <= corrected[valid]).all(), "uphill")
    for step in CONFIG["partitions"]:
        a = z.copy().reshape(shape)
        for start in range(0, shape[0], step):
            for log in logs:
                if log["result"] == "accepted":
                    idx = np.asarray(log["path"])
                    pick = (idx // shape[1] >= start) & (idx // shape[1] < start + step)
                    a.ravel()[idx[pick]] = np.asarray(log["levels"])[pick]
        check(
            np.array_equal(a.ravel(), corrected, equal_nan=True)
            and np.array_equal(r.route(a)[0], new["d"]),
            "partition",
        )
    surface("R4", corrected, args)
    surface("R4_minus_R3", corrected - z, args)
    surfaces["R4"] = corrected.reshape(shape)
    rows["R4"] = new
    maps = inventory(ref, old, new, args)
    summary = quantify(maps, args, ref, new)
    balance(args, maps, logs, ref, old, new)
    with patch.object(r, "OUT", OUT):
        for k, v in maps.items():
            r.raster(k, v.reshape(shape).astype("uint8"), args["tr"])
    scores = {}
    time_by_mode = {}
    path = OUT / "channels.geojsonl"
    with path.open("x") as stream:
        for mode in MODES:
            tic = time.perf_counter()
            info = original_info(mode, rows[mode], surfaces[mode], args)
            if mode == "B0":
                control = info
            scores[mode], _ = m.measure(info, control, args, args["geom"], mode, stream)
            if mode != "R4":
                check(scores[mode] == read(m.OUT / "metrics.json")[mode], "cached comparator")
            else:
                with patch.object(r, "OUT", OUT):
                    r.output_rasters(mode, surfaces[mode], info, args["tr"])
            time_by_mode[mode] = time.perf_counter() - tic
    save("metrics.json", scores)
    save("attribution.json", summary)
    np.savez_compressed(
        OUT / "receiver_changes.npz",
        B0=ref["d"],
        R3=old["d"],
        R4=new["d"],
        B0_first=ref["first"],
        R3_first=old["first"],
        R4_first=new["first"],
        R4_terminal=r.terminal(new["d"], np.zeros(lab.size, bool)),
        shape=shape,
    )
    stress = numeric(corrected, new, args, control)
    save("serialization.json", stress)
    with patch.object(m, "OUT", OUT), patch.object(m, "MODES", MODES):
        m.vectorize(path, scores)
    status, failures = decision(scores, summary["pooled"], stress)
    d = {
        "STATUS": status,
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "FREEZE_SHA256": sha(OUT / "freeze.json"),
        "counts": summary["pooled"],
        "changed": m.delta(corrected - z, permitted),
        "failures": failures,
        "translation_errors": errors,
        "deterministic_replay": True,
        "valid_mask": True,
        "outside_exact": True,
        "acyclic": True,
        "partition_consistent": True,
        "processing_seconds": duration,
        "vector_metrics_seconds": time_by_mode,
        "peak_working_set_bytes": r.peak_memory(),
        "seconds": time.perf_counter() - started,
        "production_change": False,
        "training_steps": 0,
        "independent": False,
        "limitations": ["Unresolved confluence", "Unmapped pool outlets", "Exploratory Rio do Sul"],
        "NEXT_STAGE": "REVIEW_UNRESOLVED_OUTLETS_AND_BRANCHING",
    }
    files = {k.name: sha(k) for k in OUT.iterdir() if k.is_file()}
    save("result_manifest.json", {"files": files, "decision": d})
    save("decision.json", dict(d, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(status, read(OUT / "decision.json")["RESULT_SHA256"])


def verify():
    sealed()
    manifest = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(
        read(OUT / "decision.json") == dict(manifest["decision"], RESULT_SHA256=digest), "decision"
    )
    for k, v in manifest["files"].items():
        check(sha(OUT / k) == v, k)
    print("VERIFIED", digest)


if __name__ == "__main__":
    actions = {"--diagnose": diagnose, "--freeze": freeze, "--run": run, "--verify": verify}
    check(len(sys.argv) == 2 and sys.argv[1] in actions, "command")
    actions[sys.argv[1]]()
