"""MDT 10 m condicionado com Whitebox e regua unica contra hidrografia vetorial.

Etapas: ``dems`` (reamostra e condiciona), ``metrics`` (mede contra a referencia) e
``vectors`` (drenagem em GPKG). So _BURN e GAU_LEITO usam rede vetorial; os demais mantem a
regua independente do MDT. Entradas em D: sao abertas somente para leitura e
nenhum arquivo de saida existente e sobrescrito sem ``--force``.
"""

import argparse
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
import rasterio.warp as warp
import shapely as sh
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.windows import Window, from_bounds
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from fathom_values import FathomValues, convert_fathom_raw_to_meters

BASE = Path("D:/teste_fathom_SR")
OUT = BASE / "S03-BREACH-PIPELINE"
F30 = BASE / "insumos/mosaico_fathom_30m_3857.tif"
B0 = BASE / "S02-I17-FATHOM-HYDRO-FLATTENING/B0.tif"
I19 = BASE / "S02-I19-PRACTICAL-HYDRO-DEM-CONSOLIDATION/I19.tif"
CELL = 10.0
# Area nova: fuso e mosaico proprios. As demais usam EPSG:32722 e o mosaico de SC.
AREAS = {
    "campo_grande": {"epsg": 32721, "fathom": OUT / "campo_grande/fathom_30m_4326.tif"},
}
# Mesmo recorte de SC, a partir dos tiles originais em vez do mosaico reamostrado para 3857.
NATIVO = OUT / "fathom_nativo/sc_4326.tif"
AREAS |= {
    k: {"fathom": NATIVO}
    for k in ("regiao_n", "itajai_n", "treino_planalto", "treino_norte", "treino_sul")
}
# Centro-Oeste: uma folha 1:50.000 por area, escolhidas antes de qualquer resultado nelas.
AREAS |= {
    "pirenopolis": {"epsg": 32722, "fathom": OUT / "pirenopolis/fathom_30m_4326.tif"},
    "jatai": {"epsg": 32722, "fathom": OUT / "jatai/fathom_30m_4326.tif"},
    "chapada_guimaraes": {"epsg": 32721, "fathom": OUT / "chapada_guimaraes/fathom_30m_4326.tif"},
    "treino_go_oeste": {"epsg": 32722, "fathom": OUT / "treino_go_oeste/fathom_30m_4326.tif"},
    "treino_go_sul": {"epsg": 32722, "fathom": OUT / "treino_go_sul/fathom_30m_4326.tif"},
    "treino_go_leste": {"epsg": 32723, "fathom": OUT / "treino_go_leste/fathom_30m_4326.tif"},
}
# Relevos variados para o terceiro treino.
AREAS |= {
    "treino_rj_norte": {"epsg": 32724, "fathom": OUT / "treino_rj_norte/fathom_30m_4326.tif"},
    "treino_rj_serra": {"epsg": 32723, "fathom": OUT / "treino_rj_serra/fathom_30m_4326.tif"},
    "treino_go_centro": {"epsg": 32722, "fathom": OUT / "treino_go_centro/fathom_30m_4326.tif"},
    "treino_go_norte": {"epsg": 32723, "fathom": OUT / "treino_go_norte/fathom_30m_4326.tif"},
}
# Reservadas para a confirmacao final: nao olhar resultado nelas antes de congelar o metodo.
AREAS |= {
    "reserva_rj": {"epsg": 32723, "fathom": OUT / "reserva_rj/fathom_30m_4326.tif"},
    "reserva_go": {"epsg": 32722, "fathom": OUT / "reserva_go/fathom_30m_4326.tif"},
}
AREA = {"epsg": 32722, "fathom": F30}
# (oeste, sul, leste, norte) no fuso da area, alinhados a grade de 10 m.
DOMAINS = {
    "regiao": (605000, 6934000, 676000, 7020000),
    "planicie": (690000, 7006000, 722000, 7035000),
    "itajai": (648000, 6980000, 728000, 7072000),
    "campo_grande": (693000, 7687000, 801000, 7775000),
}
DOMAINS |= {
    "regiao_n": DOMAINS["regiao"],
    "itajai_n": DOMAINS["itajai"],
    "treino_planalto": (470000, 6900000, 560000, 6975000),
    "treino_norte": (690000, 7074000, 738000, 7112000),
    "treino_sul": (660000, 6803000, 715000, 6855000),
    "pirenopolis": (702000, 8217000, 754000, 8270000),
    "jatai": (381000, 7997000, 433000, 8050000),
    "chapada_guimaraes": (622000, 8273000, 674000, 8326000),
    "treino_go_oeste": (543000, 8187000, 596000, 8242000),
    "treino_go_sul": (452000, 8048000, 500000, 8104000),
    "treino_go_leste": (206000, 8124000, 255000, 8180000),
    "treino_rj_norte": (195000, 7570000, 246000, 7620000),
    "treino_rj_serra": (732000, 7515000, 783000, 7565000),
    "treino_go_centro": (654000, 8054000, 702000, 8103000),
    "treino_go_norte": (220000, 8385000, 268000, 8440000),
    "reserva_rj": (539000, 7499000, 590000, 7552000),
    "reserva_go": (595000, 8301000, 647000, 8354000),
}
ZONES = {
    "rio_do_sul": ("regiao", (631150, 6984700, 645450, 6996440)),
    "sul": ("regiao", (635960, 6967830, 639420, 6971370)),
    "oeste": ("regiao", (606050, 6994820, 611020, 6999340)),
    "vale": ("regiao", (653370, 7001660, 666860, 7016960)),
    "regiao": ("regiao", (610500, 6940500, 669500, 7009500)),
    "regiao_oeste": ("regiao", (610500, 6940500, 640000, 7009500)),
    "regiao_leste": ("regiao", (640000, 6940500, 669500, 7009500)),
    "planicie": ("planicie", (697810, 7013670, 714440, 7027420)),
    "vale_completo": ("itajai", (653370, 7001660, 666860, 7016960)),
    "planicie_completa": ("itajai", (697810, 7013670, 714440, 7027420)),
    # Folhas 1:50.000 do BDGEx, 500 m para dentro da moldura.
    "folha_blumenau": ("itajai", (674530, 7012870, 697950, 7039190)),
    "folha_gaspar": ("itajai", (699400, 7012500, 722760, 7038770)),
    "folha_timbo": ("itajai", (649670, 7013190, 673140, 7039550)),
    "folha_pomerode": ("itajai", (674910, 7040560, 698390, 7066880)),
    "folha_rio_dos_cedros": ("itajai", (649990, 7040880, 673520, 7067250)),
    "folha_apiuna": ("itajai", (649340, 6985490, 672750, 7011860)),
    "folha_rio_do_sul": ("regiao", (624530, 6985760, 648000, 7012180)),
    "folha_ituporanga": ("regiao", (624250, 6958070, 647660, 6984480)),
    "folha_taio": ("regiao", (610500, 6985980, 623240, 7012450)),
    # Seis folhas 1:50.000 de Campo Grande (MS): 2551-3, 2551-4, 2552-3, 2587-1, 2587-2, 2588-1.
    "pirenopolis_1_carta": ("pirenopolis", (714000, 8229700, 741100, 8257800)),
    "jatai_1_carta": ("jatai", (393900, 8009500, 420700, 8037400)),
    "chapada_guimaraes_1_carta": ("chapada_guimaraes", (634000, 8285800, 661100, 8313700)),
    "reserva_rj_1_carta": ("reserva_rj", (551400, 7511600, 577300, 7539500)),
    "reserva_go_1_carta": ("reserva_go", (607300, 8313600, 634400, 8341500)),
    "campo_grande_6_cartas": ("campo_grande", (708200, 7703000, 787300, 7759600)),
}
REF_BOX = (610500, 6940500, 669500, 7009500)
THRESHOLDS_HA = (1, 5, 10)
TOLERANCES_M = {"25k": 12.5, "50k": 25.0}
INCREMENT = 0.001
# NaN como NoData faz o breaching do Whitebox 2.0.6 erguer as bordas do raster.
NODATA = -32768.0
# braco: (interpolacao, tratamento)
ARMS = {
    "BIC": ("cubic", None),
    "BIL": ("b0", None),
    "BIC_FILL": ("cubic", "fill"),
    "BIL_FILL": ("b0", "fill"),
    "I19": ("i19", None),
    "I19_FILL": ("i19", "fill"),
    "BIC_BREACH": ("cubic", "breach"),
    "BIL_BREACH": ("b0", "breach"),
    "GAU_BREACH": ("gauss1.5", "breach"),
    "G25_BREACH": ("gauss2.5", "breach"),
    "G35_BREACH": ("gauss3.5", "breach"),
    "G50_BREACH": ("gauss5.0", "breach"),
    "G35_FILL": ("gauss3.5", "fill"),
    # Usa rede vetorial (--burn): a fonte queimada nunca pode ser a regua.
    "BIC_BURN": ("cubic", "burn"),
    "GAU_BURN": ("gauss1.5", "burn"),
    # GAU_BURN com o leito preenchido antes: sem fossos, o breaching nao corta meandros.
    "GAU_LEITO": ("gauss1.5", "leito"),
    # Rebaixa o MDT pela probabilidade de canal aprendida no relevo; sem rede vetorial.
    "GAU_CANAL5": ("gauss1.5", "canal5"),
    "GAU_CANAL10": ("gauss1.5", "canal10"),
    "GAU_CANAL20": ("gauss1.5", "canal20"),
    "GAU_CANAL40": ("gauss1.5", "canal40"),
    # Rebaixa o GAU_BREACH, ja sem fossos, e so preenche: o preenchimento nunca passa da cota
    # de partida, entao o rebaixamento nao abre passagem por cristas.
    "GAU_CALHA10": ("gauss1.5", "calha10"),
    "GAU_CALHA20": ("gauss1.5", "calha20"),
    "GAU_CALHA40": ("gauss1.5", "calha40"),
}
CANAL = "canal_m2"
# Congelado em SC leste e Goias sul, antes de medir nas areas de teste.
FINAL = {"arm": "ROTM2", "tau": 0.45, "area_minima_ha": 2, "sigma": 3, "min_len_m": 150}
CONFIG = {
    "baseline_do_veredito": "BIC_FILL",
    "limiar_do_veredito_ha": 5,
    "tolerancia_do_veredito": "50k",
    "folga": "ganho de F1 >= 0,05 sem perda > 0,01 em acerto ou completude",
    "por_pouco": "ganho de F1 >= 0,01 fora da regra de folga",
    "breach": {"max_dist_cells": 100, "flat_increment": INCREMENT},
    "preenchimento": "Wang & Liu com flat_increment",
    "gauss": "sigma em celulas no nome do braco; escolha em regiao_oeste, prova em regiao_leste",
    "tolerancias": "PEC-PCD classe B: 0,5 mm na escala",
    "burn_rebaixamento_m": 10.0,
    "independencia": "so os bracos _BURN e GAU_LEITO usam rede; medir contra fonte diferente",
}
# Ponteiro D8 do Whitebox: valor -> (dlinha, dcoluna)
POINTER = {
    1: (-1, 1),
    2: (0, 1),
    4: (1, 1),
    8: (1, 0),
    16: (1, -1),
    32: (0, -1),
    64: (-1, -1),
    128: (-1, 0),
}


