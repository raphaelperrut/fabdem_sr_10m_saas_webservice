"""Qualify M3 source metadata and seal technical evidence without scientific execution."""

from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from tempfile import TemporaryDirectory

# Verification must not create bytecode caches while importing the R0 helper.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

import contextlib

import design_sr_m3_retraining as r0  # noqa: E402

ROOT = r0.ROOT
HEAD = "36d8e94c12a29a5947722325c8974ea002c9296f"
DESIGN_SHA = "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
FATHOM = Path("D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif")
FATHOM_SHA = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R1-source-acquisition-and-qualification/run01"
BATCHES = (1, 2, 4, 8)
A1_COUNT = 25_120_393
SOURCE_NEXT = "S02_I16A_M3_SOURCE_EXPANSION_OR_DATUM_RESOLUTION"
MATERIALIZE_NEXT = "S02_I16A_M3_SOURCE_MATERIALIZATION_AND_CORPUS_DESIGN"
MEMORY_NEXT = "S02_I16A_M3_ARCHITECTURE_FEASIBILITY_REDESIGN"
ISOLATION = {
    "PEC_REFERENCE_VALUES_BLINDED": True,
    "I15_CLOSED": True,
    "I15_NEW_FORWARDS": 0,
    "I15_TARGET_READS": 0,
    "PEC_ELEVATION_READS": 0,
    "M3_CONFIRM_OPENED": False,
    "M3_CANDIDATE_TRAINING_COUNT": 0,
    "REAL_MODEL_TRAINING_STEPS": 0,
    "REAL_MODEL_FORWARDS": 0,
    "SCIENTIFIC_OPTIMIZER_STEPS": 0,
    "BULK_DOWNLOAD_PERFORMED": False,
    "PRODUCTION_CHANGE": False,
}

require = r0.require
encode = r0.encode
digest = r0.sha256


def authenticate_head():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("diff", "--name-only", "HEAD", "--"), "TRACKED_WORKTREE_MUTATION")
    require(not r0.git("diff", "--cached", "--name-only", "HEAD", "--"), "TRACKED_INDEX_MUTATION")


def unlocked(path):
    """Reject PEC paths and I15 data even if reached through a link or relative path."""
    resolved = path.resolve()
    require(
        not any(
            part.casefold() == "referencias" or part.casefold().startswith("s02-i15")
            for p in (path.absolute(), resolved)
            for part in p.parts
        ),
        "LOCKED_PEC_OR_I15_PATH",
    )
    require(path == resolved, "REDIRECTED_PATH")
    return resolved


def receipt(path):
    path = unlocked(path)
    before = path.stat()
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.stat()
    require(
        (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
        "FILE_CHANGED_DURING_READ",
    )
    return {"sha256": sha, "bytes": before.st_size, "mtime_ns": before.st_mtime_ns}


def authenticated_file(path, expected):
    info = receipt(path)
    require(info["sha256"] == expected, f"SHA_MISMATCH: {path.name}")
    return info


def read(path):
    return json.loads(unlocked(path).read_bytes())


def authenticate():
    authenticate_head()
    manifest = r0.OUT / "m3_retraining_design.json"
    receipts = {"R0_DESIGN": authenticated_file(manifest, DESIGN_SHA)}
    design = read(manifest)
    decision = design["decision"]
    require(decision["M3_R0_STATUS"] == "PASS_DESIGN_ONLY", "R0_STATUS")
    require(
        read(r0.OUT / "decision.json") == {**decision, "M3_RETRAINING_DESIGN_SHA256": DESIGN_SHA},
        "R0_DECISION",
    )
    receipts["R0_DECISION"] = receipt(r0.OUT / "decision.json")
    for name in (
        "m3_data_requirements.json",
        "m3_architecture_contract.json",
        "m3_loss_contract.json",
        "m3_selection_contract.json",
    ):
        receipts[name] = authenticated_file(r0.OUT / name, design["contracts_sha256"][name])
    for key, value in r0.CLOSURE.items():
        require(decision[key] == value, f"M2_CLOSURE: {key}")
    require(decision["R2_RESULT_SHA256"] == r0.R2_SHA, "R2_LINEAGE")
    require(decision["M2_CHECKPOINT_SHA256"] == r0.M2_SHA, "M2_LINEAGE")
    receipts["R2_RESULT"] = authenticated_file(
        r0.DIAGNOSTICS / r0.R2 / "result_manifest.json",
        r0.R2_SHA,
    )
    receipts["M2_CHECKPOINT"] = authenticated_file(r0.CHECKPOINT, r0.M2_SHA)
    receipts["FATHOM"] = authenticated_file(FATHOM, FATHOM_SHA)
    receipts["FATHOM_PAM"] = authenticated_file(
        FATHOM.with_suffix(".tif.aux.xml"),
        "bb0c0edf63c2a5584d25ecc9f90e99557681df7230f32d84676296e4ff843ba9",
    )
    architecture = read(r0.OUT / "m3_architecture_contract.json")
    a1 = architecture[r0.A1]
    require(
        (a1["width"], a1["blocks"], a1["trainable_parameters"]) == (264, 20, A1_COUNT)
        and architecture["input_shape"] == ["N", 7, 160, 160]
        and architecture["output_shape"] == ["N", 1, 160, 160],
        "A1_CONTRACT_DRIFT",
    )
    return design, a1, receipts


class WindowsMemory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (key, ctypes.c_uint64)
        for key in (
            "physical_total",
            "physical_available",
            "page_total",
            "page_available",
            "virtual_total",
            "virtual_available",
            "extended_virtual_available",
        )
    ]


class WindowsProcessMemory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (key, ctypes.c_size_t)
        for key in (
            "peak_working_set",
            "working_set",
            "quota_peak_paged",
            "quota_paged",
            "quota_peak_nonpaged",
            "quota_nonpaged",
            "pagefile_usage",
            "peak_pagefile_usage",
        )
    ]


def host_ram():
    data = WindowsMemory(length=ctypes.sizeof(WindowsMemory))
    require(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)), "RAM_QUERY_FAILED")
    return {"total_bytes": data.physical_total, "available_bytes": data.physical_available}


def process_peak():
    stats = WindowsProcessMemory(length=ctypes.sizeof(WindowsProcessMemory))
    # Pseudo-handle -1 denotes this process.
    require(
        ctypes.windll.psapi.GetProcessMemoryInfo(
            wintypes.HANDLE(-1),
            ctypes.byref(stats),
            stats.length,
        ),
        "PROCESS_MEMORY_QUERY_FAILED",
    )
    return stats.peak_working_set


