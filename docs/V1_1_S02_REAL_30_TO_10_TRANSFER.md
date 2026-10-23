# S02-I16A — Real 30→10 transfer without conditioning

**Decision: FAIL — REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID.** All nine ROIs completed. M2 failed frozen Gate F in 9/9 ROIs and Gate E in 8/9; no nonfinite valid outputs or nodata mismatches. Repeated M2 ocean_core output was exactly identical (max difference 0 m). I15 ACCEPT_PROXY remains historical evidence; no model reselection or conditioning. Next: S02_I16A_TRANSFER_FAILURE_DIAGNOSIS.

## 1. objective

Real Fathom ~30m → bilinear10m → real Sentinel → frozen residual model. No conditioning, retraining, fine tuning, PEC evaluation or promotion.

## 2. baseline

Branch feature/hydrology-sr-v1.1; HEAD/origin `6eb279e20443618d338adeb5fa10d332dc0abb82` authenticated.

## 3. I15 accepted candidate

Historical evidence only: I15 PASS; ACCEPT_PROXY; all G1–G7 passed, 20/20 blocks improved vs B0. No holdout decoded or forwarded again. Historical macro MAE M1=1.1284478580477662, M2=1.1587879362098767. M1 was slightly better there; this does not establish real-transfer superiority.

## 4. checkpoint authentication

M2: `D:\teste_fathom_SR\S02-I14B\run01\selected_checkpoint.pt`; SHA256 `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`.
M1: `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I10-first-proxy-training\run01\selected_checkpoint.pt`; SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`.
LEGACY: `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\models\deepdem_model.ckpt`; SHA256 `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.
M2 epoch49/global_step3724, strict load, eval, no_grad; optimizer steps0.

## 5. real source authentication

`D:\teste_fathom_SR\insumos\mosaico_fathom_30m_3857.tif`; SHA256 `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` authenticated against S01. Invalid raw masked before float32(raw)/100 once, round2 then bilinear; validity nearest. Zero remains valid. Multichunk uses the authenticated unmodified native source window.

## 6. ROI set

Exactly nine S01 selections and final grids, with original bounds/CRS/transforms in roi_manifest.json. Overlapping selections are a technical suite, not independent samples.

## 7. Sentinel contract

M1/M2 reuse I09/I13C complete paginated query, August2026, cloud≤30, sentinel-2-l2a; total sort cloud/date/id; first four-band item. Frozen warp_raw bilinear WarpedVRT, float32×0.0001 once, zero fill per spectral channel, NDVI=(NIR−Red)/(NIR+Red+1e-6), no clipping or SCL. Actual query/item/raw caches retained. Missing assets fail technically. LEGACY replays authenticated S01 real acquisition/tensors to preserve exact current production preprocessing, including its own NDVI convention; no Sentinel reselection for it.

## 8. real transfer adapter

M1 and M2 share byte-identical seven-channel tensors: B_real,Red,Green,Blue,NIR,NDVI,DEM-valid. Frozen six-channel TRAIN mean/std; channel7 unchanged 1/0. CPU deterministic algorithms, one thread, eval/no_grad. No new normalization or calibration. Tile core128/halo16/support≤160; external partial tiles retain exact native shape, as in the frozen production runner; no extra padding.

## 9. B0 composition

Bilinear source on each exact frozen final grid, float64 export retaining float32 base values. No residual and no rounding of interpolated values.

## 10. legacy composition

Current PyTorchModelRunner, cosine tiler, ±50m contribution rejection, local finalizer/Python round2, float32 COG export; current chunk blend/repair/mask/round for multichunk. Frozen S01 input replay. Final comparable wrapper is lossless float64. Legacy residual=exported LEGACY−B0 includes productive quantization/base differences.

## 11. M1 composition

Shared adapter; float64(residual_norm)×3.276184347757525 meters; production cosine contribution safety ±50m; SR=B_real+effective residual. REJECT_PROXY remains historical status, DESCRIPTIVE_COMPARATOR_ONLY.

## 12. M2 composition

Same adapter/composition as M1, only frozen checkpoint differs. Raw predictions retained before rejection. No Gaussian/high-pass reconstruction, new clamp, smoothing or post-training calibration. Final float64 SR preserves composition identity.

## 13. nodata

All seven products per ROI checked for identical CRS/transform/width/height/nodata−9999/masks. Invalid source remains invalid; no model infill. NODATA_MISMATCH_PIXELS=0.

## 14. residual statistics

Per-ROI JSON: mean,mean_abs,std,p01,p05,p50,p95,p99,min,max; fractions abs>0.25,0.5,1,2,5,10,50m. Raw forward observations repeat halos; raw merged and effective unique-grid statistics use different denominators. Rejected contributions logged.