def use(domain):
    """Fuso e mosaico do dominio valem para toda leitura e escrita seguinte."""
    AREA.update({"epsg": 32722, "fathom": F30, **AREAS.get(domain, {})})
    return DOMAINS[domain]


def grid(box):
    w, s, e, n = box
    return from_origin(w, n, CELL, CELL), (round((n - s) / CELL), round((e - w) / CELL))


def write(path, data, transform, nodata=NODATA, force=False):
    if path.exists() and not force:
        raise FileExistsError(path)
    # Sem preditor: o leitor do Whitebox devolve lixo com preditor de ponto flutuante.
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype=data.dtype,
        crs=f"EPSG:{AREA['epsg']}",
        transform=transform,
        nodata=nodata,
        compress="deflate",
        tiled=True,
    ) as ds:
        ds.write(data, 1)


def fathom(box):
    """Janela do Fathom bruto em metros: mascara, divide por 100 e arredonda uma unica vez."""
    with rasterio.open(AREA["fathom"]) as ds:
        b = warp.transform_bounds(AREA["epsg"], ds.crs, *box, densify_pts=101)
        win = from_bounds(*b, transform=ds.transform)
        win = Window(
            int(win.col_off) - 8, int(win.row_off) - 8, int(win.width) + 18, int(win.height) + 18
        )
        raw = ds.read(1, window=win, masked=True)
        values = FathomValues(raw.data, ~np.ma.getmaskarray(raw))
        out = convert_fathom_raw_to_meters(
            values, nodata=ds.nodata, scales=ds.scales, offsets=ds.offsets
        )
        return out.values, ds.window_transform(win), ds.crs


