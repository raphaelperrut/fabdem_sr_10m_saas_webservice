"""Single fresh TI33 L1 run. Only gated DEV checkpoints can enter regression."""

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import review_sr_m3_ti33 as r  # noqa: E402

t, f, read, sha, require = r.t, r.f, r.read, r.sha, r.require
HEAD = "44f1d36e853e3d7ab030308a9d62b4a3bc396f95"
PREV = "2f7c5cdd7ef54acb845c99656fef8af71e787be924f1f2b0cb717a918818227f"
OUT = t.OUT.with_name("S02-I16A-M3-TI33-L1-TRAINING")
ID = "M3_C2_TI33_L1"
TEST = t.ROOT / "tests/unit/test_sr_m3_ti33_l1.py"


def save(name, value):
    with (OUT / name).open("xb") as stream:
        stream.write(f.encode(value))


def authenticate():
    require(
        f.git("rev-parse", "HEAD") == HEAD and f.git("branch", "--show-current") == f.BRANCH,
        "baseline",
    )
    p = r.OUT
    require(sha(p / "result_manifest.json") == PREV, "review seal")
    m = read(p / "result_manifest.json")
    require(
        read(p / "decision.json") == {**m["decision"], "RESULT_SHA256": PREV}, "review decision"
    )
    inputs = {**m["inputs"], **{(p / k).as_posix(): v for k, v in m["artifacts"].items()}}
    for path, h in inputs.items():
        require(sha(path) == h, path)
    require(sha(t.OUT / (t.ID + ".pt")) == r.CHECK, "TI33")
    for path in [
        p / "result_manifest.json",
        p / "decision.json",
        Path(r.__file__),
        TEST,
        t.prior.v.design.OUT / "m3_intervention_contract.json",
    ]:
        inputs[path.as_posix()] = sha(path)
    return inputs


def components(out, b, y, v, norm):
    import design_sr_m3_retraining as design

    residual = f.loss_value(out, b, y, v, norm, design.L0)
    aux = design.synthetic_auxiliary_terms(out * norm["TARGET_SCALE"], b, y, v, norm["scales"])
    coeff = design.loss_contract()[design.L1]["coefficients"]
    value = residual + sum(coeff[k] * a for k, a in aux.items())
    return value, {"L_residual": residual, **aux}


def flags(g):
    return {
        **{
            k: bool(g[k]) and all(m["PASS"] for m in g[k].values())
            for k in ("structural", "hydrological", "periodicity")
        },
        "seams": bool(g["seams"]) and all(m["status"] == "PASS" for m in g["seams"]),
        "identity": g["identity"]["PASS"],
        "phase": g["phase"]["PASS"],
    }


def eligible(score, b0, checks):
    return t.passes(score, b0) and all(all(checks[k].values()) for k in ("g01", "g02"))


def runtime(policy):
    torch = f.configure_runtime()
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    require(str(torch.__version__) == policy["torch"] and torch.cuda.is_available(), "runtime")
    return torch


def network(policy):
    arch = policy["architecture"]
    return f.make_model(arch, read(f.R0 / "m3_architecture_contract.json")[arch])


