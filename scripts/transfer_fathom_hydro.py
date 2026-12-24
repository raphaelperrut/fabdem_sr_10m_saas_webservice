"""I20. Replay frozen policies with local inputs and independent pilot contexts."""

import io
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from unittest.mock import patch

import numpy as np
import rasterio
import rasterio.warp as warp
import shapely as sh
from PIL import Image, ImageDraw, ImageFont

import consolidate_fathom_hydro as c
from fathom_values import FathomValues, convert_fathom_raw_to_meters

r, m, f, q, p = c.r, c.m, c.f, c.q, c.r.p
OUT = r.e.BASE / "S02-I20-GEOGRAPHIC-AND-VISUAL-TRANSFER"
HEAD = "1366835a5df28b482ff53aaf9507bafda4785fb8"
PREV = "4d1d136209c8a5c4cb4052ecc1b4cc813e56241fbc42cc91d799b246fbf54889"
SITES = {
    "oeste": (-27.15, -49.92),
    "sul": (-27.416, -49.604),
    "vale": (-27.024, -49.383),
    "planicie": (-26.908, -48.928),
}


def acquire():
    OUT.mkdir(exist_ok=True)
    for name, (y, x) in SITES.items():
        folder = OUT / name
        folder.mkdir(exist_ok=True)
        bbox = f"{y - 0.03:.4f},{x - 0.04:.4f},{y + 0.03:.4f},{x + 0.04:.4f}"
        query = (
            f"[out:json][timeout:45][bbox:{bbox}];"
            "(wr[natural=water];wr[landuse=reservoir];nwr[waterway];"
            'nwr[man_made~"^(dam|weir|spillway)$"];nwr[natural=waterfall];);out geom;'
        )
        with patch.object(p, "OUT", folder):
            p.acquire("OSM", "https://overpass-api.de/api/interpreter", {"data": query})


read, sha, check = r.read, r.sha, r.check
TEST = r.e.ROOT / "tests/unit/test_fathom_transfer.py"


def sources(name):
    folder = OUT / name
    receipt = read(folder / "OSM-1.receipt")
    file = folder / "OSM-1.response"
    check(receipt["status"] == 200 and sha(file) == receipt["sha256"], "receipt")
    data = read(file)
    check("remark" not in data and "ODbL" in data["osm3s"]["copyright"], "snapshot")
    return {(i["type"], i["id"]): i for i in data["elements"]}


