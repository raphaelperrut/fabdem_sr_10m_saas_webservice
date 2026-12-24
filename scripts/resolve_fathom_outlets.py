"""Rio do Sul R5. Use unmodified R2 routing and R4 controls."""

import sys
import time
from collections import Counter
from unittest.mock import patch

import numpy as np
import shapely as sh
from scipy.ndimage import binary_dilation

sys.dont_write_bytecode = True
import preserve_fathom_lateral_capture as q  # noqa: E402

m, r, sha, check, read = q.m, q.r, q.sha, q.check, q.read
HEAD = "6f9c1767a35e20851e91942e919f0e480002e884"
PREV = "e63ed3430efce451c31d1780d3cb2aa67775bd30aed311637a54333233f7386c"
OUT = r.e.BASE / "S02-I17-R5-OUTLET-AND-BRANCHING-RESOLUTION"
TEST = r.e.ROOT / "tests/unit/test_fathom_outlet_resolution.py"
MODES = ["B0", "R3", "R4", "R5"]


def save(name, obj):
    with patch.object(q, "OUT", OUT):
        q.save(name + ".json", obj)


def auth():
    check(sha(q.OUT / "result_manifest.json") == PREV, "R4 seal")
    with patch.object(q, "HEAD", HEAD):
        q.verify()


def inputs():
    s, a = q.data()
    z = {"B0": s["B0"].ravel(), "R3": s["standalone"].ravel()}
    rows = {k: q.cached(name, a) for k, name in [("B0", "B0"), ("R3", "standalone")]}
    with patch.object(m, "OUT", q.OUT):
        z["R4"] = q.load("R4_float32", a).astype(float).ravel()
        rows["R4"] = q.cached("R4", a)
    return z, a, rows


def profile(row, a, k):
    d = row["d"]
    t, dist, _ = a["geom"]
    lab = a["flat"]
    ids = np.flatnonzero(
        (lab == k) & (lab[d] == k) & (row["acc"] >= 100) & (d != np.arange(len(d)))
    )
    stations = np.arange(40, a["features"][k][1].line.length, 40)
    counts = [int(np.sum((t[ids] < x) & (x <= t[d[ids]]))) for x in stations]
    return {
        "parallel": sum(max(n - 1, 0) for n in counts),
        "crossed": sum(n > 0 for n in counts),
        "median_m": float(np.median(dist[ids])) if len(ids) else None,
        "counts": counts,
    }


def audit(a, z, rows):
    lab = a["flat"]
    dry = lab == 0
    old = rows["R3"]
    base = rows["B0"]
    cur = z["R3"].copy()
    logs = []
    for g in read(q.OUT / "interventions.json"):
        if g["result"] != "accepted":
            continue
        k = g["code"]
        p = g["path"]
        cur[p] = g["levels"]
        new = q.graph(cur, a)
        new["acc"] = r.accumulation(new["d"], np.isfinite(cur))
        before = profile(old, a, k)
        after = profile(new, a, k)
        gain = dry & (old["first"] == 0) & (new["first"] > 0)
        extra = np.flatnonzero(gain & (base["first"] == 0))
        path = m.trace(new["d"], g["bank"])
        off = a["geom"][1][path]
        near = np.flatnonzero((lab[path] == k) & (off <= 10))
        logs.append(
            {
                "bank": g["bank"],
                "code": k,
                "modified": g["modified"],
                "recovered": int(gain.sum() - len(extra)),
                "new_capture_ids": extra.tolist(),
                "closed_added": int((dry & new["closed"] & ~old["closed"]).sum()),
                "closed_removed": int((dry & old["closed"] & ~new["closed"]).sum()),
                "before": before,
                "after": after,
                "extra_delta": after["parallel"] - before["parallel"],
                "hops_to_10m_axis": int(near[0]) if near.size else None,
                "route": path,
            }
        )
        old = new
    check(
        np.array_equal(old["d"], rows["R4"]["d"])
        and np.array_equal(cur.astype("f"), z["R4"], equal_nan=True),
        "ordered R4 replay",
    )
    save("branching", logs)
    check(sum(len(i["new_capture_ids"]) for i in logs) == 152, "capture balance")
    return logs


