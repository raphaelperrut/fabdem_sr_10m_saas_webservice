# S02-I16A-M3-R12 — GeoSampa LAZ adapter and real-group continuation

**M3_R12_STATUS = REJECT_GEOSAMPA_TARGET_COVERAGE**

**GROUP_ELIGIBLE = false; M3_ELIGIBLE_TARGET_GROUP_COUNT = 0.**

All **170 official MDT 2020 LAZ sheets** required by the frozen R11 block
were acquired/authenticated, and real **T10_NATIVE** was built directly
from their terrain points. The preregistered occupancy rule produced
**78,937 valid cells out of 409,600 = 19.271728515625%**, below the required
95%. Execution stopped at that target-coverage gate. No threshold, block,
source list or rasterization method was adjusted after observing support.

This result rejects target coverage under the prescribed R12 adapter. It
does not reject the official MDT terrain semantics, CRS or LAZ delivery.
Vertical conversion, FABDEM sampling and Sentinel acquisition were not
reached. No eligible real group or final input/residual stack was produced.

## Baseline and historical seals

The working tree began clean on `feature/hydrology-sr-v1.1`. HEAD and the
local origin tracking ref were both exactly:

`a88c6e6858833f21cc1e5292c4242cf5939e40a5`.

No fetch, commit or push occurred. R11's sealed result was authenticated:

`a6bf45096683c2b051b37a5409f2969784c0cd9c0fcd76280668f4c9553ad8de`.

R11 remains historically `BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD`; its report,
decision, sources and artifacts were not rewritten. R12 interprets that
failure as **DELIVERY_ADAPTER_CONTRACT_MISMATCH**: observed public LAZ
versus the R11 adapter's expected GeoTIFF. R11's complete sealed input
closure and artifact hash/size/mtime receipts were checked independently
at the R12 HEAD, without bypassing or rewriting old HEAD guards.

The authenticated PMSP certificate, official municipal MDT 2020 identity
and R10/R11 CC BY-SA 4.0 municipal-data license result were reused. No source
strategy, product qualification, licensing investigation or GeoBases work
was reopened. Attribution/share-alike obligations remain recorded;
production/commercial interpretation remains separate.

## Frozen group and grid

| Contract | Exact preserved value |
| --- | --- |
| Intended group | `M3_G01_GEOSAMPA_MDT2020_E326720_N7390300` |
| Block | `E326720_N7390300` |
| CRS | EPSG:31983, SIRGAS2000 / UTM zone 23S |
| Bounds | 326720, 7390300, 333120, 7396700 m |
| Dimensions | 640 × 640 |
| Pixel size | 10 × 10 m |
| Affine | `[10, 0, 326720, 0, -10, 7396700]` |
| Area | 40,960,000 m² = 40.96 km² |
| Source sheets | Exact 170 R11 articulation members |
| Additional support margin | None |
| Frozen FABDEM requirement | `S024W047` |
| Frozen Sentinel item | `S2B_23KLP_20260818_0_L2A` |

R11 block-contract SHA-256:
`9df3cb19eb938daaf15d911f8d7999405ff85d6c0f47b69d0b567989a809e483`.

No new block selection, alternative-block inspection or grid change occurred.
R0/R11's Sentinel rule remains August 2026, at most 30% scene cloud metadata,
stable cloud/datetime/id selection, and one frozen item. It was not redefined
or used to acquire pixels after the target gate failed.

## Existing LAZ inspected first

Before additional scientific downloads, the existing R11 package was
authenticated and its unchanged `MDT_3311-433_1000.laz` member extracted
under the R12 source directory. Open-source readers **laspy 2.7.0** and
**lazrs 0.8.0** were installed into the project virtual environment.

| Probe field | Observed value |
| --- | --- |
| Original ZIP SHA-256 | `ba796c803029a0bb7cd18ce76d0e0edf205c17e6b03561c5acc43fecce91113d` |
| LAZ SHA-256 | `d0f35f99ef6377c923028e0e48d614ec6ab5f960bf18f5875bb5f00c08e093b9` |
| LAZ bytes | 3,272,395 |
| LAS version / point format | 1.2 / 1 |
| Point count | 571,619 |
| XYZ scales | 0.001, 0.001, 0.001 |
| XYZ offsets | 310000, 7340000, 0 |
| XY bounds | 326649.083, 7396633.549, 327207.768, 7397236.380 m |
| Classification histogram | `{8: 571619}` |
| Finite XYZ / finite Z | 571,619 / 571,619 |
| Nonfinite XYZ / Z | 0 / 0 |
| Z min / max, sanity only | 734.362 / 774.593 m |
| Density over file bounding box | 1.6972431603394114 points/m² |

