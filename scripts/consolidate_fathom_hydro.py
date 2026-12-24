"""S02-I19: bounded corrections on an existing metric DEM, no source conversion."""

import heapq
import io
import math
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import graph_fathom_hydro as g

f, q, m, r, check, read, sha = g.f, g.q, g.m, g.r, g.check, g.read, g.sha
OUT = r.e.BASE / "S02-I19-PRACTICAL-HYDRO-DEM-CONSOLIDATION"
TEST = r.e.ROOT / "tests/unit/test_fathom_consolidation.py"
HEAD = "04f4bf012c994c007bd7d57dfbd0b09eae52db37"
PREV = "26c3981f760ffdf2ea791454bdbbbe163c1b0a82b85c3ad36cf967cb5bb020fa"
MODES = ["B0", "R5", "A", "B"]
UNITS = g.UNITS
PITS = [550027, 1444615]
STEP = 2**-15  # fixed spacing in this pilot; invariant under datum translation
POLICY = {
    "A": (
        "Only original B0 bank contacts closed by R5. Least cut through same-"
        "unit water to lower R5 connected cell. One ULP per step. For "
        "duplicate crossings prefer earlier junction via one non-channel "
        "neighbour with fall to primary source. No prescribed graph."
    ),
    "B": (
        "Only if A still closed, lift diagnosed bank pit one ULP above "
        "adjacent connected spill if below all terrestrial neighbours. "
        "Otherwise abstain."
    ),
    "evidence": (
        "1 supported by same external terminal and local exit without closed "
        "B0 route; 2 plausible uncertain including mixed flats; 3 "
        "contradicted by blocked water route or diversion of certified "
        "connection. No independent confirmation."
    ),
    "accept": (
        "Both domains all thresholds: more stations and connected cells than "
        "B0, at least R5 connectivity and stations, median better than B0 and "
        "within 1 grid cell of R5, no increase in components or parallel vs "
        "R5, strict parallel reduction at 1 ha. No lost certified inputs, "
        "physical paths, R5 contributors or connected water, no new sinks, "
        "land closures, contradicted changes or cycles. Prefer fewer extras "
        "then smaller L1 then A. Partial if uncertainty, fallback or excess "
        "vs baseline remains. Otherwise retain R5 on failure."
    ),
    "thresholds_m2": list(r.AREAS),
    "units": UNITS,
    "pits": PITS,
    "step": STEP,
    "diagnostics": (
        "Counts in cells of 100 m2. First destination for contribution, B0 "
        "owner for switches, mapped land excludes other OSM waters. Barriers "
        "proxied by lost physical exits and new closures. 0 confidence code "
        "means no event."
    ),
}


def save(name, obj):
    with patch.object(m, "OUT", OUT):
        m.save(name + ".json", obj)


def authenticate():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=r.e.ROOT).strip()

    check(git("rev-parse", "HEAD") == HEAD and git("rev-parse", "HEAD^") == g.HEAD, "lineage")
    check(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "branch")
    check(
        not git(
            "diff",
            HEAD,
            "--",
            "scripts/graph_fathom_hydro.py",
            "tests/unit/test_fathom_graph_hydro.py",
        ),
        "I18 drift",
    )
    # Advance only R5's runtime Git assertion. Keep I18's historical config intact.
    with patch.object(f, "HEAD", HEAD):
        f.verify()
    check(sha(f.OUT / "result_manifest.json") == g.PREV, "R5")
    check(
        read(g.OUT / "configuration.json") == g.config()
        and sha(g.OUT / "configuration.json") == read(g.OUT / "freeze.json")["sha256"],
        "I18 config",
    )
    verify_files(g.OUT, PREV)


def verify_files(folder, digest):
    path = folder / "result_manifest.json"
    check(sha(path) == digest, "manifest")
    data = read(path)
    check(
        read(folder / "decision.json") == dict(data["decision"], RESULT_SHA256=digest), "decision"
    )
    for name, h in data["files"].items():
        check(sha(folder / name) == h, name)


def configuration():
    return {
        "head": HEAD,
        "I18": PREV,
        "R5": g.PREV,
        "policy": POLICY,
        "script": sha(__file__),
        "tests": sha(TEST),
    }


def freeze():
    authenticate()
    OUT.mkdir()
    save("configuration", configuration())
    save("freeze", {"sha256": sha(OUT / "configuration.json")})