def evidence(a, z, rows):
    direction = read(r.p.OUT / "direction.json")["axes"]
    inventory = {}
    lab = a["flat"]
    band = a["outlet"].ravel()
    entries = read(q.OUT / "balance.json")["entries"]
    for k, (site, u) in a["features"].items():
        roots = np.flatnonzero((lab == k) & (band == 1))
        evidence = {}
        if len(roots):
            for mode, row in rows.items():
                path = m.trace(row["d"], roots[0])
                evidence[mode] = {
                    "path": path,
                    "levels": z[mode][path].tolist(),
                    "external": bool(2 in band[path]),
                    "receiving_m": z[mode][path[1]] if len(path) > 1 else None,
                }
        reason = Counter()
        for g in entries:
            if g["code"] == k and g["remaining"]:
                reason[g["result"]] += g["remaining"]
        status = "unavailable" if u.line is None else "ambiguous"
        if k in a["roots"] and all(v["external"] for v in evidence.values()):
            status = "consistently_inferred"
        inventory[u.name] = {
            "code": k,
            "site": site,
            "status": status,
            "proxy": evidence,
            "topology": direction.get(u.name),
            "remaining_by_reason": dict(reason),
            "closed_ids": np.flatnonzero(
                binary_dilation(a["labels"] == k, np.ones((3, 3))).ravel()
                & (lab == 0)
                & rows["R4"]["closed"]
                & ~rows["B0"]["closed"]
            ).tolist(),
        }
    save(
        "outlets",
        {
            "features": inventory,
            "independent": False,
            "imagery": (
                "R1 cache inventory found no overlapping Sentinel-2. No documented pool "
                "exits. Junction arms unresolved."
            ),
            "gross_lost_cells": sum(
                sum(v["remaining_by_reason"].values()) for v in inventory.values()
            ),
            "gained_cells": 184,
        },
    )
    return inventory


def diagnose():
    auth()
    OUT.mkdir()
    z, a, rows = inputs()
    evidence(a, z, rows)
    audit(a, z, rows)
    save(
        "diagnosis",
        {
            "previous": PREV,
            "hashes": {k: sha(OUT / (k + ".json")) for k in ["branching", "outlets"]},
        },
    )


CONFIG = {
    "condition": [3, 5, 6],
    "fallback": (
        "All other units retain B0. No external continuation on 4, pools "
        "unavailable, junction ambiguous. On 7 the dominant lost entries at 330 m "
        "have zero fall to the receiving flat and R4 found no verified exit."
    ),
    "tree": (
        "One shared tree per eligible reach from R3 tree cost with squared axis "
        "distance in pixel units on uniform mask. Start at R3. Constrain only "
        "verified incoming R4 water contacts from B0 same-unit donors. Propagate "
        "once downstream allowing one frozen Float32 quantum per rank, bounded by R4"
        " outlet. Preserve all other R3 elevations."
    ),
    "thresholds_m2": list(r.AREAS),
    "translation_tolerance_m": 1e-8,
    "accept": (
        "At every threshold pooled and on conditioned subset require more crossed "
        "stations and connected cells than B0, at least R4 counts, median distance "
        "no worse than R3 + 1e-8 m, extra crossings <= B0, components and internal "
        "terminals <= B0. No lost B0 certified tributaries, physical losses, lost B0"
        " first contacts, switches, unverified new gains, newly closed land or lost "
        "verified R4 recovery. No added closed water terminals. Numerical integrity "
        "mandatory."
    ),
    "partial": (
        "Require verified recovered land, D8 gains over B0 and more stations at all "
        "thresholds, no physical or certified tributary losses, no increase of "
        "closures or switches over R4. Reject otherwise. Block if no eligible "
        "outlets."
    ),
    "strategy": (
        "Transfer only on pass. Replace strategy for residual algorithmic defects, "
        "acquire hydraulic inputs if evidence alone blocks."
    ),
}


def freeze():
    auth()
    diag = read(OUT / "diagnosis.json")
    check(
        diag["previous"] == PREV
        and all(sha(OUT / (k + ".json")) == v for k, v in diag["hashes"].items()),
        "diagnosis",
    )
    verified = {
        v["code"]
        for v in read(OUT / "outlets.json")["features"].values()
        if v["status"] == "consistently_inferred"
    }
    check(verified == {3, 5, 6, 7}, "outlet inventory")
    save(
        "configuration",
        {
            "policy": CONFIG,
            "script": sha(__file__),
            "tests": sha(TEST),
            "diagnosis": sha(OUT / "diagnosis.json"),
        },
    )
    save("freeze", {"configuration": sha(OUT / "configuration.json")})


