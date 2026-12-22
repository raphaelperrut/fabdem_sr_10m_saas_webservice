"""Windowed D8 benchmark. No elevations are changed by routing."""

import argparse
import json
import math
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
import shapely as sh
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.dont_write_bytecode = True
import pilot_fathom_hydro_flattening as p  # noqa: E402

e = p.e
read, sha, check = e.read, e.sha, e.check
OUT = e.BASE / "S02-I17-R2-DRAINAGE-EXTRACTION-BENCHMARK"
HEAD = "b938e308c37e120b6c40049bd1925bdb497b17cc"
PREV = "04ec1528a9363922b1de8b2c77833ad37ceb76ca401cb3545ae44f6a6810b287"
TEST = e.ROOT / "tests/unit/test_fathom_drainage_benchmark.py"
MODES = ("B0", "river", "lake", "integrated")
AREAS = (10000, 50000, 100000)
DIRS = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
OGR = Path("C:/Program Files/QGIS 3.40.6/bin/ogr2ogr.exe")
POLICY = {
    "threshold_m2": AREAS,
    "cell_m2": 100,
    "scoring": "source pixel in nearest authorized mask + 40m Euclidean buffer. Ties by scipy EDT",
    "routing": "Steepest positive D8 gradient, row-major ties. Equ"
    "al flats route by shortest hop to a draining cell. "
    "Closed flats collect at first cell, tagged separat"
    "ely. No fill, breach, DEM edit or enforced stream.",
    "boundary": "Open perimeter and NoData. Expand common window until reverse d"
    "ependencies including ties clear boundary or meet source limit.",
    "segments": "Split at junctions, threshold heads, scoring limits"
    " and feature changes. Length counts outgoing edges.",
    "capture": "First authorized water unit reached by dry cells. C"
    "hanged destination is a warning, not proof of error.",
    "decision": "Reject if a mapped downstream connection becomes "
    "physically impossible, or an established lateral "
    "inflow reaching its outlet is lost at any threshol"
    "d, or existing contributing land switches unit, or "
    "no threshold improves. Improvement = greater in-mask l"
    "ength fraction or more longitudinal stations crossed. "
    "PASS requires improvement at all thresholds, no lost"
    " routed exits or extra parallel crossings, complete "
    "context, resolved confluence and mapped pool outl"
    "ets. Otherwise partial. Integrity failure blocks.",
    "references": "OSM conditioning geometry and derived Fathom "
    "lines are not independent. No accuracy claim.",
}


def save(name, obj):
    with (OUT / name).open("x", encoding="utf8") as s:
        json.dump(obj, s, sort_keys=True, indent=2, allow_nan=False, default=lambda x: x.item())


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=e.ROOT).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "baseline",
    )
    r = p.OUT
    m = read(r / "result_manifest.json")
    check(
        sha(r / "result_manifest.json") == PREV
        and read(r / "decision.json") == dict(m["decision"], RESULT_SHA256=PREV),
        "pilot",
    )
    pins = {str(r / k): v for k, v in m["files"].items()}
    pins.update(read(r / "authentication.json")["inputs"])
    pins[str(Path(p.__file__))] = m["script"]
    for path, h in pins.items():
        check(sha(path) == h, path)
    for path in [r / "result_manifest.json", r / "decision.json", TEST, Path(__file__)]:
        pins[str(path)] = sha(path)
    return pins


def directions(z):
    valid = np.isfinite(z)
    boundary = valid & ~ndi.binary_erosion(valid, np.ones((3, 3)))
    ids = np.arange(z.size, dtype=np.int32).reshape(z.shape)
    dest = ids.copy()
    best = np.zeros_like(z)
    for dy, dx in DIRS:
        slope = (z - np.roll(z, (-dy, -dx), axis=(0, 1))) / math.hypot(dy, dx)
        take = (slope > best) & valid & ~boundary
        best[take] = slope[take]
        dest[take] = ids[take] + dy * z.shape[1] + dx
    return dest.ravel(), boundary.ravel()


