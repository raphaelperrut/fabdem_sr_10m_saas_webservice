import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

rasterio = pytest.importorskip("rasterio")
pytest.importorskip("scipy")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import gerar_mdt_hidro as g  # noqa: E402

X0, Y0, N = 700000.0, 8250000.0, 260


def plano(x: Any, y: Any) -> Any:
    """Em rampa suave a bicubica e exata, entao qualquer deslocamento aparece."""
    return 500 + 0.01 * (x - X0) + 0.02 * (Y0 - y)


def gravar(path: Path, unidade: str, cols: slice = slice(None)) -> str:
    k = np.arange(N) * 30 + 15
    z = plano(X0 + k[None, :], Y0 - k[:, None])[:, cols]
    data = np.round(z * 100).astype("i4") if unidade == "cm" else z.astype("f4")
    west = X0 + 30 * (cols.start or 0)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype=data.dtype,
        crs="EPSG:32722",
        transform=rasterio.transform.from_origin(west, Y0, 30, 30),
        nodata=-9999,
    ) as ds:
        ds.write(data, 1)
    return str(path)


def rodar(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *args: str) -> tuple[Path, str]:
    vazio = tmp_path / "sem_pesos"
    vazio.mkdir(exist_ok=True)
    saida = tmp_path / "saida"
    cmd = ["x", "--saida", str(saida), "--pesos", str(vazio), *args]
    monkeypatch.setattr(sys, "argv", cmd)
    with pytest.raises(SystemExit) as erro:
        g.main()
    return saida, str(erro.value)


@pytest.mark.parametrize("caso", ["cm", "m", "quadriculas"])
def test_missing_weights_still_deliver_an_aligned_bicubic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caso: str
) -> None:
    if caso == "quadriculas":
        partes = (slice(0, 130), slice(130, N))
        mdt = [gravar(tmp_path / f"{s.start}.tif", "cm", s) for s in partes]
    else:
        mdt = [gravar(tmp_path / "mdt.tif", caso)]
    unidade = "m" if caso == "m" else "cm"
    saida, erro = rodar(monkeypatch, tmp_path, "--mdt", *mdt, "--unidade", unidade)
    assert "canal_v2.pt, canal_v4.pt" in erro
    assert [p.name for p in saida.iterdir()] == ["MDT_10m_bicubica.tif"]
    with rasterio.open(saida / "MDT_10m_bicubica.tif") as ds:
        z, tr = ds.read(1), ds.transform
        assert (ds.crs.to_epsg(), ds.res) == (32722, (10.0, 10.0))
    x = tr.c + 10 * (np.arange(z.shape[1]) + 0.5)
    y = tr.f - 10 * (np.arange(z.shape[0]) + 0.5)
    np.testing.assert_allclose(z, plano(x[None, :], y[:, None]), atol=0.02)


def test_existing_results_are_never_overwritten(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "saida").mkdir()
    (tmp_path / "saida/drenagem.gpkg").write_text("edicao do usuario")
    mdt = gravar(tmp_path / "mdt.tif", "cm")
    saida, erro = rodar(monkeypatch, tmp_path, "--mdt", mdt, "--unidade", "cm")
    assert "Use outra pasta" in erro
    assert (saida / "drenagem.gpkg").read_text() == "edicao do usuario"


def test_margin_is_clipped_to_the_input_and_bbox_must_fit() -> None:
    box = (700000, 8240000, 720000, 8260000)
    dentro = g.transform_bounds("EPSG:32722", "EPSG:4326", 706000, 8246000, 712000, 8252000)
    zona, calc = g.recorte(box, dentro, 32722, 12)
    assert calc == box
    assert all(v % 10 == 0 for v in zona)
    with pytest.raises(SystemExit, match="nao cabe"):
        g.recorte(box, (dentro[0] - 1, *dentro[1:]), 32722, 12)


def test_output_zone_follows_longitude_and_hemisphere(tmp_path: Path) -> None:
    assert g.fuso(gravar(tmp_path / "mdt.tif", "cm")) == 32722