def sealed():
    auth()
    cfg = read(OUT / "configuration.json")
    check(
        sha(OUT / "configuration.json") == read(OUT / "freeze.json")["configuration"]
        and cfg
        == {
            "policy": CONFIG,
            "script": sha(__file__),
            "tests": sha(TEST),
            "diagnosis": sha(OUT / "diagnosis.json"),
        },
        "freeze",
    )
    for k, h in read(OUT / "diagnosis.json")["hashes"].items():
        check(sha(OUT / (k + ".json")) == h, k)


def propagate(z, cap, parent, order, rank, floor, quantum):
    for i in reversed(order):
        if i not in cap:
            continue
        j = parent[i]
        z[i] = min(z[i], max(floor, cap[i]))
        if i != j:
            cap[j] = min(cap.get(j, np.inf), z[i] - quantum * (rank[i] - rank[j]))


def build(a, z, rows, offset=0):
    lab = a["flat"]
    b = z["B0"] + offset
    h = z["R4"] + offset
    y = b.copy()
    t, dist, local = a["geom"]
    graph = rows["R4"]
    d = graph["d"]
    logs = {}
    for k in CONFIG["condition"]:
        root = a["roots"][k]
        unit = lab == k
        y[unit] = z["R3"][unit] + offset
        parent, order, rank = m.tree(
            np.zeros_like(y), lab, root, a["width"], (t, dist**2 / 10, local)
        )
        check(len(order) == unit.sum(), "disconnected mask")
        donors = np.flatnonzero((lab == 0) & unit[d] & (rows["B0"]["first"] == k) & graph["hit"])
        contacts = np.unique(d[donors])
        caps = {i: h[i] for i in contacts if h[i] < y[i]}
        logs[k] = {"contacts": contacts.tolist(), "lowered_contacts": list(map(int, caps))}
        propagate(y, caps, parent, order, rank, h[root], q.CONFIG["quantum"][str(k)])
        logs[k]["paths_union"] = len(caps)
    return y, logs


def compare(x, b, s, h):
    fail = []
    for key in ["crossed", "d8_connected_cells"]:
        if x[key] <= b[key] or x[key] < h[key]:
            fail.append(key)
    for key in [
        "components",
        "internal_terminal_segments",
        "extra_parallel",
        "closed_water_terminals",
    ]:
        if x[key] > b[key]:
            fail.append(key)
    if x["centerline_m"]["median"] > s["centerline_m"]["median"] + 1e-8:
        fail.append("alignment")
    return fail + [
        k
        for k in ["lost_connected_inbound", "physical_exit_losses", "physical_external_losses"]
        if x[k]
    ]


def decide(scores, sub, bal):
    fail = []
    for label, table in [("all", scores), ("conditioned", sub)]:
        for area in map(str, r.AREAS):
            b, s, h, x = [table[k][area]["pooled"] for k in MODES]
            fail.extend(f"{label}/{area}/{key}" for key in compare(x, b, s, h))
    cur = bal["R5"]["pooled"]
    prior = bal["R4"]["pooled"]
    for key in [
        "lost",
        "switched",
        "closed_bank",
        "closed_land",
        "gained",
        "lost_verified_R4",
        "new_water_sinks",
        "lost_physical_cells",
        "lost_external_cells",
    ]:
        if cur[key]:
            fail.append(key)
    if not CONFIG["condition"]:
        return "BLOCKED_HYDRAULIC_OUTLET_DATA", fail, "TARGETED_HYDRAULIC_INPUT_ACQUISITION"
    if not fail:
        return "PASS_SELECTIVE_CONDITIONING_PILOT", fail, "GEOGRAPHIC_TRANSFER_TESTING"
    safe = (
        cur["verified_land_recovery"] > 0
        and all(cur[k] <= prior[k] for k in ("closed_land", "closed_bank", "switched"))
        and not (cur["lost_physical_cells"] or cur["lost_external_cells"])
    )
    for area in map(str, r.AREAS):
        b, x = [scores[k][area]["pooled"] for k in ["B0", "R5"]]
        safe &= not x["lost_connected_inbound"] and all(
            x[j] > b[j] for j in ("crossed", "d8_connected_cells")
        )
    return (
        ("PARTIAL_SELECTIVE_RECOVERY" if safe else "REJECT_SELECTIVE_CONDITIONING"),
        fail,
        "REPLACE_CURRENT_CONDITIONING_STRATEGY",
    )


