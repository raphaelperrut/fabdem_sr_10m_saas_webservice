# S02-I16A-M3 · TI33 L1 training

**REJECT_DEV.** No eligible checkpoint in 19 epochs (114 Adam steps). Epochs
6, 9, 10, 12, 15 and 16 passed the pooled and per-group error rules. None
passed all physical gates. Selection stopped before CONFIRM and PEC evaluation.
PEC vertical provenance remains unresolved. Production is unchanged.

Starting at `44f1d36e853e3d7ab030308a9d62b4a3bc396f95`, the run authenticated
the TI33 review and L0 weights, then reproduced the fresh seed-42 initial state.
The 33×33 masked DEM difference, 42-pixel CNN halo, split memberships,
TRAIN normalization, physical B10 + P, constant Adam rate 0.0001 and 25-epoch
cap were inherited. Seven epochs without a better pooled DEV (MAE, RMSE)
pair triggered early stopping. Selection ranked only epochs passing every gate.

R0 L1 used normalized weighted residual (1), identity (0.25), gradient (0.25),
neighbor order (0.125) and phase (0.25). The auxiliary terms use metres and
frozen TRAIN scales. The implementation matched R0 in value and gradient.
Per-step terms are in `epochs/*.json` and epoch averages in `dev_history.json`.

## DEV diagnostics

Epoch 12 (step 72) had the lowest pooled MAE. Its weights are diagnostic only.
Each strip has 81,920 paired pixels. Errors are in metres. Centering removes
each product's mean error within the strip for diagnosis only.

| Strip | Product | MAE | RMSE | Bias | Centered MAE | Centered RMSE |
|---|---|---:|---:|---:|---:|---:|
| G01 | B0 | 2.9164 | 3.9440 | +0.1563 | 2.8889 | 3.9409 |
| G01 | TI33 L0 | 2.7851 | 3.8438 | −0.2403 | 2.8120 | 3.8363 |
| G01 | TI33 L1 | 2.8384 | 3.8776 | +0.0378 | 2.8326 | 3.8775 |
| G02 | B0 | 3.8800 | 5.3202 | +0.0555 | 3.8888 | 5.3199 |
| G02 | TI33 L0 | 3.9281 | 5.3259 | −0.2958 | 3.8727 | 5.3177 |
| G02 | TI33 L1 | 3.8614 | 5.3173 | +0.2417 | 3.8950 | 5.3118 |

Pooled MAE / RMSE was 3.3982 / 4.6829 for B0, 3.3566 / 4.6443 for L0
and 3.3499 / 4.6535 for L1. L1 improved both errors against B0 in each group.

| Epoch 12 gate | G01 | G02 |
|---|---|---|
| Structure | Fail, curvature | Pass |
| Hydrology | Fail | Fail |
| LOW mean / p95 (m) | Fail, 0.279 / 0.692 | Fail, 0.218 / 0.431 |
| Seams | Fail, all four and joint | Fail, 512 |
| Periodicity, phase, deterministic finite replay | Pass | Pass |
| Vertical invariance, maximum residual change (m) | Pass, 2.86e−6 | Pass, 0 |

Robust pits are counted on target-supported downhill neighborhoods. The last
three columns describe transitions from B0 to L1.

| Strip | B0 | L0 | L1 | New | Persistent | Removed |
|---|---:|---:|---:|---:|---:|---:|
| G01 | 288 | 1984 | 1472 | 1372 | 100 | 188 |
| G02 | 166 | 712 | 747 | 654 | 93 | 73 |

Downslope order losses increased from 2497 to 4435 in G01 and from 1660
to 2336 in G02 against B0. L1 reduced pits relative to L0 only in G01.
No thresholds changed and no further training was attempted.

## Reproduction and verification

The work directory is `D:/teste_fathom_SR/S02-I16A-M3-TI33-L1-TRAINING/`.
The GPU run used `--train` followed by `--finish`. The archived training
source predates the addition of reporting and verification. Verify offline with
`.venv/Scripts/python.exe scripts/train_sr_m3_ti33_l1.py --verify`.
17 tests passed. The original TI33 support test pins the earlier HEAD.
Its assertions were rerun under the authenticated L1 baseline in the new suite.

Diagnostic epoch 12 SHA256 `578f522faf4c8a95560075d6d3b88d42e88f3fb692e901147c24e03d526b4212`

Result SHA256 `6372d6e35e0920b7179baaa18f6f57cfb3a8923c1e96cc15d17d919985cf0742`