def sealed():
    authenticate()
    check(
        read(OUT / "configuration.json") == configuration()
        and read(OUT / "freeze.json")["sha256"] == sha(OUT / "configuration.json"),
        "freeze",
    )


def near(i, w):
    for dy, dx in r.DIRS:
        yield int(i + dy * w + dx), math.hypot(dx, dy)


def breach(y, lab, hit, w, pit, contact, root, dist):
    """Monotone least-cost path to existing lower water. No bed below outlet."""
    k = lab[contact]
    if not k or y[contact] < y[pit] or lab[pit] or lab[root] != k:
        return {}
    queue = [(0.0, 0, contact, ())]
    best = {}
    while queue:
        cost, n, i, path = heapq.heappop(queue)
        if best.get(i, np.inf) <= cost:
            continue
        best[i] = cost
        cap = y[pit] - (n + 1) * STEP
        if y[i] <= cap and hit[i]:
            return {j: y[pit] - (s + 1) * STEP for s, j in enumerate(path)}
        if cap <= y[root] or y[i] < cap or i == root:
            continue
        for j, length in near(i, w):
            if lab[j] == k and j not in best:
                # Soft distance and length tie-breakers in quantization units.
                heapq.heappush(
                    queue,
                    (cost + y[i] - cap + STEP * (length + dist[j] / 10), n + 1, j, (*path, i)),
                )
    return {}


def spill(y, lab, hit, w, pit, k):
    adj = [j for j, length in near(pit, w) if length == 1]
    exits = [y[j] for j in adj if lab[j] == k and hit[j]]
    if not exits:
        return {}
    level = min(exits) + STEP
    if y[pit] < level and all(y[j] > level for j, _ in near(pit, w) if not lab[j]):
        return {pit: level}
    return {}


def crossings(a, row):
    t, dist, _ = a["geom"]
    lab = a["flat"]
    d = row["d"]
    for k, (_, u) in a["features"].items():
        if u.line is None:
            continue
        ids = np.flatnonzero((lab == k) & (lab[d] == k) & (row["acc"] >= 100))
        for s in np.arange(40, u.line.length, 40):
            group = ids[(t[ids] < s) & (t[d[ids]] >= s)]
            if len(group) > 1:
                yield (
                    k,
                    int(s),
                    sorted(map(int, group), key=lambda i: (dist[i], -int(row["acc"][i]), i)),
                )


def shortcut(y, a, h, i, main, s):
    w = a["width"]
    lab = a["flat"]
    t, dist, _ = a["geom"]
    d = h["d"]
    if not (h["hit"][i] and h["hit"][main] and y[i] > y[main]):
        return {}
    candidates = []
    lengths = dict(near(i, w))
    slope = (y[i] - y[d[i]]) / lengths[d[i]]
    for j, length in lengths.items():
        if lab[j] != lab[i] or h["acc"][j] >= 100 or t[j] >= s or dist[j] >= dist[i]:
            continue
        if main not in dict(near(j, w)):
            continue
        level = y[i] - (math.ceil(slope * length / STEP) + 1) * STEP
        if y[main] >= level or level >= y[j]:
            continue
        # Require strict descent to a connected water neighbour; actual D8 remains free.
        nxt = max(near(j, w), key=lambda p: (level - y[p[0]]) / p[1])[0]
        if lab[nxt] == lab[i] and h["hit"][nxt] and t[nxt] < s:
            candidates.append((y[j] - level + STEP * dist[j] / 10, j, level))
    if not candidates:
        return {}
    _, j, v = min(candidates)
    return {j: v}


def plan(a, y, base, h):
    lab = a["flat"]
    edits = {}
    for i in PITS:
        j = base["d"][i]
        k = int(lab[j])
        check(k in UNITS and h["closed"][i] and not base["closed"][i] and a["bank"][i], "pit")
        edits.update(breach(y, lab, h["hit"], a["width"], i, j, a["roots"][k], a["geom"][1]))
    for k, s, group in crossings(a, h):
        if k in UNITS:
            for i in group[1:]:
                change = shortcut(y, a, h, i, group[0], s)
                if not edits.keys() & change.keys():
                    edits.update(change)
    check(all(lab[i] in UNITS and i not in a["roots"].values() for i in edits), "water scope")
    return edits


def interface(a, y, base, row):
    edits = {}
    for i in PITS:
        if row["closed"][i]:
            edits.update(spill(y, a["flat"], row["hit"], a["width"], i, base["first"][i]))
    return edits


