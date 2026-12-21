"""Offline inventory, controlled synthetic comparisons and Fathom B0 preparation."""

import argparse
import hashlib
import json
import re
import sqlite3
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BASE = Path("D:/teste_fathom_SR")
OUT = BASE / "S02-I17-FATHOM-HYDRO-FLATTENING"
DEM = BASE / "insumos/mosaico_fathom_30m_3857.tif"
PREVIOUS = BASE / "S02-I16A-M3-HYBRID-CONDITIONING"
HEAD = "b8125da8ffc5cc2e3fb1b68ac896e947663daaf2"
HASH = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
PREV = "9a26cf3c39f49a9228a747530e56eec47508c2f88c71cb5881b866f342ff2a70"


def sha(p):
    with Path(p).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(p):
    return json.loads(Path(p).read_bytes())


def save(name, obj):
    with (OUT / name).open("x", encoding="utf8") as stream:
        json.dump(obj, stream, sort_keys=True, indent=2, allow_nan=False)


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "baseline",
    )
    seal = PREVIOUS / "result_manifest.json"
    check(
        sha(seal) == PREV
        and read(PREVIOUS / "decision.json") == dict(read(seal)["decision"], RESULT_SHA256=PREV),
        "hybrid",
    )
    check(sha(DEM) == HASH, "Fathom")
    return {
        str(p): sha(p) for p in [seal, PREVIOUS / "decision.json", DEM, Path(str(DEM) + ".aux.xml")]
    }


def inventory():
    from functools import lru_cache

    import rasterio
    from pyproj import CRS, Transformer

    auth()
    with rasterio.open(DEM) as ds:
        target = ds.bounds

    @lru_cache(None)
    def transformer(crs):
        return Transformer.from_crs(CRS.from_user_input(crs), 3857, always_xy=True)

    entries = []

    def add(path, name, kind, crs, box):
        row = {"path": str(path), "layer": name, "geometry": kind, "overlap": None}
        entries.append(row)
        try:
            tr = transformer(crs)
            row["crs"] = tr.source_crs.to_string()
            x, y, xmax, ymax = tr.transform_bounds(*box, errcheck=True)
            row["extent_3857"] = [x, y, xmax, ymax]
            row["overlap"] = bool(
                x < target.right and target.left < xmax and y < target.top and target.bottom < ymax
            )
        except Exception as e:
            row["error"] = str(e)[:120]

    pattern = re.compile(
        r"hidro|hydro|water|agua|dren|barrag|trecho|river|lake|reserv|flow|hid_|drn_|massa|curso|lag[oa]|ottob|bacia|bho[0-9_]|ana_"
    )
    names = subprocess.run(
        [
            "rg",
            "--files",
            "-i",
            "-g",
            "*.shp",
            "-g",
            "*.gpkg",
            "-g",
            "*.fgb",
            "-g",
            "*.geojson",
            "-g",
            "*.tif",
            "-g",
            "*.zip",
            "-g",
            "*.gdbtable",
            "D:/",
            str(ROOT),
        ],
        capture_output=True,
        encoding="utf8",
        errors="replace",
    )
    skipped = []
    for file in sorted(names.stdout.splitlines()):
        path = Path(file)
        ext = path.suffix.lower()
        try:
            if ext == ".gpkg":
                with sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
                    sql = """select g.table_name,g.geometry_type_name,s.definition,
                    c.min_x,c.min_y,c.max_x,c.max_y from gpkg_geometry_columns g
                    join gpkg_contents c using(table_name)
                    join gpkg_spatial_ref_sys s on g.srs_id=s.srs_id"""
                    for name, kind, crs, *box in conn.execute(sql):
                        if (
                            pattern.search(name.lower())
                            or path.is_relative_to(BASE)
                            or path.name.lower() == "fathom.gpkg"
                        ):
                            add(path, name, kind, crs, box)
            elif ext == ".gdbtable":
                if pattern.search(path.parent.name.lower()):
                    skipped.append(str(path.parent))
            elif pattern.search(path.stem.lower()):
                if ext == ".shp":
                    with path.open("rb") as src:
                        src.seek(32)
                        kind, *box = struct.unpack("<i4d", src.read(36))
                    prj = path.with_suffix(".prj")
                    add(
                        path,
                        path.stem,
                        kind,
                        prj.read_text(errors="replace") if prj.exists() else None,
                        box,
                    )

                elif ext == ".tif":
                    with rasterio.open(path) as src:
                        add(path, path.stem, "raster", str(src.crs), list(src.bounds))
                else:
                    skipped.append(str(path))
        except Exception as e:
            skipped.append(str(path) + " " + str(e)[:90])
    return {
        "layers": entries,
        "uninspected": sorted(set(skipped)),
        "search": names.args,
        "name_pattern": pattern.pattern,
        "errors": names.stderr[:800],
        "extent_3857": list(target),
    }