def balances(a, z, rows):
    lab = a["flat"]
    dry = lab == 0
    ref = rows["B0"]
    f = ref["first"]
    ids = np.flatnonzero(dry & np.logical_or.reduce([v["first"] > 0 for v in rows.values()]))
    land = dry.copy()
    land[ids] = ~sh.contains_xy(
        r.p.water_polygons(r.p.sources()), *r.xy(ids, a["tr"], a["width"]).T
    )
    lost = dry & (f > 0) & (rows["R3"]["first"] == 0)
    out = {}
    verified = {}
    for mode in MODES:
        row = rows[mode]
        g = row["first"]
        valid = np.zeros_like(dry)
        for k, root in a["roots"].items():
            if q.reaches(row["d"], root, root, a["outlet"].ravel()):
                valid |= (g == k) & (r.terminal(row["d"], np.arange(len(lab)) == root) == root)
        verified[mode] = valid & lost & (g == f)
    for mode, row in rows.items():
        g = row["first"]
        d = row["d"]
        new_closed = row["closed"] & ~ref["closed"]
        sink = (d == np.arange(len(d))) & row["closed"]
        before = (ref["d"] == np.arange(len(d))) & ref["closed"]
        masks = dict(
            **q.attribution(ref, row, lab),
            contribution=dry & (g > 0),
            mapped_land_contribution=land & (g > 0),
            land_to_internal_proxy=land & row["hit"] & (g > 0),
            recovered=lost & (g == f),
            verified_land_recovery=land & verified[mode],
            lost_verified_R4=verified["R4"] & ~verified[mode],
            closed_bank=a["bank"] & new_closed,
            closed_land=dry & new_closed,
            new_water_sinks=(lab > 0) & sink & ~before,
            lost_physical_cells=(lab > 0) & ref["good"] & ~row["good"],
            lost_external_cells=(lab > 0) & ref["external"] & ~row["external"],
        )
        owner = np.where(lab > 0, lab, np.where(f > 0, f, g))
        owner = np.where(owner, owner, a["zone"].ravel())
        groups = {
            "pooled": np.ones_like(dry),
            "conditioned": np.isin(owner, CONFIG["condition"]),
            "fallback": ~np.isin(owner, CONFIG["condition"]),
        }
        groups.update({u.name: owner == k for k, (_, u) in a["features"].items()})
        out[mode] = {}
        for name, region in groups.items():
            vals = {key: int(np.sum(mask & region)) for key, mask in masks.items()}
            vals["change_from_B0"] = m.delta(z[mode] - z["B0"], region & (lab > 0))
            vals["water_cells"] = int(np.sum(region & (lab > 0)))
            out[mode][name] = vals
        if mode == "R5":
            np.savez_compressed(
                OUT / "exceptions.npz", **{k: np.flatnonzero(v) for k, v in masks.items()}
            )
    return out


def sections(a, z, rows):
    lab = a["flat"]
    t, dist, _ = a["geom"]
    w = a["width"]
    result = {}
    for k in CONFIG["condition"]:
        u = a["features"][k][1]
        result[u.name] = {}
        for mode, row in rows.items():
            d = row["d"]
            h = z[mode]
            ids = np.flatnonzero(lab == k)
            data = profile(row, a, k)
            toward = np.full(len(ids), -np.inf)
            along = toward.copy()
            for dy, dx in r.DIRS:
                j = ids + dy * w + dx
                slope = (h[ids] - h[j]) / (10 * np.hypot(dx, dy))
                for arr, mask in [(toward, dist[j] < dist[ids]), (along, t[j] > t[ids])]:
                    np.maximum(arr, slope, out=arr, where=(lab[j] == k) & mask)
            data["sections"] = []
            for station in np.arange(40, u.line.length, 40):
                sel = np.where(abs(t[ids] - station) <= 5)[0]
                data["sections"].append(
                    [
                        {
                            "id": i,
                            "z": h[i],
                            "distance": dist[i],
                            "receiver": d[i],
                            "acc_cells": row["acc"][i],
                            "best_inward_slope": toward[n] if np.isfinite(toward[n]) else None,
                            "best_downstream_slope": along[n] if np.isfinite(along[n]) else None,
                        }
                        for n in sel
                        for i in [ids[n]]
                    ]
                )
            result[u.name][mode] = data
    save("cross_sections", result)