def apply_edits(y, edits, stride):
    out = y.copy()
    for start in range(0, len(y), stride):
        for i, v in edits.items():
            if start <= i < start + stride:
                out[i] = v
    return out


def confidence(base, row, band):
    same = base["stop"] == row["stop"]
    outside = band[row["stop"]] == 2
    # A band crossing is sufficient even when the terminal is farther downstream.
    outside |= band[r.terminal(row["d"], band == 2)] == 2
    supported = same & row["hit"] & outside & ~base["closed"][base["stop"]]
    blocked = (row["closed"][row["stop"]] & ~outside & ~row["hit"]) | (
        base["hit"] & ~row["hit"] & ~same
    )
    return np.where(blocked, 3, np.where(supported, 1, 2)).astype("uint8")


def paths(a, row, base, events):
    lab = a["flat"]
    div = r.terminal(base["d"], row["d"] != base["d"])
    groups = []
    for kind, mask in events.items():
        for i in np.unique(div[mask]):
            ids = np.flatnonzero(mask & (div == i))
            groups.append(
                {
                    "event": kind,
                    "divergence": i,
                    "upstream_ids": ids.tolist(),
                    "first_before": base["first"][i],
                    "first_after": row["first"][i],
                    "before": m.trace(base["d"], i),
                    "after": m.trace(row["d"], i),
                }
            )
    branches = []
    for k, s, group in crossings(a, row):
        branches.append(
            {
                "code": k,
                "station": s,
                "paths": [m.trace(row["d"], i) for i in group],
                "upstream_cells": row["acc"][group].tolist(),
            }
        )
    junctions = {}
    for k, (site, u) in a["features"].items():
        if site != "junction":
            continue
        ids = np.flatnonzero((lab == 0) & (lab[row["d"]] == k) & (row["acc"] >= 100))
        junctions[u.name] = [
            {"bank": i, "cells": row["acc"][i], "route": m.trace(row["d"], i), "hit": row["hit"][i]}
            for i in ids
        ]
    return {"events": groups, "branches": branches, "junctions": junctions}


def supplement(a, z, rows, bal):
    lab = a["flat"]
    base = rows["B0"]
    land = lab == 0
    solver = read(g.OUT / "solver.json")
    mixed = {k: solver[str(k)]["mixed_flat_conflicts"] for k in UNITS}
    masks = {}
    logs = {"mixed": mixed}
    ids = np.flatnonzero(land & np.logical_or.reduce([rows[k]["first"] > 0 for k in MODES]))
    mapped = land.copy()
    mapped[ids] = ~f.sh.contains_xy(
        r.p.water_polygons(r.p.sources()), *r.xy(ids, a["tr"], a["width"]).T
    )
    destinations = {u.name: [k] for k, (_, u) in a["features"].items()}
    destinations.update(
        pooled=list(a["features"]),
        conditioned=UNITS,
        fallback=sorted(set(a["features"]) - set(UNITS)),
    )
    for mode in MODES:
        row = rows[mode]
        events = q.attribution(base, row, lab)
        events["closed"] = land & row["closed"] & ~base["closed"]
        logs[mode] = paths(a, row, base, events)
        logs[mode]["mixed_routes"] = {
            str(i): m.trace(row["d"], i)
            for items in mixed.values()
            for item in items
            for i in item["component"]
        }
        code = confidence(base, row, a["outlet"].ravel())
        masks[mode] = {
            key: np.where(events[key], code, 0).astype("uint8") for key in ["gained", "switched"]
        }
        owner = np.where(lab, lab, np.where(base["first"], base["first"], row["first"]))
        owner = np.where(owner, owner, a["zone"].ravel())
        wet = np.isin(lab, UNITS)
        regions = {
            "pooled": np.ones_like(land),
            "conditioned": np.isin(owner, UNITS),
            "fallback": ~np.isin(owner, UNITS),
        }
        regions.update({u.name: owner == k for k, (_, u) in a["features"].items()})
        delta = z[mode] - z["R5"]
        new_sinks = (
            (row["d"] == np.arange(len(lab)))
            & row["closed"]
            & ~((base["d"] == np.arange(len(lab))) & base["closed"])
        )
        for name, region in regions.items():
            record = bal[mode][name]
            target = np.isin(row["first"], destinations[name])
            record.update(
                mapped_land_by_destination_m2=int((mapped & target).sum()) * 100,
                mapped_land_connected_m2=int((mapped & target & row["hit"]).sum()) * 100,
                cycles=0,
                new_sinks=int((region & new_sinks).sum()),
                conditioned_cells=int((region & wet).sum()) if mode != "B0" else 0,
                land_change=m.delta(z[mode] - z["B0"], region & land),
                water_vs_R5=m.delta(delta, region & ~land),
                land_vs_R5=m.delta(delta, region & land),
            )
            record["fallback_cells"] = record["water_cells"] - record["conditioned_cells"]
            for key, values in masks[mode].items():
                record[key + "_confidence"] = {
                    label: int(((values == i) & region).sum())
                    for i, label in enumerate(["supported", "uncertain", "contradicted"], 1)
                }
    save("paths", logs)
    return masks


