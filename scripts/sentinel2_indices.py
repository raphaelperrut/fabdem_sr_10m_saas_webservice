"""Indices Sentinel-2 da epoca seca na grade de 10 m de um dominio, por leitura parcial.

Busca no catalogo publico Earth Search, sem credencial, as cenas menos nubladas de cada quadricula
e grava a media de NDVI, NDMI e MNDWI, descontando nuvem e sombra pela mascara SCL. Serve de canal
auxiliar da rede de canais; como guia direto dos rios piorou a posicao e foi descartado.
"""

import argparse
import json
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
import rasterio.warp as warp
from rasterio.vrt import WarpedVRT

import condition_fathom_breach as c

URL = "https://earth-search.aws.element84.com/v1/search"
BANDS = ("green", "red", "nir", "swir16", "scl")
BAD = (0, 1, 3, 8, 9, 10, 11)  # sem dado, saturado, sombra, nuvem, cirro, neve
ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MAX_RETRY": "5",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "AWS_NO_SIGN_REQUEST": "YES",
}


def scenes(bounds, per_tile):
    items = []
    for year in (2024, 2025, 2026):
        body = {
            "collections": ["sentinel-2-l2a"],
            "bbox": bounds,
            "datetime": f"{year}-06-15T00:00:00Z/{year}-09-30T00:00:00Z",
            "query": {"eo:cloud_cover": {"lt": 20}},
            "limit": 200,
        }
        head = {"Content-Type": "application/json", "User-Agent": "generic-gis-client"}
        req = urllib.request.Request(URL, json.dumps(body).encode(), head)  # noqa: S310
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
            items += json.load(r)["features"]
    tiles = defaultdict(list)
    for i in items:
        p = i["properties"]
        # Quadriculas na borda da orbita nunca vem cheias: preferir a cena mais completa.
        empty = round(p.get("s2:nodata_pixel_percentage", 0) / 10)
        tiles[p["grid:code"]].append(((empty, p["eo:cloud_cover"]), i["id"], i))
    return [t[2] for v in tiles.values() for t in sorted(v, key=lambda t: t[:2])[:per_tile]]


def band(href, name, box, epsg):
    tr, (h, w) = c.grid(box)
    how = warp.Resampling.nearest if name == "scl" else warp.Resampling.bilinear
    opts = {"crs": f"EPSG:{epsg}", "transform": tr, "width": w, "height": h, "nodata": 0}
    with rasterio.Env(**ENV), rasterio.open(href) as ds, WarpedVRT(ds, resampling=how, **opts) as v:
        return v.read(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--domains", nargs="+", required=True)
    ap.add_argument("--per-tile", type=int, default=2)
    a = ap.parse_args()
    for domain in a.domains:
        box = c.use(domain)
        epsg = c.AREA["epsg"]
        found = scenes(warp.transform_bounds(epsg, 4326, *box), a.per_tile)
        shape = c.grid(box)[1]
        total = np.zeros((3, *shape), "f4")
        count = np.zeros(shape, "u1")
        for item in found:
            with ThreadPoolExecutor(5) as pool:
                jobs = [
                    pool.submit(band, item["assets"][b]["href"], b, box, epsg) for b in BANDS
                ]
                got = [j.result() for j in jobs]
            g, r, n, s = (x.astype("f4") for x in got[:4])
            ok = ~np.isin(got[4], BAD) & (g > 0) & (r > 0) & (n > 0) & (s > 0)
            for k, (x, y) in enumerate(((n, r), (n, s), (g, s))):
                total[k] += np.where(ok, (x - y) / np.maximum(x + y, 1), 0)
            count += ok
            print(domain, item["id"], round(float(ok.mean()), 3), flush=True)
        folder = c.OUT / domain / "sentinel2"
        folder.mkdir(parents=True, exist_ok=True)
        for k, key in enumerate(("ndvi", "ndmi", "mndwi")):
            mean = np.where(count > 0, total[k] / np.maximum(count, 1), c.NODATA).astype("f4")
            c.write(folder / f"{key}.tif", mean, c.grid(box)[0], force=True)
        c.save(folder / "cenas.json", {"itens": [i["id"] for i in found]})
        print(domain, "sem imagem", round(float((count == 0).mean()), 4), flush=True)


if __name__ == "__main__":
    main()
