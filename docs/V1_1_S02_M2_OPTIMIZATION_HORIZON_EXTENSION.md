# S02-I14B — M2 optimization-horizon extension

## 1. Objective

I14B_STATUS = **PASS**. Continue the I14 epoch30 trajectory through early stop or absolute epoch50, select one final M2 by DEV, keep holdout closed. Experimental proxy only.

## 2. Adaptive-design disclosure

I14B_DESIGN_TYPE=DEV_INFORMED_PRE_HOLDOUT_ADAPTATION. ADAPTATION_TRIGGER=EPOCH30_WAS_BEST_DEV_AND_TRAINING_HAD_NOT_DEMONSTRATED_CONVERGENCE. This horizon extension was chosen after observing I14 DEV. Horizon50 was not preregistered before I14. HOLDOUT_USED_TO_TRIGGER_EXTENSION=false; REFERENCE_USED_TO_TRIGGER_EXTENSION=false. I14 remains immutable and scientifically valid as its original LOSS_ONLY experiment through epoch30.

## 3. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD/local origin `5fed4c11f944a3069561c5e91a23706117b67792`. Protected main/origin/main/v1.0.0 peeled `dd292f0060d234f19fc1a9ac9302231aac763d01`. Initial tree clean. No commit or push.

## 4. Parent I14 authentication

PARENT_I14_STATUS=PASS. Parent selected epoch30, global_step2280, DEV=0.46570474458317584. Selected checkpoint SHA256 `cb418867257317d030798dc88c6238173d6eb04f392fa97874c2dc486921c22d`; manifest SHA256 `a4f328929f7ff454366e95da9b050607dc3fa8bc91a9f09cf194facc80e3516b`; config SHA256 `277e883ed0c6eea404c90c6335d21f4f34da9824b04de49b0324c6079c900232`. Parent model metadata, history, run seal, source identities, checkpoints and delivery manifest authenticated. The original I14 verify pins the historical HEAD; I14B authenticates the same immutable artifacts directly and separately authenticates the new committed HEAD, without changing the historical helper.

## 5. Reason for extension

OBSERVATION=BEST_DEV_AT_MAX_EPOCH_WITH_LATE_IMPROVEMENT. HYPOTHESIS=M2_WEIGHTED_LOSS_MAY_BE_OPTIMIZATION_HORIZON_LIMITED_AT_30_EPOCHS. No independent holdout or reference evidence informed this decision. No new DEV abort gate.

## 6. Resume-state audit

M2_RESUME_MODE=FULL_TRAINING_STATE_FROM_I14_EPOCH30. A matching SMP Unet ResNet34 7→1 is constructed only to receive every parent tensor with strict loading, including BatchNorm buffers. Missing/unexpected keys, shape/dtype inconsistencies, corrupt/incomplete states block. MODEL_STATE_RESTORED and OPTIMIZER_STATE_RESTORED: `{'MODEL_STATE_RESTORED': True, 'PARENT_MODEL_STATE_RESTORED': True, 'OPTIMIZER_STATE_RESTORED': True, 'model_state_sha256': '2f475edf63e2c2bf0d91dc3b37a173e5d3f49687476619a6a4410a1f1ef29543', 'optimizer_state_sha256': '543ba804b7ac362d5c5dd57480ab78fb0cfdf3b5c36e174fe6922791e252a4e9', 'parameter_states': 140, 'step': 2280, 'param_group_options': {'lr': 0.0001, 'betas': [0.9, 0.999], 'eps': 1e-08, 'weight_decay': 0, 'amsgrad': False, 'maximize': False, 'foreach': None, 'capturable': False, 'differentiable': False, 'fused': None, 'decoupled_weight_decay': False}}`. Canonical tensor/state digests are independent of serialization bytes. Parent metadata retains FROM_SCRATCH as the initialization of the original trajectory, not as the I14B resume mode.

## 7. Optimizer continuity

Adam lr0.0001, betas(0.9,0.999), eps1e−8, weight_decay0. Full load_state_dict restores param groups, every exp_avg, exp_avg_sq and step counter. All group options must equal historical defaults; every state must match its parameter shape, be finite, have step2280 and reproduce the canonical parent optimizer digest. No moment reset, scheduler, clipping, regularization or restart. Synthetic serialization/resume proves the next update is exactly equivalent to uninterrupted Adam on the same batch.

## 8. RNG/stochastic audit

