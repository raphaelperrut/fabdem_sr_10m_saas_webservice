"""Indices Sentinel-2 (mata ciliar e agua) na grade de 10 m de um dominio, por leitura parcial.

Le janelas de COGs publicos do catalogo Earth Search, sem credencial. Cada indice e a mediana das
datas validas segundo a mascara SCL.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
import rasterio.warp as warp
from rasterio.vrt import WarpedVRT

import condition_fathom_breach as c

BANDS = ("green", "red", "nir", "swir16", "scl")
BAD = (0, 1, 3, 8, 9, 10, 11)  # sem dado, saturado, sombra, nuvem, cirro, neve
ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MAX_RETRY": "4",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "VSI_CACHE": "TRUE",
    "AWS_NO_SIGN_REQUEST": "YES",
}


def band(href, name, box, epsg):
    tr, (h, w) = c.grid(box)
    how = warp.Resampling.nearest if name == "scl" else warp.Resampling.bilinear
    with rasterio.Env(**ENV), rasterio.open(href) as ds, WarpedVRT(
        ds, crs=f"EPSG:{epsg}", transform=tr, width=w, height=h, resampling=how, nodata=0
    ) as v:
        return v.read(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--items", required=True, help="JSON da busca STAC")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--box", nargs=4, type=float, required=True)
    ap.add_argument("--dates", nargs="+", required=True)
    a = ap.parse_args()
    c.use(a.domain)
    epsg = c.AREA["epsg"]
    with open(a.items, encoding="utf-8") as f:
        items = json.load(f)["features"]
    stacks = {"ndvi": [], "ndmi": [], "mndwi": []}
    used = []
    for date in a.dates:
        parts = [i for i in items if i["properties"]["datetime"][:10] == date]
        jobs = [(i["assets"][b]["href"], b) for i in parts for b in BANDS]
        used += [i["id"] for i in parts]
        with ThreadPoolExecutor(10) as pool:
            got = list(pool.map(lambda j: band(j[0], j[1], a.box, epsg), jobs))
        mos = {}
        for (_, name), data in zip(jobs, got, strict=True):
            old = mos.get(name)
            mos[name] = data if old is None else np.where(old == 0, data, old)
        g, r, n, s = (mos[b].astype("f4") for b in BANDS[:4])
        bad = np.isin(mos["scl"], BAD) | (np.minimum(np.minimum(g, r), np.minimum(n, s)) <= 0)
        for key, x, y in (("ndvi", n, r), ("ndmi", n, s), ("mndwi", g, s)):
            v = (x - y) / np.maximum(x + y, 1)
            v[bad] = np.nan
            stacks[key].append(v)
        print(date, len(parts), "cenas; sem dado", round(float(bad.mean()), 4), flush=True)
    folder = c.OUT / a.domain / "sentinel2"
    folder.mkdir(parents=True, exist_ok=True)
    tr = c.grid(a.box)[0]
    for key, stack in stacks.items():
        med = np.nanmedian(np.stack(stack), axis=0).astype("f4")
        c.write(folder / f"{key}.tif", np.where(np.isfinite(med), med, c.NODATA).astype("f4"), tr)
    c.save(folder / "cenas.json", {"itens": used, "caixa": a.box})


if __name__ == "__main__":
    main()