def train():
    inputs = authenticate()
    policy = read(t.OUT / "training_protocol.json")
    torch = runtime(policy)
    import numpy as np

    import design_sr_m3_retraining as design

    groups = read(f.OUT / "m3_input_authentication.json")["groups"]
    rows = [
        p for p in read(f.OUT / "m3_two_group_membership.json")["patches"] if p["split"] == "TRAIN"
    ]
    plan = read(t.OUT / "geometry.json")
    split = plan["split"]
    require(f.encode(t.geometry(split, rows)) == f.encode(plan), "geometry")
    opt = policy["optimizer"]
    device = policy["device"]
    require(opt["schedule"] == "constant" and opt["name"] == "Adam", "Adam")
    data, norm = t.prepare(groups, split, rows)
    require(norm == read(t.OUT / "normalization.json"), "normalization")
    f.seed_all(torch)
    model = network(policy)
    initial = f.state_digest(model)
    require(initial == read(t.OUT / "pretrain_checks.json")["initial"], "fresh initialization")
    model = model.to(device)
    errors = t.precheck(data, norm, model.eval(), torch, device)
    batch = t.batches(data, norm, rows, plan, torch, device)
    a, d = (slice(*bounds) for bounds in design.phase_core_slices())
    for _, b, y, v in batch:
        require(all(torch.equal(z[0, a, a], z[1, d, d]) for z in (b, y, v)), "phase overlap")
    dev = {k: value for (k, s), value in data.items() if s == "DEV"}
    b0 = t.metrics(dev, None)
    optimizer = torch.optim.Adam(
        model.parameters(), **{k: v for k, v in opt.items() if k not in ("name", "schedule")}
    )
    OUT.mkdir()
    (OUT / "epochs").mkdir()
    (OUT / "training_source.txt").write_bytes(Path(__file__).read_bytes())
    save(
        "protocol.json",
        {
            "candidate": ID,
            "HEAD": HEAD,
            "inputs": inputs,
            "review": PREV,
            "source": sha(OUT / "training_source.txt"),
            "initial": initial,
            "prechecks": errors,
            "inherited_policy_except_loss": sha(t.OUT / "training_protocol.json"),
            "loss": design.loss_contract()[design.L1],
            "normalization": sha(t.OUT / "normalization.json"),
            "selection": "DEV only. pooled MAE < B0 and RMSE <= B0. Each group <=105% both. "
            "Require structural, hydro, LOW, seams, periodicity and phase per group. "
            "Rank eligible by pooled MAE then RMSE. Patience on raw pooled pair as TI33.",
            "B0": b0,
            "regression": "Only frozen eligible winner. PEC metres conditional. Consumed.",
        },
    )
    best = (float("inf"),) * 2
    accepted = best
    selected = None
    steps = stale = 0
    for epoch in range(1, policy["max_epochs"] + 1):
        model.train()
        order = (
            np.random.Generator(np.random.PCG64(policy["seed"] + epoch))
            .permutation(len(rows))
            .tolist()
        )
        losses = []
        for index in order:
            x, b, y, v = batch[index]
            optimizer.zero_grad(set_to_none=True)
            out = model(x)[:, 0, 26:-26, 26:-26]
            value, terms = components(out, b, y, v, norm)
            if not steps:
                require(
                    torch.equal(value, f.loss_value(out.detach(), b, y, v, norm, design.L1)),
                    "L1 drift",
                )
            require(bool(torch.isfinite(value)), "loss")
            value.backward()
            require(all(bool(torch.isfinite(p.grad).all()) for p in model.parameters()), "gradient")
            optimizer.step()
            steps += 1
            losses.append({k: float(z.detach()) for k, z in dict(terms, total=value).items()})
        model.eval()
        predictions, gates = {}, {}
        for group in groups:
            k = group["short"]
            box, x, y, v = dev[k]
            z = t.features(x, norm)
            p = t.predict(model, z, box, norm, device)
            q = t.predict(model, z, box, norm, device, 64)
            predictions[k] = p
            gates[k] = t.compare(group, box, x[0], y, v, p, q)["gates"]
            # Actual repeatability is measured separately on the frozen weights.
            gates[k].pop("technical")
            gates[k].pop("all_applicable_PASS")
        score = t.metrics(dev, predictions)
        key = score["pooled"]["MAE"], score["pooled"]["RMSE"]
        checks = {k: flags(g) for k, g in gates.items()}
        ok = eligible(score, b0, checks)
        meta = {
            "candidate": ID,
            "epoch": epoch,
            "steps": steps,
            "DEV": score,
            "eligible": ok,
            "checks": checks,
            "protocol": sha(OUT / "protocol.json"),
        }
        save(f"epochs/{epoch:02}.json", dict(meta, order=order, loss=losses, gates=gates))
        if key < best or (ok and key < accepted):
            path = OUT / f"epoch_{epoch:02}.pt"
            torch.save(dict(meta, state_dict=model.state_dict()), path)
            record = dict(meta, path=path.name, sha256=sha(path))
        if key < best:
            best, diagnostic, stale = key, record, 0
        else:
            stale += 1
        if ok and key < accepted:
            accepted, selected = key, record
        print(epoch, steps, key, checks, flush=True)
        if stale >= policy["patience"]:
            break
    save(
        "freeze.json",
        {
            "selected": selected,
            "diagnostic": diagnostic,
            "total_steps": steps,
            "epochs": epoch,
            "protocol": sha(OUT / "protocol.json"),
            "epoch_hashes": {p.name: sha(p) for p in (OUT / "epochs").iterdir()},
        },
    )