| ROI | model | mean m | mean_abs m | std m | p01 m | p50 m | p99 m | min m | max m |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | LEGACY | 0.01090274 | 0.012641217 | 0.012365042 | -0.029999999 | 0.0099999998 | 0.050000001 | -0.12 | 0.16 |
| ocean_core | M1 | 0.022289978 | 0.045825171 | 0.20727984 | -0.099392535 | -0.0021198804 | 0.9027457 | -1.2014291 | 3.7414094 |
| ocean_core | M2 | 0.0072958081 | 0.023332154 | 0.085436191 | -0.15709642 | 0.0017615339 | 0.41777994 | -2.1807469 | 3.3437236 |
| flat_land | LEGACY | 0.011296862 | 0.013125556 | 0.012518957 | -0.027861061 | 0.011531353 | 0.044878955 | -0.11545873 | 0.15498972 |
| flat_land | M1 | -0.01375288 | 0.12698103 | 0.3389118 | -1.0091284 | -0.013180426 | 0.80862358 | -4.7660298 | 5.981681 |
| flat_land | M2 | -0.0044105975 | 0.079309368 | 0.33604022 | -1.2614531 | 0.0031916475 | 0.87051009 | -5.8555302 | 7.2980715 |
| moderate_slope | LEGACY | 0.014862573 | 0.016871468 | 0.013457329 | -0.026306152 | 0.015136719 | 0.048728638 | -0.13531494 | 0.15612793 |
| moderate_slope | M1 | -0.0013966167 | 0.76664216 | 2.9737648 | -10.65793 | 0.077264947 | 4.2504629 | -33.984398 | 49.981023 |
| moderate_slope | M2 | -0.030352327 | 0.26184458 | 0.45429153 | -1.1231302 | -0.031963026 | 1.7189053 | -4.3917435 | 4.6263802 |
| steep_rough | LEGACY | 0.00813091 | 0.013110791 | 0.017039633 | -0.058580933 | 0.010070801 | 0.048632202 | -0.1628418 | 0.12194824 |
| steep_rough | M1 | 0.30272127 | 1.0226876 | 1.6775052 | -3.0665864 | 0.17300888 | 7.9417516 | -7.1480708 | 15.667974 |
| steep_rough | M2 | 0.38979473 | 0.95855 | 1.5685158 | -2.661119 | 0.20124096 | 5.9837931 | -7.443174 | 18.774577 |
| valley_like | LEGACY | 0.011187213 | 0.012996758 | 0.012393628 | -0.027140293 | 0.01142168 | 0.043552752 | -0.11863518 | 0.15840912 |
| valley_like | M1 | -0.027665248 | 0.27690891 | 0.52786484 | -1.8504779 | -0.0095946627 | 1.5741065 | -5.1657961 | 3.8024769 |
| valley_like | M2 | -0.0021993822 | 0.18241782 | 0.58325061 | -1.8891815 | 0.00010446102 | 1.8376196 | -11.580999 | 9.1285334 |
| historical_positive_extreme | LEGACY | 0.01107626 | 0.012831193 | 0.012436747 | -0.029999999 | 0.0099999998 | 0.050000001 | -0.12278748 | 0.16 |
| historical_positive_extreme | M1 | 0.0050891994 | 0.32147125 | 0.62020081 | -1.9658261 | -0.01112175 | 1.9584874 | -5.0616555 | 5.2318902 |
| historical_positive_extreme | M2 | 0.08307931 | 0.38037833 | 0.84688807 | -2.9699607 | 0.0028423498 | 2.7224638 | -7.6002593 | 5.4578814 |
| historical_south_edge_interior | LEGACY | -0.00030358397 | 0.009281558 | 0.017896643 | -0.047310791 | -0.0014648438 | 0.072143555 | -0.16479492 | 0.11657715 |
| historical_south_edge_interior | M1 | 0.50911456 | 1.1108719 | 2.3447181 | -3.4868857 | 0.2562675 | 10.602989 | -15.002595 | 22.572785 |
| historical_south_edge_interior | M2 | 0.63812295 | 0.93667702 | 2.0690268 | -1.6706687 | 0.22738888 | 10.25678 | -10.140052 | 23.288357 |
| historical_south_edge_boundary | LEGACY | -0.0014849981 | 0.0080943819 | 0.016336788 | -0.049682617 | -0.0015869141 | 0.060058594 | -0.16430664 | 0.15649414 |
| historical_south_edge_boundary | M1 | 0.36718923 | 0.84468401 | 1.6181289 | -2.4262136 | 0.22964917 | 8.5036903 | -11.331762 | 20.305814 |
| historical_south_edge_boundary | M2 | 0.57035709 | 0.83416821 | 1.747003 | -1.5968767 | 0.22187816 | 8.4560133 | -8.4976242 | 24.901086 |
| multichunk_control | LEGACY | 0.014797246 | 0.015181644 | 0.0077170632 | -0.0032348633 | 0.014648438 | 0.040344238 | -0.13391113 | 0.079650879 |
| multichunk_control | M1 | 0.083509226 | 0.43788689 | 0.65087892 | -1.8488728 | 0.077961122 | 1.9493473 | -6.5538513 | 7.045505 |
| multichunk_control | M2 | -0.028406007 | 0.4425607 | 0.87929331 | -2.1812419 | -0.031217986 | 2.4247615 | -10.47242 | 10.11569 |