def bicubic(box):
    data, src_tr, crs = fathom(box)
    tr, shape = grid(box)
    out = np.full(shape, np.nan, np.float32)
    warp.reproject(
        data,
        out,
        src_transform=src_tr,
        src_crs=crs,
        src_nodata=np.nan,
        dst_transform=tr,
        dst_crs=f"EPSG:{AREA['epsg']}",
        dst_nodata=np.nan,
        resampling=warp.Resampling.cubic,
    )
    return out


def window(path, box):
    with rasterio.open(path) as ds:
        win = from_bounds(*box, transform=ds.transform).round_offsets().round_lengths()
        return ds.read(1, window=win)


def parent(kind, box):
    if kind == "cubic":
        return bicubic(box)
    if kind.startswith("gauss"):
        z = bicubic(box)
        if not np.isfinite(z).all():
            raise ValueError("gauss exige dominio sem NoData")
        return ndi.gaussian_filter(z.astype(float), float(kind[5:])).astype("f4")
    z = window(B0, box).astype("f4")
    if kind == "i19":
        with rasterio.open(I19) as ds:
            r = round((box[3] - ds.bounds.top) / CELL)
            c = round((ds.bounds.left - box[0]) / CELL)
            part = ds.read(1)
        view = z[r : r + part.shape[0], c : c + part.shape[1]]
        ok = np.isfinite(part)
        view[ok] = part[ok]
    return z