def adjacent(indices, shape):
    h, w = shape
    i, j = np.divmod(indices, w)
    for dy, dx in DIRS:
        ok = (i + dy >= 0) & (i + dy < h) & (j + dx >= 0) & (j + dx < w)
        yield indices[ok], indices[ok] + dy * w + dx


def dependencies(z, receiver, roi):
    # Include all equal-elevation alternatives even when a tie ultimately routes away.
    seen = roi.ravel().copy()
    q = np.flatnonzero(seen)
    a = z.ravel()
    while len(q):
        todo = []
        for i, j in adjacent(q, z.shape):
            take = j[~seen[j] & ((receiver[j] == i) | (a[j] == a[i]))]
            seen[take] = True
            todo.append(take)
        q = np.concatenate(todo)
    return seen


def route(z):
    dest, edge = directions(z)
    flat = z.ravel()
    pending = np.isfinite(flat) & ~edge & (dest == np.arange(z.size))
    unresolved = np.flatnonzero(pending)

    def spread(q):
        while len(q):
            todo = []
            for i, j in adjacent(q, z.shape):
                take = pending[j] & (flat[j] == flat[i])
                dest[j[take]] = i[take]
                pending[j[take]] = False
                todo.append(j[take])
            q = np.concatenate(todo)

    ready = ~pending
    seeds = []
    for i, j in adjacent(unresolved, z.shape):
        take = pending[i] & ready[j] & (flat[i] == flat[j])
        dest[i[take]] = j[take]
        pending[i[take]] = False
        seeds.append(i[take])
    spread(np.concatenate(seeds))
    closed = pending.copy()
    idx = np.flatnonzero(closed)
    if len(idx):
        pairs = []
        for i, j in adjacent(idx, z.shape):
            take = (j > i) & closed[j] & (flat[i] == flat[j])
            pairs.append((np.searchsorted(idx, i[take]), np.searchsorted(idx, j[take])))
        ii, jj = map(np.concatenate, zip(*pairs, strict=True))
        graph = coo_matrix((np.ones(len(ii)), (ii, jj)), shape=(len(idx), len(idx)))
        _, labels = connected_components(graph, directed=False)
        roots = idx[np.unique(labels, return_index=True)[1]]
        pending[roots] = False
        spread(roots)
    check(not pending.any(), "unrouted flat")
    return dest, edge, closed


def accumulation(dest, valid):
    ids = np.arange(len(dest), dtype=np.int32)
    degree = np.bincount(dest[ids != dest], minlength=len(dest)).astype(np.int16)
    acc = valid.ravel().astype(np.int32)
    q = ids[(degree == 0) & (dest != ids)]
    while len(q):
        targets = dest[q]
        np.add.at(acc, targets, acc[q])
        np.add.at(degree, targets, -1)
        k = np.unique(targets)
        q = k[(degree[k] == 0) & (dest[k] != k)]
    check(acc[dest == ids].sum() == valid.sum(), "cycle or accumulation error")
    return acc


def terminal(dest, stop):
    links = dest.copy()
    ids = np.flatnonzero(stop)
    links[ids] = ids
    for _ in range(len(dest).bit_length()):
        nxt = links[links]
        if np.array_equal(nxt, links):
            break
        links = nxt
    return links


def raster(name, data, tr):
    with rasterio.open(
        OUT / (name + ".tif"),
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        dtype=data.dtype,
        crs=32722,
        transform=tr,
        count=1,
        compress="deflate",
        tiled=True,
        nodata=255 if data.dtype == np.uint8 else 0,
    ) as s:
        s.write(data, 1)