All requested p05/p95 and threshold fractions, raw forward/merged statistics, safety rejection counts, surface statistics, differences and diagnostics are in the [per-ROI JSON directory](../outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01/). Raw M1/M2 tile predictions and input caches are retained beside the seven products per ROI under `D:/teste_fathom_SR/S02-I16A/run01/`.

## 15. product difference metrics

MAE/RMSE/mean/std/max_abs for M1−B0,M2−B0,LEGACY−B0,M2−M1,M2−LEGACY. Product differences, never truth errors.

| ROI | valid_pixels | LEGACY residual mean_abs | M1 residual mean_abs | M2 residual mean_abs | M2 max_abs residual | M2-B0 MAE | M2-M1 MAE | M2-LEGACY MAE | slope change MAE | roughness change MAE | curvature change MAE | local_relief_3x3 change MAE | pit/downloss | seam | determinism |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 66564 | 0.012641217 | 0.045825171 | 0.023332154 | 3.3437236 | 0.023332154 | 0.049403438 | 0.029106673 | 0.12105121 | 0.030102621 | 0.00068291416 | 0.058373995 | PASS | FAIL | PASS |
| flat_land | 66564 | 0.013125556 | 0.12698103 | 0.079309368 | 7.2980715 | 0.079309368 | 0.14957155 | 0.083169612 | 0.32605087 | 0.040722465 | 0.0017917921 | 0.13853889 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| moderate_slope | 66564 | 0.016871468 | 0.76664216 | 0.26184458 | 4.6263802 | 0.26184458 | 0.81745328 | 0.26586451 | 0.61360167 | 0.084837991 | 0.0027084743 | 0.25923677 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| steep_rough | 66822 | 0.013110791 | 1.0226876 | 0.95855 | 18.774577 | 0.95855 | 0.73763975 | 0.95729623 | 1.9888828 | 0.24710168 | 0.011742281 | 1.071442 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| valley_like | 66564 | 0.012996758 | 0.27690891 | 0.18241782 | 11.580999 | 0.18241782 | 0.26328812 | 0.1860855 | 0.55064757 | 0.053638416 | 0.0032577647 | 0.23861924 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| historical_positive_extreme | 66564 | 0.012831193 | 0.32147125 | 0.38037833 | 7.6002593 | 0.38037833 | 0.26187758 | 0.3825899 | 1.0022274 | 0.11854897 | 0.0051163859 | 0.44811027 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| historical_south_edge_interior | 33282 | 0.009281558 | 1.1108719 | 0.93667702 | 23.288357 | 0.93667702 | 0.92081393 | 0.93785376 | 2.1267569 | 0.11904988 | 0.011502145 | 1.0154075 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| historical_south_edge_boundary | 66564 | 0.0080943819 | 0.84468401 | 0.83416821 | 24.901086 | 0.83416821 | 0.74327243 | 0.83558764 | 2.0136058 | 0.11578835 | 0.01048096 | 0.93784962 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |
| multichunk_control | 515285 | 0.015181644 | 0.43788689 | 0.4425607 | 10.47242 | 0.4425607 | 0.40965167 | 0.44452629 | 1.0927785 | 0.15688355 | 0.0044724184 | 0.4786448 | FAIL | FAIL | NOT_SELECTED_REAL_REPEAT |

## 16. structural metrics

Exact S02 science.derived slope/roughness/curvature/local_relief_3x3 with physical metric basis. Surface statistics and paired change MAE vs B0; no accuracy gate inferred from proxy truth-error criteria. Equal-ROI macro in macro_summary.json.

