"""Bounded hydrography requests and windowed I17 pilot."""

import datetime as dt
import json
import sqlite3
import subprocess
import sys
import time
import tracemalloc
from collections import Counter

import numpy as np
import rasterio
import shapely as sh
from pyproj import Transformer
from shapely.ops import split

sys.dont_write_bytecode = True
import evaluate_fathom_hydro_flattening as e  # noqa: E402
import fathom_hydro_flattening as h  # noqa: E402

read, sha, check = e.read, e.sha, e.check
OUT = e.BASE / "S02-I17-R1-HYDROGRAPHY-REAL-PILOT"
HEAD = "ba62aceb39825d5b77e8db9b898a775222ec6ca0"
PREV = "44a3077f769f9fe4c635d778cba8e2ed5249915dd9668a0498a4abee57a3f8ac"


def save(k, v):
    with (OUT / k).open("x", encoding="utf8") as s:
        json.dump(v, s, sort_keys=True, indent=2, allow_nan=False)


def auth():
    check(
        subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == HEAD
        and subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
        == "feature/hydrology-sr-v1.1",
        "baseline",
    )
    p = e.OUT
    m = read(p / "result_manifest.json")
    check(
        sha(p / "result_manifest.json") == PREV
        and read(p / "decision.json") == dict(m["decision"], RESULT_SHA256=PREV),
        "I17",
    )
    pins = {str(p / k): v for k, v in m["files"].items()}
    pins.update(read(p / "configuration.json")["inputs"])
    pins.update(read(p / "hydrography_review.json")["hashes"])
    for k, v in pins.items():
        check(sha(k) == v, k)
    return pins


def acquire(provider, url, params):
    import requests

    OUT.mkdir(exist_ok=True)
    index = len(list(OUT.glob(provider + "-*.json"))) + 1
    check(index <= 2 and provider in ("OSM", "IBGE", "ANA"), "attempt limit")
    tag = provider + "-" + str(index)
    data = {
        "provider": provider,
        "url": url,
        "params": params,
        "utc": dt.datetime.now(dt.UTC).isoformat(),
    }
    save(tag + ".json", data)
    try:
        res = requests.get(
            url,
            params=params,
            timeout=(10, 60),
            allow_redirects=False,
            headers={"User-Agent": "Fathom-I17-research-pilot/1.0"},
        )
        file = OUT / (tag + ".response")
        file.write_bytes(res.content)
        data.update(
            status=res.status_code, bytes=len(res.content), sha256=sha(file), preview=res.text[:220]
        )
    except requests.RequestException as exc:
        data["error"] = str(exc)
    save(tag + ".receipt", data)
    print(data)


def osm():
    acquire(
        "OSM",
        "https://overpass-api.de/api/interpreter",
        {
            "data": "[out:json][timeout:45][bbox:-27.27,-49.72,-27.15,-49.54];"
            '(wr[natural=water];wr[landuse=reservoir];nwr[waterway~"^(river'
            '|riverbank|dam|weir|waterfall|rapids|lock_gate)$"];);out geom;'
        },
    )


if __name__ == "__main__" and sys.argv[1:] == ["--osm"]:
    auth()
    osm()
if __name__ == "__main__" and sys.argv[1:] == ["--links"]:
    acquire(
        "OSM",
        "https://overpass-api.de/api/interpreter",
        {
            "data": "[out:json][timeout:45][bbox:-27.27,-49.72,-27.15,-49.54];"
            '(nwr[waterway][waterway!=river];nwr[man_made~"^(da'
            'm|weir|water_works|reservoir_covered|spillway)$"];'
            "nwr[water=canal];nwr[natural=waterfall];);out geom;"
        },
    )

TR = Transformer.from_crs(4326, 32722, always_xy=True)
FALLBACK = Transformer.from_crs(3857, 32722, always_xy=True)
ARMS = [660931279, 660935649, 355582774]
MAIN = [
    355582774,
    660782270,
    660993230,
    660993229,
    660776438,
    661007487,
    660776432,
    661008456,
    660776423,
    705813531,
]
PATHS = [[660933107, 660934157, ARMS[0]], [660945739, 660945746, ARMS[1]], MAIN]
# Complete OSM ways separated by at least one intervening segment, plus junction.
REACHES = [660945739, 660993230, 660776438, 660776432, 660776423]
POLYS = [939741, 4270863, 7946011]


