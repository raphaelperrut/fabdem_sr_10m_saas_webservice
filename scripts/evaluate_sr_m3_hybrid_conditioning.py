"""One DEV-gated TI33 L0 experiment. All conditioning occurs on the stitched DEM."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import train_sr_m3_ti33_l1 as prev  # noqa: E402

r, t, f = prev.r, prev.t, prev.f
read, sha, require = t.read, t.sha, t.require
HEAD = "9ee5d43311093cbe76f73a9ff2b9a78903d910af"
PREV = "6372d6e35e0920b7179baaa18f6f57cfb3a8923c1e96cc15d17d919985cf0742"
CHECK = "ec9199789fb7db10ac84d308900d756f967653bbb61c1a7c4c2062e65bb17053"
OUT = t.OUT.with_name("S02-I16A-M3-HYBRID-CONDITIONING")
TEST = t.ROOT / "tests/unit/test_sr_m3_hybrid_conditioning.py"
WEIGHTS = t.OUT / "M3_C2_TI33.pt"
NAMES = ("B0", "TI33_L0", "LOW", "HYBRID")
RELIEF = (0.10, 3.0)


def save(name, obj):
    with (OUT / name).open("xb") as stream:
        stream.write(f.encode(obj))


def authenticate():
    require(
        f.git("rev-parse", "HEAD") == HEAD and f.git("branch", "--show-current") == f.BRANCH,
        "baseline",
    )
    p = prev.OUT
    require(sha(p / "result_manifest.json") == PREV, "L1 seal")
    m = read(p / "result_manifest.json")
    require(
        read(p / "decision.json") == dict(m["decision"], RESULT_SHA256=PREV)
        and m["decision"]["M3_TI33_L1_STATUS"] == "REJECT_DEV",
        "L1 rejection",
    )
    pins = read(p / "protocol.json")["inputs"]
    pins.update({(p / k).as_posix(): v for k, v in m["artifacts"].items()})
    pins[Path(prev.__file__).as_posix()] = m["script"]
    missing = [k for k in pins if not Path(k).is_file()]
    require(not missing, str(missing))
    for path, h in pins.items():
        require(sha(path) == h, path)
    freeze = read(t.OUT / "freeze.json")
    require(
        sha(WEIGHTS) == CHECK == freeze["sha256"]
        and freeze["norm"] == sha(t.OUT / "normalization.json")
        and freeze["protocol"] == sha(t.OUT / "training_protocol.json")
        and read(t.OUT / "training_protocol.json")["geometry"] == sha(t.OUT / "geometry.json"),
        "TI33",
    )
    for path in (Path(__file__), TEST, p / "decision.json", p / "result_manifest.json"):
        pins[path.as_posix()] = sha(path)
    return pins


def low_weight(b):
    import numpy as np
    from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

    valid = np.isfinite(b)
    hi = maximum_filter(np.where(valid, b, -np.inf), 3)
    lo = minimum_filter(np.where(valid, b, np.inf), 3)
    u = np.clip((hi - lo - RELIEF[0]) / (RELIEF[1] - RELIEF[0]), 0, 1)

    def blur(a):
        return gaussian_filter(a.astype(float), sigma=1.0, radius=3, mode="constant")

    return np.where(
        valid, blur(valid * u * u * (3 - 2 * u)) / np.maximum(blur(valid), 1e-15), np.nan
    )


def routes(a):
    """Steepest D8 with the same tie order as the TI33 review. NoData is open."""
    import numpy as np

    h, w = a.shape
    valid = np.isfinite(a)
    delta = r.neighbors(np.where(valid, a, np.nanmin(a) - 1.0))
    slopes = delta / np.sqrt(np.array([2, 1, 2, 1, 1, 2, 1, 2]))[:, None, None]
    step = np.array([-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1])
    ids = np.arange(a.size).reshape(a.shape)
    link = ids.copy()
    link[1:-1, 1:-1] += np.where((slopes.min(0) < 0) & valid[1:-1, 1:-1], step[slopes.argmin(0)], 0)
    terminal = np.pad((delta.min(0) >= 0), 1) & valid
    strict = np.pad((delta.min(0) > 0), 1) & valid
    dest = link.ravel()
    for _ in range(a.size.bit_length()):
        dest = dest[dest]
    exits = valid & ~terminal.ravel()[dest].reshape(a.shape)
    return link, terminal, strict, exits


def pond(a):
    import numpy as np

    # Priority flood is a diagnostic mask only. Never copy filled heights to an output.
    valid = np.isfinite(a)
    return np.where(valid, r.sinks(np.where(valid, a, np.nanmin(a) - 1.0))[0], 0.0)


def flat_edges(a, b):
    import numpy as np

    return (r.neighbors(a) == 0) & (r.neighbors(b) != 0) & np.isfinite(r.neighbors(b))


def condition(b, low, reference, depth):
    """Cancel only affected residuals. Each iteration retires at least one correction."""
    import numpy as np
    from scipy.ndimage import maximum_filter

    def ring(mask):
        return maximum_filter(mask, 3)

    link, stop, _, out = reference
    valid = np.isfinite(b)
    protected = ring(stop | (depth > 0)) & valid
    residual = np.where(protected, 0.0, low)
    steps = 0
    while True:
        surface = b + residual
        _, now, _, exits = routes(surface)
        # Frontier on the original flow graph, not the entire upstream catchment.
        lost = out & ~exits & (exits | ~valid).ravel()[link]
        flats = np.pad(flat_edges(surface, b).any(0), 1)
        bad = (now != stop) | lost | flats
        if not bad.any():
            require(not (out & ~exits).any(), "downstream loss")
            return residual, protected, steps
        changed = ring(bad) & valid & (residual != 0)
        require(changed.any(), "rollback stalled")
        residual[changed] = 0.0
        steps += 1


def pipeline(b, p, weight, reference, depth):
    import numpy as np

    low = p * weight
    h, protected, n = condition(b, low, reference, depth)
    require(np.array_equal(np.isfinite(h), np.isfinite(b)), "NoData")
    return {"B0": np.zeros_like(p), "TI33_L0": p, "LOW": low, "HYBRID": h}, protected, n


def magnitude(d):
    import numpy as np

    a = np.abs(d)
    changed = a > 0
    return {
        "pixels": int(changed.sum()),
        "area_m2": int(changed.sum()) * 100,
        "mean_abs_m": float(a.mean()),
        "p95_m": float(np.quantile(a, 0.95)),
        "max_m": float(a.max()),
        "changed_mean_m": float(a[changed].mean()) if changed.any() else 0.0,
    }


def config(pins, policy):
    import numpy as np
    import rasterio
    import scipy
    import torch

    return {
        "HEAD": HEAD,
        "previous": PREV,
        "inputs": pins,
        "weights": CHECK,
        "environment": {
            "python": sys.version,
            "exe": sys.executable,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "rasterio": rasterio.__version__,
            "torch": str(torch.__version__),
            "cuda": torch.version.cuda,
            "gpu": torch.cuda.get_device_name(),
            "device": policy["device"],
        },
        "source": "Experimental FABDEM V1-2. Fathom operational priority, not tested.",
        "low": {
            "input": "B10 3x3 range m, cubic smoothstep",
            "limits": RELIEF,
            "normalized_gaussian_sigma_px": 1,
            "radius_px": 3,
            "truth_used": False,
        },
        "conditioning": "After stitching retain B0 in pond and terminal footprints plus one cell. "
        "Iteratively cancel LOW residuals in 3x3 neighborhoods of changed "
        "terminals, added ties and lost D8 exit frontiers. Open perimeter. No elevation filling.",
        "gates": read(t.prior.v.design.OUT / "m3_intervention_contract.json")["acceptance"][
            "per_block_frozen_gates"
        ],
        "selection": "TI33 error rules, all gates per strip and pooled LOW. "
        "Require invariance, no new D8 stops, flats or lost exits. Only HYBRID is eligible.",
        "shifts": t.SHIFTS,
        "tolerances": t.TOL,
        "regression": "Consumed only. PEC metres and vertical compatibility conditional.",
    }


def evaluate(key, group, box, model, norm, device):
    import numpy as np

    x, y, v = r.domain(key, group, box)
    b = x[0]
    old = read(t.OUT / "evaluation" / (key + ".json"))
    mask = hashlib.sha256(v.tobytes()).hexdigest()
    require(mask == old["mask_sha256"] and v.all() and np.isfinite(b).all(), "support")
    z = t.features(x, norm)
    w = low_weight(b)
    ref = routes(b)
    depth = pond(b)
    require(np.array_equal(ref[3], r.drainage(b)), "D8 reference")
    phases = []
    for phase in (0, 64):
        p = t.predict(model, z, box, norm, device, phase)
        require(
            np.array_equal(p, t.predict(model, z, box, norm, device, phase)), "repeat inference"
        )
        products, protected, n = pipeline(b, p, w, ref, depth)
        replay = pipeline(b, p, w, ref, depth)[0]
        require(all(np.array_equal(products[k], replay[k]) for k in NAMES), "repeat conditioning")
        phases.append(products)
    products, control = phases
    with np.load(r.OUT / (key + ".npz"), allow_pickle=False) as cache:
        require(np.array_equal(cache["current"], products["TI33_L0"]), "TI33 replay")
    _, protected, n = pipeline(b, products["TI33_L0"], w, ref, depth)
    changes = {}
    for c in t.SHIFTS:
        shifted = t.features(x, norm, c)
        q = (
            products["TI33_L0"]
            if np.array_equal(z, shifted)
            else t.predict(model, shifted, box, norm, device)
        )
        a = b + c
        trial = pipeline(a, q, low_weight(a), routes(a), pond(a))[0]
        changes[str(c)] = {k: float(np.max(np.abs(trial[k] - products[k]))) for k in NAMES}
    dt = r.neighbors(y)
    robust = np.pad((np.abs(dt) > 0.02).all(0) & (dt < 0).any(0), 1)
    truth_exit = r.drainage(y)
    metrics = {}
    pits = {}
    rasters = {
        "valid": v,
        "B0": b,
        "T10": y,
        "weight": w,
        "protected": protected,
        "truth_exit": truth_exit,
        "conditioning": products["HYBRID"] - products["LOW"],
        "B0_depth": depth,
    }
    for name, p in products.items():
        result = t.compare(group, box, b, y, v, p, control[name])
        g = result["gates"]
        a = b + p
        _, terminal, strict, exits = routes(a)
        require(np.array_equal(exits, r.drainage(a)), "D8 mismatch")
        pits[name] = strict & robust
        require(
            int(pits[name].sum()) == g["hydrological"]["all"]["candidate"]["new_robust_pit"],
            "pit count",
        )
        dep = depth if name == "B0" else pond(a)
        new_flat = int(flat_edges(a, b).sum())
        hyd = {
            "robust_pits": int(pits[name].sum()),
            "terminals": prev.transitions(ref[1], terminal),
            "strict_pits": prev.transitions(ref[2], strict),
            "new_flat_directed_edges": new_flat,
            "ponded": prev.transitions(depth > 0, dep > 0),
            "exit_pixels": int(exits.sum()),
            "B0_exit_transitions": prev.transitions(ref[3], exits),
            "truth_exit_loss": int((truth_exit & ~exits).sum()),
            "truth_exit_support": int(truth_exit.sum()),
        }
        invariant = max(row[name] for row in changes.values()) <= t.TOL["prediction_m"]
        metrics[name] = dict(
            result,
            hydrology=hyd,
            correction=magnitude(p),
            pass_flags=dict(
                prev.flags(g),
                technical=g["technical"]["PASS"],
                vertical=invariant,
                no_new_terminal=not hyd["terminals"]["new"],
                no_new_flat=not new_flat,
                no_lost_B0_exit=not hyd["B0_exit_transitions"]["removed"],
            ),
        )
        rasters.update(
            {name: a, name + "_pits": pits[name], name + "_exit": exits, name + "_pond": dep}
        )
    require(metrics["TI33_L0"]["raw"] == old[t.ID]["raw"], "metrics replay")
    transitions = {
        a + "_to_" + d: prev.transitions(pits[a], pits[d])
        for a, d in (("B0", "TI33_L0"), ("B0", "LOW"), ("B0", "HYBRID"), ("LOW", "HYBRID"))
    }
    with (OUT / (key + ".npz")).open("xb") as stream:
        np.savez_compressed(stream, **rasters)
    row = {
        "products": metrics,
        "mask": mask,
        "box_rc": box,
        "grid": group["grid"],
        "translations": changes,
        "robust_transitions": transitions,
        "iterations": n,
        "protected_pixels": int(protected.sum()),
        "attenuation": magnitude(products["LOW"] - products["TI33_L0"]),
        "conditioning": magnitude(rasters["conditioning"]),
    }
    save(key + ".json", row)
    print(key, metrics["HYBRID"]["raw"], metrics["HYBRID"]["pass_flags"], flush=True)
    return (box, x, y, v), products, row


def passes(scores, flags, identity):
    return (
        t.passes(scores["HYBRID"], scores["B0"])
        and identity
        and all(all(flags[k].values()) for k in ("g01", "g02"))
    )


def run():
    import numpy as np

    pins = authenticate()
    policy = read(t.OUT / "training_protocol.json")
    torch = prev.runtime(policy)
    device = policy["device"]
    model = prev.network(policy)
    state = torch.load(WEIGHTS, map_location="cpu", weights_only=True)
    require(state["candidate"] == t.ID and state["epoch"] == 5 and state["steps"] == 30, "L0")
    model.load_state_dict(state["state_dict"])
    model.eval().requires_grad_(False).to(device)
    norm = read(t.OUT / "normalization.json")
    contract = config(pins, policy)
    OUT.mkdir()
    save("config.json", contract)
    seal = sha(OUT / "config.json")
    save("freeze.json", {"config_sha256": seal, "DEV_reads": 0})
    print("Frozen", seal, flush=True)
    dev, results, flags = {}, {}, {}
    low = []
    for key, (group, box) in prev.domains(None).items():
        k = group["short"]
        data, products, row = evaluate(key, group, box, model, norm, device)
        dev[k], results[k] = data, products
        _, x, y, v = data
        low.append(np.abs(products["HYBRID"][v & (np.abs(y - x[0]) <= 0.1)]))
        flags[k] = row["products"]["HYBRID"]["pass_flags"]
    scores = {name: t.metrics(dev, {k: p[name] for k, p in results.items()}) for name in NAMES}
    low = np.concatenate(low)
    limits = contract["gates"]["identity"]
    identity = bool(
        low.size
        and low.mean() <= limits["max_mean_abs_m"]
        and np.quantile(low, 0.95) <= limits["max_p95_abs_m"]
    )
    ok = passes(scores, flags, identity)
    require(sha(OUT / "config.json") == seal, "configuration drift")
    save(
        "dev.json",
        {
            "metrics": scores,
            "flags": flags,
            "identity": identity,
            "LOW_quantiles_m": np.quantile(low, [0.5, 0.9, 0.95, 0.99]).tolist(),
            "LOW_mean_m": float(low.mean()),
            "accuracy": t.passes(scores["HYBRID"], scores["B0"]),
            "eligible": ok,
            "config": seal,
        },
    )
    regression = {}
    if ok:
        save(
            "selection.json", {"candidate": "HYBRID", "config": seal, "dev": sha(OUT / "dev.json")}
        )
        for key, (group, box) in r.specs().items():
            if not key.startswith("DEV"):
                _, _, row = evaluate(key, group, box, model, norm, device)
                regression[key] = row["products"]["HYBRID"]["pass_flags"]
    status = "PASS_DEV_REGRESSION_RECORDED" if ok else "REJECT_DEV"
    decision = {
        "M3_HYBRID_STATUS": status,
        "BASELINE_HEAD": HEAD,
        "L1_REJECTION_SHA256": PREV,
        "CHECKPOINT_SHA256": CHECK,
        "CONFIG_SHA256": seal,
        "DEV": read(OUT / "dev.json"),
        "REGRESSION": regression or "NOT_RUN",
        "TRAINING_STEPS": 0,
        "PRODUCTION_CHANGE": False,
        "FATHOM_TESTED": False,
        "NEXT_STAGE": "STOP",
    }
    files = {p.name: sha(p) for p in OUT.iterdir()}
    save("result_manifest.json", {"decision": decision, "files": files})
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))


def verify():
    pins = authenticate()
    m = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    require(read(OUT / "decision.json") == dict(m["decision"], RESULT_SHA256=digest), "decision")
    require(
        read(OUT / "config.json")["inputs"] == pins
        and sha(OUT / "config.json")
        == read(OUT / "freeze.json")["config_sha256"]
        == m["decision"]["CONFIG_SHA256"],
        "freeze",
    )
    for name, h in m["files"].items():
        require(sha(OUT / name) == h, name)
    print("VERIFIED", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for action in (run, verify):
        modes.add_argument(
            "--" + action.__name__, dest="action", action="store_const", const=action
        )
    parser.parse_args().action()
