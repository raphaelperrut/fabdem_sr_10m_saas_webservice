"""Probabilidade de canal aprendida no relevo do Fathom, para areas sem rede de apoio.

Uma U-Net pequena ve so derivadas do MDT (posicao relativa em quatro escalas, declividade,
curvatura e area de contribuicao) e aprende o eixo da BC25 em Santa Catarina. Nenhuma rede
vetorial e usada na aplicacao. ``prep`` grava os canais, ``train`` ajusta e ``predict`` aplica.
"""

import argparse
import sys
import time

import numpy as np
import rasterio
import shapely as sh
from rasterio.features import rasterize
from rasterio.warp import transform
from scipy import ndimage as ndi

import condition_fathom_breach as c

BC25 = c.OUT / "referencia_ibge/bc25_sc_completa/bc25_sc.gpkg"
BC25_RJ = c.OUT / "referencia_ibge/bc25_rj/bc25_rj.gpkg"
BC100 = c.OUT / "referencia_ibge/bc100_go_df/bc100_godf.gpkg"
# Faixa usada em cada dominio (oeste, leste): regiao a leste de 650 km fica para validacao.
TRAIN = {
    "regiao_n": (605000, 648000),
    "treino_planalto": (470000, 560000),
    "treino_norte": (690000, 738000),
}
# Relevo do Centro-Oeste, longe das folhas de teste; so entra quando pedido (--goias).
GOIAS = {k: c.DOMAINS[k][::2] for k in ("treino_go_oeste", "treino_go_leste")}
GOIAS["treino_go_sul"] = (452000, 485000)  # o leste valida os limiares
# Relevos mais variados (--more). As folhas reservadas ficam a mais de 100 km destas.
MORE = {
    k: c.DOMAINS[k][::2]
    for k in ("treino_rj_norte", "treino_rj_serra", "treino_go_centro", "treino_go_norte")
}
WIDTH_M = 12.0
BASE = 24


def folder(domain):
    path = c.OUT / domain / "canal"
    path.mkdir(exist_ok=True)
    return path


def features(domain):
    box = c.use(domain)
    z = c.parent("gauss1.5", box).astype("f4")
    out = []
    for sigma, scale in ((3, 1.0), (10, 3.0), (30, 10.0), (100, 30.0)):
        out.append(np.arcsinh((z - ndi.gaussian_filter(z, sigma)) / scale))
    gy, gx = np.gradient(z, c.CELL)
    out.append(np.arcsinh(20 * np.hypot(gx, gy)))
    out.append(np.arcsinh(200 * ndi.laplace(ndi.gaussian_filter(z, 1.0)) / c.CELL**2))
    with rasterio.open(c.OUT / domain / "GAU_BREACH_acc.tif") as ds:
        out.append(np.log10(np.maximum(np.nan_to_num(ds.read(1)), 1)) / 4)
    return np.stack(out).astype("f2")


def imagery(domain):
    """NDVI, NDMI e MNDWI da epoca seca, com zero onde falta imagem."""
    out = []
    for key in ("ndvi", "ndmi", "mndwi"):
        with rasterio.open(c.OUT / domain / f"sentinel2/{key}.tif") as ds:
            v = ds.read(1)
        out.append(np.where(v == c.NODATA, 0, np.clip(v, -1, 1)))
    return np.stack(out).astype("f2")


def patch(maps, rows, cols):
    """Recorte com os canais de todas as fontes empilhados."""
    return np.concatenate([m[:, rows, cols] for m in maps])


def sources(domain, s2):
    names = ("x.npy", "s2.npy") if s2 else ("x.npy",)
    return [np.load(folder(domain) / n, mmap_mode="r") for n in names]


def labels(domain):
    """Distancia em metros ao eixo da base do IBGE que cobre o dominio."""
    base = BC25_RJ if "_rj_" in domain else BC100 if "_go_" in domain else BC25
    box = c.use(domain)
    tr, shape = c.grid(box)
    lon, lat = transform(
        f"EPSG:{c.AREA['epsg']}", "EPSG:4674", [box[0], box[2]] * 2, [box[1]] * 2 + [box[3]] * 2
    )
    lines = c.reference(base)[0]
    lines = lines[sh.intersects(lines, sh.box(min(lon), min(lat), max(lon), max(lat)))]
    xy = sh.get_coordinates(lines)
    x, y = transform("EPSG:4674", f"EPSG:{c.AREA['epsg']}", xy[:, 0], xy[:, 1])
    lines = sh.set_coordinates(lines, np.column_stack([x, y]))
    dist = ndi.distance_transform_edt(rasterize(lines, shape, transform=tr) == 0) * c.CELL
    print(domain, len(lines), "trechos", flush=True)
    return dist.astype("f2")