def network(box):
    left, bottom, right, top = warp.transform_bounds(32722, 3857, *box)
    file = r.e.BASE / "drn_fathom_30m_t100.gpkg"
    with sqlite3.connect(file.as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
        rows = conn.execute(
            (
                "SELECT fid,geom FROM drn_fathom_30m_t100 JOIN "
                "rtree_drn_fathom_30m_t100_geom ON fid=id WHERE minx<? AND maxx>? "
                "AND miny<? AND maxy>?"
            ),
            (right, left, top, bottom),
        ).fetchall()
    net = {}
    for i, v in rows:
        off = 8 + [0, 32, 48, 48, 64][(v[3] >> 1) & 7]
        if len(v) < off + 41:
            continue
        geom = sh.from_wkb(v[off:], on_invalid="ignore")
        if geom is not None and geom.is_valid and geom.length > 0:
            net[i] = sh.transform(geom, p.FALLBACK.transform, interleaved=False)
    return net


def graph(y, a):
    row = q.graph(y, a)
    row["acc"] = r.accumulation(row["d"], np.isfinite(y))
    return row


def blocked(a, b, stand, base, old):
    lab = a["flat"]
    lost = q.attribution(base, old, lab)["lost"]
    bank = r.terminal(base["d"], (lab[base["d"]] > 0) | (lab > 0))
    return [
        {
            "bank": int(i),
            "water": int(base["d"][i]),
            "code": int(lab[base["d"][i]]),
            "cells": n,
            "cause": q.classify(None, a, base, stand, i),
        }
        for i, n in Counter(bank[lost]).items()
    ]


def eligible(a, rows, b, r4, groups):
    accepted = []
    for k, root in a["roots"].items():
        if not all(q.reaches(v["d"], root, root, a["outlet"].ravel()) for v in rows.values()):
            continue
        receiver = r4[rows["R4"]["d"][root]]
        unresolved = [g for g in groups if g["code"] == k and rows["R4"]["first"][g["bank"]] == 0]
        if unresolved and b[max(unresolved, key=lambda item: item["cells"])["bank"]] <= receiver:
            continue
        accepted.append(k)
    return sorted(accepted)


def pipeline(b, hf, a, history=False):
    lab = a["flat"]
    base = graph(b, a)
    a["roots"] = m.eligible(a, graph(hf, a))
    quantum = {k: float(np.spacing(np.float32(abs(b[i])))) for k, i in a["roots"].items()}
    donors = [{"id": i, "contact": int(base["d"][i])} for i in m.donors(a, base, a["geom"])]
    args = (b, hf, lab, a["width"], a["geom"], a["roots"], donors, quantum)
    stand = m.candidates(*args)["standalone"]
    old = graph(stand, a)
    groups = blocked(a, b, stand, base, old)

    def lookup(path):
        if path.name == "bottlenecks.json":
            return groups
        check(path.name == "diagnosis.json", "uncached inputs")
        return {"donors": donors}

    with (
        patch.dict(q.CONFIG, quantum={str(k): v for k, v in quantum.items()}),
        patch.object(q, "read", lookup),
    ):
        corrected, logs = q.repair(b, stand, a, base, old)
        r4 = corrected.astype("f").astype(float)
        rows = {"B0": base, "R3": old, "R4": graph(r4, a)}
        units = eligible(a, rows, b, r4, groups)
        z = {"B0": b, "R3": stand, "R4": r4}
        with patch.dict(f.CONFIG, condition=units):
            y = f.build(a, z, rows)[0].astype("f").astype(float)
            for offset in (-800, 800):
                shifted = m.candidates(*args, offset)["standalone"]
                check(np.nanmax(abs(shifted - offset - stand)) < 1e-8, "R3 shift")
                check(
                    np.nanmax(abs(q.replay(b, stand, a, old, logs, offset) - offset - corrected))
                    < 1e-8,
                    "R4 shift",
                )
                check(
                    np.nanmax(abs(f.build(a, z, rows, offset)[0] - offset - f.build(a, z, rows)[0]))
                    < 1e-8,
                    "R5 shift",
                )
    h = graph(y, a)
    pits = np.flatnonzero(
        a["bank"] & h["closed"] & ~base["closed"] & np.isin(lab[base["d"]], units)
    ).tolist()
    with patch.object(c, "PITS", pits), patch.object(c, "UNITS", units):
        edits = c.plan(a, y, base, h)
        for shift in (-800, 800):
            moved = c.plan(a, y + shift, base, h)
            check(
                moved.keys() == edits.keys()
                and all(abs(moved[i] - shift - v) < 1e-8 for i, v in edits.items()),
                "A shift",
            )
        result = c.apply_edits(y, edits, len(y)).astype("f").astype(float)
    if history:
        for key, surface, folder in [
            ("standalone", stand, m.OUT),
            ("R4_float32", r4, q.OUT),
            ("R5", y, f.OUT),
            ("I19", result, c.OUT),
        ]:
            with patch.object(m, "OUT", folder):
                expected = q.load(key, a).ravel()
                check(np.array_equal(surface, expected, equal_nan=True), key + " replay")
            print(key, "exact", flush=True)
        with patch.object(m, "OUT", c.OUT):
            check(np.array_equal(graph(result, a)["d"], q.cached("I19", a)["d"]), "D8 replay")
    return (
        result,
        {
            "roots": list(a["roots"]),
            "units": units,
            "donors": len(donors),
            "blocked": len(groups),
            "repairs": len([v for v in logs if v["result"] == "accepted"]),
            "pits": pits,
            "edits": list(edits),
        },
        h,
    )


def historical():
    s, a = q.data()
    return pipeline(s["B0"].ravel(), s["HF"].ravel(), a, True)[1]


WAYS = {"oeste": 1207901475, "sul": 1213476491, "vale": 238628771, "planicie": 581723234}
FILES = {
    "F30": r.e.DEM,
    "C10": r.e.BASE / "insumos/mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif",
    "SR10": r.e.BASE / "insumos/mosaico_fathom_sr_10m_3857.tif",
    "B0": r.e.OUT / "B0.tif",
    "alternative": r.e.BASE / "fathomdem_sr10m_sc.tif",
    "network": r.e.BASE / "drn_fathom_30m_t100.gpkg",
}
PINS = {
    "F30": "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b",
    "C10": "026ae783b447ec0800e6c55ef09c9256746ba12f7bbe70226a49ef2c50228b2b",
    "SR10": "36a758137c5af7d07af8732878e88c0280941196c2871e6d25bab9eb32ba09bf",
    "B0": "cbd2110de9f0883853f68b46df976d6131d57e0092b77fae579bc97a4eb457ca",
}
POLICY = {
    "sampling": (
        "One complete in-box OSM way per site, or entire reach between "
        "tributary nodes in Vale. All closed lake/reservoir ways. No Rio do "
        "Sul. No reassignment after results."
    ),
    "inference": (
        "R1 0.8 alignment, 0.9 matching, >0.1 m contextual drop, <=0.1 m "
        "local rise, 60 m hazard exclusion. Outlet inferred only if "
        "B0/HF/R3/R4 reach receiving band. Abstain on unresolved largest "
        "loss without head. No land edits."
    ),
    "safety": (
        "B0 fallback on no exit, ambiguous support, disconnected mask, "
        "missing upstream context, new closed land/sink, contradicted "
        "captures or switches, lost certified tributary, physical barrier or "
        "reduced mapped land to internal outlet. No tuning."
    ),
    "success": (
        "At every threshold no fewer stations or connected cells, no more "
        "components, no worse median by more than one grid cell. At 1 ha "
        "improve median or stations and connected count, no more extras than "
        "B0. Require four successes and at least half the water conditioned "
        "for pass. Partial if any site benefits. Reject if none."
    ),
    "areas_m2": list(r.AREAS),
    "vertical": (
        "F30 raw /100 once by fathom_values. C10 and SR10 already metre "
        "scale per historical lineage and checked against B0. Common "
        "absolute vertical reference undocumented. Alternative excluded, "
        "unverified raw-like units."
    ),
    "license": (
        "OSM contributors ODbL https://www.openstreetmap.org/copyright "
        "EPSG:4326. Local Fathom derivatives, no redistribution licence "
        "inferred. No independent validation."
    ),
}


def save(folder, key, obj):
    with patch.object(m, "OUT", folder):
        m.save(key + ".json", obj)


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("rev-parse", "HEAD^") == c.HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "lineage",
    )
    with patch.object(f, "HEAD", HEAD):
        f.verify()
    c.verify_files(c.g.OUT, c.PREV)
    c.verify_files(c.OUT, PREV)
    check(
        read(c.OUT / "configuration.json") == c.configuration()
        and read(c.OUT / "decision.json")["selected"] == "A",
        "I19",
    )
    check(sha(c.OUT / "configuration.json") == read(c.OUT / "freeze.json")["sha256"], "I19 seal")
    for k, h in PINS.items():
        if k in ("B0", "F30") or FILES[k].exists():
            check(sha(FILES[k]) == h, k)


def geometry(name):
    src = sources(name)
    k = WAYS[name]
    way = src["way", k]
    line = p.line(way)
    if name == "vale":
        left, right = [way["nodes"].index(i) for i in [3714362389, 4460868405]]
        line = sh.LineString(line.coords[left : right + 1])
    y, x = SITES[name]
    check(
        sh.box(*p.TR.transform_bounds(x - 0.04, y - 0.03, x + 0.04, y + 0.03)).covers(line),
        "outside",
    )
    relation = next(v for (kind, i), v in src.items() if kind == "relation" and i in p.POLYS)
    with patch.object(p, "POLYS", [relation["id"]]):
        water = p.water_polygons(src)
    poly = p.split_reach(water, line, [p.normal(line, False), p.normal(line, True)])
    check(poly.disjoint(sh.box(631150, 6984700, 645450, 6996440)), "Rio do Sul")
    hazards = []
    tributaries = []
    pools = []
    for (kind, i), v in src.items():
        tags = v.get("tags", {})
        if kind == "node":
            hazards.append(sh.Point(*p.TR.transform(v["lon"], v["lat"])))
        if kind != "way":
            continue
        if tags.get("waterway") in ("weir", "dam", "waterfall", "rapids", "lock_gate") or tags.get(
            "man_made"
        ) in ("dam", "weir", "spillway"):
            hazards.append(p.line(v))
        if i != k and tags.get("waterway") in ("stream", "river"):
            end = sh.Point(p.line(v).coords[-1])
            if end.distance(line) < 1:
                tributaries.append([i, line.project(end)])
        if tags.get("water") in ("lake", "reservoir") and p.line(v).is_ring:
            pool = sh.Polygon(p.line(v))
            if pool.is_valid and pool.disjoint(poly):
                pools.append(p.h.Unit(str(i), tags["water"], pool, True))
    other = [
        sh.Polygon(p.line(v))
        for (kind, _), v in src.items()
        if kind == "way" and v["tags"].get("natural") == "water" and p.line(v).is_ring
    ]
    water = sh.union_all([water, *[u.polygon for u in pools], *[g for g in other if g.is_valid]])
    units = [p.h.Unit(str(k), "river", poly, True, p.axis_for(k, {k: line}), True), *pools]
    net = network(sh.union_all([u.polygon for u in units]).envelope.buffer(500).bounds)
    with rasterio.open(FILES["B0"]) as ds:
        proof = p.orientation(ds, line, net)
        z = p.window(ds, poly)[0]
        contextual = (
            p.orientation(ds, p.line(way), net)["profile"] if name == "vale" else proof["profile"]
        )
        if name != "vale":
            prev = [
                v
                for (kind, i), v in src.items()
                if kind == "way"
                and v.get("tags", {}).get("waterway") == "river"
                and v["nodes"][-1] == way["nodes"][0]
            ]
            if prev:
                previous = max(prev, key=lambda item: p.line(item).length)
                contextual = p.orientation(ds, p.line(previous), net)["profile"] + contextual
    drop = float(np.median(contextual[:6]) - np.median(contextual[-6:]))
    safe = all(poly.distance(pt) > 60 for pt in hazards)
    ok = (
        proof["aligned"] >= 0.8
        and proof["matching"] >= 0.9
        and drop > 0.1
        and proof["profile"][-1] <= proof["profile"][0] + 0.1
        and safe
    )
    record = {
        "way": k,
        "relation": relation["id"],
        "length": line.length,
        "width": poly.area / line.length,
        "relief_p95_p05": np.nanpercentile(z, 95) - np.nanpercentile(z, 5),
        "direction": "inferred" if ok else "uncertain",
        "safe": safe,
        "drop": drop,
        "orientation": proof,
        "tributaries": tributaries,
        "units": [p.encode_unit(u) for u in units],
        "pools": "no certified outlets",
        "receipt": read(OUT / name / "OSM-1.receipt"),
    }
    return units, net, water, record


