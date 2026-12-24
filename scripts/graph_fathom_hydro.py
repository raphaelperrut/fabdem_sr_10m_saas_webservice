"""S02-I18. Joint constrained surface design with standalone R2 D8 validation."""

import heapq
import io
import math
import sys
import time
from unittest.mock import patch

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, eye, hstack, vstack

sys.dont_write_bytecode = True
import resolve_fathom_outlets as f  # noqa: E402

q, m, r, sha, read, check = f.q, f.m, f.r, f.sha, f.read, f.check
HEAD = "430a6bf0a55367a99f9b83b7714e32d733c9f8d9"
PREV = "e8c8522233d49aed0cc033fd7832ab31c027a1a44f6769537e8a1a09c6cf8bce"
OUT = r.e.BASE / "S02-I18-GRAPH-CONSTRAINED-HYDRO-ENFORCEMENT"
TEST = r.e.ROOT / "tests/unit/test_fathom_graph_hydro.py"
UNITS = [3, 5, 6]
MODES = ["B0", "HF", "R3", "R5", "I18"]
POLICY = {
    "units": UNITS,
    "thresholds_m2": list(r.AREAS),
    "evidence": (
        "R1 inferred orientations and R3/R4 local exit bands only. No documented "
        "secondary arm on these three reaches. Other units B0."
    ),
    "graph": (
        "Minimum cost from outlet on 8-neighbour water, distance squared to axis and"
        " upstream penalty. Shared terminal flats at zero head from R5 and adjacent "
        "fixed floor contacts. Strict receivers by steepest potential, then row-"
        "major. Flat links by original R2 spreading. No stream burning."
    ),
    "solver": (
        "One sparse HiGHS dual simplex L1 solve per reach, elevations relative to "
        "outlet, measured in Float32 spacings. Two ULP per grid step slope margin "
        "against every competitor. Fixed terrain and exit. Diagnostic residual LP "
        "only for conflict localization. No retries."
    ),
    "lateral": (
        "Retain B0 entry against best dry slope, prevent new wet wins at "
        "noncontributors. Require all B0 first units and verified R4/R5 recoveries, "
        "even on flats. Check original D8 after casting. Joint flat consistency is "
        "mandatory. Fallback whole unit on conflict."
    ),
    "accept": (
        "All three eligible units, zero B0 first contact losses, switches, new "
        "captures, closed land, new sinks, physical losses, lost certified "
        "tributaries or verified recoveries. Exact receivers after serialization. At"
        " 1/5/10 ha both pooled and conditioned require more stations and D8 "
        "connected cells than B0, at least R5 counts, median distance <= R5 + 1e-8 "
        "m, inside share >= B0, components <= B0, extra crossings <= B0 and below R5"
        " where R5 exceeds B0."
    ),
    "partial": (
        "At least one feasible unit, all physical and lateral gates and pooled D8 "
        "and station gains over B0 at every threshold. Reject on other scientific "
        "failure. Infeasible if no units feasible. Numerical failures block."
    ),
    "views": (
        "1 ha. Fixed NW 45 degree lighting, 10m pixels, no vertical exaggeration. "
        "Shared ranges within comparisons. Inspect R4 donors 552895 and 471327 and "
        "the three mixed-flat sites."
    ),
}


def save(name, obj):
    with patch.object(f, "OUT", OUT):
        f.save(name, obj)


def auth():
    check(sha(f.OUT / "result_manifest.json") == PREV, "R5 result")
    with patch.object(f, "HEAD", HEAD):
        f.verify()


def config():
    return {
        "policy": POLICY,
        "head": HEAD,
        "previous": PREV,
        "script": sha(__file__),
        "tests": sha(TEST),
    }


def freeze():
    auth()
    OUT.mkdir()
    save("configuration", config())
    save("freeze", {"sha256": sha(OUT / "configuration.json")})


def sealed():
    auth()
    check(
        read(OUT / "configuration.json") == config()
        and sha(OUT / "configuration.json") == read(OUT / "freeze.json")["sha256"],
        "freeze drift",
    )


def neighbours(i, w):
    for y, x in r.DIRS:
        yield i + y * w + x, math.hypot(y, x)


