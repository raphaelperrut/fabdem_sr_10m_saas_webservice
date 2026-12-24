import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import consolidate_fathom_hydro as c


def test_contact_requires_connected_fall():
    y = np.full(49, 105.0)
    y[22] = 103
    y[25] = 102
    lab = np.zeros(49, int)
    lab[23:26] = 1
    hit = np.zeros(49, bool)
    assert not c.breach(y, lab, hit, 7, 22, 23, 25, y)
    hit[25] = True
    edits = c.breach(y, lab, hit, 7, 22, 23, 25, y)
    assert set(edits) == {23, 24}
    assert 103 > edits[23] > edits[24] > 102
    assert np.array_equal(c.apply_edits(y, edits, 7), c.apply_edits(y, edits, 49))


def test_interface_no_displacement():
    y = np.full(49, 105.0)
    y[24] = 102
    y[25] = 103
    lab = np.zeros(49, int)
    lab[25] = 3
    hit = lab > 0
    assert c.spill(y, lab, hit, 7, 24, 3) == {24: 103 + c.STEP}
    y[23] = 102.5
    assert not c.spill(y, lab, hit, 7, 24, 3)


def test_confidence():
    d = np.array([1, 2, 2, 3])
    row = {
        "stop": d[d],
        "closed": np.array([0, 0, 0, 1], bool),
        "hit": np.array([1, 1, 0, 0], bool),
        "d": d,
    }
    base = dict(row, stop=np.array([2, 3, 2, 3]))
    assert c.confidence(base, row, np.array([0, 1, 2, 0])).tolist() == [1, 2, 2, 3]
