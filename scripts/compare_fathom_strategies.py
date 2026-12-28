"""I20B fixed-parent comparison. No network access or full raster processing."""

import heapq
import io
import math
import subprocess
import sys
import time
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import rasterio
import shapely as sh
from PIL import Image, ImageDraw
from rasterio.vrt import WarpedVRT

import transfer_fathom_hydro as t
from fathom_values import FathomValues, convert_fathom_raw_to_meters

r, m, p, q, c = t.r, t.m, t.p, t.q, t.c
read, save, check, sha = t.read, t.save, t.check, t.sha
OUT = r.e.BASE / "S02-I20B-INTERPOLATION-AND-HYDRO-ENFORCEMENT"
HEAD = "489ebd762a1ed0682a1673e55cb9f6636fa63a7d"
PREV = "a3d054c5c4fb52814ba3e1d18726ddd7961c77f561feb49b2ca4dbd4da7109ba"
TEST = r.e.ROOT / "tests/unit/test_fathom_strategies.py"
PARENT = {
    "B0": "B0",
    "C10": "C10",
    "B-H19": "B0",
    "C-H19": "C10",
    "B-BR": "B0",
    "C-BR": "C10",
    "SR10": "SR10",
}
ARMS = list(PARENT)[2:6]
PHASES = ["RAW_CANDIDATE", "SAFE_OUTPUT"]
LIMIT = 80
DEPTH = p.h.CONFIG["junction_max_difference_m"]
POLICY = {
    "parents": PARENT,
    "thresholds_m2": list(r.AREAS),
    "BR": (
        "Water only. D8 sink with at least 1 ha, including tributary "
        "contacts. Same connected bank polygon. No pools, structures, "
        "endpoints or divides. Local OSM orientation corroborated by F30 "
        "tangent. Require lower water continuing another station or "
        "reaching an existing exit. No global outlet assumption."
    ),
    "cost": (
        "Dijkstra on length states. Orthogonal 10 m, diagonal sqrt(200) "
        "m. Two 40 m stations maximum, maximum cut from R1 junction "
        "tolerance 1 m. Minimize cut volume plus a one-ULP pixel cost "
        "per 10 m, shortest tie. One pass largest catchment first, "
        "disjoint corrections."
    ),
    "safety": (
        "I20 guards relative to parent. No new closed land, sinks, "
        "contradicted gains or switches, physical path or certified "
        "tributary losses, loss of already connected mapped land or "
        "inbound count connected at threshold. Gross mapped land losses "
        "below 1 ha and no net area reduction. Exact exterior, no new "
        "cut through dry land."
    ),
    "function": (
        "At 1 ha more stations or lower median with at least one "
        "additional connected cell or one fewer component. No station or "
        "connected cell loss, no more components or excess crossings, "
        "median within 10 m at every threshold. Exclude uncertain "
        "captures from credited connectivity. Require same gains after "
        "removing new capture and switch sources from candidate "
        "accumulation."
    ),
    "selection": (
        "Partial utility requires at least one accepted reach covering "
        ">=1% total water and a reproducible parent. Pass requires two "
        "sites, >=25% water and no aggregate regression vs B0 in "
        "stations, components, connected cells and certified inputs. "
        "Rank by sites, area then fewer modified cells. Historical-only "
        "C10 ineligible for operational preference. If no qualification "
        "suspend."
    ),
    "scope": (
        "I20 development data only. B0 and C10 native histories "
        "unchanged. No additional interpolation or smoothing of "
        "harmonized parents."
    ),
}


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("rev-parse", "HEAD^") == t.HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "git",
    )
    check(
        not git(
            "diff",
            HEAD,
            "--",
            "scripts/transfer_fathom_hydro.py",
            "scripts/consolidate_fathom_hydro.py",
        ),
        "code",
    )
    with patch.object(t.f, "HEAD", HEAD):
        t.f.verify()
    c.verify_files(c.OUT, t.PREV)
    c.verify_files(t.OUT, PREV)
    check(t.config() == read(t.OUT / "configuration.json"), "I20 freeze")
    for key, h in t.PINS.items():
        check(sha(t.FILES[key]) == h, key)
    check(
        sha(t.FILES["network"]) == read(t.OUT / "pilots.json")["inputs"]["network"]["sha256"],
        "network",
    )


def load(name, key):
    with rasterio.open(t.OUT / name / (key + ".tif")) as ds:
        grid = read(t.OUT / name / "summary.json")["grid"]
        check(
            ds.crs.to_epsg() == 32722
            and list(ds.transform) == grid["affine"]
            and list(ds.shape) == grid["shape"],
            "grid",
        )
        return ds.read(1)


def lineage(name):
    with (
        rasterio.open(t.OUT / name / "C10.tif") as ds,
        rasterio.open(t.FILES["C10"]) as hist,
        rasterio.open(t.FILES["F30"]) as raw,
    ):
        target, tr = t.crop(hist, ds.transform, ds.shape)
        source, orig = t.crop(raw, ds.transform, ds.shape)
        b = convert_fathom_raw_to_meters(
            FathomValues(source.data, ~np.ma.getmaskarray(source)),
            nodata=raw.nodata,
            scales=raw.scales,
            offsets=raw.offsets,
        ).values
        test = np.full(target.shape, np.nan, "f")
        t.warp.reproject(
            b,
            test,
            src_crs=raw.crs,
            src_transform=orig,
            dst_crs=hist.crs,
            dst_transform=tr,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=t.warp.Resampling.cubic_spline,
        )
        diff = abs(test[12:-12, 12:-12] - target.filled(np.nan)[12:-12, 12:-12])
        # Diagnostic only. Compare integer storage against C10 in centimetres.
        stored = np.zeros(target.shape, np.int32)
        check(not np.ma.getmaskarray(source).any(), "masked F30 window")
        t.warp.reproject(
            source.data,
            stored,
            src_crs=raw.crs,
            src_transform=orig,
            dst_crs=hist.crs,
            dst_transform=tr,
            resampling=t.warp.Resampling.cubic_spline,
        )
        err_cm = stored[12:-12, 12:-12] - np.rint(target.data[12:-12, 12:-12] * 100)
        check(np.isfinite(diff).all(), "C10 replay footprint")
        parent = ds.read(1)
        check(
            np.array_equal(
                t.historical_grid("C10", ds.transform, load(name, "B0")), parent, equal_nan=True
            ),
            "harmonization",
        )
        return {
            "pixels": diff.size,
            "exact": int((diff == 0).sum()),
            "integer_cm_mismatches": int(np.count_nonzero(err_cm)),
            "integer_cm_max": float(abs(err_cm).max()),
            "mae_m": float(np.mean(diff)),
            "max_m": float(np.max(diff)),
            "harmonized_exact": True,
        }