def flat_witnesses(b, lab, ref, protected, k, w, root, terminal):
    """matrix_a closed fixed equal-height dry component cannot split between a draining
    wet path and a dry terminal. At zero fall R2 uses the least index of the
    entire closed flat. The required outlet path includes a smaller wet/exterior id.
    """
    seen = set()
    result = []
    for start in np.flatnonzero(protected):
        if start in seen or not ref["closed"][start]:
            continue
        comp = [int(start)]
        seen.add(start)
        for i in comp:
            for j, _ in neighbours(i, w):
                if j not in seen and lab[j] == 0 and b[j] == b[start]:
                    seen.add(j)
                    comp.append(int(j))
        other = [i for i in comp if ref["first"][i] == 0]
        if other and (b[start] > b[terminal] or min(root, terminal) < min(comp)):
            result.append(
                {
                    "level": b[start],
                    "required_unit": k,
                    "required": [i for i in comp if protected[i]],
                    "no_capture": other,
                    "component": comp,
                    "terminal": terminal,
                    "root": root,
                }
            )
    return result


def graph(b, lab, k, root, w, geom, flat, lower, quantum):
    """Build a feasible ordering before prescribing gradient winners."""
    ids = np.flatnonzero(lab == k)
    s, dist = geom[:2]
    cost = {int(i): 0.0 for i in flat}
    queue = [(0.0, i) for i in cost]
    heapq.heapify(queue)
    while queue:
        c, i = heapq.heappop(queue)
        if cost[i] != c:
            continue
        for j, length in neighbours(i, w):
            if lab[j] != k:
                continue
            step = length * (1 + (dist[j] / 10) ** 2) + max(0.0, s[j] - s[i]) / 10
            v = max(c + 4 * quantum * step, lower.get(j, 0.0))
            if v < cost.get(j, np.inf):
                cost[j] = v
                heapq.heappush(queue, (v, int(j)))
    check(root in cost and len(cost) == len(ids), "mask connectivity")
    dest = {}
    for i in ids:
        if i in flat:
            continue
        score, j = max(
            (
                ((cost[i] - cost[j]) / length, -int(j))
                for j, length in neighbours(i, w)
                if lab[j] == k
            )
        )
        check(score > 0, "strict graph")
        dest[int(i)] = -j
    return dest


def optimize(b, ids, w, targets, flat, floor, bounds, quantum):
    """Variables in ULP above outlet. D8 slopes scaled by common 10 m spacing."""
    pos = {j: i for i, j in enumerate(ids)}
    n = len(ids)
    rr, cc, v, rhs, names = [], [], [], [], []

    def constraint(terms, bound, label):
        for j, x in terms:
            if j in pos:
                rr.append(len(rhs))
                cc.append(pos[j])
                v.append(x)
            else:
                bound -= x * (b[j] - floor) / quantum
        rhs.append(bound)
        names.append(label)

    for i, j in targets.items():
        adj = dict(neighbours(i, w))
        inv = 1 / adj[j]
        terms = [(j, inv), (i, -inv)]
        constraint(terms, -2, ("fall", i, j))
        for h, length in adj.items():
            if h != j:
                constraint(
                    terms + [(i, 1 / length), (h, -1 / length)], -2, ("competition", i, j, h)
                )
    for j, sign, limit, source in bounds:
        constraint([(j, sign)], sign * (limit - floor) / quantum, ("bank", source, j, sign))
    for i in flat:
        constraint([(i, 1.0)], 0, ("outlet_flat", int(i)))
    matrix_a = coo_matrix((v, (rr, cc)), shape=(len(rhs), n)).tocsr()
    eye_n = eye(n, format="csr")
    matrix = vstack(
        [
            hstack([matrix_a, coo_matrix(matrix_a.shape)]),
            hstack([eye_n, -eye_n]),
            hstack([-eye_n, -eye_n]),
        ],
        format="csr",
    )
    base = (b[ids] - floor) / quantum
    res = linprog(
        np.r_[np.zeros(n), np.ones(n)], A_ub=matrix, b_ub=np.r_[rhs, base, -base], method="highs-ds"
    )
    log = {
        "status": res.status,
        "message": res.message,
        "variables": 2 * n,
        "constraints": matrix.shape[0],
        "ulp_m": quantum,
        "iterations": res.nit,
    }
    if not res.success:
        if res.status == 2:
            # Witness only. Never emit a relaxed solution as terrain.
            witness = linprog(
                np.r_[np.zeros(n), np.ones(len(rhs))],
                A_ub=hstack([matrix_a, -eye(len(rhs))]),
                b_ub=rhs,
                method="highs-ds",
            )
            if witness.success:
                log["diagnostic_only_slacks"] = [
                    {"constraint": names[j], "ulp": x}
                    for j, x in enumerate(witness.x[n:])
                    if x > 1e-6
                ]
        return None, log
    y = b.copy()
    y[ids] = (floor + quantum * res.x[:n]).astype("float32")
    error = matrix_a @ ((y[ids] - floor) / quantum) - rhs
    log.update(
        l1_m=res.fun * quantum,
        max_cast_constraint_residual_ulp=float(error.max()),
        quantized_hard_errors=[names[j] for j in np.where(error > 1 + 1e-6)[0]],
    )
    return y, log