def build_net(channels=7):
    import torch
    from torch import nn

    def block(a, b):
        return nn.Sequential(
            nn.Conv2d(a, b, 3, padding=1, bias=False),
            nn.BatchNorm2d(b),
            nn.ReLU(True),
            nn.Conv2d(b, b, 3, padding=1, bias=False),
            nn.BatchNorm2d(b),
            nn.ReLU(True),
        )

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            w = [BASE * k for k in (1, 2, 4, 8, 8)]
            pairs = zip([channels, *w[:-1]], w, strict=True)
            self.down = nn.ModuleList(block(a, b) for a, b in pairs)
            self.up = nn.ModuleList(block(w[i + 1] + w[i], w[i]) for i in (3, 2, 1, 0))
            self.out = nn.Conv2d(w[0], 1, 1)

        def forward(self, x):
            skip = []
            for i, layer in enumerate(self.down):
                x = layer(x if i == 0 else nn.functional.max_pool2d(x, 2))
                skip.append(x)
            for i, layer in enumerate(self.up):
                y = nn.functional.interpolate(x, scale_factor=2, mode="bilinear")
                x = layer(torch.cat([y, skip[3 - i]], 1))
            return self.out(x)[:, 0]

    return Net()


def train(minutes, name, areas, seed=0, s2=False, init=None):
    import torch

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    data = []
    for domain, (west, east) in areas.items():
        x = sources(domain, s2)
        d = np.load(folder(domain) / "d.npy", mmap_mode="r")
        w = c.DOMAINS[domain][0]
        data.append((x, d, round((west - w) / c.CELL), round((east - w) / c.CELL)))
    size = 256
    spots = [("regiao_n", r, k) for r in range(600, 7800, 800) for k in range(4600, 6700, 500)]
    if "treino_go_sul" in areas:
        spots += [("treino_go_sul", r, k) for r in range(100, 5300, 300) for k in (3400, 4300)]
    places = {s for s, _, _ in spots}
    inputs = {s: sources(s, s2) for s in places}
    target = {s: [np.load(folder(s) / "d.npy", mmap_mode="r")[None]] for s in places}
    val = [
        np.stack([patch(m[s], slice(r, r + size), slice(k, k + size)) for s, r, k in spots])
        for m in (inputs, target)
    ]
    val = [val[0].astype("f4"), val[1][:, 0].astype("f4")]
    prob = np.array([d.shape[0] * (k1 - k0) for _, d, k0, k1 in data], float)
    prob /= prob.sum()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    net = build_net(10 if s2 else 7).to(dev)
    if init:
        net.load_state_dict(torch.load(c.OUT / f"modelo_canal/{init}.pt", weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    # Precisao simples de proposito: nesta GPU (T1000) a mista ficou cinco vezes mais lenta.
    torch.backends.cudnn.benchmark = True
    loss_of = torch.nn.functional.binary_cross_entropy_with_logits

    def loss(out, d):
        y = torch.exp(-(d**2) / (2 * WIDTH_M**2))
        ok = (d < 1500).float()
        weight = (1 + 4 * y) * ok
        return (loss_of(out, y, reduction="none") * weight).sum() / weight.sum()

    start = time.time()
    step, best, run = 0, 9.0, []
    while (now := (time.time() - start) / (60 * minutes)) < 1:
        for g in opt.param_groups:
            g["lr"] = 2e-3 * min(1, (step + 1) / 200) * (0.5 + 0.5 * np.cos(np.pi * now))
        xs, ds = [], []
        for i in rng.choice(len(data), 12, p=prob):
            x, d, k0, k1 = data[i]
            r = rng.integers(0, d.shape[0] - size)
            k = rng.integers(k0, k1 - size)
            a = patch(x, slice(r, r + size), slice(k, k + size))
            b = d[r : r + size, k : k + size]
            t = rng.integers(4)
            a, b = np.rot90(a, t, (1, 2)), np.rot90(b, t)
            if rng.random() < 0.5:
                a, b = a[..., ::-1], b[..., ::-1]
            a = a.astype("f4")
            if rng.random() < 0.3:  # nao depender so do caminho D8
                a[6] = 0
            if s2 and rng.random() < 0.2:  # funcionar tambem sem imagem
                a[7:] = 0
            xs.append(a)
            ds.append(b.astype("f4"))
        net.train()
        x = torch.from_numpy(np.stack(xs)).to(dev)
        d = torch.from_numpy(np.stack(ds)).to(dev)
        value = loss(net(x), d)
        opt.zero_grad()
        value.backward()
        opt.step()
        run.append(value.item())
        step += 1
        if step % 200 == 0:
            net.eval()
            with torch.no_grad():
                got = [
                    loss(
                        net(torch.from_numpy(val[0][i : i + 9]).to(dev)).float(),
                        torch.from_numpy(val[1][i : i + 9]).to(dev),
                    ).item()
                    for i in range(0, len(spots), 9)
                ]
            v = float(np.mean(got))
            print(step, f"{now:.2f} treino {np.mean(run[-200:]):.4f} valid {v:.4f}", flush=True)
            if v < best:
                best = v
                torch.save(net.state_dict(), c.OUT / f"modelo_canal/{name}.pt")


def predict(domain, name, s2=False, models=None):
    """``models``: media de varios modelos, cada um tambem com o relevo espelhado."""
    import torch

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    nets = []
    for m in models or [name]:
        net = build_net(10 if s2 else 7).to(dev).eval()
        net.load_state_dict(torch.load(c.OUT / f"modelo_canal/{m}.pt", weights_only=True))
        nets.append(net)
    flips = ((), (2,), (3,), (2, 3)) if models else ((),)

    def chance(t):
        out = [torch.sigmoid(n(t.flip(f))).flip([i - 1 for i in f]) for n in nets for f in flips]
        return torch.stack(out).mean(0).cpu().numpy()

    x = np.concatenate(sources(domain, s2)) if s2 else sources(domain, s2)[0]
    h, w = x.shape[1:]
    size, edge = 512, 64
    out = np.zeros((h, w), "f4")
    pad = np.pad(x, ((0, 0), (edge, size), (edge, size)), mode="reflect")
    inner = size - 2 * edge
    with torch.no_grad():
        for r in range(0, h, inner):
            row = [pad[:, r : r + size, k : k + size] for k in range(0, w, inner)]
            for i in range(0, len(row), 6):
                t = torch.from_numpy(np.stack(row[i : i + 6]).astype("f4")).to(dev)
                p = chance(t)
                for j, q in enumerate(p):
                    k = (i + j) * inner
                    part = q[edge:-edge, edge:-edge][: h - r, : w - k]
                    out[r : r + part.shape[0], k : k + part.shape[1]] = part
    c.use(domain)
    c.write(folder(domain) / f"{name}.tif", out, c.grid(c.DOMAINS[domain])[0], force=True)
    print(domain, name, "p99", np.percentile(out[::9, ::9], 99), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["prep", "prep_s2", "train", "predict"])
    ap.add_argument("--domains", nargs="+", default=[])
    ap.add_argument("--name", default="canal_v1")
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--goias", action="store_true")
    ap.add_argument("--more", action="store_true")
    ap.add_argument("--init")
    ap.add_argument("--models", nargs="+")
    ap.add_argument("--s2", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    (c.OUT / "modelo_canal").mkdir(exist_ok=True)
    if a.stage == "train":
        areas = TRAIN | (GOIAS if a.goias else {}) | (MORE if a.more else {})
        train(a.minutes, a.name, areas, a.seed, a.s2, a.init)
        return
    for domain in a.domains:
        if a.stage == "prep":
            np.save(folder(domain) / "x.npy", features(domain))
            if domain in TRAIN | GOIAS | MORE:
                np.save(folder(domain) / "d.npy", labels(domain))
            print(domain, "pronto", flush=True)
        elif a.stage == "prep_s2":
            np.save(folder(domain) / "s2.npy", imagery(domain))
        else:
            predict(domain, a.name, a.s2, a.models)


if __name__ == "__main__":
    sys.exit(main())
