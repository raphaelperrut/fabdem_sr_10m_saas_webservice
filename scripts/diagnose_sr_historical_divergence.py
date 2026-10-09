"""Evidence-led I07 counterfactuals on authenticated I06 captures; no pipeline fixes."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import torch
from affine import Affine
from rasterio.enums import Resampling
from rasterio.warp import reproject

from dtm_sr.application.model_contracts import load_default_input_schema
from dtm_sr.application.ports import ModelInput, ModelOutput
from dtm_sr.application.processing.stack_builder import InputStack, StackChannel
from dtm_sr.application.processing.tiling import (
    TiledSuperResolutionRunner,
    TilePlanner,
    TilePlannerConfig,
)
from dtm_sr.application.workers.real_pipeline_execution import finalize_residual_model_output
from dtm_sr.domain import GridSpec
from dtm_sr.infrastructure.raster.real_input_alignment import _read_preprocessed_fabdem_band
from dtm_sr.infrastructure.raster.sr_controlled_replay_diagnostics import tensor_hash
from dtm_sr.ml.deepdem_smp_unet import load_deepdem_smp_unet_checkpoint

ROOT = Path(__file__).resolve().parents[1]
INITIAL = ("ocean_core", "flat_land", "steep_rough")
CHANNELS = ("dem_base", "red", "green", "blue", "nir", "ndvi", "nodata_mask")


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def fingerprint(array: Any, invalid: Any = None) -> dict[str, Any]:
    a = np.ascontiguousarray(array)
    finite = a[np.isfinite(a)].astype("float64")
    return {
        "shape": list(a.shape),
        "dtype": str(a.dtype),
        "min": float(finite.min()) if finite.size else None,
        "max": float(finite.max()) if finite.size else None,
        "mean": float(finite.mean()) if finite.size else None,
        "std_population": float(finite.std()) if finite.size else None,
        "nan_count": int(np.isnan(a).sum()),
        "inf_count": int(np.isinf(a).sum()),
        "nodata_count": int(np.asarray(invalid, dtype=bool).sum()) if invalid is not None else None,
        "nodata_definition": "external stage validity; zero is not nodata",
        "logical_sha256": tensor_hash(a),
    }


def delta(a: Any, b: Any, valid: Any = None) -> dict[str, Any]:
    a, b = np.asarray(a, dtype="float64"), np.asarray(b, dtype="float64")
    keep = np.isfinite(a) & np.isfinite(b)
    if valid is not None:
        keep &= np.asarray(valid, dtype=bool)
    d = (a - b)[keep]
    return {
        "count": int(d.size),
        "mean": float(d.mean()) if d.size else None,
        "mae": float(np.abs(d).mean()) if d.size else None,
        "rmse": float(np.sqrt(np.mean(d * d))) if d.size else None,
        "max_abs": float(np.abs(d).max()) if d.size else None,
        "changed_count": int(np.count_nonzero(d)),
    }


def freeze_files(root: Path) -> list[dict[str, Any]]:
    return [
        {"path": str(p.resolve()), "size": p.stat().st_size, "sha256": file_hash(p)}
        for p in sorted(root.rglob("*"))
        if p.is_file()
    ]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8").strip()


def inventory(output: Path) -> dict[str, Any]:
    tracked = git("ls-files").splitlines()
    records = []
    for name in tracked:
        p = ROOT / name
        if p.is_file():
            records.append({"path": name, "size": p.stat().st_size, "sha256": file_hash(p)})
    write_json(output / "tracked_sources.json", records)
    write_json(
        output / "git_history.json",
        {
            "refs": git("show-ref"),
            "commits": git("log", "--all", "--format=%H %aI %s"),
            "notebook_history": git(
                "log", "--all", "--format=%H %aI %s", "--", "models/DEM_SuperRes.ipynb"
            ),
            "schema_history": git(
                "log",
                "--all",
                "--format=%H %aI %s",
                "--",
                "docs/model_cards/deepdem-fabdem-s2-v0.input_schema.json",
            ),
            "source_history": git(
                "log",
                "--all",
                "--format=%H %aI %s",
                "--",
                "src/dtm_sr/infrastructure/raster/real_input_alignment.py",
            ),
        },
    )
    artifacts = []
    for p in sorted((ROOT / "var/artifacts").rglob("metadata.json")):
        descriptor = read_json(p)
        record = {"descriptor": str(p), "sha256": file_hash(p), "data": descriptor}
        payload = p.with_name("payload")
        if payload.is_file() and descriptor.get("content_type", "").startswith("application/json"):
            record["payload_sha256"] = file_hash(payload)
            record["declared_checksum_matches"] = record["payload_sha256"] == descriptor.get(
                "checksum_sha256"
            )
            record["payload"] = read_json(payload)
        artifacts.append(record)
    write_json(output / "artifact_metadata_inventory.json", artifacts)
    caches = [
        {"path": str(p), "sha256": file_hash(p), "data": read_json(p)}
        for p in sorted((ROOT / "var/cache").rglob("*.json"))
    ]
    write_json(output / "cache_inventory.json", caches)
    notebook = read_json(ROOT / "models/DEM_SuperRes.ipynb")
    cells = [
        {
            "index": i,
            "source": "".join(c["source"]),
            "execution_count": c.get("execution_count"),
            "outputs_count": len(c.get("outputs", [])),
        }
        for i, c in enumerate(notebook["cells"])
    ]
    write_json(output / "notebook_cells.json", cells)
    return {
        "tracked_file_count": len(records),
        "artifact_descriptor_count": len(artifacts),
        "cache_manifest_count": len(caches),
        "notebook_cell_count": len(cells),
    }


class ObservedDataset:
    """Observe the native source read without changing values or production code."""

    def __init__(self, dataset: Any) -> None:
        self.dataset = dataset
        self.raw: Any = None
        self.mask: Any = None
        self.window: Any = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.dataset, name)

    def read(self, *args: Any, **kwargs: Any) -> Any:
        a = self.dataset.read(*args, **kwargs)
        self.raw, self.window = a.copy(), kwargs["window"]
        return a

    def read_masks(self, *args: Any, **kwargs: Any) -> Any:
        a = self.dataset.read_masks(*args, **kwargs)
        self.mask = a.copy()
        return a


def source_probe(
    source: Path, grid: GridSpec, expected: Any, output: Path
) -> tuple[Any, dict[str, Any]]:
    with rasterio.open(source) as ds:
        observed = ObservedDataset(ds)
        current, invalid = _read_preprocessed_fabdem_band(
            dataset=observed, target_grid=grid, vertical_scale=0.01, zero_is_nodata=False
        )
        invalid = np.asarray(invalid, dtype=bool)
        current = np.asarray(current, dtype="float32")
        assert np.array_equal(np.where(invalid, 0, current), expected), (
            "I06 DEM authentication failed"
        )
        native_valid = (observed.mask > 0) & np.isfinite(observed.raw)
        if ds.nodata is not None:
            native_valid &= observed.raw != ds.nodata
        scaled = np.round(observed.raw * 0.01, 2)
        sentinel = np.float32(-3.4028235e38)
        prepared = np.where(native_valid, scaled, sentinel).astype("float32")
        cubic = np.full(current.shape, sentinel, dtype="float32")
        reproject(
            prepared,
            cubic,
            src_transform=ds.window_transform(observed.window),
            src_crs=ds.crs,
            src_nodata=float(sentinel),
            dst_transform=Affine(*grid.transform),
            dst_crs=grid.crs,
            dst_nodata=float(sentinel),
            resampling=Resampling.cubic,
        )
        cubic_invalid = invalid | (cubic == sentinel) | ~np.isfinite(cubic)
        assert np.array_equal(cubic_invalid, invalid), (
            "Cubic changes support; paired test unavailable"
        )
        cubic = np.where(invalid, 0, cubic)
        with (output / "source_probe.npz").open("xb") as stream:
            np.savez_compressed(
                stream,
                native_raw=observed.raw,
                native_valid=native_valid,
                native_scaled_rounded=scaled,
                warp_prepared=prepared,
                B_bilinear=current,
                B_cubic=cubic,
                invalid=invalid,
            )
        result = {
            "classification": (
                "controlled_kernel_counterfactual_on_current_grid_not_literal_notebook"
            ),
            "only_changed_setting": "Resampling.bilinear -> Resampling.cubic",
            "equivalent_boundary": (
                "same native array, scale, rounding, sentinel, native window, "
                "CRS, affine, target validity"
            ),
            "source_window": [
                observed.window.col_off,
                observed.window.row_off,
                observed.window.width,
                observed.window.height,
            ],
            "B_current_vs_I06": delta(np.where(invalid, 0, current), expected),
            "B_cubic_minus_bilinear": delta(cubic, current, ~invalid),
            "fingerprints": {
                "native_raw": fingerprint(observed.raw, ~native_valid),
                "native_scaled_rounded": fingerprint(scaled, ~native_valid),
                "warp_prepared": fingerprint(prepared, ~native_valid),
                "B_bilinear": fingerprint(current, invalid),
                "B_cubic": fingerprint(cubic, invalid),
            },
            "limitation": (
                "Retains I06 native halo of 1 pixel; not notebook out_shape cubic, "
                "not historical SRTM, not historical Sentinel grid."
            ),
        }
        return cubic, result


def load_chunk(
    roi: Path, chunk: Path
) -> tuple[Any, GridSpec, Any, Any, dict[str, Any], list[dict[str, Any]]]:
    stats = read_json(roi / "stage_stats.json")
    index = int(chunk.name.split("_")[-1])
    local = next(x for x in stats["local_chunks"] if x["chunk_index"] == index)
    grid = GridSpec(**local["grid"])
    config = TilePlannerConfig(**local["tile_plan"]["config"])
    plan = TilePlanner(config).plan(channel_count=7, height=grid.height, width=grid.width)
    manifest = read_json(roi / "input_manifest.json")
    records = [x for x in manifest["forwards"] if x["chunk_index"] == index]
    assert len(records) == len(plan.windows)
    full = np.zeros((7, grid.height, grid.width), dtype="float32")
    covered = np.zeros((grid.height, grid.width), dtype=bool)
    captures = []
    for record, w in zip(records, plan.windows, strict=True):
        folder = Path(record["folder"])
        with np.load(folder / "input_tensor.npz", allow_pickle=False) as z:
            a = z["tensor"]
            assert tensor_hash(a) == record["tensor_logical_sha256"]
            assert z["channel_names"].tolist() == list(CHANNELS)
        with np.load(folder / "model_output.npz", allow_pickle=False) as z:
            p = z["P_raw"].copy()
        sl = (slice(w.input_row_start, w.input_row_end), slice(w.input_col_start, w.input_col_end))
        overlap = covered[sl]
        assert np.array_equal(full[:, sl[0], sl[1]][:, overlap], a[0][:, overlap])
        full[:, sl[0], sl[1]] = a[0]
        covered[sl] = True
        captures.append({"x_hash": record["tensor_logical_sha256"], "raw": p, "folder": folder})
    assert covered.all()
    with np.load(chunk / "local_stages.npz", allow_pickle=False) as z:
        stages = {k: z[k].copy() for k in z.files}
    assert np.array_equal(full[0], stages["B_current"])
    assert np.array_equal(full[6], stages["model_mask"])
    return full, grid, config, stages, stats, captures


class CapturedBaseline:
    """Reuse saved P_raw; authenticate tiles. This never executes a baseline forward."""

    def __init__(self, captures: Any) -> None:
        self.captures, self.index = captures, 0

    def predict(self, model_input: ModelInput) -> ModelOutput:
        c = self.captures[self.index]
        self.index += 1
        assert tensor_hash(np.asarray([model_input.values], dtype="float32")) == c["x_hash"]
        return ModelOutput(
            model_id=model_input.model_id,
            model_version=model_input.model_version,
            target_grid=model_input.target_grid,
            values=c["raw"][0, 0].tolist(),
        )


class CounterfactualRunner:
    def __init__(self, model: Any, folder: Path, captures: Any) -> None:
        self.model, self.folder, self.captures = model, folder, captures
        self.records: list[dict[str, Any]] = []

    def predict(self, model_input: ModelInput) -> ModelOutput:
        a = np.asarray([model_input.values], dtype="float32")
        c = self.captures[len(self.records)]
        with torch.inference_mode():
            p = self.model(torch.from_numpy(a)).cpu().numpy()
        assert np.isfinite(p).all()
        folder = self.folder / f"forward_{len(self.records):05d}"
        folder.mkdir()
        with (folder / "counterfactual.npz").open("xb") as stream:
            np.savez_compressed(stream, X=a, P_raw=p)
        invalid = np.load(c["folder"] / "input_tensor.npz", allow_pickle=False)
        external_invalid = invalid["tensor"][0, 6] == 0
        invalid.close()
        self.records.append(
            {
                "X": fingerprint(a, external_invalid),
                "channels": {
                    name: fingerprint(a[0, i], external_invalid) for i, name in enumerate(CHANNELS)
                },
                "P_raw": fingerprint(p, external_invalid),
                "P_raw_minus_I06": delta(p[0, 0], c["raw"][0, 0], ~external_invalid),
                "baseline_folder": str(c["folder"]),
                "counterfactual_folder": str(folder),
            }
        )
        return ModelOutput(
            model_id=model_input.model_id,
            model_version=model_input.model_version,
            target_grid=model_input.target_grid,
            values=p[0, 0].tolist(),
        )


def stack_from_array(a: Any, grid: GridSpec, invalid: Any) -> InputStack:
    schema = load_default_input_schema()
    return InputStack(
        schema_version=schema.schema_version,
        model_id=schema.model_id,
        model_version=schema.model_version,
        target_grid=grid,
        channels=tuple(
            StackChannel(
                index=i + 1, name=name, dtype="float32", values=tuple(map(tuple, a[i].tolist()))
            )
            for i, name in enumerate(CHANNELS)
        ),
        invalid_mask=tuple(map(tuple, invalid.tolist())),
    )


def historical_comparison(sr_path: Path, roi: Path) -> dict[str, Any]:
    with rasterio.open(roi / "current_sr.tif") as current, rasterio.open(sr_path) as old:
        historical = np.full(current.shape, np.nan, dtype="float32")
        reproject(
            rasterio.band(old, 1),
            historical,
            src_transform=old.transform,
            src_crs=old.crs,
            src_nodata=old.nodata,
            dst_transform=current.transform,
            dst_crs=current.crs,
            dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
        now = current.read(1)
        valid = (current.read_masks(1) > 0) & np.isfinite(historical)
        return {
            "classification": "spatial_diagnostic_only_not_historical_input_authentication",
            "transfer": "nearest historical C to I06 grid",
            "C_history": fingerprint(historical, ~valid),
            "C_I06": fingerprint(now, ~valid),
            "history_minus_I06": delta(historical, now, valid),
            "historical_zero_percent": float(np.mean(historical[valid] == 0) * 100),
            "I06_zero_percent": float(np.mean(now[valid] == 0) * 100),
        }


def run_roi(
    name: str, replay: Path, output: Path, model: Any, inputs: Any, diagnostic: bool
) -> dict[str, Any]:
    roi = replay / f"roi_{name}"
    target = output / f"roi_{name}"
    target.mkdir()
    report: dict[str, Any] = {
        "name": name,
        "phase": "initial_three" if diagnostic else "expansion_after_candidate",
        "historical_comparison": historical_comparison(Path(inputs["sr"]["path"]), roi),
        "chunks": [],
    }
    for chunk in sorted(roi.glob("chunk_*")):
        a, grid, config, saved, _, captures = load_chunk(roi, chunk)
        dst = target / chunk.name
        dst.mkdir()
        invalid = saved["source_invalid"]
        original_stack = stack_from_array(a, grid, invalid)
        baseline = (
            TiledSuperResolutionRunner(CapturedBaseline(captures), TilePlanner(config))
            .predict(ModelInput.from_stack(original_stack))
            .output
        )
        baseline_merged = np.asarray(baseline.values)
        assert np.array_equal(baseline_merged, saved["P_candidate"]), (
            "Saved-output merge differs from I06"
        )
        baseline_final = finalize_residual_model_output(stack=original_stack, raw_output=baseline)
        assert np.array_equal(np.asarray(baseline_final.values), saved["C_rounded"]), (
            "Saved-output composition differs from I06"
        )
        result: dict[str, Any] = {
            "chunk": chunk.name,
            "grid": {
                "shape": [grid.height, grid.width],
                "crs": grid.crs,
                "transform": list(grid.transform),
            },
            "captured_forward_count": len(captures),
            "baseline_merge_max_abs": 0,
            "baseline_composition_max_abs": 0,
            "I06_fingerprints": {k: fingerprint(v, invalid) for k, v in saved.items()},
            "X_I06": fingerprint(a, invalid),
            "X_channels_I06": {n: fingerprint(a[i], invalid) for i, n in enumerate(CHANNELS)},
            "variants": {},
        }
        variants = {"mask_only": a.copy()}
        variants["mask_only"][6] = 1 - a[6]
        if diagnostic:
            cubic, source = source_probe(Path(inputs["source_dem"]["path"]), grid, a[0], dst)
            result["source_probe"] = source
            variants["dn_only"] = a.copy()
            variants["dn_only"][1:5] *= 10000
            variants["mask_and_dn"] = variants["dn_only"].copy()
            variants["mask_and_dn"][6] = 1 - a[6]
            variants["dem_cubic_only"] = a.copy()
            variants["dem_cubic_only"][0] = cubic
        for label, altered in variants.items():
            folder = dst / label
            folder.mkdir()
            runner = CounterfactualRunner(model, folder, captures)
            altered_stack = stack_from_array(altered, grid, invalid)
            predicted = (
                TiledSuperResolutionRunner(runner, TilePlanner(config))
                .predict(ModelInput.from_stack(altered_stack))
                .output
            )
            candidate = np.asarray(predicted.values)
            # Fixed original base isolates model-mediated effect of channel 1 too.
            final = finalize_residual_model_output(stack=original_stack, raw_output=predicted)
            composed = np.asarray(final.values, dtype="float32")
            accepted = np.isfinite(candidate) & (np.abs(candidate) <= 50) & ~invalid
            applied = np.where(accepted, candidate, 0)
            with (folder / "local_stages.npz").open("xb") as stream:
                np.savez_compressed(
                    stream,
                    X=altered,
                    P_candidate=candidate,
                    A=applied,
                    C_fixed_base=composed,
                    external_invalid=invalid,
                )
            raw = np.concatenate(
                [
                    np.load(folder / f"forward_{i:05d}/counterfactual.npz", allow_pickle=False)[
                        "P_raw"
                    ].ravel()
                    for i in range(len(captures))
                ]
            )
            old_raw = np.concatenate([c["raw"].ravel() for c in captures])
            variant = {
                "classification": "code_evidenced_counterfactual_not_exact_historical_replay",
                "X": fingerprint(altered, invalid),
                "P_raw": fingerprint(raw),
                "raw_delta_all_forward_observations": delta(raw, old_raw),
                "P_candidate": fingerprint(candidate, invalid),
                "P_candidate_minus_I06": delta(candidate, baseline_merged, ~invalid),
                "A": fingerprint(applied, invalid),
                "C_fixed_base": fingerprint(composed, invalid),
                "C_fixed_base_minus_I06": delta(composed, saved["C_current"], ~invalid),
                "rejected_count": int((~invalid & ~accepted).sum()),
                "C_zero_percent_valid": float(np.mean(composed[~invalid] == 0) * 100),
                "forwards": runner.records,
            }
            if len(list(roi.glob("chunk_*"))) == 1:
                with (
                    rasterio.open(roi / "current_sr.tif") as ref,
                    rasterio.open(Path(inputs["sr"]["path"])) as history,
                ):
                    h = np.full(ref.shape, np.nan, dtype="float32")
                    reproject(
                        rasterio.band(history, 1),
                        h,
                        src_transform=history.transform,
                        src_crs=history.crs,
                        src_nodata=history.nodata,
                        dst_transform=ref.transform,
                        dst_crs=ref.crs,
                        dst_nodata=np.nan,
                        resampling=Resampling.nearest,
                    )
                variant["history_minus_C_fixed_base"] = delta(h, composed, ~invalid)
            result["variants"][label] = variant
        report["chunks"].append(result)
    write_json(target / "evidence.json", report)
    return report


def validate_captured_run(output: Path, replay: Path) -> None:
    """Three paired control forwards and isolated direct effect of the earlier kernel."""
    if (output / "causal_validation.json").exists():
        raise FileExistsError("Refuse to overwrite validation")
    summary = read_json(output / "historical_divergence.json")
    assert file_hash(output / "executed_script.py") == summary["script_sha256"]
    manifest = read_json(replay / "replay_manifest.json")
    torch.set_num_threads(1)
    loaded = load_deepdem_smp_unet_checkpoint(
        Path(manifest["inputs"]["checkpoint"]["path"]), device="cpu"
    )
    loaded.model.eval()
    state_before = {k: tensor_hash(v.numpy()) for k, v in loaded.model.state_dict().items()}
    validation: dict[str, Any] = {
        "baseline_control_forwards": 3,
        "mask_repeat_control_forwards": 3,
        "scope": "first saved tile of each initial ROI; no acquisition or full pipeline replay",
        "rois": [],
    }
    allowed = {
        "mask_only": (6,),
        "dn_only": (1, 2, 3, 4),
        "mask_and_dn": (1, 2, 3, 4, 6),
        "dem_cubic_only": (0,),
    }
    input_checks = []
    for roi in summary["rois"]:
        for chunk in roi["chunks"]:
            for label, variant in chunk["variants"].items():
                raw_invalid_count = 0
                for record in variant["forwards"]:
                    with np.load(
                        Path(record["baseline_folder"]) / "input_tensor.npz", allow_pickle=False
                    ) as z:
                        x = z["tensor"]
                    with np.load(
                        Path(record["counterfactual_folder"]) / "counterfactual.npz",
                        allow_pickle=False,
                    ) as z:
                        altered = z["X"]
                    for i in range(7):
                        if i not in allowed[label]:
                            assert np.array_equal(x[:, i], altered[:, i])
                    if label in ("mask_only", "mask_and_dn"):
                        assert np.array_equal(1 - x[:, 6], altered[:, 6])
                        assert np.all(x[:, 6] != altered[:, 6])
                    if label in ("dn_only", "mask_and_dn"):
                        assert np.array_equal(x[:, 1:5] * 10000, altered[:, 1:5])
                    raw_invalid_count += int((x[:, 6] == 0).sum())
                input_checks.append(
                    {
                        "roi": roi["name"],
                        "chunk": chunk["chunk"],
                        "variant": label,
                        "unchanged_channels_bit_equal": True,
                        "raw_forward_nodata_count_external": raw_invalid_count,
                    }
                )
    validation["all_input_isolation_checks"] = input_checks
    for name in INITIAL:
        roi = replay / f"roi_{name}"
        target = output / f"roi_{name}/chunk_00000"
        capture = roi / "chunk_00000/tiles/forward_00000"
        with np.load(capture / "input_tensor.npz", allow_pickle=False) as z:
            x = z["tensor"]
        with np.load(capture / "model_output.npz", allow_pickle=False) as z:
            saved_raw = z["P_raw"]
        with np.load(
            target / "mask_only/forward_00000/counterfactual.npz", allow_pickle=False
        ) as z:
            mask_x, mask_raw = z["X"], z["P_raw"]
        with torch.inference_mode():
            control = loaded.model(torch.from_numpy(x)).numpy()
            repeated = loaded.model(torch.from_numpy(mask_x)).numpy()
        assert np.array_equal(control, saved_raw)
        assert np.array_equal(repeated, mask_raw)
        assert not np.array_equal(control, repeated)
        full, grid, _, stages, _, _ = load_chunk(roi, roi / "chunk_00000")
        invalid = stages["source_invalid"]
        with np.load(target / "source_probe.npz", allow_pickle=False) as z:
            cubic = z["B_cubic"]
        full[0] = cubic
        cube_stack = stack_from_array(full, grid, invalid)
        fixed_raw = ModelOutput(
            model_id=cube_stack.model_id,
            model_version=cube_stack.model_version,
            target_grid=grid,
            values=stages["P_candidate"].tolist(),
        )
        direct = np.asarray(
            finalize_residual_model_output(stack=cube_stack, raw_output=fixed_raw).values,
            dtype="float32",
        )
        with np.load(target / "dem_cubic_only/local_stages.npz", allow_pickle=False) as z:
            cube_raw = z["P_candidate"]
        both_raw = ModelOutput(
            model_id=cube_stack.model_id,
            model_version=cube_stack.model_version,
            target_grid=grid,
            values=cube_raw.tolist(),
        )
        total = np.asarray(
            finalize_residual_model_output(stack=cube_stack, raw_output=both_raw).values,
            dtype="float32",
        )
        with (target / "kernel_composition.npz").open("xb") as stream:
            np.savez_compressed(
                stream,
                C_base_changed_only=direct,
                C_input_and_base_changed=total,
                external_invalid=invalid,
            )
        with (
            rasterio.open(roi / "current_sr.tif") as ref,
            rasterio.open(Path(manifest["inputs"]["sr"]["path"])) as historical,
        ):
            h = np.full(ref.shape, np.nan, dtype="float32")
            reproject(
                rasterio.band(historical, 1),
                h,
                src_transform=historical.transform,
                src_crs=historical.crs,
                src_nodata=historical.nodata,
                dst_transform=ref.transform,
                dst_crs=ref.crs,
                dst_nodata=np.nan,
                resampling=Resampling.nearest,
            )
        validation["rois"].append(
            {
                "name": name,
                "unchanged_X_control_minus_saved_P": delta(control, saved_raw),
                "repeated_mask_minus_saved_counterfactual_P": delta(repeated, mask_raw),
                "paired_mask_minus_control_P": delta(repeated, control),
                "B_cubic_direct_composition": fingerprint(direct, invalid),
                "B_cubic_direct_minus_I06": delta(direct, stages["C_current"], ~invalid),
                "B_cubic_input_and_composition": fingerprint(total, invalid),
                "B_cubic_total_minus_I06": delta(total, stages["C_current"], ~invalid),
                "history_minus_B_cubic_direct": delta(h, direct, ~invalid),
                "history_minus_B_cubic_total": delta(h, total, ~invalid),
            }
        )
    assert state_before == {k: tensor_hash(v.numpy()) for k, v in loaded.model.state_dict().items()}
    assert freeze_files(replay) == read_json(output / "I06_preservation_before.json")
    assert summary["refs_before"] == {r: git("rev-parse", r) for r in summary["refs_before"]}
    validation["preservation_verified_again"] = True
    validation["script_sha256"] = file_hash(Path(__file__))
    write_json(output / "causal_validation.json", validation)
    print("Paired controls exact; channel isolation and direct kernel composition validated.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replay-dir", type=Path, default=ROOT / "outputs/diagnostics/S01-I06-controlled-replay"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "outputs/diagnostics/S01-I07-historical-divergence",
    )
    parser.add_argument("--validate-captured-run", action="store_true")
    args = parser.parse_args()
    if args.validate_captured_run:
        validate_captured_run(args.output_dir, args.replay_dir)
        return
    if args.output_dir.exists():
        raise FileExistsError("I07 output exists; refuse to overwrite")
    args.output_dir.mkdir(parents=True)
    with (args.output_dir / "executed_script.py").open("xb") as stream:
        stream.write(Path(__file__).read_bytes())
    before_refs = {r: git("rev-parse", r) for r in ("HEAD", "main", "v1.0.0^{}")}
    if git("branch", "--show-current") != "feature/hydrology-sr-v1.1":
        raise ValueError("Wrong work branch")
    frozen = freeze_files(args.replay_dir)
    write_json(args.output_dir / "I06_preservation_before.json", frozen)
    manifest = read_json(args.replay_dir / "replay_manifest.json")
    checkpoint = Path(manifest["inputs"]["checkpoint"]["path"])
    assert file_hash(checkpoint) == manifest["inputs"]["checkpoint"]["sha256"]
    # Authenticate source, historical C, baseline and their sidecars once, read-only.
    for label in ("source_dem", "sr", "baseline"):
        for record in manifest["inputs"][label]["files"]:
            assert file_hash(Path(record["path"])) == record["sha256"]
    summary: dict[str, Any] = {
        "started_at_utc": datetime.now(UTC).isoformat(),
        "classification": "historical_code_comparison_and_controlled_causal_counterfactuals",
        "refs_before": before_refs,
        "inventory": inventory(args.output_dir),
        "checkpoint_sha256": file_hash(checkpoint),
        "software": {
            "Python": platform.python_version(),
            "NumPy": np.__version__,
            "PyTorch": torch.__version__,
            "Rasterio": rasterio.__version__,
            "GDAL": rasterio.__gdal_version__,
        },
        "rois": [],
    }
    torch.set_num_threads(1)
    loaded = load_deepdem_smp_unet_checkpoint(checkpoint, device="cpu")
    loaded.model.eval()
    summary["model_metadata"] = dict(loaded.metadata)
    state_before = {k: tensor_hash(v.cpu().numpy()) for k, v in loaded.model.state_dict().items()}
    for name in INITIAL:
        print(f"Initial diagnostic: {name}", flush=True)
        summary["rois"].append(
            run_roi(name, args.replay_dir, args.output_dir, loaded.model, manifest["inputs"], True)
        )
    evidence = [
        r["chunks"][0]["variants"]["mask_only"]["raw_delta_all_forward_observations"]["max_abs"]
        for r in summary["rois"]
    ]
    candidate = {
        "code_evidence": (
            "notebook cell 7 NoData=1 vs StackBuilder._build_validity_mask_channel "
            "valid=1; blame 0694882"
        ),
        "initial_three_mask_raw_max_abs_changes": evidence,
        "causal_effect_demonstrated": all(x > 0 for x in evidence),
        "not_checkpoint_training_provenance": True,
    }
    write_json(args.output_dir / "candidate_gate_before_expansion.json", candidate)
    summary["expansion_gate"] = candidate
    if candidate["causal_effect_demonstrated"]:
        remaining = [r["name"] for r in manifest["roi_selection"] if r["name"] not in INITIAL]
        for name in remaining:
            print(f"Expansion after candidate: {name}", flush=True)
            summary["rois"].append(
                run_roi(
                    name, args.replay_dir, args.output_dir, loaded.model, manifest["inputs"], False
                )
            )
    state_after = {k: tensor_hash(v.cpu().numpy()) for k, v in loaded.model.state_dict().items()}
    assert state_before == state_after
    after = freeze_files(args.replay_dir)
    assert frozen == after, "I06 was modified"
    assert file_hash(checkpoint) == manifest["inputs"]["checkpoint"]["sha256"]
    assert before_refs == {r: git("rev-parse", r) for r in before_refs}
    write_json(args.output_dir / "I06_preservation_after.json", after)
    summary["preservation"] = {
        "I06_files_bytes_hashes_unchanged": True,
        "I06_file_count": len(frozen),
        "checkpoint_bytes_unchanged": True,
        "model_state_unchanged": True,
        "git_refs_unchanged": True,
        "new_STAC_requests": 0,
        "new_current_baseline_forwards": 0,
    }
    summary["finished_at_utc"] = datetime.now(UTC).isoformat()
    summary["script_sha256"] = file_hash(Path(__file__))
    write_json(args.output_dir / "historical_divergence.json", summary)
    print("Finished; preserved all I06 files, checkpoint and Git refs.", flush=True)


if __name__ == "__main__":
    main()