def solve(k, z, a, rows):
    start = time.perf_counter()
    lab, w = a["flat"], a["width"]
    root = a["roots"][k]
    b = z["B0"]
    ids = np.flatnonzero(lab == k)
    ref = rows["B0"]
    h = z["R5"]
    floor = h[root]
    quantum = float(np.spacing(np.float32(floor)))
    dry = lab == 0
    d = ref["d"]
    protected = np.zeros_like(dry)
    for key in ["R4", "R5"]:
        route = r.terminal(rows[key]["d"], np.arange(len(lab)) == root) == root
        protected |= (
            dry
            & (ref["first"] == k)
            & (rows["R3"]["first"] == 0)
            & (rows[key]["first"] == k)
            & route
        )
    path = m.trace(rows["R5"]["d"], root)
    check(2 in a["outlet"].ravel()[path], "exit band")
    mixed = flat_witnesses(b, lab, ref, protected, k, w, root, path[-1])
    banks = sorted({j for i in ids for j, _ in neighbours(i, w) if dry[j]})
    flat = set(map(int, ids[h[ids] == floor]))
    parent, _, _ = m.tree(np.zeros_like(b), lab, root, w, a["geom"])
    bounds = []
    lower = {}
    for i in banks:
        adj = dict(neighbours(i, w))
        best = max([0.0] + [(b[i] - b[j]) / length for j, length in adj.items() if dry[j]])
        for j, length in adj.items():
            if lab[j] != k:
                continue
            if b[i] == floor:
                flat.update(m.trace(parent, j))
            if ref["first"][i] != k:
                limit = b[i] - length * best
                lo = min(b[j], limit + (2 * quantum * length if best > 0 else 0))
                lower[j] = max(lower.get(j, 0), lo - floor)
                bounds.append((j, -1, lo, i))
            if d[i] == j:
                limit = b[i] - length * best
                bounds.append((j, 1, max(b[j], limit - 2 * quantum * length), i))
    targets = graph(b, lab, k, root, w, a["geom"], flat, lower, quantum)
    goal = np.full(len(ids), -1, np.int32)
    template = b.copy()
    template[ids] = floor + quantum
    template[list(flat)] = floor
    spread = q.graph(template, a)["d"]
    for n, i in enumerate(ids):
        goal[n] = targets.get(i, spread[i])
    full = spread.copy()
    full[ids] = goal
    r.accumulation(full, np.isfinite(b))
    y, info = optimize(b, ids, w, targets, flat, floor, bounds, quantum)
    info.update(
        unit=a["features"][k][1].name,
        root=root,
        external_path=path,
        flat_cells=len(flat),
        strict_edges=len(targets),
        mixed_flat_conflicts=mixed,
        protected=int(protected.sum()),
    )
    failures = []
    if mixed:
        # Every connected dry flat has one binary drain indicator. Opposing
        # requirements remain infeasible even in its continuous relaxation.
        count = len(mixed)
        test = linprog(
            np.zeros(count),
            A_eq=vstack([eye(count), eye(count)]),
            b_eq=np.r_[np.ones(count), np.zeros(count)],
            bounds=(0, 1),
            method="highs",
        )
        check(test.status == 2, "flat conflict certificate")
        info["component_feasibility"] = test.message
        failures.append("protected_recovery_vs_no_capture_on_fixed_flat")
    if y is None:
        failures.append("sparse_LP_" + str(info["status"]))
    else:
        trial = q.graph(y, a)
        actual = trial["d"]
        info["receiver_mismatch_ids"] = ids[actual[ids] != goal].tolist()
        info["unrouted_to_root"] = ids[
            r.terminal(actual, np.arange(len(lab)) == root)[ids] != root
        ].tolist()
        info["first_contact_changes"] = np.flatnonzero(
            dry & (trial["first"] != ref["first"])
        ).tolist()
        info["lost_recovery"] = np.flatnonzero(protected & ~trial["hit"]).tolist()
        info["new_closed"] = np.flatnonzero(dry & trial["closed"] & ~ref["closed"]).tolist()
        for key in [
            "quantized_hard_errors",
            "receiver_mismatch_ids",
            "unrouted_to_root",
            "first_contact_changes",
            "lost_recovery",
            "new_closed",
        ]:
            if info[key]:
                failures.append(key)
        if not q.reaches(actual, root, root, a["outlet"].ravel()):
            failures.append("outlet")
    info.update(failures=failures, seconds=time.perf_counter() - start)
    np.savez_compressed(
        OUT / f"target_{k}.npz",
        ids=ids,
        target=goal,
        flat=np.isin(ids, list(flat)),
        donors=np.flatnonzero(protected),
        bank_constraints=np.asarray(bounds),
        trial_d8=actual[ids] if y is not None else np.array([], dtype=int),
    )
    return (None if failures else y[ids]), info


