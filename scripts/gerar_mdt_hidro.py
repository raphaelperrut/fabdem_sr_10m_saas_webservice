"""Gera o MDT 10 m para drenagem, a bicubica e o vetor de drenagem a partir de um MDT de 30 m.

Comando unico para o usuario. Usa sem alteracao o metodo congelado em condition_fathom_breach
(``FINAL``): relevo suavizado, probabilidade de canal de duas redes e escoamento pelo fundo do
vale. O README explica a instalacao, os insumos e as limitacoes.
"""

import argparse
import math
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.warp import transform, transform_bounds

import condition_fathom_breach as c

DOMINIO = "entrada"
PESOS = ("canal_v2", "canal_v4")
FORCA_CANAL_M = 20
PASTA_PESOS = Path(__file__).resolve().parents[1] / "models" / "canal"
SAIDAS = (
    "MDT_10m_bicubica.tif",
    "MDT_10m_ajustado.tif",
    "MDT_10m_para_extrair_drenagem.tif",
    "drenagem.gpkg",
)


def pesos_ausentes(pasta):
    return [f"{nome}.pt" for nome in PESOS if not (Path(pasta) / f"{nome}.pt").is_file()]


def preparar_entrada(entradas, unidade, destino):
    """Um raster em centimetros, a convencao do metodo; junta quadriculas e converte metros."""
    with rasterio.open(entradas[0]) as ds:
        if ds.crs is None:
            raise SystemExit(f"{entradas[0]} nao tem sistema de coordenadas definido.")
        crs, nodata = ds.crs, ds.nodata
    for path in entradas[1:]:
        with rasterio.open(path) as ds:
            if ds.crs != crs:
                raise SystemExit(
                    "As quadriculas de entrada tem sistemas de coordenadas diferentes."
                )
    if len(entradas) == 1 and unidade == "cm":
        return Path(entradas[0])
    data, tr = merge(entradas, masked=True)
    band = data[0].astype("f8")
    if unidade == "m":
        band = band * 100
    fill = c.NODATA if nodata is None or not math.isfinite(nodata) else nodata
    # Um valor de NoData em metros pode coincidir com uma cota valida em centimetros.
    fill = min(fill, -1e7)
    with rasterio.open(
        destino,
        "w",
        driver="GTiff",
        height=band.shape[0],
        width=band.shape[1],
        count=1,
        dtype="float32",
        crs=crs,
        transform=tr,
        nodata=fill,
        compress="deflate",
        tiled=True,
        BIGTIFF="IF_SAFER",
    ) as ds:
        ds.write(band.filled(fill).astype("f4"), 1)
    return destino