def whitebox():
    """Pacote instalado por pip ou, na falta dele, a copia do plugin do QGIS."""
    try:
        import whitebox_workflows as wbw
    except ModuleNotFoundError:
        lib = os.environ.get("WBW_LIB") or str(
            Path(os.environ["APPDATA"])
            / "QGIS/QGIS3/profiles/default/python/whitebox_workflows_lib"
        )
        sys.path.append(lib)
        import whitebox_workflows as wbw

    return wbw.WbEnvironment()


def receivers(pointer):
    """Indice linear do receptor de cada celula; a propria celula quando nao ha saida."""
    h, w = pointer.shape
    dest = np.arange(h * w, dtype=np.int64).reshape(h, w)
    for value, (dr, dc) in POINTER.items():
        dest[pointer == value] += dr * w + dc
    return dest.ravel()


def build(domain, arms, force, burn=None):
    env = whitebox()
    hyd = env.hydrology
    box = use(domain)
    tr, shape = grid(box)
    folder = OUT / domain
    folder.mkdir(parents=True, exist_ok=True)
    report = {}
    for arm in arms:
        kind, treat = ARMS[arm]
        if domain != "regiao" and kind == "i19":
            continue
        start = time.time()
        z0 = parent(kind, box)
        if z0.shape != shape or not np.isfinite(z0).all():
            raise ValueError("grade ou NoData no dominio")
        dem = folder / f"{arm}.tif"
        if treat is None:
            write(dem, z0, tr, force=force)
        else:
            source = folder / f"_{arm}_entrada.tif"
            z1 = z0
            if treat in ("burn", "leito"):
                net = reference(burn)[0]
                net = net[sh.intersects(net, sh.box(*box))]
                bed = rasterize(net, shape, transform=tr)
                z1 = z0 - CONFIG["burn_rebaixamento_m"] * bed
            if treat.startswith("canal"):
                z1 = z0 - float(treat[5:]) * window(folder / f"canal/{CANAL}.tif", box)
            if treat.startswith("calha"):
                base = window(folder / "GAU_BREACH.tif", box)
                z1 = base - float(treat[5:]) * window(folder / f"canal/{CANAL}.tif", box)
            write(source, z1.astype("f4"), tr, force=force)
            raster = env.read_raster(str(source))
            if treat == "leito":
                full = folder / f"_{arm}_cheio.tif"
                env.write_raster(
                    hyd.fill_depressions_wang_and_liu(
                        dem=raster, fix_flats=True, flat_increment=INCREMENT
                    ),
                    str(full),
                )
                with rasterio.open(full) as ds:
                    z1 = np.where(bed == 1, ds.read(1), z1)
                write(source, z1.astype("f4"), tr, force=True)
                raster = env.read_raster(str(source))
            if treat != "fill" and not treat.startswith("calha"):
                raster = hyd.breach_depressions_least_cost(
                    dem=raster,
                    max_dist=CONFIG["breach"]["max_dist_cells"],
                    fill_deps=False,
                    flat_increment=INCREMENT,
                )
            # fill_depressions e fill_deps do Whitebox 2.0.6 deixam fossos residuais;
            # Wang & Liu fecha todos, no baseline e no candidato.
            res = hyd.fill_depressions_wang_and_liu(
                dem=raster, fix_flats=True, flat_increment=INCREMENT
            )
            temp = folder / f"_{arm}_f64.tif"
            env.write_raster(res, str(temp))
            with rasterio.open(temp) as ds:
                z = ds.read(1).astype("f4")
            write(dem, z, tr, force=force)
        # D8 sempre a partir do Float32 gravado, como o usuario fara.
        raster = env.read_raster(str(dem))
        check = folder / f"_{arm}_leitura.tif"
        env.write_raster(raster, str(check))
        with rasterio.open(check) as ds:
            if not np.array_equal(ds.read(1), window(dem, box), equal_nan=True):
                raise ValueError(f"leitura Whitebox diverge de {dem}")
        ptr = folder / f"{arm}_d8.tif"
        acc = folder / f"{arm}_acc.tif"
        env.write_raster(hyd.d8_pointer(dem=raster), str(ptr))
        env.write_raster(hyd.d8_flow_accum(input=raster, out_type="cells"), str(acc))
        with rasterio.open(ptr) as ds:
            p = ds.read(1)
        with rasterio.open(dem) as ds:
            z = ds.read(1)
        inner = np.zeros(shape, bool)
        inner[1:-1, 1:-1] = True
        delta = np.abs(z - z0)
        report[arm] = {
            "celulas_sem_saida": int(((p == 0) & inner).sum()),
            "celulas_alteradas_pct": float(100 * np.nanmean(delta > 0.005)),
            "alteracao_media_m": float(np.nanmean(delta)),
            "alteracao_p99_m": float(np.nanpercentile(delta, 99)),
            "alteracao_max_m": float(np.nanmax(delta)),
            "segundos": round(time.time() - start, 1),
        }
        print(domain, arm, json.dumps(report[arm]), flush=True)
    save(folder / f"dems_{'_'.join(arms)[:60]}.json", report)