Equal-ROI descriptive macro summary (each ROI weight 1/9; seam is supported-axis mean within ROI then equal-ROI mean). Structural numbers are changes vs B0, not truth errors. Full surface means and periodicity modes: [macro_summary.json](../outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01/macro_summary.json).

| Model | residual mean_abs m | slope change MAE deg | roughness change MAE m | curvature change MAE 1/m | relief change MAE m | new robust pits mean/ROI | downloss mean/ROI | seam metric m/pixel |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LEGACY | 0.012681619 | 0.017866649 | 0.0018552994 | 0.00018162904 | 0.0077940411 | 0.22222222 | 0.33333333 | 0.025830977 |
| M1 | 0.55043988 | 1.3014432 | 0.16512083 | 0.0069498765 | 0.6374207 | 127.44444 | 127.44444 | 0.92420544 |
| M2 | 0.45547091 | 1.0928447 | 0.10740821 | 0.0057505707 | 0.51624702 | 84.111111 | 84.111111 | 0.8357055 |

## 17. hydrological diagnostics

Exact frozen Gate E paired complete3×3, baseline robust where all8 absolute neighbor differences>0.02m; new robust pits and robust downslope loss must both be0. B0 comparator frozen before results. Existing strict pits/downslope proxies and ambiguous budget reported. No validated routing/fill engine: accumulation/network/depression volume unavailable. Ocean_core is existing deterministic water proxy; variability only. Other ROIs WATERBODY_DIAGNOSTIC=NOT_ASSESSABLE_I16A. No flatten/burn/breach/fill.

| ROI | complete 3x3 | robust baseline cells | ambiguous budget | new robust pits | robust downloss | near-stitching new pits | Gate E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 65536 | 0 | 65536 | 0 | 0 | 0 | PASS |
| flat_land | 65536 | 12451 | 53085 | 20 | 20 | 0 | FAIL |
| moderate_slope | 65536 | 54832 | 10704 | 54 | 54 | 1 | FAIL |
| steep_rough | 65792 | 58978 | 6814 | 52 | 52 | 1 | FAIL |
| valley_like | 65536 | 43444 | 22092 | 51 | 51 | 0 | FAIL |
| historical_positive_extreme | 65536 | 26986 | 38550 | 6 | 6 | 0 | FAIL |
| historical_south_edge_interior | 32512 | 28182 | 4330 | 31 | 31 | 0 | FAIL |
| historical_south_edge_boundary | 65536 | 56297 | 9239 | 44 | 44 | 2 | FAIL |
| multichunk_control | 510765 | 433700 | 77065 | 499 | 499 | 2 | FAIL |

M2 totals across this technical suite: 757 new robust pit cells and 757 robust downslope losses. These sums describe possibly overlapping products; they are not independent geographic event counts. The equal-ROI means above are the macro endpoints. The zero robust denominator at ocean_core means Gate E has no robust baseline cells there; it does not establish hydrological quality.

Existing deterministic ocean proxy, diagnostic only; no flattening:

| ocean_core product | mean m | std m | range m |
| --- | --- | --- | --- |
| B0 | 0 | 0 | 0 |
| LEGACY | 0.01090274 | 0.012365042 | 0.27999999 |
| M1 | 0.022289978 | 0.20727984 | 4.9428385 |
| M2 | 0.0072958081 | 0.085436191 | 5.5244705 |

## 18. seam/periodicity diagnostics

Exact S02 Gate F operators; LEGACY residual is frozen baseline at same boundaries: seam/first differences allowance0.02m, derivative0.04m; individual boundaries and axes checked. PSD linear detrend/Hann/complete transects, 128/160/32/16px amplitude increase≤0.01m. Boundary-vs-interior distributions retained. Association does not prove tile causality. Missing support is not interpreted as PASS.

| ROI | max supported seam metric | max seam increase vs LEGACY | periodicity failed modes | Gate F |
| --- | --- | --- | --- | --- |
| ocean_core | 0.14162611 | 0.12156282 | none among supported | FAIL |
| flat_land | 0.7804491 | 0.76115457 | x/128,x/160,y/128,y/160 | FAIL |
| moderate_slope | 0.81716452 | 0.78349143 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| steep_rough | 2.2968529 | 2.2713248 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| valley_like | 0.52663024 | 0.50691597 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| historical_positive_extreme | 0 | -0.019904447 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| historical_south_edge_interior | 1.4518293 | 1.4080998 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| historical_south_edge_boundary | 4.8570068 | 4.8294734 | x/128,x/160,x/32,x/16,y/128,y/160,y/32,y/16 | FAIL |
| multichunk_control | 1.097009 | 1.073326 | none among supported | FAIL |