def site(u, water, ds, allow):
    z, tr, origin = p.window(ds, u.polygon)
    x, y = p.h.coords(z.shape, origin)
    mask = sh.contains_xy(u.polygon, x, y) & np.isfinite(z)
    check(mask.any(), "empty")
    mapped = sh.contains_xy(water.intersection(u.polygon.envelope.buffer(180)), x, y)
    outlet = np.zeros(z.shape, "uint8")
    hf = z
    reason = "unavailable outlet"
    if u.line is not None:
        end = u.line.interpolate(u.line.length)
        dist = np.where(mask, np.hypot(x - end.x, y - end.y), np.inf)
        check(dist.min() < 15, "endpoint")
        outlet.flat[dist.argmin()] = 1
        outlet[p.outlet_context(mask, mapped, u.line, z, x, y)[1]] = 2
        reason = "uncertain direction"
        if allow:
            args = ([u], origin, mapped & ~mask, outlet == 1)
            hf, info = p.h.flatten(z, *args)
            reason = info["abstained"].get(u.name, "")
            check(
                np.array_equal(hf, p.h.flatten(z, *args, partition=7)[0], equal_nan=True),
                "partition",
            )
            for shift in [-800, 800]:
                check(
                    np.nanmax(abs(p.h.flatten(z + shift, *args)[0] - shift - hf)) < 1e-8, "HF datum"
                )
    return (
        rasterio.coords.BoundingBox(*rasterio.transform.array_bounds(*z.shape, tr)),
        [u],
        {u.name: mask},
        {"B0": z, "integrated": hf},
        outlet,
    ), reason


def crop(ds, tr, shape):
    bounds = warp.transform_bounds(32722, ds.crs, *rasterio.transform.array_bounds(*shape, tr))
    win = rasterio.windows.from_bounds(*bounds, transform=ds.transform)
    win = rasterio.windows.Window(
        int(win.col_off) - 3, int(win.row_off) - 3, int(win.width) + 8, int(win.height) + 8
    )
    return ds.read(1, window=win, masked=True), ds.window_transform(win)


def historical_grid(key, tr, b):
    with rasterio.open(FILES[key]) as ds:
        data, transform = crop(ds, tr, b.shape)
        out = np.full(b.shape, np.nan)
        warp.reproject(
            data.filled(np.nan),
            out,
            src_transform=transform,
            src_crs=ds.crs,
            src_nodata=np.nan,
            dst_transform=tr,
            dst_crs=32722,
            dst_nodata=np.nan,
            resampling=warp.Resampling.bilinear,
        )
    check(
        np.array_equal(np.isfinite(out), np.isfinite(b)) and np.nanmedian(abs(out - b)) < 20,
        "incompatible historical units/coverage",
    )
    return out.astype("f").astype(float)


def boundary(z, roi):
    d, edge = r.directions(z)
    need = r.dependencies(z, d, roi).reshape(z.shape)
    return int(
        np.sum(need.ravel() & edge)
        + need[1].sum()
        + need[-2].sum()
        + need[:, 1].sum()
        + need[:, -2].sum()
    )


def context(units, net, water, info):
    with rasterio.open(FILES["B0"]) as ds:
        sites = {}
        for u in units:
            sites[u.name], reason = site(u, water, ds, info["direction"] == "inferred")
            if u.line is not None:
                info["HF_abstention"] = reason
    # Same R2 window expansion, with a pilot-only bound on flat dependencies.
    original = r.dependencies
    limit = 0

    def dependencies(z, d, roi):
        nonlocal limit
        if z.size > 1800000:
            limit = z.size
            return np.zeros(z.size, bool)
        return original(z, d, roi)

    with (
        patch.object(r, "MODES", ("B0", "integrated")),
        patch.object(r, "dependencies", dependencies),
    ):
        s, tr, labels, zone, features, outlet, boxes, _ = r.context(sites)
    a = {
        "tr": tr,
        "labels": labels,
        "zone": zone,
        "features": features,
        "outlet": outlet,
        "boxes": boxes,
        "width": labels.shape[1],
        "flat": labels.ravel(),
    }
    a["bank"] = r.ndi.binary_dilation(labels > 0, np.ones((3, 3))).ravel() & (a["flat"] == 0)
    with patch.object(p, "network", return_value=(net, len(net))):
        a["geom"] = r.geometry_info(features, zone, tr)
    roi = (zone > 0) | (outlet > 0)
    info["context_limit"] = limit
    info["boundary"] = {k: boundary(v, roi) for k, v in s.items()}
    info["grid"] = {"shape": list(labels.shape), "affine": list(tr), "epsg": 32722}
    info["optional"] = {}
    for key in ("C10", "SR10"):
        if FILES[key].exists():
            try:
                s[key] = historical_grid(key, tr, s["B0"])
                info["boundary"][key] = boundary(s[key], roi)
                info["optional"][key] = float(np.nanmedian(abs(s[key] - s["B0"])))
            except ValueError as exc:
                info["optional"][key] = str(exc)
    return {k: v.ravel() for k, v in s.items()}, a


