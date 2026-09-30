#!/usr/bin/env python3
"""Inspect local evidence without inferring a training contract from weights."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def file_identity(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"filename": path.name, "sha256": digest, "size_bytes": path.stat().st_size}


def json_metadata(value: Any, torch: Any) -> Any:
    """Keep scalar metadata; summarize any nonscalar tensor rather than dumping it."""
    if torch.is_tensor(value):
        if value.numel() == 1:
            return json_metadata(value.item(), torch)
        return {"shape": list(value.shape), "dtype": str(value.dtype)}
    if isinstance(value, dict):
        return {str(k): json_metadata(v, torch) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_metadata(v, torch) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return {"nonfinite_float": str(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return {"python_type": type(value).__name__}


def inspect(checkpoint: Path, notebook: Path, *, check_architecture: bool) -> dict[str, Any]:
    import torch

    before = {"checkpoint": file_identity(checkpoint), "notebook": file_identity(notebook)}
    # No fallback to unrestricted pickle loading, and no checkpoint writes.
    raw = torch.load(checkpoint, map_location="cpu", weights_only=True)
    state = raw["state_dict"]
    tensors = {
        name: {
            "shape": list(value.shape),
            "dtype": str(value.dtype),
            "finite": bool(torch.isfinite(value).all()),
        }
        for name, value in state.items()
    }
    optimizer_summaries = []
    for optimizer in raw.get("optimizer_states", []):
        steps = [
            float(value["step"]) for value in optimizer.get("state", {}).values() if "step" in value
        ]
        optimizer_summaries.append(
            {
                "state_entry_count": len(optimizer.get("state", {})),
                "step_counts": dict(Counter(steps)),
                "parameter_groups": [
                    {
                        **{k: json_metadata(v, torch) for k, v in group.items() if k != "params"},
                        "parameter_count": len(group.get("params", [])),
                    }
                    for group in optimizer.get("param_groups", [])
                ],
            }
        )
    nb = json.loads(notebook.read_text(encoding="utf-8"))
    cells = [
        {
            "index": i,
            "id": cell.get("id"),
            "execution_count": cell.get("execution_count"),
            "output_count": len(cell.get("outputs", [])),
            "source": "".join(cell["source"]),
        }
        for i, cell in enumerate(nb["cells"])
        if cell["cell_type"] == "code"
    ]
    architecture: dict[str, Any] = {"checked": False}
    if check_architecture:
        from dtm_sr.ml.deepdem_smp_unet import (
            DeepDEMSMPUnetConfig,
            build_deepdem_smp_unet,
            strip_state_dict_prefix,
        )

        config = DeepDEMSMPUnetConfig()
        model = build_deepdem_smp_unet(config)
        keys = model.load_state_dict(strip_state_dict_prefix(state), strict=True)
        model.eval()
        architecture = {
            "checked": True,
            "candidate_from_production_code_not_checkpoint_metadata": config.as_metadata(),
            "strict_load": True,
            "missing_keys": list(keys.missing_keys),
            "unexpected_keys": list(keys.unexpected_keys),
            "parameter_count": sum(p.numel() for p in model.parameters()),
            "forward_executed": False,
        }
    after = {"checkpoint": file_identity(checkpoint), "notebook": file_identity(notebook)}
    if before != after:
        raise RuntimeError("Input artifacts changed during inspection.")
    return {
        "schema_version": "deepdem-provenance-evidence.v1",
        "artifacts": before,
        "artifacts_unchanged_after_inspection": True,
        "software": {
            name: importlib.metadata.version(name)
            for name in ("torch", "segmentation-models-pytorch", "numpy", "rasterio")
        },
        "checkpoint": {
            "top_level_keys": list(raw),
            "metadata_excluding_state_and_optimizers": {
                k: json_metadata(v, torch)
                for k, v in raw.items()
                if k not in {"state_dict", "optimizer_states"}
            },
            "state_dict_entry_count": len(state),
            "state_dict_tensors": tensors,
            "optimizers": optimizer_summaries,
        },
        "notebook": {"metadata": nb.get("metadata", {}), "code_cells": cells},
        "architecture_compatibility": architecture,
        "limitations": [
            "Structural load compatibility does not establish training provenance "
            "or input semantics.",
            "Snapshot loop/optimizer counters are not an epoch-by-epoch training log.",
            "No inference, training, dataset download or production configuration "
            "change performed.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("models/deepdem_model.ckpt"))
    parser.add_argument("--notebook", type=Path, default=Path("models/DEM_SuperRes.ipynb"))
    parser.add_argument("--output-path", type=Path, required=True)
    parser.add_argument("--check-architecture", action="store_true")
    args = parser.parse_args()
    if args.output_path.exists():
        parser.error("Output already exists; choose a new path.")
    report = inspect(args.checkpoint, args.notebook, check_architecture=args.check_architecture)
    payload = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    args.output_path.parent.mkdir(parents=True, exist_ok=True)
    with args.output_path.open("x", encoding="utf-8") as stream:
        stream.write(payload + "\n")
    print(args.output_path.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
