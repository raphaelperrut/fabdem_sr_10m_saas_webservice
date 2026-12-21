"""Hydraulic units on a common metric, north-up 10 m grid. No DEM-derived boundaries."""

from collections import deque
from dataclasses import dataclass

import numpy as np
import shapely as sh
from scipy.ndimage import binary_dilation, label
from scipy.optimize import isotonic_regression

CONFIG = {
    "pixel_m": 10,
    "station_m": 40,
    "water_min": 6,
    "bank_min": 2,
    "bank_weight": 0.2,
    "junction_max_difference_m": 1.0,
    "adjacency": 8,
    "profile": "weighted PAVA decreasing",
    "boundary": "strict polygon interior at cell centre",
    "drainage": "nonincreasing D8 to supplied outlets",
}
D8 = np.ones((3, 3), bool)


@dataclass(frozen=True)
class Unit:
    name: str
    kind: str
    polygon: object
    verified: bool = False
    line: object = None
    downstream_known: bool = False
    start: str = ""
    end: str = ""
    # Lake and reservoir node labels share levels with declared river ends.
    node: str = ""


def coords(shape, origin):
    row, col = np.indices(shape)
    return origin[0] + 10 * col + 5, origin[1] - 10 * row - 5


def connected(z, water, outlets):
    """Reverse traversal includes flats, but never steps over a higher saddle."""
    active = water & np.isfinite(z)
    seen = active & outlets
    queue = deque(zip(*np.nonzero(seen), strict=False))
    h, w = z.shape
    while queue:
        i, j = queue.popleft()
        for y in range(max(0, i - 1), min(h, i + 2)):
            for x in range(max(0, j - 1), min(w, j + 2)):
                if active[y, x] and not seen[y, x] and z[y, x] >= z[i, j]:
                    seen[y, x] = True
                    queue.append((y, x))
    return seen


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def station(unit, x, y, n):
    distance = sh.line_locate_point(unit.line, sh.points(x, y))
    return np.minimum(n - 1, (distance * n / unit.line.length).astype(int))