STOCHASTIC_RESUME_DEPENDENCIES=[]. RNG_CHECKPOINT_STATE_REQUIRED=False. Audit hashes forward source for every module class, rejects stochastic modules/functional operations, verifies unchanged torch/Python/NumPy RNG states over a synthetic train-mode batch, then restores every parent tensor to undo audit BatchNorm updates. Frozen loader has no augmentation/transforms/workers. Sampler uses independent default_rng(42+zero_based_epoch). Constructor RNG has no effect after complete restoration. CPU, torch/interop1, OMP/MKL/OpenBLAS1 and deterministic algorithms match I14; recorded environment differences must be empty. No universal cross-platform bit-exact claim.

## 9. Epoch30 DEV reproduction

Before the first extension step, the restored model evaluates only the272 DEV patches /8 blocks using EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE. Tolerance was fixed in source/config at 1e-10 before execution. Result: `{'RESUME_REPRODUCED_EPOCH30_DEV': 0.46570474458317584, 'RESUME_DEV_ABS_DIFF': 0.0, 'tolerance': 1e-10, 'metric': 'EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE', 'blocks': {'r000_c007': {'MAE_norm': 0.3648747044598669, 'n': 327680}, 'r001_c008': {'MAE_norm': 0.0017746775355891057, 'n': 589824}, 'r002_c001': {'MAE_norm': 0.457799025473785, 'n': 589824}, 'r002_c004': {'MAE_norm': 0.7327292442066097, 'n': 589824}, 'r004_c004': {'MAE_norm': 0.7246693653053282, 'n': 589824}, 'r005_c002': {'MAE_norm': 0.39533936211572906, 'n': 589824}, 'r005_c007': {'MAE_norm': 0.6483894882639842, 'n': 589824}, 'r006_c002': {'MAE_norm': 0.40006208930451415, 'n': 589824}}}`. Reproduction mismatch blocks training. No BatchNorm updates or optimizer changes occur in this eval-mode check.

## 10. Unchanged configuration

I14B imports the frozen I14 loader, normalization, physical target metadata, weighted loss, DEV aggregation and diagnostics. TRAIN35/1201; DEV8/272. SMP Unet ResNet34,7→1, encoder_weights=None; batch16, CPU, seed42 policy, target scale3.276184347757525. Same channel order/input domain, support160/core128/halo16, binary channel7. Same TRAIN-only means/stds, no refit. DOMAIN_BALANCED_WEIGHTED_L1, physical LOW iff abs(target_m)≤0.1m; W_LOW=2.501197263644344; W_HIGH=0.6249252157904361; never recomputed. Physical membership uses separate float64(T_native_float32)−float64(B_proxy_float32); normalized targets remain original float32. Same valid-core masking and nonfinite/empty-batch blocking. Existing helpers unchanged.

## 11. Horizon intervention

I14B_INTERVENTION_VS_I14=MAX_OPTIMIZATION_HORIZON_ONLY. The nested training configuration differs only in max_epochs:30→50. Other fields retain their parent identities. Extension config SHA256 `5c93e6a6e8820405107f0999267de16c4ff2f0bc6cbd5aceae66113eae61dc42`. Absolute start31, next global step2281, max50, patience5, min_delta0. Epoch31 uses seed72; epoch50 seed91; sequence never restarts at42. No further horizon extension is automatic.

## 12. Extension training

Run `S02-I14B-m2-horizon-extension/run01`. Large artifacts `D:/teste_fathom_SR/S02-I14B/run01/`; small evidence `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I14B-m2-horizon-extension\run01`. Exclusive-create, no resume-overwrite; failed attempts preserved. All new epoch checkpoints retained. Parent I14 files are never written. First extension optimizer receipt records epoch31/global_step2281 and timestamp after the actual update. Executed 20 new epochs, 1520 new steps; final global_step=3800; extension_seconds=6359.000.

## 13. Training curve31–N

TRAIN is mean of per-batch weighted losses, matching I14 logging; DEV is equal-macroblock normalized residual MAE. No discarded epochs. Parent1–30 remains referenced by its immutable history identity, without rewriting or rounding its scientific values.