Return-number histogram: `{1:394254, 2:135276, 3:35316, 4:6773}`.
Number-of-returns histogram: `{1:394119, 2:135368, 3:35355, 4:6777}`.
Full WKT, VLR/EVLR information and source linkage are in the probe.

GeoKeys explicitly encode projected CRS **31983**, horizontal unit **9001**
and vertical unit **9001**: metres for both XY and Z. The source VLR says
**`Maregr.Imbituba(SC)-MAPGEO2015`**, directly corroborating the authenticated
certificate's native vertical lineage. Native integer quantization is
decoded once by laspy; physical Z is neither divided by 100 nor rounded.

Terrain semantics pass through **option A**, the provenance-bound official
MDT 2020 product and its terrain-reduced lineage. Classification 8 is recorded
exactly; it is not renamed Ground or treated as class 2. Every included
official MDT point is consumed without a new classification or return filter.
No SMRF, CSF, PMF, ground classification or manual terrain filtering ran.
Z diagnostics did not select files, change the block or tune support rules.

## Acquisition and source authentication

The rasterization contract and download receipt were persisted before the
remaining 169 source downloads. The receipt freezes HEAD, R11 SHA, block,
all IDs/names/URLs, existing/new files, license identity and no-contact rule.
Expected network sizes were unavailable and recorded as null. Only exact
R11-required MDT 2020 packages were requested; no MDS, 2017, municipality-wide
download or source-support expansion occurred.

All 170 LAZ files passed official-product, CRS/metre-unit, finite-coordinate
and frozen-sheet intersection gates. All contain classification 8 and the
same Imbituba/MAPGEO2015 VLR description. Every source has SHA-256, byte size,
mtime, URL, parent archive hash, bounds, CRS/WKT, scales/offsets, point count,
class and return histograms. The first parent ZIP remains unchanged in R11;
the other 169 ZIPs and all 170 unchanged LAZ members remain in R12.

- Total points in the required source files: **109,072,646**.
- Total LAZ member bytes: **607,062,504**.
- Points inside the half-open frozen block: **84,504,506**.

Originals: `D:/teste_fathom_SR/S02-I16A-M3-R12/geosampa/source/`.
HTTP, per-source and stage receipts: the R12 `receipts/` directory.

## Preregistered rasterization and real native target

The frozen algorithm uses an internal **6400 × 6400 1 m support lattice**.
Each cell receives all finite official MDT points inside its half-open XY
extent. An occupied support cell holds their arithmetic mean physical Z.
An empty support cell remains invalid. Points on xmax/ymax are excluded;
xmin/ymin are included. No 0.50 m raster is reconstructed.

Each output 10 m cell covers 100 equal-area support cells. Its target is
the mean of their occupied-cell means, valid only with **at least 95 occupied
support cells**. This weights support areas equally rather than weighting
densely sampled portions more heavily. The explicit R12 LAZ support rule
supersedes the earlier full-area raster-contributor rule for this adapter.

Processing order is sorted articulation ID, native point order and fixed
250,000-point chunks, with float64 sums/means and uint32 support counts.
The output is float64, north up, EPSG:31983. Invalid target cells are NaN.
There is no interpolation, extrapolation, deduplication, gap filling,
FABDEM filling, target centering or fitted offset. The 1 m lattice was
internal only; it was not persisted as a scientific raster.

The following exact-grid outputs are preserved under `geosampa/derived/`:

- `t10_native_imbituba.tif` — actual native physical-height target, metres;
- `t10_native_validity.tif` — binary target support mask;
- `t10_support_occupied_1m_count.tif` — occupied support cells per 10 m cell;
- `t10_support_valid_fraction.tif` — occupied support area fraction;
- `t10_source_point_count.tif` — actual contributing point count per 10 m cell.

Native target SHA-256:
`7d558c88909f9da0980168abf46183b577e3d78da482c913aab3e3b4b9493bce`.

