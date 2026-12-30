import json
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import condition_fathom_breach as c


def test_receivers_follow_whitebox_pointer() -> None:
    p = np.zeros((3, 3), int)
    p[1, 1] = 1
    p[0, 2] = 8
    d = c.receivers(p)
    assert d[4] == 2
    assert d[2] == 5
    assert d[0] == 0


def test_links_preserve_length_and_position() -> None:
    dest = np.array([1, 2, 2])
    xy, w = c.links(dest, np.array([[True, True, True]]), (0, 0, 30, 10), 3)
    assert w.sum() == pytest.approx(20)
    assert np.allclose(xy[:, 1], 5)
    assert xy[:, 0].min() == 7.5
    assert xy[:, 0].max() == 22.5


def test_densify_keeps_total_length() -> None:
    line = sh.LineString([(0, 0), (103, 0)])
    xy, w = c.densify(np.array([line]), 5)
    assert w.sum() == pytest.approx(103)
    assert len(xy) == 21


def test_verdict_rule() -> None:
    base = {"f1": 0.50, "acerto": 0.5, "completude": 0.5}
    assert c.verdict(base, {"f1": 0.56, "acerto": 0.56, "completude": 0.56}) == "ganha com folga"
    assert c.verdict(base, {"f1": 0.56, "acerto": 0.70, "completude": 0.46}) == "ganha por pouco"
    assert c.verdict(base, {"f1": 0.505, "acerto": 0.505, "completude": 0.505}) == "nao ganha"


def test_write_refuses_overwrite_and_keeps_float32(tmp_path: Path) -> None:
    f = tmp_path / "z.tif"
    z = np.array([[1.234567, 2.0], [3.0, 4.0]], "f4")
    tr, _ = c.grid((0, 0, 20, 20))
    c.write(f, z, tr)
    with rasterio.open(f) as ds:
        assert ds.dtypes[0] == "float32"
        assert np.array_equal(ds.read(1), z)
        assert ds.nodata == c.NODATA
    with pytest.raises(FileExistsError):
        c.write(f, z, tr)


def test_domains_align_with_b0_grid() -> None:
    for box in c.DOMAINS.values():
        assert (box[0] - 499980) % 10 == 0
        assert (7124340 - box[3]) % 10 == 0


def test_vectors_split_at_confluence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Dois afluentes diagonais e um canal: tres trechos.
    monkeypatch.setattr(c, "OUT", tmp_path)
    monkeypatch.setattr(c, "DOMAINS", {"d": (0, 0, 30, 40)})
    monkeypatch.setattr(c, "ZONES", {"z": ("d", (0, 0, 30, 40))})
    monkeypatch.setenv("OGR2OGR", "x")
    monkeypatch.setattr(c.subprocess, "run", lambda *a, **k: None)
    (tmp_path / "d").mkdir()
    p = np.zeros((4, 3), "i2")
    p[0, 0], p[0, 2], p[1, 1], p[2, 1] = 4, 16, 8, 8
    acc = np.where(p > 0, 200, 0).astype("f4")
    acc[3, 1] = 200
    tr, _ = c.grid((0, 0, 30, 40))
    c.write(tmp_path / "d/A_d8.tif", p, tr, nodata=-1)
    c.write(tmp_path / "d/A_acc.tif", acc, tr)
    c.vectors("z", "A", [1])
    rows = (tmp_path / "drenagem/_z_A_1ha.geojsonl").read_text().splitlines()
    lines = [json.loads(r)["geometry"]["coordinates"] for r in rows]
    assert len(lines) == 3
    assert [15.0, 5.0] in [q[-1] for q in lines]