def failures(mode, tables, bal, rows, a):
    bad = []
    counts = bal[mode]["pooled"]
    for key in [
        "closed_land",
        "new_sinks",
        "lost_physical_cells",
        "lost_external_cells",
        "lost_verified_R4",
    ]:
        if counts[key]:
            bad.append(key)
    for key in ["gained", "switched"]:
        if counts[key + "_confidence"]["contradicted"]:
            bad.append(key)
    h, x = rows["R5"], rows[mode]
    if np.any((a["flat"] == 0) & (h["first"] > 0) & (x["first"] == 0)):
        bad.append("lost R5 land")
    if np.any((a["flat"] > 0) & h["hit"] & ~x["hit"]):
        bad.append("lost R5 water")
    for k in UNITS:
        if not q.reaches(x["d"], a["roots"][k], a["roots"][k], a["outlet"].ravel()):
            bad.append("exit " + str(k))
    for scope, table in tables.items():
        for area in map(str, r.AREAS):
            b, h, x = [table[key][area]["pooled"] for key in ("B0", "R5", mode)]
            prefix = scope + "/" + area + "/"
            for key in ["crossed", "d8_connected_cells"]:
                if x[key] <= b[key] or x[key] < h[key]:
                    bad.append(prefix + key)
            for key in ["components", "extra_parallel"]:
                if x[key] > h[key] or (
                    area == "10000" and key == "extra_parallel" and x[key] == h[key]
                ):
                    bad.append(prefix + key)
            if x["lost_connected_inbound"]:
                bad.append(prefix + "tributary")
            if (
                x["centerline_m"]["median"] >= b["centerline_m"]["median"]
                or x["centerline_m"]["median"] > h["centerline_m"]["median"] + 10
            ):
                bad.append(prefix + "axis")
    return bad


def evaluate(a, z, rows):
    tables = {"metrics": {}, "conditioned_metrics": {}}
    zone = np.where(np.isin(a["zone"], UNITS), a["zone"], 0)
    sub = dict(a, zone=zone, features={k: a["features"][k] for k in UNITS})
    geom = tuple(np.where(zone.ravel() > 0, v, np.nan) for v in a["geom"])
    path = OUT / "channels.geojsonl"
    timing = {}
    with path.open("x") as stream:
        for key in [*MODES, "R4", "R3"]:
            start = time.perf_counter()
            rows[key] = q.original_info(key, rows[key], z[key].reshape(a["labels"].shape), a)
            if key not in MODES:
                continue
            for name, scope, geometry, dest in [
                ("metrics", a, a["geom"], stream),
                ("conditioned_metrics", sub, geom, io.StringIO()),
            ]:
                score, _ = m.measure(rows[key], rows["B0"], scope, geometry, key, dest)
                tables[name][key] = score
                if key in ("B0", "R5"):
                    check(score == read(f.OUT / (name + ".json"))[key], "baseline " + key + name)
            timing[key] = {
                "measure_seconds": time.perf_counter() - start,
                "process_peak_bytes": r.peak_memory(),
            }
    with patch.object(m, "OUT", OUT), patch.object(m, "MODES", MODES):
        m.vectorize(path, tables["metrics"])
    with patch.object(f, "OUT", OUT), patch.object(f, "MODES", list(rows)):
        bal = f.balances(a, z, rows)
    masks = supplement(a, z, rows, bal)
    for name, table in tables.items():
        save(name, table)
    save("balance", {key: bal[key] for key in MODES})
    bad = {key: failures(key, tables, bal, rows, a) for key in ("A", "B")}

    def rank(key):
        return (
            sum(v["pooled"]["extra_parallel"] for v in tables["metrics"][key].values()),
            np.nansum(abs(z[key] - z["R5"])),
            key,
        )

    selected = min((key for key in bad if not bad[key]), key=rank, default="R5")
    return selected, bad, bal[selected]["pooled"], masks, timing


