"""Pesos acumulados para iniciar canais pelo relevo, no lugar de um limiar fixo de area.

``curv``: soma a montante da curvatura positiva (concavidade) do relevo suavizado.
``cNN``: celulas a montante com concavidade acima de NN x 1e-4 por metro.
``as2``: area x declividade ao quadrado, com o canal mantido a jusante de cada inicio.
"""

import argparse

import numpy as np
import rasterio
from scipy import ndimage as ndi

import condition_fathom_breach as c

SIGMA = 3.0  # celulas, sobre o MDT ja suavizado em 1,5
# Limiar de ``curv`` congelado em SC leste e Goias sul, antes de medir nas areas de teste.
CURV_LIMIAR = 350


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--domain", required=True)
    ap.add_argument("--arm", default="GAU_BREACH")
    ap.add_argument("--kinds", nargs="+", required=True)
    a = ap.parse_args()
    box = c.use(a.domain)
    tr, shape = c.grid(box)
    folder = c.OUT / a.domain
    out = folder / "cabeceiras"
    out.mkdir(exist_ok=True)
    # O relevo antes do breaching: os cortes artificiais nao devem parecer canais.
    z = ndi.gaussian_filter(c.parent("gauss1.5", box).astype("f4"), SIGMA)
    lap = ndi.laplace(z) / c.CELL**2
    print(a.domain, "curvatura p50/p90/p99", np.percentile(lap[::7, ::7], [50, 90, 99]), flush=True)
    env = c.whitebox()
    dem = env.read_raster(str(folder / f"{a.arm}.tif"))
    tmp = {}
    for name, value in (("um", 1.0), ("zero", 0.0)):
        tmp[name] = out / f"_{name}.tif"
        c.write(tmp[name], np.full(shape, value, "f4"), tr, force=True)
    one, zero = (env.read_raster(str(tmp[k])) for k in ("um", "zero"))
    for kind in a.kinds:
        if kind == "curv":
            load = np.maximum(lap, 0) * 1e3
        elif kind == "as2":
            gy, gx = np.gradient(z, c.CELL)
            with rasterio.open(folder / f"{a.arm}_acc.tif") as ds:
                area = np.nan_to_num(ds.read(1)) * c.CELL**2
            load = area * (gx**2 + gy**2)
        elif kind == "um":
            load = np.ones(shape)
        else:
            load = lap > float(kind[1:]) * 1e-4
        src = out / f"_{kind}_carga.tif"
        c.write(src, load.astype("f4"), tr, force=True)
        if kind == "as2":
            continue
        res = env.hydrology.d8_mass_flux(
            dem=dem, loading=env.read_raster(str(src)), efficiency=one, absorption=zero
        )
        env.write_raster(res, str(out / f"{kind}.tif"))
        print(a.domain, kind, flush=True)


if __name__ == "__main__":
    main()