def line(i):
    return sh.LineString([TR.transform(p["lon"], p["lat"]) for p in i["geometry"]])


def sources():
    result = {}
    for index in [1, 2]:
        p = OUT / f"OSM-{index}.response"
        check(sha(p) == read(OUT / f"OSM-{index}.receipt")["sha256"], "OSM receipt")
        response = read(p)
        check("remark" not in response and "ODbL" in response["osm3s"]["copyright"], "OSM metadata")
        result.update({(i["type"], i["id"]): i for i in response["elements"]})
    return result


def water_polygons(src):
    areas = []
    for k in POLYS:
        members = src["relation", k]["members"]
        rings = sh.MultiLineString([line(m) for m in members])
        poly = sh.build_area(rings)
        check(
            poly.is_valid
            and not poly.is_empty
            and abs(poly.boundary.length - rings.length) < 0.001,
            "open rings",
        )
        areas.append(poly)
    return sh.union_all(areas)


def split_reach(water, axis, cuts):
    area = water.intersection(axis.envelope.buffer(350))
    for cut in cuts:
        parts = split(area, cut)
        area = max(
            (p for p in parts.geoms if p.geom_type == "Polygon"),
            key=lambda p: p.intersection(axis).length,
        )
    check(
        area.is_valid and area.geom_type == "Polygon" and area.buffer(0.001).covers(axis),
        "axis outside mapped banks",
    )
    check(not area.intersects(axis.envelope.buffer(350).boundary), "incomplete banks")
    return area


def normal(segment, end):
    p = np.array(segment.coords[-1 if end else 0])
    v = np.array(segment.interpolate(-20 if end else 20).coords[0]) - p
    n = np.array([-v[1], v[0]]) / np.linalg.norm(v)
    return sh.LineString([p - 220 * n, p + 220 * n])


def junction_cuts(lines):
    origin = np.array(lines[-1].coords[0])
    vectors = []
    for i, segment in enumerate(lines):
        v = np.array(segment.interpolate(-25 if i < 2 else 25).coords[0]) - origin
        vectors.append(np.arctan2(v[1], v[0]) % (2 * np.pi))
    rays = {}
    order = np.argsort(vectors)
    for i, j in zip(order, np.roll(order, -1), strict=True):
        theta = vectors[i] + ((vectors[j] - vectors[i]) % (2 * np.pi)) / 2
        rays[frozenset([i, j])] = origin + 220 * np.array([np.cos(theta), np.sin(theta)])
    return [
        sh.LineString(
            [rays[frozenset([i, (i + 1) % 3])], origin, rays[frozenset([i, (i + 2) % 3])]]
        )
        for i in range(3)
    ]


def window(src, geom, margin=150):
    a, b, c, d = geom.bounds
    i, j = src.index(a - margin, d + margin)
    u, v = src.index(c + margin, b - margin)
    check(0 <= i < u < src.height and 0 <= j < v < src.width, "outside")
    win = rasterio.windows.Window(j, i, v - j + 1, u - i + 1)
    z = src.read(1, window=win).astype(float)
    transform = src.window_transform(win)
    return z, transform, (transform.c, transform.f)


def network():
    p = e.BASE / "drn_fathom_30m_t100.gpkg"
    tr = Transformer.from_crs(32722, 3857, always_xy=True)
    left, bottom, right, top = tr.transform_bounds(629000, 6985000, 644000, 6996000)
    with sqlite3.connect(p.as_uri() + "?mode=ro&immutable=1", uri=True) as c:
        rows = c.execute(
            "select fid,geom from drn_fathom_30m_t100 join "
            "rtree_drn_fathom_30m_t100_geom on fid=id wh"
            "ere minx<? and maxx>? and miny<? and maxy>?",
            (right, left, top, bottom),
        ).fetchall()
    net = {}
    for i, v in rows:
        off = 8 + [0, 32, 48, 48, 64][(v[3] >> 1) & 7]
        if len(v) < off + 41:
            continue
        g = sh.from_wkb(v[off:], on_invalid="ignore")
        if g is not None and g.is_valid and g.length > 0:
            net[i] = sh.transform(g, FALLBACK.transform, interleaved=False)
    return net, len(rows)