Every supported individual boundary, residual-distance bin and derivative check is retained in the ROI JSON. Unsupported chunk-y boundaries and incomplete Fourier transects remain explicitly unavailable. For 258-pixel transects the nearest FFT bin for periods 128 and 160 can coincide; these are descriptive requested modes, not independent detections.

## 19. determinism

Ocean_core M2 run twice on identical inputs; exact output required. Tile processing forward/reverse with frozen canonical accumulation; exact identity required. Reverse accumulation float64 roundoff separately reported. No nine-ROI duplicate run.

## 20. M1 descriptive comparison

Frozen historical REJECT_PROXY comparator only; no candidate selection or checkpoint per ROI. Equal ROI weighting regardless of grid area.

## 21. legacy descriptive comparison

Exact current inference on historical authenticated real stacks, including productive NDVI/rounding/chunk behavior. Acquisition differences and normalization mean comparison cannot isolate checkpoint weights alone.

## 22. reference blinding

REFERENCE_VALUES_BLINDED=true. No Amapá/RS reference elevation band opened; no PEC/RMSE/LE90 against truth. Optional I17 coverage skipped to keep I16A focused.

## 23. production isolation

All preexisting tracked files and production checkpoint hashed before/after. No API/config/default-model changes; no commits/pushes. OPTIMIZER_STEPS=0. Historical evidence and product hashes/mtimes sealed. --verify reads receipts only. Validation commands/results in validation.json: Ruff, format --check, git diff --check, new I16A and pertinent historical tests. No I15 holdout inference. Initial historical hardlink permission errors were rerun unchanged with the required Windows permission.

Validation: **267 tests passed**, including 23 new I16A controls; Ruff, format --check and git diff --check passed. Read-only --verify: **PASS**; all 163 stored input/product/audit files retained identical SHA256 and mtimes; zero forwards/downloads/writes by verify. [Validation receipt](../outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01/validation.json), [verification proof](../outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01/verification_receipt.json).

## 24. limitations

Nine overlapping ROIs in one region; no truth, no true10m/PEC/hydrological superiority/production-readiness claim. Seam and hydrology blockers reuse existing conservative criteria; failure must be diagnosed separately, not silently repaired. Before inference, one evaluator bookkeeping attempt failed on the M1 step-key name (optimizer_steps versus global_step). Its original code/traceback/receipts/report were preserved in bootstrap-failure01; zero forwards and zero transfer products. Only the audit-field reader was corrected; no model or scientific result was repaired.

## 25. decision

```json
{
  "I16A_STATUS": "FAIL",
  "TRANSFER_STATUS": "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID",
  "BASELINE_HEAD": "6eb279e20443618d338adeb5fa10d332dc0abb82",
  "LEGACY_CHECKPOINT_SHA256": "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd",
  "M1_CHECKPOINT_SHA256": "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e",
  "M2_CHECKPOINT_SHA256": "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f",
  "ROI_COUNT": 9,
  "COMPLETED_ROI_COUNT": 9,
  "OPTIMIZER_STEPS": 0,
  "NONFINITE_VALID_OUTPUT_COUNT": 0,
  "NODATA_MISMATCH_PIXELS": 0,
  "DETERMINISM_STATUS": "PASS",
  "STRUCTURAL_STATUS": "DESCRIPTIVE_NO_TRUTH",
  "HYDRO_DIAGNOSTIC_STATUS": "FAIL_FROZEN_GATE_E",
  "SEAM_STATUS": "FAIL_FROZEN_GATE_F",
  "REFERENCE_VALUES_BLINDED": true,
  "PRODUCTION_CHANGE": false,
  "NEXT_STAGE": "S02_I16A_TRANSFER_FAILURE_DIAGNOSIS",
  "M1_HISTORICAL_STATUS": "REJECT_PROXY",
  "M1_ROLE": "DESCRIPTIVE_COMPARATOR_ONLY",
  "M2_SCOPE": "EXPERIMENTAL_PROXY_ACCEPTED_NOT_PRODUCTION",
  "error": null,
  "failure_ROIs": {
    "ocean_core": {
      "hydro": "PASS",
      "seam": "FAIL"
    },
    "flat_land": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "moderate_slope": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "steep_rough": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "valley_like": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "historical_positive_extreme": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "historical_south_edge_interior": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "historical_south_edge_boundary": {
      "hydro": "FAIL",
      "seam": "FAIL"
    },
    "multichunk_control": {
      "hydro": "FAIL",
      "seam": "FAIL"
    }
  }
}
```

## 26. next stage

S02_I16A_TRANSFER_FAILURE_DIAGNOSIS. I16B is not executed automatically.