The native manifest binds every LAZ hash, grid-contract hash, rasterization
contract, software versions and all five raster hash/size/mtime receipts.
It records the complete support-count histogram without tuning the threshold.

## First binding gate and preserved partial package

`TARGET_VALID_CELL_COUNT = 78937`

`TARGET_TOTAL_CELL_COUNT = 409600`

`TARGET_VALID_FRACTION = 0.19271728515625`

The required group-level fraction is **at least 0.95**. Therefore the exact
earliest binding status is **REJECT_GEOSAMPA_TARGET_COVERAGE**. Source
acquisition and terrain semantics passed; the public download is no longer
the blocker. No looser occupancy rule, fill or alternative block was tried.

MAPGEO2015 acquisition, EGM2008 evaluation, coordinate-operation resolution,
T10_EGM2008, FABDEM extraction/B10 and Sentinel pixels were **not executed**.
Their manifests explicitly record the earlier target-coverage gate. The
required future transform formula remains `h=H_native+N_MAPGEO2015`, then
`H_EGM2008=h_target-N_EGM2008`, with an operation resolved from actual CRS.
No transformation ID or real geoid correction is claimed. A synthetic sign
test verifies the arithmetic convention without applying it to this target.

The preserved partial package is:
`D:/teste_fathom_SR/S02-I16A-M3-R12/group/M3_G01_GEOSAMPA_MDT2020_E326720_N7390300/`.
Its manifest links all authenticated LAZ and native target/support outputs.
It explicitly marks the group inelegible and final arrays unmaterialized.
There are no fabricated input/EGM2008-target/residual NPZ files or residual
statistics. The native target remains reusable evidence; no scientific
source or completed upstream output was discarded.

## Sealed result and offline verification

Diagnostics:
`outputs/diagnostics/S02-I16A-M3-R12-geosampa-laz-real-group-continuation/run01/`.
All ten requested JSON evidence/contract/manifest/statistics artifacts,
`decision.json` and `result_manifest.json` are present. Unreached stages
are explicitly marked not executed.

`M3_GEOSAMPA_LAZ_REAL_GROUP_RESULT_SHA256 = 61982d9bbd3d368d0cb8d50b5b8ce687c7a09b0a67ad5e3019bbf750f75a775f`.

The result hash binds the canonical manifest, all ten artifact receipts,
the decision and **838** historical/new input receipts, without self-reference.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_geosampa_laz_real_group.py --verify
```

Result: **VERIFY_STATUS=PASS; READ_ONLY=true**. Network requests, LAZ decodes,
extractions and raster recomputations are all **zero**. Verification hashes
compressed source bytes, preserves sizes/mtimes, checks source-to-derived
and contract linkage, exact five-raster grid identity, units, mask/occupancy
identities and the actual coverage decision. It also checks the partial
group manifest. `GROUP_ARRAYS_VERIFIED=false` is explicit because no final
stack exists. Source points are not decoded and T10 is not rebuilt in verify.

The script implements the real acquisition and point-support adapter through
the actual first failed gate. It does not claim completion or validation of
unreached real vertical, FABDEM or Sentinel processing.

## Validation and isolation

**R12: 23 tests passed.** Coverage includes existing R11 member identity,
LAS metadata, finite coordinates, all source-sheet bounds/units, provenance
required for terrain semantics, no invented Ground labels, support means,
95/100 threshold, area weighting, holes, half-open boundaries, determinism,
exact real native grid, vertical arithmetic signs, no fitting/centering,
offline read-only verification and tamper rejection.

Combined R12/R11/R10/R4/R3/R2 isolation validation:
**134 passed, 12 historical exact-HEAD failures**. Eleven failures explicitly
report `WRONG_HEAD`; the R2 CLI wrapper exits for the same reason, confirmed
directly as `M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`. R11's guard
also precedes its four tamper tests at the R12 HEAD. Historical code and
guards were left intact. Detailed output and JUnit XML are preserved in
the diagnostic `validation/` directory, outside the sealed run file set.

Ruff, format checks and `git diff --check` passed for the final changes.
Only the requested R12 script, tests and report are repository changes;
scientific assets stay outside git. No model forward, training or optimizer
step, split assignment, PEC reference elevation read, I15 target read,
M3_CONFIRM scientific read, provider contact or production change occurred.
No G02 search followed. The stopped run requires a separate scientific
decision before any further target-support processing.