def orientation(b, axis, net):
    pts = sh.line_interpolate_point(axis, np.linspace(0.01, 0.99, 81), normalized=True)
    z = np.array([a[0] for a in b.sample(sh.get_coordinates(pts))])
    bins = np.nanmedian(z.reshape(9, 9), axis=1)
    nearby = [i for i, g in net.items() if g.distance(axis) <= 40]
    if not nearby:
        return {"aligned": 0.0, "matching": 0.0, "profile": bins.tolist()}
    geoms = [net[i] for i in nearby]
    distance, agree = [], []
    for pt in pts:
        g = min(geoms, key=pt.distance)
        distance.append(pt.distance(g))

        def tangent(segment, pt=pt):
            s = segment.project(pt)
            return np.array(segment.interpolate(min(segment.length, s + 15)).coords[0]) - np.array(
                segment.interpolate(max(0, s - 15)).coords[0]
            )

        if distance[-1] <= 40:
            agree.append(tangent(g) @ tangent(axis) > 0)
    return {
        "aligned": float(np.mean(np.array(distance) <= 40)),
        "matching": float(np.mean(agree)) if agree else 0.0,
        "profile": bins.tolist(),
        "nearby_ids": nearby,
    }


def topo(net):
    start = Counter(g.coords[0] for g in net.values())
    end = Counter(g.coords[-1] for g in net.values())
    return {
        "edges": len(net),
        "converging": sum(n >= 2 and start[k] == 1 for k, n in end.items()),
        "diverging": sum(n >= 2 and end[k] == 1 for k, n in start.items()),
    }


def axis_for(k, lines):
    segment = lines[k]
    # Inset submillimetre at end cuts for floating-point polygon coverage only.
    from shapely.ops import substring

    return substring(segment, 0.0001, segment.length - 0.0001)


def encode_unit(unit):
    return {
        "name": unit.name,
        "kind": unit.kind,
        "polygon": unit.polygon.wkb_hex,
        "axis": unit.line.wkb_hex if unit.line is not None else None,
        "start": unit.start,
        "end": unit.end,
    }


def profile_check(path, lines, proof, src):
    nodes = [src["way", k]["nodes"] for k in path]
    check(all(a[-1] == b[0] for a, b in zip(nodes, nodes[1:], strict=False)), "broken path")
    z = np.concatenate([proof[k]["profile"] for k in path])
    return {
        "ways": path,
        "drop_m": float(np.median(z[:6]) - np.median(z[-6])),
        "length_m": sum(lines[k].length for k in path),
    }


