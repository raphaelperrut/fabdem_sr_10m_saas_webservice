# S02-I16A-M3-R13 — GeoSampa TIN rasterization remediation

**M3_R13_STATUS = REJECT_GEOSAMPA_TIN_SUPPORT**

**GROUP_ELIGIBLE = false; M3_ELIGIBLE_TARGET_GROUP_COUNT = 0.**

The single preregistered constrained Delaunay adapter was executed on the
unchanged real block. It produced **295,753 valid 10 m cells out of 409,600**:
**72.205322265625%**, below the unchanged **95%** group-level requirement.
The first binding gate is therefore TIN surface support. Execution stopped
before geoid-model acquisition, vertical conversion, FABDEM materialization
or Sentinel pixel acquisition. No third adapter, alternative block, edge
threshold or fill was attempted.

The corrected native target, support masks, deduplication and TIN diagnostics
are preserved. Their existence does not make the group eligible. The frozen
next-stage identifier is `S02_I16A_M3_TARGET_SOURCE_STRATEGY_REASSESSMENT`;
that reassessment was not started automatically.

## Baseline and immutable historical evidence

The working tree began clean on `feature/hydrology-sr-v1.1`. HEAD and the
local origin tracking ref were exactly:

`a513a8d9c050aa55cc128156506b6c4644a6e7b6`.

No fetch, commit or push occurred. R12 was authenticated at its sealed hash:

`61982d9bbd3d368d0cb8d50b5b8ce687c7a09b0a67ad5e3019bbf750f75a775f`.

Its historical status remains `REJECT_GEOSAMPA_TARGET_COVERAGE`, with
78,937/409,600 cells passing the old raw-occupancy rule. R12 establishes
that the prescribed raw 1 m occupancy adapter failed. It does **not**
establish that only 19.27% of the block geographically supports terrain.
R13 keeps that distinction explicit in its input receipt and decision.

All R12 sealed artifacts and input hash/size/mtime receipts were verified.
All 170 official source LAZ files were hash-verified before use, read-only.
No R12 report, decision, raster, support metric, source filename, compressed
bytes or scientific artifact was modified. No target file was redownloaded.

## Exact frozen geography and terrain selector

| Field | Preserved value |
| --- | --- |
| Block | `E326720_N7390300` |
| Intended group | `M3_G01_GEOSAMPA_MDT2020_E326720_N7390300` |
| CRS | EPSG:31983, SIRGAS2000 / UTM zone 23S |
| Bounds | 326720, 7390300, 333120, 7396700 m |
| Area | 40,960,000 m² = 40.96 km² |
| Grid | 640 × 640; exact 10 × 10 m |
| Affine | `[10, 0, 326720, 0, -10, 7396700]` |
| Source files | Exact 170 authenticated R12 LAZ |
| FABDEM geometry | Frozen `S024W047` requirement |
| Sentinel geometry/item | R11/R12 frozen geometry and `S2B_23KLP_20260818_0_L2A` |

R11 grid-contract SHA-256:
`9df3cb19eb938daaf15d911f8d7999405ff85d6c0f47b69d0b567989a809e483`.

The terrain-point selector is exactly R12's option A: consume all supplied
points from the provenance-bound official terrain-reduced MDT 2020 LAZ.
Classification 8 remains recorded as supplied; it is neither renamed Ground
nor replaced by a new class-2 filter. No return selection, reclassification,
SMRF, PMF, CSF, morphology, manual point removal or Z-outlier cleaning ran.

Source GeoKeys authenticate metres for both XY and Z. The source vertical
VLR identifies `Maregr.Imbituba(SC)-MAPGEO2015`. The authenticated PMSP
certificate and municipal data-license result remain those sealed in R11/R12.
Physical coordinates use LAS scale/offset once, with no `/100`, round2 or
empirical elevation adjustment.

## Preregistered surface adapter

The adapter contract was persisted before partitioning, deduplication or
TIN evaluation. Its values are fixed independently of terrain Z, FABDEM,
imagery, residuals and model performance:

- Exact decoded float64 XY duplicates are combined by arithmetic mean of
  their finite Z values, preserving deterministic source/native-record order.
  Unique points are ordered lexicographically by XY. Duplicate Z spread is
  diagnostic only; no point is removed for high, low or unusual Z.