def transitions(before, after):
    return {
        "new": int((~before & after).sum()),
        "persistent": int((before & after).sum()),
        "removed": int((before & ~after).sum()),
    }


def assess(key, group, box, model, norm, device, record):
    import hashlib

    import numpy as np

    x, y, v = r.domain(key, group, box)
    old = read(t.OUT / "evaluation" / (key + ".json"))
    require(v.all() and hashlib.sha256(v.tobytes()).hexdigest() == old["mask_sha256"], "support")
    with np.load(r.OUT / (key + ".npz"), allow_pickle=False) as cache:
        original = cache["current"]
    base = x[0]
    require(f.pixel_metrics(base + original, y, v) == old[t.ID]["raw"], "L0 replay")
    z = t.features(x, norm)
    p = t.predict(model, z, box, norm, device)
    q = t.predict(model, z, box, norm, device, 64)
    for a, phase in [(p, 0), (q, 64)]:
        require(
            np.isfinite(a).all()
            and np.array_equal(a, t.predict(model, z, box, norm, device, phase)),
            "finite repeat",
        )
    l1 = t.compare(group, box, base, y, v, p, q)
    if key.startswith("DEV"):
        k = group["short"]
        require(
            l1["raw"] == record["DEV"][k] and flags(l1["gates"]) == record["checks"][k],
            "DEV replay",
        )
    shifts = {}
    for c in t.SHIFTS:
        changed = t.features(x, norm, c)
        diff = float(np.abs(changed - z).max())
        delta = (
            0.0
            if diff == 0
            else float(np.abs(t.predict(model, changed, box, norm, device) - p).max())
        )
        shifts[str(c)] = {"max_input": diff, "max_residual": delta}
    dt = r.neighbors(y)
    robust = (np.abs(dt) > 0.02).all(axis=0) & (dt < 0).any(axis=0)
    pits = {
        k: robust & (r.neighbors(a) > 0).all(axis=0)
        for k, a in {"B0": base, "L0": base + original, "L1": base + p}.items()
    }
    for k, row in [("L0", old[t.ID]), ("L1", l1)]:
        hydro = row["gates"]["hydrological"]["all"]
        for name, field in [("B0", "B0"), (k, "candidate")]:
            require(int(pits[name].sum()) == hydro[field]["new_robust_pit"], "pit count")
    return {
        "mask": old["mask_sha256"],
        "pixels": int(v.sum()),
        "B0": old["B0"],
        "L0": old[t.ID],
        "L1": l1,
        "L0_translations": old["translations"],
        "L0_invariant": old["translation_pass"],
        "L1_translations": shifts,
        "L1_invariant": all(
            a["max_input"] <= t.TOL["normalized"] and a["max_residual"] <= t.TOL["prediction_m"]
            for a in shifts.values()
        ),
        "depressions": {
            a + "_to_" + b: transitions(pits[a], pits[b])
            for a, b in [("B0", "L0"), ("B0", "L1"), ("L0", "L1")]
        },
    }


def audit():
    inputs = authenticate()
    protocol = read(OUT / "protocol.json")
    freeze = read(OUT / "freeze.json")
    require(
        protocol["inputs"] == inputs
        and protocol["source"] == sha(OUT / "training_source.txt")
        and freeze["protocol"] == sha(OUT / "protocol.json"),
        "protocol drift",
    )
    require(
        set(freeze["epoch_hashes"]) == {f"{i:02}.json" for i in range(1, freeze["epochs"] + 1)},
        "epoch coverage",
    )
    for p, h in freeze["epoch_hashes"].items():
        require(sha(OUT / "epochs" / p) == h, p)
    epochs = [read(OUT / "epochs" / name) for name in sorted(freeze["epoch_hashes"])]
    require(epochs[-1]["steps"] == freeze["total_steps"], "step count")
    for k in ["selected", "diagnostic"]:
        rec = freeze[k]
        pool = [a for a in epochs if k == "diagnostic" or a["eligible"]]
        require(bool(pool) == bool(rec), "selection availability")
        if rec:
            best = min(pool, key=lambda a: (a["DEV"]["pooled"]["MAE"], a["DEV"]["pooled"]["RMSE"]))
            require(
                all(rec[name] == best[name] for name in rec if name not in ("path", "sha256")),
                "ranked checkpoint",
            )
            require(
                sha(OUT / rec["path"]) == rec["sha256"]
                and rec["protocol"] == freeze["protocol"]
                and (k == "diagnostic" or rec["eligible"]),
                k,
            )
    return freeze