def plan():
    pins = auth()
    pins[__file__] = sha(__file__)
    src = sources()
    previous = e.read(e.OUT / "inventory.json")
    overlap = [i for i in previous["layers"] if i["overlap"]]
    check(len(overlap) == 10, "inventory drift")
    for name in ("OSM-1", "OSM-2"):
        for suffix in [".response", ".json", ".receipt"]:
            p = OUT / (name + suffix)
            pins[str(p)] = sha(p)
    save(
        "authentication.json",
        {
            "inputs": pins,
            "head": HEAD,
            "previous": PREV,
            "layers": overlap,
            "local": "Tile indexes, navigation lines, geometry"
            "-only drainage, noflow rasters. No banks.",
            "sentinel": "No overlapping local Sentinel cache or B02/B03/B04/B08 TIFFs identified",
            "osm": "OpenStreetMap contributors, ODbL. Longitude/latitude EPSG:4326 to EPSG:32722.",
            "provenance": "https://www.openstreetmap.org/copyright",
            "snapshots": [read(OUT / f"OSM-{i}.response")["osm3s"] for i in [1, 2]],
        },
    )
    lines = {k: line(src["way", k]) for path in PATHS for k in path}
    water = water_polygons(src)
    jcuts = junction_cuts([lines[k] for k in ARMS])
    net, n = network()
    graph = topo(net)
    with rasterio.open(e.OUT / "B0.tif") as b:
        check(
            b.shape == (22517, 30034) and b.crs.to_epsg() == 32722 and b.res == (10.0, 10.0), "B0"
        )
        proof = {k: orientation(b, segment, net) for k, segment in lines.items()}
    paths = [profile_check(path, lines, proof, src) for path in PATHS]
    node = [src["way", k]["nodes"][-1 if k != ARMS[2] else 0] for k in ARMS]
    check(len(set(node)) == 1, "confluence node")
    falls = [
        sh.Point(*TR.transform(v["lon"], v["lat"]))
        for (kind, _), v in src.items()
        if kind == "node"
    ]
    hazards = sh.union_all(falls)
    rejected = {}
    groups = {}
    for k in ARMS + REACHES:
        site = "junction" if k in ARMS else str(k)
        direction = proof[k]
        path = next(item for item in paths if k in item["ways"])
        if not (
            direction["aligned"] >= 0.8
            and direction["matching"] >= 0.9
            and path["drop_m"] > 0.1
            and direction["profile"][-1] <= direction["profile"][0] + 0.1
        ):
            rejected[str(k)] = "ambiguous inferred direction"
            continue
        segment = lines[k]
        cuts = [normal(segment, False), normal(segment, True)]
        if k in ARMS:
            cuts[int(k != ARMS[2])] = jcuts[ARMS.index(k)]
        try:
            poly = split_reach(water, segment, cuts)
            axis = axis_for(k, lines)
            check(
                poly.covers(axis) and poly.distance(hazards) > 60,
                "uncertain extent or discontinuity",
            )
        except ValueError as exc:
            rejected[str(k)] = str(exc)
            continue
        u = h.Unit(
            str(k),
            "river",
            poly,
            True,
            axis,
            True,
            "J" if k == ARMS[2] else "",
            "J" if k in ARMS[:2] else "",
        )
        groups.setdefault(site, []).append(encode_unit(u))
    if len(groups.get("junction", [])) != 3:
        for row in groups.pop("junction", []):
            rejected[row["name"]] = "incomplete junction"
    for (kind, k), i in src.items():
        if kind != "way" or i["tags"].get("water") not in ("lake", "reservoir"):
            continue
        p = sh.Polygon(line(i))
        if k in [445084917, 445085180]:
            rejected[str(k)] = (
                "stream 445085181 connects pools against B0 profile, outlets ambiguous"
            )
        elif not line(i).is_closed or not p.is_valid or p.distance(hazards) < 60:
            rejected[str(k)] = "boundary or structure ambiguity"
        else:
            groups[str(k)] = [encode_unit(h.Unit(str(k), i["tags"]["water"], p, True))]
    save(
        "direction.json",
        {
            "inference": "Not documented. OSM digitization and directed node topology, "
            "9 medians of 9 B0 samples per axis and directed"
            " local Fathom nearest-segment tangent agreement.",
            "criteria": ">=80% within 40 m, >=90% agree, context"
            "ual drop >0.1 m, local net rise <=0.1 m",
            "raw_network_rows": n,
            "graph": graph,
            "paths": paths,
            "node": node[0],
            "axes": proof,
        },
    )
    save(
        "features.json",
        {
            "groups": groups,
            "rejected": rejected,
            "relations": POLYS,
            "geometry": "WKB hex EPSG:32722",
            "selection": "Full mapped ways bounded by normal cross-se"
            "ctions. Separate nonadjacent mainstem ways. "
            "Bisectors partition the common junction within the "
            "mapped banks. All tagged lakes/reservoirs screened.",
            "interface": "No mapped contact of the selected rivers wit"
            "h a reservoir. Unknown pool outlets unscored.",
        },
    )
    save(
        "configuration.json",
        {
            "frozen_I17": h.CONFIG,
            "context_m": 150,
            "phase_check": [128, 7],
            "vertical_m": [-800, 800],
            "tolerance_m": 1e-8,
            "orientation": "inferred only",
            "guard": "Exclude other mapped water from bank sample"
            "s. Outlet proxy is the downstream terminal "
            "axis cell. Also score connection through 25 to"
            " 40 m of unchanged receiving water separately.",
            "gate": "No new strict pit or lost outlet connection, no"
            " change off authorized support or to validity. "
            "Deterministic, translation equivariant, partition in"
            "variant. Full coverage including confluence for PASS.",
        },
    )
    save(
        "freeze.json",
        {
            name: sha(OUT / name)
            for name in [
                "features.json",
                "configuration.json",
                "direction.json",
                "authentication.json",
            ]
        },
    )
    print(groups.keys(), rejected, paths, flush=True)