def visuals(a, z, rows, selected):
    modes = ["B0", "R5", selected]
    titles = ["B0", "R5", "Seleção  /  " + selected]
    w = a["width"]
    shape = a["labels"].shape

    def font(size):
        return ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size)

    def page(title, subtitle, height):
        image = Image.new("RGB", (1420, height), "#f4f6f7")
        draw = ImageDraw.Draw(image)
        draw.text((24, 12), title, font=font(27), fill="#11374e")
        draw.text((24, 50), subtitle, font=font(17), fill="#35576a")
        return image, draw

    def grid(name, views, area=10000, delta=False):
        image, draw = page(
            "Rio do Sul   /   "
            + ("Diferença para B0" if delta else f"Drenagem D8   •   {area // 10000} ha"),
            (
                (
                    "Azul = corte   /   vermelho = elevação   /   círculo = ajuste em "
                    "água   /   triângulo = ajuste terrestre   •   símbolos relativos a "
                    "R5"
                )
                if delta
                else (
                    "Norte acima   •   água mapeada em azul-claro   /   canais em azul- "
                    "marinho   /   terminais fechados acima do limiar em vermelho"
                )
            ),
            122 + 492 * len(views),
        )
        for col, title in enumerate(titles):
            draw.text((24 + 465 * col, 79), title, font=font(21), fill="#09625f")
        for ix, (label, centre, half) in enumerate(views):
            cy, cx = divmod(int(centre), w)
            x0, y0 = cx - half, cy - half
            side = half * 2
            scale = 450 / side
            top = 112 + ix * 492
            sl = np.s_[max(0, y0) : min(shape[0], cy + half), max(0, x0) : min(w, cx + half)]
            mask = a["labels"][sl] > 0
            extent = max(
                0.001,
                float(np.nanmax(abs((z["R5"] - z["B0"]).reshape(shape)[sl]))),
                float(np.nanmax(abs((z[selected] - z["B0"]).reshape(shape)[sl]))),
            )
            draw.text(
                (24, top),
                label + (f"    ±{extent:.3f} m" if delta else ""),
                font=font(17),
                fill="#233d51",
            )
            for col, key in enumerate(modes):
                rgb = np.where(mask[..., None], [148, 210, 224], [232, 230, 220])
                if delta:
                    diff = (z[key] - z["B0"]).reshape(shape)[sl]
                    p = np.clip(abs(diff) / extent, 0, 1)[..., None]
                    rgb = (1 - p) * 248 + p * np.where(
                        (diff > 0)[..., None], [189, 46, 25], [24, 92, 180]
                    )
                panel = Image.new("RGB", (side, side), "#dddddd")
                panel.paste(
                    Image.fromarray(rgb.astype("uint8")), (sl[1].start - x0, sl[0].start - y0)
                )
                panel = panel.resize((450, 450), Image.Resampling.NEAREST)
                pen = ImageDraw.Draw(panel)
                row = rows[key]

                def point(i, left=x0, upper=y0, factor=scale):
                    yy, xx = divmod(int(i), w)
                    return ((xx - left + 0.5) * factor, (yy - upper + 0.5) * factor)

                chosen = (z[key] != z["R5"]) if delta and col == 2 else row["acc"] >= area // 100
                if not delta or col == 2:
                    for yy, xx in zip(*np.where(chosen.reshape(shape)[sl]), strict=True):
                        i = (yy + sl[0].start) * w + xx + sl[1].start
                        x, y = point(i)
                        if delta:
                            if a["flat"][i]:
                                pen.ellipse(
                                    (x - 7, y - 7, x + 7, y + 7), outline="#111722", width=2
                                )
                            else:
                                pen.polygon(
                                    [(x, y - 9), (x - 8, y + 6), (x + 8, y + 6)], fill="#153129"
                                )
                        elif i != row["d"][i]:
                            pen.line([(x, y), point(row["d"][i])], fill="#102f5a", width=3)
                        elif row["closed"][i]:
                            pen.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#c74233")
                length = 100 if half < 60 else 500
                pen.rectangle((6, 418, 25 + length * scale / 10, 447), fill="white")
                pen.line((12, 442, 12 + length * scale / 10, 442), fill="black", width=2)
                pen.text((12, 420), str(length) + " m", font=font(14), fill="black")
                image.paste(panel, (24 + 465 * col, top + 25))
        image.save(OUT / (name + ".png"))

    views = []
    for k in UNITS:
        yy, xx = np.divmod(np.flatnonzero(a["flat"] == k), w)
        views.append(
            (
                a["features"][k][1].name,
                (int(yy.min() + yy.max()) // 2) * w + int(xx.min() + xx.max()) // 2,
                16 + int(max(np.ptp(yy), np.ptp(xx))) // 2,
            )
        )
    for area in r.AREAS:
        grid("comparison_" + str(area), views, area)
    grid(
        "montage",
        [
            ("Margem e ramificação   /   660776423", 550027, 38),
            ("Plano misto   /   660776438", 775561, 45),
            ("Entrada lateral   /   660945739", 1444615, 34),
        ],
    )
    junction = np.flatnonzero(a["flat"] == 11)
    grid(
        "details",
        [
            ("Convergência   /   2.280 m", 607283, 20),
            ("Ramificação   /   1.120 m", 551463, 20),
            ("Trocas entre unidades 4 e 5", 761323, 28),
            ("Confluência preservada em B0", junction[len(junction) // 2], 65),
        ],
    )
    grid("difference", views, delta=True)
    image, draw = page(
        "Perfis   /   elevação e distância em metros",
        "B0 azul   /   R5 laranja   /   seleção "
        + selected
        + " em pontos pretos   •   amostras fixas do I18",
        1040,
    )
    samples = read(g.OUT / "profiles.json")
    for j, k in enumerate(UNITS):
        for col in (0, 1):
            sample = samples[f"{k}_{col}"]
            axis = np.asarray(sample["x_m"])
            values = np.stack([z[key][sample["ids"]] for key in modes])
            sample.update(values=values.tolist(), modes=modes)
            x, y = 88 + col * 700, 125 + j * 315
            draw.text(
                (x, y - 38),
                views[j][0] + ("   /   transversal" if col else "   /   longitudinal"),
                font=font(18),
                fill="#11374e",
            )
            lo, hi = values.min() - 0.05, values.max() + 0.05
            for v in np.linspace(lo, hi, 5):
                yy = y + 218 * (hi - v) / (hi - lo)
                draw.line((x, yy, x + 575, yy), fill="#c1d2da")
                draw.text((x - 70, yy - 9), f"{v:.2f}", font=font(15), fill="#213b4d")
            for n, color in enumerate(["#2984bb", "#e17616", "#182329"]):
                points = list(
                    zip(
                        x + 575 * (axis - axis.min()) / max(1, np.ptp(axis)),
                        y + 218 * (hi - values[n]) / (hi - lo),
                        strict=True,
                    )
                )
                if n < 2:
                    draw.line(points, fill=color, width=7 - 3 * n)
                else:
                    for xx, yy in points:
                        draw.ellipse((xx - 2, yy - 2, xx + 2, yy + 2), fill=color)
            for off, v in [(0, axis.min()), (500, axis.max())]:
                draw.text((x + off, y + 232), f"{v:.1f} m", font=font(15), fill="#213b4d")
    image.save(OUT / "profiles.png")
    save("profiles", samples)


def run():
    sealed()
    check({p.name for p in OUT.iterdir()} == {"configuration.json", "freeze.json"}, "nonempty")
    start = time.perf_counter()
    z, a, rows = f.inputs()
    shape = a["labels"].shape
    with patch.object(m, "OUT", f.OUT):
        y = z["R5"] = q.load("R5", a).astype(float).ravel()
        h = rows["R5"] = q.cached("R5", a)
    base = rows["B0"]
    lab = a["flat"]
    wet = np.isin(lab, UNITS)
    check(np.array_equal(y[~wet], z["B0"][~wet], equal_nan=True), "R5 exterior")
    check(np.array_equal(h["d"], q.graph(y, a)["d"]), "cached D8")
    modifications = {}
    runtime = {}
    for mode in ("A", "B"):
        then = time.perf_counter()

        def propose(offset, mode=mode):
            if mode == "A":
                return plan(a, y + offset, base, h)
            return interface(a, z["A"] + offset, base, rows["A"])

        edits = propose(0)
        check(edits == propose(0), "determinism")
        for offset in (-800, 800):
            shifted = propose(offset)
            check(
                shifted.keys() == edits.keys()
                and all(abs(shifted[i] - offset - v) < 1e-8 for i, v in edits.items()),
                "translation",
            )
        parent = y if mode == "A" else z["A"]
        mask = wet if mode == "A" else a["bank"] & np.isin(np.arange(len(y)), PITS)
        check(all(mask[i] for i in edits), "scope")
        raw = apply_edits(parent, edits, len(y))
        candidate = z[mode] = raw.astype("float32").astype(float)
        check(np.array_equal(raw, candidate, equal_nan=True), "representability")
        check(np.array_equal(candidate[~mask], parent[~mask], equal_nan=True), "exterior")
        for block in (7, 128):
            check(
                np.array_equal(
                    apply_edits(parent, edits, block * a["width"]), candidate, equal_nan=True
                ),
                "partition",
            )
        row = rows[mode] = q.graph(candidate, a)
        valid = np.isfinite(candidate)
        check(np.array_equal(valid, np.isfinite(z["B0"])), "NoData")
        row["acc"] = r.accumulation(row["d"], valid)
        check((candidate[row["d"][valid]] <= candidate[valid]).all(), "uphill")
        modifications[mode] = [
            {"cell": i, "before": parent[i], "after": v} for i, v in edits.items()
        ]
        runtime[mode] = {
            "seconds": time.perf_counter() - then,
            "process_peak_bytes": r.peak_memory(),
        }
    save("interventions", modifications)
    selected, bad, counts, masks, timing = evaluate(a, z, rows)
    final = z[selected]
    row = rows[selected]
    with patch.object(r, "OUT", OUT), patch.object(q, "OUT", OUT):
        exported = q.surface("I19", final, a, "float32")
        check(
            np.array_equal(exported, final, equal_nan=True)
            and np.array_equal(q.graph(exported, a)["d"], row["d"]),
            "serialized receivers",
        )
        for key in ("B0", "R5"):
            q.surface("I19_minus_" + key, final - z[key], a, "float32")
        r.output_rasters("I19", final.reshape(shape), row, a["tr"])
        for key, values in {
            "conditioned": wet,
            "fallback": (lab > 0) & ~wet,
            "authorized": wet | ((lab == 0) & (final != y)),
            "water_edits": wet & (final != y),
            "land_edits": (lab == 0) & (final != y),
            "new_closed_land": (lab == 0) & row["closed"] & ~base["closed"],
        }.items():
            r.raster(key, values.reshape(shape).astype("uint8"), a["tr"])
        for mode, items in masks.items():
            for key, values in items.items():
                r.raster(mode + "_" + key + "_confidence", values.reshape(shape), a["tr"])
    visuals(a, z, rows, selected)
    retained = selected == "R5"
    decision = {
        "STATUS": "RETAIN_R5_EXPERIMENTAL" if retained else "PARTIAL_EXPERIMENTAL_UTILITY",
        "selected": selected,
        "HEAD": HEAD,
        "PREVIOUS_SHA256": PREV,
        "failures": bad,
        "counts": counts,
        "benchmark": timing,
        "construction": runtime,
        "NEXT_STAGE": "TARGETED_HYDRAULIC_EVIDENCE"
        if retained
        else "GEOGRAPHIC_AND_VISUAL_TRANSFER_EVALUATION",
        "independent": False,
        "production": False,
        "visual": True,
        "assisted": True,
        "controlled_extraction": "comparator only" if retained else "pilot with review",
        "checks": [
            "shared-context strips 7/128",
            "vertical offsets +/-800 before casting",
            "deterministic edits",
            "NoData",
            "D8 serialization",
            "acyclic",
            "scope",
        ],
        "seconds": time.perf_counter() - start,
        "peak_python_bytes": r.peak_memory(),
    }
    save(
        "result_manifest",
        {"decision": decision, "files": {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}},
    )
    save("decision", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))
    print(read(OUT / "decision.json"))


def verify():
    sealed()
    digest = sha(OUT / "result_manifest.json")
    verify_files(OUT, digest)
    check(read(OUT / "decision.json")["HEAD"] == HEAD, "result head")
    print("I19 VERIFIED", digest)


if __name__ == "__main__":
    {"--freeze": freeze, "--run": run, "--verify": verify}[sys.argv[1]]()