def domains(selected):
    if selected:
        return r.specs()
    groups = read(f.OUT / "m3_input_authentication.json")["groups"]
    split = read(t.OUT / "geometry.json")["split"]["groups"]
    return {
        "DEV_" + g["short"]: (g, s["boxes_rc"]["DEV"]) for g, s in zip(groups, split, strict=True)
    }


def finish():
    freeze = audit()
    selected = freeze["selected"]
    record = selected or freeze["diagnostic"]
    policy = read(t.OUT / "training_protocol.json")
    norm = read(t.OUT / "normalization.json")
    torch = runtime(policy)
    model = network(policy)
    state = torch.load(OUT / record["path"], map_location="cpu", weights_only=True)
    model.load_state_dict(state.pop("state_dict"))
    require(state == {k: v for k, v in record.items() if k not in ("path", "sha256")}, "metadata")
    device = policy["device"]
    model.eval().requires_grad_(False).to(device)
    summary = {}
    history = []
    b0 = read(OUT / "protocol.json")["B0"]
    for name in sorted(freeze["epoch_hashes"]):
        row = read(OUT / "epochs" / name)
        score = row["DEV"]
        checks = {k: flags(g) for k, g in row["gates"].items()}
        require(
            row["checks"] == checks and row["eligible"] == eligible(score, b0, checks),
            "gate replay",
        )
        history.append(
            {
                "epoch": row["epoch"],
                "metrics": score,
                "accuracy": t.passes(score, b0),
                "gates": checks,
                "eligible": row["eligible"],
                "mean_loss": {
                    k: sum(a[k] for a in row["loss"]) / len(row["loss"]) for k in row["loss"][0]
                },
            }
        )
    save("dev_history.json", {"B0": b0, "epochs": history})
    for key, (group, box) in domains(selected).items():
        result = assess(key, group, box, model, norm, device, record)
        save(key + ".json", result)
        summary[key] = {
            "metrics": {k: result[k]["raw"] for k in ("B0", "L0", "L1")},
            "gates": flags(result["L1"]["gates"]),
            "vertical": result["L1_invariant"],
            "depressions": result["depressions"],
        }
        print(key, summary[key], flush=True)
    status = "REJECT_DEV"
    if selected:
        passed = all(all(row["gates"].values()) and row["vertical"] for row in summary.values())
        status = (
            "DEV_SELECTED_REGRESSION_GATES_PASS"
            if passed
            else "DEV_SELECTED_REGRESSION_GATES_FAILED"
        )
    decision = {
        "M3_TI33_L1_STATUS": status,
        "BASELINE_HEAD": HEAD,
        "REVIEW_SHA256": PREV,
        "TI33_L0_SHA256": r.CHECK,
        "CANDIDATE": ID,
        "SELECTED_CHECKPOINT": selected,
        "DIAGNOSTIC": freeze["diagnostic"],
        "TRAINING_STEPS": freeze["total_steps"],
        "REGRESSION": "Consumed only, PEC vertical metres conditional" if selected else "NOT_RUN",
        "SUMMARY": summary,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "STOP",
    }
    files = {p.relative_to(OUT).as_posix(): sha(p) for p in OUT.rglob("*") if p.is_file()}
    save(
        "result_manifest.json",
        {"script": sha(Path(__file__)), "artifacts": files, "decision": decision},
    )
    save("decision.json", dict(decision, RESULT_SHA256=sha(OUT / "result_manifest.json")))


def verify():
    audit()
    manifest = read(OUT / "result_manifest.json")
    digest = sha(OUT / "result_manifest.json")
    require(
        read(OUT / "decision.json") == dict(manifest["decision"], RESULT_SHA256=digest), "decision"
    )
    require(sha(Path(__file__)) == manifest["script"], "source")
    for name, h in manifest["artifacts"].items():
        require(sha(OUT / name) == h, name)
    print("VERIFIED", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for action in (train, finish, verify):
        modes.add_argument(
            "--" + action.__name__, dest="action", action="store_const", const=action
        )
    parser.parse_args().action()
