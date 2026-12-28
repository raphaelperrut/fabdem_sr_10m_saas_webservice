"""Vetor final de drenagem: linhas suavizadas, conectadas e sem cabeceiras curtas espurias.

Cada rio e tratado como uma linha continua da foz a cabeceira (doador de maior area), suavizada
com as pontas fixas. Afluentes terminam no vertice ja suavizado do rio principal, o que preserva
as confluencias. ``measure`` compara com a mesma regua de condition_fathom_breach.
"""

import argparse
import json
import os
import subprocess
from pathlib import Path

import numpy as np
import rasterio
import shapely as sh
from scipy.ndimage import gaussian_filter1d, maximum_filter
from scipy.spatial import cKDTree

import condition_fathom_breach as c


def smooth(xy, sigma):
    """Gaussiana ao longo da linha; a reflexao pontual mantem as duas pontas no lugar."""
    n = min(len(xy) - 1, int(4 * sigma) + 1)
    if sigma <= 0 or n < 2:
        return xy
    head = 2 * xy[0] - xy[n:0:-1]
    tail = 2 * xy[-1] - xy[-2 : -n - 2 : -1]
    out = gaussian_filter1d(np.vstack([head, xy, tail]), sigma, axis=0, mode="nearest")[n:-n]
    out[0], out[-1] = xy[0], xy[-1]
    return out


def strokes(cells, dest, acc, z):
    """Rios da foz para a cabeceira, do maior para o menor; todos os indices sao posicoes."""
    order = np.lexsort((z[cells], -acc[cells]))
    cells = cells[order]
    pos = np.full(dest.size, -1, np.int64)
    pos[cells] = np.arange(len(cells))
    down = pos[dest[cells]]
    down[down == np.arange(len(cells))] = -1
    main = np.full(len(cells), -1, np.int64)
    has = np.flatnonzero(down >= 0)[::-1]
    main[down[has]] = has  # ordem decrescente de area: o ultimo gravado e o maior doador
    seen = np.zeros(len(cells), bool)
    out = []
    for i in range(len(cells)):
        if seen[i]:
            continue
        path = []
        j = i
        while j >= 0:
            path.append(j)
            seen[j] = True
            j = main[j]
        out.append((down[i], np.array(path)))
    return cells, out


def prune(cells, dest, z, gain):
    """Mantem as subarvores cuja soma de ganho e positiva; o que fica segue conectado a foz.

    A ordem vem da cota do MDT condicionado, sempre decrescente no fluxo: a area em float32
    empata acima de 2^24 celulas.
    """
    cells = cells[np.argsort(-z[cells], kind="stable")]
    pos = np.full(dest.size, -1, np.int64)
    pos[cells] = np.arange(len(cells))
    down = pos[dest[cells]]
    total = gain[cells].astype(float).tolist()
    down = np.where(down == np.arange(len(cells)), -1, down).tolist()
    for i, j in enumerate(down):
        if j >= 0 and total[i] > 0:
            total[j] += total[i]
    keep = [False] * len(cells)
    for i in range(len(cells) - 1, -1, -1):
        j = down[i]
        keep[i] = total[i] > 0 and (j < 0 or keep[j])
    return cells[np.array(keep, bool)]


def merge_parallel(cells, rivers, width, reach=3, run=8, gap=5):
    """Encurta o afluente que corre colado ao rio maior e o liga onde ele de fato se afasta.

    Em vale plano o D8 leva o afluente lado a lado com o rio por varias celulas. ``reach`` e a
    distancia que conta como colado, ``run`` o trecho minimo e ``gap`` a folga tolerada.
    """
    k = np.arange(-reach, reach + 1)
    dy, dx = (v.ravel() for v in np.meshgrid(k, k, indexing="ij"))
    near = np.argsort(dy**2 + dx**2, kind="stable")
    near = near[(dy**2 + dx**2)[near] <= reach**2]
    step = dy[near] * width + dx[near]
    owner = np.full(int(cells.max()) + (reach + 1) * (width + 1), -1, np.int64)
    alias = {}
    out = []
    for toe, path in rivers:
        toe = alias.get(toe, toe)
        if toe >= 0:
            side = cells[path][:, None] % width + dx[near]
            there = cells[path][:, None] + step
            # Na borda do raster o indice linear emendaria com o lado oposto.
            inside = (side >= 0) & (side < width) & (there >= 0)
            around = np.where(inside, owner[np.maximum(there, 0)], -1)
            close = np.flatnonzero((around >= 0).any(1))
            if len(close) and close[0] <= gap:
                stop = np.flatnonzero(np.diff(close) > gap)
                last = close[stop[0]] if len(stop) else close[-1]
                if last >= run:
                    first = (around >= 0).argmax(1)
                    ok = close[close <= last]
                    k = np.searchsorted(ok, np.arange(last + 1), side="right") - 1
                    pick = ok[np.maximum(k, 0)]
                    for i, j in enumerate(pick):
                        alias[int(path[i])] = int(around[j, first[j]])
                    toe = alias[int(path[last])]
                    path = path[last + 1 :]
        if len(path):
            owner[cells[path]] = path
            out.append((toe, path))
    return out


