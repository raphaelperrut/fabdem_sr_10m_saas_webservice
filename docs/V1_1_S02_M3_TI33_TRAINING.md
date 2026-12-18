# M3_C2_TI33 training and consumed regression

TI33 passed the DEV selection rule. Regression uses previously consumed data and cannot establish independent confirmation. No production change.

A fresh C2 initialization matched the original seed-42 state hash. Adam used constant 0.0001, L0 and six paired steps per epoch. Seven stale epochs stopped training at epoch 12 (72 steps). Minimum pooled DEV MAE, then RMSE, selected epoch 5 (step 30) before regression. Pooled B0 → TI33 MAE was 3.398 → 3.357 m and RMSE 4.683 → 4.644 m. G02 MAE rose 1.24%, within 5%.

The 33 × 33 mean uses finite B10 cells on each isolated split. A 16-pixel preprocessing radius plus 42 CNN pixels requires 58 pixels of shared source context. Physical reads stop at split boundaries, the mean uses available cells there and normalized model inputs use zero padding outside. All six original training pairs retain their 128 × 128 supervised cores and 64-pixel displacement. No guard pixels enter the model. Train-only statistics changed only the DEM channel (mean 0.067834 m, SD 7.274336 m). The target remains T10 − B10. The unscaled physical correction is added to B10 without shrinkage.

Subtracting a local mean removes absolute altitude, suppresses broad relief and cancels a planar slope in a complete symmetric window. The network loses these cues even though physical B10 retains them in the output. Asymmetric masks can change the local response.

## Identical paired pixels

MAE / RMSE in metres. PEC assumes metre-valued Z with unknown vertical provenance and void codes. The old C2 DEV predictions were replayed on CUDA. Historical CONFIRM and PEC C2 predictions came from the original cache. S025 uses one quarter of those residuals.

| Domain | B0 | C2 | S025 | TI33 |
|---|---:|---:|---:|---:|
| DEV G01 | 2.916 / 3.944 | 2.797 / 3.876 | 2.840 / 3.889 | 2.785 / 3.844 |
| DEV G02 | 3.880 / 5.320 | 3.852 / 5.272 | 3.871 / 5.306 | 3.928 / 5.326 |
| CONFIRM G01 | 1.955 / 2.501 | 3.591 / 5.091 | 1.833 / 2.388 | 1.882 / 2.472 |
| CONFIRM G02 | 4.799 / 5.889 | 4.578 / 5.684 | 4.432 / 5.500 | 4.485 / 5.537 |
| AP | 3.031 / 4.157 | 331.962 / 332.208 | 80.827 / 80.927 | 2.774 / 3.915 |
| RS | 2.836 / 3.887 | 84.235 / 93.534 | 20.832 / 23.368 | 2.944 / 3.916 |

## TI33 diagnostics

Centering subtracts each product’s mean signed error within a domain for diagnostics only. P is the physical residual. Strip seam and periodicity checks use the complete long axis. Full PEC blocks use both axes.

| Domain | Bias | Centered MAE | Centered RMSE | P mean | P SD | Failed gates |
|---|---:|---:|---:|---:|---:|---|
| DEV G01 | −0.240 | 2.812 | 3.836 | −0.397 | 0.671 | Hydro, LOW, seams, structure |
| DEV G02 | −0.296 | 3.873 | 5.318 | −0.351 | 0.493 | Hydro, LOW, seams, structure, periodicity |
| CONFIRM G01 | +0.627 | 1.782 | 2.392 | −0.430 | 0.724 | Hydro, LOW, seams, structure, periodicity |
| CONFIRM G02 | +1.733 | 4.237 | 5.259 | −0.458 | 0.598 | Hydro, LOW |
| AP | +2.584 | 1.834 | 2.941 | −0.301 | 0.362 | Hydro, LOW, seams, structure |
| RS | −0.360 | 2.899 | 3.899 | −0.693 | 0.865 | Hydro, LOW, seams, structure, periodicity |

**REGRESSION_LIMITATIONS.** The extreme elevation response disappeared. AP improved against B0 while RS regressed. New robust pits increased from 825 to 2,738 in AP and 501 to 1,369 in RS. Both repeated phases were deterministic and phase consistency passed throughout. For ±100, ±400 and ±800 m the largest residual change was 0.00000620 m (limit 0.0001 m). Identical normalized tensors reused the canonical result.

The first preflight stopped at zero steps because a test expected a finite difference at NoData. The corrected test requires preservation of invalid pixels and checks the difference on valid cells. All ten tests passed before training with unchanged geometry and tolerances. Training used local PyTorch 2.12.0+cu126 on the T1000. The exact training source is archived separately from subsequent evaluation code.

Artifacts are in `D:/teste_fathom_SR/S02-I16A-M3-TI33-TRAINING/`. Verify offline with `.venv/Scripts/python.exe scripts/train_sr_m3_ti33.py --verify`.

Checkpoint SHA256 `ec9199789fb7db10ac84d308900d756f967653bbb61c1a7c4c2062e65bb17053`

Result SHA256 `8b31a5d307536fe0de07f783600642d838cf5aef49a7fb70dfc7ab40ba1323e1`

Next stage `S02_I16A_M3_TI33_REGRESSION_REVIEW`.
