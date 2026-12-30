"""Roteamento D8 pelo fundo do vale, sem preencher nem romper: inundacao a partir das saidas.

Preencher fossos cria planos, e nos planos o D8 corre em linha reta. Aqui a inundacao avanca
sempre pela celula mais baixa (a ideia do r.watershed do GRASS) e cada celula de um fosso escoa
para a celula por onde a agua entrou, isto e, pelo caminho mais baixo ate a saida. A superficie
e o MDT menos ``k`` vezes a probabilidade de canal. Precisa de numba (ambiente separado).
"""

import argparse
import heapq
import time

import numpy as np
from numba import njit

import condition_fathom_breach as c

DR = np.array([-1, 0, 1, 1, 1, 0, -1, -1])
DC = np.array([1, 1, 1, 0, -1, -1, -1, 0])
CODE = np.array([1, 2, 4, 8, 16, 32, 64, 128], dtype=np.int16)


@njit(cache=False)
def route(z, dr, dc):
    """Direcao (0 a 7; -1 na saida) e ordem de inundacao de cada celula."""
    h, w = z.shape
    way = np.full((h, w), -1, np.int8)
    rank = np.full((h, w), -1, np.int64)
    queued = np.zeros((h, w), np.bool_)
    level = z.copy()
    order = np.empty(h * w, np.int64)
    heap = [(z[0, 0], np.int64(0), np.int64(0))]
    queued[0, 0] = True
    tick = 1
    for r in range(h):
        for k in range(w):
            if (r in (0, h - 1) or k in (0, w - 1)) and not queued[r, k]:
                heapq.heappush(heap, (z[r, k], np.int64(tick), np.int64(r * w + k)))
                queued[r, k] = True
                tick += 1
    n = 0
    while heap:
        i = heapq.heappop(heap)[2]
        r, k = i // w, i % w
        rank[r, k] = n
        order[n] = i
        n += 1
        if way[r, k] >= 0 and z[r, k] >= level[r, k]:
            # Fora de fosso: maior declive entre as vizinhas ja inundadas (nunca forma ciclo).
            best = -1.0e30
            for d in range(8):
                a, b = r + dr[d], k + dc[d]
                if 0 <= a < h and 0 <= b < w and rank[a, b] >= 0:
                    s = (z[r, k] - z[a, b]) / (1.4142135623730951 if dr[d] and dc[d] else 1.0)
                    if s > best:
                        best, way[r, k] = s, d
        for d in range(8):
            a, b = r + dr[d], k + dc[d]
            if 0 <= a < h and 0 <= b < w and not queued[a, b]:
                queued[a, b] = True
                way[a, b] = (d + 4) % 8
                level[a, b] = max(z[a, b], level[r, k])
                heapq.heappush(heap, (z[a, b], np.int64(tick), np.int64(a * w + b)))
                tick += 1
    return way, order


@njit(cache=False)
def accumulate(z, way, order, dr, dc, drop):
    """Area acumulada em celulas e superficie sempre decrescente ao longo do fluxo."""
    w = z.shape[1]
    acc = np.ones(z.shape, np.float64)
    low = z.astype(np.float64)
    for i in order[::-1]:
        r, k = i // w, i % w
        d = way[r, k]
        if d >= 0:
            a, b = r + dr[d], k + dc[d]
            acc[a, b] += acc[r, k]
            low[a, b] = min(low[a, b], low[r, k] - drop)
    return acc, low


def build(domain, arm, k, base, name, force=False):
    start = time.time()
    box = c.use(domain)
    folder = c.OUT / domain
    z = c.parent("gauss1.5", box) if base == "gauss" else c.window(folder / f"{base}.tif", box)
    if k:
        z = z - k * c.window(folder / f"canal/{name}.tif", box)
    z = z.astype("f4")
    way, order = route(z, DR, DC)
    acc, low = accumulate(z, way, order, DR, DC, c.INCREMENT)
    tr = c.grid(box)[0]
    pointer = np.where(way >= 0, CODE[way], 0).astype("i2")
    c.write(folder / f"{arm}_d8.tif", pointer, tr, nodata=-1, force=force)
    c.write(folder / f"{arm}_acc.tif", acc.astype("f4"), tr, force=force)
    c.write(folder / f"{arm}.tif", low.astype("f4"), tr, force=force)
    print(domain, arm, "maior corte", float((z - low).max()), round(time.time() - start), "s")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--domains", nargs="+", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--k", type=float, default=20)
    ap.add_argument("--base", default="gauss")
    ap.add_argument("--canal", default=c.CANAL)
    a = ap.parse_args()
    for domain in a.domains:
        build(domain, a.arm, a.k, a.base, a.canal)


if __name__ == "__main__":
    main()
