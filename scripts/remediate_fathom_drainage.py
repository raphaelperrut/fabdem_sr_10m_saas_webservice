"""Fathom R3. Experimental only. Use the R2 grid, thresholds and vectorizer."""

import csv
import heapq
import io
import json
import math
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np
import rasterio
from scipy.ndimage import binary_dilation

sys.dont_write_bytecode = True
import benchmark_fathom_drainage as r  # noqa: E402

sha, check, read = r.sha, r.check, r.read
OUT = r.e.BASE / "S02-I17-R3-DRAINAGE-ROUTING-REMEDIATION"
HEAD = "4367fcdb8bb2b4aaccdd824a5a05805223fa84d9"
PREV = "71c69d4da3a3e65262e58cff57e4faf7909d2e828fbd0a02e043c3f2ef8b7c0f"
TEST = r.e.ROOT / "tests/unit/test_fathom_drainage_remediation.py"


def save(name, obj):
    with (OUT / name).open("x") as fp:
        json.dump(obj, fp, sort_keys=True, indent=2, allow_nan=False, default=lambda x: x.item())


def auth():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=r.e.ROOT).strip()

    check(
        git("rev-parse", "HEAD") == HEAD
        and git("branch", "--show-current") == "feature/hydrology-sr-v1.1",
        "HEAD",
    )
    m = read(r.OUT / "result_manifest.json")
    check(
        sha(r.OUT / "result_manifest.json") == PREV
        and read(r.OUT / "decision.json") == dict(m["decision"], RESULT_SHA256=PREV),
        "R2",
    )
    pins = read(r.OUT / "configuration.json")["inputs"]
    pins.update({str(r.OUT / k): v for k, v in m["files"].items()})
    for k, v in pins.items():
        check(sha(k) == v, k)
    return pins


def context():
    surf, tr, lab, zone, features, outlet, boxes, boundary = r.context(r.load_sites())
    grid = read(r.OUT / "grid.json")
    check(
        list(tr) == grid["affine"] and list(lab.shape) == grid["shape"] and not boundary, "context"
    )
    return surf, {
        "labels": lab,
        "zone": zone,
        "features": features,
        "outlet": outlet,
        "tr": tr,
        "boxes": boxes,
    }


def measure(info, base, args, geom, mode, stream):
    scores = {}
    masks = {}
    for area in r.AREAS:
        row, ids = r.measure(
            info,
            base,
            area,
            mode,
            args["labels"],
            args["zone"],
            args["features"],
            geom,
            args["tr"],
            stream,
        )
        scores[str(area)] = row
        mask = np.zeros(args["labels"].size, bool)
        mask[ids] = True
        masks[area] = mask.reshape(args["labels"].shape)
    return scores, masks


def trace(d, start):
    seq = [int(start)]
    while d[seq[-1]] != seq[-1]:
        seq.append(int(d[seq[-1]]))
        check(len(seq) <= len(d), "cycle")
    return seq


def eligible(args, info):
    out = args["outlet"].ravel()
    lab = args["labels"].ravel()
    ok = {}
    for root in np.flatnonzero(out == 1):
        k = int(lab[root])
        site, u = args["features"][k]
        if site == "junction" or u.line is None:
            continue
        seq = trace(info["d"], root)
        if 2 in out[seq] and k not in lab[seq[1:]]:
            ok[k] = int(root)
    return ok


def donors(args, base, geom):
    lab = args["labels"].ravel()
    zone = args["zone"].ravel()
    along = geom[0]
    out = []
    for k in eligible(args, base):
        u = args["features"][k][1]
        q = np.flatnonzero(
            (zone == k)
            & (lab == 0)
            & (lab[base["d"]] == k)
            & (base["acc"] >= 100)
            & (along >= 40)
            & (along <= u.line.length - 40)
            & base["hit"]
        )
        for i in q:
            path = trace(base["d"], i)
            root = eligible(args, base)[k]
            if root in path and np.all(lab[path[1 : path.index(root) + 1]] == k):
                out.append(int(i))
    return sorted(out)