def decode(row):
    axis = sh.from_wkb(row["axis"]) if row["axis"] else None
    return h.Unit(
        row["name"],
        row["kind"],
        sh.from_wkb(row["polygon"]),
        True,
        axis,
        axis is not None,
        row["start"],
        row["end"],
    )


def write(name, a, tr):
    with rasterio.open(
        OUT / (name + ".tif"),
        "w",
        driver="GTiff",
        crs=32722,
        transform=tr,
        count=1,
        width=a.shape[1],
        height=a.shape[0],
        dtype=a.dtype,
        compress="deflate",
        nodata=np.nan if a.dtype.kind == "f" else None,
    ) as s:
        s.write(a, 1)


def channel(z, mask):
    from scipy.ndimage import minimum_filter

    neighbor = h.D8.copy()
    neighbor[1, 1] = False
    return mask & (
        z
        < minimum_filter(
            np.where(mask, z, np.inf), footprint=neighbor, mode="constant", cval=np.inf
        )
    )


def cuts(z, u, idx, x, y):
    n = int(idx.max() + 1)
    stats = []
    series = []
    for i in range(n):
        s = (i + 0.5) * u.line.length / n
        p = u.line.interpolate(s)
        q = u.line.interpolate(s + 1)
        r = u.line.interpolate(s - 1)
        vx, vy = q.x - r.x, q.y - r.y
        length = np.hypot(vx, vy)
        yy, xx = np.where(idx == i)
        along = ((x[yy, xx] - p.x) * vx + (y[yy, xx] - p.y) * vy) / length
        offset = ((y[yy, xx] - p.y) * vx - (x[yy, xx] - p.x) * vy) / length
        cross = sorted(
            [
                [float(d), float(z[j, k])]
                for j, k, d, t in zip(yy, xx, offset, along, strict=True)
                if -5 <= t < 5
            ]
        )
        if len(cross) >= 2:
            stats.append(float(np.std([v for _, v in cross])))
        series.append({"m": s, "median_m": float(np.median(z[yy, xx])), "cross_section": cross})
    return {
        "reversals": int((np.diff([v["median_m"] for v in series]) > 1e-9).sum()),
        "transverse_std_m": float(np.mean(stats)) if stats else None,
        "sections": len(stats),
    }, series


def changes(z, a, mask):
    vals = np.abs(a[mask] - z[mask])
    d = vals[vals > 0]
    return {
        "n": int(vals.size),
        "changed_m2": 100 * len(d),
        "mean_m": float(d.mean()) if d.size else 0.0,
        "max_m": float(d.max()) if d.size else 0.0,
    }


def outlet_context(geom, water, axis, b, x, y):
    # Diagnostic only. Continue into mapped receiving water, never modify that continuation.
    p = axis.interpolate(axis.length)
    q = axis.interpolate(-20)
    dx, dy = p.x - q.x, p.y - q.y
    along = ((x - p.x) * dx + (y - p.y) * dy) / np.hypot(dx, dy)
    distance = np.hypot(x - p.x, y - p.y)
    patch = water & ~geom & (along > 0) & (along <= 40) & (distance < 80) & np.isfinite(b)
    return patch, patch & (along > 25)