def load_sites():
    sites = {}
    for key, items in read(p.OUT / "features.json")["groups"].items():
        units = [p.decode(i) for i in items]
        with rasterio.open(p.OUT / (key + "_B0.tif")) as src:
            check(src.crs.to_epsg() == 32722 and src.res == (10, 10), "CRS")

            def get(name, ref=src, prefix=key):
                with rasterio.open(p.OUT / (prefix + "_" + name + ".tif")) as s:
                    check(
                        s.crs == ref.crs and s.transform == ref.transform and s.shape == ref.shape,
                        "registration",
                    )
                    return s.read(1)

            base = src.read(1)
            x, y = p.h.coords(src.shape, (src.bounds.left, src.bounds.top))
            masks = {}
            for u in units:
                m = get(u.name + "_mask").astype(bool)
                check(
                    np.array_equal(m, sh.contains_xy(u.polygon, x, y) & np.isfinite(base)), "mask"
                )
                masks[u.name] = m
            mask = np.logical_or.reduce(list(masks.values()))
            check(np.array_equal(mask, get("water")), "union")
            variants = {mode: get(mode) for mode in MODES}
            for z in variants.values():
                check(
                    np.array_equal(z[~mask], base[~mask], equal_nan=True)
                    and np.array_equal(np.isfinite(z), np.isfinite(base)),
                    "preservation",
                )
            sites[key] = (src.bounds, units, masks, variants, get("outlet"))
    return sites


def context(sites):
    with rasterio.open(e.OUT / "B0.tif") as s:
        check(s.shape == (22517, 30034) and s.crs.to_epsg() == 32722 and s.res == (10, 10), "B0")
        boxes = [v[0] for v in sites.values()]
        i, j = s.index(min(b.left for b in boxes), max(b.top for b in boxes))
        u, v = s.index(max(b.right for b in boxes), min(b.bottom for b in boxes))
        margin = 128
        while True:
            win = rasterio.windows.Window(
                max(0, j - margin), max(0, i - margin), v - j + 2 * margin, u - i + 2 * margin
            ).intersection(rasterio.windows.Window(0, 0, s.width, s.height))
            check(win.width * win.height < s.width * s.height, "full mosaic forbidden")
            tr = s.window_transform(win)
            z = s.read(1, window=win).astype(float)
            surfaces = {mode: z.copy() for mode in MODES}
            labels = np.zeros(z.shape, np.int16)
            outlet = np.zeros(z.shape, np.uint8)
            features = {}
            boxes_rc = {}
            for key, (box, units, masks, variants, exit_mask) in sites.items():
                rr, cc = rasterio.transform.rowcol(tr, box.left + 5, box.top - 5)
                a, b = exit_mask.shape
                sl = np.s_[rr : rr + a, cc : cc + b]
                boxes_rc[key] = sl
                check(np.array_equal(z[sl], variants["B0"], equal_nan=True), "source B0 mismatch")
                for unit in units:
                    m = masks[unit.name]
                    check(not labels[sl][m].any(), "overlap")
                    code = len(features) + 1
                    features[code] = (key, unit)
                    labels[sl][m] = code
                    for mode in MODES:
                        surfaces[mode][sl][m] = variants[mode][m]
                check(np.isin(exit_mask, [0, 1, 2, 3]).all(), "outlet code")
                outlet[sl] |= exit_mask.astype(np.uint8)
            dist, ij = ndi.distance_transform_edt(labels == 0, return_indices=True)
            zone = np.where((dist <= 4) & np.isfinite(z), labels[tuple(ij)], 0)
            del dist, ij
            needed = np.zeros(z.size, bool)
            for a in surfaces.values():
                dest, edge = directions(a)
                needed |= dependencies(a, dest, (zone > 0) | (outlet > 0))
            boundary = needed.reshape(z.shape)
            if not any(
                (
                    boundary[:2].any() and win.row_off > 0,
                    boundary[-2:].any() and win.row_off + win.height < s.height,
                    boundary[:, :2].any() and win.col_off > 0,
                    boundary[:, -2:].any() and win.col_off + win.width < s.width,
                )
            ):
                return (
                    surfaces,
                    tr,
                    labels,
                    zone,
                    features,
                    outlet,
                    boxes_rc,
                    int((needed & edge).sum()),
                )
            margin *= 2


def freeze():
    pins = auth()
    load_sites()
    OUT.mkdir(exist_ok=True)
    if (OUT / "configuration.json").exists():
        check(
            {k.name for k in OUT.iterdir()} == {"configuration.json", "freeze.json"}, "already run"
        )
        check(
            read(OUT / "configuration.json")["policy"] == json.loads(json.dumps(POLICY)), "policy"
        )
        (OUT / "configuration.json").rename(OUT / "pre_cast_configuration.json")
        (OUT / "freeze.json").rename(OUT / "pre_cast_freeze.json")
    save("configuration.json", {"head": HEAD, "previous": PREV, "policy": POLICY, "inputs": pins})
    save("freeze.json", {"sha256": sha(OUT / "configuration.json")})