def save(path, obj):
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def gpkg_wkb(blob):
    return blob[8 + [0, 32, 48, 48, 64][(blob[3] >> 1) & 7] :]


def reference(path, shifts=None):
    """Trechos e massas d'agua; ``shifts`` desloca cada folha (metros leste, norte)."""
    out = []
    with sqlite3.connect(f"{Path(path).as_uri()}?mode=ro", uri=True) as conn:
        cols = dict(conn.execute("SELECT table_name, column_name FROM gpkg_geometry_columns"))
        for table in ("hid_trecho_drenagem_l", "hid_massa_dagua_a"):
            if table not in cols:
                out.append(np.array([], object))
                continue
            sheet = "folha" if shifts else "NULL"
            query = f'SELECT "{cols[table]}", {sheet} FROM {table}'  # noqa: S608
            rows = conn.execute(query).fetchall()
            geoms = sh.from_wkb([gpkg_wkb(r[0]) for r in rows])
            if shifts:
                move = np.array([shifts[r[1]] for r in rows], float)
                n = sh.get_num_coordinates(geoms)
                xy = sh.get_coordinates(geoms) + np.repeat(move, n, axis=0)
                geoms = sh.set_coordinates(geoms, xy)
            out.append(geoms)
    return out


def densify(lines, step):
    lines = sh.get_parts(lines)
    size = sh.length(lines)
    n = np.maximum(np.ceil(size / step).astype(int), 1)
    idx = np.repeat(np.arange(len(lines)), n)
    k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    pts = sh.line_interpolate_point(lines[idx], (k + 0.5) / n[idx], normalized=True)
    return np.column_stack([sh.get_x(pts), sh.get_y(pts)]), (size / n)[idx]


