"""One fresh TI33 experiment. All disk outputs are outside the repository."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
os.environ["GDAL_PAM_ENABLED"] = "NO"
ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / ".venv/Lib/site-packages"))
import diagnose_sr_m3_absolute_elevation_sensitivity as prior  # noqa: E402

f = prior.f
read, require, sha = prior.read, prior.require, prior.sha
HEAD = "00e810bf6211c55afac94bd1ad269e669926faae"
PREV = "ff63b0625f5cb1055d279920cd31cd23308ea707eecf9690913f7bfa5657e3a8"
OUT = prior.ROOT / "S02-I16A-M3-TI33-TRAINING"
TEST = ROOT / "tests/unit/test_sr_m3_ti33.py"
ID = "M3_C2_TI33"
KEY = "M3_TI33_TRAINING_RESULT_SHA256"
SHIFTS = (-800, -400, -100, 100, 400, 800)
TOL = {"relative_m": 1e-9, "normalized": 1e-5, "prediction_m": 1e-4}


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as fp:
        fp.write(f.encode(value))


def baseline():
    require(
        f.git("rev-parse", "HEAD") == HEAD and f.git("branch", "--show-current") == f.BRANCH,
        "baseline drift",
    )


def auth():
    baseline()
    inputs = {}

    def pin(p, h):
        require(sha(p) == h, str(p))
        inputs[Path(p).as_posix()] = h
        return p

    manifest = read(pin(prior.OUT / "result_manifest.json", PREV))
    require(
        read(prior.OUT / "decision.json") == {**manifest["decision"], prior.KEY: PREV},
        "prior drift",
    )
    for name, h in manifest["artifacts"].items():
        pin(prior.OUT / name, h)
    for path, h in manifest["inputs"].items():
        pin(path, h)
    hist = read(pin(prior.v.confirm.OUT / "result_manifest.json", prior.HIST))

    def load(name):
        p = f.OUT / (name + ".json")
        return read(pin(p, hist["inputs"][p.as_posix()]["sha256"]))

    groups = load("m3_input_authentication")["groups"]
    for g in groups:
        for p in g["rasters"]:
            pin(p, hist["inputs"][p]["sha256"])
    split = load("m3_two_group_split_contract")
    rows = [p for p in load("m3_two_group_membership")["patches"] if p["split"] == "TRAIN"]
    config = load("m3_training_config")
    orig = load("m3_c2_training")
    for p in [
        TEST,
        ROOT / "scripts/design_sr_proxy_m2_loss.py",
        ROOT / "scripts/design_sr_m3_retraining.py",
    ]:
        pin(p, sha(p))
    return inputs, groups, split, rows, config, orig


def relative(base):
    import numpy as np
    from scipy.ndimage import uniform_filter

    valid = np.isfinite(base)

    def sums(a):
        return uniform_filter(a.astype(np.float64), 33, mode="constant", cval=0) * 1089

    count = np.rint(sums(valid))
    mean = sums(np.where(valid, base, 0)) / np.maximum(count, 1)
    return np.where(valid, base - mean, np.nan)


def expand(box, r):
    a, b, d, e = box
    return [a - r, b - r, d + r, e + r]


def crop(x, domain, box):
    a, b, d, e = box
    u, w = domain[:2]
    return x[..., a - u : d - u, b - w : e - w]


def context(x, domain, box):
    import numpy as np

    a, b, d, e = box
    y = np.zeros((*x.shape[:-2], d - a, e - b), x.dtype)
    intersection = f.intersection(domain, box)
    crop(y, box, intersection)[...] = crop(x, domain, intersection)
    return y


def geometry(split, rows):
    boxes = {g["short"]: g["boxes_rc"] for g in split["groups"]}
    plans = []
    for row in rows:
        domain = boxes[row["short"]]["TRAIN"]
        core = row["target_bounds_rc"]
        pair = [core, [z + 64 for z in core]]
        for c in pair:
            require(f.intersection(c, domain) == c, "supervised leakage")
        plans.append(
            {
                "id": row["patch_id"],
                "cores": pair,
                "supports": [f.intersection(domain, expand(c, 58)) for c in pair],
            }
        )
    require(len(plans) == 6, "membership")
    return {
        "split": split,
        "training": plans,
        "radius": [16, 42, 58],
        "tolerances": TOL,
        "offsets": SHIFTS,
        "boundary": (
            "Compute masked float64 33x33 once per isolated split. Clip all reads "
            "to domain. Pad normalized features outside domain with zero. Retain "
            "128 cores and 64 paired offset. CNN input 212. No guard pixels used."
        ),
        "dev": (
            "Pooled MAE, RMSE, earliest. Strict MAE improvement, RMSE nonworsening,"
            " each group MAE and RMSE <=1.05 times baseline. No fallback. "
            "Regression only after PASS."
        ),
        "invariance": (
            "Check all offsets before optimization. After freeze measure residual "
            "response without changing selection."
        ),
        "regression": (
            "Consumed data only. Full block per-block gates, strips long axis only,"
            " original paired masks. Report regressions without model selection."
        ),
    }


def prepare(groups, split, rows):
    import numpy as np

    data = {}
    for g, spec in zip(groups, split["groups"], strict=True):
        require(g["short"] == spec["short"], "order")
        for role in ["TRAIN", "DEV"]:
            box = spec["boxes_rc"][role]
            x, t, v = f.read_region(g, role, box)
            data[g["short"], role] = (box, x, t, v)
    samples = []
    rel = []
    for row in rows:
        box, x, t, v = data[row["short"], "TRAIN"]
        m = row["paired_meta_bounds_rc"]
        samples.append((row, *[crop(z, box, m) for z in [x, t, v]]))
        a = crop(relative(x[0]), box, row["target_bounds_rc"])
        rel.append(a[np.isfinite(a)])
    norm = f.fit_normalization(samples)
    require(norm == read(f.OUT / "m3_train_normalization.json"), "physical calibration drift")
    a = np.concatenate(rel)
    norm["INPUT_MEAN"][0] = float(a.mean())
    norm["INPUT_STD"][0] = float(a.std())
    require(norm["INPUT_STD"][0] > 0, "zero variance")
    norm["channel1"] = "B10 minus local masked mean, TRAIN canonical cores"
    return data, norm


def features(x, norm, shift=0):
    y = x.copy()
    y[0] = relative(x[0] + shift)
    return f.normalize(y, norm)


def precheck(data, norm, model, torch, device):
    import numpy as np

    errors = []
    box, x, _, _ = data["g01", "TRAIN"]
    core = [256, 128, 384, 256]
    z = features(x, norm)

    def forward(a):
        tile = context(a, box, expand(core, 42))
        with torch.no_grad():
            return (
                model(torch.from_numpy(tile[None]).to(device))[0, 0, 42:-42, 42:-42].cpu().numpy()
                * norm["TARGET_SCALE"]
            )

    ref = forward(z)
    for offset in SHIFTS:
        shifted = features(x, norm, offset)
        error = float(np.abs(forward(shifted) - ref).max())
        require(
            error <= TOL["prediction_m"] and np.abs(shifted - z).max() <= TOL["normalized"],
            "translation check",
        )
        errors.append(error)
    return errors


def batches(data, norm, rows, plan, torch, device):
    import numpy as np

    result = []
    for row, p in zip(rows, plan["training"], strict=True):
        box, x, t, v = data[row["short"], "TRAIN"]

        def pair(a, r, domain=box, cores=p["cores"]):
            return torch.from_numpy(np.stack([context(a, domain, expand(c, r)) for c in cores])).to(
                device
            )

        result.append(
            (
                pair(features(x, norm), 42),
                pair(np.where(v, x[0], 0), 16),
                pair(np.where(v, t, 0), 16),
                pair(v, 16),
            )
        )
    return result


def predict(model, z, box, norm, device, phase=0):
    import numpy as np
    import torch

    result = np.full(z.shape[1:], np.nan)
    hits = np.zeros_like(result)
    with torch.no_grad():
        for r in range(-phase, 640, 128):
            for c in range(-phase, 640, 128):
                core = [r, c, r + 128, c + 128]
                region = f.intersection(core, box)
                if not region:
                    continue
                tile = context(z, box, expand(core, 42))
                a = (
                    model(torch.from_numpy(tile[None]).to(device))[0, 0, 42:-42, 42:-42]
                    .cpu()
                    .numpy()
                    * norm["TARGET_SCALE"]
                )
                crop(result, box, region)[...] = crop(a, core, region)
                crop(hits, box, region)[...] += 1
    require((hits == 1).all() and np.isfinite(result).all(), "inference coverage/finite")
    return result


def metrics(data, preds):
    import numpy as np

    scores = {}
    errors = []
    for k, (_, x, t, v) in data.items():
        pred = f.compose(x[0], preds[k]) if preds else x[0]
        scores[k] = f.pixel_metrics(pred, t, v)
        errors.append((pred - t)[v])
    e = np.concatenate(errors)
    scores["pooled"] = f.pixel_metrics(e, np.zeros_like(e), np.ones_like(e, dtype=bool))
    return scores


def passes(score, b0):
    return (
        score["pooled"]["MAE"] < b0["pooled"]["MAE"]
        and score["pooled"]["RMSE"] <= b0["pooled"]["RMSE"]
        and all(score[k][m] <= 1.05 * b0[k][m] for k in ["g01", "g02"] for m in ["MAE", "RMSE"])
    )


def train():
    import numpy as np

    inputs, groups, split, rows, config, orig = auth()
    plan = geometry(split, rows)
    OUT.mkdir(exist_ok=True)
    if (OUT / "geometry.json").exists():
        require((OUT / "geometry.json").read_bytes() == f.encode(plan), "frozen geometry drift")
        require(
            {p.name for p in OUT.iterdir()} == {"geometry.json", "protocol.json"},
            "cannot repeat training",
        )
    else:
        save("geometry.json", plan)
    policy = config["R0_training"]
    opt = policy["optimizer"]
    arch, loss = config["candidate_matrix"]["M3_C2"]
    require(opt["schedule"] == "constant" and loss == "L0_M2_WEIGHTED_L1", "policy")
    torch = f.configure_runtime()
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    device = "cuda" if torch.cuda.is_available() else "cpu"
    save(
        "training_protocol.json",
        {
            "HEAD": HEAD,
            "prior": PREV,
            "inputs": inputs,
            "geometry": sha(OUT / "geometry.json"),
            "script": sha(__file__),
            "candidate": ID,
            "optimizer": opt,
            "patience": policy["early_stop_patience"],
            "max_epochs": 25,
            "architecture": arch,
            "loss": loss,
            "device": device,
            "torch": str(torch.__version__),
            "seed": 42,
        },
    )
    with (OUT / "training_source.txt").open("xb") as stream:
        stream.write(Path(__file__).read_bytes())
    subprocess.run(
        [
            str(ROOT / ".venv/Scripts/python.exe"),
            "-B",
            "-m",
            "pytest",
            str(TEST),
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
        ],
        check=True,
    )
    data, norm = prepare(groups, split, rows)
    save("normalization.json", norm)
    f.seed_all(torch)
    model = f.make_model(arch, read(f.R0 / "m3_architecture_contract.json")[arch])
    initial = f.state_digest(model)
    require(initial == orig["initial_state_sha256"], "fresh C2 seed mismatch")
    model = model.to(device)
    errors = precheck(data, norm, model.eval(), torch, device)
    save(
        "pretrain_checks.json",
        {"pytest": "PASS", "initial": initial, "translation_errors": errors, "steps": 0},
    )
    batch = batches(data, norm, rows, plan, torch, device)
    dev = {k: a for (k, s), a in data.items() if s == "DEV"}
    b0 = metrics(dev, None)
    optimizer = torch.optim.Adam(
        model.parameters(), **{k: v for k, v in opt.items() if k not in ["name", "schedule"]}
    )
    best = (float("inf"), float("inf"))
    steps = stale = 0
    path = OUT / (ID + ".pt")
    for epoch in range(1, min(25, policy["max_epochs"]) + 1):
        model.train()
        order = np.random.Generator(np.random.PCG64(42 + epoch)).permutation(len(rows)).tolist()
        losses = []
        for index in order:
            x, b, t, v = batch[index]
            optimizer.zero_grad(set_to_none=True)
            output = model(x)[:, 0, 26:-26, 26:-26]
            value = f.loss_value(output, b, t, v, norm, loss)
            require(bool(torch.isfinite(value)), "nonfinite loss")
            value.backward()
            require(
                all(bool(torch.isfinite(p.grad).all()) for p in model.parameters()),
                "gradient failure",
            )
            optimizer.step()
            steps += 1
            losses.append(float(value.detach()))
        model.eval()
        predictions = {
            k: predict(model, features(x, norm), box, norm, device)
            for k, (box, x, t, v) in dev.items()
        }
        score = metrics(dev, predictions)
        key = score["pooled"]["MAE"], score["pooled"]["RMSE"]
        if key < best:
            best = key
            selected = {
                "candidate": ID,
                "epoch": epoch,
                "steps": steps,
                "DEV": score,
                "norm": sha(OUT / "normalization.json"),
                "protocol": sha(OUT / "training_protocol.json"),
            }
            torch.save({**selected, "state_dict": model.state_dict()}, path)
            stale = 0
        else:
            stale += 1
        save(
            f"epochs/{epoch:02}.json",
            {"score": score, "order": order, "loss": losses, "steps": steps},
        )
        print(epoch, steps, key, "best", selected["epoch"], flush=True)
        if stale >= policy["early_stop_patience"]:
            break
    save(
        "freeze.json",
        {
            **selected,
            "sha256": sha(path),
            "total_steps": steps,
            "B0": b0,
            "DEV_PASS": passes(selected["DEV"], b0),
        },
    )
    print(read(OUT / "freeze.json"), flush=True)


def compare(group, box, base, t, v, p, control):
    import numpy as np

    import ablate_sr_tiling_merge as seams

    sr = f.compose(base, p)
    raw = f.pixel_metrics(sr, t, v)
    error = (sr - t)[v]
    centered = f.pixel_metrics(
        error - error.mean(), np.zeros_like(error), np.ones_like(error, dtype=bool)
    )
    full = t.shape == (640, 640)
    axes = ["x", "y"] if full else ["x" if t.shape[1] == 640 else "y"]
    spectra = {}
    checks = []
    for axis in axes:
        dx = f.strip_diagnostics(
            {**group, "short": "g01" if axis == "x" else "g02"}, base, t, v, p, control, box
        )
        spectra[axis] = dx["long_axis_640"]
        for coords in ([128, 256, 384, 512], [128], [256], [384], [512]):
            before, after = [
                seams.anchor.boundary_metrics(np.where(v, a - t, np.nan), coords, axis)
                for a in [base, sr]
            ]
            checks.append(
                {"axis": axis, "coordinates": coords, **seams.seam_comparison(before, after, 0.01)}
            )
    dx["long_axis_640"] = spectra
    dx["status"] = "FULL_BLOCK" if full else "GEOMETRY_AMENDED"
    dx["selection_role"] = "diagnostic only"
    gates = prior.v.gate_results(
        dx,
        checks,
        True,
        0,
        read(prior.v.design.OUT / "m3_intervention_contract.json")["acceptance"][
            "per_block_frozen_gates"
        ],
    )
    for h in gates["hydrological"].values():
        h["candidate"] = h.pop("S025")
    # Historical predictions are immutable comparators. Their control phase
    # is not part of this experiment and must not be inferred from a zero delta.
    if control is p:
        gates.pop("technical")
        gates.pop("phase")
        dx.pop("phase")
        gates.pop("all_applicable_PASS")
    return {
        "raw": raw,
        "centered": centered,
        "amplitude": prior.stats(p[v]),
        "gates": gates,
        "diagnostics": dx,
        "fraction_improved": float((np.abs(error) < np.abs((base - t)[v])).mean()),
    }


def assess_domain(key, group, box, model, old, norm, device, freeze):
    from unittest.mock import patch

    import numpy as np

    role = key.split("_")[0]
    require(role == "DEV" or freeze["DEV_PASS"], "DEV gate closed")
    with patch.object(f, "allowed_read", lambda s: require(s == role, "scope")):
        x, t, v = f.read_region(group, role, box)
    z = features(x, norm)
    p = predict(model, z, box, norm, device)
    require(np.array_equal(p, predict(model, z, box, norm, device)), "canonical repeat")
    q = predict(model, z, box, norm, device, 64)
    require(np.array_equal(q, predict(model, z, box, norm, device, 64)), "phase repeat")
    shifts = {}
    for c in SHIFTS:
        changed = features(x, norm, c)
        diff = float(np.max(np.abs(changed - z)))
        # Bit-identical tensors have identical outputs under the verified deterministic model.
        delta = np.zeros_like(p) if diff == 0 else predict(model, changed, box, norm, device) - p
        shifts[str(c)] = {
            "max_input": diff,
            "max_residual": float(np.max(np.abs(delta))),
            "MAE": float(np.abs(delta).mean()),
            "RMSE": float(np.sqrt(np.mean(delta**2))),
            "max_SR_translation_error": float(
                np.abs((x[0][v] + c + p[v] + delta[v]) - (x[0][v] + p[v]) - c).max()
            ),
        }
    if role == "DEV":
        original = f.infer(old, x, read(f.OUT / "m3_train_normalization.json"), box, device)
        require(
            f.pixel_metrics(f.compose(x[0], p), t, v) == freeze["DEV"][group["short"]], "DEV replay"
        )
    elif role == "CONFIRM":
        with np.load(
            prior.v.confirm.OUT / "predictions" / (group["short"] + "_confirm.npz"),
            allow_pickle=False,
        ) as cache:
            require(np.array_equal(cache["paired_valid"], v), "history support")
            original = cache["P"]
    else:
        original = np.load(prior.PEC / role / "residual_0.npy", allow_pickle=False)
        require(v.all(), "PEC mask mismatch")
    products = {"B0": np.zeros_like(p), "C2": original, "S025": 0.25 * original, ID: p}
    results = {
        k: compare(group, box, x[0], t, v, a, q if k == ID else a) for k, a in products.items()
    }
    results["translations"] = shifts
    results["translation_pass"] = all(
        row["max_input"] <= TOL["normalized"] and row["max_residual"] <= TOL["prediction_m"]
        for row in shifts.values()
    )
    results["mask_sha256"] = __import__("hashlib").sha256(v.tobytes()).hexdigest()
    save("evaluation/" + key + ".json", results)
    print(key, results[ID]["raw"], results["translation_pass"], flush=True)
    return results


def summarize_domain(row):
    gates = row[ID]["gates"]
    return {
        "products": {
            k: {name: row[k][name] for name in ("raw", "centered", "amplitude")}
            for k in ["B0", "C2", "S025", ID]
        },
        "gates": {
            **{
                key: all(item["PASS"] for item in gates[key].values())
                for key in ["structural", "periodicity", "hydrological"]
            },
            "seams": all(a["status"] == "PASS" for a in gates["seams"]),
            **{key: gates[key]["PASS"] for key in ["technical", "phase", "identity"]},
        },
        "translation_pass": row["translation_pass"],
        "max_residual_change_m": max(z["max_residual"] for z in row["translations"].values()),
    }


def evaluate():
    torch = f.configure_runtime()
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    inputs, groups, split, rows, config, orig = auth()
    freeze = read(OUT / "freeze.json")
    path = OUT / (ID + ".pt")
    protocol = read(OUT / "training_protocol.json")
    require(
        inputs == protocol["inputs"] and sha(OUT / "training_source.txt") == protocol["script"],
        "training inputs drift",
    )
    require(
        freeze["sha256"] == sha(path)
        and freeze["protocol"] == sha(OUT / "training_protocol.json")
        and freeze["norm"] == sha(OUT / "normalization.json")
        and sha(OUT / "geometry.json") == protocol["geometry"],
        "freeze drift",
    )
    require(passes(freeze["DEV"], freeze["B0"]) == freeze["DEV_PASS"], "decision drift")
    device = protocol["device"]
    norm = read(OUT / "normalization.json")
    arch = protocol["architecture"]

    def load(path):
        model = f.make_model(arch, read(f.R0 / "m3_architecture_contract.json")[arch])
        model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["state_dict"])
        return model.eval().requires_grad_(False).to(device)

    model = load(path)
    old = load(prior.v.confirm.CHECKPOINT)
    specs = {}
    for role in ["DEV", "CONFIRM"]:
        if role != "DEV" and not freeze["DEV_PASS"]:
            break
        for g, s in zip(groups, split["groups"], strict=True):
            specs[role + "_" + g["short"]] = (
                g,
                s["boxes_rc"]["DEV" if role == "DEV" else "M3_CONFIRM"],
            )
    if freeze["DEV_PASS"]:
        pm = read(prior.PEC / "result_manifest.json")
        for k in ["AP", "RS"]:
            g = read(prior.PEC / k / "inputs.json")["group"]
            for source in [*g["rasters"], prior.PEC / k / "residual_0.npy"]:
                src = Path(source)
                expected = pm["artifacts"][src.relative_to(prior.PEC).as_posix()]
                require(sha(src) == expected, "PEC drift")
                inputs[src.as_posix()] = expected
            specs[k] = (g, [0, 0, 640, 640])
    summary = {}
    for key, (group, box) in specs.items():
        report = OUT / "evaluation" / (key + ".json")
        row = (
            read(report)
            if report.exists()
            else assess_domain(key, group, box, model, old, norm, device, freeze)
        )
        summary[key] = summarize_domain(row)
    save("metrics.json", summary)
    status = "REJECT_DEV"
    if freeze["DEV_PASS"]:
        ok = all(
            row["translation_pass"]
            and all(row["gates"].values())
            and row["products"][ID]["raw"]["MAE"] < row["products"]["B0"]["raw"]["MAE"]
            and row["products"][ID]["raw"]["RMSE"] <= row["products"]["B0"]["raw"]["RMSE"]
            for row in summary.values()
        )
        status = "FAVORABLE_CONSUMED_REGRESSION" if ok else "REGRESSION_LIMITATIONS"
    decision = {
        "M3_TI33_TRAINING_STATUS": status,
        "BASELINE_HEAD": HEAD,
        "SENSITIVITY_SHA256": PREV,
        "candidate": ID,
        "selected": freeze,
        "TRAINING_STEPS": freeze["total_steps"],
        "PRODUCTION_CHANGE": False,
        "independent_confirmation": False,
        "PEC_vertical": "unknown, conditional metres only",
        "domains": list(summary),
        "invariance_pass": all(s["translation_pass"] for s in summary.values()),
        "NEXT_STAGE": "S02_I16A_M3_TI33_DEV_DIAGNOSIS"
        if not freeze["DEV_PASS"]
        else "S02_I16A_M3_TI33_REGRESSION_REVIEW",
    }
    inputs[Path(__file__).as_posix()] = sha(__file__)
    files = {p.relative_to(OUT).as_posix(): sha(p) for p in OUT.rglob("*") if p.is_file()}
    save("result_manifest.json", {"decision": decision, "inputs": inputs, "artifacts": files})
    save("decision.json", {**decision, KEY: sha(OUT / "result_manifest.json")})
    print(status, sha(OUT / "result_manifest.json"))


def verify():
    baseline()
    m = read(OUT / "result_manifest.json")
    d = read(OUT / "decision.json")
    require(d.pop(KEY) == sha(OUT / "result_manifest.json") and d == m["decision"], "seal drift")
    require(
        d["BASELINE_HEAD"] == HEAD
        and d["SENSITIVITY_SHA256"] == PREV
        and d["candidate"] == ID
        and not d["PRODUCTION_CHANGE"],
        "anchor drift",
    )
    for path, h in m["inputs"].items():
        require(sha(path) == h, path)
    for name, h in m["artifacts"].items():
        require(sha(OUT / name) == h, name)
    require(sha(OUT / (ID + ".pt")) == d["selected"]["sha256"], "checkpoint mismatch")
    print("PASS", sha(OUT / "result_manifest.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    cli = parser.add_mutually_exclusive_group(required=True)
    cli.add_argument("--train", action="store_true")
    cli.add_argument("--evaluate", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
    elif args.train:
        train()
    else:
        evaluate()