- Triangulation uses SciPy **1.17.0** / Qhull 2D Delaunay, with explicit
  `Qbb Qc Qz Q12` options. No random joggle or alternative triangulator is used.
- A triangle supports terrain only when all vertex Z values are finite and
  its **maximum of three edge lengths is ≤14.142135623730951 m**, the frozen
  10 m cell diagonal. No edge threshold was tuned from coverage.
- Linear barycentric interpolation evaluates exactly 100 fixed 1 m-center
  nodes per output 10 m cell. Nodes outside triangulation or within a
  long-edge triangle remain invalid.
- Each 10 m cell requires **at least 95/100 valid TIN evaluations** and holds
  their arithmetic mean. The group still requires **≥95% valid 10 m cells**.
- Deterministic 320 m cores use a **30 m point halo**, exceeding the maximum
  accepted edge. Only chunk cores are written: no blending, feathering or
  overlap averaging. There are 20 × 20 = **400 cores**.

The halo uses only points already present in the exact 170 source files;
it does not add source sheets. Only the block plus its 30 m processing halo
is partitioned. Each point belongs to one partition bucket before global
exact-XY deduplication, so halo reuse does not multiply duplicate statistics.
All support computations use float64 coordinates/interpolation, local XY
translation and a frozen simplex search tolerance of `1e-12`.

The 1 m lattice evaluates the reconstructed piecewise-planar terrain. It no
longer requires a raw point in each square metre. There is no IDW, nearest
fill, spline, kriging, extrapolation, FABDEM assistance or neighboring-cell
fill. Raw point density does not weight the 10 m target.

Preprocessing also records software versions: laspy 2.7.0, lazrs 0.8.0,
NumPy 2.4.6, rasterio 1.5.1 and pyproj 3.7.2. SciPy was installed into the
project virtual environment; scientific originals remained untouched.

## Real geometric diagnostics

| Diagnostic | Observed value |
| --- | ---: |
| Total points in all 170 R12 source files | 109,072,646 |
| Points in R13 block-plus-halo processing domain | 86,164,269 |
| Unique XY in processing domain | 80,012,822 |
| Duplicate XY point excess | 6,151,447 |
| XY locations with duplicates | 5,914,987 |
| Maximum duplicate multiplicity | 8 |
| Maximum duplicate Z spread, diagnostic only | 3.1669999999999163 m |
| Core-owned Delaunay triangles | 156,964,164 |
| Valid core-owned triangles | 156,767,800 |
| Long-edge core-owned triangles | 196,364 |
| All local construction triangles, including halo reuse | 221,558,770 |
| Qhull coplanar omitted points across local builds | 0 |
| Valid 1 m TIN evaluation fraction | 0.8289716796875 |
| Valid 10 m target fraction | 0.72205322265625 |

Triangle diagnostics use centroid-in-core ownership to avoid counting halo
triangles repeatedly. The separate all-local count explicitly includes
halo construction reuse. Exact percentiles of the **triangle maximum-edge**
distribution were calculated across the sorted core-owned arrays, without
sampling or fitting:

| Maximum-edge percentile | Metres |
| --- | ---: |
| p50 | 0.6939661376051176 |
| p90 | 1.0305765374913605 |
| p95 | 1.531139444932938 |
| p99 | 5.008938720712225 |

Per-bucket duplicate-spread diagnostics, source/unique counts, sorted edge
arrays and core checkpoints remain preserved. All diagnostics characterize
the single frozen adapter; none changed its thresholds or source selection.

## Corrected native output and first failed gate

The following distinct outputs are preserved under
`D:/teste_fathom_SR/S02-I16A-M3-R13/target/`:

- `t10_native_imbituba_tin.tif`: float64 native physical terrain height in
  metres, invalid cells NaN;
- `t10_tin_validity.tif`: binary target-validity mask;
- `t10_tin_support_count.tif`: 0–100 valid TIN evaluations per 10 m cell.

The corrected native file has SHA-256:
`fa6aefe444fdc17126171488c7350027340955c310f11717745880f3c29cdbbb`.

Its manifest binds all 170 LAZ hashes, exact grid, point selector,
deduplication, TIN algorithm/options, edge limit, lattice, support rules,
software and all derived output hash/size/mtime receipts. It does not
overwrite R12's `t10_native_imbituba.tif`.