def inside(xy, box):
    return (xy[:, 0] >= box[0]) & (xy[:, 0] < box[2]) & (xy[:, 1] >= box[1]) & (xy[:, 1] < box[3])


def links(dest, stream, box, width):
    """Trechos celula -> receptor da rede: dois pontos por trecho, cada um com meio comprimento."""
    i = np.flatnonzero(stream.ravel())
    i = i[dest[i] != i]
    j = dest[i]
    a = np.column_stack([box[0] + (i % width + 0.5) * CELL, box[3] - (i // width + 0.5) * CELL])
    b = np.column_stack([box[0] + (j % width + 0.5) * CELL, box[3] - (j // width + 0.5) * CELL])
    size = np.hypot(*(b - a).T)
    return np.vstack([a * 0.75 + b * 0.25, a * 0.25 + b * 0.75]), np.tile(size / 2, 2)


def f1(c, m):
    return 2 * c * m / (c + m) if c + m else 0.0


def evaluate(domain, arms, ref_path, tag, ref_box, shifts=None):
    box = DOMAINS[domain]
    tr, shape = grid(box)
    width = shape[1]
    folder = OUT / domain
    out = {}
    if ref_path:
        lines, water = reference(ref_path, shifts)
        rxy, rw = densify(lines[sh.intersects(lines, sh.box(*box))], 5.0)
        water = water[sh.intersects(water, sh.box(*box))]
        wet = rasterize(water, shape, transform=tr).astype(bool) if len(water) else None
        rtree = cKDTree(rxy)

        def in_water(xy):
            c = ((xy[:, 0] - box[0]) // CELL).astype(int)
            r = ((box[3] - xy[:, 1]) // CELL).astype(int)
            ok = (r >= 0) & (r < shape[0]) & (c >= 0) & (c < width)
            res = np.zeros(len(xy), bool)
            if wet is not None:
                res[ok] = wet[r[ok], c[ok]]
            return res

        rwet = in_water(rxy)
    for arm in arms:
        if not (folder / f"{arm}_acc.tif").exists():
            continue
        with rasterio.open(folder / f"{arm}_d8.tif") as ds:
            dest = receivers(ds.read(1))
        with rasterio.open(folder / f"{arm}_acc.tif") as ds:
            acc = np.nan_to_num(ds.read(1))
        for ha in THRESHOLDS_HA:
            stream = acc >= ha * 1e4 / CELL**2
            xy, w = links(dest, stream, box, width)
            ends = np.flatnonzero(stream.ravel() & (dest == np.arange(dest.size)))
            exy = np.column_stack(
                [box[0] + (ends % width + 0.5) * CELL, box[3] - (ends // width + 0.5) * CELL]
            )
            if ref_path:
                dist = rtree.query(xy, distance_upper_bound=200)[0]
                back = cKDTree(xy).query(rxy, distance_upper_bound=200)[0]
                xwet = in_water(xy)
            for zone, (dom, zbox) in ZONES.items():
                if dom != domain:
                    continue
                zb = zbox
                if ref_path:
                    zb = tuple(
                        f(p, q) for f, p, q in zip((max, max, min, min), zbox, ref_box, strict=True)
                    )
                s = inside(xy, zb)
                row = {
                    "km": w[s].sum() / 1e3,
                    "km2_avaliados": (zb[2] - zb[0]) * (zb[3] - zb[1]) / 1e6,
                    "interrupcoes": int(inside(exy, zb).sum()),
                }
                row["interrupcoes_por_100km"] = 100 * row["interrupcoes"] / max(row["km"], 1e-9)
                if ref_path:
                    q = inside(rxy, zb)
                    row["ref_km"] = rw[q].sum() / 1e3
                    for name, tol in TOLERANCES_M.items():
                        c = w[s & (dist <= tol)].sum() / w[s].sum()
                        m = rw[q & (back <= tol)].sum() / rw[q].sum()
                        row[name] = {
                            "acerto": c,
                            "comissao": 1 - c,
                            "completude": m,
                            "f1": f1(c, m),
                            "acerto_ou_dentro_dagua": w[s & ((dist <= tol) | xwet)].sum()
                            / w[s].sum(),
                        }
                    inner = rw[q & rwet].sum()
                    row["canais_por_rio_margem_dupla"] = (
                        w[s & xwet].sum() / inner if inner > 500 else None
                    )
                    if zone == "regiao":
                        tile = 5000
                        nx = math.ceil((zb[2] - zb[0]) / tile)

                        def code(p, zb=zb, nx=nx, tile=tile):
                            x = ((p[:, 0] - zb[0]) // tile).astype(int)
                            return x + nx * ((p[:, 1] - zb[1]) // tile).astype(int)

                        n = nx * math.ceil((zb[3] - zb[1]) / tile)
                        tol = TOLERANCES_M["50k"]

                        def frac(p, wt, hit, sel, n=n):
                            k = code(p[sel])
                            t = np.bincount(k, wt[sel], n)
                            g = np.bincount(k, wt[sel] * hit[sel], n)
                            return g / np.maximum(t, 1e-9)

                        cs, ms = frac(xy, w, dist <= tol, s), frac(rxy, rw, back <= tol, q)
                        row["blocos_f1_50k"] = [f1(a, b) for a, b in zip(cs, ms, strict=True)]
                out.setdefault(zone, {}).setdefault(arm, {})[str(ha)] = row
        print("medido", domain, arm, flush=True)
    save(OUT / f"metricas_{domain}_{tag}.json", out)
    show(out)


def verdict(base, cand):
    gain = cand["f1"] - base["f1"]
    worst = min(cand[k] - base[k] for k in ("acerto", "completude"))
    if gain >= 0.05 and worst >= -0.01:
        return "ganha com folga"
    return "ganha por pouco" if gain >= 0.01 else "nao ganha"


def show(out):
    for zone, arms in out.items():
        for ha in map(str, THRESHOLDS_HA):
            for arm, rows in arms.items():
                r = rows[ha]
                text = f"{zone:10} {ha:>2}ha {arm:11} km={r['km']:8.1f} int={r['interrupcoes']:5d}"
                if "50k" in r:
                    a, b = r["50k"], r["25k"]
                    ch = r["canais_por_rio_margem_dupla"]
                    text += (
                        f" ref={r['ref_km']:7.1f} | 50k ac={a['acerto']:.3f}"
                        f" comp={a['completude']:.3f} f1={a['f1']:.3f}"
                        f" agua={a['acerto_ou_dentro_dagua']:.3f} | 25k ac={b['acerto']:.3f}"
                        f" f1={b['f1']:.3f} | canais={ch if ch is None else round(ch, 2)}"
                    )
                    if CONFIG["baseline_do_veredito"] in arms:
                        v = verdict(arms[CONFIG["baseline_do_veredito"]][ha]["50k"], a)
                        text += f" | {v}"
                print(text)


def vectors(zone, arm, thresholds):
    domain, zb = ZONES[zone]
    box = use(domain)
    width = grid(box)[1][1]
    folder = OUT / domain
    with rasterio.open(folder / f"{arm}_d8.tif") as ds:
        dest = receivers(ds.read(1))
    with rasterio.open(folder / f"{arm}_acc.tif") as ds:
        acc = np.nan_to_num(ds.read(1)).ravel()
    target = OUT / "drenagem"
    target.mkdir(exist_ok=True)
    for ha in thresholds:
        stream = acc >= ha * 1e4 / CELL**2
        cells = np.flatnonzero(stream)
        x = box[0] + (cells % width + 0.5) * CELL
        y = box[3] - (cells // width + 0.5) * CELL
        cells = cells[inside(np.column_stack([x, y]), zb)]
        keep = np.zeros(dest.size, bool)
        keep[cells] = True
        moving = cells[dest[cells] != cells]
        inflow = np.bincount(dest[moving], minlength=dest.size)
        seq = target / f"_{zone}_{arm}_{ha}ha.geojsonl"
        with seq.open("w", encoding="utf-8") as f:
            for head in moving[inflow[moving] != 1]:
                path = [head]
                while True:
                    j = dest[path[-1]]
                    if j == path[-1]:
                        break
                    path.append(j)
                    if not keep[j] or inflow[j] != 1:
                        break
                p = np.array(path)
                xy = np.column_stack(
                    [box[0] + (p % width + 0.5) * CELL, box[3] - (p // width + 0.5) * CELL]
                )
                last = p[-2]
                feature = {
                    "type": "Feature",
                    "properties": {"area_ha": round(float(acc[last]) * CELL**2 / 1e4, 2)},
                    "geometry": {"type": "LineString", "coordinates": xy.tolist()},
                }
                f.write(json.dumps(feature) + "\n")
        gpkg = target / f"{zone}_{arm}.gpkg"
        cmd = [os.environ["OGR2OGR"], "-f", "GPKG"]
        cmd += ["-update", "-overwrite"] if gpkg.exists() else []
        cmd += ["-a_srs", f"EPSG:{AREA['epsg']}", "-nln", f"drenagem_{ha}ha", str(gpkg), str(seq)]
        subprocess.run(cmd, check=True)
        print(gpkg, ha, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["dems", "metrics", "report", "vectors", "crops"])
    ap.add_argument("--domain", choices=list(DOMAINS), default="regiao")
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    ap.add_argument("--ref")
    ap.add_argument("--ref-shift", help="JSON folha -> [dx, dy] aplicado a referencia")
    ap.add_argument("--burn", help="GPKG com hid_trecho_drenagem_l e hid_massa_dagua_a")
    ap.add_argument("--ref-box", nargs=4, type=float, default=REF_BOX)
    ap.add_argument("--tag", default="bc25")
    ap.add_argument("--zones", nargs="+", choices=list(ZONES), default=[])
    ap.add_argument("--ha", nargs="+", type=int, default=list(THRESHOLDS_HA))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    save(OUT / "configuracao.json", {**CONFIG, "bracos": ARMS, "zonas": ZONES})
    if a.stage == "dems":
        build(a.domain, a.arms, a.force, a.burn)
    elif a.stage == "metrics":
        shifts = json.loads(Path(a.ref_shift).read_text(encoding="utf-8")) if a.ref_shift else None
        evaluate(a.domain, a.arms, a.ref, a.tag, a.ref_box, shifts)
    elif a.stage == "report":
        # Junta medicoes feitas por braco em processos separados.
        merged = {}
        for arm in a.arms:
            file = OUT / f"metricas_{a.domain}_{a.tag}_{arm}.json"
            if file.exists():
                for zone, rows in json.loads(file.read_text(encoding="utf-8")).items():
                    merged.setdefault(zone, {}).update(rows)
        save(OUT / f"metricas_{a.domain}_{a.tag}.json", merged)
        show(merged)
    else:
        for zone in a.zones:
            for arm in a.arms:
                if a.stage == "vectors":
                    vectors(zone, arm, a.ha)
                else:
                    domain, zb = ZONES[zone]
                    use(domain)
                    folder = OUT / "recortes"
                    folder.mkdir(exist_ok=True)
                    data = window(OUT / domain / f"{arm}.tif", zb)
                    write(folder / f"{zone}_{arm}.tif", data, grid(zb)[0], force=a.force)


if __name__ == "__main__":
    main()