def native(a, unit, folder):
    with rasterio.open(FILES["F30"]) as ds:
        raw, tr = crop(ds, a["tr"], a["labels"].shape)
        z = convert_fathom_raw_to_meters(
            FathomValues(raw.data, ~np.ma.getmaskarray(raw)),
            nodata=ds.nodata,
            scales=ds.scales,
            offsets=ds.offsets,
        ).values.astype(float)
        y, x = np.indices(z.shape)
        xx, yy = tr * (x + 0.5, y + 0.5)
        east, north = p.FALLBACK.transform(xx, yy)
        # Jacobian of Web Mercator -> pilot UTM. Pixel footprint varies with latitude.
        ey, ex = np.gradient(east)
        ny, nx = np.gradient(north)
        area = abs(ex * ny - ey * nx).ravel()
        mask = sh.contains_xy(unit.polygon, east, north)
        zone = mask | sh.contains_xy(unit.polygon.buffer(40), east, north)
        d, _, _ = r.route(z)
        valid = np.isfinite(z).ravel()
        r.accumulation(d, valid)
        ids = np.arange(z.size)
        acc = area * valid
        degree = np.bincount(d[d != ids], minlength=len(ids))
        queue = ids[(degree == 0) & (d != ids)]
        while queue.size:
            dest = d[queue]
            np.add.at(acc, dest, acc[queue])
            np.add.at(degree, dest, -1)
            candidates = np.unique(dest)
            queue = candidates[(degree[candidates] == 0) & (d[candidates] != candidates)]
        stats = {
            "shape": list(z.shape),
            "pixel_m2": [area.min(), area.max()],
            "boundary": boundary(z, zone),
            "scope": "native F30 river only, 40 m buffer, separate denominators",
        }
        coords = np.column_stack((east.ravel(), north.ravel()))
        paths = {}
        for threshold in r.AREAS:
            edges = ids[zone.ravel() & (d != ids) & (acc >= threshold)]
            lines = np.stack((coords[edges], coords[d[edges]]), axis=1)
            lengths = np.linalg.norm(lines[:, 1] - lines[:, 0], axis=1)
            dist = sh.distance(sh.points(coords[edges]), unit.line)
            wet = mask.ravel()[edges]
            links = edges[wet & mask.ravel()[d[edges]]]
            start, end = [
                sh.line_locate_point(unit.line, sh.points(coords[idx])) for idx in (links, d[links])
            ]
            counts = [
                int(((start < t) & (end >= t)).sum()) for t in np.arange(40, unit.line.length, 40)
            ]
            stats[str(threshold)] = {
                "centerline_m": r.distance_stats(dist),
                "inside_fraction": float(lengths[wet].sum() / lengths.sum())
                if lengths.size
                else None,
                "crossed": sum(n > 0 for n in counts),
                "extra_parallel": sum(max(0, n - 1) for n in counts),
            }
            full = ids[(d != ids) & (acc >= threshold)]
            paths[threshold] = np.stack((coords[full], coords[d[full]]), axis=1)
        save(folder, "native_F30", stats)
        return z, tr, paths


def info_for(key, surface, a):
    return q.original_info(key, graph(surface, a), surface.reshape(a["labels"].shape), a)


def balance(z, row, b, ref, a, mapped, authorized, h):
    lab = a["flat"]
    dry = lab == 0
    ids = np.arange(lab.size)
    new_closed = dry & row["closed"] & ~ref["closed"]
    new_sink = (row["d"] == ids) & row["closed"] & ~((ref["d"] == ids) & ref["closed"])
    confidence = c.confidence(ref, row, a["outlet"].ravel())
    events = q.attribution(ref, row, lab)
    codes = {
        key: np.where(events[key], confidence, 0).astype("uint8") for key in ["gained", "switched"]
    }
    owner = np.where(lab, lab, np.where(ref["first"], ref["first"], row["first"]))
    owner = np.where(owner, owner, a["zone"].ravel())
    out = {}
    for k, name in [(0, "pooled")] + [(k, u.name) for k, (_, u) in a["features"].items()]:
        scope = owner == k if k else np.ones(lab.size, bool)
        contributing = (row["first"] == k if k else row["first"] > 0) & dry
        stats = {
            "terrestrial_m2": int((contributing & ~mapped).sum()) * 100,
            "connected_land_m2": int((contributing & ~mapped & row["hit"]).sum()) * 100,
            "closed_land": int((scope & new_closed).sum()),
            "new_sinks": int((scope & new_sink).sum()),
            "cycles": 0,
            "modified": m.delta(z - b, scope & (lab > 0)),
            "terrestrial_modified": m.delta(z - b, scope & dry),
            "water_cells": int((scope & ~dry).sum()),
            "conditioned": int((scope & authorized).sum()),
            "fallback": int((scope & ~dry & ~authorized).sum()),
            "recovered_vs_local_R5": int(
                (
                    scope
                    & dry
                    & (h["first"] == 0)
                    & (ref["first"] > 0)
                    & (row["first"] == ref["first"])
                ).sum()
            )
            if h is not None
            else None,
        }
        for event, mask in events.items():
            stats[event] = int((mask & scope).sum())
        for event, code in codes.items():
            stats[event + "_classes"] = {
                label: int(((code == i) & scope).sum())
                for i, label in enumerate(["supported", "uncertain", "contradicted"], 1)
            }
        out[name] = stats
    return out, {**codes, "closed_land": new_closed}


def guards(stats, scores, before):
    bad = []
    for key in ("closed_land", "new_sinks", "cycles"):
        if stats[key]:
            bad.append(key)
    for key in ("gained_classes", "switched_classes"):
        if stats[key]["contradicted"]:
            bad.append(key)
    if stats["connected_land_m2"] < before["connected_land_m2"]:
        bad.append("connected_land")
    for area, v in scores.items():
        for key in ("lost_connected_inbound", "physical_exit_losses", "physical_external_losses"):
            if v["pooled"][key]:
                bad.append(area + " " + key)
    return bad


def benefits(ref, trial):
    bad = []
    for key, item in trial.items():
        b, x = ref[key]["pooled"], item["pooled"]
        for field in ("crossed", "d8_connected_cells"):
            if x[field] < b[field]:
                bad.append(key + " " + field)
        if x["components"] > b["components"]:
            bad.append(key + " components")
        dist = x["centerline_m"]
        old = b["centerline_m"]
        if old and (not dist or dist["median"] > old["median"] + 10):
            bad.append(key + " alignment")
        if key == "10000":
            if x["extra_parallel"] > b["extra_parallel"]:
                bad.append("parallel")
            if x["d8_connected_cells"] <= b["d8_connected_cells"]:
                bad.append("no connection gain")
            if not (
                x["crossed"] > b["crossed"] or (dist and old and dist["median"] < old["median"])
            ):
                bad.append("no station or alignment gain")
    return bad