| Epoch | Global step | TRAIN weighted loss | DEV score | Best epoch | Stale |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 31 | 2356 | 0.350440490 | 0.462294954326 | 31 | 0 |
| 32 | 2432 | 0.344029565 | 0.455222499113 | 32 | 0 |
| 33 | 2508 | 0.349268195 | 0.452441429636 | 33 | 0 |
| 34 | 2584 | 0.338304850 | 0.452818593906 | 33 | 1 |
| 35 | 2660 | 0.336413728 | 0.445165899578 | 35 | 0 |
| 36 | 2736 | 0.334270883 | 0.445568459803 | 35 | 1 |
| 37 | 2812 | 0.342091031 | 0.445121316811 | 37 | 0 |
| 38 | 2888 | 0.346183354 | 0.439340704978 | 38 | 0 |
| 39 | 2964 | 0.324370734 | 0.423794653385 | 39 | 0 |
| 40 | 3040 | 0.324707728 | 0.426421314703 | 39 | 1 |
| 41 | 3116 | 0.326323271 | 0.428552771537 | 39 | 2 |
| 42 | 3192 | 0.321307998 | 0.419523129916 | 42 | 0 |
| 43 | 3268 | 0.330611112 | 0.429430369607 | 42 | 1 |
| 44 | 3344 | 0.322955499 | 0.422576166263 | 42 | 2 |
| 45 | 3420 | 0.319645359 | 0.415098592840 | 45 | 0 |
| 46 | 3496 | 0.320000391 | 0.418351952058 | 45 | 1 |
| 47 | 3572 | 0.312448486 | 0.409885856443 | 47 | 0 |
| 48 | 3648 | 0.322921951 | 0.406299822827 | 48 | 0 |
| 49 | 3724 | 0.312447339 | 0.398342481418 | 49 | 0 |
| 50 | 3800 | 0.316291540 | 0.408188481091 | 49 | 1 |

## 14. Early stopping

Initial best epoch30/DEV0.46570474458317584, stale0. Strict new_dev<best_dev resets patience. Exact ties retain earliest epoch. Five consecutive failures stop; maximum absolute epoch50. EARLY_STOP_TRIGGERED=False; LAST_EPOCH_EXECUTED=50. No curve-driven intervention. If epoch50 is best, convergence remains NOT_DEMONSTRATED and the run still stops.

## 15. Combined DEV selection

Selection considers parent1–30 plus all extension epochs. `combined_selection_history.json` references the original parent history and the extension history; no parent values are recalculated or overwritten. Initial candidate is parent30. A later candidate wins only with strict improvement. LOW/HIGH/near-zero fields and historical M1 never select the checkpoint.

## 16. Final checkpoint

Selected epoch **49**, global step **3724**, DEV **0.398342481418**. Checkpoint `D:\teste_fathom_SR\S02-I14B\run01\selected_checkpoint.pt`; SHA256 `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`. Manifest SHA256 `692a1741b567c96c94f7b8da2302549d964c01db237efa6fc1ed78ed93357d82`. Exactly one M2 candidate for I15.

Selected file is a byte-for-byte copy of its winning epoch checkpoint, including parent30 if retained. New checkpoints include complete model/Adam state, epoch/global_step, extension config identity, parent checkpoint/manifest hashes, loss/corpus/split/normalization hashes, target scale, architecture and seed policy. Selected serialization is reopened for structural/metadata/finite-state checks.

## 17. DEV LOW/HIGH diagnostics

DESCRIPTIVE_ONLY, valid DEV pixels, physical meters. LOW/HIGH measure abs(pred_m−target_m); near_zero measures abs(pred_m) where abs(target_m)≤0.1m; baseline_zero measures abs(pred_m) where target_m=0. If parent30 wins, reuse authenticated I14 diagnostics. Otherwise run only DEV for the final selected state.

| Domain | Pixels | I14 epoch30 (m) | Final M2 (m) |
| --- | ---: | ---: | ---: |
| LOW | 1019106 | 0.085504806 | 0.119346238 |
| HIGH | 3437342 | 1.977927841 | 1.682353673 |
| near_zero | 1019106 | 0.079769920 | 0.117660794 |
| baseline_zero | 699462 | 0.006381293 | 0.009489200 |

The extension reduced HIGH-domain error but increased LOW-domain error and near-zero/exact-zero false corrections relative to I14 epoch30. These tradeoffs do not change selection or create a gate; the global DEV metric alone determines the candidate.

## 18. Comparison with I14

I14_EPOCH30_DEV=0.46570474458317584; I14B_FINAL_DEV=0.3983424814182913; ABS_CHANGE=-0.06736226316488453; RELATIVE_CHANGE=-0.14464585973925692 (-14.465%). OPTIMIZATION_HORIZON_SIGNAL=SUPPORTED. SUPPORTED iff selected_epoch>30 and DEV strictly improves; NOT_SUPPORTED iff parent30 retained. No MIXED label without a defined conceptual failure.

## 19. Comparison with historical M1