def build_baseline():
    import math

    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    from scipy.ndimage import map_coordinates

    from fathom_values import SCALE_CONTRACT, FathomValues, convert_fathom_raw_to_meters

    pins = auth()
    OUT.mkdir()
    started = time.perf_counter()
    save("inventory.json", inventory())
    crs = 32722
    with rasterio.open(DEM) as src:
        left, bottom, right, top = transform_bounds(src.crs, crs, *src.bounds, densify_pts=512)
        origin_x = 10 * math.floor(left / 10)
        origin_y = 10 * math.ceil(top / 10)
        w, h = math.ceil((right - origin_x) / 10), math.ceil((origin_y - bottom) / 10)
        transform = rasterio.transform.from_origin(origin_x, origin_y, 10, 10)
        inverse = Transformer.from_crs(crs, src.crs, always_xy=True)
        data = np.empty(src.shape, np.float32)
        for row in range(0, src.height, 256):
            win = rasterio.windows.Window(0, row, src.width, min(src.height - row, 256))
            a = src.read(1, window=win)
            mask = src.read_masks(1, window=win) > 0
            data[row : row + len(a)] = convert_fathom_raw_to_meters(
                FathomValues(a, mask), nodata=src.nodata, scales=src.scales, offsets=src.offsets
            ).values
        valid = np.isfinite(data).astype(np.uint8)
        data[valid == 0] = 0
        meta = {
            "driver": "GTiff",
            "crs": crs,
            "width": w,
            "height": h,
            "count": 1,
            "transform": transform,
            "tiled": True,
            "blockxsize": 512,
            "blockysize": 512,
            "compress": "deflate",
            "BIGTIFF": "YES",
            "zlevel": 2,
        }
        total = 0
        with (
            rasterio.open(
                OUT / "B0.tif", "w", **meta, dtype="float32", nodata=np.nan, predictor=3
            ) as dst,
            rasterio.open(OUT / "B0_valid.tif", "w", **meta, dtype="uint8") as support,
        ):
            for _, win in dst.block_windows():
                i, j = win.toslices()
                yy, xx = np.mgrid[i, j]
                x, y = inverse.transform(origin_x + (xx + 0.5) * 10, origin_y - (yy + 0.5) * 10)
                x, y = ~src.transform * (x, y)
                coords = [y - 0.5, x - 0.5]
                ok = (
                    map_coordinates(valid, coords, order=1, mode="constant", output=np.float64)
                    >= 1.0 - 1e-12
                )
                z = map_coordinates(data, coords, order=1, mode="constant")
                z[~ok] = np.nan
                dst.write(z, 1, window=win)
                support.write(ok.astype(np.uint8), 1, window=win)
                total += int(ok.sum())
    save(
        "baseline.json",
        {
            "inputs": pins,
            "grid": [h, w],
            "affine": list(transform),
            "epsg": crs,
            "conversion": SCALE_CONTRACT,
            "valid": total,
            "source_valid": int(valid.sum()),
            "interpolation": "inverse centres, bilinear support >= 1-1e-12, no extrapolation",
            "seconds": time.perf_counter() - started,
        },
    )