`TARGET_VALID_CELL_COUNT = 295753`

`TARGET_TOTAL_CELL_COUNT = 409600`

`TARGET_VALID_FRACTION = 0.72205322265625`

The corrected adapter fails the unchanged **≥0.95** gate. This is a constrained
terrain-surface support rejection on this frozen block, stronger than the
old raw-occupancy rejection. It is not a statement that GeoSampa's entire
municipal dataset lacks terrain coverage. No third interpolation adapter
or threshold was explored after failure.

Under the stop rule, MAPGEO2015 acquisition/evaluation, EGM2008 conversion,
FABDEM extraction/B10 and Sentinel pixels were not executed. Preliminary
public model-directory and local operation-metadata reads did not acquire
geoid models, change the adapter or produce a vertical transformation.
The downstream contracts explicitly record the earlier TIN-support failure.
No EGM2008 target, input stack or physical residual is fabricated.

The preserved partial package is
`D:/teste_fathom_SR/S02-I16A-M3-R13/group/M3_G01_GEOSAMPA_MDT2020_E326720_N7390300/`.
Its manifest links the original read-only R12 LAZ and the corrected native
target/support outputs. It explicitly states group ineligibility, no split
assignment and unmaterialized final arrays.

## Result seal and offline verification

Diagnostics:
`outputs/diagnostics/S02-I16A-M3-R13-geosampa-tin-rasterization-remediation/run01/`.
All nine requested evidence/contract/manifest/statistics JSON artifacts,
`decision.json` and `result_manifest.json` are present.

`M3_GEOSAMPA_TIN_REAL_GROUP_RESULT_SHA256 = cd1b4b92e80d9bd12a0d95064aa22d3527d9a8d69e6514f08a4cefb177aa39a8`.

The canonical result manifest binds the decision, nine artifact receipts
and **3,511** historical/new input receipts without self-reference. It
authenticates the complete retained R13 working products as well as the
scientific target: approximately 5.25 GB of R13 point partitions, unique
buckets, sorted edge diagnostics, core outputs and receipts are preserved.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_geosampa_tin_real_group.py --verify
```

Result: **VERIFY_STATUS=PASS; READ_ONLY=true**, with 170 authenticated LAZ
and 3,511 input receipts. Verification is offline/read-only. It verifies R12 and all 170 source
hashes/sizes/mtimes, retained R13 work hashes, adapter-contract identity,
source-to-target linkage, exact grid/units, mask/support identities, coverage
decision and the partial package. It decodes no LAZ, constructs no TIN,
recomputes no raster, downloads nothing and runs no model. Final group-array
verification is explicitly false because the final group was not built.

## Validation and execution limits

Synthetic tests cover the inclusive maximum-edge limit, planar barycentric
interpolation, exact-XY density invariance, duplicate arithmetic means,
large-hole protection and the 94/95/100-node support boundary. The
single-chunk versus tiled-with-30 m-halo planar test matches masks exactly
and values within the preregistered **1e-8 m** absolute tolerance.

Further tests cover independence of support geometry from finite Z
distributions, nonfinite structural rejection, exact cross-chunk edge
quantiles, R12/source immutability, real grid/metre units, actual support
diagnostics, downstream nonexecution, physical sign conventions, offline
read-only verification and seal tampering. Synthetic sign tests do not
claim a real vertical transformation. Final-stack and residual identities
remain conditional on a built group; none are claimed here.

**R13: 22 tests passed.** Ruff, format check and `git diff --check` passed.
The historical R12/R11/R10/R4/R3/R2 suite produced **127 passes and 19
historical exact-HEAD failures**, giving **149 total passes** across the
requested validation. Eighteen failures explicitly report `WRONG_HEAD`;
the R2 CLI isolation wrapper exits on the same guard, confirmed directly as
`M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`. Historical guards remain
separate and were never rewritten or monkeypatched. JUnit output, complete
historical test logs, the successful R13 CLI verification receipt and R2
guard evidence are in the diagnostic `validation/` directory outside the
sealed run file set.

No external contact, production change, model forward, training, optimizer
step, PEC reference elevation read, I15 target read, M3_CONFIRM scientific
read or G02 search occurred. Only the three requested R13 repository files
are changed; large assets stay outside Git. No commit or push.