Historical M1 best DEV=0.38343022736950594, reused from frozen I14 reporting. Final M2 minus historical M1 DEV = 0.014912254049; relative change=3.889%. Final extended M2 still has higher (worse) DEV error than historical M1. Descriptive only; M1 remains historically REJECT_PROXY. No M1 forward, retraining or horizon extension. Even if final M2 DEV is worse, no cutoff is invented before the independent one-shot stage.

## 20. Causal limitation

Final differences vs M1: `['LOSS', 'OPTIMIZATION_HORIZON']`. LOSS_ONLY_CAUSAL_ATTRIBUTION_FOR_FINAL_EXTENDED_MODEL=False. A winner after30 differs by both LOSS and OPTIMIZATION_HORIZON, and any gain cannot be attributed exclusively to loss. The historical M1 comparator was not extended. Product-candidate evaluation remains possible, within proxy-only claim scope.

## 21. Holdout integrity

NEW_HOLDOUT_MODEL_INPUT_READS=0; M1_NEW_HOLDOUT_FORWARDS=0; M2_NEW_HOLDOUT_FORWARDS=0; B0_NEW_HOLDOUT_METRICS=0; OLD_EVAL_V2_NEW_FORWARDS=0; NEW_HOLDOUT_TARGET_STATS_OPENED=false. Only byte/hash/mtime/manifest identities are checked; no holdout arrays are decoded into model or metric inputs. I13C locks remain unchanged. A new receipt declares FINAL_M2_DEV_SELECTION_COMPLETE, NEW_HOLDOUT_NOT_YET_EVALUATED and HOLDOUT_CANDIDATE_COUNT=1. Never evaluate both parent and extended M2 to choose on holdout.

## 22. Reference blinding

REFERENCE_VALUES_BLINDED=true. REFERENCE_TRUTH_LOCK_STATUS=LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION. No elevation bands opened and no PEC A values used. Holdout/reference exclusion is inherited without alteration.

## 23. Production isolation

PRODUCTION_CHANGE=false. Legacy `models/deepdem_model.ckpt`, API, production configuration and historical M1 preserved. Every parent I14 and critical I13C artifact has a before/after bytes/hash/mtime snapshot. No cleanup or overwrite of checkpoints. Experimental proxy only.

## 24. Validation

59 I14B unit tests passed. Pertinent I08–I14 plus I14B suite:448 passed,1 deselected. The one deselected legacy I14 test asserts the old literal HEAD9f371d5; that historical test is unchanged and cannot pass at the explicitly requested new baseline5fed4c1. Current HEAD is tested directly by I14B; all other I14 tests run. Synthetic controls cover full Adam continuity and equivalent next update, shuffle seeds72/91, strict earliest selection, stop35, reset, max50, required hashes/config/locks and verify without a model forward. No real holdout inference is tested.

Final Ruff check, format --check, git diff --check and read-only CLI verify passed. Before/after bytes and mtimes preserved across 929 files. Validation receipt `C:\Users\perrut\OneDrive\Documentos\GitHub\fabdem_sr_10m_saas_webservice\outputs\diagnostics\S02-I14B-m2-horizon-extension\run01\final_validation_receipt.json`.

```text
?? docs/V1_1_S02_M2_OPTIMIZATION_HORIZON_EXTENSION.md
?? scripts/extend_sr_proxy_m2_horizon.py
?? tests/unit/test_sr_proxy_m2_horizon_extension.py
```

## 25. Limitations

This is a DEV-informed adaptive extension, not a preregistered horizon50 run. DEV remains selection data; improvement does not establish independent generalization, real10m accuracy, hydrological quality or PEC A compliance. Same empirical channel7 limitation and source/datum uncertainties as I14. One trajectory/seed and an unmatched M1 horizon limit causal attribution. No horizon beyond50 is authorized by this stage.

## 26. Decision

