"""TI33 paired context and hydrological review on consumed domains."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import train_sr_m3_ti33 as t  # noqa: E402

HEAD = "4110bb63cce36f11f201af5a2790fdc036dc1657"
PREV = "8b31a5d307536fe0de07f783600642d838cf5aef49a7fb70dfc7ab40ba1323e1"
CHECK = "ec9199789fb7db10ac84d308900d756f967653bbb61c1a7c4c2062e65bb17053"
OUT = t.OUT.with_name("S02-I16A-M3-TI33-REGRESSION-REVIEW")
f, read, sha, require = t.f, t.read, t.sha, t.require


def save(name, obj):
    with (OUT / name).open("xb") as fp:
        fp.write(f.encode(obj))


def baseline():
    require(
        f.git("rev-parse", "HEAD") == HEAD and f.git("branch", "--show-current") == f.BRANCH,
        "HEAD/branch",
    )


def authenticate():
    baseline()
    p = t.OUT
    require(sha(p / "result_manifest.json") == PREV, "previous seal")
    m = read(p / "result_manifest.json")
    require(read(p / "decision.json") == {**m["decision"], t.KEY: PREV}, "decision")
    inputs = {**m["inputs"], **{(p / k).as_posix(): v for k, v in m["artifacts"].items()}}
    for path, h in inputs.items():
        require(sha(path) == h, path)
    freeze = read(p / "freeze.json")
    require(
        freeze["sha256"] == CHECK == sha(p / (t.ID + ".pt"))
        and freeze["norm"] == sha(p / "normalization.json")
        and freeze["DEV_PASS"],
        "selection",
    )
    protocol = read(p / "training_protocol.json")
    require(
        protocol["geometry"] == sha(p / "geometry.json")
        and protocol["script"] == sha(p / "training_source.txt"),
        "geometry",
    )
    for path in [
        p / "decision.json",
        p / "result_manifest.json",
        f.OUT / "m3_b0_dev.json",
        t.ROOT / "scripts/ablate_sr_tiling_merge.py",
        t.ROOT / "scripts/establish_sr_scientific_baseline.py",
    ]:
        inputs[path.as_posix()] = sha(path)
    return inputs


def specs():
    groups = read(f.OUT / "m3_input_authentication.json")["groups"]
    geo = read(t.OUT / "geometry.json")
    result = {}
    for g, s in zip(groups, geo["split"]["groups"], strict=True):
        for split, role in [("DEV", "DEV"), ("M3_CONFIRM", "CONFIRM")]:
            result[role + "_" + g["short"]] = (g, s["boxes_rc"][split])
    for k in ("AP", "RS"):
        result[k] = (read(t.prior.PEC / k / "inputs.json")["group"], [0, 0, 640, 640])
    return result


def domain(key, g, box):
    from unittest.mock import patch

    with patch.object(f, "allowed_read", lambda s: require(s == key, "scope")):
        return f.read_region(g, key, box)


def continuous(model, z, box, norm, torch, device):
    # One forward per whole strip or square. Extra normalized zeros decouple
    # the outer tensor edge from the entire owned region.
    tile = t.context(z, box, t.expand(box, 58))
    with torch.no_grad():
        return (
            model(torch.from_numpy(tile[None]).to(device))[0, 0, 58:-58, 58:-58].cpu().numpy()
            * norm["TARGET_SCALE"]
        ).astype("float64")


def infer():
    import numpy as np

    inputs = authenticate()
    protocol = read(t.OUT / "training_protocol.json")
    torch = f.configure_runtime()
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    device = protocol["device"]
    require(str(torch.__version__) == protocol["torch"], "runtime")
    norm = read(t.OUT / "normalization.json")
    arch = protocol["architecture"]
    model = f.make_model(arch, read(f.R0 / "m3_architecture_contract.json")[arch])
    state = torch.load(t.OUT / (t.ID + ".pt"), map_location="cpu", weights_only=True)
    require(
        state["epoch"] == 5 and state["steps"] == 30 and state["candidate"] == t.ID, "checkpoint"
    )
    model.load_state_dict(state["state_dict"])
    model.eval().requires_grad_(False).to(device)
    OUT.mkdir(exist_ok=False)
    save(
        "authentication.json",
        {
            "inputs": inputs,
            "head": HEAD,
            "context": (
                "shared isolated split preprocessing, canonical 128+42 each side vs one"
                " continuous forward with 58 normalized zero exterior pixels"
            ),
            "prior": PREV,
            "checkpoint": CHECK,
        },
    )
    for key, (g, box) in specs().items():
        x, y, v = domain(key, g, box)
        prev = read(t.OUT / "evaluation" / (key + ".json"))
        require(hashlib.sha256(v.tobytes()).hexdigest() == prev["mask_sha256"], "mask")
        z = t.features(x, norm)
        p = t.predict(model, z, box, norm, device)
        require(f.pixel_metrics(x[0] + p, y, v) == prev[t.ID]["raw"], "canonical replay")
        q = continuous(model, z, box, norm, torch, device)
        require(q.shape == p.shape and np.isfinite(q).all(), "context")
        with (OUT / (key + ".npz")).open("xb") as fp:
            np.savez_compressed(fp, current=p, continuous=q)
        print(key, float(np.abs(q - p).max()), flush=True)
    save("prediction_hashes.json", {p.name: sha(p) for p in OUT.glob("*.npz")})


def distribution(x):
    import numpy as np

    if not x.size:
        return {"n": 0}
    return {
        "n": int(x.size),
        "mean": float(x.mean()),
        "p50": float(np.median(x)),
        "p95": float(np.percentile(x, 95)),
        "max": float(x.max()),
    }


def sinks(a):
    """Open-boundary eight-connected priority flood, diagnostic only."""
    import heapq

    import numpy as np
    from scipy.ndimage import label

    h, w = a.shape
    flat = a.ravel()
    filled = flat.copy()
    seen = np.zeros_like(a, dtype=bool)
    seen[[0, -1], :] = True
    seen[:, [0, -1]] = True
    seen = seen.ravel()
    heap = [(flat[i], int(i)) for i in np.flatnonzero(seen)]
    heapq.heapify(heap)
    while heap:
        level, i = heapq.heappop(heap)
        r, c = divmod(i, w)
        for rr in range(max(1, r - 1), min(h - 1, r + 2)):
            for cc in range(max(1, c - 1), min(w - 1, c + 2)):
                j = rr * w + cc
                if seen[j]:
                    continue
                seen[j] = True
                filled[j] = max(level, flat[j])
                heapq.heappush(heap, (filled[j], j))
    depth = (filled - flat).reshape(a.shape)
    labels, n = label(depth > 0, structure=np.ones((3, 3)))
    return depth, labels, np.bincount(labels.ravel()) * 100


def footprint(info, centers):
    import numpy as np

    depth, labels, areas = info
    ids = np.unique(labels[centers])
    ids = ids[ids > 0]
    sizes = areas[ids]
    return {
        "centers": int(centers.sum()),
        "depth_to_spill_m": distribution(depth[centers]),
        "distinct_connected_fills": int(ids.size),
        "area_m2": int(sizes.sum()),
        "area_per_fill_m2": distribution(sizes),
    }


def zones(shape):
    import numpy as np

    r, c = np.indices(shape)
    edge = (r < 32) | (c < 32) | (r >= shape[0] - 32) | (c >= shape[1] - 32)
    seam = np.zeros(shape, bool)
    for index, length in zip([r, c], shape, strict=True):
        for line in range(128, length, 128):
            seam |= np.abs(index - line) < 32
    return {
        "all": np.ones(shape, bool),
        "internal_seam": seam & ~edge,
        "exterior": edge,
        "interior": ~edge & ~seam,
    }


def neighbors(a):
    import numpy as np

    return np.stack(
        [
            a[1 + dr : a.shape[0] - 1 + dr, 1 + dc : a.shape[1] - 1 + dc] - a[1:-1, 1:-1]
            for dr in (-1, 0, 1)
            for dc in (-1, 0, 1)
            if (dr, dc) != (0, 0)
        ]
    )


def drainage(a):
    """Strict steepest D8 descent. Ties use first in row-major order, flats stop."""
    import numpy as np

    h, w = a.shape
    diffs = neighbors(a) / np.sqrt(np.array([2, 1, 2, 1, 1, 2, 1, 2]))[:, None, None]
    index = np.arange(a.size).reshape(a.shape)
    links = index.copy()
    step = np.array([-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1])
    links[1:-1, 1:-1] += np.where(diffs.min(axis=0) < 0, step[diffs.argmin(axis=0)], 0)
    links = links.ravel()
    for _ in range(a.size.bit_length()):
        links = links[links]
    r, c = np.divmod(links.reshape(a.shape), w)
    return (r == 0) | (c == 0) | (r == h - 1) | (c == w - 1)


def review_hydro(b, y, p, expected):
    import numpy as np

    sr = b + p
    dt = neighbors(y)
    robust = (np.abs(dt) > 0.02).all(axis=0) & (dt < 0).any(axis=0)

    def pad(a):
        return np.pad(a, 1)

    truth_pits = pad((dt > 0.02).all(axis=0))
    fields = {"B0": b, "TI33": sr}
    fills = {k: sinks(a) for k, a in fields.items()}
    truth_out = drainage(y)
    low = np.abs(y - b) <= 0.1
    pit, loss, broken = {}, {}, {}
    stats = {}
    for name, a in fields.items():
        delta = neighbors(a)
        pit[name] = pad(robust & (delta > 0).all(axis=0))
        loss[name] = pad(robust & ~((dt < 0) & (delta < 0)).any(axis=0))
        broken[name] = truth_out & ~drainage(a)
        compare = expected["all"]["B0" if name == "B0" else "candidate"]
        require(
            int(pit[name].sum()) == compare["new_robust_pit"]
            and int(loss[name].sum()) == compare["downslope_order_loss"],
            "hydro mismatch",
        )
        edges = np.abs(dt) > 0.02
        inversions = edges & (dt * delta <= 0)
        stats[name] = {
            "unsupported_pits": footprint(fills[name], pit[name]),
            "truth_pit_centers_also_strict_pits": int(
                (truth_pits & pad((delta > 0).all(axis=0))).sum()
            ),
            "order_directed_edges": int(edges.sum()),
            "ties_or_reversals": int(inversions.sum()),
            "violation_fraction": float(inversions.sum() / edges.sum()),
            "gradient_error_m_per_m": distribution(
                np.abs(delta[[1, 3, 4, 6]] - dt[[1, 3, 4, 6]]) / 10
            ),
            "roughness_3x3_range_m": distribution(
                np.maximum(0, delta.max(axis=0)) - np.minimum(0, delta.min(axis=0))
            ),
        }
    events = {}
    for key, sets in [("pits", pit), ("order_loss", loss), ("D8_exit_loss", broken)]:
        first, second = sets["B0"], sets["TI33"]
        events[key] = {
            "added": second & ~first,
            "persistent": first & second,
            "removed": first & ~second,
        }
    records = {}
    for label, z in zones(y.shape).items():
        support = int((z & pad(robust)).sum())
        correction = np.abs(p[z & low])
        row = {
            "area_pixels": int(z.sum()),
            "robust_support": support,
            "truth_D8_exit_support": int((z & truth_out).sum()),
            "LOW_abs_correction": distribution(correction),
            "LOW_over_0.1m": int((correction > 0.1).sum()),
        }
        for key, types in events.items():
            denom = support if key != "D8_exit_loss" else row["truth_D8_exit_support"]
            row[key] = {}
            for kind, mask in types.items():
                n = int((mask & z).sum())
                row[key][kind] = {"count": n, "rate": n / denom if denom else None}
        records[label] = row
    for name in fields:
        require(
            int((pit[name] & zones(y.shape)["interior"]).sum())
            == expected["interior"]["B0" if name == "B0" else "candidate"]["new_robust_pit"],
            "interior mismatch",
        )
    dp = neighbors(p)
    return {
        "products": stats,
        "zones": records,
        "reference_robust_minima": footprint(sinks(y), truth_pits),
        "transition_fills": {
            kind: {name: footprint(fills[name], mask) for name in fields}
            for kind, mask in events["pits"].items()
        },
        "residual_range_3x3_m": distribution(
            np.maximum(0, dp.max(axis=0)) - np.minimum(0, dp.min(axis=0))
        ),
        "residual_absolute_cardinal_step_m": distribution(np.abs(dp[[1, 3, 4, 6]])),
        "correction_relative_to_neighbor_mean_m": {
            kind: distribution((-dp.mean(axis=0))[mask[1:-1, 1:-1]])
            for kind, mask in events["pits"].items()
        },
    }


def analyze():
    import numpy as np

    auth = read(OUT / "authentication.json")
    require(auth["inputs"] == authenticate(), "input drift")
    hashes = read(OUT / "prediction_hashes.json")
    geometry = read(t.OUT / "geometry.json")
    rows = [
        p for p in read(f.OUT / "m3_two_group_membership.json")["patches"] if p["split"] == "TRAIN"
    ]
    require(f.encode(t.geometry(geometry["split"], rows)) == f.encode(geometry), "geometry")
    for g in geometry["split"]["groups"]:
        boxes = g["boxes_rc"]
        for role, box in boxes.items():
            for other, b in boxes.items():
                if other != role:
                    require(not f.intersection(box, b), "split intersection")
        for row in geometry["training"]:
            if row["id"].startswith(g["short"]):
                for support in row["supports"]:
                    require(f.intersection(support, boxes["TRAIN"]) == support, "leakage")
    dev = []
    results = {}
    for key, (g, box) in specs().items():
        x, y, v = domain(key, g, box)
        b = x[0]
        require(v.all(), "incomplete stencil domain")
        file = OUT / (key + ".npz")
        require(sha(file) == hashes[file.name], "prediction drift")
        with np.load(file, allow_pickle=False) as cache:
            p, q = cache["current"], cache["continuous"]
        old = read(t.OUT / "evaluation" / (key + ".json"))
        current = old[t.ID]
        require(hashlib.sha256(v.tobytes()).hexdigest() == old["mask_sha256"], "paired mask drift")
        full = t.compare(g, box, b, y, v, q, q)
        delta = (p - q)[v]
        results[key] = {
            "mask_sha256": old["mask_sha256"],
            "pixels": int(v.sum()),
            "B0": old["B0"]["raw"],
            "current": current,
            "continuous": full,
            "difference": {
                "MAE": float(np.abs(delta).mean()),
                "RMSE": float(np.sqrt(np.mean(delta**2))),
                "max_abs": float(np.abs(delta).max()),
                "changed": int(np.count_nonzero(delta)),
            },
        }
        if key.startswith("DEV"):
            dev.append((b - y)[v])
        else:
            results[key]["hydrology"] = review_hydro(b, y, p, current["gates"]["hydrological"])
        print(key, results[key]["difference"], flush=True)
    rms = [float(np.sqrt(np.mean(e**2))) for e in dev]
    macro = float(np.mean(rms))
    pooled = float(np.sqrt(np.mean(np.concatenate(dev) ** 2)))
    require(
        macro == read(f.OUT / "m3_b0_dev.json")["macro"]["RMSE"]
        and pooled == read(t.OUT / "freeze.json")["B0"]["pooled"]["RMSE"],
        "aggregation drift",
    )
    rmse = {
        "rmse": rms,
        "n": [e.size for e in dev],
        "sum_squared_error": [float(e @ e) for e in dev],
        "macro": macro,
        "pooled": pooled,
    }
    save(
        "metrics.json",
        {
            "domains": results,
            "DEV_B0": rmse,
            "geometry": geometry,
            "definitions": {
                "hydro": (
                    "R0 robust event masks. Added and removed relative to B0 by center. A "
                    "reference minimum has all eight neighbors >0.02m higher. Reference "
                    "support does not prove natural origin."
                ),
                "fill": (
                    "Diagnostic 8-connected priority flood with open domain edges. At "
                    "specified centers measure depth to spill. Count area of distinct "
                    "connected positive-depth components containing those centers once per "
                    "category, 100 m2/cell. Categories can share a component."
                ),
                "D8_exit_loss": (
                    "Supplemental only. Count reference paths reaching domain edge where "
                    "product stops internally. Strict steepest descent, row-major ties, "
                    "flats stop. Local cropped domains, no regional outlet claim."
                ),
                "zones": (
                    "Frozen 32 px criterion. Exterior takes precedence. Internal seams are "
                    "the remaining near-boundary cells. Rates divide by zone-specific "
                    "robust or reference-exit supports."
                ),
                "roughness": (
                    "3x3 maximum minus minimum, metres. Gradient and order use complete "
                    "interior centers and directed neighbor pairs. LOW over 0.1 m is "
                    "descriptive, gate is mean and p95."
                ),
            },
        },
    )


def spectral_review(data, inputs):
    import numpy as np

    import establish_sr_scientific_baseline as ops

    old = f.OUT / "m3_materialization_manifest.json"
    expected = read(t.prior.v.confirm.OUT / "result_manifest.json")["inputs"][old.as_posix()]
    require(sha(old) == expected["sha256"], "old DEV manifest")
    inputs[old.as_posix()] = sha(old)
    result = {}
    for key, (g, box) in specs().items():
        if key.startswith("DEV"):
            x, y, valid = domain(key, g, box)
            entry = next(a for a in read(old)["DEV"] if a["group_id"] == g["group_id"])
            require(entry["box"] == box and valid.all(), "DEV common support")
            for name, a in [("input", x), ("target", y)]:
                require(
                    hashlib.sha256(a.tobytes()).hexdigest() == entry[name + "_sha256"],
                    "historical DEV array drift",
                )
        with np.load(OUT / (key + ".npz")) as src:
            spectrum = ops.frequencies(src["current"], np.eye(2) * 10)["axis"]
        modes = {}
        for axis, pair in data[key]["current"]["diagnostics"]["long_axis_640"].items():
            for period, base in pair["B0"]["mode_amplitude_m"].items():
                sr = pair["SR"]["mode_amplitude_m"][period]
                power = spectrum[axis]["psd"][640 // int(period)] / 640
                modes[axis + "/" + period] = {
                    "B0_m": base,
                    "TI33_m": sr,
                    "delta_m": sr - base,
                    "residual_power_m2": power,
                    "twice_cross_term_m2": sr**2 - base**2 - power,
                }
        result[key] = modes
    save("spectral_decomposition.json", result)


def seal():
    data = read(OUT / "metrics.json")["domains"]
    inputs = authenticate()
    require(inputs == read(OUT / "authentication.json")["inputs"], "drift")
    unchanged = all(a["difference"]["changed"] == 0 for a in data.values())
    hydro = all(
        a["hydrology"]["zones"]["interior"]["pits"]["added"]["count"]
        > a["hydrology"]["zones"]["interior"]["pits"]["removed"]["count"]
        for a in data.values()
        if "hydrology" in a
    )
    require(unchanged and hydro, "review evidence before classifying")
    require(
        all(
            a["current"]["raw"] == a["continuous"]["raw"]
            and all(
                a["current"]["gates"][k] == value for k, value in a["continuous"]["gates"].items()
            )
            for a in data.values()
        ),
        "context gate drift",
    )
    spectral_review(data, inputs)
    for path in [Path(__file__), t.ROOT / "tests/unit/test_sr_m3_ti33_review.py"]:
        inputs[path.as_posix()] = sha(path)
    decision = {
        "BASELINE_HEAD": HEAD,
        "TI33_RESULT_SHA256": PREV,
        "CHECKPOINT_SHA256": CHECK,
        "GEOMETRY_AUDIT_STATUS": "PASS_MACRO_VS_POOLED_ONLY",
        "INFERENCE_CONTEXT_EFFECT": "ZERO_CHANGED_PIXELS",
        "PRIMARY_FAILURE_MECHANISM": (
            "Residual varies across neighbors and perturbs local gradients even "
            "with complete context. L0 has no local derivative or ordering "
            "constraint."
        ),
        "HYDROLOGICAL_FAILURE_MECHANISM": (
            "Corrections reverse downhill relationships and create unsupported pits"
            " even in interiors."
        ),
        "RECOMMENDED_INTERVENTION": "B",
        "TRAINING_STEPS": 0,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "S02_I16A_M3_TI33_GEOMORPHOLOGICAL_HYDROLOGICAL_LOSS_RETRAINING",
        "scope": (
            "Consumed regression only. PEC vertical units assumed metres. No causal loss ablation."
        ),
        "vertical_invariance": (
            "Unchanged TI33 representation and weights. Original six-offset checks retained."
        ),
        "DEV_B0": read(OUT / "metrics.json")["DEV_B0"],
    }
    files = {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}
    save("result_manifest.json", {"inputs": inputs, "decision": decision, "artifacts": files})
    save("decision.json", {**decision, "RESULT_SHA256": sha(OUT / "result_manifest.json")})


def verify():
    baseline()
    m = read(OUT / "result_manifest.json")
    d = read(OUT / "decision.json")
    require(
        d.pop("RESULT_SHA256") == sha(OUT / "result_manifest.json") and d == m["decision"],
        "decision drift",
    )
    require(
        d["CHECKPOINT_SHA256"] == CHECK
        and d["TI33_RESULT_SHA256"] == PREV
        and d["BASELINE_HEAD"] == HEAD,
        "anchors",
    )
    for p, h in m["inputs"].items():
        require(sha(p) == h, p)
    for p, h in m["artifacts"].items():
        require(sha(OUT / p) == h, p)
    print("PASS", sha(OUT / "result_manifest.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ["infer", "analyze", "seal", "verify"]:
        mode.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
    elif args.infer:
        infer()
    elif args.analyze:
        analyze()
    else:
        seal()