def prepare(u, mask, all_water, valid, x, y, b):
    require(u.verified, "unverified banks or boundary")
    require(u.kind in ("river", "lake", "reservoir"), "unsupported feature")
    require(u.polygon.geom_type == "Polygon" and u.polygon.is_valid, "ambiguous polygon")
    require(label(mask, D8)[1] == 1, "disconnected or empty water body")
    m = mask & valid
    require(label(m, D8)[1] == 1, "NoData or structure splits hydraulic unit")
    bank = binary_dilation(mask, D8) & ~all_water & valid
    idx = np.full(b.shape, -1, int)
    if u.kind != "river":
        require(m.sum() >= CONFIG["water_min"], "insufficient lake samples")
        idx[m] = 0
        return idx, np.array([np.median(b[m])]), np.array([m.sum()]), {}
    require(u.downstream_known, "unknown downstream direction")
    line = u.line
    require(
        line is not None
        and line.geom_type == "LineString"
        and line.is_simple
        and not line.is_ring
        and line.length >= 80
        and u.polygon.covers(line),
        "unreliable centerline",
    )
    n = int(line.length // CONFIG["station_m"])
    idx[m] = station(u, x[m], y[m], n)
    bins = station(u, x[bank], y[bank], n)
    levels = []
    sizes = []
    for i in range(n):
        cells = idx == i
        vals = b[cells]
        banks = b[bank][bins == i]
        require(
            len(vals) >= CONFIG["water_min"] and len(banks) >= CONFIG["bank_min"],
            "insufficient bank or water samples",
        )
        require(label(cells, D8)[1] == 1, "ambiguous cross-section")
        # Two-sided bank evidence from signed cross products at station midpoint.
        p, q = [line.interpolate((i + d) / n, normalized=True) for d in (0.45, 0.55)]
        side = (q.x - p.x) * (y[bank][bins == i] - p.y) - (q.y - p.y) * (x[bank][bins == i] - p.x)
        require((side < 0).any() and (side > 0).any(), "single bank")
        med = np.median(vals)
        cap = np.median(np.abs(vals - med))
        estimate = np.median([np.median(banks[side < 0]), np.median(banks[side > 0])])
        levels.append(med + CONFIG["bank_weight"] * np.clip(estimate - med, -cap, cap))
        sizes.append(len(vals))
    require(not u.start or u.start != u.end, "cyclic reach")
    return (
        idx,
        np.array(levels),
        np.array(sizes),
        {k: i for k, i in ((u.start, 0), (u.end, n - 1)) if k},
    )


def flatten(base, units, origin, protected, outlets, mode="integrated", partition=128):
    """Fit globally before partitioned writes. Protected cells carry dams, drops or outlet works."""
    require(mode in ("river", "lake", "integrated") and partition > 0, "mode or partition")
    b = np.asarray(base, dtype=float)
    x, y = coords(b.shape, origin)
    require(len({u.name for u in units}) == len(units), "duplicate unit identifiers")
    units = {u.name: u for u in units}
    require(units, "missing or duplicate unit identifiers")
    masks = {k: sh.contains_xy(u.polygon, x, y) for k, u in units.items()}
    water = np.logical_or.reduce(list(masks.values()))
    valid = np.isfinite(b) & ~protected
    reasons = {}
    work = {}
    for k, u in units.items():
        try:
            work[k] = prepare(u, masks[k], water, valid, x, y, b)
        except ValueError as exc:
            reasons[k] = str(exc)

    def nodes(u):
        return {u.start, u.end, u.node} - {""}

    edges = []
    for k, u in units.items():
        for j in units:
            if j <= k:
                continue
            common = nodes(u) & nodes(units[j])
            touch = (binary_dilation(masks[k] & valid, D8) & masks[j] & valid).any()
            if (masks[k] & masks[j]).any() or (touch and len(common) != 1):
                reasons[j] = reasons[k] = "overlap or undeclared hydraulic contact"
            if common:
                edges.append((k, j))
    levels = {}
    anchors = {}
    for node in sorted(set().union(*(nodes(u) for u in units.values()))):
        keys = [k for k, u in units.items() if node in nodes(u)]
        if len(keys) < 2:
            continue
        if any(k not in work for k in keys):
            continue
        pools = [k for k in keys if units[k].kind != "river"]
        vals = [work[k][1][work[k][3].get(node, 0)] for k in keys]
        if len(pools) > 1 or np.ptp(vals) > CONFIG["junction_max_difference_m"]:
            reasons[keys[0]] = "incompatible water levels"
            continue
        anchors[node] = work[pools[0]][1][0] if pools else np.median(vals)
        for k in keys:
            idx, _, _, mapping = work[k]
            contact = binary_dilation(
                np.logical_or.reduce([masks[j] & valid for j in keys if j != k]), D8
            ) & (idx >= 0)
            if not contact.any() or not (idx[contact] == mapping.get(node, 0)).all():
                reasons[k] = "ambiguous junction station"
    for k, (_idx, obs, sizes, _mapping) in work.items():
        u = units[k]
        fit = isotonic_regression(obs, weights=sizes, increasing=False).x.copy()
        upper = anchors.get(u.start, np.inf)
        lower = anchors.get(u.end, -np.inf)
        if lower > upper:
            reasons[k] = "incompatible downstream levels"
        fit = np.clip(fit, lower, upper)
        if np.isfinite(upper):
            fit[0] = upper
        if np.isfinite(lower):
            fit[-1] = lower
        levels[k] = fit
    # Treat a connected junction network atomically, including abstentions.
    groups = [{k} for k in units]
    for a, c in edges:
        left = next(g for g in groups if a in g)
        right = next(g for g in groups if c in g)
        if left != right:
            left.update(right)
            groups.remove(right)
    out = b.copy()
    enabled = set()
    for group in groups:
        if group.intersection(reasons):
            for k in group:
                reasons.setdefault(k, "connected to unsupported feature")
            continue
        domain = np.logical_or.reduce([masks[k] for k in group]) & valid
        trial = b.copy()
        active = set()
        for k in sorted(group):
            u = units[k]
            if mode != "integrated" and (u.kind == "river") != (mode == "river"):
                continue
            active.add(k)
            idx = work[k][0]
            for start in range(0, len(b), partition):
                sl = slice(start, start + partition)
                take = idx[sl] >= 0
                trial[sl][take] = levels[k][idx[sl][take]]
        if not active:
            continue
        old = connected(b, domain, outlets)
        new = connected(trial, domain, outlets)
        # Partial comparisons may not create an uphill step at an untreated interface.
        mismatch = False
        for k in group:
            u = units[k]
            if u.kind != "river":
                continue
            for node, i in ((u.start, 0), (u.end, -1)):
                if node not in anchors:
                    continue
                reach = np.median(trial[work[k][0] == (i % len(levels[k]))])
                for j in group:
                    if units[j].node == node:
                        contact = binary_dilation(masks[k], D8) & masks[j] & valid
                        if not contact.any():
                            mismatch = True
                            continue
                        surface = np.median(trial[contact])
                        mismatch |= reach < surface if i == -1 else reach > surface
        if (
            mismatch
            or (old & ~new).any()
            or (mode == "integrated" and (domain & outlets).any() and (domain & ~new).any())
        ):
            for k in active:
                reasons[k] = "outlet or internal barrier"
            continue
        out[domain] = trial[domain]
        enabled.update(active)
    return out, {
        "masks": masks,
        "water": water,
        "applied": sorted(enabled),
        "abstained": reasons,
        "stations": {k: a[0] for k, a in work.items()},
        "levels": levels,
    }
