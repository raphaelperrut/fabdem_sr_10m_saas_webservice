# S02-I16A-M3 · Hybrid residual conditioning

**REJECT_DEV · STOP.** One frozen TI33_L0 inference experiment on 163,840
paired GeoSampa DEV pixels using FABDEM V1-2. Fathom remains the operational
priority and was not tested. No training, tuning, deployment or CONFIRM/PEC
evaluation. PEC vertical provenance remains unresolved.

## Fixed experiment

At HEAD `9ee5d43311093cbe76f73a9ff2b9a78903d910af` the L1 rejection,
TI33_L0 weights, normalization, geometry, inputs and runtime were authenticated.
Before DEV, configuration SHA256
`03517335dc5f75ef6ca59fbed85aa4c6cc58aedddadf994eabb177c8d3a3e7d5`
fixed a cubic smoothstep over 0.10–3.00 m of 3×3 B0 relief with mask-normalized
Gaussian smoothing (sigma 1 px, radius 3). This proxy uses no target information.
True LOW uses |T10 − B0| ≤ 0.10 m only for scoring.

After stitching each isolated strip, the pipeline cancels residuals over B0
ponds and drainage terminals plus a one-cell rim. It then cancels residuals in
3×3 neighborhoods of changed terminals, new ties or lost D8 outlet frontiers.
Priority flood supplies diagnostic masks only. No filled elevations enter SR.
This requires shared domain context across tiles. Isolated tile processing
would change the outlet boundary. D8 connectivity here ends at strip edges.

## DEV errors in metres

| Stage | Pooled MAE / RMSE / bias | G01 MAE / RMSE / bias | G02 MAE / RMSE / bias |
|---|---|---|---|
| B0 | 3.3982 / 4.6829 / +0.1059 | 2.9164 / 3.9440 / +0.1563 | 3.8800 / 5.3202 / +0.0555 |
| TI33_L0 | 3.3566 / 4.6443 / −0.2680 | 2.7851 / 3.8438 / −0.2403 | 3.9281 / 5.3259 / −0.2958 |
| + LOW | 3.3732 / 4.6561 / −0.1345 | 2.8388 / 3.8776 / −0.0336 | 3.9075 / 5.3219 / −0.2355 |
| + conditioning | 3.3754 / 4.6575 / −0.0687 | 2.8595 / 3.8898 / +0.0300 | 3.8912 / 5.3155 / −0.1673 |

The network reduced pooled MAE by 0.0416 m. LOW gave back 0.0166 m and
conditioning another 0.0022 m. The hybrid passed pooled error and 5% group
limits, though G02 MAE increased 0.0112 m against B0.

## Hydrology and gates

Robust depression counts are new / persistent / removed relative to B0.
Lost exits count B0-connected pixels no longer reaching any edge under
steepest D8 descent. Exit location and downstream path may change.

| Stage | G01 depressions | G02 depressions | Lost exits G01 / G02 | Downslope losses G01 / G02 |
|---|---|---|---|---|
| B0 | 0 / 288 / 0 | 0 / 166 / 0 | 0 / 0 | 2497 / 1660 |
| TI33_L0 | 1909 / 75 / 213 | 646 / 66 / 100 | 9066 / 9833 | 5377 / 2602 |
| + LOW | 647 / 185 / 103 | 441 / 94 / 72 | 6396 / 7726 | 3587 / 2505 |
| + conditioning | 0 / 288 / 0 | 0 / 166 / 0 | 0 / 0 | 2809 / 1678 |

Conditioning changed 1.7530 / 1.5242 km², averaging 0.368 / 0.394 m absolute
change on affected cells (max 3.138 / 3.666 m). No strict pits or D8 stops
relocated. The saved rasters show no new equal-height adjacent pairs across
all eight directions. Relative to T10, missed exits fell from 6727 / 861 to
6498 / 780. Ponded footprints still expanded by 18 / 17 cells, with new
depths up to 0.192 / 0.131 m. Barrier-free drainage is therefore unproven.

| Frozen gate | G01 | G02 |
|---|---|---|
| Structure | Fail curvature | Fail curvature |
| Hydrology | Fail order, also interior 649 → 730 | Fail order, also interior 373 → 376 |
| LOW mean / p95 m | Fail 0.202 / 0.838 | Fail 0.327 / 0.983 |
| Seams | Fail joint and all four | Fail joint and all four |
| Periodicity | Pass | Fail Y period 160 |
| Phase, finite repeat, vertical invariance | Pass | Pass |

Pooled LOW mean / p95 was 0.257 / 0.925 m against 0.05 / 0.10 m limits.
Maximum residual change under ±100, ±400 and ±800 m shifts was 1.60e−6 m.
No thresholds changed. Nine synthetic tests passed.

Outputs in `D:/teste_fathom_SR/S02-I16A-M3-HYBRID-CONDITIONING/` include
per-strip JSON metrics, grid and bounds, NPZ diagnostic rasters, configuration,
decision and hash manifest. Run offline with
`.venv/Scripts/python.exe scripts/evaluate_sr_m3_hybrid_conditioning.py --verify`.

Result SHA256 `9a26cf3c39f49a9228a747530e56eec47508c2f88c71cb5881b866f342ff2a70`
