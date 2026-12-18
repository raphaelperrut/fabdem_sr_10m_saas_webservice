"""Diagnostic vertical translations on existing canonical C2 supports."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import validate_sr_m3_shrinkage as v  # noqa: E402

HEAD = "74741cf11660cf5471f00aa12f5149150983ff5a"
PEC_SHA = "53efc5f5dc815db60787ac7ec3d59672e1d099ee8a47359f72dbc7321e3b58cf"
CHECKPOINT = "ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67"
HIST = "79548e4cfc89f3aa0a710860e27c76202c8648d7c9a4cdfc9b087233443cf67d"
ROOT = Path("D:/teste_fathom_SR")
PEC = ROOT / "S02-I16A-M3-PEC-EXTERNAL-EVALUATION"
OUT = ROOT / "S02-I16A-M3-ABSOLUTE-ELEVATION-SENSITIVITY"
OFFSETS = (0, -800, -400, -100, 100, 400, 800)
KEY = "M3_ABSOLUTE_ELEVATION_SENSITIVITY_RESULT_SHA256"
read, require = v.read, v.require
f = v.frozen


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(name, data):
    with (OUT / name).open("xb") as stream:
        stream.write(v.encode(data))


def baseline():
    require(
        f.git("rev-parse", "HEAD") == HEAD and f.git("branch", "--show-current") == f.BRANCH,
        "HEAD/branch mismatch",
    )


def authenticate():
    baseline()
    inputs = {}

    def bind(path, expected):
        path = Path(path)
        require(
            "t10" not in path.name.lower() and "referencias" not in path.parts, "target forbidden"
        )
        require(sha(path) == expected, str(path))
        inputs[path.as_posix()] = expected
        return path

    pm = read(bind(PEC / "result_manifest.json", PEC_SHA))
    prior = read(PEC / "decision.json")
    require(
        prior == dict(pm["decision"], M3_PEC_EXTERNAL_EVALUATION_RESULT_SHA256=PEC_SHA)
        and prior["M3_PEC_EXTERNAL_EVALUATION_STATUS"] == "REJECT"
        and prior["ALPHA"] == 0.25
        and prior["CANDIDATE"] == "M3_C2_S025"
        and prior["CHECKPOINT_SHA256"] == CHECKPOINT,
        "PEC drift",
    )
    inputs[(PEC / "decision.json").as_posix()] = sha(PEC / "decision.json")
    hm = read(bind(v.confirm.OUT / "result_manifest.json", HIST))

    def historical(name):
        return bind(v.confirm.OUT / name, hm["artifacts"][name]["sha256"])

    def pec(name):
        return bind(PEC / name, pm["artifacts"][name])

    auth = read(historical("m3_confirm_authentication.json"))
    bind(v.confirm.CHECKPOINT, CHECKPOINT)
    for path in [
        v.confirm.TRAIN / "m3_train_normalization.json",
        v.confirm.OUT / "m3_confirm_authentication.json",
        v.frozen.R0 / "m3_architecture_contract.json",
        v.design.OUT / "m3_intervention_contract.json",
        *[
            v.ROOT / s
            for s in [
                "scripts/train_sr_m3_two_group_real.py",
                "scripts/validate_sr_m3_shrinkage.py",
                "scripts/evaluate_sr_m3_one_shot_confirm.py",
                "tests/unit/test_sr_m3_retraining_design.py",
            ]
        ],
    ]:
        bind(path, pm["inputs"][path.as_posix()])
    require(
        auth["normalization"] == read(v.confirm.TRAIN / "m3_train_normalization.json")
        and auth["checkpoint_receipt"]["sha256"] == CHECKPOINT
        and v.ALPHA == 0.25,
        "model contract drift",
    )
    groups = {}
    for group in auth["groups"]:
        k = group["short"]
        historical(f"predictions/{k}_confirm.npz")
        groups[k] = group
        for path in group["rasters"][1:]:
            bind(path, hm["inputs"][path]["sha256"])
    for k in ["AP", "RS"]:
        group = read(pec(f"{k}/inputs.json"))["group"]
        groups[k] = group
        for path in group["rasters"][1:]:
            pec(Path(path).relative_to(PEC).as_posix())
        for name in ["P_C2", "P_S025", "SR_S025"]:
            pec(f"{k}/diagnostic_rasters/{name}.tif")
        pec(f"{k}/validation_metrics.json")
    inputs[Path(__file__).as_posix()] = sha(__file__)
    return inputs, auth, groups


def geometry(k, i):
    domain = v.confirm.BOXES.get(k, [0, 0, 640, 640])
    r, c = {"g01": (512, i), "g02": (i, 512)}.get(k, (i, i))
    return [r, c, r + 128, c + 128], f.intersection(domain, [r - 16, c - 16, r + 144, c + 144])


def translated(x, offset):
    y = x.copy()
    y[0, y[6] == 1] += offset
    return y


def stats(a):
    import numpy as np

    a = np.asarray(a, dtype="float64")
    good = a[np.isfinite(a)]
    require(good.size > 0, "empty finite support")
    return {
        "mean": float(good.mean()),
        "std": float(good.std()),
        "p05": float(np.percentile(good, 5)),
        "p95": float(np.percentile(good, 95)),
        "min": float(good.min()),
        "max": float(good.max()),
        "nonfinite": int(a.size - good.size),
    }


def response(p, p0, offset):
    import numpy as np

    delta = p - p0
    return {
        "residual": stats(p),
        "change": stats(delta),
        "MAE": float(np.abs(delta).mean()),
        "RMSE": float(np.sqrt(np.mean(delta**2))),
        "sensitivity_m_per_m": stats(delta / offset) if offset else None,
        "spatial_std_after_removing_mean_change": float(delta.std()),
    }


def window(path, rc, grid):
    import numpy as np
    import rasterio

    a, b, d, e = rc
    with rasterio.open(path) as ds:
        require(
            ds.shape == (640, 640)
            and ds.crs.to_string() == grid["crs"]
            and tuple(ds.transform)[:6] == tuple(grid["affine"]),
            "grid mismatch",
        )
        return ds.read(1, window=((a, d), (b, e)), masked=True).astype("float64").filled(np.nan)


def experiment(k, i, group, norm, torch, model, device):
    import numpy as np

    core, support = geometry(k, i)
    r, c = core[:2]
    a, b, d, e = support
    grid = group["grid"]
    paths = group["rasters"][1:]
    for token, path in zip(["b10", "b04", "b03", "b02", "b08", "ndvi"], paths, strict=True):
        require(token in Path(path).stem.lower(), "channel order")
    arrays = [window(path, support, grid) for path in paths]
    valid = np.isfinite(arrays[0])
    x = np.stack([*arrays, valid.astype(float)])
    require(
        np.allclose(x[5], (x[4] - x[1]) / (x[4] + x[1] + 1e-6), equal_nan=True, atol=1e-6),
        "NDVI mismatch",
    )
    if k in v.confirm.BOXES:
        u, w = v.confirm.BOXES[k][:2]
        with np.load(v.confirm.OUT / f"predictions/{k}_confirm.npz", allow_pickle=False) as cache:
            ref = cache["P"][r - u : r - u + 128, c - w : c - w + 128]
    else:
        ref = window(PEC / k / "diagnostic_rasters/P_C2.tif", core, grid)
        base = x[0, r - a : r - a + 128, c - b : c - b + 128]
        for label, arr in [("P_S025", ref * 0.25), ("SR_S025", v.compose(base, ref))]:
            require(
                np.array_equal(
                    arr,
                    window(PEC / k / f"diagnostic_rasters/{label}.tif", core, grid),
                    equal_nan=True,
                ),
                "alpha replay",
            )
    mean = float(x[0, valid].mean())
    trials = {}
    original = f.normalize(x, norm)
    for label, offset in [(str(n), n) for n in OFFSETS] + [
        ("TRAIN_MEAN", norm["INPUT_MEAN"][0] - mean)
    ]:
        y = translated(x, offset)
        normalized = f.normalize(y, norm)
        expected = ((y[0, valid] - norm["INPUT_MEAN"][0]) / norm["INPUT_STD"][0]).astype("float32")
        require(
            np.array_equal(normalized[0, valid], expected)
            and np.array_equal(normalized[1:], original[1:]),
            "normalization or channel drift",
        )
        tile = np.zeros((7, 160, 160), np.float32)
        tile[:, a - r + 16 : d - r + 16, b - c + 16 : e - c + 16] = normalized
        with torch.no_grad():
            raw = model(torch.from_numpy(tile[None]).to(device))[0, 0].cpu().numpy()
        p = (raw[16:144, 16:144] * norm["TARGET_SCALE"]).astype("float64")
        if label == "0":
            require(np.array_equal(p, ref), "zero shift differs from canonical cache")
        trials[label] = {
            "offset_m": offset,
            "normalized_DEM": stats(expected),
            "C2": response(p, ref, offset),
            "S025": response(0.25 * p, 0.25 * ref, offset),
        }
    return {
        "core": core,
        "support": support,
        "valid": int(valid.sum()),
        "mean_m": mean,
        "zero_exact": True,
        "trials": trials,
    }


def run():
    inputs, auth, groups = authenticate()
    OUT.mkdir(exist_ok=False)
    plan = [(k, i) for i in (256, 128, 384) for k in ("AP", "RS", "g01", "g02")]
    norm = auth["normalization"]
    save(
        "protocol.json",
        {
            "head": HEAD,
            "inputs": inputs,
            "normalization": norm,
            "offsets": OFFSETS,
            "extra": "TRAIN mean minus valid support mean",
            "plan": [(k, i, *geometry(k, i)) for k, i in plan],
            "phase": 0,
            "halo": 16,
            "core": 128,
            "role": "diagnosis only",
            "sensitivity": "signed pixelwise residual change / offset, undefined at zero",
            "PEC_target_reads": 0,
        },
    )
    torch, model, device = v.confirm.load_model(auth)
    records = {}
    for k, i in plan:
        name = f"{k}_{i}"
        row = experiment(k, i, groups[k], norm, torch, model, device)
        save(name + ".json", row)
        records[name] = row
        print(
            name,
            [(key, round(t["S025"]["residual"]["mean"], 3)) for key, t in row["trials"].items()],
            flush=True,
        )
    save("metrics.json", records)
    summarize(records, inputs)


def summarize(records, inputs):
    import numpy as np

    summary = {}
    for region in ("AP", "RS", "g01", "g02"):
        rows = [r["trials"] for name, r in records.items() if name.startswith(region + "_")]
        require(len(rows) == 3, "missing support")
        summary[region] = {}
        for key in rows[0]:
            values = [row[key]["S025"] for row in rows]
            summary[region][key] = {
                "mean": float(np.mean([a["residual"]["mean"] for a in values])),
                "rmse_vs_original": float(np.sqrt(np.mean([a["RMSE"] ** 2 for a in values]))),
                "mae_vs_original": float(np.mean([a["MAE"] for a in values])),
                "spatial_std_change_rms": float(
                    np.sqrt(np.mean([a["change"]["std"] ** 2 for a in values]))
                ),
            }
    nonfinite = sum(
        t["C2"]["residual"]["nonfinite"] for r in records.values() for t in r["trials"].values()
    )
    # Diagnostic evidence: each external core must lose over half its absolute
    # mean correction at TRAIN mean and translating down must move all G cores.
    supported = all(
        abs(r["trials"]["TRAIN_MEAN"]["C2"]["residual"]["mean"])
        < 0.5 * abs(r["trials"]["0"]["C2"]["residual"]["mean"])
        for name, r in records.items()
        if name.startswith(("AP", "RS"))
    ) and all(
        r["trials"]["-800"]["C2"]["MAE"] > 0 for name, r in records.items() if name.startswith("g")
    )
    decision = {
        "BASELINE_HEAD": HEAD,
        "PEC_RESULT_SHA256": PEC_SHA,
        "CHECKPOINT_SHA256": CHECKPOINT,
        "NORMALIZATION_AUDIT_STATUS": "PASS_EXACT_CACHE_REPLAY",
        "ABSOLUTE_ELEVATION_SENSITIVITY_STATUS": "SUPPORTED" if supported else "REVIEW",
        "PRIMARY_FAILURE_MECHANISM": "ABSOLUTE_B10_DEPENDENCE_OUTSIDE_TRAIN_RANGE"
        if supported
        else "UNRESOLVED",
        "RECOMMENDED_INTERVENTION": "B10_MINUS_FIXED_33X33_VALID_MEAN_WITH_SHARED_SOURCE_HALO"
        if supported
        else None,
        "NEXT_STAGE": "S02_I16A_M3_TRANSLATION_INVARIANT_DEM_DESIGN"
        if supported
        else "STOP_REVIEW",
        "S025_equal_core_summary": summary,
        "TRAINING_STEPS": 0,
        "OPTIMIZER_STEPS": 0,
        "PRODUCTION_CHANGE": False,
        "MODEL_FORWARDS": sum(len(r["trials"]) for r in records.values()),
        "NONFINITE_COUNT": nonfinite,
        "PEC_TARGET_READS": 0,
        "PEC_CONSUMED": True,
        "HISTORICAL_CONFIRM_CONSUMED": True,
        "CANDIDATE_SELECTION": False,
        "ALPHA": 0.25,
    }
    for path, h in inputs.items():
        require(sha(path) == h, path)
    files = {p.name: sha(p) for p in OUT.glob("*.json")}
    save("result_manifest.json", {"inputs": inputs, "decision": decision, "artifacts": files})
    save("decision.json", {**decision, KEY: sha(OUT / "result_manifest.json")})


def verify():
    baseline()
    manifest = read(OUT / "result_manifest.json")
    decision = read(OUT / "decision.json")
    require(
        decision.pop(KEY) == sha(OUT / "result_manifest.json") and decision == manifest["decision"],
        "seal mismatch",
    )
    require(
        decision["BASELINE_HEAD"] == HEAD
        and decision["PEC_RESULT_SHA256"] == PEC_SHA
        and decision["CHECKPOINT_SHA256"] == CHECKPOINT,
        "anchor mismatch",
    )
    for path, h in manifest["inputs"].items():
        require(sha(path) == h, path)
    for name, h in manifest["artifacts"].items():
        require(sha(OUT / name) == h, name)
    print("PASS", sha(OUT / "result_manifest.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    if parser.parse_args().verify:
        verify()
    else:
        run()