def visuals(a, z, rows):
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        return ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size)

    modes = ["B0", "R5", "I18"]
    shape = a["labels"].shape
    lab = a["flat"]
    w = a["width"]
    t, dist, _ = a["geom"]

    def page(title, subtitle, size):
        im = Image.new("RGB", size, "#f5f7f9")
        pen = ImageDraw.Draw(im)
        pen.text((20, 12), title, font=font(26), fill="#102e44")
        pen.text((20, 49), subtitle, font=font(17), fill="#36566b")
        for col, key in enumerate(modes):
            pen.text((20 + col * 430, 82), key, font=font(21), fill="#0d5067")
        return im, pen

    def window(centre, n):
        y, x = divmod(int(centre), w)
        return np.s_[y - n : y + n, x - n : x + n]

    def panel(sl, key, kind, size, lo, hi):
        u = z[key].reshape(shape)[sl]
        mask = a["labels"][sl] > 0
        row = rows[key]
        if kind == "relief":
            dy, dx = np.gradient(u, 10.0)
            light = np.clip((0.7071 + 0.5 * (dx + dy)) / np.sqrt(1 + dx**2 + dy**2), 0, 1)
            p = np.clip((u - lo) / (hi - lo), 0, 1)[..., None]
            rgb = ((1 - p) * [159, 198, 175] + p * [238, 192, 136]) * (
                0.48 + light[..., None] * 0.69
            )
        elif kind == "delta":
            delta = u - z["B0"].reshape(shape)[sl]
            p = np.clip(abs(delta) / hi, 0, 1)[..., None]
            rgb = (1 - p) * 246 + p * np.where((delta > 0)[..., None], [193, 56, 24], [19, 91, 177])
        else:
            rgb = np.where(mask[..., None], [139, 205, 229], [232, 231, 224])
            if kind == "capture":
                b = rows["B0"]["first"]
                x = row["first"]
                for select, color in [
                    ((b > 0) & (x == 0), [202, 59, 42]),
                    ((b == 0) & (x > 0), [135, 47, 173]),
                    ((b > 0) & (b != x) & (x > 0), [235, 154, 0]),
                    ((b > 0) & (b == x) & (rows["R3"]["first"] == 0), [0, 139, 94]),
                ]:
                    rgb[(select & (lab == 0)).reshape(shape)[sl]] = color
        image = Image.fromarray(np.nan_to_num(rgb).clip(0, 255).astype("uint8")).resize(
            (size, size), Image.Resampling.NEAREST
        )
        draw = ImageDraw.Draw(image)
        scale = size / u.shape[0]
        if kind in ["water", "relief"]:
            cells = np.where(row["acc"].reshape(shape)[sl] >= 100)
            for y, x in zip(*cells, strict=True):
                i = (y + sl[0].start) * w + x + sl[1].start
                yy, xx = divmod(int(row["d"][i]), w)
                if row["d"][i] != i:
                    draw.line(
                        (
                            (x + 0.5) * scale,
                            (y + 0.5) * scale,
                            (xx - sl[1].start + 0.5) * scale,
                            (yy - sl[0].start + 0.5) * scale,
                        ),
                        fill="#071f52",
                        width=3,
                    )
        line = 100 if size / scale < 100 else 500
        draw.rectangle((3, size - 26, 12 + line * scale / 10, size - 3), fill="white")
        draw.line((7, size - 8, 7 + line * scale / 10, size - 8), fill="black", width=2)
        draw.text((8, size - 25), str(line) + " m", font=font(13), fill="black")
        return image

    def grid(name, title, subtitle, views):
        im, pen = page(title, subtitle, (1310, 120 + 450 * len(views)))
        for j, (label, sl, kind) in enumerate(views):
            y = 116 + j * 450
            data = np.stack([z[key].reshape(shape)[sl] for key in modes])
            lo, hi = np.nanmin(data), np.nanmax(data)
            if kind == "relief":
                label += f"    {lo:.1f} – {hi:.1f} m"
            if kind == "delta":
                hi = max(0.01, float(np.nanmax(abs(data - data[0]))))
                label += f"    ±{hi:.2f} m"
            pen.text((20, y), label, font=font(16), fill="#173f50")
            for col, key in enumerate(modes):
                im.paste(panel(sl, key, kind, 415, lo, hi), (20 + 430 * col, y + 24))
        im.save(OUT / (name + ".png"))

    for k in UNITS:
        ids = np.flatnonzero(lab == k)
        ys, xs = np.divmod(ids, w)
        mid = (int(ys.max() + ys.min()) // 2) * w + int(xs.min() + xs.max()) // 2
        sl = window(mid, 15 + int(max(np.ptp(ys), np.ptp(xs))) // 2)
        grid(
            "comparison_" + str(k),
            f"Rio do Sul  /  {a['features'][k][1].name}  /  D8 ≥ 1 ha",
            "Norte acima | NW 45° | diferença negativa azul, positiva vermelha",
            [
                ("Relevo e canais", sl, "relief"),
                ("Máscara e vetores D8", sl, "water"),
                ("Diferença para B0", sl, "delta"),
                (
                    "Perda vermelha, retorno vs R3 verde, ganho roxo, troca laranja",
                    sl,
                    "capture",
                ),
            ],
        )
    grid(
        "montage",
        "Rio do Sul   /   comparação de drenagem   •   D8 ≥ 1 ha",
        "Norte acima | água azul-clara | canal azul-escuro | escala por linha",
        [
            ("660776423    /    relevo NW 45° e ramificação", window(552895, 48), "relief"),
            ("660776423    /    ramificações paralelas", window(552895, 34), "water"),
            ("660945739    /    entrada lateral", window(1388821, 34), "water"),
        ],
    )
    grid(
        "details",
        "Entradas e ramificações   /   D8 ≥ 1 ha",
        "Recortes de 600 m   •   mesmos limites por linha   •   norte acima",
        [(str(i), window(i, 30), "water") for i in (471327, 502886, 775561, 1357352, 1274407)],
    )
    im = Image.new("RGB", (1300, 1060), "white")
    pen = ImageDraw.Draw(im)
    pen.text(
        (30, 12),
        "Perfis (m)   /   B0 azul largo     R5 laranja     I18 preto pontilhado",
        font=font(23),
        fill="#112941",
    )
    samples = {}
    for j, k in enumerate(UNITS):
        ids = np.flatnonzero(lab == k)
        line = a["features"][k][1].line
        for col in range(2):
            if col == 0:
                index = [
                    ids[np.argmin((t[ids] - p) ** 2 + dist[ids] ** 2)]
                    for p in np.arange(0, line.length, 10)
                ]
                axis = np.arange(len(index)) * 10
            else:
                centre = t[ids[np.argmin(abs(t[ids] - line.length / 2))]]
                idx = ids[abs(t[ids] - centre) <= 6]
                mid = line.interpolate(centre)
                tangent = np.array(line.interpolate(centre + 5).coords[0]) - np.array(
                    line.interpolate(centre - 5).coords[0]
                )
                offset = (
                    (r.xy(idx, a["tr"], w) - np.array(mid.coords[0]))
                    @ np.array([-tangent[1], tangent[0]])
                    / np.linalg.norm(tangent)
                )
                index = idx[np.argsort(offset)]
                axis = np.sort(offset)
            values = np.stack([z[key][index] for key in modes])
            samples[f"{k}_{col}"] = {
                "x_m": axis.tolist(),
                "ids": np.asarray(index).tolist(),
                "values": values.tolist(),
                "modes": modes,
            }
            x, y = 88 + col * 640, 100 + 330 * j
            lo, hi = values.min() - 0.05, values.max() + 0.05
            pen.text(
                (x, y - 36),
                a["features"][k][1].name
                + ("   longitudinal" if col == 0 else "   transversal central"),
                fill="#112941",
                font=font(19),
            )
            for val in np.linspace(lo, hi, 5):
                v = y + 220 * (hi - val) / (hi - lo)
                pen.line((x, v, x + 525, v), fill="#c4d3db")
                pen.text((x - 70, v - 8), f"{val:.2f}", fill="black", font=font(15))
            for ix, (color, width) in enumerate([("#2899d1", 7), ("#ed7628", 4), ("#12212b", 2)]):
                points = list(
                    zip(
                        x + 525 * (axis - axis.min()) / max(1, np.ptp(axis)),
                        y + 220 * (hi - values[ix]) / (hi - lo),
                        strict=True,
                    )
                )
                if ix < 2:
                    pen.line(points, fill=color, width=width)
                else:
                    for xx, yy in points:
                        pen.ellipse((xx - 2, yy - 2, xx + 2, yy + 2), fill=color)
            pen.text((x, y + 234), f"{axis.min():.1f} m", fill="black", font=font(15))
            pen.text((x + 450, y + 234), f"{axis.max():.1f} m", fill="black", font=font(15))
    im.save(OUT / "profiles.png")
    save("profiles", samples)


def assess(scores, sub, balances, accepted, logs):
    if any(x["status"] not in [0, 2] for x in logs.values()):
        return "BLOCKED_IMPLEMENTATION", ["solver"]
    if not accepted:
        return "INFEASIBLE_HYDRAULIC_CONSTRAINTS", ["no_feasible_reach"]
    bad = []
    safe = True
    if accepted != UNITS:
        bad.append("coverage")
    for label, table in [("all", scores), ("conditioned", sub)]:
        for area in map(str, r.AREAS):
            b, h, x = [table[k][area]["pooled"] for k in ["B0", "R5", "I18"]]
            for key in ["d8_connected_cells", "crossed"]:
                if x[key] <= b[key] or x[key] < h[key]:
                    bad.append(label + area + key)
                if label == "all" and x[key] <= b[key]:
                    safe = False
            if x["centerline_m"]["median"] > h["centerline_m"]["median"] + 1e-8:
                bad.append(label + area + "alignment")
            if x["inside_fraction"] < b["inside_fraction"] or x["components"] > b["components"]:
                bad.append(label + area + "network")
            if x["extra_parallel"] > b["extra_parallel"]:
                bad.append(label + area + "parallel")
            if x["lost_connected_inbound"]:
                bad.append(label + area + "tributary")
                safe = False
    for key in [
        "lost",
        "switched",
        "gained",
        "closed_land",
        "new_water_sinks",
        "lost_verified_R4",
        "lost_physical_cells",
        "lost_external_cells",
    ]:
        if balances["I18"]["pooled"][key]:
            bad.append(key)
            safe = False
    if not bad:
        return "PASS_GRAPH_CONSTRAINED_PILOT", []
    return ("PARTIAL_GRAPH_CONSTRAINED_RECOVERY" if safe else "REJECT_GRAPH_CONSTRAINED_PILOT"), bad


def run():
    sealed()
    start = time.perf_counter()
    z, a, rows = f.inputs()
    with patch.object(m, "OUT", f.OUT):
        z["R5"] = q.load("R5", a).astype(float).ravel()
        rows["R5"] = q.cached("R5", a)
    z["HF"] = q.data()[0]["HF"].ravel()
    rows["HF"] = q.cached("HF", a)
    lab = a["flat"]
    shape = a["labels"].shape
    y = z["B0"].copy()
    accepted = []
    logs = {}
    for k in UNITS:
        solution, info = solve(k, z, a, rows)
        logs[k] = info
        print(k, info["status"], info["failures"], flush=True)
        if solution is not None:
            accepted.append(k)
            y[lab == k] = solution
    save("solver", logs)
    wet = np.isin(lab, accepted)
    check(np.array_equal(y[~wet], z["B0"][~wet], equal_nan=True), "scope")
    before = q.graph(y, a)
    with patch.object(q, "OUT", OUT), patch.object(r, "OUT", OUT):
        z["I18"] = q.surface("I18", y, a, "float32")
        for mode in ["B0", "R5"]:
            q.surface("I18_minus_" + mode, y - z[mode], a, "float32")
        for key, mask in [("conditioned", wet), ("fallback", (lab > 0) & ~wet)]:
            r.raster(key, mask.reshape(shape).astype("uint8"), a["tr"])
    check(np.array_equal(z["I18"], y, equal_nan=True), "Float32 terrain")
    rows["I18"] = q.graph(z["I18"], a)
    new = rows["I18"]
    check(np.array_equal(new["d"], before["d"]), "serialized D8")
    new["acc"] = r.accumulation(new["d"], np.isfinite(y))
    for k in accepted:
        with np.load(OUT / f"target_{k}.npz") as graph_data:
            check(np.array_equal(new["d"][graph_data["ids"]], graph_data["target"]), "interface")
    with patch.object(r, "OUT", OUT):
        r.output_rasters("I18", y.reshape(shape), new, a["tr"])
    np.savez_compressed(OUT / "actual.npz", receiver=new["d"], first=new["first"], shape=shape)
    scores, sub, focus = {}, {}, {}
    path = OUT / "channels.geojsonl"
    cache = read(f.OUT / "metrics.json")
    cache["HF"] = read(q.OUT / "metrics.json")["HF"]
    with path.open("x") as stream:
        for key in MODES:
            rows[key] = q.original_info(key, rows[key], z[key].reshape(shape), a)
            scores[key], _ = m.measure(rows[key], rows["B0"], a, a["geom"], key, stream)
            if key != "I18":
                check(scores[key] == cache[key], "cached metrics " + key)
            for subset, table in [(UNITS, focus), (accepted, sub)]:
                if not subset:
                    continue
                zone = np.where(np.isin(a["zone"], subset), a["zone"], 0)
                scope = dict(a, zone=zone, features={k: a["features"][k] for k in subset})
                geom = tuple(np.where(zone.ravel() > 0, v, np.nan) for v in a["geom"])
                table[key], _ = m.measure(rows[key], rows["B0"], scope, geom, key, io.StringIO())
    with patch.object(m, "OUT", OUT), patch.object(m, "MODES", MODES):
        m.vectorize(path, scores)
    with (
        patch.object(f, "OUT", OUT),
        patch.object(f, "MODES", [*MODES, "R4"]),
        patch.dict(f.CONFIG, condition=accepted),
    ):
        rows["R4"] = q.original_info("R4", rows["R4"], z["R4"].reshape(shape), a)
        bal = f.balances(a, z, rows)
    (OUT / "exceptions.npz").rename(OUT / "R5_exceptions.npz")
    save("metrics", scores)
    save("eligible_metrics", focus)
    save("conditioned_metrics", sub or {"status": "NO_CONDITIONED_AREA", "cells": 0})
    save("balance", bal)
    visuals(a, z, rows)
    status, failures = assess(scores, sub, bal, accepted, logs)
    decision = {
        "STATUS": status,
        "HEAD": HEAD,
        "PREVIOUS_SHA256": PREV,
        "freeze": sha(OUT / "freeze.json"),
        "accepted": accepted,
        "conditioned_cells": int(wet.sum()),
        "fallback_cells": int(((lab > 0) & ~wet).sum()),
        "failures": failures,
        "counts": bal["I18"]["pooled"],
        "unchanged_outside": True,
        "serialized_receivers_identical": True,
        "acyclic": True,
        "production_change": False,
        "independent": False,
        "training_steps": 0,
        "seconds": time.perf_counter() - start,
        "peak_python_bytes": r.peak_memory(),
        "NEXT_STAGE": "GEOGRAPHIC_TRANSFER_TESTING"
        if status == "PASS_GRAPH_CONSTRAINED_PILOT"
        else "TARGETED_HYDRAULIC_VALIDATION_OF_MIXED_FLATS",
    }
    save(
        "result_manifest",
        {"decision": decision, "files": {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}},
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
    print("I18 VERIFIED", digest)


if __name__ == "__main__":
    {"--freeze": freeze, "--run": run, "--verify": verify}[sys.argv[1]]()