def diagnose():
    pins = auth()
    surf, args = context()
    geom = r.geometry_info(args["features"], args["zone"], args["tr"])
    old = read(r.OUT / "metrics.json")
    infos = {}
    records = {}
    for name in ("B0", "integrated"):
        q = r.routes(surf[name], **args)
        infos[name] = q
        scores, _ = measure(q, infos["B0"], args, geom, name, io.StringIO())
        check(scores == old[name], "metric replay " + name)
        with rasterio.open(r.OUT / (name + "_area_m2.tif")) as s:
            check(np.array_equal(s.read(1).ravel(), q["acc"] * 100), "area")
        records[name] = scores["10000"]["pooled"]
    base, hf = infos.values()
    lab = args["labels"].ravel()
    wet = lab > 0
    land = ~wet
    bank = binary_dilation(args["labels"] > 0, np.ones((3, 3))).ravel() & land
    b, z = surf["B0"].ravel(), surf["integrated"].ravel()
    critical = np.abs(z - b) > 3
    check(
        critical.sum() == 251
        and (
            critical & binary_dilation(land.reshape(args["labels"].shape), np.ones((3, 3))).ravel()
        ).sum()
        == 232,
        "critical",
    )
    failures = hf["good"] & ~hf["hit"] & wet
    receiver = hf["d"]
    missed = failures & (lab[receiver] != lab)
    changed = land & (base["first"] != hf["first"])
    rows = donors(args, base, geom)
    paths = []
    for i in rows:
        j = int(base["d"][i])
        paths.append(
            {
                "id": i,
                "xy": r.xy(np.array([i]), args["tr"], args["labels"].shape[1])[0].tolist(),
                "contact": j,
                "land_m": b[i],
                "B0_water_m": b[j],
                "HF_water_m": z[j],
                "B0_path": trace(base["d"], i),
                "HF_path": trace(receiver, i),
            }
        )
    OUT.mkdir()
    save("authentication.json", {"pins": pins, "head": HEAD, "prior": PREV})
    save(
        "diagnosis.json",
        {
            "replayed": records,
            "donors": paths,
            "accepted_outlets": eligible(args, hf),
            "potential_without_D8": int(failures.sum()),
            "direct_lateral_departures": int(missed.sum()),
            "immediate_equal_step": int((failures & (z == z[receiver])).sum()),
            "immediate_drop": int((failures & (z > z[receiver])).sum()),
            "land_first_contact_changed": int(changed.sum()),
            "new_closed_bank": int((bank & hf["closed"] & ~base["closed"]).sum()),
        },
    )
    # Full receiver arrays provide lossless path traces for each flagged cell.
    np.savez_compressed(
        OUT / "traces.npz",
        shape=args["labels"].shape,
        critical=np.flatnonzero(critical),
        missed=np.flatnonzero(failures),
        capture=np.flatnonzero(changed),
        B0=base["d"],
        HF=receiver,
        HF_stop=hf["stop"],
        B0_stop=base["stop"],
        chainage=geom[0],
        axis_distance=geom[1],
        labels=lab,
    )
    print("Reproduced all R2 metrics", len(rows), int(failures.sum()), flush=True)


MODES = ["B0", "HF", "B0_axis", "HF_R1", "HF_R2", "HF_R3", "standalone"]
CONFIG = {
    "modes": MODES,
    "areas_m2": r.AREAS,
    "scope": "Only R1 applied river units with a natural D8 continuation from in"
    "ternal proxy through the external band without reentry. No conflue"
    "nce, no pools.",
    "axis": "Reverse nonascending river graph. Least cost step in cells times ("
    "1 + mean axis distance in cells) plus upstream distance in cells. "
    "No changes outside. Ties by row-major cell.",
    "lateral": "Use B0 lateral entries >=1 ha with an uninterrupted water path to "
    "a verified proxy. "
    "If HF blocks entry restore contact to B0 and propagate the cap on "
    "one nonascending path minimizing total lowering, then length.",
    "standalone": "HF_R2 plus convergent microrelief on equal-level axis-tree runs. "
    "One frozen float32 spacing at the reference elevation per weighted"
    " step. Never raise protected paths. "
    "No change to outlet, no lowering by the precision profile. Use original R2 D8.",
    "gates": "Across every threshold require increased forward station coverage "
    "or in-mask fraction vs B0, "
    "no extra parallel crossings, no lost established tributary, new ph"
    "ysical obstruction, new closed bank, "
    "cross-unit switch or failed integrity test. Routing-assisted PASS must also beat B0_axis. "
    "Prefer standalone. Partial if any recovery of D8 connectivity, lat"
    "eral entries or forward stations vs HF "
    "without full eligibility. Otherwise reject.",
    "translations": [-800, 800],
    "tolerance_m": 1e-8,
    "partitions": [7, 128],
}