def scene():
    import numpy as np
    from shapely.geometry import LineString, Polygon, box

    import fathom_hydro_flattening as h

    shape = (80, 110)
    origin = (0, 800)
    x, y = h.coords(shape, origin)
    z = 106 - 0.005 * x + 0.22 * np.sin(x / 19) + 0.14 * np.cos(y / 8)
    z[y < 220] = np.where(x[y < 220] < 350, 95.0, 89.0) + 0.12 * np.cos(y[y < 220] / 7)
    lake = Polygon(box(760, 510, 1030, 690).exterior, [box(840, 570, 890, 610).exterior])
    z[(x > 760) & (y > 500)] = 102.2 + 0.1 * np.cos(y[(x > 760) & (y > 500)] / 7)

    def reach(k, poly, line, a="", b=""):
        return h.Unit(k, "river", poly, True, LineString(line), True, a, b)

    xx = np.arange(40, 1001, 10)
    yy = 355 + 35 * np.sin(xx / 110)
    width = 45 + 9 * np.cos(xx / 80)
    bend = Polygon(
        list(zip(xx, yy + width, strict=False))
        + list(zip(xx[::-1], (yy - width)[::-1], strict=False))
    )
    units = [
        reach("north", box(40, 610, 400, 650), [(40, 630), (400, 630)], b="join"),
        reach("south", box(40, 550, 400, 590), [(40, 570), (400, 570)], b="join"),
        reach("main", box(400, 550, 760, 650), [(400, 600), (760, 600)], "join", "mouth"),
        h.Unit("island_lake", "lake", lake, True, node="mouth"),
        reach("bend", bend, list(zip(xx, yy, strict=False))),
        h.Unit("upper", "reservoir", box(50, 40, 360, 200), True),
        h.Unit("lower", "reservoir", box(360, 40, 650, 200), True),
        h.Unit(
            "unknown", "river", box(760, 50, 920, 110), True, LineString([(760, 80), (920, 80)])
        ),
    ]
    z[64, 14] = np.nan
    protected = ((x == 355) & (y < 200)) | ((x == 1035) & (y == 595))
    outlets = (
        ((x == 1025) & (y == 595))
        | ((x == 995) & (np.abs(y - yy[-1]) < 25))
        | ((x == 345) & (y == 125))
    )
    return z, units, origin, protected, outlets