def setup(name):
    units, net, water, info = t.geometry(name)
    old = read(t.OUT / name / "summary.json")
    lab = load(name, "water")
    outlet = load(name, "outlet")
    tr = rasterio.Affine(*old["grid"]["affine"][:6])
    z = {key: load(name, key).astype(float).ravel() for key in ["B0", "C10", "SR10"]}
    valid = np.isfinite(z["B0"]).reshape(lab.shape)
    check(all(np.array_equal(np.isfinite(v), valid.ravel()) for v in z.values()), "valid")
    dist, ij = r.ndi.distance_transform_edt(lab == 0, return_indices=True)
    zone = np.where((dist <= 4) & valid, lab[tuple(ij)], 0)
    features = {k: (u.name, u) for k, u in enumerate(units, 1)}
    boxes = {}
    with rasterio.open(t.OUT / name / "B0.tif") as ds:
        for u in units:
            win, aff, _ = p.window(ds, u.polygon)
            i, j = ds.index(aff.c + 5, aff.f - 5)
            boxes[u.name] = np.s_[i : i + len(win), j : j + win.shape[1]]
    a = {
        "tr": tr,
        "features": features,
        "labels": lab,
        "flat": lab.ravel(),
        "zone": zone,
        "outlet": outlet,
        "boxes": boxes,
        "width": lab.shape[1],
    }
    a["bank"] = r.ndi.binary_dilation(lab > 0, np.ones((3, 3))).ravel() & (a["flat"] == 0)
    with patch.object(p, "network", return_value=(net, len(net))):
        a["geom"] = r.geometry_info(features, zone, tr)
    return z, a, water, info


def cubic_direction(name):
    # R1 samples can extend beyond the I20 crop. Use the same aligned cubic parent
    # throughout the contextual profile without writing a second mosaic.
    with rasterio.open(t.FILES["C10"]) as src, rasterio.open(t.FILES["B0"]) as grid:

        def opened(_):
            return WarpedVRT(
                src,
                crs=grid.crs,
                transform=grid.transform,
                width=grid.width,
                height=grid.height,
                resampling=t.warp.Resampling.bilinear,
                tolerance=1e-7,
            )

        with patch.object(t, "rasterio", SimpleNamespace(open=opened)):
            return t.geometry(name)[3]


def candidate19(name, parent, z, a, water, info):
    old = t.OUT / name
    if parent == "B0" and not (old / "candidate.json").exists():
        data = read(old / "summary.json")
        return z.copy(), {
            "reuse": "I20 abstention",
            "reasons": data["abstentions"],
            "execution": data.get("execution"),
        }
    unit = a["features"][1][1]
    with rasterio.open(old / (parent + ".tif")) as ds:
        site, reason = t.site(unit, water, ds, info["direction"] == "inferred")
    if reason:
        return z.copy(), {"reasons": [reason]}
    hf = z.reshape(a["labels"].shape).copy()
    sl = a["boxes"][unit.name]
    check(np.array_equal(site[4], a["outlet"][sl]), "local outlet")
    hf[sl] = site[3]["integrated"]
    if (
        t.boundary(hf, (a["zone"] > 0) | (a["outlet"] > 0))
        or r.ndi.label(a["labels"] == 1, np.ones((3, 3)))[1] != 1
    ):
        return z.copy(), {"reasons": ["incomplete upstream or split"]}
    result, log, _ = t.pipeline(z, hf.ravel(), a)
    reasons = [] if log["units"] else ["no consistent exit or insufficient head"]
    if log["units"]:
        check(np.array_equal(result, t.pipeline(z, hf.ravel(), a)[0], equal_nan=True), "repeat H19")
    return result, {"reasons": reasons, "execution": log}


def path(z, w, mask, s, targets, start, step):
    """Minimum excavated volume on a short, non-reversing water path."""
    if not mask[start] or not targets:
        return None
    # Track orthogonal and diagonal edge counts separately. A diagonal uses
    # two floating point steps to guarantee at least one step per 10 m.
    queue = [(0.0, 0.0, 0, 0, start, ())]
    seen = set()
    while queue:
        cost, length, straight, diag, i, via = heapq.heappop(queue)
        state = (i, straight, diag)
        if state in seen:
            continue
        seen.add(state)
        if i in targets:
            return via + (i,)
        for j, d in c.near(i, w):
            if (
                j < 0
                or j >= len(z)
                or abs(j % w - i % w) > 1
                or not mask[j]
                or j == start
                or j in via
            ):
                continue
            length2 = length + 10 * d
            if length2 > LIMIT or s[j] < s[i] - 1e-6:
                continue
            u, v = straight + int(d == 1), diag + int(d > 1)
            cap = z[start] - (u + 2 * v) * step
            cut = z[j] - cap
            if not np.isfinite(cut) or cut > DEPTH:
                continue
            if cut <= 0:
                if j not in targets:
                    continue
            elif j in targets:
                continue
            heapq.heappush(queue, (cost + max(0.0, cut) + step * d, length2, u, v, j, via + (i,)))
    return None