```json
{
  "I14B_STATUS": "PASS",
  "BASELINE_HEAD": "5fed4c11f944a3069561c5e91a23706117b67792",
  "PARENT_I14_STATUS": "PASS",
  "M2_STATUS": "FINAL_DEV_SELECTED_PENDING_INDEPENDENT_PROXY_HOLDOUT_EVALUATION",
  "NEXT_STAGE": "S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION",
  "PARENT_SELECTED_EPOCH": 30,
  "PARENT_GLOBAL_STEP": 2280,
  "PARENT_BEST_DEV_NORMALIZED_MAE": 0.46570474458317584,
  "PARENT_CHECKPOINT_SHA256": "cb418867257317d030798dc88c6238173d6eb04f392fa97874c2dc486921c22d",
  "MODEL_STATE_RESTORED": true,
  "OPTIMIZER_STATE_RESTORED": true,
  "START_EPOCH": 31,
  "MAX_EPOCH": 50,
  "PATIENCE": 5,
  "MIN_DELTA": 0,
  "LEARNING_RATE": 0.0001,
  "BATCH_SIZE": 16,
  "DEVICE": "CPU",
  "M2_HORIZON_EXTENSION_CONFIG_SHA256": "5c93e6a6e8820405107f0999267de16c4ff2f0bc6cbd5aceae66113eae61dc42",
  "EXTENSION_TRAINING_EXECUTED": true,
  "EXTENSION_EPOCHS_EXECUTED": 20,
  "LAST_EPOCH_EXECUTED": 50,
  "EXTENSION_OPTIMIZER_STEPS": 1520,
  "FINAL_GLOBAL_STEP": 3800,
  "EARLY_STOP_TRIGGERED": false,
  "CHECKPOINT_SELECTION_RULE": "EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE",
  "FINAL_SELECTED_EPOCH": 49,
  "FINAL_SELECTED_GLOBAL_STEP": 3724,
  "FINAL_BEST_DEV_NORMALIZED_MAE": 0.3983424814182913,
  "FINAL_SELECTED_CHECKPOINT_SHA256": "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f",
  "M2_FINAL_SELECTED_CHECKPOINT_MANIFEST_SHA256": "692a1741b567c96c94f7b8da2302549d964c01db237efa6fc1ed78ed93357d82",
  "HOLDOUT_CANDIDATE_COUNT": 1,
  "HORIZON_EXTENSION_IMPROVEMENT": "SUPPORTED",
  "OPTIMIZATION_HORIZON_SIGNAL": "SUPPORTED",
  "FINAL_M2_VS_M1_PRIMARY_DESIGN_DIFFERENCES": [
    "LOSS",
    "OPTIMIZATION_HORIZON"
  ],
  "LOSS_ONLY_CAUSAL_ATTRIBUTION_FOR_FINAL_EXTENDED_MODEL": false,
  "ABS_CHANGE": -0.06736226316488453,
  "RELATIVE_CHANGE": -0.14464585973925692,
  "CONVERGENCE_BY_EPOCH50": "NOT_ESTABLISHED",
  "I14B_DESIGN_TYPE": "DEV_INFORMED_PRE_HOLDOUT_ADAPTATION",
  "ADAPTATION_TRIGGER": "EPOCH30_WAS_BEST_DEV_AND_TRAINING_HAD_NOT_DEMONSTRATED_CONVERGENCE",
  "HYPOTHESIS": "M2_WEIGHTED_LOSS_MAY_BE_OPTIMIZATION_HORIZON_LIMITED_AT_30_EPOCHS",
  "I14B_INTERVENTION_VS_I14": "MAX_OPTIMIZATION_HORIZON_ONLY",
  "HOLDOUT_USED_TO_TRIGGER_EXTENSION": false,
  "REFERENCE_USED_TO_TRIGGER_EXTENSION": false,
  "M2_RESUME_MODE": "FULL_TRAINING_STATE_FROM_I14_EPOCH30",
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
  "PRODUCTION_CHANGE": false,
  "extension_seconds": 6359.0,
  "RESUME_REPRODUCED_EPOCH30_DEV": 0.46570474458317584,
  "RESUME_DEV_ABS_DIFF": 0.0,
  "tolerance": 1e-10,
  "metric": "EQUAL_MACROBLOCK_DEV_NORMALIZED_RESIDUAL_MAE",
  "blocks": {
    "r000_c007": {
      "MAE_norm": 0.3648747044598669,
      "n": 327680
    },
    "r001_c008": {
      "MAE_norm": 0.0017746775355891057,
      "n": 589824
    },
    "r002_c001": {
      "MAE_norm": 0.457799025473785,
      "n": 589824
    },
    "r002_c004": {
      "MAE_norm": 0.7327292442066097,
      "n": 589824
    },
    "r004_c004": {
      "MAE_norm": 0.7246693653053282,
      "n": 589824
    },
    "r005_c002": {
      "MAE_norm": 0.39533936211572906,
      "n": 589824
    },
    "r005_c007": {
      "MAE_norm": 0.6483894882639842,
      "n": 589824
    },
    "r006_c002": {
      "MAE_norm": 0.40006208930451415,
      "n": 589824
    }
  }
}
```

## 27. Next stage

S02_I15_ONE_SHOT_BALANCED_PROXY_HOLDOUT_EVALUATION remains separate and has not run. Exactly one final M2 is eligible for future independent evaluation after a technically valid DEV selection. No automatic holdout execution or further training extension.