def run():
    import os

    sealed()
    tic = time.perf_counter()
    z, a, rows = inputs()
    lab = a["flat"]
    shape = a["labels"].shape
    wet = np.isin(lab, CONFIG["condition"])
    start = time.perf_counter()
    y, log = build(a, z, rows)
    duration = time.perf_counter() - start
    save("intervention", log)
    check(np.array_equal(y, build(a, z, rows)[0], equal_nan=True), "repeat")
    errors = {}
    for offset in [-800, 800]:
        moved = build(a, z, rows, offset)[0]
        errors[str(offset)] = float(np.nanmax(abs(moved - offset - y)))
        check(errors[str(offset)] <= CONFIG["translation_tolerance_m"], "translation")
    y = y.astype("f").astype(float)
    d = q.graph(y, a)["d"]
    with patch.object(q, "OUT", OUT), patch.object(r, "OUT", OUT):
        z["R5"] = q.surface("R5", y, a, "float32")
        for key in MODES[:-1]:
            q.surface("R5_minus_" + key, y - z[key], a, "float32")
        for key, mask in [("conditioned", wet), ("abstained", (lab > 0) & ~wet)]:
            r.raster(key, mask.reshape(shape).astype("uint8"), a["tr"])
    for size in [7, 128]:
        tiled = z["B0"].reshape(shape).copy()
        for i in range(0, shape[0], size):
            sl = slice(i, i + size)
            np.copyto(tiled[sl], y.reshape(shape)[sl], where=wet.reshape(shape)[sl])
        check(
            np.array_equal(tiled.ravel(), y, equal_nan=True)
            and np.array_equal(r.route(tiled)[0], d),
            "shared-context assembly",
        )
    check(
        np.array_equal(y[~wet], z["B0"][~wet], equal_nan=True)
        and np.array_equal(np.isfinite(y), np.isfinite(z["B0"])),
        "scope",
    )
    rows["R5"] = q.graph(z["R5"], a)
    check(np.array_equal(d, rows["R5"]["d"]), "serialized D8")
    valid = np.isfinite(y)
    rows["R5"]["acc"] = r.accumulation(d, valid)
    check((y[d[valid]] <= y[valid]).all(), "uphill")
    scores, sub, net = {}, {}, {}
    scope = dict(
        a,
        zone=np.where(np.isin(a["zone"], CONFIG["condition"]), a["zone"], 0),
        features={k: a["features"][k] for k in CONFIG["condition"]},
    )
    geom = tuple(np.where(scope["zone"].ravel() > 0, v, np.nan) for v in a["geom"])
    path = OUT / "channels.geojsonl"
    cache = read(q.OUT / "metrics.json")
    with path.open("x") as stream, open(os.devnull, "w") as discard:
        for key in MODES:
            row = q.original_info(key, rows[key], z[key].reshape(shape), a)
            rows[key] = row
            scores[key], masks = m.measure(row, rows["B0"], a, a["geom"], key, stream)
            if key != "R5":
                check(
                    scores[key] == cache["standalone" if key == "R3" else key], "comparator " + key
                )
            sub[key], _ = m.measure(row, rows["B0"], scope, geom, key, discard)
            for area, mask in masks.items():
                net[key, area] = mask
    with patch.object(r, "OUT", OUT):
        r.output_rasters("R5", y.reshape(shape), rows["R5"], a["tr"])
    with patch.object(m, "OUT", OUT), patch.object(m, "MODES", MODES):
        m.vectorize(path, scores)
        m.maps(net, a)
    sections(a, z, rows)
    bal = balances(a, z, rows)
    save("balance", bal)
    save("metrics", scores)
    save("conditioned_metrics", sub)
    status, fail, nxt = decide(scores, sub, bal)
    decision = {
        "STATUS": status,
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "FREEZE_SHA256": sha(OUT / "freeze.json"),
        "failures": fail,
        "counts": bal["R5"]["pooled"],
        "conditioned_cells": wet.sum(),
        "fallback_cells": ((lab > 0) & ~wet).sum(),
        "translation_errors_m": errors,
        "serialization_same_receivers": True,
        "deterministic": True,
        "partition_assembly": True,
        "exact_exterior": True,
        "nodata_preserved": True,
        "acyclic": True,
        "processing_seconds": duration,
        "seconds": time.perf_counter() - tic,
        "peak_python_bytes": r.peak_memory(),
        "independent": False,
        "production_change": False,
        "training_steps": 0,
        "NEXT_STAGE": nxt,
    }
    save(
        "result_manifest",
        {"files": {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}, "decision": decision},
    )
    save("decision", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(read(OUT / "decision.json"))


def verify():
    sealed()
    seal = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(read(OUT / "decision.json") == dict(seal["decision"], RESULT_SHA256=digest), "decision")
    for name, h in seal["files"].items():
        check(sha(OUT / name) == h, name)
    print("R5 VERIFIED", digest)


if __name__ == "__main__":
    {"--diagnose": diagnose, "--freeze": freeze, "--run": run, "--verify": verify}[sys.argv[1]]()