def site_eval(key, units, b, water):
    geom = sh.union_all([u.polygon for u in units])
    z, tr, origin = window(b, geom)
    x, y = h.coords(z.shape, origin)
    river = units[0].kind == "river"
    mask = sh.contains_xy(geom, x, y) & np.isfinite(z)
    allowed = mask.copy()
    # Other water is not a bank. Suppress only its use as a sample, not its B0 elevation.
    local = water.intersection(geom.envelope.buffer(180))
    mapped = sh.contains_xy(local, x, y)
    protected = mapped & ~mask
    outlets = np.zeros_like(mask)
    patch = outlets.copy()
    exit_band = outlets.copy()
    if river:
        tail = next(u for u in units if not u.end)
        p = tail.line.interpolate(tail.line.length)
        dist = np.where(
            sh.contains_xy(tail.polygon, x, y) & mask, np.hypot(x - p.x, y - p.y), np.inf
        )
        check(dist.min() < 15, "no valid downstream endpoint")
        outlets.flat[dist.argmin()] = True
        patch, exit_band = outlet_context(mask, mapped, tail.line, z, x, y)
    baseline = h.connected(z, mask | patch, exit_band)
    inside = h.connected(z, mask, outlets)
    pit = channel(z, mask | patch)
    write(key + "_B0", z, tr)
    write(key + "_water", mask.astype("uint8"), tr)
    write(key + "_outlet", (outlets.astype("uint8") + 2 * exit_band), tr)
    args = (units, origin, protected, outlets)
    records = {}
    profiles = {}
    for mode in ("river", "lake", "integrated"):
        tracemalloc.start()
        start = time.perf_counter()
        a, d = h.flatten(z, *args, mode)
        elapsed = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        if mode == "integrated":
            replay = h.flatten(z, *args, mode)[0]
            part = h.flatten(z, *args, mode, partition=7)[0]
            shift = max(
                float(np.nanmax(np.abs(h.flatten(z + c, *args, mode)[0] - c - a)))
                for c in (-800, 800)
            )
        active = river == (mode == "river") or mode == "integrated"
        permitted = np.zeros_like(mask)
        for k in d["applied"]:
            permitted |= d["masks"][k] & mask
        exact = np.array_equal(z[~permitted], a[~permitted], equal_nan=True)
        valid = np.array_equal(np.isfinite(z), np.isfinite(a))
        after = h.connected(a, mask | patch, exit_band)
        internal = h.connected(a, mask, outlets)
        new = channel(a, mask | patch) & ~pit
        write(key + "_" + mode, a, tr)
        write(key + "_delta_" + mode, a - z, tr)
        features = {}
        for u in units:
            k = u.name
            m = d["masks"][k] & allowed
            flags = {
                "authorized_preserved": exact,
                "valid_preserved": valid,
                "no_new_pit": not bool((m & new).any()),
            }
            row = {
                "modification": changes(z, a, m),
                "applied": k in d["applied"],
                "requested": active,
                "abstention": d["abstained"].get(k),
                "new_pits": int((m & new).sum()),
            }
            if river:
                row.update(
                    connected_before=int((inside & m).sum()),
                    connected_after=int((internal & m).sum()),
                    lost=int((m & inside & ~internal).sum()),
                    external_before=int((m & baseline).sum()),
                    external_after=int((m & after).sum()),
                    external_lost=int((m & baseline & ~after).sum()),
                )
                flags.update(no_lost_path=row["lost"] == 0 and row["external_lost"] == 0)
                if k not in d["stations"]:
                    idx = np.full(z.shape, -1, int)
                    idx[m] = h.station(u, x[m], y[m], int(u.line.length // h.CONFIG["station_m"]))
                    d["stations"][k] = idx
                if k in d["stations"]:
                    for label, terrain in [("B0", z), (mode, a)]:
                        row[label], series = cuts(terrain, u, d["stations"][k], x, y)
                        profiles.setdefault(k, {})[label] = series
                    flags.update(
                        profile=row[mode]["reversals"] == 0
                        and row[mode]["sections"] > 0
                        and row[mode]["transverse_std_m"] <= 1e-8
                    )
            else:
                row.update(B0_std_m=float(z[m].std()), std_m=float(a[m].std()), outlet="NOT_MAPPED")
                flags.update(level=row["std_m"] <= 1e-8)
            if mode == "integrated":
                flags.update(
                    deterministic=np.array_equal(a, replay, equal_nan=True),
                    partition=np.array_equal(a, part, equal_nan=True),
                    equivariance=shift <= 1e-8,
                )
                row["shift_error_m"] = shift
                write(key + "_" + k + "_mask", m.astype("uint8"), tr)
            row["gates"] = flags
            features[k] = row
        records[mode] = {"features": features, "elapsed_s": elapsed, "traced_peak_bytes": peak}
    save(key + "_profiles_and_cross_sections.json", profiles)
    save(key + "_metrics.json", records)
    print(key, [(k, i["applied"], i["abstention"]) for k, i in features.items()], flush=True)
    return records


def classify(rows, arms):
    applied = {k: v for k, v in rows.items() if v["applied"]}
    if not applied or any(not all(row["gates"].values()) for row in applied.values()):
        return "REJECT_REAL_PILOT"
    rivers = sum("connected_after" in row for row in applied.values())
    if rivers >= 3 and len(applied) - rivers >= 2 and all(k in applied for k in arms):
        return "PASS_REAL_PILOT"
    return "PARTIAL_REAL_PILOT"


def sealed():
    auth()
    for name, digest in read(OUT / "freeze.json").items():
        check(sha(OUT / name) == digest, name)
    for path, digest in read(OUT / "authentication.json")["inputs"].items():
        check(sha(path) == digest, path)


def run():
    sealed()
    check(read(OUT / "configuration.json")["frozen_I17"] == h.CONFIG, "policy")
    plan = read(OUT / "features.json")
    water = water_polygons(sources())
    rows = {}
    with rasterio.open(e.OUT / "B0.tif") as b:
        for key, units in plan["groups"].items():
            record = site_eval(key, [decode(u) for u in units], b, water)
            rows.update(record["integrated"]["features"])
    applied = [k for k, v in rows.items() if v["applied"]]
    abstained = {k: v["abstention"] for k, v in rows.items() if not v["applied"]}
    failures = {k: [name for name, ok in rows[k]["gates"].items() if not ok] for k in applied}
    status = classify(rows, [str(k) for k in ARMS])
    decision = {
        "STATUS": status,
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "FREEZE_SHA256": sha(OUT / "freeze.json"),
        "applied": applied,
        "preexcluded": plan["rejected"],
        "abstained": abstained,
        "failed_gates": failures,
        "abstention_fraction": len(abstained) / len(rows),
        "abstention_area_fraction": sum(
            v["modification"]["n"] for v in rows.values() if not v["applied"]
        )
        / sum(v["modification"]["n"] for v in rows.values()),
        "absolute_accuracy": "NOT_TESTED",
        "independent_validation": False,
        "operational_approval": False,
        "production_change": False,
        "training_steps": 0,
        "NEXT_STAGE": "PILOT_REVIEW",
    }
    save("metrics.json", rows)
    files = {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}
    save(
        "result_manifest.json",
        {
            "files": files,
            "decision": decision,
            "script": sha(__file__),
            "tests": sha(e.ROOT / "tests/unit/test_fathom_hydro_pilot.py"),
        },
    )
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(read(OUT / "decision.json"))


def verify():
    sealed()
    manifest = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(
        read(OUT / "decision.json") == dict(manifest["decision"], RESULT_SHA256=digest), "decision"
    )
    check(
        sha(__file__) == manifest["script"]
        and sha(e.ROOT / "tests/unit/test_fathom_hydro_pilot.py") == manifest["tests"],
        "code",
    )
    for name, d in manifest["files"].items():
        check(sha(OUT / name) == d, name)
    print("VERIFIED", digest)


if __name__ == "__main__":
    if sys.argv[1:] == ["--freeze"]:
        plan()
    elif sys.argv[1:] == ["--evaluate"]:
        run()
    elif sys.argv[1:] == ["--verify"]:
        verify()
