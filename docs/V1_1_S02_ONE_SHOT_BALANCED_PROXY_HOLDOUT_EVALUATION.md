# S02-I15 — One-shot balanced proxy holdout evaluation

## 1. Objective

One final DEV-selected M2 versus B0; historical M1 secondary only.

## 2. Scientific one-shot rule

Attempt1. No checkpoint reselection, rerun, tuning or training.

## 3. Baseline HEAD

Branch `feature/hydrology-sr-v1.1`; HEAD/origin `bcc8c65f77fb8db69a9333456c87acc20f2f1d72`. No commit or push.

## 4. Frozen candidate authentication

M2 epoch49, step3724, DEV0.3983424814182913. SHA256 `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`; final manifest `692a1741b567c96c94f7b8da2302549d964c01db237efa6fc1ed78ed93357d82`; extension config `5c93e6a6e8820405107f0999267de16c4ff2f0bc6cbd5aceae66113eae61dc42`.

## 5. M1 comparator authentication

SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`. Historical status REJECT_PROXY unchanged.

## 6. Holdout authentication

```json
{
  "multi_source": "75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac",
  "parent_holdout": "4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d",
  "loss": "6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56",
  "fathom_scale": "d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d",
  "membership": "82a11c3b188d84c1a7b3df73a88265b043db88faf324e9cb649eec9b3f95df8f",
  "sentinel": "0336ec01e1354438a57407ea5df02083bf7e8deb8905f48f8c9f82642da8dcdc",
  "shards": "7071ba6c4b13d20f2ebe1669853321e44685f2f03515cab11e132897592cbed4",
  "patches": "ab4022346008b38dd21563da84cb44f4d3a0ad5816ed057c8c3e3dc499d82e78",
  "holdout_manifest": "bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b",
  "reference_lock": "b3d1de04284739e08d727e723c5f29f7ab0a1e9ac28c1ac4f5beef719ae46225"
}
```

## 7. Preflight

READY_FOR_ONE_SHOT=true. Bytes/JSON/checkpoint authentication only; no holdout target decode, forward, B0 calculation or holdout statistics. See preflight_receipt.json and validation_before_open.json.

`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --preflight`

## 8. Irreversible execution receipt

```json
{
  "I15_SCIENTIFIC_ATTEMPT": 1,
  "HOLDOUT_OPEN_TIMESTAMP": {
    "utc": "2026-10-23T13:13:28.474503+00:00",
    "local": "2026-10-23T10:13:28.474503-03:00"
  },
  "CODE_HEAD": "bcc8c65f77fb8db69a9333456c87acc20f2f1d72",
  "M1_CHECKPOINT_SHA256": "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e",
  "M2_CHECKPOINT_SHA256": "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f",
  "EVALUATION_CONFIG_SHA256": "031ce290116d007688cc8a1fb019b4722113a97109064863326942c99bcdeb43",
  "preflight": {
    "path": "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\outputs\\diagnostics\\S02-I15-one-shot-balanced-proxy-holdout\\run01\\preflight_receipt.json",
    "bytes": 2613,
    "sha256": "ae753277056db93125087468787f00aa1115c0095f88f82f6eccb31108b7ae36"
  },
  "HOLDOUT_CANDIDATE_COUNT": 1,
  "holdout_hashes": {
    "multi_source": "75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac",
    "parent_holdout": "4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d",
    "loss": "6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56",
    "fathom_scale": "d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d",
    "membership": "82a11c3b188d84c1a7b3df73a88265b043db88faf324e9cb649eec9b3f95df8f",
    "sentinel": "0336ec01e1354438a57407ea5df02083bf7e8deb8905f48f8c9f82642da8dcdc",
    "shards": "7071ba6c4b13d20f2ebe1669853321e44685f2f03515cab11e132897592cbed4",
    "patches": "ab4022346008b38dd21563da84cb44f4d3a0ad5816ed057c8c3e3dc499d82e78",
    "holdout_manifest": "bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b",
    "reference_lock": "b3d1de04284739e08d727e723c5f29f7ab0a1e9ac28c1ac4f5beef719ae46225"
  },
  "evaluation_code": {
    "path": "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\scripts\\evaluate_sr_proxy_holdout.py",
    "bytes": 52374,
    "sha256": "92f71834d634eb3f20a950b5b1789d72e3b7c05497c73c50088de3f102955c6e"
  },
  "tests": {
    "path": "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\tests\\unit\\test_sr_proxy_holdout_evaluation.py",
    "bytes": 22009,
    "sha256": "43e38c5ed1e212d3b748df6c596016db82be2d79b66bb664550be83cc84c7f1a"
  }
}
```

`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --execute-once`

## 9. Evaluation contract

20 blocks,10 Amapá+10 RS,20 shards,850 patches; equal block weight1/20. Macro RMSE is arithmetic mean of block RMSEs, reusing I10 semantics. Support160/core128/halo16; only valid unique-core pixels. CPU,batch1,eval,no_grad,deterministic algorithms,threads1. Frozen channel order and TRAIN normalization.

## 10. B0/M1/M2 composition

B0=B_proxy. M1/M2=B_proxy+float64(pred_norm)*3.276184347757525. T_native is already meters; no further Fathom scale. I09 normalized_patch reused. Per-patch input hashes are equal; predictions and patch ordering retained on D:.

## 11. Macroblock results

| Block | Group | n_valid | MAE B0 | M1 | M2 | RMSE B0 | M1 | M2 | rel M2/B0 | win | M2-M1 MAE | B0 zero |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| FATHOM_AMAPA:r-0003_c+0001 | FATHOM_AMAPA | 589824 | 1.03592181008 | 1.00959228981 | 0.8965892378 | 1.46675366682 | 1.4217000881 | 1.25381070944 | 0.134501051066 | True | -0.113003052012 | False |
| FATHOM_AMAPA:r+0002_c+0002 | FATHOM_AMAPA | 589824 | 1.45565936904 | 1.37843742642 | 1.44448991182 | 1.96051896829 | 1.85076474922 | 1.94630079982 | 0.00767312563288 | True | 0.066052485405 | False |
| FATHOM_AMAPA:r+0002_c+0001 | FATHOM_AMAPA | 589824 | 2.57452878291 | 1.70195709396 | 1.75103235473 | 3.50728533652 | 2.37238360382 | 2.41597085188 | 0.319862972068 | True | 0.0490752607792 | False |
| FATHOM_AMAPA:r-0002_c+0001 | FATHOM_AMAPA | 589824 | 1.31402486272 | 1.22762212009 | 1.09210528911 | 1.8309711456 | 1.71436576963 | 1.52036357241 | 0.168885368844 | True | -0.135516830985 | False |
| FATHOM_AMAPA:r+0001_c+0001 | FATHOM_AMAPA | 589824 | 1.2818669295 | 0.961504988383 | 1.02969701261 | 1.95849958392 | 1.52239097358 | 1.57804699158 | 0.19672082264 | True | 0.068192024231 | False |
| FATHOM_AMAPA:r-0001_c+0001 | FATHOM_AMAPA | 589824 | 1.56845935364 | 1.3310086512 | 1.35289597845 | 2.1411462673 | 1.82690875553 | 1.86508371217 | 0.13743637965 | True | 0.0218873272537 | False |
| FATHOM_AMAPA:r+0001_c+0000 | FATHOM_AMAPA | 589824 | 1.70230385088 | 1.32759195455 | 1.38720395942 | 2.59854078 | 2.03778535333 | 2.12525901016 | 0.185102025881 | True | 0.0596120048644 | False |
| FATHOM_AMAPA:r+0000_c+0001 | FATHOM_AMAPA | 589824 | 1.71854315263 | 1.17605743135 | 1.25394686261 | 2.45352548527 | 1.74273043637 | 1.83639501499 | 0.270343103871 | True | 0.0778894312626 | False |
| FATHOM_AMAPA:r-0003_c+0000 | FATHOM_AMAPA | 589824 | 1.70664373264 | 1.22001013116 | 1.19390976626 | 2.28112014158 | 1.67457355494 | 1.61458602144 | 0.300434095632 | True | -0.026100364897 | False |
| FATHOM_AMAPA:r-0003_c+0002 | FATHOM_AMAPA | 589824 | 1.31603470276 | 0.836750304936 | 0.877688264425 | 2.02703655744 | 1.26568619544 | 1.29505534438 | 0.333081215423 | True | 0.0409379594889 | False |
| FATHOM_RS:r+0002_c+0004 | FATHOM_RS | 802816 | 0.910301738609 | 0.806944769863 | 0.820366025681 | 1.63871408192 | 1.39119744836 | 1.41907832721 | 0.0987976943389 | True | 0.0134212558186 | False |
| FATHOM_RS:r+0002_c+0000 | FATHOM_RS | 802816 | 0.644018780872 | 0.417618345171 | 0.480840759834 | 1.04822434938 | 0.659601856196 | 0.711672252423 | 0.25337463112 | True | 0.0632224146629 | False |
| FATHOM_RS:r+0000_c+0000 | FATHOM_RS | 802816 | 2.3918849982 | 1.40838680726 | 1.45920896068 | 3.51229248623 | 2.03887136977 | 2.10171363015 | 0.389933478499 | True | 0.0508221534226 | False |
| FATHOM_RS:r+0001_c+0005 | FATHOM_RS | 802816 | 2.64042648965 | 1.8052169778 | 1.8767131651 | 4.239912193 | 2.76711105707 | 2.91011096297 | 0.289238623966 | True | 0.0714961872956 | False |
| FATHOM_RS:r+0001_c+0002 | FATHOM_RS | 802816 | 1.79066960129 | 1.39381183078 | 1.45733024274 | 2.77016071725 | 1.9755840009 | 2.0682012041 | 0.186153469246 | True | 0.0635184119542 | False |
| FATHOM_RS:r+0001_c+0000 | FATHOM_RS | 802816 | 1.1782186069 | 0.757142042441 | 0.811201856644 | 1.85034882994 | 1.16024151997 | 1.21670498205 | 0.31150140399 | True | 0.0540598142025 | False |
| FATHOM_RS:r+0002_c+0001 | FATHOM_RS | 802816 | 0.832701219025 | 0.719209884704 | 0.770833101199 | 1.23439962617 | 1.03331484687 | 1.12416926058 | 0.0742980992606 | True | 0.051623216495 | False |
| FATHOM_RS:r+0000_c+0003 | FATHOM_RS | 802816 | 1.8770225596 | 1.13165925889 | 1.15885594552 | 2.92093018216 | 1.7438812991 | 1.77514224143 | 0.382609473929 | True | 0.0271966866313 | False |
| FATHOM_RS:r+0002_c+0005 | FATHOM_RS | 802816 | 1.49286074289 | 1.09672027656 | 1.13564034095 | 2.62511769193 | 1.74543126863 | 1.8219810945 | 0.239285816609 | True | 0.0389200643887 | False |
| FATHOM_RS:r+0002_c+0003 | FATHOM_RS | 802816 | 1.2186361889 | 0.861714575635 | 0.925209688615 | 1.84819636799 | 1.27525542574 | 1.35298503354 | 0.240782690484 | True | 0.06349511298 | False |

Full precision: macroblock_results.csv, block_results.json.

## 12. Aggregate MAE/RMSE

```json
{
  "macro": {
    "B0": {
      "MAE": 1.5325363736365802,
      "RMSE": 2.2956847229350923
    },
    "M1": {
      "MAE": 1.1284478580477662,
      "RMSE": 1.6609889786294505
    },
    "M2": {
      "MAE": 1.1587879362098767,
      "RMSE": 1.6976315508606141
    }
  },
  "M2_MINUS_B0_MACRO_MAE": -0.3737484374267035,
  "M2_MINUS_M1_MACRO_MAE": 0.030340078162110595,
  "M2_MINUS_M1_MACRO_RMSE": 0.03664257223116363,
  "M2_MINUS_B0_MAE_CI95_LOW": -0.48617880990863754,
  "M2_MINUS_B0_MAE_CI95_HIGH": -0.2664374563362078,
  "M2_MINUS_M1_MAE_CI95_LOW": 0.006379344790664978,
  "M2_MINUS_M1_MAE_CI95_HIGH": 0.05163405714593331
}
```

## 13. Relative improvement

```json
{
  "M2_median": 0.24003425354677688,
  "M1_secondary": {
    "macro": {
      "MAE": 1.1284478580477662,
      "RMSE": 1.6609889786294505
    },
    "role": "SECONDARY_ONLY",
    "historical_status": "REJECT_PROXY",
    "median_relative_MAE_vs_B0": 0.2752486589157504,
    "improved_block_count": 20,
    "improved_block_fraction": 1.0,
    "baseline_zero_pass": true
  }
}
```

## 14. Block-win fraction

```json
{
  "M2_IMPROVED_BLOCK_COUNT": 20,
  "M2_IMPROVED_BLOCK_FRACTION": 1.0,
  "M2_IMPROVED_BLOCK_COUNT_VS_M1": 3
}
```

## 15. Primary bootstrap

```json
{
  "replicates": 10000,
  "seed": 42,
  "bit_generator": "PCG64",
  "strata": "10 Amapa + 10 RS with replacement per replicate",
  "paired": true,
  "CI": "percentile",
  "percentiles": [
    2.5,
    97.5
  ],
  "draw_order": "all Amapa draws then all RS draws; same indices both pairs",
  "indices_sha256": "7f6a72bf505df61d24c8ede933e247990b050769ae5649fe40e3f0e01399feb1",
  "M2_MINUS_B0": {
    "mean": -0.3737484374267034,
    "CI95_LOW": -0.48617880990863754,
    "CI95_HIGH": -0.2664374563362078,
    "role": "PRIMARY"
  },
  "M2_MINUS_M1": {
    "mean": 0.030340078162110512,
    "CI95_LOW": 0.006379344790664978,
    "CI95_HIGH": 0.05163405714593331,
    "role": "SECONDARY_DESCRIPTIVE"
  }
}
```

## 16. Secondary M2-M1 bootstrap

```json
{
  "mean": 0.030340078162110512,
  "CI95_LOW": 0.006379344790664978,
  "CI95_HIGH": 0.05163405714593331,
  "role": "SECONDARY_DESCRIPTIVE"
}
```

Descriptive only. No M1 gate or candidate selection.

## 17. Structural metrics

Frozen science.derived/I10 operators; local_relief maps to local_relief_3x3. Per-block valid-core absolute errors; equal-block aggregation.

| Metric | B0 macro error | M1 macro error | M2 macro error | Relative change | Threshold | Gate |
|---|---:|---:|---:|---:|---:|---|
| slope | 1.63767714222 | 1.33963192913 | 1.35151516232 | -0.17473650484628583 | <=0.02 | PASS |
| roughness | 0.973899832427 | 0.494397496717 | 0.507338706032 | -0.47906479789874973 | <=0.02 | PASS |
| curvature | 0.00208189808707 | 0.00204633745638 | 0.00205738507003 | -0.01177435975199845 | <=0.02 | PASS |
| local_relief_3x3 | 2.11091722016 | 1.65697927025 | 1.67317440739 | -0.20737090426465196 | <=0.02 | PASS |

Full precision: structural_results.csv and decision.json.

## 18. Baseline-zero gate

```json
{
  "M2_PASS": true,
  "M1_secondary_PASS": true,
  "blocks": []
}
```

Exact equality; no epsilon. Median contribution always0 for B0=0; G7 independent.

## 19. Source heterogeneity

| Source | MAE B0 | MAE M1 | MAE M2 | RMSE B0 | RMSE M1 | RMSE M2 | M2-B0 MAE | relative | M2-M1 MAE | wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FATHOM_AMAPA | 1.5673986546798004 | 1.217053239184963 | 1.2279558637240477 | 2.2225397932727526 | 1.7429289479981804 | 1.7450872028258957 | -0.3394427909557527 | -0.21656442663279976 | 0.010902624539084638 | 10 |
| FATHOM_RS | 1.4976740925933598 | 1.0398424769105694 | 1.0896200086957057 | 2.3688296525974333 | 1.5790490092607203 | 1.650175898895333 | -0.4080540838976541 | -0.27245853147601096 | 0.04977753178513633 | 10 |

```json
{
  "FATHOM_AMAPA": {
    "role": "DESCRIPTIVE_ONLY",
    "macro": {
      "B0": {
        "MAE": 1.5673986546798004,
        "RMSE": 2.2225397932727526
      },
      "M1": {
        "MAE": 1.217053239184963,
        "RMSE": 1.7429289479981804
      },
      "M2": {
        "MAE": 1.2279558637240477,
        "RMSE": 1.7450872028258957
      }
    },
    "M2_MINUS_B0_MAE": -0.3394427909557527,
    "M2_MINUS_B0_RELATIVE_MAE": -0.21656442663279976,
    "M2_MINUS_M1_MAE": 0.010902624539084638,
    "M2_MINUS_M1_RMSE": 0.002158254827715256,
    "M2_MINUS_B0_RMSE": -0.47745259044685695,
    "M2_WINS_VS_B0": 10,
    "M2_WIN_FRACTION_VS_B0": 1.0
  },
  "FATHOM_RS": {
    "role": "DESCRIPTIVE_ONLY",
    "macro": {
      "B0": {
        "MAE": 1.4976740925933598,
        "RMSE": 2.3688296525974333
      },
      "M1": {
        "MAE": 1.0398424769105694,
        "RMSE": 1.5790490092607203
      },
      "M2": {
        "MAE": 1.0896200086957057,
        "RMSE": 1.650175898895333
      }
    },
    "M2_MINUS_B0_MAE": -0.4080540838976541,
    "M2_MINUS_B0_RELATIVE_MAE": -0.27245853147601096,
    "M2_MINUS_M1_MAE": 0.04977753178513633,
    "M2_MINUS_M1_RMSE": 0.07112688963461267,
    "M2_MINUS_B0_RMSE": -0.7186537537021003,
    "M2_WINS_VS_B0": 10,
    "M2_WIN_FRACTION_VS_B0": 1.0
  }
}
```

Opposite MAE directions: False. Geography results descriptive only; no geography gates.

## 20. Gate table

| Gate | Observed | Threshold/rule | Result |
|---|---|---|---|
| G1_MACRO_MAE | 1.1587879362098767 | < 1.5325363736365802 | PASS |
| G2_MACRO_RMSE | 1.6976315508606141 | < 2.2956847229350923 | PASS |
| G3_MEDIAN_RELATIVE_MAE | 0.24003425354677688 | >=0.05 | PASS |
| G4_BLOCK_WIN_FRACTION | 1.0 | >=14/20 | PASS |
| G5_BOOTSTRAP_CI | -0.2664374563362078 | CI95 high<=0 | PASS |
| G6_STRUCTURAL | see endpoints | all endpoints<=2% regression | PASS |
| G6 slope | -0.17473650484628583 | <=0.02; exact if zero | PASS |
| G6 roughness | -0.47906479789874973 | <=0.02; exact if zero | PASS |
| G6 curvature | -0.01177435975199845 | <=0.02; exact if zero | PASS |
| G6 local_relief_3x3 | -0.20737090426465196 | <=0.02; exact if zero | PASS |
| G7_BASELINE_ZERO | True | every exact B0 requires exact M2 | PASS |

ALL_FROZEN_GATES_PASS=True.

## 21. Final proxy decision

I15_STATUS=PASS. M2_PROXY_DECISION=ACCEPT_PROXY. Technical validity and scientific acceptance are separate.

## 22. Holdout consumption

```json
{
  "NEW_HOLDOUT_STATUS": "CONSUMED_BY_I15",
  "I15_SCIENTIFIC_ATTEMPT": 1,
  "FIRST_HOLDOUT_EVALUATION_STAGE": "S02-I15",
  "M1_NEW_HOLDOUT_FORWARDS": 850,
  "M2_NEW_HOLDOUT_FORWARDS": 850
}
```

Historical I13C lock untouched; new consumption receipt. Predictions/audit under D:\teste_fathom_SR\S02-I15\run01

## 23. Reference blinding

REFERENCE_VALUES_BLINDED=true; truth lock remains LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION. No PEC band opened. Reference files authenticated only as bytes.

## 24. Production isolation

```json
{
  "OPTIMIZER_STEPS": 0,
  "OLD_EVAL_V2_NEW_FORWARDS": 0,
  "REFERENCE_VALUES_BLINDED": true,
  "REFERENCE_TRUTH_LOCK_STATUS": "LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION",
  "REFERENCE_USED_FOR_PROXY_HOLDOUT_EVALUATION": false,
  "PRODUCTION_CHANGE": false,
  "FATHOM_SCALE_REAPPLIED": false,
  "M1_STATUS": "REJECT_PROXY",
  "MODEL_SCOPE": "EXPERIMENTAL_PROXY_ONLY"
}
```

No API, pipeline, model, stitching or residual-rejection change.

## 25. Validation

```json
{
  "status": "PASS",
  "commands": [
    {
      "command": [
        "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\.venv\\Scripts\\python.exe",
        "-m",
        "ruff",
        "check",
        "scripts",
        "tests/unit",
        "src"
      ],
      "returncode": 0,
      "stdout": "All checks passed!\n",
      "stderr": ""
    },
    {
      "command": [
        "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\.venv\\Scripts\\python.exe",
        "-m",
        "ruff",
        "format",
        "--check",
        "scripts",
        "tests/unit",
        "src"
      ],
      "returncode": 0,
      "stdout": "207 files already formatted\n",
      "stderr": ""
    },
    {
      "command": [
        "git",
        "diff",
        "--check"
      ],
      "returncode": 0,
      "stdout": "",
      "stderr": ""
    },
    {
      "command": [
        "C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\.venv\\Scripts\\python.exe",
        "-m",
        "pytest",
        "-q",
        "--no-cov",
        "--basetemp=C:\\Users\\perrut\\OneDrive\\Documentos\\GitHub\\fabdem_sr_10m_saas_webservice\\.pytest_cache\\i15-validation-soju3zuj",
        "tests/unit/test_sr_retraining_design.py",
        "tests/unit/test_sr_proxy_corpus_build.py",
        "tests/unit/test_sr_proxy_training.py",
        "tests/unit/test_sr_proxy_m1_diagnosis.py",
        "tests/unit/test_sr_proxy_relative_mae_errata.py",
        "tests/unit/test_sr_proxy_m2_loss_design.py",
        "tests/unit/test_sr_new_proxy_holdout.py",
        "tests/unit/test_sr_multisource_holdout_design.py",
        "tests/unit/test_sr_source_acquisition.py",
        "tests/unit/test_sr_balanced_multisource_holdout_build.py",
        "tests/unit/test_sr_proxy_m2_training.py",
        "tests/unit/test_sr_proxy_m2_horizon_extension.py",
        "tests/unit/test_sr_proxy_holdout_evaluation.py",
        "--deselect=tests/unit/test_sr_proxy_m2_training.py::test_baseline_head_and_local_origin",
        "--deselect=tests/unit/test_sr_proxy_m2_horizon_extension.py::test_current_head_and_parent_frozen_metadata"
      ],
      "returncode": 0,
      "stdout": "........................................................................ [ 13%]\n........................................................................ [ 27%]\n........................................................................ [ 41%]\n........................................................................ [ 54%]\n........................................................................ [ 68%]\n........................................................................ [ 82%]\n........................................................................ [ 96%]\n....................                                                     [100%]\n524 passed, 2 deselected in 34.24s\n",
      "stderr": ""
    }
  ],
  "historical_HEAD_tests_deselected": [
    "tests/unit/test_sr_proxy_m2_training.py::test_baseline_head_and_local_origin",
    "tests/unit/test_sr_proxy_m2_horizon_extension.py::test_current_head_and_parent_frozen_metadata"
  ],
  "timestamp": {
    "utc": "2026-10-23T11:32:18.113915+00:00",
    "local": "2026-10-23T08:32:18.113915-03:00"
  }
}
```

Synthetic checks run separately, before preflight:

`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --validate-synthetic`

Final seal authenticates source, output, prediction bytes and mtimes. Read-only verification:

`.venv/Scripts/python.exe scripts/evaluate_sr_proxy_holdout.py --verify`

Verify checks hashes/receipts/decision only; no targets decoded or model forward. Historical helpers unchanged. Two historical HEAD-pin tests excluded; current HEAD authenticated by I15.

## 26. Limitations

Independent balanced proxy evidence only. No real10m, field accuracy, PEC A compliance, hydrological superiority or production readiness established. Source provenance/datum and constant TRAIN channel7 limitations remain. One trajectory; M1 has a different loss/horizon, so comparison cannot isolate the loss effect. Any model adapted with I15 knowledge needs a new independent confirmatory holdout.

## 27. Decision

```json
{
  "I15_STATUS": "PASS",
  "M2_PROXY_DECISION": "ACCEPT_PROXY",
  "ALL_FROZEN_GATES_PASS": true
}
```

## 28. Next stage

S02_I16_REAL_30_TO_10_TRANSFER_AND_HYDROLOGICAL_CONDITIONING. Separate stage; not executed. No retraining or promotion.
