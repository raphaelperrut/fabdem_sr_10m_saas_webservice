# M3 absolute elevation sensitivity

**The frozen C2 residual depends strongly on the absolute elevation of B10.** Changing only this channel reproduced extreme negative corrections in GeoSampa and substantially reduced them on external supports at the training mean. This identifies a causal input effect on the model. It does not establish corrected terrain accuracy.

## Consumed PEC assessment

Both full 640 × 640 windows rejected S025 on structure, hydrology, seams and LOW identity. RS also failed periodicity. Technical determinism and phase checks passed. Raw MAE increased from 3.031 to 80.827 m in AP and from 2.836 to 20.832 m in RS. Removing each product’s mean error separately still raised RMSE from 2.993 to 4.016 m and from 3.872 to 10.633 m respectively. These figures assume metre-valued PEC elevations with unknown vertical realization. The following experiment used no PEC targets.

## Controlled translations

Three 128 × 128 canonical cores per domain use origins 128, 256 and 384 along each consumed CONFIRM strip or along the PEC main diagonal. Inputs retain 16 pixels of halo, clipping to the original domain and normalized zero padding. Offsets affect only valid DEM values including halo. The last column uses a different constant for each support so its valid DEM mean becomes 780.000891 m. All columns show equally weighted mean S025 corrections in metres. Raw C2 corrections are four times these values.

| Domain | −800 | −400 | −100 | 0 | +100 | +400 | +800 | TRAIN mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AP | -178.502 | -131.312 | -95.920 | -84.123 | -72.327 | -36.940 | -0.169 | 0.017 |
| RS | -116.229 | -69.038 | -33.645 | -21.850 | -11.277 | -1.603 | -5.766 | -1.369 |
| G01 | -93.135 | -46.437 | -11.437 | -0.627 | -0.334 | -3.420 | -7.561 | -0.076 |
| G02 | -93.824 | -47.037 | -11.953 | -0.791 | -0.446 | -3.506 | -7.575 | 0.016 |

At −100 m the six external supports had mean signed sensitivity of 0.47156–0.47193 m/m for C2 and about 0.118 m/m for S025. Responses are asymmetric and nonlinear. At TRAIN mean the spatial standard deviation of the S025 change ranged from 0.91 to 1.22 m in AP and 2.29 to 5.53 m in RS. A single offset cannot explain the spatial changes. The diagnostic rule required more than a 50% reduction in absolute mean correction on every external core and a nonzero response to −800 m on every historical core. This is a controlled sensitivity check on sampled supports only.

All 12 zero-shift outputs exactly replayed cached C2. Channel order was B10, red, green, blue, NIR, NDVI, DEM validity. The DEM uses unclipped (metres − 780.000891) / 22.002685. At zero shift the central AP and RS supports averaged −33.84 and −9.40 normalized units. The frozen residual scale is 5.014594 m. Applying 0.25 once after denormalization reproduced the cached PEC correction and SR. No preprocessing discrepancy was detected in the audited path. Replay cannot exclude a shared upstream data error. All 96 forwards were finite. Neither holdout regains blind status.

## Recommended design for retraining

Replace only the network DEM channel with B10 minus its valid-cell mean in a fixed 33 × 33 window centered on each pixel. Keep physical B10 for the skip addition. Compute on a common grid with 16 additional source pixels around the 16-pixel model halo, using identical validity and true-domain boundary rules. This gives shared pixels identical input values across tiles. Never center each tile separately. The window size is a design proposal, untested here.

Artifacts are in `D:/teste_fathom_SR/S02-I16A-M3-ABSOLUTE-ELEVATION-SENSITIVITY/`. Verify with `.venv/Scripts/python.exe scripts/diagnose_sr_m3_absolute_elevation_sensitivity.py --verify`.

PEC SHA256 `53efc5f5dc815db60787ac7ec3d59672e1d099ee8a47359f72dbc7321e3b58cf`

Diagnosis SHA256 `ff63b0625f5cb1055d279920cd31cd23308ea707eecf9690913f7bfa5657e3a8`