def evidence():
    import zipfile
    from collections import Counter

    inv = read(OUT / "inventory.json")
    records = []
    hashes = {}
    for row in inv["layers"]:
        if row["overlap"] is False:
            continue
        p = Path(row["path"])
        if str(p) not in hashes:
            hashes[str(p)] = sha(p)
        name = row["layer"]
        record = {"path": str(p), "layer": name}
        if p.suffix.lower() == ".gpkg":
            table = '"' + name.replace('"', '""') + '"'
            with sqlite3.connect(p.as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
                record["rows"] = conn.execute("select count(*) from " + table).fetchone()[0]
                record["fields"] = [c[1] for c in conn.execute("pragma table_info(" + table + ")")]
        records.append(record)
    archives = {}
    for file in inv["uninspected"]:
        if file.lower().endswith(".zip"):
            with zipfile.ZipFile(file) as archive:
                archives[file] = [
                    n
                    for n in archive.namelist()
                    if n.lower().endswith((".shp", ".gpkg", ".tif", ".geojson"))
                ]
    save(
        "hydrography_review.json",
        {
            "hashes": hashes,
            "layers": records,
            "archives": archives,
            "counts": dict(Counter(str(row["overlap"]) for row in inv["layers"])),
            "provenance": "Local drn_* geometry only. No verified direction. "
            "Hidrovias is linear. Tile boxes and noflow masks lack banks. "
            "EDGV templates lack water records. No local bank evidence in reviewed ZIPs.",
        },
    )


def write_raster(name, a, origin):
    import numpy as np
    import rasterio

    # Synthetic coordinates have no real-world CRS.
    with rasterio.open(
        OUT / (name + ".tif"),
        "w",
        driver="GTiff",
        dtype=a.dtype,
        count=1,
        width=a.shape[1],
        height=a.shape[0],
        transform=rasterio.transform.from_origin(*origin, 10, 10),
        nodata=np.nan if a.dtype.kind == "f" else None,
        compress="deflate",
    ) as ds:
        ds.write(a, 1)
        ds.update_tags(domain="SYNTHETIC_ONLY")


def synthetic():
    import tracemalloc

    import numpy as np
    from scipy.ndimage import minimum_filter

    import fathom_hydro_flattening as h

    z, units, origin, protected, outlets = scene()
    valid = np.isfinite(z)
    results = {}
    profiles = {}
    sections = {}
    for mode in ("B0", "river", "lake", "integrated"):
        tracemalloc.start()
        start = time.perf_counter()
        a, d = h.flatten(
            z, units, origin, protected, outlets, "integrated" if mode == "B0" else mode
        )
        if mode == "B0":
            a = z.copy()
        elapsed = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        approved = d["water"] & valid & ~protected
        changed = valid & (a != z)
        check(
            not (changed & ~approved).any() and np.array_equal(np.isfinite(a), valid),
            "preservation",
        )
        water = approved & ~d["masks"]["unknown"]
        before = h.connected(z, water, outlets)
        after = h.connected(a, water, outlets)

        def pit(src, water=water):
            neighbors = np.ones((3, 3), bool)
            neighbors[1, 1] = False
            return water & (src < minimum_filter(np.where(water, src, np.inf), footprint=neighbors))

        delta = np.abs(a - z)[changed]
        applied = [] if mode == "B0" else d["applied"]
        abstained = {} if mode == "B0" else d["abstained"]
        stats = {
            "applied": applied,
            "abstained": abstained,
            "valid_water_pixels": int(approved.sum()),
            "abstained_pixels": sum(int((d["masks"][k] & approved).sum()) for k in abstained),
            "changed_m2": int(changed.sum()) * 100,
            "mean_changed_m": float(delta.mean()) if delta.size else 0.0,
            "max_changed_m": float(delta.max()) if delta.size else 0.0,
            "outside_changes": 0,
            "flat_aware_exit_pixels": int(after.sum()),
            "lost_outlet_paths": int((before & ~after).sum()),
            "new_strict_pits": int((pit(a) & ~pit(z)).sum()),
            "elapsed_s": elapsed if mode != "B0" else None,
            "peak_traced_bytes": peak if mode != "B0" else None,
            "rivers": {},
            "lakes": {},
        }
        profiles[mode] = {}
        sections[mode] = {}
        for u in units:
            k = u.name
            if k not in d["stations"]:
                continue
            idx = d["stations"][k]
            if u.kind == "river":
                series = [a[idx == i] for i in range(int(idx.max()) + 1)]
                values = np.array([np.median(s) for s in series])
                profiles[mode][k] = {
                    "chainage_m": (
                        (np.arange(len(series)) + 0.5) * u.line.length / len(series)
                    ).tolist(),
                    "z_m": values.tolist(),
                }
                # One transverse pixel-centre swath per station, ordered by signed offset.
                x, y = h.coords(a.shape, origin)
                cuts = []
                for n, dist in enumerate(profiles[mode][k]["chainage_m"]):
                    mid = u.line.interpolate(dist)
                    left = u.line.interpolate(dist - 1)
                    right = u.line.interpolate(dist + 1)
                    vx, vy = right.x - left.x, right.y - left.y
                    length = np.hypot(vx, vy)
                    cross = ((y - mid.y) * vx - (x - mid.x) * vy) / length
                    along = ((x - mid.x) * vx + (y - mid.y) * vy) / length
                    rr, cc = np.where((idx == n) & (along >= -5) & (along < 5))
                    check(len(rr) >= 2, "unsupported section")
                    cuts.append(
                        [
                            {
                                "row": int(i),
                                "col": int(j),
                                "offset_m": float(cross[i, j]),
                                "z": float(a[i, j]),
                            }
                            for i, j in sorted(
                                zip(rr, cc, strict=True),
                                key=lambda pair, offset=cross: offset[pair],
                            )
                        ]
                    )
                stats["rivers"][k] = {
                    "reversals": int((np.diff(values) > 0).sum()),
                    "mean_transverse_std_m": float(
                        np.mean([np.std([p["z"] for p in cut]) for cut in cuts])
                    ),
                }
                sections[mode][k] = cuts
            else:
                stats["lakes"][k] = {
                    "std_m": float(a[idx == 0].std()),
                    "level_m": float(np.median(a[idx == 0])),
                }
        results[mode] = stats
        write_raster("synthetic_" + mode, a, origin)
        if mode != "B0":
            write_raster("synthetic_delta_" + mode, a - z, origin)
            write_raster("synthetic_changed_" + mode, changed.astype("uint8"), origin)
        else:
            for k, mask in dict(
                d["masks"], protected=protected, outlets=outlets, valid=valid, water=d["water"]
            ).items():
                write_raster("synthetic_mask_" + k, mask.astype("uint8"), origin)
    save("profiles.json", profiles)
    save("cross_sections.json", sections)
    save("metrics.json", results)
    return results


def run():
    import fathom_hydro_flattening as h

    pins = auth()
    check(read(OUT / "baseline.json")["inputs"] == pins, "source drift")
    evidence()
    for path in [
        Path(__file__),
        Path(h.__file__),
        ROOT / "scripts/fathom_values.py",
        ROOT / "tests/unit/test_fathom_hydro_flattening.py",
    ]:
        pins[str(path)] = sha(path)
    save(
        "configuration.json",
        {
            "policy": h.CONFIG,
            "inputs": pins,
            "mode": "SYNTHETIC_ONLY",
            "interfaces": "shared endpoint anchors, reject uphill water interfaces",
            "safeguard": "rollback on lost exits, preserve NoData and structures",
        },
    )
    digest = sha(OUT / "configuration.json")
    stats = synthetic()
    full = stats["integrated"]
    check(
        len(full["applied"]) == 7 and not full["lost_outlet_paths"] and not full["new_strict_pits"],
        "synthetic safety",
    )
    decision = {
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "FATHOM_SHA256": HASH,
        "CONFIG_SHA256": digest,
        "IMPLEMENTATION": "EXPERIMENTAL",
        "SYNTHETIC_VALIDATION": "PASS",
        "REAL_EVALUATION": "BLOCKED_REAL_EVALUATION",
        "OPERATIONAL_APPROVAL": False,
        "MISSING": [
            "Verified double-bank polygons and directed axes with junction topology",
            "Lake/reservoir polygons with islands, hydraulic unit identities and interfaces",
            "Verified outlets, dam, waterfall and barrier locations or documented absence",
        ],
        "ABSOLUTE_VERTICAL_ACCURACY": "NOT_ASSESSED",
        "TRAINING_STEPS": 0,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "AUTHENTICATE_LOCAL_HYDROGRAPHY",
    }
    files = {f.name: sha(f) for f in OUT.iterdir() if f.is_file()}
    save("result_manifest.json", {"files": files, "decision": decision})
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))


def verify():
    auth()
    manifest = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(
        read(OUT / "decision.json") == dict(manifest["decision"], RESULT_SHA256=digest), "decision"
    )
    for k, v in manifest["files"].items():
        check(sha(OUT / k) == v, k)
    for k, v in {
        **read(OUT / "configuration.json")["inputs"],
        **read(OUT / "hydrography_review.json")["hashes"],
    }.items():
        check(sha(k) == v, k)
    print("VERIFIED", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    for name, fn in [("baseline", build_baseline), ("run", run), ("verify", verify)]:
        group.add_argument("--" + name, action="store_const", dest="fn", const=fn)
    parser.parse_args().fn()
