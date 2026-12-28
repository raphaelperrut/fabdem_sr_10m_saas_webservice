import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import compare_fathom_strategies as b


def fixture():
    z = np.full((13, 13), 12.0)
    z[6, 1:12] = [10.2, 10.1, 10, 10.4, 10.2, 9.9, 9.8, 9.7, 9.6, 9.5, 9.4]
    z[4:6, 3] = [10.7, 10.3]
    lab = np.zeros_like(z, bool)
    lab[6, 1:12] = True
    s = np.indices(z.shape)[1] * 10.0
    return z.astype("f").astype(float).ravel(), lab.ravel(), s.ravel(), 81, 84


def test_cross_and_tributary():
    z, m, s, i, j = fixture()
    step = float(np.spacing(np.float32(10)))
    before = b.r.route(z.reshape(13, 13))[0]
    assert before[i] == i
    after, log = b.breach(z, 13, m, s, [(i, [j], True)], step)
    assert log[0]["route"] == (i, i + 1, i + 2, j)
    d = b.r.route(after.reshape(13, 13))[0]
    assert j in b.m.trace(d, i - 26)
    assert np.array_equal(after[~m], z[~m])
    assert np.array_equal(d, b.r.route(after.astype("f").astype(float).reshape(13, 13))[0])
    assert np.array_equal(after, b.breach(z + 800, 13, m, s, [(i, [j], True)], step)[0] - 800)


@pytest.mark.parametrize("case", ["divide", "dam", "unconfirmed", "closed", "nodata", "mask"])
def test_abstention(case):
    z, m, s, i, j = fixture()
    targets = [j]
    if case == "divide":
        z[i + 1] = 11.2
    if case in ("dam", "mask"):
        m[i + 2] = False
    if case == "unconfirmed":
        targets = []
    if case == "closed":
        z[j] = 10.0
    if case == "nodata":
        z[i + 1] = np.nan
    after, _ = b.breach(z, 13, m, s, [(i, targets, False)], 2**-20)
    assert np.array_equal(after, z, equal_nan=True)
    assert b.r.route(after.reshape(13, 13))[0][i] == i


def test_competing_diagonal_and_flat():
    z, m, s, i, j = fixture()
    z[i + 1 : i + 3] = 10
    low = i - 12
    m[low] = True
    z[low] = 9.8
    after, logs = b.breach(z, 13, m, s, [(i, [low, j], False)], 2**-20)
    assert logs[0]["route"] == (i, low)
    assert b.r.route(after.reshape(13, 13))[0][i] == low
    m[low] = False
    z[low] = 12
    after, _ = b.breach(z, 13, m, s, [(i, [j], False)], 2**-20)
    assert after[i + 1] < 10
    assert after[i + 2] < after[i + 1]
    assert j in b.m.trace(b.r.route(after.astype("f").reshape(13, 13))[0], i)


def test_closed_water_is_not_a_destination():
    z, m, s, i, j = fixture()
    a = {"flat": m.astype(int), "geom": (s, s * 0, s * 0), "width": 13, "outlet": np.zeros_like(m)}
    d, _, closed = b.r.route(z.reshape(13, 13))
    row = {"d": d, "closed": closed, "acc": np.full(len(d), 105), "hit": np.zeros_like(m)}
    z[j:90] = 9
    d, _, closed = b.r.route(z.reshape(13, 13))
    row.update(d=d, closed=closed)
    starts = b.proposals(z, row, a, {"tributaries": []}, m)
    assert not next(v[1] for v in starts if v[0] == i)


def test_least_cost_competing_exits():
    z, mask, s, i, j = fixture()
    # Diagonal detour removes less material than the straight crossing.
    via, toe = i - 12, i - 11
    mask[[via, toe]] = True
    z[via] = 10.05
    z[toe] = 9.7
    before = b.r.route(z.reshape(13, 13))[0]
    assert before[i] == i
    y, logs = b.breach(z, 13, mask, s, [(i, [toe, j], True)], 2**-20)
    assert logs[0]["route"] == (i, via, toe)
    d = b.r.route(y.astype("f").reshape(13, 13))[0]
    assert toe in b.m.trace(d, i)
    assert y[i + 1] == z[i + 1]