def decision(results):
    n = sum(bool(item["benefit"]) for item in results.values())
    fraction = sum(item["conditioned"] for item in results.values()) / sum(
        item["water"] for item in results.values()
    )
    if n == len(SITES) and fraction >= 0.5:
        return "PASS_GEOGRAPHIC_TRANSFER", "S02-I21_REGIONAL_EXPERIMENTAL_PROCESSING"
    if n:
        return "PARTIAL_GEOGRAPHIC_TRANSFER", "RESTRICT_TO_VERIFIED_REACHES"
    return "REJECT_GEOGRAPHIC_TRANSFER", "KEEP_B0_OUTSIDE_VALIDATED_PILOT"


def junctions(a, info, row):
    axis = a["features"][1][1].line
    lab = a["flat"]
    items = []
    for osm, s in info["tributaries"]:
        mid = axis.interpolate(s)
        ids = np.flatnonzero((lab == 0) & (lab[row["d"]] == 1) & (row["acc"] >= 100))
        ids = ids[
            np.linalg.norm(r.xy(ids, a["tr"], a["width"]) - np.array(mid.coords[0]), axis=1) <= 80
        ]
        items.append(
            {
                "osm": osm,
                "station": s,
                "within_80m": len(ids),
                "connected": int(row["hit"][ids].sum()),
            }
        )
    return items


def benchmark(folder, z, a, water, info):
    lab = a["flat"]
    shape = a["labels"].shape
    b = z["B0"]
    ref = info_for("B0", b, a)
    mapped = np.zeros(len(b), bool)
    blank = np.zeros_like(mapped)
    rows = {"B0": ref}
    h = None
    skip = []
    if info["HF_abstention"]:
        skip.append(info["HF_abstention"])
    if info["boundary"]["B0"] or info["boundary"]["integrated"]:
        skip.append("incomplete upstream context")
    if r.ndi.label(a["labels"] == 1, np.ones((3, 3)))[1] != 1:
        skip.append("disconnected water mask")
    if not skip:
        trial, run, h = pipeline(b, z["integrated"], a)
        info["execution"] = run
        if not run["units"]:
            skip.append("no consistent local exit or no head")
        else:
            repeat = pipeline(b, z["integrated"], a)[0]
            check(np.array_equal(repeat, trial, equal_nan=True), "determinism")
            check(np.array_equal(b[lab != 1], trial[lab != 1], equal_nan=True), "scope")
            info["boundary"]["candidate"] = boundary(
                trial.reshape(shape), (a["zone"] > 0) | (a["outlet"] > 0)
            )
            if info["boundary"]["candidate"]:
                skip.append("candidate boundary")
            z["H10"] = trial
            rows["H10"] = info_for("H10", trial, a)
    del z["integrated"]
    modes = ["B0", "H10", *[key for key in ("C10", "SR10") if key in z]]
    for mode in modes:
        if mode not in rows and mode != "H10":
            rows[mode] = info_for(mode, z[mode], a)
    ids = np.flatnonzero((lab == 0) & np.logical_or.reduce([v["first"] > 0 for v in rows.values()]))
    mapped[ids] = sh.contains_xy(water, *r.xy(ids, a["tr"], a["width"]).T)
    base_balance = balance(b, ref, b, ref, a, mapped, blank, None)[0]
    if "H10" in rows:
        stats = balance(z["H10"], rows["H10"], b, ref, a, mapped, lab == 1, h)[0]
        scores = m.measure(rows["H10"], ref, a, a["geom"], "H10", io.StringIO())[0]
        skip += guards(stats["pooled"], scores, base_balance["pooled"])
        save(folder, "candidate", {"balance": stats, "scores": scores, "failures": skip})
    if skip:
        z["H10"] = b.copy()
        rows["H10"] = ref
        h = None
    authorized = (lab == 1) & (not skip)
    final = z["H10"]
    check(np.array_equal(final[~authorized], b[~authorized], equal_nan=True), "exact scope")
    check(np.array_equal(np.isfinite(final), np.isfinite(b)), "nodata")
    for step in (7, 128):
        tiled = b.reshape(shape).copy()
        for start in range(0, shape[0], step):
            sl = slice(start, start + step)
            np.copyto(tiled[sl], final.reshape(shape)[sl], where=authorized.reshape(shape)[sl])
        check(np.array_equal(tiled.ravel(), final, equal_nan=True), "tiling")
    with patch.object(q, "OUT", folder), patch.object(r, "OUT", folder):
        for mode in modes:
            exported = q.surface(mode, z[mode], a, "float32")
            if mode in ("H10", "B0"):
                check(
                    np.array_equal(exported, z[mode], equal_nan=True)
                    and np.array_equal(graph(exported, a)["d"], rows[mode]["d"]),
                    "receivers",
                )
        q.surface("difference", final - b, a, "float32")
        r.output_rasters("H10", final.reshape(shape), rows["H10"], a["tr"])
        stats, codes = balance(final, rows["H10"], b, ref, a, mapped, authorized, h)
        for name, values in dict(
            water=lab,
            authorized=authorized,
            modified=(final != b) & np.isfinite(b),
            fallback=(lab > 0) & ~authorized,
            outlet=a["outlet"],
            **codes,
        ).items():
            r.raster(name, values.astype("uint8").reshape(shape), a["tr"])
    tables = {"all": {}, "conditioned": {}}
    samples = {}
    balances = {}
    path = folder / "channels.geojsonl"
    with path.open("x") as stream:
        for mode in modes:
            row = rows[mode]
            balances[mode] = (
                stats if mode == "H10" else balance(z[mode], row, b, ref, a, mapped, blank, None)[0]
            )
            info.setdefault("junctions", {})[mode] = junctions(a, info, row)
            for scope in tables:
                if scope == "conditioned" and skip:
                    continue
                zone = a["zone"] if scope == "all" else np.where(a["zone"] == 1, 1, 0)
                sub = dict(
                    a,
                    zone=zone,
                    features=a["features"] if scope == "all" else {1: a["features"][1]},
                )
                geom = tuple(np.where(zone.ravel() > 0, v, np.nan) for v in a["geom"])
                scores, masks = m.measure(
                    row, ref, sub, geom, mode, stream if scope == "all" else io.StringIO()
                )
                tables[scope][mode] = scores
                for area, mask in masks.items():
                    samples[f"{scope}_{mode}_{area}"] = geom[1][mask.ravel() & np.isfinite(geom[1])]
    np.savez_compressed(folder / "axis.npz", **samples)
    with patch.object(m, "OUT", folder), patch.object(m, "MODES", modes):
        m.vectorize(path, tables["all"])
    save(folder, "metrics", tables)
    save(folder, "balance", balances)
    bad = skip or benefits(tables["all"]["B0"], tables["all"]["H10"]) + benefits(
        tables["conditioned"]["B0"], tables["conditioned"]["H10"]
    )
    info.update(
        abstentions=skip,
        failures=bad,
        benefit=not bad,
        conditioned=int(authorized.sum()),
        water=int((lab > 0).sum()),
        modified=int((authorized & (final != b)).sum()),
    )
    return rows, modes