def carve(z, w, route, step):
    level = z[route[0]]
    for i, j in zip(route, route[1:], strict=False):
        level -= step * (1 if abs(i - j) in [1, w] else 2)
        if j != route[-1]:
            z[j] = level
    check(np.all(np.diff(z[list(route)]) < 0), "descending")


def corridor(a, info):
    lab = a["flat"]
    axis, dist, _ = a["geom"]
    root = a["outlet"].ravel()
    safe = (
        info["safe"]
        and info["orientation"]["matching"] >= 0.9
        and info["orientation"]["aligned"] >= 0.8
    )
    return (
        (lab == 1)
        & (root == 0)
        & (axis >= 10)
        & (axis <= info["length"] - 10)
        & np.isfinite(dist)
        & safe
    )


def proposals(z, row, a, info, allowed):
    s, dist, local = a["geom"]
    d = row["d"]
    lab = a["flat"]
    exits = a["outlet"].ravel()
    # Only use a receiver whose existing downstream route continues in the
    # polygon for a full station or to the external receiving band.
    supported = np.zeros_like(allowed)
    for i in np.flatnonzero(allowed & (d != np.arange(d.size)) & (local <= 40)):
        j = i
        while d[j] != j and lab[j] == 1:
            j = d[j]
            if exits[j] == 2 or (lab[j] == 1 and s[j] >= s[i] + 40):
                supported[i] = True
                break
            if lab[j] != 1 or s[j] < s[i] - 10:
                break
        if row["hit"][i] and q.reaches(d, i, int(np.flatnonzero(exits == 1)[0]), exits):
            supported[i] = True
    pits = np.flatnonzero(
        allowed & row["closed"] & (d == np.arange(len(d))) & (row["acc"] >= 100) & (local <= 40)
    )
    starts = []
    for i in sorted(pits, key=lambda i: (-int(row["acc"][i]), i)):
        # At ambiguous global grade, require local drop across an observed
        # downstream reach as well as a directed mapped channel.
        candidates = np.flatnonzero(supported & (s >= s[i] + 10) & (s <= s[i] + LIMIT) & (z < z[i]))
        y, x = divmod(i, a["width"])
        candidates = [
            int(j)
            for j in candidates
            if math.hypot(j // a["width"] - y, j % a["width"] - x) <= LIMIT / 10
        ]
        starts.append(
            (int(i), candidates, any(abs(s[i] - p0) <= 40 for _, p0 in info["tributaries"]))
        )
    return starts


def breach(z, w, allowed, s, starts, step):
    out = z.copy()
    free = allowed.copy()
    logs = []
    for i, targets, junction in starts:
        route = path(z, w, free, s, {j for j in targets if free[j]}, i, step)
        logs.append(
            {"start": i, "near_junction": junction, "targets": len(targets), "route": route}
        )
        if route:
            carve(out, w, route, step)
            free[list(route)] = False
    return out, logs


def candidate_br(z, row, a, info, allowed):
    starts = proposals(z, row, a, info, allowed)
    step = float(np.spacing(np.float32(max(1.0, np.nanmax(abs(z[a["flat"] == 1]))))))
    args = (a["width"], allowed, a["geom"][0], starts, step)
    raw, logs = breach(z, *args)
    check(np.array_equal(raw, breach(z, *args)[0], equal_nan=True), "repeat")
    for offset in (-800, 800):
        shifted, other = breach(z + offset, *args)
        check(logs == other and np.nanmax(abs(shifted - offset - raw)) < 1e-8, "datum")
    y = raw.astype("f").astype(float)
    check(
        np.array_equal(raw, y, equal_nan=True) or np.nanmax(abs(raw - y)) <= step / 2, "precision"
    )
    changed = np.any(y[allowed] != z[allowed])
    reason = "no supported short path" if starts else "no eligible interrupted drainage"
    return y, {"reasons": [] if changed else [reason], "step": step, "search": logs}


def assess(b, x, v, ref, new, a, mapped, arm, credit):
    failures = t.guards(
        v,
        x,
        {
            "connected_land_m2": int(
                (~mapped & (a["flat"] == 0) & ref["hit"] & (ref["first"] > 0)).sum()
            )
            * 100
        },
    )
    valid = (a["flat"] == 0) & ~mapped & (ref["first"] > 0)
    if np.any(valid & ref["hit"] & ~new["hit"]):
        failures.append("lost connected land")
    if (valid & (new["first"] == 0)).sum() >= 100 or (
        (a["flat"] == 0) & ~mapped & (new["first"] > 0)
    ).sum() < valid.sum():
        failures.append("lost contributing area")
    for field in (
        "connected_inbound",
        "crossed",
        "d8_connected_cells",
        "extra_parallel",
        "components",
    ):
        for area, items in x.items():
            old = b[area]["pooled"][field]
            now = items["pooled"][field]
            if now > old if field in ("extra_parallel", "components") else now < old:
                failures.append(area + " " + field)
    if arm.endswith("H19"):
        failures.extend(t.benefits(b, x))
    for table in [x, credit]:
        for area, items in table.items():
            prev = b[area]["pooled"]
            cur = items["pooled"]
            old, now = prev["centerline_m"], cur["centerline_m"]
            if old and (not now or now["median"] > old["median"] + 10):
                failures.append("axis " + area)
            if area == "10000":
                if not (
                    cur["crossed"] > prev["crossed"]
                    or (old and now and now["median"] < old["median"])
                ):
                    failures.append("no alignment or station gain")
                if not (
                    cur["d8_connected_cells"] > prev["d8_connected_cells"]
                    or cur["components"] < prev["components"]
                ):
                    failures.append("no continuity gain")
    return sorted(set(failures))


def credited(row, base, a):
    # Exclude new arrivals and switches from threshold credit, using the
    # same topological accumulation with zero source weight on those cells.
    events = q.attribution(base, row, a["flat"])
    valid = ~(events["gained"] | events["switched"])
    acc = r.accumulation(row["d"], valid)
    return m.measure(dict(row, acc=acc), base, a, a["geom"], "credit", io.StringIO())[0]


def scope_mask(a, arm, info):
    if arm.endswith("BR"):
        return corridor(a, info)
    return (a["flat"] == 1) & (arm in ARMS)


def write_dem(folder, tag, y, parent, allowed, a, row):
    check(np.array_equal(y[~allowed], parent[~allowed], equal_nan=True), "exterior")
    check(np.array_equal(np.isfinite(y), np.isfinite(parent)), "NoData")
    for block in (7, 128):
        out = parent.copy()
        span = a["width"] * block
        for i in range(0, len(y), span):
            sl = slice(i, i + span)
            np.copyto(out[sl], y[sl], where=allowed[sl])
        check(np.array_equal(out, y, equal_nan=True), "partition")
    with patch.object(q, "OUT", folder):
        saved = q.surface(tag, y, a, "float32")
    check(
        np.array_equal(saved, y, equal_nan=True)
        and np.array_equal(r.route(saved.reshape(a["labels"].shape))[0], row["d"]),
        "serialized D8",
    )


def mask(folder, name, data, a):
    with patch.object(r, "OUT", folder):
        r.raster(name, data.reshape(a["labels"].shape).astype("uint8"), a["tr"])


def diagnostics(y, row, parent, base, a, water, active, b0):
    lab = a["flat"]
    ids = np.flatnonzero(
        (lab == 0) & ((row["first"] > 0) | (base["first"] > 0) | (b0["first"] > 0))
    )
    mapped = np.zeros(lab.size, bool)
    mapped[ids] = sh.contains_xy(water, *r.xy(ids, a["tr"], a["width"]).T)
    bal, codes = t.balance(y, row, parent, base, a, mapped, active, None)
    recovered = (
        (lab == 0) & (b0["first"] > 0) & (base["first"] == 0) & (row["first"] == b0["first"])
    )
    restored = (
        (lab == 0)
        & (base["first"] > 0)
        & (row["first"] == base["first"])
        & row["hit"]
        & ~base["hit"]
    )
    for k, (_, unit) in a["features"].items():
        bal[unit.name]["recovered_B0"] = int((recovered & (b0["first"] == k)).sum())
        bal[unit.name]["newly_connected_existing"] = int((restored & (base["first"] == k)).sum())
    bal["pooled"]["recovered_B0"] = int(recovered.sum())
    bal["pooled"]["newly_connected_existing"] = int(restored.sum())
    return bal, codes, mapped


def score(y, row, arm, tag, folder, a, z, refs, water, eligible, stream, samples, active):
    parent = PARENT[arm]
    raw = {}
    for label, key in [("parent", parent), ("B0", "B0")]:
        if label == "B0" and key == parent:
            raw[label] = raw["parent"]
            continue
        ref = refs[key]
        values, masks = m.measure(
            row, ref, a, a["geom"], tag, stream if label == "parent" else io.StringIO()
        )
        bal, codes, mapped = diagnostics(y, row, z[key], ref, a, water, active, refs["B0"])
        raw[label] = {"metrics": values, "balance": bal}
        if label == "parent":
            for area, sel in masks.items():
                dist = a["geom"][1][sel.ravel()]
                samples[tag + "_" + str(area)] = dist[np.isfinite(dist)]
            land = mapped
            for name, v in codes.items():
                mask(folder, tag + "_" + name, v, a)
        else:
            for name, v in codes.items():
                mask(folder, tag + "_B0_" + name, v, a)
    mask(folder, tag + "_modified", np.isfinite(y) & (y != z[parent]), a)
    mask(folder, tag + "_conditioned", active, a)
    write_dem(folder, tag, y, z[parent], eligible, a, row)
    return raw, land


def evaluate(name, folder, a, z, water, info, cinfo):
    old = t.OUT / name
    previous = read(old / "metrics.json")["all"]
    refs = {}
    samples = {}
    results = {}
    plots = {}
    streams = folder / "channels.geojsonl"
    vector = {}
    with streams.open("x") as stream:
        for arm in list(PARENT):
            tic = time.perf_counter()
            parent = PARENT[arm]
            y = z[parent]
            diag = {"reasons": []}
            evidence = cinfo if parent == "C10" else info
            allowed = scope_mask(a, arm, evidence)
            mask(folder, arm + "_authorized", allowed, a)
            if arm in ARMS:
                if arm.endswith("H19"):
                    y, diag = candidate19(name, parent, y, a, water, evidence)
                else:
                    y, diag = candidate_br(y, refs[parent], a, evidence, allowed)
            same = np.array_equal(y, z[parent], equal_nan=True)
            if arm == parent:
                refs[arm] = t.info_for(arm, y, a)
            row = refs[parent] if same else t.info_for(arm, y, a)
            active = (a["flat"] == 1) & (not same)
            rawtag = arm + "_raw"
            if same and arm != parent:
                raw = results[parent][PHASES[0]]
                write_dem(folder, rawtag, y, z[parent], allowed, a, row)
                for key in ("modified", "conditioned", "gained", "switched", "closed_land"):
                    mask(folder, rawtag + "_" + key, np.zeros(len(y), bool), a)
                land = None
                vector_source = parent + "_raw"
            else:
                raw, land = score(
                    y, row, arm, rawtag, folder, a, z, refs, water, allowed, stream, samples, active
                )
                vector[rawtag] = raw["parent"]["metrics"]
                vector_source = rawtag
                if arm == parent:
                    check(raw["B0"]["metrics"] == previous[arm], arm + " replay")
            if arm == "B-H19" and not same:
                check(
                    raw["parent"]["metrics"] == read(old / "candidate.json")["scores"], "raw B-H19"
                )
            reasons = diag["reasons"].copy()
            if not same:
                b = results[parent][PHASES[0]]["parent"]["metrics"]
                trial = raw["parent"]
                credit = credited(row, refs[parent], a)
                diag["excluding_new_contributors"] = credit
                reasons += assess(
                    b,
                    trial["metrics"],
                    trial["balance"]["pooled"],
                    refs[parent],
                    row,
                    a,
                    land,
                    arm,
                    credit,
                )
                if t.boundary(y.reshape(a["labels"].shape), (a["zone"] > 0) | (a["outlet"] > 0)):
                    reasons.append("boundary")
                if arm.endswith("BR"):
                    for item in diag["search"]:
                        if item["route"]:
                            route = item["route"]
                            # Check actual D8 after the cut.
                            actual = m.trace(row["d"], route[0])
                            item["actual"] = actual
                            if route[-1] not in actual:
                                reasons.append("D8 missed supported connection")
            elif arm in ARMS and not reasons:
                reasons.append("no edit")
            if arm == "B-H19":
                check(
                    reasons and np.array_equal(load(name, "H10").ravel(), z[parent]),
                    "B-H19 fallback",
                )
            accepted = not reasons and arm in ARMS
            safe = y if accepted else z[parent]
            safe_row = row if accepted else refs[parent]
            safe_stats = raw if accepted or arm == parent else results[parent][PHASES[0]]
            for label in ("parent", "B0"):
                if arm != parent and safe_stats is not raw:
                    check(safe_stats[label]["balance"]["pooled"]["conditioned"] == 0, "fallback")
            write_dem(folder, arm + "_safe", safe, z[parent], allowed, a, safe_row)
            safe_source = vector_source if accepted else parent + "_raw"
            for key in ("modified", "conditioned", "gained", "switched", "closed_land"):
                with rasterio.open(folder / (safe_source + "_" + key + ".tif")) as ds:
                    mask(folder, arm + "_safe_" + key, ds.read(1), a)
            plots[arm] = (y, row, safe, safe_row)
            results[arm] = {
                PHASES[0]: raw,
                PHASES[1]: safe_stats,
                "accepted": accepted,
                "failures": sorted(set(reasons)),
                "unit": str(info["way"]),
                "pools": "abstain, no documented outlet",
                "diagnosis": diag,
                "vector_sources": [vector_source, safe_source],
                "runtime_s": time.perf_counter() - tic,
                "peak_bytes": r.peak_memory(),
            }
            print(
                name,
                arm,
                results[arm]["failures"],
                raw["parent"]["balance"]["pooled"]["modified"],
                flush=True,
            )
    with patch.object(m, "OUT", folder), patch.object(m, "MODES", list(vector)):
        m.vectorize(streams, vector)
    np.savez_compressed(folder / "axis.npz", **samples)
    save(folder, "results", results)
    return plots, results


def pooled(results):
    totals = {}
    for arm in PARENT:
        totals[arm] = {}
        for i, phase in enumerate(PHASES):
            totals[arm][phase] = {}
            for label in ("parent", "B0"):
                bal = Counter()
                scores = {}
                for site in results.values():
                    v = site[arm][phase][label]["balance"]["pooled"]
                    for k, n in v.items():
                        if isinstance(n, int):
                            bal[k] += n
                        if k.endswith("_classes"):
                            bal.update({k + "_" + key: count for key, count in n.items()})
                        if k in ("modified", "terrestrial_modified"):
                            bal[k + "_m2"] += n["area_m2"]
                            bal[k + "_max_m"] = max(bal[k + "_max_m"], n["max_m"])
                            bal[k + "_sum"] = bal[k + "_sum"] + n["area_m2"] * n["mean_m"]
                for key in ("modified", "terrestrial_modified"):
                    bal[key + "_mean_m"] = bal.pop(key + "_sum") / max(1, bal[key + "_m2"])
                for area in map(str, r.AREAS):
                    vals = Counter()
                    distances = []
                    for name, site in results.items():
                        entry = site[arm]
                        table = entry[phase][label]["metrics"][area]["pooled"]
                        vals.update(
                            {
                                k: v
                                for k, v in table.items()
                                if isinstance(v, (int, float))
                                and k not in ("inside_fraction", "max_water_accum_m2")
                            }
                        )
                        with np.load(OUT / name / "axis.npz") as data:
                            distances.append(data[entry["vector_sources"][i] + "_" + area])
                    scores[area] = dict(
                        vals,
                        inside_fraction=vals["inside_m"] / vals["length_m"],
                        centerline_m=r.distance_stats(np.concatenate(distances)),
                    )
                totals[arm][phase][label] = {"balance": dict(bal), "metrics": scores}
    return totals


def decide(results, totals, reproducible):
    ranking = []
    for arm in ARMS:
        n = sum(v[arm]["accepted"] for v in results.values())
        table = totals[arm][PHASES[1]]["B0"]
        parent = totals[arm][PHASES[1]]["parent"]["balance"]
        coverage = parent["conditioned"] / parent["water_cells"]
        if not n or coverage < 0.01 or (arm.startswith("C") and not reproducible):
            continue
        safe = True
        for area, v in table["metrics"].items():
            ref = totals["B0"][PHASES[1]]["B0"]["metrics"][area]
            safe &= (
                v["crossed"] >= ref["crossed"]
                and v["components"] <= ref["components"]
                and v["d8_connected_cells"] >= ref["d8_connected_cells"]
                and not v["lost_connected_inbound"]
            )
        ranking.append((n, coverage, -parent["modified_m2"], arm, safe))
    if not ranking:
        return "NO_ADVANTAGE_OVER_INTERPOLATION", None, "SUSPEND_DETERMINISTIC_HYDRO_CONDITIONING"
    n, coverage, _, arm, safe = max(ranking)
    status = (
        "PASS_DEVELOPMENT_STRATEGY"
        if n >= 2 and coverage >= 0.25 and safe
        else "PARTIAL_DEVELOPMENT_UTILITY"
    )
    return status, arm, "ONE_BOUNDED_INDEPENDENT_GEOGRAPHIC_CONFIRMATION"


def visuals(folder, a, plots, results, info):
    shape = a["labels"].shape
    w = shape[1]
    arms = list(PARENT)
    width = 7 * 360 + 20

    def page(title, subtitle, height):
        im = Image.new("RGB", (width, height), "#f5f7f8")
        pen = ImageDraw.Draw(im)
        pen.text(
            (18, 10), folder.name.upper() + "    /    " + title, font=t.font(29), fill="#15364a"
        )
        pen.text((18, 53), subtitle, font=t.font(19), fill="#405e70")
        return im, pen

    def title(arm, idx):
        if arm not in ARMS:
            return arm + "   /   referência"
        if results[arm]["accepted"]:
            return arm + "   /   aceito"
        if idx:
            return arm + "   /   retorno a " + PARENT[arm]
        if results[arm][PHASES[0]]["parent"]["balance"]["pooled"]["modified"]["area_m2"]:
            return arm + "   /   rejeitado"
        return arm + "   /   abstenção"

    yy, xx = np.where(a["labels"] == 1)
    mid = (int(yy.max() + yy.min()) // 2, int(xx.max() + xx.min()) // 2)
    n = int(max(np.ptp(yy), np.ptp(xx))) // 2 + 15
    line = a["features"][1][1].line

    def at(s):
        return rasterio.transform.rowcol(a["tr"], *line.interpolate(s).coords[0])

    focus = at(
        min(info["tributaries"], key=lambda v: abs(v[1] - line.length / 2))[1]
        if info["tributaries"]
        else line.length / 2
    )
    modified = np.logical_or.reduce([plots[key][0] != plots[PARENT[key]][0] for key in ARMS])
    ids = np.flatnonzero(modified)
    if not len(ids):
        ids = np.flatnonzero((a["flat"] == 1) & plots["B0"][1]["closed"])
    centre = divmod(int(ids[len(ids) // 2]), w) if len(ids) else at(line.length * 0.5)
    whole = ("Trecho completo", mid, n)
    barrier = ("Correção ou interrupção local", centre, 24)
    inlet = ("Encontro de canais", focus, 38)

    def grid(file, caption, views, kind, phases, area=10000):
        labels = (
            "Água azul-clara   /   D8 azul-escuro   /   terminal fechado "
            "vermelho   /   norte acima   /   © OpenStreetMap contributors"
        )
        if kind == "delta":
            labels = (
                "Corte azul, elevação vermelha   /   mesma escala em todas as "
                "colunas da linha   /   braços relativos à superfície de origem, "
                "C10 e SR10 relativos a B0"
            )
        if kind == "hill":
            labels = (
                "Relevo NW 45°   /   mesma escala por linha   /   canais D8 ≥ 1 "
                "ha   /   norte acima"
            )
        im, pen = page(caption, labels, 88 + 410 * len(phases) * len(views))
        for ir, (label, (cy, cx), half) in enumerate(views):
            y0, x0 = int(cy) - half, int(cx) - half
            sl = np.s_[
                max(0, y0) : min(shape[0], y0 + 2 * half), max(0, x0) : min(shape[1], x0 + 2 * half)
            ]
            scale = 344 / (2 * half)
            stack = np.stack([plots[k][i].reshape(shape)[sl] for k in arms for i in (0, 2)])
            lo, hi = np.nanmin(stack), np.nanmax(stack)
            bases = {k: plots[PARENT[k] if k in ARMS else "B0"][0].reshape(shape)[sl] for k in arms}
            cap = max(
                0.001,
                max(
                    float(np.nanmax(abs(plots[k][i].reshape(shape)[sl] - bases[k])))
                    for k in arms
                    for i in (0, 2)
                ),
            )
            for ix, idx in enumerate(phases):
                top = 90 + 410 * (ir * len(phases) + ix)
                text = ("BRUTO    /    " if not idx else "SEGURO    /    ") + label
                if kind == "delta":
                    text += f"    ±{cap:.3f} m"
                if kind == "hill":
                    text += f"    {lo:.2f} a {hi:.2f} m"
                pen.text((18, top), text, font=t.font(18), fill="#24495c")
                for j, k in enumerate(arms):
                    u = plots[k][idx].reshape(shape)[sl]
                    row = plots[k][idx + 1]
                    if kind == "hill":
                        dy, dx = np.gradient(u, 10.0)
                        light = np.clip(
                            (0.7071 + 0.5 * (dx + dy)) / np.sqrt(1 + dx**2 + dy**2), 0, 1
                        )
                        val = np.clip((u - lo) / max(0.001, hi - lo), 0, 1)[..., None]
                        rgb = ((1 - val) * [144, 199, 188] + val * [244, 194, 132]) * (
                            0.48 + 0.74 * light[..., None]
                        )
                    elif kind == "delta":
                        diff = u - bases[k]
                        val = np.clip(abs(diff) / cap, 0, 1)[..., None]
                        rgb = (1 - val) * 246 + val * np.where(
                            (diff < 0)[..., None], [11, 70, 170], [196, 42, 23]
                        )
                    else:
                        rgb = np.where(
                            (a["labels"][sl] > 0)[..., None], [149, 213, 230], [233, 231, 222]
                        )
                    panel = Image.new("RGB", (half * 2, half * 2), "#dbdee0")
                    panel.paste(
                        Image.fromarray(np.nan_to_num(rgb).clip(0, 255).astype("uint8")),
                        (sl[1].start - x0, sl[0].start - y0),
                    )
                    panel = panel.resize((344, 344), Image.Resampling.NEAREST)
                    draw = ImageDraw.Draw(panel)
                    if kind != "delta":
                        for sy, sx in zip(
                            *np.where(row["acc"].reshape(shape)[sl] >= area // 100), strict=True
                        ):
                            i = (sy + sl[0].start) * w + sx + sl[1].start
                            pt = []
                            for v in (i, row["d"][i]):
                                y, x = divmod(int(v), w)
                                pt.append(((x - x0 + 0.5) * scale, (y - y0 + 0.5) * scale))
                            if i != row["d"][i]:
                                draw.line(pt, fill="#0d2351", width=2 if half > 60 else 3)
                            elif row["closed"][i]:
                                x, y = pt[0]
                                draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#b83e28")
                        if kind == "detail":
                            base = plots[PARENT[k]][1]
                            closed = (row["closed"] & ~base["closed"] & (a["flat"] == 0)).reshape(
                                shape
                            )[sl]
                            for y, x in zip(*np.where(closed), strict=True):
                                px = (x + sl[1].start - x0 + 0.5) * scale
                                py = (y + sl[0].start - y0 + 0.5) * scale
                                draw.ellipse(
                                    (px - 6, py - 6, px + 6, py + 6), outline="#d73620", width=2
                                )
                    length = 100 if half < 60 else 500
                    draw.rectangle((4, 311, 22 + length * scale / 10, 341), fill="white")
                    draw.text((8, 312), f"{length} m", font=t.font(13), fill="black")
                    draw.line((9, 336, 9 + length * scale / 10, 336), fill="black", width=2)
                    tag = title(k, idx)
                    pen.text(
                        (18 + j * 360, top + 27),
                        tag,
                        font=t.font(18),
                        fill="#9c341b" if "rejeitado" in tag else "#05665e",
                    )
                    im.paste(panel, (18 + j * 360, top + 52))
        im.save(folder / (file + ".png"))

    for area in r.AREAS:
        grid(
            "comparison_" + str(area),
            f"D8 ≥ {area // 10000} ha",
            [whole, inlet],
            "water",
            [0, 2],
            area,
        )
    for idx, tag in [(0, "raw_candidates"), (2, "safe_outputs")]:
        grid("montage_" + tag, "Superfícies e drenagem", [whole, barrier], "hill", [idx])
    grid(
        "barrier_details",
        "Barreiras e entradas   /   D8 ≥ 1 ha   /   círculos indicam novos fechamentos",
        [barrier, inlet],
        "detail",
        [0, 2],
    )
    grid(
        "difference", "Intervenções e diferenças de interpolação", [whole, barrier], "delta", [0, 2]
    )
    im, pen = page(
        "Perfis em metros",
        (
            "Origem em cinza   /   bruto em vermelho   /   seguro em pontos "
            "pretos   /   referências C10 e SR10 comparadas ao B0"
        ),
        910,
    )
    profiles = {}
    for ir in (0, 1):
        if not ir:
            axis = np.arange(0, line.length, 10)
            coords = sh.get_coordinates(sh.line_interpolate_point(line, axis))
        else:
            axis = np.arange(-160, 161, 10)
            pos = line.length / 2
            vec = np.array(line.interpolate(pos + 10).coords[0]) - np.array(
                line.interpolate(pos - 10).coords[0]
            )
            coords = np.array(line.interpolate(pos).coords[0]) + axis[:, None] * np.array(
                [-vec[1], vec[0]]
            ) / np.linalg.norm(vec)
        y, x = rasterio.transform.rowcol(a["tr"], *coords.T)
        ids = y * w + x
        vals = np.stack(
            [
                np.stack(
                    [
                        plots[PARENT[k] if k in ARMS else "B0"][0][ids],
                        plots[k][0][ids],
                        plots[k][2][ids],
                    ]
                )
                for k in arms
            ]
        )
        profiles[str(ir)] = {"distance_m": axis.tolist(), "values": vals.tolist(), "arms": arms}
        lo, hi = vals.min() - 0.05, vals.max() + 0.05
        top = 160 + 395 * ir
        pen.text(
            (18, top - 70),
            "Transversal central" if ir else "Longitudinal",
            font=t.font(20),
            fill="#15364a",
        )
        for j, k in enumerate(arms):
            left = 76 + 360 * j
            pen.text((left, top - 35), title(k, 0), font=t.font(17), fill="#116a69")
            for value in np.linspace(lo, hi, 5):
                yy = top + 264 * (hi - value) / (hi - lo)
                pen.text((left - 68, yy - 9), f"{value:.2f}", font=t.font(14), fill="#15364a")
                pen.line((left, yy, left + 278, yy), fill="#b7ced9")
            for n0, color in enumerate(["#94a4af", "#c04a21", "#172330"]):
                pts = list(
                    zip(
                        left + 278 * (axis - axis.min()) / np.ptp(axis),
                        top + 264 * (hi - vals[j, n0]) / (hi - lo),
                        strict=True,
                    )
                )
                if n0 < 2:
                    pen.line(pts, fill=color, width=5 - 2 * n0)
                else:
                    for px, py in pts:
                        pen.ellipse((px - 1, py - 1, px + 1, py + 1), fill=color)
            for offset, d in [(0, axis.min()), (215, axis.max())]:
                pen.text((left + offset, top + 278), f"{d:.0f} m", font=t.font(15), fill="#15364a")
    im.save(folder / "profiles.png")
    save(folder, "profiles", profiles)


def overview(results):
    im = Image.new("RGB", (2540, 1660), "#f4f7f8")
    draw = ImageDraw.Draw(im)
    draw.text(
        (18, 12),
        "Fathom   /   Comparação de estratégias   •   D8 ≥ 1 ha",
        font=t.font(33),
        fill="#15364a",
    )
    draw.text(
        (18, 62),
        (
            "Candidatos brutos   /   decisão abaixo de cada mapa   /   "
            "extensões iguais por linha   /   © OpenStreetMap contributors"
        ),
        font=t.font(20),
        fill="#375671",
    )
    for j, arm in enumerate(PARENT):
        draw.text((25 + j * 360, 107), arm, font=t.font(24), fill="#075650")
    for i, (name, site) in enumerate(results.items()):
        pic = Image.open(OUT / name / "comparison_10000.png")
        for j, arm in enumerate(PARENT):
            left = 18 + 360 * j
            top = 152 + 373 * i
            im.paste(pic.crop((left, 142, left + 344, 486)), (left, top))
            result = site[arm]
            label = (
                "referência"
                if arm not in ARMS
                else "aceito"
                if result["accepted"]
                else "rejeitado"
                if result[PHASES[0]]["parent"]["balance"]["pooled"]["modified"]["area_m2"]
                else "abstenção"
            )
            draw.text(
                (left, top + 345),
                name.upper() + "    /    " + label,
                font=t.font(17),
                fill="#913e28" if label == "rejeitado" else "#174456",
            )
    im.save(OUT / "strategy_comparison_overview.png")


def configuration():
    return {
        "head": HEAD,
        "previous": PREV,
        "i19": t.PREV,
        "policy": POLICY,
        "script": sha(__file__),
        "test": sha(TEST),
        "inputs": sha(OUT / "inputs.json"),
    }


def freeze():
    auth()
    OUT.mkdir()
    records = {}
    for name in t.SITES:
        z, a, water, info = setup(name)
        evidence = cubic_direction(name)
        proof = {
            key: {
                "direction": v["direction"],
                "drop": v["drop"],
                "profile": v["orientation"]["profile"],
                "safe": v["safe"],
            }
            for key, v in [("B0", info), ("C10", evidence)]
        }
        records[name] = {
            "lineage": lineage(name),
            "evidence": proof,
            "grid": read(t.OUT / name / "summary.json")["grid"],
            "river": info["way"],
        }
        mask(OUT, name + "_corridor", corridor(a, info), a)
        records[name]["corridor_hash"] = sha(OUT / (name + "_corridor.tif"))
    save(
        OUT,
        "inputs",
        {
            "sites": records,
            "source": read(t.OUT / "pilots.json")["inputs"],
            "i20_manifest": PREV,
            "provenance": (
                "S01 QGIS B-spline. Test GDAL cubic_spline, F30 valid mask then "
                "/100 and round once. Historical C10 and SR10 are already "
                "metric, no rescaling. EPSG 32722, 10 m. Absolute vertical datum "
                "not authenticated. OSM contributors ODbL in I20."
            ),
        },
    )
    save(OUT, "configuration", configuration())
    save(OUT, "freeze", {"sha256": sha(OUT / "configuration.json")})
    print("FROZEN", sha(OUT / "configuration.json"), flush=True)


def sealed():
    auth()
    check(
        configuration() == read(OUT / "configuration.json")
        and sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"],
        "freeze",
    )
    for name, item in read(OUT / "inputs.json")["sites"].items():
        check(sha(OUT / (name + "_corridor.tif")) == item["corridor_hash"], "corridor")


def site_run(name):
    start = time.perf_counter()
    folder = OUT / name
    folder.mkdir()
    z, a, water, info = setup(name)
    cubic = cubic_direction(name)
    with rasterio.open(OUT / (name + "_corridor.tif")) as ds:
        check(
            np.array_equal(ds.read(1).ravel(), corridor(a, info))
            and np.array_equal(corridor(a, info), corridor(a, cubic)),
            "scope drift",
        )
    with (
        patch.object(p, "sources", return_value={}),
        patch.object(p, "water_polygons", return_value=water),
    ):
        plots, results = evaluate(name, folder, a, z, water, info, cubic)
    visuals(folder, a, plots, results, info)
    save(folder, "runtime", {"seconds": time.perf_counter() - start, "peak_bytes": r.peak_memory()})
    return results


def run():
    sealed()
    start = time.perf_counter()
    results = {name: site_run(name) for name in t.SITES}
    totals = pooled(results)
    save(OUT, "pooled", totals)
    overview(results)
    status, selected, nxt = decide(results, totals, False)
    decision = {
        "STATUS": status,
        "selected": selected,
        "NEXT_STAGE": nxt,
        "head": HEAD,
        "previous": PREV,
        "independent": False,
        "C10_recipe_authenticated": False,
        "accepted": {arm: [k for k, v in results.items() if v[arm]["accepted"]] for arm in ARMS},
        "seconds": time.perf_counter() - start,
        "peak_bytes": r.peak_memory(),
    }
    save(
        OUT,
        "result_manifest",
        {
            "decision": decision,
            "files": {
                file.relative_to(OUT).as_posix(): sha(file)
                for file in OUT.rglob("*")
                if file.is_file()
            },
        },
    )
    save(OUT, "decision", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(read(OUT / "decision.json"))


def verify():
    sealed()
    digest = sha(OUT / "result_manifest.json")
    c.verify_files(OUT, digest)
    results = {name: read(OUT / name / "results.json") for name in t.SITES}
    check(pooled(results) == read(OUT / "pooled.json"), "totals")
    for name, items in results.items():
        for arm, key in PARENT.items():
            parent = load(name, key)
            with rasterio.open(OUT / name / (arm + "_authorized.tif")) as ds:
                outside = ds.read(1) == 0
            for suffix in ["raw", "safe"]:
                with rasterio.open(OUT / name / (arm + "_" + suffix + ".tif")) as ds:
                    values = ds.read(1)
                    check(
                        ds.dtypes == ("float32",) and ds.compression.value.lower() == "deflate",
                        "format",
                    )
                check(np.array_equal(values[outside], parent[outside], equal_nan=True), "exterior")
                if suffix == "safe" and not items[arm]["accepted"]:
                    check(np.array_equal(values, parent, equal_nan=True), "fallback")
    print("I20B VERIFIED", digest)


if __name__ == "__main__":
    {"--freeze": freeze, "--run": run, "--verify": verify}[sys.argv[1]]()