def stream_cells(domain, arm, ha, weight=None, tau=None):
    """Celulas de canal e os vetores do dominio de que o tracado precisa."""
    folder = c.OUT / domain
    with rasterio.open(folder / f"{arm}_d8.tif") as ds:
        dest = c.receivers(ds.read(1))
    with rasterio.open(folder / f"{arm}_acc.tif") as ds:
        acc = np.nan_to_num(ds.read(1)).ravel()
    with rasterio.open(folder / f"{arm}.tif") as ds:
        z = ds.read(1).ravel()
    if weight is None:
        stream = acc >= ha * 1e4 / c.CELL**2
    else:
        with rasterio.open(weight) as ds:
            stream = ds.read(1).ravel() >= ha
    cells = np.flatnonzero(stream)
    if tau is not None:
        with rasterio.open(folder / f"canal/{c.CANAL}.tif") as ds:
            gain = maximum_filter(ds.read(1), 3).ravel() - tau
        cells = prune(cells, dest, z, gain)
    return cells, dest, acc, z


def descend(ground, cells, dest, z, drop=0.001):
    """Rebaixa so o necessario para o leito descer sempre; devolve o MDT e o corte por celula."""
    out = ground.ravel().copy()
    cells = cells[np.argsort(-z[cells], kind="stable")]
    bed = dict(zip(cells.tolist(), out[cells].astype(float).tolist(), strict=True))
    for i, j in zip(cells.tolist(), dest[cells].tolist(), strict=True):
        if j != i and j in bed:
            bed[j] = min(bed[j], bed[i] - drop)
    out[cells] = [bed[i] for i in cells.tolist()]
    return out.reshape(ground.shape), ground.ravel()[cells] - out[cells]


