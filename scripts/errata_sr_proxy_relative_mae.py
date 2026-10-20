"""I10 analytical erratum: sealed block MAEs only; no model or raster imports.

The executed training implementation and run01 evidence remain historical and
unchanged. This supplemental interpretation separates the zero-baseline guard
from the numeric convention used by the median. No epsilon is used.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/diagnostics/S02-I10-first-proxy-training"
SELECTED_SHA = "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e"


def relative_improvement(baseline, candidate):
    """Zero baseline contributes zero to the median, independently of its guard."""
    if baseline == 0:
        return 0.0
    return (baseline - candidate) / baseline


def baseline_zero_satisfied(baseline, candidate):
    return baseline != 0 or candidate == 0


def correct_relative_gate(blocks, sealed_accuracy):
    if len(blocks) != 20 or len({b["block_id"] for b in blocks}) != 20:
        raise ValueError("Exactly 20 unique sealed macroblocks are required")
    rows = []
    for block in blocks:
        b0, m1 = block["B0"]["MAE"], block["M1"]["MAE"]
        if not all(math.isfinite(v) and v >= 0 for v in (b0, m1)):
            raise ValueError("Sealed MAEs must be finite and nonnegative")
        rows.append(
            {
                "block_id": block["block_id"],
                "MAE_B0": b0,
                "MAE_M1": m1,
                "relative_MAE_improvement": relative_improvement(b0, m1),
                "baseline_zero": baseline_zero_satisfied(b0, m1),
            }
        )
    corrected = copy.deepcopy(sealed_accuracy)
    corrected["median_relative_MAE_improvement"] = median(
        row["relative_MAE_improvement"] for row in rows
    )
    corrected["checks"]["median_5percent"] = corrected["median_relative_MAE_improvement"] >= 0.05
    corrected["checks"]["baseline_zero"] = all(row["baseline_zero"] for row in rows)
    corrected["status"] = "PASS" if all(corrected["checks"].values()) else "FAIL"
    return corrected, rows


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def identity(path):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"path": str(path.resolve()), "bytes": path.stat().st_size, "sha256": digest}


def write(path, payload):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def record_errata(validation):
    out = BASE / "errata01-relative-mae"
    report = ROOT / "docs/V1_1_S02_FIRST_PROXY_TRAINING_ERRATA_01.md"
    if out.exists() or report.exists():
        raise FileExistsError("Analytical erratum already exists; never overwrite evidence")
    pointer_path = BASE / "active_run.json"
    pointer = read(pointer_path)
    run = Path(pointer["active_root"])
    if run != BASE / "run01" or pointer["status"] != "COMPLETED":
        raise ValueError("Expected completed, sealed run01")
    manifest_path = Path(pointer["manifest_after"]["path"])
    manifest = read(manifest_path)
    protected = {
        rec["path"]: rec
        for rec in manifest["files"]
        + manifest["deliverables"]
        + [pointer["manifest_after"], identity(pointer_path)]
    }
    before = []
    for rec in protected.values():
        current = identity(Path(rec["path"]))
        if current != rec:
            raise ValueError("Sealed evidence identity mismatch: " + rec["path"])
        before.append(current)
    if pointer["selected_checkpoint"]["sha256"] != SELECTED_SHA:
        raise ValueError("Unexpected selected checkpoint")
    out.mkdir(exist_ok=False)
    write(out / "manifest_before.json", {"protected_files": before})
    blocks_path = run / "proxy_eval_metrics_by_block.json"
    gates_path, decision_path = run / "proxy_acceptance_gates.json", run / "decision.json"
    original_gates, original_decision = read(gates_path), read(decision_path)
    corrected_accuracy, rows = correct_relative_gate(
        read(blocks_path)["blocks"], original_gates["accuracy"]
    )
    corrected_gates = copy.deepcopy(original_gates)
    corrected_gates["accuracy"] = corrected_accuracy
    corrected_decision = copy.deepcopy(original_decision)
    corrected_decision["MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT"] = corrected_accuracy[
        "median_relative_MAE_improvement"
    ]
    if (
        corrected_accuracy["status"] != "FAIL"
        or corrected_decision["MODEL_RESULT"] != "REJECT_PROXY"
    ):
        raise ValueError("Erratum must preserve the sealed rejection")
    changed_decision_fields = [
        k for k in original_decision if original_decision[k] != corrected_decision[k]
    ]
    if changed_decision_fields != ["MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT"]:
        raise ValueError("Unexpected decision changes")
    write(out / "relative_mae_improvement_corrected.json", {"blocks": rows})
    write(out / "proxy_acceptance_gates_corrected.json", corrected_gates)
    write(out / "decision_corrected.json", corrected_decision)
    script_copy = out / "executed_analytical_script.py"
    with script_copy.open("xb") as f:
        f.write(Path(__file__).read_bytes())
    details = {
        "schema": "S02-I10.analytical-erratum.relative-mae.v1",
        "created_utc": datetime.now(UTC).isoformat(),
        "scope": "ANALYTICAL_REINTERPRETATION_OF_20_SEALED_BLOCK_RESULTS_ONLY",
        "source_blocks": identity(blocks_path),
        "source_gates": identity(gates_path),
        "source_decision": identity(decision_path),
        "analytical_script": identity(script_copy),
        "median_before": original_gates["accuracy"]["median_relative_MAE_improvement"],
        "median_corrected": corrected_accuracy["median_relative_MAE_improvement"],
        "median_5percent": "PASS" if corrected_accuracy["checks"]["median_5percent"] else "FAIL",
        "baseline_zero": "PASS" if corrected_accuracy["checks"]["baseline_zero"] else "FAIL",
        "PROXY_ACCURACY_GATE": corrected_accuracy["status"],
        "MODEL_RESULT": corrected_decision["MODEL_RESULT"],
        "changed_decision_fields": changed_decision_fields,
        "zero_baseline_convention": "improvement=0 for median; guard independently requires M1=0",
        "epsilon_used": False,
        "blocks_dropped": 0,
        "new_training_runs": 0,
        "new_optimizer_steps": 0,
        "new_DEV_forwards": 0,
        "new_EVAL_forwards": 0,
        "selected_checkpoint_sha256": SELECTED_SHA,
        "active_run_pointer_changed": False,
        "other_metrics_bootstrap_structure_and_thresholds_changed": False,
    }
    write(out / "correction.json", details)
    write(out / "validation.json", validation)
    content = f"""# S02-I10 — errata analítica 01: relative_MAE_improvement