def gpu_inventory():
    command = shutil.which("nvidia-smi")
    if command is None:
        return {"status": "NOT_AVAILABLE", "devices": []}
    probe = subprocess.run(
        [command, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    devices = []
    if probe.returncode == 0:
        for line in probe.stdout.splitlines():
            name, mib, driver = (item.strip() for item in line.split(","))
            devices.append({"name": name, "vram_bytes": int(mib) * 1024**2, "driver": driver})
    return {"status": "DETECTED" if devices else "NOT_AVAILABLE", "devices": devices}


def a1_model(spec):
    from torch import nn

    width = spec["width"]
    conv = spec["convolution"]

    def layer(channels_in, channels_out):
        return nn.Conv2d(
            channels_in,
            channels_out,
            conv["kernel"],
            stride=conv["stride"],
            padding=conv["padding"],
            dilation=conv["dilation"],
            bias=conv["bias"],
        )

    class A1(nn.Module):
        def __init__(self):
            super().__init__()
            self.stem = layer(7, width)
            self.blocks = nn.ModuleList(
                nn.Sequential(layer(width, width), nn.ReLU(), layer(width, width))
                for _ in range(spec["blocks"])
            )
            self.head = layer(width, 1)

        def forward(self, inputs):
            features = self.stem(inputs)
            for block in self.blocks:
                features = features + 0.1 * block(features)
            return self.head(features)

    return A1()


def memory_status(rows, cuda):
    passed = [r["batch"] for r in rows if r["optimizer_allocation"] == "PASS"]
    cpu_functional = not cuda and 1 in passed
    batch1 = next((r for r in rows if r["batch"] == 1), None)
    if batch1 is None or (1 not in passed and not batch1.get("oom")):
        return "TECHNICAL_FAILURE", max(passed, default=0), cpu_functional
    if 1 not in passed:
        return "FAIL", 0, False
    return ("PASS" if cuda else "GPU_NOT_AVAILABLE"), max(passed), cpu_functional


def probe_batch(torch, spec, batch, device, adam):
    row = {
        "batch": batch,
        "shape": [batch, 7, 160, 160],
        "precision": "float32",
        "forward": "NOT_RUN",
        "backward": "NOT_RUN",
        "optimizer_allocation": "NOT_RUN",
        "output_shape": None,
        "finite_gradients": None,
        "oom": False,
        "forwards_started": 0,
        "peak_allocated_bytes": None,
        "peak_reserved_bytes": None,
        "peak_process_working_set_bytes": None,
        "stage_seconds": {},
    }
    cuda = device.type == "cuda"
    if cuda:
        torch.cuda.reset_peak_memory_stats(device)
    start = time.perf_counter()
    stage = "forward"
    try:
        torch.manual_seed(42)
        model = a1_model(spec).to(device=device, dtype=torch.float32)
        require(sum(p.numel() for p in model.parameters()) == A1_COUNT, "A1_PARAMETER_COUNT")
        inputs = torch.zeros(row["shape"], device=device, dtype=torch.float32)
        phase_start = time.perf_counter()
        with torch.no_grad():
            row["forwards_started"] += 1
            output = model(inputs)
            row["output_shape"] = list(output.shape)
            require(
                row["output_shape"] == [batch, 1, 160, 160] and bool(torch.isfinite(output).all()),
                "SYNTHETIC_OUTPUT_INVALID",
            )
        del output
        row["forward"] = "PASS"
        row["stage_seconds"][stage] = time.perf_counter() - phase_start

        stage = "backward"
        phase_start = time.perf_counter()
        row["forwards_started"] += 1
        model(inputs).abs().mean().backward()
        row["finite_gradients"] = all(
            p.grad is not None and bool(torch.isfinite(p.grad).all()) for p in model.parameters()
        )
        require(row["finite_gradients"], "SYNTHETIC_GRADIENT_INVALID")
        row["backward"] = "PASS"
        row["stage_seconds"][stage] = time.perf_counter() - phase_start

        stage = "optimizer_allocation"
        phase_start = time.perf_counter()
        optimizer = torch.optim.Adam(
            model.parameters(),
            **{key: value for key, value in adam.items() if key not in {"name", "schedule"}},
        )
        optimizer.step()
        if cuda:
            torch.cuda.synchronize(device)
        row["optimizer_state_tensors"] = sum(
            torch.is_tensor(value) for state in optimizer.state.values() for value in state.values()
        )
        require(len(optimizer.state) == len(list(model.parameters())), "ADAM_STATE_INCOMPLETE")
        row["optimizer_allocation"] = "PASS"
        row["stage_seconds"][stage] = time.perf_counter() - phase_start
    except (MemoryError, RuntimeError, ValueError) as exc:
        row[stage] = "FAIL"
        message = str(exc)
        row["oom"] = isinstance(exc, (MemoryError, torch.OutOfMemoryError)) or any(
            token in message.casefold() for token in ("out of memory", "can't allocate memory")
        )
        row["error"] = message
    if cuda:
        row["peak_allocated_bytes"] = torch.cuda.max_memory_allocated(device)
        row["peak_reserved_bytes"] = torch.cuda.max_memory_reserved(device)
    row["peak_process_working_set_bytes"] = process_peak()
    row["wall_seconds"] = time.perf_counter() - start
    return row


def memory_probe(spec, adam):
    import torch

    cuda = torch.cuda.is_available()
    device = torch.device("cuda:0" if cuda else "cpu")
    hardware = {
        "cpu": platform.processor(),
        "logical_processors": os.cpu_count(),
        "ram": host_ram(),
        "gpu_inventory": gpu_inventory(),
        "python": platform.python_version(),
        "torch": torch.__version__,
        "cuda_available": cuda,
        "torch_cuda_version": torch.version.cuda,
        "cudnn_version": torch.backends.cudnn.version(),
        "device": str(device),
    }
    if cuda:
        properties = torch.cuda.get_device_properties(device)
        hardware["cuda_device"] = {
            "name": properties.name,
            "vram_bytes": properties.total_memory,
            "capability": [properties.major, properties.minor],
        }
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(min(6, os.cpu_count() or 1))
    rows = []
    for batch in BATCHES if cuda else (1,):
        row = probe_batch(torch, spec, batch, device, adam)
        rows.append(row)
        gc.collect()
        if cuda:
            torch.cuda.empty_cache()
        if row["optimizer_allocation"] != "PASS":
            break
    status, maximum, cpu_functional = memory_status(rows, cuda)
    return {
        "architecture": r0.A1,
        "parameter_count": A1_COUNT,
        "width": spec["width"],
        "blocks": spec["blocks"],
        "hardware": hardware,
        "torch_threads": torch.get_num_threads(),
        "protocol_batches": list(BATCHES),
        "rows": rows,
        "oom_at_batch": next((row["batch"] for row in rows if row["oom"]), None),
        "A1_MEMORY_STATUS": status,
        "A1_MAX_TESTED_BATCH_PASS": maximum,
        "GPU_MEMORY_PROBE_STATUS": status if cuda else "NOT_AVAILABLE",
        "cpu_batch1_functional": cpu_functional,
        "frozen_paired_batch_measured": maximum >= 2,
        "SYNTHETIC_MEMORY_PROBE_FORWARDS": sum(row["forwards_started"] for row in rows),
        "SYNTHETIC_OPTIMIZER_STEPS": sum(row["optimizer_allocation"] == "PASS" for row in rows),
        "cpu_peak_metric": "Process peak working set, includes Python/PyTorch "
        "and model allocations",
        "meta_region": "224x224 physical source context yields two 160x160 model inputs",
        "scope": "Synthetic residual L1 only. Exact paired L0/L1 peak remains a pretraining gate.",
    }


METADATA = r0.DIAGNOSTICS / "S02-I02-reference-qualification/metadata"
GEOMETRY_INPUTS = {
    "SIGSC_MDT": (
        "ibge_SC_boundary.geojson",
        "e0374da0c83a6a01fa93499b4c9dbf561b3a10038e596ae67d94d5382114be9f",
    ),
    "DUNES_BRA": (
        "dunes_boundary.geojson",
        "a0857c9ae7258ec90be6427a3d548b8ab0d5afb1a006fa4335922a77d1706470",
    ),
}
ACCESS_DATE = "2026-11-10"
STAC_ENDPOINT = "https://earth-search.aws.element84.com/v1/search"
STAC_INTERVAL = "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
PENDING_CATALOG = OUT.parent / "catalog.pending.json"
PENDING_MEMORY = OUT.parent / "a1_memory_probe.pending.json"


def fathom_metadata():
    import rasterio
    from rasterio.warp import transform_bounds

    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(unlocked(FATHOM)) as src:
        return {
            "path": FATHOM.as_posix(),
            "crs": src.crs.to_string(),
            "dimensions": [src.width, src.height],
            "pixel_size_projected_m": list(src.res),
            "transform": list(src.transform)[:6],
            "bounds_wgs84": list(transform_bounds(src.crs, "EPSG:4326", *src.bounds)),
            "nodata": src.nodata,
            "dtype": src.dtypes[0],
            "mask_flags": [[flag.name for flag in band] for band in src.mask_flag_enums],
            "units_metadata": src.units[0],
            "crs_wkt": src.crs.to_wkt(),
            "scale_policy": "Mask raw invalid first, float32(raw)/100 once, round to 2 decimals.",
            "band_array_reads": 0,
        }


def fetch_catalog():
    """Collect only public catalog and geometry metadata; never resolve a band asset."""
    import requests

    import build_sr_proxy_corpus as i09

    require(
        i09.API + "/search" == STAC_ENDPOINT and i09.INTERVAL == STAC_INTERVAL,
        "I09_CATALOG_POLICY_DRIFT",
    )
    bounds = fathom_metadata()["bounds_wgs84"]
    sentinel = {
        "endpoint": STAC_ENDPOINT,
        "access_date": ACCESS_DATE,
        "query": {
            "collections": ["sentinel-2-l2a"],
            "bbox": bounds,
            "datetime": STAC_INTERVAL,
            "limit": 100,
            "query": {"eo:cloud_cover": {"lte": 30}},
        },
        "sort": ["cloud_cover asc", "datetime asc", "id asc"],
        "pages": [],
        "items": [],
        "status": "SOURCE_ACCESS_TECHNICAL_FAILURE",
    }
    try:
        features, audit = i09.search_items(bounds)
        require(audit["payload"] == sentinel["query"], "I09_SEARCH_QUERY_DRIFT")
        for page in audit["pages"]:
            sentinel["pages"].append(
                {
                    "canonical_response_sha256": digest(encode(page)),
                    "returned_ids": [item["id"] for item in page["features"]],
                    "next": next(
                        (link for link in page.get("links", []) if link["rel"] == "next"), None
                    ),
                }
            )
        require(len({item["id"] for item in features}) == len(features), "STAC_DUPLICATE_IDS")
        for item in features:
            props = item["properties"]
            public_assets = {}
            with contextlib.suppress(i09.CorpusBlockedError):
                public_assets = i09.asset_choices(item)
            sentinel["items"].append(
                {
                    "id": item["id"],
                    "collection": item["collection"],
                    "geometry": item["geometry"],
                    "datetime": props.get("datetime"),
                    "cloud_cover": props.get("eo:cloud_cover"),
                    "processing_baseline": props.get("s2:processing_baseline"),
                    "tile": props.get("grid:code"),
                    "assets": {
                        band: {
                            key: asset[key]
                            for key in (
                                "href",
                                "asset_key",
                                "proj:shape",
                                "proj:transform",
                                "proj:code",
                                "file:size",
                                "file:checksum",
                                "raster:bands",
                            )
                            if key in asset
                        }
                        for band, asset in public_assets.items()
                    },
                }
            )
        sentinel["status"] = "CATALOG_QUERY_COMPLETE"
    except (OSError, ValueError, KeyError, i09.CorpusBlockedError) as exc:
        sentinel["error"] = f"{type(exc).__name__}: {exc}"

    boundaries = {}
    for source, unit, code in (
        ("FLORIPA_MDT_LEAD", "municipios", 4205407),
        ("PE3D_MDT", "estados", 26),
    ):
        url = f"https://servicodados.ibge.gov.br/api/v3/malhas/{unit}/{code}?formato=application/vnd.geo%2Bjson&qualidade=minima"
        entry = {"url": url, "status": "SOURCE_ACCESS_TECHNICAL_FAILURE"}
        try:
            response = requests.get(url, timeout=15)
            response.raise_for_status()
            entry.update(
                status="BOUNDARY_METADATA",
                geometry=response.json(),
                sha256=digest(response.content),
                etag=response.headers.get("ETag"),
            )
        except (requests.RequestException, ValueError) as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
        boundaries[source] = entry
    return {"sentinel": sentinel, "boundary_metadata": boundaries}


def write_once(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def source_metadata():
    sigsc = "https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf"
    geolab = "https://geolab.faed.udesc.br/index.php/downloads/download-mdt"
    dunes = "https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.032013.32722.1"
    sp = "https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.062020.31983.1"
    floripa = "https://ipuf.pmf.sc.gov.br/pd2021legacy/upload/MAN_PD2021.405b29140a25549099b1617ac0e66dba.pdf"
    pe = "https://www.srhs.pe.gov.br/programas-acoes/pe3d"
    common = {
        "access_date": ACCESS_DATE,
        "horizontal_units": "m",
        "native_grid_orientation": None,
        "raster_nodata": None,
        "nodata_verified": False,
        "reference_seam_risk": "UNKNOWN",
        "horizontal_accuracy_m": None,
        "vertical_accuracy_m": None,
        "native_resolution_m": None,
        "vertical_units": None,
        "vertical_reference": None,
        "vertical_datum_status": "UNRESOLVED",
        "horizontal_crs": None,
        "horizontal_datum": None,
        "license_class": "UNCLEAR",
        "research_license_confirmed": False,
        "lineage_independent_of_fathom": False,
        "native_raster_tile_ids": [],
        "published_download_bytes": None,
    }
    return [
        {**common, **item}
        for item in (
            {
                "id": "SIGSC_MDT",
                "group_id": "SC_STATE_AEROPHOTOGRAMMETRY_2010_2012",
                "publisher": "Governo de Santa Catarina / SIGSC; "
                "distribution SEPLAN / UDESC GeoLab",
                "title": "Modelo Digital do Terreno do Estado de Santa Catarina",
                "region": "Santa Catarina",
                "product_type": "DTM",
                "native_resolution_m": 1,
                "horizontal_crs": "EPSG:31982",
                "horizontal_datum": "SIRGAS 2000",
                "vertical_units": "m",
                "vertical_accuracy_m": 1,
                "acquisition": "2010-01-22 to 2012-07-03; aerial stereo photogrammetry",
                "version": "2016 release; adapted GeoLab distribution 2026",
                "license_notes": "Free access stated; training and redistribution terms "
                "not authenticated.",
                "quality": "Bare earth without vegetation/buildings; vertical accuracy "
                "statistic and water/void/breakline handling unspecified. "
                "GeoLab quantization 0.01 m, not accuracy.",
                "raster_nodata": "Unknown. Historical WCS reports GRAY_INDEX and "
                "radiometric units; this does not establish NoData or prove numeric elevation.",
                "access": "Official sheet selector via authenticated account; GeoTIFF sheets",
                "terrain_regimes": ["low relief", "moderate/steep slopes", "valleys", "coastal"],
                "temporal_risks": [
                    "urban growth",
                    "vegetation",
                    "earthworks",
                    "river/coastal changes",
                ],
                "source_urls": [sigsc, geolab],
                "footprint_kind": "IBGE_STATE_BOUNDARY_PROXY_NOT_TILE_COVERAGE",
            },
            {
                "id": "DUNES_BRA",
                "group_id": "USP_DUNES_ALS_2010",
                "publisher": "USP/FAPESP, Geoid Laser Mapping; OpenTopography",
                "title": "Coastal Dune Fields of Garopaba and Vila Nova",
                "region": "Garopaba and Vila Nova, Santa Catarina",
                "product_type": "POINT_CLOUD",
                "horizontal_crs": "EPSG:32722",
                "horizontal_datum": "WGS84",
                "vertical_reference": "WGS84 ellipsoidal heights",
                "vertical_datum_status": "AUTHENTICATED",
                "vertical_units": "m",
                "acquisition": "2010-10-18; airborne LiDAR, 2.13 points/m² overall",
                "version": "OT.032013.32722.1 / DOI 10.5069/G9DN430Z; 2013 publication",
                "license_notes": "OpenTopography reports no use license.",
                "quality": "LAS ground class 2 present; original study reports "
                "delivery specifications "
                "0.15 m vertical and 0.5 m horizontal at 1 sigma, not independently revalidated.",
                "vertical_accuracy_m": 0.15,
                "horizontal_accuracy_m": 0.5,
                "access": "OpenTopography cloud access/LAZ; "
                "catalog supplies tile index and boundary",
                "terrain_regimes": ["coastal dunes"],
                "temporal_risks": ["documented migrating dunes", "coastal change"],
                "source_urls": [
                    dunes,
                    "https://repositorio.usp.br/bitstreams/32732dce-9fe4-4e6f-b36b-384e4a60e7d3",
                    "https://arxiv.org/html/1910.06186v3",
                    "https://raw.githubusercontent.com/OpenTopography/Data_Catalog_Spatial_Boundaries/main/OpenTopography_Point_Cloud_Lidar/DUNES_BRA.geojson",
                ],
                "footprint_kind": "PUBLISHER_COLLECTION_BOUNDARY",
            },
            {
                "id": "FLORIPA_MDT_LEAD",
                "group_id": "SC_STATE_AEROPHOTOGRAMMETRY_2010_2012",
                "publisher": "Instituto de Pesquisa e Planejamento Urbano de Florianópolis",
                "title": "MDT used for municipal APP delineation",
                "region": "Florianópolis, Santa Catarina",
                "product_type": "DTM",
                "native_resolution_m": 1,
                "horizontal_crs": "EPSG:31982",
                "horizontal_datum": "SIRGAS 2000",
                "acquisition": "Municipal methodology identifies the state SDS 2012 survey",
                "version": "Municipal APP methodology, section 1.1; "
                "exact raster release unverified",
                "license_notes": "Municipal use of state data does not establish "
                "a separate license.",
                "quality": "1×1 m study input; no independent delivery or accuracy authenticated.",
                "access": "Municipal method PDF and GeoPortal; "
                "no independent numerical raster located",
                "terrain_regimes": ["coastal plains", "urban", "hills"],
                "temporal_risks": ["urban growth", "coastal and river changes"],
                "source_urls": [
                    floripa,
                    "https://redeplanejamento.pmf.sc.gov.br/pt-BR/gestao-territorial/geoportal",
                ],
                "footprint_kind": "IBGE_MUNICIPAL_BOUNDARY_PROXY",
            },
            {
                "id": "GEOSAMPA_LIDAR_2017",
                "group_id": "PMSP_LIDAR_2017",
                "publisher": "Prefeitura de São Paulo / SMDU; OpenTopography",
                "title": "Sao Paulo, Brazil Lidar Survey 2017",
                "region": "São Paulo municipality",
                "product_type": "POINT_CLOUD",
                "horizontal_crs": "EPSG:31983",
                "horizontal_datum": "SIRGAS 2000",
                "vertical_reference": "SIRGAS 2000 ellipsoidal heights",
                "vertical_datum_status": "AUTHENTICATED",
                "vertical_units": "m",
                "acquisition": "2017-05-01 to 2017-07-01; airborne LiDAR, 19.49 points/m² overall",
                "version": "OT.062020.31983.1 / DOI 10.5069/G9NV9GD1; OpenTopography 2024",
                "license_class": "OPEN_WITH_ATTRIBUTION",
                "research_license_confirmed": True,
                "license_notes": "Catalog specifies GNU GPLv3; production redistribution requires "
                "separate review of license terms for the delivered objects and derivatives.",
                "quality": "Ground class 2 distinguished from vegetation, buildings and water; "
                "no raster geometry, NoData or DTM processing qualified for this inventory entry.",
                "access": "Catalog, GeoSampa or AWS public LAZ",
                "terrain_regimes": ["urban", "hills", "river valleys"],
                "temporal_risks": ["urban growth", "vegetation", "earthworks"],
                "source_urls": [sp, "https://registry.opendata.aws/pmsp-lidar/"],
                "footprint_kind": "PUBLISHER_COLLECTION_ENVELOPE",
                "envelope": [-46.829420249, -24.0114178318586, -46.3616974866511, -23.353820698105],
                "publisher_area_km2": 1629,
            },
            {
                "id": "PE3D_MDT",
                "group_id": "PERNAMBUCO_PE3D_2014_2016",
                "publisher": "Secretaria de Recursos Hídricos e Saneamento de Pernambuco",
                "title": "Pernambuco Tridimensional – MDT",
                "region": "Pernambuco",
                "product_type": "DTM",
                "horizontal_units": None,
                "acquisition": "Airborne LiDAR/orthophotos; started in 2014, released in 2016",
                "version": "2016 PE3D release; statewide 1:5,000 and selected cities 1:1,000",
                "license_notes": "Public access with account; training and redistribution "
                "terms unverified.",
                "quality": "Publisher describes survey scales, not native pixel spacing or "
                "accuracy of the exact downloadable raster in the retrieved official program page.",
                "access": "State PE3D portal; exact numeric tile specification unverified",
                "terrain_regimes": ["coastal", "river valleys", "inland plateau"],
                "temporal_risks": ["urban growth", "vegetation", "coastal and river changes"],
                "source_urls": [pe, "https://www.pe3d.pe.gov.br/"],
                "footprint_kind": "IBGE_STATE_BOUNDARY_PROXY_NOT_TILE_COVERAGE",
            },
        )
    ]


def resolution_class(size):
    if size is None:
        return "UNKNOWN"
    if size <= 2.5:
        return "EXCELLENT"
    if size <= 5:
        return "GOOD"
    return "ACCEPTABLE" if size <= 10 else "INELIGIBLE"


def source_blockers(source):
    size = source["native_resolution_m"]
    checks = {
        "NATIVE_RASTER_RESOLUTION": size is not None and 0 < size <= 10,
        "BARE_EARTH_TERRAIN": source["product_type"] == "DTM",
        "HORIZONTAL_REFERENCE": bool(source["horizontal_crs"] and source["horizontal_units"]),
        "SOURCE_VERTICAL_DATUM": source["vertical_datum_status"] in {"AUTHENTICATED", "RESOLVABLE"},
        "VERTICAL_UNITS": bool(source["vertical_units"]),
        "NODATA": source["nodata_verified"],
        "REAL_FATHOM_OVERLAP": (source["fathom_intersection_km2"] or 0) > 0,
        "SENTINEL": source["sentinel_feasible"] is True,
        "INDEPENDENT_PROVENANCE": source["lineage_independent_of_fathom"],
        "LICENSE": source["research_license_confirmed"],
        "FATHOM_VERTICAL_COMPATIBILITY": source["vertical_compatibility_verified"],
    }
    return [name for name, passed in checks.items() if not passed]


def geo_shape(document):
    from shapely import make_valid
    from shapely.geometry import shape
    from shapely.ops import unary_union

    if document["type"] == "FeatureCollection":
        return unary_union([geo_shape(feature) for feature in document["features"]])
    geometry = document["geometry"] if document["type"] == "Feature" else document
    return make_valid(shape(geometry))


def geometry_evidence(catalog):
    import gzip

    from shapely.geometry import box

    entries, receipts = {}, {}
    for name, (filename, sha) in GEOMETRY_INPUTS.items():
        path = METADATA / filename
        receipts[filename] = authenticated_file(path, sha)
        data = unlocked(path).read_bytes()
        document = json.loads(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)
        entries[name] = geo_shape(document)
    for name, record in catalog["boundary_metadata"].items():
        if record["status"] == "BOUNDARY_METADATA":
            entries[name] = geo_shape(record["geometry"])
    for source in source_metadata():
        if "envelope" in source:
            entries[source["id"]] = box(*source["envelope"])
    return entries, receipts


def projected(geometry, src, dst):
    from pyproj import Transformer
    from shapely.ops import transform

    return transform(Transformer.from_crs(src, dst, always_xy=True).transform, geometry)


def sentinel_screening(overlap, catalog):
    from shapely.geometry import box, mapping

    if overlap is None or overlap.area == 0:
        return {"status": "NOT_APPLICABLE_NO_POSITIVE_FATHOM_OVERLAP", "feasible": None}
    if catalog["status"] != "CATALOG_QUERY_COMPLETE":
        return {"status": "SOURCE_ACCESS_TECHNICAL_FAILURE", "feasible": None}
    # One geometry-only support-sized probe per intersecting footprint. The area-wide list
    # also records opportunity without constituting split selection or scene mosaicking.
    area = projected(overlap, "EPSG:4326", "EPSG:31982")
    point = area.representative_point()
    x, y = (round(value / 10) * 10 for value in (point.x, point.y))
    window = projected(box(x - 800, y - 800, x + 800, y + 800), "EPSG:31982", "EPSG:4326")
    screen = window.intersection(overlap)
    valid_items = [
        (item, geo_shape(item["geometry"]))
        for item in catalog["items"]
        if item["collection"] == "sentinel-2-l2a"
        and isinstance(item["cloud_cover"], (int, float))
        and item["cloud_cover"] <= 30
        and isinstance(item["datetime"], str)
        and "2026-08-01" <= item["datetime"][:10] <= "2026-08-31"
        and set(item["assets"]) == {"B04", "B03", "B02", "B08"}
    ]
    valid_items.sort(
        key=lambda pair: (
            pair[0]["cloud_cover"],
            pair[0]["datetime"],
            pair[0]["id"],
        )
    )
    overlap_ids = [item["id"] for item, geom in valid_items if geom.intersection(overlap).area > 0]
    candidates = [(item, geom) for item, geom in valid_items if geom.intersection(screen).area > 0]
    selected, fraction = None, None
    if candidates and screen.area > 0:
        item, geom = candidates[0]
        selected = item["id"]
        area_screen = projected(screen, "EPSG:4326", "EPSG:6933").area
        fraction = min(
            1.0, projected(screen.intersection(geom), "EPSG:4326", "EPSG:6933").area / area_screen
        )
    return {
        "status": "FOUR_BAND_CATALOG_GEOMETRY_ONLY" if selected else "NO_FOUR_BAND_ITEM_ON_PROBE",
        "feasible": None if selected else False,
        "intersecting_item_ids": overlap_ids,
        "probe_candidate_ids_in_order": [item["id"] for item, _ in candidates],
        "probe_support_geometry": mapping(window),
        "probe_footprint_covered_fraction": fraction,
        "selected_catalog_id": selected,
        "actual_joint_valid_fraction": None,
        "qualification_note": "Geometry only; frozen 95% joint asset validity is untested. "
        "One geometry probe is not a corpus block or a scene selection for training.",
    }


def overlap_audit(fathom, sources, geometries, catalog):
    from shapely import get_parts
    from shapely.geometry import box, mapping

    f30 = box(*fathom["bounds_wgs84"])
    areas, features = {}, []
    for source in sources:
        name = source["id"]
        geom = geometries.get(name)
        overlap = geom.intersection(f30) if geom is not None else None
        source_area = intersection_area = largest = None
        if geom is not None:
            whole = projected(geom, "EPSG:4326", "EPSG:6933")
            inside = projected(overlap, "EPSG:4326", "EPSG:6933")
            source_area = whole.area / 1e6
            intersection_area = inside.area / 1e6
            largest = max((g.area for g in get_parts(inside)), default=0) / 1e6
            features.append(
                {
                    "type": "Feature",
                    "geometry": mapping(geom),
                    "properties": {
                        "source_id": name,
                        "kind": source["footprint_kind"],
                        "group_id": source["group_id"],
                    },
                }
            )
        spectral = sentinel_screening(overlap, catalog)
        areas[name] = {
            "source_footprint_km2": source_area,
            "fathom_intersection_km2": intersection_area,
            "fathom_intersection_fraction": intersection_area / source_area
            if source_area
            else None,
            "largest_contiguous_overlap_km2_upper_bound": largest,
            "qualified_usable_contiguous_km2": 0,
            "future_grid": {
                "crs_candidate": "EPSG:31982" if intersection_area else None,
                "pixel_size_m": 10,
                "alignment": "North up, anchor on metric CRS origin; metadata-derived grid",
                "extent": "Verified numeric footprint intersected with deployment support, "
                "split buffers and lock exclusions before extraction",
            },
            "sentinel": spectral,
            "role": "UNASSIGNED",
            "eligible_area_km2": 0,
            "leakage": "PEC and historical exclusions must be applied by geometry before "
            "reservation; no roles assigned here. Adjacent tiles or derivatives "
            "are not independent.",
            "split_buffer_m": 2240,
        }
    return areas, {"type": "FeatureCollection", "features": features}


def split_feasibility(groups, method="GEOGRAPHIC_SOURCE_GROUPS"):
    """Evaluate capacity of independently buffered, prequalified groups without assigning roles."""
    require(method == "GEOGRAPHIC_SOURCE_GROUPS", "RANDOM_PATCH_SPLIT_FORBIDDEN")
    from itertools import combinations

    groups = [row for row in groups if row["geographically_isolated"]]
    require(len({row["group_id"] for row in groups}) == len(groups), "DUPLICATE_SOURCE_GROUP")
    train = {row["group_id"] for row in groups if "TRAIN" in row["possible_roles"]}
    dev = {row["group_id"]: row["dev_blocks"] for row in groups if "DEV" in row["possible_roles"]}
    confirm = {
        row["group_id"]: row["confirm_blocks"]
        for row in groups
        if "CONFIRM" in row["possible_roles"]
    }
    contract = read(r0.OUT / "m3_data_requirements.json")["splits"]
    min_train = contract["min_train_groups"]
    min_dev = contract["min_dev_groups"]
    min_confirm = contract["min_confirm_groups"]
    min_blocks = contract["min_blocks_each_of_dev_and_confirm"]
    dev_ok = len(dev) >= min_dev and sum(dev.values()) >= min_blocks
    confirm_ok = len(confirm) >= min_confirm and sum(confirm.values()) >= min_blocks
    simultaneous = False
    if len(groups) >= min_train + min_dev + min_confirm and dev_ok and confirm_ok:
        # Enumerate available CONFIRM groups without writing an assignment. For each, reserve
        # exactly min_train groups and let all remaining DEV-capable groups contribute blocks.
        for held_count in range(min_confirm, len(groups) - min_train - min_dev + 1):
            for held in combinations(confirm, held_count):
                if sum(confirm[key] for key in held) < min_blocks:
                    continue
                remaining_train = train.difference(held)
                for train_ids in combinations(remaining_train, min_train):
                    available_dev = dev.keys() - set(held) - set(train_ids)
                    if (
                        len(available_dev) >= min_dev
                        and sum(dev[key] for key in available_dev) >= min_blocks
                    ):
                        simultaneous = True
                        break
                if simultaneous:
                    break
            if simultaneous:
                break
    return {
        "R1_THREE_GROUP_FLOOR_MET": len(groups) >= 3,
        "TRAIN_FEASIBLE": len(train) >= min_train,
        "DEV_FEASIBLE": dev_ok,
        "CONFIRM_FEASIBLE": confirm_ok,
        "SIMULTANEOUS_R0_SPLIT_FEASIBLE": simultaneous,
        "required_groups_by_role": {"TRAIN": min_train, "DEV": min_dev, "CONFIRM": min_confirm},
        "minimum_blocks_each_of_dev_and_confirm": min_blocks,
        "method": method,
        "final_assignment": None,
    }


def decision_status(fathom_vertical, eligible_count, group_count, split, memory):
    if fathom_vertical not in {"AUTHENTICATED", "RESOLVABLE"}:
        return "BLOCKED_VERTICAL_REFERENCE", "BLOCKED_VERTICAL_REFERENCE", SOURCE_NEXT
    if eligible_count == 0:
        return "BLOCKED_NO_ELIGIBLE_SOURCE", "BLOCKED_NO_ELIGIBLE_SOURCE", SOURCE_NEXT
    if group_count < 3 or not split["SIMULTANEOUS_R0_SPLIT_FEASIBLE"]:
        return (
            "PASS_PARTIAL_BLOCKED_SPLIT_DIVERSITY",
            "PARTIALLY_QUALIFIED_INSUFFICIENT_SPLIT_DIVERSITY",
            SOURCE_NEXT,
        )
    if memory["A1_MEMORY_STATUS"] == "FAIL":
        return "TECHNICAL_FAILURE", "QUALIFIED", MEMORY_NEXT
    if memory["A1_MEMORY_STATUS"] == "PASS" or (
        memory["A1_MEMORY_STATUS"] == "GPU_NOT_AVAILABLE" and memory["cpu_batch1_functional"]
    ):
        return "PASS_QUALIFIED", "QUALIFIED", MATERIALIZE_NEXT
    return "TECHNICAL_FAILURE", "QUALIFIED", MEMORY_NEXT


def storage_audit(sources, areas):
    disk = shutil.disk_usage(FATHOM.anchor)
    estimates = {}
    for source in sources:
        name = source["id"]
        area = areas[name]["fathom_intersection_km2"]
        res = source["native_resolution_m"]
        km2 = areas[name]["source_footprint_km2"]
        windows = int(area / 1.28**2) if area is not None else None
        estimates[name] = {
            "download_bytes": source["published_download_bytes"],
            "native_float32_full_footprint_bytes": int(km2 * 4e6 / res**2)
            if res and km2 is not None
            else None,
            "native_float32_overlap_only_bytes": int(area * 4e6 / res**2)
            if res and area is not None
            else None,
            "t10_float32_overlap_bytes": int(area * 4e4) if area is not None else None,
            "approx_windows_from_area_at_128px_stride_before_masks": windows,
            "future_corpus_payload_bytes_if_paired_dense": (
                windows * 2 * 160**2 * (7 * 4 + 4 + 1) if windows is not None else None
            ),
            "actual_eligible_windows": None,
        }
    return {
        "volume": FATHOM.anchor,
        "free_bytes": disk.free,
        "total_bytes": disk.total,
        "estimates": estimates,
        "assumptions": "Geometry capacity only. Download compression, tile inventory, overviews, "
        "masks, scratch space and Sentinel assets are unpriced. Corpus includes paired float32 "
        "7-channel inputs, float32 target and byte mask per support; "
        "actual design may deduplicate.",
        "training_artifact_budget_bytes": 4 * 50 * A1_COUNT * 4 * 3,
        "training_artifact_assumption": "Conservative 4 candidates × 50 retained epochs × "
        "A1-size FP32 weights and two FP32 Adam moments; excludes metadata/scratch.",
    }


def datum_audit(sources, fathom):
    return {
        "fathom": {
            "status": "UNRESOLVED",
            "vertical_reference": None,
            "reason": "Authenticated local GeoTIFF/PAM and project lineage establish horizontal "
            "CRS and operational scaling only. No delivery manifest binds these bytes to a "
            "product/layer/version, source-tile lineage and vertical reference.",
            "known_grid": fathom,
            "required_authoritative_evidence": [
                "Provider/custodian delivery manifest mapping this SHA-256 to product, version, "
                "layer and native tile identities",
                "Vertical datum/reference surface, height type, units, geoid/version and epoch",
                "Mosaicking/reprojection and any vertical-conversion history",
            ],
            "public_metadata": [
                "https://api-docs.fathom.global/data/overview_layers.html",
                "https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/",
            ],
            "prior_project_audit": "docs/V1_1_S02_REFERENCE_ACQUISITION.md"
            "#5-datum-vertical-do-baseline",
        },
        "sources": {
            row["id"]: {
                "source_vertical_reference": row["vertical_reference"],
                "source_vertical_datum_status": row["vertical_datum_status"],
                "vertical_units": row["vertical_units"],
                "vertical_accuracy_m_reported": row["vertical_accuracy_m"],
                "evidence_urls": row["source_urls"],
                "target_fathom_vertical_reference": None,
                "transformation_needed": None,
                "authority": None,
                "operation": None,
                "grid": None,
                "grid_sha256": None,
                "software_and_version": None,
                "blocker": (
                    "Authenticate exact source datum/height type and Fathom delivery reference."
                    if row["vertical_datum_status"] == "UNRESOLVED"
                    else "Source frame is documented; "
                    "Fathom target frame and operation remain unresolved."
                ),
            }
            for row in sources
        },
        "empirical_offsets_fitted": False,
        "vertical_transforms_applied": 0,
    }


def build_result(inputs, memory, catalog):
    import winreg

    require(
        (memory["width"], memory["blocks"], memory["parameter_count"]) == (264, 20, A1_COUNT),
        "MEMORY_RECEIPT_ARCHITECTURE_MISMATCH",
    )
    status, batch, functional = memory_status(memory["rows"], memory["hardware"]["cuda_available"])
    require(
        (status, batch, functional)
        == (
            memory["A1_MEMORY_STATUS"],
            memory["A1_MAX_TESTED_BATCH_PASS"],
            memory["cpu_batch1_functional"],
        ),
        "MEMORY_RECEIPT_STATUS_MISMATCH",
    )
    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
    ) as key:
        memory["hardware"]["cpu_model"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()

    fathom = fathom_metadata()
    sources = source_metadata()
    geometries, local_receipts = geometry_evidence(catalog)
    inputs.update(local_receipts)
    areas, footprint_index = overlap_audit(fathom, sources, geometries, catalog["sentinel"])
    datum = datum_audit(sources, fathom)
    for source in sources:
        coverage = areas[source["id"]]
        source.update(
            resolution_class=resolution_class(source["native_resolution_m"]),
            fathom_intersection_km2=coverage["fathom_intersection_km2"],
            sentinel_feasible=coverage["sentinel"]["feasible"],
            sentinel_status=coverage["sentinel"]["status"],
            vertical_compatibility_verified=False,
            t10_method=(
                "Strict-valid area-weighted aggregation on exact metric grid after qualification"
                if source["product_type"] == "DTM"
                else "Authoritative ground rasterization contract required before T10"
            ),
        )
        source["blockers"] = source_blockers(source)
        source["eligible"] = not source["blockers"]
        source["status"] = "ELIGIBLE" if source["eligible"] else "SOURCE_INELIGIBLE"
        source["temporal_risk_status"] = "TEMPORAL_MISMATCH_RISK"
        source["licensed_for_production_redistribution"] = None
    eligible = [source for source in sources if source["eligible"]]
    group_ids = sorted({row["group_id"] for row in eligible})
    # There is no vertical compatibility route or authenticated numeric raster coverage
    # in this sealed run, so there are no eligible geometries to assign even provisionally.
    require(not eligible, "UNEXPECTED_ELIGIBLE_SOURCE_IN_BLOCKED_RUN")
    split = split_feasibility([])
    fathom_vertical = datum["fathom"]["status"]
    overall, supervision, next_stage = decision_status(
        fathom_vertical,
        len(eligible),
        len(group_ids),
        split,
        memory,
    )
    decision = {
        **r0.CLOSURE,
        **ISOLATION,
        **split,
        "M3_R1_STATUS": overall,
        "BASELINE_HEAD": HEAD,
        "ORIGIN_TRACKING_HEAD": HEAD,
        "M3_RETRAINING_DESIGN_SHA256": DESIGN_SHA,
        "R2_RESULT_SHA256": r0.R2_SHA,
        "M2_CHECKPOINT_SHA256": r0.M2_SHA,
        "FATHOM_SHA256": FATHOM_SHA,
        "SOURCE_CANDIDATE_COUNT": len(sources),
        "SOURCE_ELIGIBLE_COUNT": len(eligible),
        "INDEPENDENT_ELIGIBLE_SOURCE_GROUP_COUNT": len(group_ids),
        "QUALIFIED_SOURCE_IDS": [row["id"] for row in eligible],
        "VERTICAL_DATUM_STATUS_BY_SOURCE": {
            row["id"]: row["vertical_datum_status"] for row in sources
        },
        "FATHOM_VERTICAL_REFERENCE_STATUS": fathom_vertical,
        "M3_REAL_SUPERVISION": supervision,
        "A1_PARAMETER_COUNT": A1_COUNT,
        **{
            key: memory[key]
            for key in (
                "A1_MEMORY_STATUS",
                "A1_MAX_TESTED_BATCH_PASS",
                "GPU_MEMORY_PROBE_STATUS",
                "SYNTHETIC_MEMORY_PROBE_FORWARDS",
                "SYNTHETIC_OPTIMIZER_STEPS",
            )
        },
        "GPU_TRAINING_HARDWARE_PENDING": not memory["hardware"]["cuda_available"],
        "SAMPLE_ELEVATION_FILES_DOWNLOADED": 0,
        "NEXT_STAGE": next_stage,
    }
    artifacts = {
        "source_inventory.json": {
            "sources": sources,
            "storage": storage_audit(sources, areas),
            "ranking": "Eligible first, then vertical compatibility, DTM, resolution, coverage, "
            "provenance, license and practicality. No eligible list to rank.",
            "elevation_download_receipts": [],
        },
        "qualified_sources.json": {"groups": [], "source_ids": [], "split": split},
        "vertical_datum_audit.json": datum,
        "fathom_sentinel_overlap_audit.json": {
            "fathom": fathom,
            "coverage": areas,
            "catalog": catalog["sentinel"],
            "boundary_metadata": {
                name: {k: v for k, v in row.items() if k != "geometry"}
                for name, row in catalog["boundary_metadata"].items()
            },
            "geometry_method": "Intersect metadata footprints with Fathom bounds in WGS84, "
            "then measure EPSG:6933 equal-area geometry. Boundary proxies are upper-bound screens, "
            "not actual valid pixel/contiguous area. No Fathom or Sentinel array reads.",
            "spectral_contract": {
                "bands": ["B04", "B03", "B02", "B08"],
                "reflectance_scale_once": 0.0001,
                "offset_applied": 0,
                "ndvi": "(nir-red)/(nir+red+1e-6)",
                "clipping": False,
                "actual_joint_valid_fraction_min": 0.95,
            },
        },
        "a1_memory_probe.json": memory,
        "source_footprints.geojson": footprint_index,
    }
    return artifacts, decision


RESULT_MANIFEST = "result_manifest.json"
EXPECTED_RESULT_SHA = "e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65"
ARTIFACT_NAMES = (
    "source_inventory.json",
    "qualified_sources.json",
    "vertical_datum_audit.json",
    "fathom_sentinel_overlap_audit.json",
    "a1_memory_probe.json",
    "source_footprints.geojson",
)


def seal(out, artifacts, decision, inputs):
    require(set(artifacts) == set(ARTIFACT_NAMES), "INCOMPLETE_QUALIFICATION_ARTIFACTS")
    require(out.resolve() == out and not out.exists(), "REFUSE_EXISTING_OR_REDIRECTED_RUN")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as stage:
        run = Path(stage).resolve() / out.name
        run.mkdir()
        for name, payload in artifacts.items():
            write_once(run / name, payload)
        manifest = {
            "schema": "m3_source_qualification_result.v1",
            "artifacts": {name: receipt(run / name) for name in ARTIFACT_NAMES},
            "authenticated_inputs": inputs,
            "decision": decision,
        }
        manifest_bytes = encode(manifest)
        write_once(run / RESULT_MANIFEST, manifest)
        decision = {**decision, "M3_SOURCE_QUALIFICATION_RESULT_SHA256": digest(manifest_bytes)}
        write_once(run / "decision.json", decision)
        run.rename(out)
    return decision


def verify(out, expected_sha, inputs):
    require(unlocked(out).is_dir(), "MISSING_RUN")
    require(
        {path.name for path in out.iterdir()}
        == {*ARTIFACT_NAMES, RESULT_MANIFEST, "decision.json"},
        "UNEXPECTED_ARTIFACT_SET",
    )
    manifest_path = out / RESULT_MANIFEST
    manifest_receipt = authenticated_file(manifest_path, expected_sha)
    manifest = read(manifest_path)
    require(manifest["schema"] == "m3_source_qualification_result.v1", "WRONG_RESULT_SCHEMA")
    require(manifest["authenticated_inputs"] == inputs, "INPUT_RECEIPT_MISMATCH")
    require(set(manifest["artifacts"]) == set(ARTIFACT_NAMES), "MANIFEST_FILE_SET_MISMATCH")
    for name in ARTIFACT_NAMES:
        require(
            receipt(out / name) == manifest["artifacts"][name], f"OUTPUT_RECEIPT_MISMATCH: {name}"
        )
    decision_path = out / "decision.json"
    before = decision_path.stat()
    decision = read(decision_path)
    require(
        decision == {**manifest["decision"], "M3_SOURCE_QUALIFICATION_RESULT_SHA256": expected_sha},
        "DECISION_MISMATCH",
    )
    require(before.st_mtime_ns == decision_path.stat().st_mtime_ns, "DECISION_MTIME_CHANGED")
    require(
        read(out / "source_inventory.json")["elevation_download_receipts"] == [],
        "UNEXPECTED_ELEVATION_SAMPLES_IN_METADATA_ONLY_RUN",
    )
    require(receipt(manifest_path) == manifest_receipt, "RESULT_CHANGED_DURING_VERIFY")
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "DOWNLOADS": 0,
        "WEB_DISCOVERY": 0,
        "MEMORY_PROBES": 0,
        "REAL_MODEL_FORWARDS": 0,
        "REFERENCE_ELEVATION_READS": 0,
        "I15_TARGET_READS": 0,
        "SCIENTIFIC_RECOMPUTATIONS": 0,
        "sealed_file_count": len(ARTIFACT_NAMES) + 2,
        "authenticated_input_file_count": len(inputs),
        "elevation_sample_receipt_count": 0,
        "hash_size_mtime_receipts_match": True,
        "M3_SOURCE_QUALIFICATION_RESULT_SHA256": expected_sha,
        "M3_R1_STATUS": decision["M3_R1_STATUS"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--discover-catalog", action="store_true")
    mode.add_argument("--probe-memory", action="store_true")
    mode.add_argument("--seal", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        design, a1, inputs = authenticate()
        if args.verify:
            for filename, expected in GEOMETRY_INPUTS.values():
                inputs[filename] = authenticated_file(METADATA / filename, expected)
            result = verify(OUT, EXPECTED_RESULT_SHA, inputs)
        else:
            require(not OUT.exists(), "RUN_ALREADY_SEALED")
            if args.discover_catalog:
                require(not PENDING_CATALOG.exists(), "CATALOG_RECEIPT_ALREADY_EXISTS")
                catalog = fetch_catalog()
                write_once(PENDING_CATALOG, catalog)
                result = {"catalog_status": catalog["sentinel"]["status"]}
            elif args.probe_memory:
                require(not PENDING_MEMORY.exists(), "MEMORY_RECEIPT_ALREADY_EXISTS")
                result = memory_probe(a1, design["training"]["optimizer"])
                write_once(PENDING_MEMORY, result)
            else:
                artifacts, decision = build_result(
                    inputs, read(PENDING_MEMORY), read(PENDING_CATALOG)
                )
                result = seal(OUT, artifacts, decision, inputs)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"M3_R1_AUTHENTICATION_OR_EXECUTION_FAILED: {exc}\n")
    print(encode(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