def font(size):
    return ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size)


def visuals(folder, a, z, rows, modes, info, f30):
    raw, transform, paths = f30
    tr = a["tr"]
    shape = a["labels"].shape
    line = a["features"][1][1].line
    codes = [*modes, "F30"]
    names = {
        "B0": "B0  /  bilinear",
        "H10": "H10  /  " + ("B0 preservado" if info["abstentions"] else "condicionado"),
        "F30": "F30  /  nativo",
        "C10": "C10  /  cúbico",
        "SR10": "SR10  /  histórico",
    }
    width = 428 * len(codes) + 16
    native_display = np.full(shape, np.nan)
    warp.reproject(
        raw,
        native_display,
        src_transform=transform,
        src_crs=3857,
        src_nodata=np.nan,
        dst_transform=tr,
        dst_crs=32722,
        dst_nodata=np.nan,
        resampling=warp.Resampling.nearest,
    )
    arrays = {k: v.reshape(shape) for k, v in z.items()}
    arrays["F30"] = native_display

    def page(title, subtitle, height, head=True):
        im = Image.new("RGB", (width, height), "#f4f7f7")
        pen = ImageDraw.Draw(im)
        pen.text((20, 12), folder.name.upper() + "    /    " + title, font=font(27), fill="#10324b")
        pen.text((20, 50), subtitle, font=font(18), fill="#335870")
        if head:
            for j, key in enumerate(codes):
                pen.text((20 + 428 * j, 85), names[key], font=font(20), fill="#00645e")
        return im, pen

    yy, xx = np.where(a["labels"] == 1)
    centre = (int(yy.min() + yy.max()) // 2, int(xx.min() + xx.max()) // 2)
    half = int(max(np.ptp(yy), np.ptp(xx))) // 2 + 16
    target = (
        min(info["tributaries"], key=lambda v: abs(v[1] - line.length / 2))[1]
        if info["tributaries"]
        else line.length / 2
    )

    def at(s):
        return rasterio.transform.rowcol(tr, *line.interpolate(s).coords[0])

    focus = at(target)
    branches = list(c.crossings(a, rows["B0"])) + list(c.crossings(a, rows["H10"]))
    second = at(branches[0][1] if branches else line.length * 0.75)

    def grid(name, title, views, area=10000):
        subtitle = (
            "Norte acima   •   água azul-clara, D8 azul-escuro, terminal fechado "
            "vermelho   •   F30 em grade nativa, demais em UTM de 10 m   •   © "
            "OpenStreetMap contributors"
        )
        if name == "difference":
            subtitle = (
                "Diferença para B0 em metros   •   azul negativo, vermelho positivo  "
                " •   escala comum por linha   •   F30 mostrado por vizinho mais "
                "próximo"
            )
        im, pen = page(title, subtitle, 117 + 455 * len(views))
        for ix, (label, (cy, cx), n, kind) in enumerate(views):
            y0, x0 = int(cy) - n, int(cx) - n
            sl = np.s_[
                max(0, y0) : min(shape[0], y0 + 2 * n), max(0, x0) : min(shape[1], x0 + 2 * n)
            ]
            data = np.stack([arrays[key][sl] for key in codes])
            lo, hi = np.nanpercentile(data, [1, 99])
            cap = max(0.01, float(np.nanmax(abs(data - data[0]))))
            top = 115 + ix * 455
            scale = 410 / (2 * n)
            pen.text(
                (20, top),
                label + (f"   ±{cap:.2f} m" if kind == "delta" else ""),
                font=font(17),
                fill="#143a57",
            )
            for j, key in enumerate(codes):
                u = data[j]
                if kind == "relief":
                    dy, dx = np.gradient(u, 10.0)
                    light = np.clip((0.7071 + 0.5 * (dy + dx)) / np.sqrt(1 + dx**2 + dy**2), 0, 1)
                    frac = np.clip((u - lo) / max(0.01, hi - lo), 0, 1)[..., None]
                    rgb = ((1 - frac) * [148, 202, 188] + frac * [240, 198, 133]) * (
                        0.46 + 0.74 * light[..., None]
                    )
                elif kind == "delta":
                    delta = u - data[0]
                    frac = np.clip(abs(delta) / cap, 0, 1)[..., None]
                    rgb = (1 - frac) * 245 + frac * np.where(
                        (delta < 0)[..., None], [21, 74, 176], [190, 53, 29]
                    )
                else:
                    rgb = np.where(
                        (a["labels"][sl] > 0)[..., None], [148, 211, 227], [234, 231, 222]
                    )
                panel = Image.new("RGB", (2 * n, 2 * n), "#ced3d4")
                panel.paste(
                    Image.fromarray(np.nan_to_num(rgb).clip(0, 255).astype("uint8")),
                    (sl[1].start - x0, sl[0].start - y0),
                )
                panel = panel.resize((410, 410), Image.Resampling.NEAREST)
                draw = ImageDraw.Draw(panel)
                if kind != "delta":
                    if key == "F30":
                        links = paths[area]
                        for start, end in links:
                            draw.line(
                                [
                                    (((x - tr.c) / 10 - x0) * scale, ((tr.f - y) / 10 - y0) * scale)
                                    for x, y in (start, end)
                                ],
                                fill="#102757",
                                width=3,
                            )
                    else:
                        row = rows[key]
                        for y, x in zip(
                            *np.where(row["acc"].reshape(shape)[sl] >= area // 100), strict=True
                        ):
                            i = (y + sl[0].start) * shape[1] + x + sl[1].start
                            pts = []
                            for idx in (i, row["d"][i]):
                                sy, sx = divmod(int(idx), shape[1])
                                pts.append(((sx + 0.5 - x0) * scale, (sy + 0.5 - y0) * scale))
                            if i != row["d"][i]:
                                draw.line(pts, fill="#102757", width=3)
                            elif row["closed"][i]:
                                px, py = pts[0]
                                draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill="#c54031")
                length = 100 if n < 60 else 500
                draw.rectangle((4, 377, 22 + length * scale / 10, 406), fill="white")
                draw.text((9, 379), str(length) + " m", font=font(14), fill="black")
                draw.line((10, 401, 10 + length * scale / 10, 401), fill="black", width=2)
                im.paste(panel, (16 + 428 * j, top + 26))
        im.save(folder / (name + ".png"))

    whole = ("Trecho completo   /   OSM " + str(info["way"]), centre, half, "water")
    zoom = (f"Encontro de canais   /   {target:.0f} m", focus, 34, "water")
    detail = ("Cruzamento múltiplo" if branches else "Detalhe a 75% do eixo", second, 31, "water")
    for threshold in r.AREAS:
        grid(
            "comparison_" + str(threshold),
            f"D8 ≥ {threshold // 10000} ha",
            [whole, zoom],
            threshold,
        )
    grid(
        "montage",
        "Relevo NW 45° e drenagem ≥ 1 ha",
        [("Relevo sem exagero vertical", centre, half, "relief"), whole, zoom],
    )
    extras = []
    if len(a["features"]) > 1:
        pool = max(
            (u for _, u in a["features"].values() if not u.line), key=lambda u: u.polygon.area
        )
        extras = [
            (
                "Água parada   /   " + pool.name,
                rasterio.transform.rowcol(tr, *pool.polygon.centroid.coords[0]),
                32,
                "water",
            )
        ]
    grid("details", "Entradas e ramificações ≥ 1 ha", [zoom, detail, *extras])
    grid(
        "difference", "Cotas relativas ao B0", [(v[0], v[1], v[2], "delta") for v in (whole, zoom)]
    )
    im, pen = page(
        "Perfis em metros",
        (
            "B0 azul   /   H10 pontos pretos   /   C10 laranja   /   SR10 verde  "
            " /   F30 violeta   •   amostragem no centro do pixel mais próximo"
        ),
        880,
        False,
    )
    profiles = {}
    for col in (0, 1):
        if col == 0:
            axis = np.arange(0, line.length, 10)
            coords = sh.get_coordinates(sh.line_interpolate_point(line, axis))
        else:
            axis = np.arange(-160, 161, 10)
            mid = line.length / 2
            vec = np.array(line.interpolate(mid + 10).coords[0]) - np.array(
                line.interpolate(mid - 10).coords[0]
            )
            coords = np.array(line.interpolate(mid).coords[0]) + axis[:, None] * np.array(
                [-vec[1], vec[0]]
            ) / np.linalg.norm(vec)
        ys, xs = rasterio.transform.rowcol(tr, *coords.T)
        vals = {key: arrays[key][ys, xs] for key in codes}
        profiles[str(col)] = {
            "distance": axis.tolist(),
            "values": {key: v.tolist() for key, v in vals.items()},
        }
        lo, hi = np.nanmin(list(vals.values())) - 0.1, np.nanmax(list(vals.values())) + 0.1
        y = 132 + col * 390
        pen.text(
            (86, y - 39),
            "Transversal central" if col else "Longitudinal",
            font=font(21),
            fill="#10324b",
        )
        for level in np.linspace(lo, hi, 6):
            yy = y + 277 * (hi - level) / (hi - lo)
            pen.text((10, yy - 9), f"{level:.2f}", font=font(16), fill="black")
            pen.line((86, yy, width - 50, yy), fill="#c2d6da")
        for d in np.linspace(axis.min(), axis.max(), 9):
            pen.text(
                (65 + (width - 145) * (d - axis.min()) / np.ptp(axis), y + 286),
                f"{d:.0f}",
                font=font(16),
                fill="black",
            )
        for key, color in [
            ("F30", "#8f62b2"),
            ("SR10", "#2b9770"),
            ("C10", "#e59024"),
            ("B0", "#2995e0"),
            ("H10", "#0b1721"),
        ]:
            if key not in vals:
                continue
            points = list(
                zip(
                    86 + (width - 136) * (axis - axis.min()) / np.ptp(axis),
                    y + 277 * (hi - vals[key]) / (hi - lo),
                    strict=True,
                )
            )
            if key != "H10":
                pen.line(points, fill=color, width=4)
            else:
                for px, py in points:
                    pen.ellipse((px - 2, py - 2, px + 2, py + 2), fill=color)
    im.save(folder / "profiles.png")
    save(folder, "profiles", profiles)


def pooled(names):
    totals = {}
    for scope in ["all", "conditioned"]:
        totals[scope] = {}
        for name in names:
            tables = read(OUT / name / "metrics.json")[scope]
            for key, table in tables.items():
                for area, score in table.items():
                    acc = totals[scope].setdefault(key, {}).setdefault(area, Counter())
                    acc.update(
                        {
                            k: v
                            for k, v in score["pooled"].items()
                            if isinstance(v, (int, float))
                            and k not in ("inside_fraction", "max_water_accum_m2")
                        }
                    )
        for key, table in totals[scope].items():
            for area, acc in table.items():
                samples = []
                for name in names:
                    with np.load(OUT / name / "axis.npz") as data:
                        field = f"{scope}_{key}_{area}"
                        if field in data:
                            samples.append(data[field])
                acc["centerline_m"] = r.distance_stats(np.concatenate(samples))
                acc["inside_fraction"] = (
                    acc["inside_m"] / acc["length_m"] if acc["length_m"] else None
                )
                acc["areas"] = len(samples)
    for scope in totals:
        for table in totals[scope].values():
            for area, v in table.items():
                table[area] = dict(v)
    balances = {}
    for name in names:
        for key, values in read(OUT / name / "balance.json").items():
            for scope in ("all", "conditioned"):
                if scope == "conditioned" and not names[name]["conditioned"]:
                    continue
                item = values["pooled" if scope == "all" else str(WAYS[name])]
                group = balances.setdefault(scope, {}).setdefault(key, Counter())
                for field, v in item.items():
                    if isinstance(v, int):
                        group[field] += v
                    if field.endswith("_classes"):
                        group.update({field + "_" + k: n for k, n in v.items()})
                mod = item["modified"]
                group["modified_m2"] += mod["area_m2"]
                group["absolute_m_m2"] += mod["mean_m"] * mod["area_m2"]
                group["max_m"] = max(group["max_m"], mod["max_m"])
    save(OUT, "balance", balances)
    save(OUT, "metrics", totals)
    return totals


def overview(results):
    im = Image.new("RGB", (1480, 152 + 338 * len(results)), "#f5f7f8")
    draw = ImageDraw.Draw(im)
    draw.text(
        (25, 16),
        "Fathom Hydro   /   Transferência geográfica   •   D8 ≥ 1 ha",
        font=font(31),
        fill="#0d354a",
    )
    draw.text(
        (25, 65),
        (
            "Santa Catarina   /   janelas independentes do piloto anterior   /   "
            "eixos e margens © OpenStreetMap contributors"
        ),
        font=font(18),
        fill="#345771",
    )
    for x, label in [
        (25, "Área e cobertura"),
        (495, "B0"),
        (835, "H10"),
        (1165, "D8   /   B0 → H10"),
    ]:
        draw.text((x, 110), label, font=font(21), fill="#136b64")
    for j, (name, item) in enumerate(results.items()):
        y = 149 + j * 338
        pic = Image.open(OUT / name / "comparison_10000.png")
        for col in [0, 1]:
            left = 16 + 428 * col
            im.paste(
                pic.crop((left, 141, left + 410, 551)).resize((315, 315)), (495 + 340 * col, y)
            )
        draw.text((25, y + 15), name.upper(), font=font(25), fill="#143854")
        lat, lon = SITES[name]
        draw.text(
            (25, y + 59),
            f"{lat:.3f}°, {lon:.3f}°   /   OSM {WAYS[name]}",
            font=font(17),
            fill="#395870",
        )
        draw.text(
            (25, y + 100),
            f"{item['conditioned'] / 100:.2f} de {item['water'] / 100:.2f} ha condicionados",
            font=font(18),
            fill="#145464",
        )
        draw.text(
            (25, y + 145),
            "B0 preservado"
            if item["abstentions"]
            else ("Ganho confirmado no ensaio" if item["benefit"] else "Sem ganho suficiente"),
            font=font(21),
            fill="#934526" if not item["benefit"] else "#096257",
        )
        scores = read(OUT / name / "metrics.json")["all"]
        for ix, (title, k) in enumerate(
            [
                ("Estações", "crossed"),
                ("Células conectadas", "d8_connected_cells"),
                ("Extras", "extra_parallel"),
                ("Componentes", "components"),
            ]
        ):
            values = [scores[v]["10000"]["pooled"][k] for v in ("B0", "H10")]
            draw.text((1165, y + 16 + 68 * ix), title, font=font(17), fill="#395870")
            draw.text(
                (1165, y + 39 + 68 * ix),
                f"{values[0]} → {values[1]}",
                font=font(22),
                fill="#143854",
            )
    im.save(OUT / "geographic_transfer_overview.png")


def config():
    return {
        "policy": POLICY,
        "head": HEAD,
        "previous": PREV,
        "script": sha(__file__),
        "test": sha(TEST),
        "ways": WAYS,
        "manifest": sha(OUT / "pilots.json"),
    }


def freeze():
    auth()
    inputs = {}
    for key, file in FILES.items():
        if not file.exists():
            continue
        inputs[key] = {"path": str(file), "sha256": PINS[key] if key in PINS else sha(file)}
        if key != "network":
            with rasterio.open(file) as ds:
                inputs[key].update(
                    shape=list(ds.shape),
                    resolution=list(ds.res),
                    epsg=ds.crs.to_epsg(),
                    bounds=list(ds.bounds),
                    units=ds.units[0],
                    dtype=ds.dtypes[0],
                )
    pilots = {name: geometry(name)[3] for name in SITES}
    save(OUT, "pilots", {"inputs": inputs, "pilots": pilots})
    save(OUT, "configuration", config())
    save(OUT, "freeze", {"sha256": sha(OUT / "configuration.json")})
    print("FROZEN", sha(OUT / "configuration.json"), flush=True)


def sealed():
    auth()
    check(
        config() == read(OUT / "configuration.json")
        and sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"],
        "drift",
    )
    manifest = read(OUT / "pilots.json")
    for k, v in manifest["inputs"].items():
        if k not in PINS:
            check(sha(FILES[k]) == v["sha256"], k)
    for name, record in manifest["pilots"].items():
        check(sha(OUT / name / "OSM-1.response") == record["receipt"]["sha256"], "OSM")
    return manifest


def area(name, record):
    folder = OUT / name
    start = time.perf_counter()
    units, net, water, info = geometry(name)
    check(info == record, "manifest " + name)
    del info["units"]
    s, a = context(units, net, water, info)
    print(name, info["grid"], info["boundary"], flush=True)
    with (
        patch.object(p, "sources", return_value={}),
        patch.object(p, "water_polygons", return_value=water),
    ):
        rows, modes = benchmark(folder, s, a, water, info)
    info["processing_s"] = time.perf_counter() - start
    f30 = native(a, units[0], folder)
    visuals(folder, a, s, rows, modes, info, f30)
    info["seconds"] = time.perf_counter() - start
    info["peak_process_bytes"] = r.peak_memory()
    save(folder, "summary", info)
    print(name, info["failures"], info["conditioned"], flush=True)
    return info


def run():
    manifest = sealed()
    tic = time.perf_counter()
    replay = historical()
    save(OUT, "replay", replay)
    results = {name: area(name, manifest["pilots"][name]) for name in SITES}
    pooled(results)
    overview(results)
    status, nxt = decision(results)
    counts = [
        "failures",
        "abstentions",
        "benefit",
        "water",
        "conditioned",
        "modified",
        "seconds",
        "peak_process_bytes",
    ]
    total_cells = sum(np.prod(item["grid"]["shape"]) for item in results.values())
    data = {
        "STATUS": status,
        "NEXT_STAGE": nxt,
        "HEAD": HEAD,
        "previous": PREV,
        "independent": False,
        "production": False,
        "pilots": {k: {f: v[f] for f in counts} for k, v in results.items()},
        "seconds": time.perf_counter() - tic,
        "peak_bytes": r.peak_memory(),
        "grid_cells": total_cells,
        "regional_float32_bytes": 30034 * 22517 * 4,
        "linear_processing_seconds": sum(v["processing_s"] for v in results.values())
        * 30034
        * 22517
        / total_cells,
    }
    save(
        OUT,
        "result_manifest",
        {
            "decision": data,
            "files": {p.relative_to(OUT).as_posix(): sha(p) for p in OUT.rglob("*") if p.is_file()},
        },
    )
    save(OUT, "decision", dict(data, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(read(OUT / "decision.json"))


def verify():
    sealed()
    digest = sha(OUT / "result_manifest.json")
    c.verify_files(OUT, digest)
    for name in SITES:
        folder = OUT / name
        with rasterio.open(folder / "B0.tif") as ds:
            b = ds.read(1)
        with rasterio.open(folder / "H10.tif") as ds:
            h = ds.read(1)
            check(
                ds.dtypes[0] == "float32" and ds.compression.value.lower() == "deflate", "encoding"
            )
        with rasterio.open(folder / "authorized.tif") as ds:
            outside = ds.read(1) == 0
        check(
            np.array_equal(h[outside], b[outside], equal_nan=True)
            and np.array_equal(np.isfinite(h), np.isfinite(b)),
            "scope",
        )
        with rasterio.open(folder / "H10_direction.tif") as ds:
            codes = ds.read(1).ravel()
        offsets = np.zeros(256, int)
        offsets[1:9] = [y * h.shape[1] + x for y, x in r.DIRS]
        check(
            np.array_equal(r.route(h.astype(float))[0], np.arange(h.size) + offsets[codes]),
            "stored D8",
        )
    print("I20 VERIFIED", digest)


if __name__ == "__main__":
    {"--osm": acquire, "--freeze": freeze, "--run": run, "--verify": verify}[sys.argv[1]]()