def freeze():
    check(auth() == read(OUT / "authentication.json")["pins"], "input drift")
    save(
        "configuration.json",
        {
            "policy": CONFIG,
            "files": {
                k: sha(OUT / k) for k in ("authentication.json", "diagnosis.json", "traces.npz")
            },
            "script": sha(__file__),
            "tests": sha(TEST),
        },
    )
    save("freeze.json", {"sha256": sha(OUT / "configuration.json")})


def check_freeze():
    check(sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"], "freeze")
    cfg = read(OUT / "configuration.json")
    check(sha(__file__) == cfg["script"] and sha(TEST) == cfg["tests"], "source")
    for k, v in cfg["files"].items():
        check(sha(OUT / k) == v, k)
    check(auth() == read(OUT / "authentication.json")["pins"], "dependency")


def tree(z, lab, root, width, geom, cap=None):
    """Return downstream parent, traversal order and integer convergence rank."""
    along, dist = geom[:2]
    best = {root: (0.0, 0)}
    parent = {root: root}
    rank = {root: 0}
    queue = [(0.0, 0, root)]
    order = []
    while queue:
        cost, n, j = heapq.heappop(queue)
        if best[j] != (cost, n):
            continue
        order.append(j)
        y, x = divmod(j, width)
        for dy, dx in r.DIRS:
            i = j + dy * width + dx
            if not (0 <= x + dx < width and 0 <= y + dy < len(z) // width):
                continue
            if lab[i] != lab[root] or not np.isfinite(z[i]) or z[i] < z[j]:
                continue
            weight = (
                math.hypot(dy, dx) * (1 + (dist[i] + dist[j]) / 20)
                + max(0.0, along[i] - along[j]) / 10
            )
            step = weight if cap is None else max(0.0, z[i] - cap)
            key = (cost + step, n + 1)
            if i not in best or key < best[i]:
                parent[i] = j
                best[i] = key
                rank[i] = rank[j] + math.ceil(weight)
                heapq.heappush(queue, (*key, i))
    return parent, order, rank


def lateral(base, z, lab, width, geom, roots, contacts):
    result = z.copy()
    locked = set()
    for row in contacts:
        i, j = row["id"], row["contact"]
        if result[j] <= base[i] or lab[j] not in roots:
            continue
        root = roots[lab[j]]
        cap = base[j]
        if cap > base[i] or cap < result[root]:
            continue
        parent, _, _ = tree(result, lab, root, width, geom, cap)
        if j not in parent:
            continue
        while j != root:
            locked.add(j)
            if result[j] > cap:
                result[j] = cap
            j = parent[j]
    return result, locked


def assist(z, lab, width, geom, roots, original):
    d = original.copy()
    for root in roots.values():
        parent, order, _ = tree(z, lab, root, width, geom)
        for i in order[1:]:
            d[i] = parent[i]
    return d


def precision_profile(z, lab, width, geom, roots, locked, quantum):
    raised = z.copy()
    for k, root in roots.items():
        parent, order, rank = tree(z, lab, root, width, geom)
        # Protect the complete downstream chain of each constrained contact.
        guard = set(locked)
        for i in reversed(order):
            if i in guard:
                guard.add(parent[i])
        for i in order[1:]:
            j = parent[i]
            if i not in guard and z[i] == z[j]:
                raised[i] = raised[j] + quantum[k] * (rank[i] - rank[j])
        # A lower plateau may not rise through its incoming step.
        for i in reversed(order[1:]):
            j = parent[i]
            raised[j] = min(raised[j], raised[i])
    return raised


def candidates(b, hf, lab, width, geom, roots, contacts, quantum, offset=0.0):
    ref = b + offset
    flat = hf + offset
    adjusted, guard = lateral(ref, flat, lab, width, geom, roots, contacts)
    stand = precision_profile(adjusted, lab, width, geom, roots, guard, quantum)
    return {
        "B0": ref,
        "HF": flat,
        "B0_axis": ref,
        "HF_R1": flat,
        "HF_R2": adjusted,
        "HF_R3": adjusted,
        "standalone": stand,
    }


def compute(z, args, geom, special):
    shape = z.shape
    lab = args["labels"].ravel()
    plain, edge, closed = r.route(z)
    roots = eligible(args, {"d": plain})
    d = assist(z.ravel(), lab, shape[1], geom, roots, plain) if special else plain
    changed = np.flatnonzero(d != plain)
    check((lab[changed] > 0).all() and (lab[changed] == lab[d[changed]]).all(), "external link")
    valid = np.isfinite(z.ravel())
    check((z.ravel()[d[valid]] <= z.ravel()[valid]).all(), "uphill")
    check((d[changed] != changed).all(), "new sink")
    acc = r.accumulation(d, np.isfinite(z))
    first, hit = r.targets(d, lab, args["zone"], args["outlet"].ravel(), args["features"])
    good, external = r.flat_physical(z, args["labels"], args["boxes"], args["features"], args["tr"])
    return {
        "d": d,
        "edge": edge,
        "closed": closed,
        "acc": acc,
        "first": first,
        "hit": hit,
        "good": good,
        "external": external,
        "stop": r.terminal(d, np.zeros(len(d), bool)),
        "assisted_links": len(changed),
        "eligible_codes": list(roots),
        "plain": plain,
    }


def delta(z, mask):
    vals = np.abs(z[mask])
    active = vals[vals > 0]
    return {
        "area_m2": len(active) * 100,
        "mean_m": float(active.mean()) if active.size else 0.0,
        "max_m": float(active.max()) if active.size else 0.0,
    }


def diagnostics(mode, z, base, hf, info, ref, args, rows, contacts):
    lab = args["labels"]
    flat = lab.ravel()
    land = flat == 0
    bank = binary_dilation(lab > 0, np.ones((3, 3))).ravel() & land
    critical = np.abs(base - hf) > 3
    boundary = binary_dilation(lab == 0, np.ones((3, 3))).ravel()
    d = info["d"]
    out = {}
    for k, (_, u) in args["features"].items():
        mask = flat == k
        adjacent = binary_dilation(lab == k, np.ones((3, 3))).ravel() & land
        new_closed = adjacent & info["closed"] & ~ref["closed"]
        out[u.name] = {
            "from_HF": delta(z - hf, mask),
            "from_B0": delta(z - base, mask),
            "newly_closed_land": int(new_closed.sum()),
            "new_terminal_land": int((d[new_closed] == np.flatnonzero(new_closed)).sum()),
            "lost_routed": int((mask & ref["hit"] & ~info["hit"]).sum()),
            "critical_connected": int((critical & mask & info["hit"]).sum()),
            "critical_departures": int((critical & mask & land[d]).sum()),
        }
    losses = []
    for record in contacts:
        i, j = record["id"], record["contact"]
        losses.append(
            {
                "id": i,
                "xy": record["xy"],
                "water_minus_land_m": z[j] - z[i],
                "area_m2": int(info["acc"][i]) * 100,
                "hit": bool(info["hit"][i]),
                "first": int(info["first"][i]),
                "path": trace(d, i),
            }
        )
    switches = (ref["first"] != info["first"]) & land & (ref["first"] > 0) & (info["first"] > 0)
    with (OUT / (mode + "_switches.csv")).open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["cell", "B0_unit", "candidate_unit"])
        for i in np.flatnonzero(switches):
            writer.writerow([i, ref["first"][i], info["first"][i]])
    return {
        "features": out,
        "contacts": losses,
        "changed_from_HF": delta(z - hf, flat > 0),
        "changed_from_B0": delta(z - base, flat > 0),
        "new_closed_bank": int((bank & info["closed"] & ~ref["closed"]).sum()),
        "critical_lost": int((critical & ref["hit"] & ~info["hit"]).sum()),
        "critical_edge_lost": int((critical & boundary & ref["hit"] & ~info["hit"]).sum()),
        "critical_gained": int((critical & ~ref["hit"] & info["hit"]).sum()),
        "assisted_links": info["assisted_links"],
        "eligible_codes": info["eligible_codes"],
    }


def decide(results, diag):
    report = {}
    for name in MODES[2:]:
        tests = {}
        controls = ["B0"] + (["B0_axis"] if name in ("HF_R1", "HF_R3") else [])
        for area in map(str, r.AREAS):
            a = results[name][area]["pooled"]
            hf = results["HF"][area]["pooled"]

            def improves(control, area=area, a=a):
                b = results[control][area]["pooled"]
                return (
                    a["crossed"] > b["crossed"]
                    or (a["inside_fraction"] or 0) > (b["inside_fraction"] or 0)
                ) and a["extra_parallel"] <= b["extra_parallel"]

            tests[area] = {
                "improved": all(improves(c) for c in controls),
                "recovered": a["d8_connected_cells"] > hf["d8_connected_cells"]
                or a["crossed"] > hf["crossed"]
                or a["lost_connected_inbound"] < hf["lost_connected_inbound"],
                "failures": [
                    k
                    for k in (
                        "lost_connected_inbound",
                        "switched_m2",
                        "physical_exit_losses",
                        "physical_external_losses",
                    )
                    if a[k]
                ],
            }
        report[name] = {
            "tests": tests,
            "passed": not diag[name]["new_closed_bank"]
            and all(x["improved"] and not x["failures"] for x in tests.values()),
        }
    if any(report[n]["passed"] for n in ["standalone", "HF_R2"]):
        status = "PASS_STANDALONE_DEM_PILOT"
    elif any(report[n]["passed"] for n in ["HF_R1", "HF_R3"]):
        status = "PASS_ROUTING_ASSISTED_ONLY"
    elif any(
        v["recovered"] for k, a in report.items() if k != "B0_axis" for v in a["tests"].values()
    ):
        status = "PARTIAL_FUNCTIONAL_RECOVERY"
    else:
        status = "REJECT_REMEDIATION"
    return status, report


def maps(net, args):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
    for area in r.AREAS:
        page = Image.new("RGB", (1770, 2350), "#f3f6f9")
        pen = ImageDraw.Draw(page)
        pen.text(
            (24, 12),
            f"Rio do Sul  /  {area // 10000} ha     Blue water    Black channels    North up",
            font=font,
            fill="#123452",
        )
        for col, name in enumerate(MODES):
            pen.text((160 + 230 * col, 50), name, font=font, fill="#123452")
            for row, (key, sl) in enumerate(args["boxes"].items()):
                mask = args["labels"][sl] > 0
                a = np.full((*mask.shape, 3), 230, np.uint8)
                a[mask] = [100, 185, 221]
                a[net[name, area][sl]] = [10, 20, 30]
                img = Image.fromarray(a)
                scale = 216 / max(img.size)
                img = img.resize(
                    (round(img.width * scale), round(img.height * scale)), Image.Resampling.NEAREST
                )
                pos = 85 + 225 * row
                if col == 0:
                    pen.text((20, pos + 75), key, font=font, fill="#123452")
                page.paste(img, (160 + 230 * col, pos))
        page.save(OUT / f"comparison_{area}.png")


def vectorize(path, scores):
    import sqlite3

    target = OUT / "drainage.gpkg"
    subprocess.run(
        [
            str(r.OGR),
            "-f",
            "GPKG",
            str(target),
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
    with sqlite3.connect(target.as_uri() + "?mode=ro&immutable=1", uri=True) as c:
        check(c.execute("select srs_id from gpkg_geometry_columns").fetchone() == (32722,), "CRS")
        for mode in MODES:
            for area in r.AREAS:
                count = c.execute(
                    "select count(*) from channels where surface=? and area_m2=? and unit>0",
                    (mode, area),
                ).fetchone()[0]
                check(count == scores[mode][str(area)]["pooled"]["segments"], "vector count")


def elevation(name, a, tr):
    with rasterio.open(
        OUT / (name + ".tif"),
        "w",
        driver="GTiff",
        width=a.shape[1],
        height=a.shape[0],
        dtype="float64",
        nodata=np.nan,
        crs=32722,
        transform=tr,
        count=1,
        tiled=True,
        compress="deflate",
    ) as ds:
        ds.write(a, 1)


def run():
    check_freeze()
    start = time.perf_counter()
    surfaces, args = context()
    labels = args["labels"]
    geom = r.geometry_info(args["features"], args["zone"], args["tr"])
    b = surfaces["B0"].ravel()
    hf = surfaces["integrated"].ravel()
    old = read(OUT / "diagnosis.json")
    roots = {int(k): v for k, v in old["accepted_outlets"].items()}
    quantum = {k: float(np.spacing(np.float32(abs(b[v])))) for k, v in roots.items()}
    lab = labels.ravel()
    common = (b, hf, lab, labels.shape[1], geom, roots, old["donors"], quantum)
    versions = candidates(*common)
    errors = {k: [] for k in MODES}
    for c in CONFIG["translations"]:
        moved = candidates(*common, offset=c)
        for k, v in versions.items():
            errors[k].append(float(np.nanmax(np.abs(moved[k] - c - v))))
    del moved
    split = {}
    for key, v in versions.items():
        check(
            np.array_equal(np.isfinite(v), np.isfinite(b))
            and np.array_equal(v[lab == 0], b[lab == 0], equal_nan=True),
            "support",
        )
        check(max(errors[key]) <= CONFIG["tolerance_m"], "translation")
        split[key] = np.zeros_like(v)
    for k, root in reversed(list(roots.items())):
        own = candidates(b, hf, lab, labels.shape[1], geom, {k: root}, old["donors"], quantum)
        for key, v in own.items():
            split[key][lab == k] = v[lab == k]
    for key, v in versions.items():
        use = np.isin(lab, list(roots))
        check(np.array_equal(v[use], split[key][use]), "unit partition")
        if key not in ("B0", "B0_axis"):
            check(np.array_equal(v[~use], hf[~use], equal_nan=True), "abstention")
    del split, own
    save("precision.json", {"quantum": quantum, "errors": errors})
    scores, diag, net = {}, {}, {}
    path = OUT / "channels.geojsonl"
    with path.open("x") as stream:
        for mode in MODES:
            print(mode, flush=True)
            tic = time.perf_counter()
            z = versions[mode].reshape(labels.shape)
            special = mode in ("B0_axis", "HF_R1", "HF_R3")
            info = compute(z, args, geom, special)
            runtime = time.perf_counter() - tic
            if mode == "B0":
                ref = info
            repeat = np.empty_like(z)
            for size in CONFIG["partitions"]:
                for i in range(0, len(z), size):
                    repeat[i : i + size] = z[i : i + size]
                d = r.route(repeat)[0]
                if special:
                    d = assist(repeat.ravel(), lab, z.shape[1], geom, eligible(args, {"d": d}), d)
                check(np.array_equal(d, info["d"]), "repeat/partition")
            check(np.array_equal(r.accumulation(d, np.isfinite(z)), info["acc"]), "accumulation")
            rows, masks = measure(info, ref, args, geom, mode, stream)
            scores[mode] = rows
            if mode in ("B0", "HF"):
                check(
                    rows == read(r.OUT / "metrics.json")["B0" if mode == "B0" else "integrated"],
                    "replay",
                )
            for area, mask in masks.items():
                net[mode, area] = mask
            details = diagnostics(mode, z.ravel(), b, hf, info, ref, args, rows, old["donors"])
            with patch.object(r, "OUT", OUT):
                r.output_rasters(mode, z, info, args["tr"])
                changed = (info["d"] != info["plain"]).reshape(z.shape)
                if special:
                    r.raster(mode + "_auxiliary", changed.astype("uint8"), args["tr"])
            if mode in ("HF_R2", "standalone"):
                elevation(mode, z, args["tr"])
            if mode == "HF_R3":
                check(np.array_equal(z, versions["HF_R2"].reshape(z.shape)), "combined")
            diag[mode] = dict(
                details,
                seconds=runtime,
                including_repeat_measure_io_s=time.perf_counter() - tic,
                peak_working_set_bytes=r.peak_memory(),
                translation_error_m=max(errors[mode]),
            )
            save(mode + "_diagnostics.json", diag[mode])
    save("metrics.json", scores)
    maps(net, args)
    vectorize(path, scores)
    status, tests = decide(scores, diag)
    decision = {
        "STATUS": status,
        "BASELINE_HEAD": HEAD,
        "PREVIOUS_RESULT_SHA256": PREV,
        "FREEZE_SHA256": sha(OUT / "freeze.json"),
        "gates": tests,
        "valid_preserved": True,
        "exact_outside": True,
        "acyclic": True,
        "deterministic": True,
        "partition": True,
        "seconds": time.perf_counter() - start,
        "peak_working_set_bytes": r.peak_memory(),
        "limitations": [
            "Confluence untreated",
            "No documented pool outlet",
            "No independent reference",
        ],
        "production_change": False,
        "training_steps": 0,
        "NEXT_STAGE": "REVIEW_LATERAL_CAPTURE_AND_ROUTING",
    }
    files = {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}
    save("result_manifest.json", {"files": files, "decision": decision})
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(status, read(OUT / "decision.json")["RESULT_SHA256"])


def verify():
    check_freeze()
    m = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    check(read(OUT / "decision.json") == dict(m["decision"], RESULT_SHA256=digest), "seal")
    for k, v in m["files"].items():
        check(sha(OUT / k) == v, k)
    print("VERIFIED", digest)


if __name__ == "__main__":
    actions = {"--diagnose": diagnose, "--freeze": freeze, "--run": run, "--verify": verify}
    check(len(sys.argv) == 2 and sys.argv[1] in actions, "action")
    actions[sys.argv[1]]()