def network(domain, arm, ha, sigma, min_len, simplify=1.5, weight=None, tau=None):
    """``weight``: raster acumulado que substitui a area no corte (``ha`` vira o limiar dele).

    ``tau``: poda por probabilidade de canal; cada celula vale a probabilidade menos ``tau``.
    """
    box = c.use(domain)
    width = c.grid(box)[1][1]
    cells, dest, acc, z = stream_cells(domain, arm, ha, weight, tau)
    cells, rivers = strokes(cells, dest, acc, z)
    if tau is not None:
        rivers = merge_parallel(cells, rivers, width)
    xy = np.column_stack(
        [box[0] + (cells % width + 0.5) * c.CELL, box[3] - (cells // width + 0.5) * c.CELL]
    )
    fed = np.zeros(len(cells), bool)
    kept = []
    # Do menor para o maior: um rio curto so sai se nada desagua nele.
    for toe, path in reversed(rivers):
        line = xy[np.r_[toe, path]] if toe >= 0 else xy[path]
        size = np.hypot(*np.diff(line, axis=0).T).sum()
        if toe >= 0 and size < min_len and not fed[path].any():
            continue
        if toe >= 0:
            fed[toe] = True
        kept.append((toe, path))
    new = xy.copy()
    geoms, area = [], []
    for toe, path in reversed(kept):
        line = np.vstack([new[toe], xy[path]]) if toe >= 0 else xy[path]
        if len(line) < 2:
            continue
        line = smooth(line, sigma)
        k = int(toe >= 0)
        new[path] = line[k:]
        # Corta nas confluencias, da foz para montante, e grava no sentido do fluxo.
        cuts = np.flatnonzero(fed[path]) + k
        cuts = np.unique(np.r_[0, cuts, len(line) - 1])
        for a, b in zip(cuts[:-1], cuts[1:], strict=True):
            geoms.append(sh.LineString(line[a : b + 1][::-1]))
            q = path[min(max(a + 1 - k, 0), len(path) - 1)]
            area.append(acc[cells[q]] * c.CELL**2 / 1e4)
    geoms = np.array(geoms)
    if simplify:
        geoms = sh.simplify(geoms, simplify, preserve_topology=True)
    return geoms, np.array(area)


def score(geoms, ref, zone, ref_box):
    zb = c.ZONES[zone][1]
    zb = tuple(f(p, q) for f, p, q in zip((max, max, min, min), zb, ref_box, strict=True))
    near = sh.box(*zb).buffer(300)
    a, wa = c.densify(geoms[sh.intersects(geoms, near)], 5.0)
    b, wb = c.densify(ref[sh.intersects(ref, near)], 5.0)
    i, j = c.inside(a, zb), c.inside(b, zb)
    da = cKDTree(b).query(a[i])[0]
    db = cKDTree(a).query(b[j])[0]
    row = {"km": wa[i].sum() / 1e3, "ref_km": wb[j].sum() / 1e3}
    for t in (12.5, 25, 50):
        ac = wa[i][da <= t].sum() / wa[i].sum()
        m = wb[j][db <= t].sum() / wb[j].sum()
        row[f"{t:g}m"] = {"acerto": ac, "completude": m, "f1": c.f1(ac, m)}
    return row


def export(geoms, area, zone, name, layer, folder=None):
    keep = sh.intersects(geoms, sh.box(*c.ZONES[zone][1]))
    folder = folder or c.OUT / "drenagem_final"
    folder.mkdir(exist_ok=True)
    (c.OUT / "drenagem_final").mkdir(exist_ok=True)
    seq = c.OUT / "drenagem_final" / f"_{zone}_{name}_{layer}.geojsonl"
    with seq.open("w", encoding="utf-8") as f:
        for g, a in zip(geoms[keep], area[keep], strict=True):
            prop = {"area_ha": round(float(a), 1), "comprimento_m": round(g.length, 1)}
            geometry = json.loads(sh.to_geojson(g))
            f.write(json.dumps({"type": "Feature", "properties": prop, "geometry": geometry}))
            f.write("\n")
    target = folder / f"{name}.gpkg"
    cmd = [os.environ["OGR2OGR"], "-f", "GPKG"]
    cmd += ["-update", "-overwrite"] if target.exists() else []
    cmd += ["-a_srs", f"EPSG:{c.AREA['epsg']}", "-nln", layer, str(target), str(seq)]
    subprocess.run(cmd, check=True)
    print(target, layer, int(keep.sum()), flush=True)


def final(zone):
    """Pacote de uma area com a configuracao congelada: MDT ajustado, MDT de drenagem e vetor."""
    f = c.FINAL
    domain, zb = c.ZONES[zone]
    # Os tiles originais do Fathom valem mais que o mosaico reamostrado.
    domain = f"{domain}_n" if f"{domain}_n" in c.DOMAINS else domain
    box = c.use(domain)
    folder = c.OUT / "entrega_v3" / zone
    folder.mkdir(parents=True, exist_ok=True)
    cells, dest, _, z = stream_cells(domain, f["arm"], f["area_minima_ha"], tau=f["tau"])
    dem, cut = descend(c.parent("gauss1.5", box), cells, dest, z)
    r0, c0 = round((box[3] - zb[3]) / c.CELL), round((zb[0] - box[0]) / c.CELL)
    tr, (h, w) = c.grid(zb)
    here = (slice(r0, r0 + h), slice(c0, c0 + w))
    c.write(folder / "MDT_10m_ajustado.tif", dem[here], tr)
    c.write(folder / "MDT_10m_para_extrair_drenagem.tif", z.reshape(dem.shape)[here], tr)
    row, col = np.divmod(cells, dem.shape[1])
    cut = cut[(row >= r0) & (row < r0 + h) & (col >= c0) & (col < c0 + w)]
    q = np.percentile(cut, [50, 90, 99, 100]).round(2)
    print(zone, "corte no leito p50/p90/p99/max (m)", q, flush=True)
    geoms, area = network(
        domain, f["arm"], f["area_minima_ha"], f["sigma"], f["min_len_m"], tau=f["tau"]
    )
    export(geoms, area, zone, "drenagem", "drenagem", folder)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["measure", "export", "final"])
    ap.add_argument("--domain", default="regiao")
    ap.add_argument("--arm")
    ap.add_argument("--ha", type=float, default=10)
    ap.add_argument("--sigma", type=float, nargs="+", default=[3.0], help="em celulas")
    ap.add_argument("--min-len", type=float, nargs="+", default=[150.0], help="metros")
    ap.add_argument("--zones", nargs="+", required=True)
    ap.add_argument("--ref")
    ap.add_argument("--ref-shift")
    ap.add_argument("--ref-box", nargs=4, type=float, default=c.REF_BOX)
    a = ap.parse_args()
    if a.stage == "final":
        for zone in a.zones:
            final(zone)
        return
    ref = None
    if a.stage == "measure":
        shifts = json.loads(Path(a.ref_shift).read_text(encoding="utf-8")) if a.ref_shift else None
        ref = sh.get_parts(c.reference(a.ref, shifts)[0])
    for sigma in a.sigma:
        for size in a.min_len:
            geoms, area = network(a.domain, a.arm, a.ha, sigma, size)
            for zone in a.zones:
                if a.stage == "export":
                    export(geoms, area, zone, f"{zone}_{a.arm}", f"drenagem_{a.ha:g}ha")
                    continue
                r = score(geoms, ref, zone, a.ref_box)
                text = " | ".join(
                    f"{k} ac={v['acerto']:.3f} comp={v['completude']:.3f} f1={v['f1']:.3f}"
                    for k, v in r.items()
                    if isinstance(v, dict)
                )
                print(
                    f"{a.arm} {a.ha:g}ha sigma={sigma:g} min={size:g} {zone:16} "
                    f"km={r['km']:.0f}/{r['ref_km']:.0f} {text}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
