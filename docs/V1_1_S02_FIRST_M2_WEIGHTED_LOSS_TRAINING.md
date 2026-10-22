# S02-I14 — first M2 weighted-loss training and DEV selection

## 1. Objective

I14_STATUS = **PASS**. Train M2 from scratch with the I12 weighted L1 and select exactly one checkpoint using the frozen DEV metric. Experimental proxy only.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD and local origin reference `9f371d5dae1a247ffcc8c541d14e276d9c7ff8a6`. Initial working tree clean. No commit or push. M1 remains REJECT_PROXY, checkpoint SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`; weights used only for byte authentication, never initialization. Protected refs retain `dd292f0060d234f19fc1a9ac9302231aac763d01`.

## 3. Authenticated contracts

I13C_STATUS = PASS;20 macroblocks (10 Amapá +10 RS),20 shards,850 patches. Original holdout lock remains `LOCKED_UNTIL_M2_DEV_SELECTION`. Byte authentication does not deserialize target arrays or expose their statistics.

| Artifact | SHA256 |
| --- | --- |
| multi_source | `75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac` |
| parent_holdout | `4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d` |
| loss | `6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56` |
| fathom_scale | `d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d` |
| membership | `82a11c3b188d84c1a7b3df73a88265b043db88faf324e9cb649eec9b3f95df8f` |
| sentinel | `0336ec01e1354438a57407ea5df02083bf7e8deb8905f48f8c9f82642da8dcdc` |
| shards | `7071ba6c4b13d20f2ebe1669853321e44685f2f03515cab11e132897592cbed4` |
| patches | `ab4022346008b38dd21563da84cb44f4d3a0ad5816ed057c8c3e3dc499d82e78` |
| holdout_manifest | `bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b` |
| reference_lock | `b3d1de04284739e08d727e723c5f29f7ab0a1e9ac28c1ac4f5beef719ae46225` |
| i13c_decision | `c717a6c509dd84e704d42bded7853959198fdc7b48c717655dd77ea62024fc91` |
| holdout_lock | `bd2bf6db7b4f3945e629e562b96e39973ca30ebc563f115be921f401c1c39a51` |
| m1_checkpoint | `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e` |
| legacy_checkpoint | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| I09 split | `e65f087a38d41f5cb42ecd0c6957e4272ffd92fb845aec9c8e6a1025e16aac5c` |
| I09 corpus | `218d667bc0c3ef356e4999bb9484d15bb7c165617dd0ee82bad629919df9e6b4` |
| I09 normalization | `ca2e9a0da340cc95ceabb72c4c7a1828c6a356a6b5ea9c4670711f6399b428eb` |
| I09 training_config | `9b61bbebbacb7b351245a81c2f8b8c32830cad3436c6a197c83d4591140ab646` |
| I09 evaluation_contract | `108dc0165703cee8bc71f57a9510c3a1fdcb2fdffc8a2333705e79bf66aa9e52` |

Pre-training receipt SHA256: `76266d0f0343aa859f313d7d6b1b06828ccb03c9d568664fec7bfc248aba358c`. Config SHA256: `277e883ed0c6eea404c90c6335d21f4f34da9824b04de49b0324c6079c900232`. Complete identities and preservation records are in `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I14-first-m2-weighted-loss-training\run01`.

## 4. Causal intervention

CAUSAL_INTERVENTION = LOSS_ONLY. M1 uniform normalized L1 becomes DOMAIN_BALANCED_WEIGHTED_L1. No tuning after DEV observation. Initialization is a new seeded SMP model; its initial parameter hash exactly matches historical M1 initialization, without loading any M1 state.

## 5. M1 vs M2 config audit

`causal_comparability_audit.json` authenticates all I12 unchanged settings against I09 and historical M1 training contract. Architecture, encoder, channels, initialization, Adam defaults, LR, batch, seeds, epochs, patience, determinism, sampling, normalization, target scale, membership, geometry, channels and input domain are equal. No scheduler, clipping or weight decay added. LOSS_IS_ONLY_CAUSAL_INTERVENTION = true.

## 6. Dataset

| Split | Macroblocks | Patches |
| --- | ---: | ---: |
| TRAIN |35 |1201 |
| DEV |8 |272 |

Authenticated I09 run05 reused, with unique128×128 valid cores in160×160 supports and16-pixel halo. Only TRAIN/DEV shards enter the loader. Every epoch is one pass,76 batches, no drop_last; NumPy default_rng(42+zero_based_epoch) order, identical to M1. EVALv2 metadata may be byte-authenticated; its arrays are never loaded by I14.

## 7. Normalization

TRAIN-only normalization reused without refitting. INPUT_MEAN = `[566.5155061733259, 0.026262427729219013, 0.0304515277243328, 0.02289043526782289, 0.12334811077166262, 0.3144721690738374]`. INPUT_STD = `[404.256456538713, 0.06382048516664957, 0.0632676759101349, 0.061290347588475624, 0.1463944802641172, 0.40450516603415193]`. TARGET_SCALE_M = 3.276184347757525. Float32 normalized residual target and network output; pred_m=float64(pred_norm)*TARGET_SCALE_M. Channel7 remains binary, unstandardized. Channel order: B_proxy, Red, Green, Blue, NIR, NDVI, DEM validity. Sentinel reflectance scale0.0001 once; NDVI=(NIR−Red)/(NIR+Red+1e−6), no clipping. No Gaussian trend or composition change.

## 8. Loss

LOW iff abs(target_m)≤0.1m, including the exact boundary and negative symmetric values. Physical membership is float64(T_native_float32)−float64(B_proxy_float32), carried separately, never inferred from rounded normalized targets. N_VALID_TRAIN=19677184; N_LOW=3933553; N_HIGH=15743631; P_LOW=0.19990426475658304. W_LOW=2.501197263644344; W_HIGH=0.6249252157904361. No batch frequency refit.

Loss=sum(valid_core_weight*abs(pred_norm−target_norm))/sum(valid_core_weight). Reuses I12 `core_weighted_l1`; invalid pixels and halo excluded. Empty valid core batches block. Nonfinite predictions, loss, gradients, parameters or optimizer state block immediately with epoch/batch/input IDs and validity/target-finitude evidence.

## 9. Device/environment

CPU:12th Gen Intel Core i5-12500 (registry); `Intel64 Family 6 Model 151 Stepping 5, GenuineIntel`; logical CPUs=12; physical core count unavailable through the sandbox CIM interface. RAM=33952202752 bytes. Python `3.12.4 (tags/v3.12.4:8e8a4ba, Jun  6 2024, 19:30:16) [MSC v.1940 64 bit (AMD64)]`; torch `2.13.0+cpu`; torchvision `0.28.0`; SMP `0.5.0`; NumPy `2.4.6`; rasterio `1.5.1`. M1 Python/torch/SMP/NumPy versions and deterministic/thread settings authenticated equal. One torch and interop thread; OMP/MKL/OpenBLAS=1; Python, NumPy and torch seed42; deterministic algorithms enabled. Cross-platform bit-exact determinism is not claimed.

## 10. Training config

SMP Unet, ResNet34,7→1, encoder_weights=None, FROM_SCRATCH. Adam lr0.0001, betas(0.9,0.999), eps1e−8, weight_decay0; batch16; CPU; max30; patience5; min_delta0; seed42. Machine-readable config `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I14-first-m2-weighted-loss-training\run01\m2_training_config.json`. Config hash `277e883ed0c6eea404c90c6335d21f4f34da9824b04de49b0324c6079c900232`.

## 11. Training run

Run ID `S02-I14-first-m2-weighted-loss-training/run01`. Large output `D:/teste_fathom_SR/S02-I14/run01/`; checkpoints and logs exclusive-created. Every epoch checkpoint retained, including final epoch. No cleanup. Disk preflight reserved16GiB with 392828432384 bytes free. First optimizer step `2026-10-22T09:02:22.851994-03:00`; explicit receipt distinguishes execution from design.

## 12. Training curve

TRAIN loss below is the mean of weighted per-batch losses, following M1 logging; DEV is equal-macroblock normalized residual MAE. No discarded epochs.

| Epoch | Cumulative steps | TRAIN weighted loss | DEV selection MAE | Strict improvement |
| ---: | ---: | ---: | ---: | --- |
| 1 | 76 | 0.482508385 | 0.510411732 | True |
| 2 | 152 | 0.415214780 | 0.502550786 | True |
| 3 | 228 | 0.404947556 | 0.499599880 | True |
| 4 | 304 | 0.406102917 | 0.492915173 | True |
| 5 | 380 | 0.397371705 | 0.491945845 | True |
| 6 | 456 | 0.412150658 | 0.492122636 | False |
| 7 | 532 | 0.401872129 | 0.491943734 | True |
| 8 | 608 | 0.397004074 | 0.490883225 | True |
| 9 | 684 | 0.405721898 | 0.490446274 | True |
| 10 | 760 | 0.390361010 | 0.489682678 | True |
| 11 | 836 | 0.389488487 | 0.489777172 | False |
| 12 | 912 | 0.391436703 | 0.489740429 | False |
| 13 | 988 | 0.391433925 | 0.489177886 | True |
| 14 | 1064 | 0.393495125 | 0.488395235 | True |
| 15 | 1140 | 0.397995661 | 0.487631654 | True |
| 16 | 1216 | 0.393613854 | 0.487701859 | False |
| 17 | 1292 | 0.391025473 | 0.486223581 | True |
| 18 | 1368 | 0.381067037 | 0.488012674 | False |
| 19 | 1444 | 0.377785860 | 0.489502429 | False |
| 20 | 1520 | 0.372403720 | 0.485506032 | True |
| 21 | 1596 | 0.376522601 | 0.490911215 | False |
| 22 | 1672 | 0.361575787 | 0.488102402 | False |
| 23 | 1748 | 0.359803817 | 0.484617213 | True |
| 24 | 1824 | 0.361774133 | 0.481972656 | True |
| 25 | 1900 | 0.356325080 | 0.473732838 | True |
| 26 | 1976 | 0.359017902 | 0.487291123 | False |
| 27 | 2052 | 0.349635798 | 0.470797143 | True |
| 28 | 2128 | 0.356571893 | 0.472375349 | False |
| 29 | 2204 | 0.346912707 | 0.470341248 | True |
| 30 | 2280 | 0.345046876 | 0.465704745 | True |

## 13. Early stopping

EARLY_STOP_TRIGGERED = False; STOP_EPOCH = 30; OPTIMIZER_STEPS = 2280.

## 14. DEV selection

CHECKPOINT_SELECTION_RULE = EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE. Predict all272 DEV patches; sum absolute normalized residual error and valid unique-core pixels per macroblock, then average the eight block MAEs equally. Exact ties retain earliest epoch. Patch-weighted MAE and domain diagnostics never select or stop training.

## 15. Selected checkpoint

Selected epoch **30**, global step **2280**, DEV normalized macroblock MAE **0.465704744583**.

Checkpoint: `D:\teste_fathom_SR\S02-I14\run01\selected_checkpoint.pt`.

SHA256: `cb418867257317d030798dc88c6238173d6eb04f392fa97874c2dc486921c22d`.

Manifest SHA256: `a4f328929f7ff454366e95da9b050607dc3fa8bc91a9f09cf194facc80e3516b`.

Checkpoint includes model and optimizer states, epoch/global_step, complete config identity, loss/corpus/split/normalization hashes, target scale, architecture and seed. Selected file is byte-copied from its epoch checkpoint and reopened for structure/metadata/finite-state authentication only. All epoch checkpoints remain on D:.

## 16. LOW/HIGH DEV diagnostics

DESCRIPTIVE_ONLY; physical meters; pooled valid DEV pixels. Historical M1 DEV calibration authenticated by its I11 preservation manifest, SHA256 `e021de597c37248125805bca540c80f58494e62150b2ca15bded5d5ba7531e73`; I11 decision also matches the hash frozen in I12. No M1 forward. Domain counts must match before comparison. These diagnostics are computed only after checkpoint selection; no new gate.

| Domain/measurement | Valid pixels | Historical M1 (m) | Selected M2 (m) | M2−M1 (m) |
| --- | ---: | ---: | ---: | ---: |
| LOW | 1019106 | 0.146041044 | 0.085504806 | -0.060536238 |
| HIGH | 3437342 | 1.611123415 | 1.977927841 | +0.366804425 |
| near_zero | 1019106 | 0.145439158 | 0.079769920 | -0.065669238 |
| baseline_zero | 699462 | 0.011358340 | 0.006381293 | -0.004977047 |

## 17. Near-zero/baseline-zero DEV diagnostics

LOW/HIGH rows measure mean abs(pred_m−target_m); near_zero measures mean abs(pred_m) where abs(target_m)≤0.1m; baseline_zero measures mean abs(pred_m) where target_m=0 exactly. These definitions match historical DEV diagnostics. No B0/new-holdout metrics. Values and counts in `selected_DEV_diagnostics.json` after selection.

## 18. Causal interpretation

LOSS_INTERVENTION_DIRECTION = **MIXED**, DESCRIPTIVE_ONLY. Comparison rule recorded before first DEV epoch completed: all four descriptive errors/false corrections decrease→SUPPORTED, none→NOT_SUPPORTED, mixed signs→MIXED. No acceptance/rejection or tuning follows this label. The global DEV selection comparison and local domain outcomes are scientifically distinct; the intervention may trade high-residual reconstruction against identity behavior.

Historical M1 selected DEV score=0.383430227370, authenticated by its I10 preservation manifest and selection receipt SHA256 `55d0f97c76f6965b13a4d6ee80feb4995c37b85a006545464c839ac649b14927`. M2 selected DEV score=0.465704744583, 21.457% higher (worse). LOW MAE and near-zero/exact-zero false corrections improved, while HIGH MAE worsened. No M1 forward was run; no new abort threshold was introduced. Recommendation remains PROCEED_AS_PREREGISTERED for the separate one-shot stage, because no preregistered DEV abort criterion exists.

## 19. Holdout integrity

NEW_HOLDOUT_MODEL_INPUT_READS=0; M1_NEW_HOLDOUT_FORWARDS=0; M2_NEW_HOLDOUT_FORWARDS=0; B0_NEW_HOLDOUT_METRICS=0; OLD_EVAL_V2_NEW_FORWARDS=0; NEW_HOLDOUT_TARGET_STATS_OPENED=false. Holdout file bytes/hashes/mtimes preserved. No new holdout array loader or evaluation stage exists in the I14 script. After selection a separate receipt records M2_DEV_SELECTION_COMPLETE_HOLDOUT_NOT_YET_EVALUATED; original historical lock is never rewritten.

## 20. Reference blinding

REFERENCE_VALUES_BLINDED=true; REFERENCE_TRUTH_LOCK_STATUS=LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION. No elevation bands opened and no reference values used for training, DEV selection or proxy holdout evaluation. Only identities and lock metadata authenticated.

## 21. Production isolation

`models/deepdem_model.ckpt` SHA256 `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` preserved with mtime, as is the historical M1 checkpoint. Production config, API, legacy checkpoint and historical operators unchanged. Experimental proxy only.

## 22. Validation

68 I14 tests passed; pertinent combined suite390 passed (I08/I09/I10/I11/I12/I13/I13A/I13B/I13C plus relative-MAE errata and I14). Initial test attempts encountered sandbox temporary-directory setup errors; rerunning with an explicitly writable repository basetemp passed. Ruff check, format --check and git diff --check passed before training. Tests use synthetic controls and authentic TRAIN/DEV only; no real holdout forward is exercised.

CLI `.venv/Scripts/python.exe scripts/train_sr_proxy_m2.py --verify` passed. External before/after verification checked 857 critical files: all byte hashes and mtimes unchanged. No model forward or log rewrite. Final Ruff check, format --check and git diff --check passed. Receipt: `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I14-first-m2-weighted-loss-training\run01\final_validation_receipt.json`.

Final git status --short (no modified tracked files; no existing helper changed):

```text
?? docs/V1_1_S02_FIRST_M2_WEIGHTED_LOSS_TRAINING.md
?? scripts/train_sr_proxy_m2.py
?? tests/unit/test_sr_proxy_m2_training.py
```

## 23. Limitations

DEV is selection data, not independent acceptance evidence. A single fixed seed/run and loss intervention do not establish generalization, real10m quality, drainage correctness or PEC A compliance. Channel7 was constant one in the empirical TRAIN corpus. Fathom operational scale is frozen, without a new vertical-datum claim. Long CPU training is intentionally preserved. Every result remains part of the record even if worse than M1.

## 24. Decision

```json
{
  "I14_STATUS": "PASS",
  "M2_STATUS": "SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION",
  "CLAIM_SCOPE": "M2_TRAINED_AND_SELECTED_BY_DEV_ONLY",
  "NEXT_STAGE": "S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION",
  "BASELINE_HEAD": "9f371d5dae1a247ffcc8c541d14e276d9c7ff8a6",
  "I13C_STATUS": "PASS",
  "HOLDOUT_LOCK_STATUS_INITIAL": "LOCKED_UNTIL_M2_DEV_SELECTION",
  "M2_INITIALIZATION": "FROM_SCRATCH",
  "ARCHITECTURE": "SMP_UNET_RESNET34_7_TO_1",
  "ENCODER_WEIGHTS": null,
  "DEVICE": "CPU",
  "BATCH_SIZE": 16,
  "OPTIMIZER": "ADAM",
  "LEARNING_RATE": 0.0001,
  "MAX_EPOCHS": 30,
  "PATIENCE": 5,
  "MIN_DELTA": 0,
  "SEED": 42,
  "TRAIN_PATCH_COUNT": 1201,
  "DEV_PATCH_COUNT": 272,
  "TRAIN_MACROBLOCK_COUNT": 35,
  "DEV_MACROBLOCK_COUNT": 8,
  "TARGET_SCALE_M": 3.276184347757525,
  "LOSS": "DOMAIN_BALANCED_WEIGHTED_L1",
  "LOW_THRESHOLD_M": 0.1,
  "W_LOW": 2.501197263644344,
  "W_HIGH": 0.6249252157904361,
  "LOSS_WEIGHTS_RECOMPUTED": false,
  "LOSS_IS_ONLY_CAUSAL_INTERVENTION": true,
  "TRAINING_EXECUTED": true,
  "EPOCHS_EXECUTED": 30,
  "OPTIMIZER_STEPS": 2280,
  "EARLY_STOP_TRIGGERED": false,
  "STOP_EPOCH": 30,
  "SELECTED_EPOCH": 30,
  "SELECTED_GLOBAL_STEP": 2280,
  "BEST_DEV_NORMALIZED_MAE": 0.46570474458317584,
  "CHECKPOINT_SELECTION_RULE": "EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE",
  "M2_TRAINING_CONFIG_SHA256": "277e883ed0c6eea404c90c6335d21f4f34da9824b04de49b0324c6079c900232",
  "M2_SELECTED_CHECKPOINT_SHA256": "cb418867257317d030798dc88c6238173d6eb04f392fa97874c2dc486921c22d",
  "M2_SELECTED_CHECKPOINT_MANIFEST_SHA256": "a4f328929f7ff454366e95da9b050607dc3fa8bc91a9f09cf194facc80e3516b",
  "MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256": "75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac",
  "LOSS_CONTRACT_SHA256": "6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56",
  "BALANCED_PROXY_HOLDOUT_MANIFEST_SHA256": "bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b",
  "M2_HOLDOUT_EVALUATION_RECOMMENDATION": "PROCEED_AS_PREREGISTERED",
  "training_seconds": 9484.468999999925,
  "NEW_HOLDOUT_MODEL_INPUT_READS": 0,
  "NEW_HOLDOUT_READ_FOR_MODEL_INPUT": false,
  "M1_NEW_HOLDOUT_FORWARDS": 0,
  "M2_NEW_HOLDOUT_FORWARDS": 0,
  "B0_NEW_HOLDOUT_METRICS": 0,
  "OLD_EVAL_V2_NEW_FORWARDS": 0,
  "NEW_HOLDOUT_TARGET_STATS_OPENED": false,
  "REFERENCE_VALUES_BLINDED": true,
  "REFERENCE_TRUTH_LOCK_STATUS": "LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION",
  "REFERENCE_USED_FOR_M2_TRAINING": false,
  "REFERENCE_USED_FOR_M2_DEV_SELECTION": false,
  "REFERENCE_USED_FOR_PROXY_HOLDOUT_EVALUATION": false,
  "PRODUCTION_CHANGE": false
}
```

## 25. Next stage

S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION is a separate stage. Recommendation after technically valid training: PROCEED_AS_PREREGISTERED, with no new DEV abort threshold. I15 has not been executed. This stage stops with the DEV-selected, sealed M2 checkpoint pending independent proxy holdout evaluation.