def xy(ids, tr, w):
    i, j = np.divmod(ids, w)
    return np.column_stack((tr.c + 10 * j + 5, tr.f - 10 * i - 5))


def distance_stats(values):
    if not len(values):
        return None
    return {
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "p95": float(np.quantile(values, 0.95)),
    }


def extract(d, acc, zone, threshold, tr, width, mode, stream):
    ids = np.flatnonzero(acc >= threshold // 100)
    edges = ids[ids != d[ids]]
    degree = np.bincount(d[edges], minlength=len(acc))
    outside = np.zeros(len(d), bool)
    outside[d[edges[zone[edges] != zone[d[edges]]]]] = True
    starts = edges[(degree[edges] != 1) | outside[edges]]
    counts = Counter()
    total = 0
    for start in starts:
        code = zone[start]
        path = [start]
        end = d[start]
        while True:
            path.append(end)
            if degree[end] != 1 or d[end] == end or zone[end] != code:
                break
            end = d[end]
        total += len(path) - 1
        counts[int(code)] += 1
        coords = xy(np.array(path), tr, width)
        props = {
            "surface": mode,
            "area_m2": threshold,
            "unit": int(code),
            "start_m2": int(acc[start]) * 100,
            "end_m2": int(acc[end]) * 100,
            "length_m": float(np.linalg.norm(np.diff(coords, axis=0), axis=1).sum()),
            "head": int(degree[start] == 0),
            "terminal": int(d[end] == end),
        }
        stream.write(
            json.dumps(
                {
                    "type": "Feature",
                    "properties": props,
                    "geometry": {"type": "LineString", "coordinates": coords.tolist()},
                }
            )
            + "\n"
        )
    check(total == len(edges), "missing segments")
    return edges[zone[edges] > 0], counts, degree


def targets(d, labels, zone, outlet, features):
    # First authorized contact includes boundary donors, not only channel cells.
    first = terminal(d, labels > 0)
    end = terminal(d, outlet == 1)
    return labels[first], outlet[end] == 1


def flat_physical(surf, labels, boxes, features, tr):
    # Evaluate the same mapped-water path as R1, separately from single-flow D8.
    good = np.zeros(labels.shape, bool)
    external = good.copy()
    mapped = p.water_polygons(p.sources())
    for key, sl in boxes.items():
        units = [u for k, u in features.values() if k == key]
        if units[0].kind != "river":
            continue
        tail = next(u for u in units if not u.end)
        a = surf[sl]
        x, y = p.h.coords(a.shape, tr * (sl[1].start, sl[0].start))
        local = sh.union_all([u.polygon for u in units])
        mask = sh.contains_xy(local, x, y) & np.isfinite(a)
        water = sh.contains_xy(mapped.intersection(local.envelope.buffer(180)), x, y)
        patch, band = p.outlet_context(mask, water, tail.line, a, x, y)
        external[sl] |= p.h.connected(a, mask | patch, band) & mask
        point = tail.line.interpolate(tail.line.length)
        dst = np.where(
            sh.contains_xy(tail.polygon, x, y) & mask, np.hypot(x - point.x, y - point.y), np.inf
        )
        outlet = np.zeros_like(mask)
        outlet.flat[dst.argmin()] = True
        good[sl] |= p.h.connected(a, mask, outlet)
    return good.ravel(), external.ravel()


def routes(surface, labels, zone, outlet, features, tr, boxes):
    start = time.perf_counter()
    d, edge, closed = route(surface)
    acc = accumulation(d, np.isfinite(surface))
    elapsed = time.perf_counter() - start
    d2, _, _ = route(surface)
    check(
        np.array_equal(d, d2) and np.array_equal(acc, accumulation(d2, np.isfinite(surface))),
        "repeat",
    )
    del d2
    first, hit = targets(d, labels.ravel(), zone.ravel(), outlet.ravel(), features)
    good, external = flat_physical(surface, labels, boxes, features, tr)
    return {
        "d": d,
        "acc": acc,
        "edge": edge,
        "closed": closed,
        "first": first,
        "hit": hit,
        "good": good,
        "external": external,
        "stop": terminal(d, np.zeros(len(d), bool)),
        "routing_s": elapsed,
    }


def output_rasters(mode, surface, info, tr):
    d = info["d"]
    step = d - np.arange(len(d), dtype=np.int32)
    valid = np.isfinite(surface.ravel())
    code = np.zeros(len(d), np.uint8)
    for i, (dy, dx) in enumerate(DIRS, 1):
        code[step == dy * surface.shape[1] + dx] = i
    code[~valid] = 255
    check(np.array_equal(code == 0, valid & (step == 0)), "D8 coding")
    raster(mode + "_direction", code.reshape(surface.shape), tr)
    raster(mode + "_area_m2", info["acc"].reshape(surface.shape) * 100, tr)
    raster(
        mode + "_closed",
        np.where(valid, info["closed"], 255).astype("uint8").reshape(surface.shape),
        tr,
    )


def geometry_info(features, zone, tr):
    lines, _ = p.network()
    tree = sh.STRtree(list(lines.values()))
    s = np.full(zone.size, np.nan)
    distance = s.copy()
    local = s.copy()
    for code, (_, unit) in features.items():
        ids = np.flatnonzero(zone.ravel() == code)
        pts = sh.points(xy(ids, tr, zone.shape[1]))
        _, local[ids] = tree.query_nearest(pts, all_matches=False, return_distance=True)
        if unit.line is not None:
            distance[ids] = sh.distance(pts, unit.line)
            s[ids] = sh.line_locate_point(unit.line, pts)
    return s, distance, local


def measure(info, ref, area, mode, lab, zone, features, geom, tr, stream):
    w = zone.shape[1]
    z = zone.ravel()
    water = lab.ravel()
    s, dist, local = geom
    d, acc = info["d"], info["acc"]
    edges, counts, degree = extract(d, acc, z, area, tr, w, mode, stream)
    length = np.where(
        np.abs(d[edges] - edges) == 1,
        10.0,
        np.where(np.abs(d[edges] - edges) == w, 10.0, math.sqrt(200)),
    )
    rows = {}
    totals = Counter()
    for code, (_, u) in features.items():
        cells = np.flatnonzero(water == code)
        corridor = np.flatnonzero(z == code)
        selector = z[edges] == code
        ids = edges[selector]
        wet = water[ids] == code
        src = ids[wet]
        channel = corridor[acc[corridor] >= area // 100]
        # Directed forest has one terminal per component of each induced subgraph.
        stops = channel[d[channel] == channel]
        exit_ids = ids[z[d[ids]] != code]
        heads = ids[degree[ids] == 0]
        dry = water == 0
        gains = int(((info["first"] == code) & dry & (ref["first"] != code)).sum())
        losses = int(((ref["first"] == code) & dry & (info["first"] != code)).sum())
        switches = int(
            ((ref["first"] == code) & dry & (info["first"] != code) & (info["first"] > 0)).sum()
        )
        donor = corridor[water[corridor] == 0]
        if u.line is not None:
            donor = donor[(s[donor] >= 40) & (s[donor] <= u.line.length - 40)]

        def incoming(row, candidates=donor, unit_code=code):
            return candidates[
                (row["acc"][candidates] >= area // 100) & (water[row["d"][candidates]] == unit_code)
            ]

        before = incoming(ref)
        now = incoming(info)
        old = before[ref["hit"][before]] if u.line is not None else before
        retained = old[(info["first"][old] == code) & (info["acc"][old] >= area // 100)]
        if u.line is not None:
            retained = retained[info["hit"][retained]]
        data = {
            "length_m": float(length[selector].sum()),
            "segments": counts[code],
            "inside_m": float(length[selector][wet].sum()),
            "water_channel_cells": int((acc[cells] >= area // 100).sum()),
            "heads": len(heads),
            "components": len(stops) + len(exit_ids),
            "corridor_exits": len(exit_ids),
            "clipped_inlets": int(((degree[channel] > 0) & ~np.isin(channel, d[ids])).sum()),
            "internal_terminal_segments": int((degree[stops] > 0).sum()),
            "isolated_threshold_nodes": int((degree[stops] == 0).sum()),
            "boundary_terminals": int(info["edge"][stops].sum()),
            "closed_water_terminals": int(((water[stops] == code) & info["closed"][stops]).sum()),
            "contributing_m2": int((dry & (info["first"] == code)).sum()) * 100,
            "gained_m2": gains * 100,
            "lost_m2": losses * 100,
            "switched_m2": switches * 100,
            "max_water_accum_m2": int(acc[cells].max()) * 100,
            "inbound": len(now),
            "baseline_connected_inbound": len(old),
            "lost_connected_inbound": len(old) - len(retained),
            "physical_exit_losses": int((ref["good"][cells] & ~info["good"][cells]).sum()),
            "physical_external_losses": int(
                (ref["external"][cells] & ~info["external"][cells]).sum()
            ),
            "d8_exit_losses": int((ref["hit"][cells] & ~info["hit"][cells]).sum()),
            "changed_receivers": int((ref["d"][cells] != d[cells]).sum()),
        }
        if u.line is not None:
            samples = np.arange(40, u.line.length, 40)
            links = src[water[d[src]] == code]
            start, end = s[links], s[d[links]]
            crossings = [int(((start < t) & (t <= end)).sum()) for t in samples]
            data.update(
                stations=len(samples),
                crossed=sum(v > 0 for v in crossings),
                extra_parallel=sum(max(0, v - 1) for v in crossings),
                reverse_edges=int((end < start - 1e-7).sum()),
                d8_connected_cells=int(info["hit"][cells].sum()),
                routed_disconnected_channel_cells=int((~info["hit"][src]).sum()),
                physical_connected_cells=int(info["good"][cells].sum()),
                external_connected_cells=int(info["external"][cells].sum()),
                connected_inbound=int(info["hit"][now].sum()),
            )
        else:
            data.update(
                pool_channels_ending_in_water=int((water[info["stop"][src]] == code).sum()),
                pool_exit_edges=int((water[d[src]] != code).sum()),
            )
        totals.update(data)
        rows[u.name] = dict(
            data,
            inside_fraction=data["inside_m"] / data["length_m"] if len(ids) else None,
            centerline_m=distance_stats(dist[ids]) if u.line is not None else None,
            derived_network_m=distance_stats(local[ids]),
        )
    totals = dict(totals)
    totals.update(
        inside_fraction=totals["inside_m"] / totals["length_m"] if totals["length_m"] else None,
        centerline_m=distance_stats(dist[edges][np.isfinite(dist[edges])]),
        derived_network_m=distance_stats(local[edges]),
    )
    return {"features": rows, "pooled": totals}, edges


def audit_pixels(surfaces, lab, features, ref, new, tr):
    import csv

    z = surfaces["B0"]
    delta = surfaces["integrated"] - z
    ids = np.flatnonzero(np.abs(delta) > 3)
    boundary = (lab > 0) & ~ndi.binary_erosion(lab > 0, np.ones((3, 3)))
    check(len(ids) == 251 and boundary.ravel()[ids].sum() == 232, "R1 audit population")
    summary = {}
    fields = {
        "changed_receiver": new["d"][ids] != ref["d"][ids],
        "lost_physical": ref["good"][ids] & ~new["good"][ids],
        "lost_d8": ref["hit"][ids] & ~new["hit"][ids],
        "gained_d8": new["hit"][ids] & ~ref["hit"][ids],
        "changed_terminal": ref["stop"][ids] != new["stop"][ids],
    }
    for area in AREAS:
        for name, info in [("B0", ref), ("integrated", new)]:
            fields[name + "_" + str(area)] = info["acc"][ids] >= area // 100
    for name, sel in [
        ("all", np.ones(len(ids), bool)),
        ("edge", boundary.ravel()[ids]),
        ("interior", ~boundary.ravel()[ids]),
    ]:
        summary[name] = dict(
            count=int(sel.sum()), **{k: int(v[sel].sum()) for k, v in fields.items()}
        )
    with (OUT / "corrections.csv").open("x", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(
            ["osm_way", "E", "N", "delta_m", "edge", "B0_area_m2", "integrated_area_m2", *fields]
        )
        for n, (i, (x, y)) in enumerate(zip(ids, xy(ids, tr, z.shape[1]), strict=True)):
            wr.writerow(
                [
                    features[lab.ravel()[i]][1].name,
                    x,
                    y,
                    delta.ravel()[i],
                    boundary.ravel()[i],
                    ref["acc"][i] * 100,
                    new["acc"][i] * 100,
                    *[int(v[n]) for v in fields.values()],
                ]
            )
    save("audit.json", summary)


def maps(surfaces, lab, boxes, net, tr):
    from PIL import Image, ImageDraw, ImageFont
    from rasterio.windows import Window

    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 17)
    bold = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 22)
    for area in AREAS:
        page = Image.new("RGB", (1420, 1680), "#f5f6f7")
        pen = ImageDraw.Draw(page)
        pen.text(
            (40, 22),
            f"Rio do Sul   /   D8   /   {area // 10000} ha     •     B0 and integrated",
            font=bold,
            fill="#112e42",
        )
        pen.text(
            (40, 60),
            "Blue  mapped water      Black  shared channel      Red  B"
            "0 only      Green  integrated only      Gold  change > 3 m",
            font=font,
            fill="#223344",
        )
        for i, (key, sl) in enumerate(boxes.items()):
            water = lab[sl] > 0
            old = net["B0", area][sl]
            new = net["integrated", area][sl]
            delta = np.abs(surfaces["integrated"][sl] - surfaces["B0"][sl]) > 3
            code = (
                water.astype("uint8")
                + delta.astype("uint8") * 2
                + old.astype("uint8") * 4
                + new.astype("uint8") * 8
            )
            local = rasterio.windows.transform(Window.from_slices(*sl), tr)
            raster(f"{key}_overlay_{area}", code, local)
            img = np.empty((*water.shape, 3), dtype=np.uint8)
            img[:] = [229, 231, 228]
            img[water] = [139, 199, 236]
            img[delta] = [242, 180, 41]
            img[old] = [198, 44, 65]
            img[new] = [0, 128, 85]
            img[old & new] = [18, 35, 53]
            tile = Image.fromarray(img)
            scale = min(655 / tile.width, 260 / tile.height)
            tile = tile.resize(
                (round(scale * tile.width), round(scale * tile.height)), Image.Resampling.NEAREST
            )
            x = 40 + (i % 2) * 690
            y = 110 + i // 2 * 310
            pen.text(
                (x, y), key + "    /    north up, 10 m source cells", font=font, fill="#132b40"
            )
            page.paste(tile, (x, y + 27))
        page.save(OUT / f"comparison_{area}.png")


def peak_memory():
    import ctypes

    class Memory(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (f"f{i}", ctypes.c_size_t) for i in range(8)
        ]

    data = Memory()
    size = ctypes.sizeof(data)
    check(
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(data), size),
        "memory",
    )
    return data.f0


def decide(results):
    tests = {}
    for area in AREAS:
        b = results["B0"][area]["pooled"]
        h = results["integrated"][area]["pooled"]
        failures = [
            k
            for k in (
                "physical_exit_losses",
                "physical_external_losses",
                "lost_connected_inbound",
                "switched_m2",
            )
            if h[k]
        ]
        tests[area] = {
            "improved": (h["inside_fraction"] or 0) > (b["inside_fraction"] or 0)
            or h["crossed"] > b["crossed"],
            "failures": failures,
        }
    if any(t["failures"] for t in tests.values()) or not any(t["improved"] for t in tests.values()):
        return "REJECT_FUNCTIONAL_PILOT", tests
    # R1 has an unresolved confluence and no documented pool outlets.
    return "PARTIAL_FUNCTIONAL_PILOT", tests


def run():
    verify_freeze()
    start = time.perf_counter()
    sites = load_sites()
    surfaces, tr, lab, zone, features, outlet, boxes, boundary = context(sites)
    print("Grid", lab.shape, "boundary dependency", boundary, flush=True)
    geom = geometry_info(features, zone, tr)
    save(
        "grid.json",
        {
            "shape": lab.shape,
            "affine": list(tr),
            "units": {k: u.name for k, (_, u) in features.items()},
            "boundary_dependency_pixels": boundary,
            "flow_codes": {i + 1: v for i, v in enumerate(DIRS)},
            "terminal": 0,
            "nodata": 255,
        },
    )
    raster("unit", lab, tr)
    raster("corridor", zone, tr)
    results = {}
    runtime = {}
    net = {}
    path = OUT / "edges.geojsonl"
    with path.open("x") as stream:
        for mode, z in surfaces.items():
            tic = time.perf_counter()
            info = routes(z, lab, zone, outlet, features, tr, boxes)
            if mode == "B0":
                ref = info
            output_rasters(mode, z, info, tr)
            results[mode] = {}
            for area in AREAS:
                row, ids = measure(info, ref, area, mode, lab, zone, features, geom, tr, stream)
                results[mode][area] = row
                mask = np.zeros(lab.size, bool)
                mask[ids] = True
                net[mode, area] = mask.reshape(lab.shape)
            if mode == "integrated":
                audit_pixels(surfaces, lab, features, ref, info, tr)
            runtime[mode] = {
                "routing_s": info["routing_s"],
                "including_repeat_io_metrics_s": time.perf_counter() - tic,
                "cumulative_peak_working_set_bytes": peak_memory(),
            }
            print(mode, runtime[mode], flush=True)
    save("metrics.json", results)
    maps(surfaces, lab, boxes, net, tr)
    subprocess.run(
        [
            str(OGR),
            "-f",
            "GPKG",
            str(OUT / "drainage.gpkg"),
            "GeoJSONSeq:" + str(path),
            "-a_srs",
            "EPSG:32722",
            "-nln",
            "channels",
            "-nlt",
            "LINESTRING",
        ],
        check=True,
    )
    import sqlite3

    with sqlite3.connect((OUT / "drainage.gpkg").as_uri() + "?mode=ro&immutable=1", uri=True) as c:
        check(
            c.execute("select srs_id from gpkg_geometry_columns").fetchone() == (32722,),
            "vector CRS",
        )
        for mode in MODES:
            for area in AREAS:
                count = c.execute(
                    "select count(*) from channels where surface=? and area_m2=? and unit>0",
                    (mode, area),
                ).fetchone()[0]
                check(count == results[mode][area]["pooled"]["segments"], "vector count")
    status, gates = decide(results)
    decision = {
        "STATUS": status,
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "gates": gates,
        "exact_preservation": True,
        "valid_preserved": True,
        "deterministic": True,
        "boundary_dependency": boundary,
        "runtime": runtime,
        "seconds": time.perf_counter() - start,
        "peak_working_set_bytes": peak_memory(),
        "limitations": [
            "Untreated confluence",
            "Unmapped pool outlets",
            "OSM and Fathom not independent",
        ],
        "production_change": False,
        "training_steps": 0,
        "NEXT_STAGE": "DRAINAGE_ROUTING_REVIEW",
    }
    files = {k.name: sha(k) for k in OUT.iterdir() if k.is_file()}
    save("result_manifest.json", {"files": files, "decision": decision})
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(status, gates)


def verify_freeze():
    check(sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"], "freeze")
    check(auth() == read(OUT / "configuration.json")["inputs"], "input drift")


def verify():
    verify_freeze()
    m = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(read(OUT / "decision.json") == dict(m["decision"], RESULT_SHA256=digest), "decision")
    for k, v in m["files"].items():
        check(sha(OUT / k) == v, k)
    print("VERIFIED", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for fn in [freeze, run, verify]:
        modes.add_argument("--" + fn.__name__, action="store_const", const=fn, dest="action")
    parser.parse_args().action()