Esta errata corrige exclusivamente a interpretação analítica dos 20 resultados
por macroblock já selados em run01. Ela substitui as afirmações de mediana
indefinida e falha de median_5percent nas seções 14, 21 e 22 do relatório original.
O relatório, código executado, métricas e decisão históricos permanecem intactos.

| Campo | Evidência original | Interpretação corrigida |
| --- | --- | --- |
| Mediana relativa dos 20 blocos | null | {details["median_corrected"]!r} |
| median_5percent | FAIL | {details["median_5percent"]} |
| baseline_zero | FAIL | {details["baseline_zero"]} |
| PROXY_ACCURACY_GATE | FAIL | FAIL |
| MODEL_RESULT | REJECT_PROXY | REJECT_PROXY |

Quando MAE_B0 == 0, relative_MAE_improvement = 0 para a mediana, sem epsilon.
Separadamente, baseline_zero exige MAE_M1 == 0. Em r002_c008, MAE_M1 =
0.007595409377389508 m; improvement = 0 e baseline_zero = false. Todos os
20 blocos permanecem na mediana; nenhum limiar ou outra métrica foi alterado.

Não houve treino, optimizer.step ou novos forwards DEV/EVAL. A avaliação lógica
original permanece única. O checkpoint selecionado permanece com SHA256
`{SELECTED_SHA}`. O próximo estágio continua
S02_I11_PROXY_TRAINING_DIAGNOSIS, sem execução automática.

Artefatos corrigidos, explicitamente suplementares e separados do run01:

- [Mediana e improvements por bloco]({(out / "relative_mae_improvement_corrected.json").as_posix()})
- [Gates corrigidos]({(out / "proxy_acceptance_gates_corrected.json").as_posix()})
- [Visão corrigida da decisão]({(out / "decision_corrected.json").as_posix()})
- [Proveniência e contadores]({(out / "correction.json").as_posix()})
- [Validação]({(out / "validation.json").as_posix()})
- [Auditoria de preservação]({(out / "manifest_after.json").as_posix()})
"""
    with report.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)
    for rec in before:
        if identity(Path(rec["path"])) != rec:
            raise ValueError("Protected evidence changed during erratum")
    write(
        out / "manifest_after.json",
        {
            "status": "PASS",
            "protected_files_unchanged": len(before),
            "run01_and_original_deliverables_unchanged": True,
            "selected_checkpoint_unchanged": True,
            "active_run_pointer_unchanged": True,
            "files": [identity(p) for p in sorted(out.iterdir()) if p.is_file()],
            "deliverables": [
                identity(Path(__file__)),
                identity(report),
                identity(ROOT / "tests/unit/test_sr_proxy_relative_mae_errata.py"),
            ],
        },
    )
    print(json.dumps(details, ensure_ascii=False))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validation-json", required=True, type=Path)
    args = parser.parse_args()
    record_errata(read(args.validation_json))