def fuso(path, epsg=None):
    """EPSG informado ou o UTM WGS 84 do centro do raster."""
    if epsg:
        crs = rasterio.crs.CRS.from_epsg(epsg)
        if not crs.is_projected or crs.linear_units_factor[1] != 1:
            raise SystemExit("--epsg precisa ser um sistema projetado em metros, como o UTM.")
        return epsg
    with rasterio.open(path) as ds:
        w, s, e, n = transform_bounds(ds.crs, "EPSG:4326", *ds.bounds)
    zona = min(int(((w + e) / 2 + 180) // 6) + 1, 60)
    return (32600 if (s + n) / 2 >= 0 else 32700) + zona


def dominio(path, epsg):
    """Maior caixa alinhada a 10 m cujas bordas ficam dentro do raster, ja no fuso de saida."""
    with rasterio.open(path) as ds:
        w, s, e, n = ds.bounds
        # condition_fathom_breach.fathom le ate 10 celulas alem da caixa; fora do raster a
        # janela seria cortada e o relevo sairia deslocado.
        dx, dy = 12 * abs(ds.transform.a), 12 * abs(ds.transform.e)
        crs = ds.crs
    w, s, e, n = w + dx, s + dy, e - dx, n - dy
    t = np.linspace(0, 1, 201)
    xs, ys = w + (e - w) * t, s + (n - s) * t

    def lado(x, y, eixo):
        return np.array(transform(crs, f"EPSG:{epsg}", x, y)[eixo])

    cheio = np.ones_like(t)
    box = (
        lado(w * cheio, ys, 0).max(),
        lado(xs, s * cheio, 1).max(),
        lado(e * cheio, ys, 0).min(),
        lado(xs, n * cheio, 1).min(),
    )
    k = c.CELL
    return (*(math.ceil(v / k) * k for v in box[:2]), *(math.floor(v / k) * k for v in box[2:]))


def recorte(box, bbox, epsg, margem):
    """Area entregue e dominio de calculo, que leva uma margem para captar a area a montante."""
    if bbox is None:
        return box, box
    k = c.CELL
    b = transform_bounds("EPSG:4326", f"EPSG:{epsg}", *bbox, densify_pts=101)
    b = (*(math.floor(v / k) * k for v in b[:2]), *(math.ceil(v / k) * k for v in b[2:]))
    if b[0] < box[0] or b[1] < box[1] or b[2] > box[2] or b[3] > box[3]:
        raise SystemExit("A area pedida em --bbox nao cabe no MDT de entrada.")
    m = math.ceil(margem * 1000 / k) * k
    calc = (
        max(b[0] - m, box[0]),
        max(b[1] - m, box[1]),
        min(b[2] + m, box[2]),
        min(b[3] + m, box[3]),
    )
    if min(b[0] - calc[0], b[1] - calc[1], calc[2] - b[2], calc[3] - b[3]) < m:
        print(f"AVISO: o MDT nao cobre a margem de {margem:g} km em todos os lados.", flush=True)
    return b, calc


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mdt", nargs="+", required=True, help="GeoTIFF de 30 m; aceita varios")
    ap.add_argument("--unidade", choices=["cm", "m"], required=True, help="unidade das cotas")
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument(
        "--bbox", nargs=4, type=float, metavar=("OESTE", "SUL", "LESTE", "NORTE"), help="em graus"
    )
    ap.add_argument("--margem", type=float, default=12, help="km em volta de --bbox (padrao 12)")
    ap.add_argument("--epsg", type=int, help="padrao: UTM WGS 84 do centro do MDT")
    ap.add_argument("--pesos", type=Path, default=PASTA_PESOS, help="pasta com os pesos das redes")
    a = ap.parse_args()

    feitas = [n for n in SAIDAS[1:] if (a.saida / n).exists()]
    if feitas:
        raise SystemExit(f"{a.saida} ja tem resultados ({', '.join(feitas)}). Use outra pasta.")
    a.saida.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="_temporarios_", dir=a.saida))
    try:
        gerar(a, temp)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def gerar(a, temp):
    mdt = preparar_entrada(a.mdt, a.unidade, temp / "mdt_cm.tif")
    with rasterio.open(mdt) as ds:
        lado = ds.res[0] * (111320 if ds.crs.is_geographic else 1)
    if not 20 <= lado <= 40:
        print(f"AVISO: celula de {lado:.0f} m; o metodo foi avaliado com MDT de 30 m.", flush=True)
    epsg = fuso(mdt, a.epsg)
    zona, box = recorte(dominio(mdt, epsg), a.bbox, epsg, a.margem)
    if min(zona[2] - zona[0], zona[3] - zona[1], box[2] - box[0], box[3] - box[1]) < 5000:
        raise SystemExit("A area precisa ter pelo menos 5 km de lado.")

    c.OUT = temp
    c.AREAS[DOMINIO] = {"epsg": epsg, "fathom": mdt}
    c.DOMAINS[DOMINIO] = box
    c.ZONES[DOMINIO] = (DOMINIO, zona)

    c.use(DOMINIO)
    z = c.bicubic(box)
    if not np.isfinite(z).all():
        raise SystemExit(
            "Ha celulas sem dado (NoData) na area. Escolha um --bbox sem mar nem falhas, "
            "contando a margem, ou preencha as falhas antes."
        )
    print(f"EPSG:{epsg}, cotas de {z.min():.1f} a {z.max():.1f} m. Confira a unidade.", flush=True)
    r, k = round((box[3] - zona[3]) / c.CELL), round((zona[0] - box[0]) / c.CELL)
    tr, (h, w) = c.grid(zona)
    c.write(a.saida / SAIDAS[0], z[r : r + h, k : k + w], tr, force=True)
    del z
    faltam = pesos_ausentes(a.pesos)
    if faltam:
        raise SystemExit(
            f"Gerada so a bicubica: {a.saida / SAIDAS[0]}\n"
            f"Faltam os pesos das redes ({', '.join(faltam)}) em {a.pesos}. "
            "Sem eles nao ha MDT final nem drenagem. Veja 'Pesos das redes' no README."
        )

    # So agora: a bicubica nao depende de torch e numba.
    import channel_net
    import route_channels
    import smooth_fathom_drainage

    (temp / "modelo_canal").mkdir()
    for nome in PESOS:
        shutil.copy(a.pesos / f"{nome}.pt", temp / "modelo_canal")

    print("1/4 relevo e area de contribuicao", flush=True)
    c.build(DOMINIO, ["GAU_BREACH"], force=False)
    print("2/4 probabilidade de canal (redes neurais)", flush=True)
    np.save(channel_net.folder(DOMINIO) / "x.npy", channel_net.features(DOMINIO))
    channel_net.predict(DOMINIO, c.CANAL, models=list(PESOS))
    print("3/4 escoamento pelo fundo do vale", flush=True)
    route_channels.build(DOMINIO, c.FINAL["arm"], FORCA_CANAL_M, "gauss", c.CANAL)
    print("4/4 MDT ajustado e drenagem", flush=True)
    smooth_fathom_drainage.final(DOMINIO, a.saida)
    print("Pronto:", *(a.saida / n for n in SAIDAS), sep="\n  ")


if __name__ == "__main__":
    sys.exit(main())
