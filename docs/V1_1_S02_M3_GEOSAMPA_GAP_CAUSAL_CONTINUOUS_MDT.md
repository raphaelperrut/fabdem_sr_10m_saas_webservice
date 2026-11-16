# S02-I16A-M3-R14 — GeoSampa gap causality and continuous MDT

**M3_R14_STATUS = PASS_FIRST_REAL_GROUP_BUILT**

**GROUP_ID = M3_G01_GEOSAMPA_MDT2020_E326720_N7390300**

**GROUP_ELIGIBLE = true; M3_ELIGIBLE_TARGET_GROUP_COUNT = 1.**

R14 authenticated complete delivery of the exact 170 source files, proved
complete official sheet coverage and global point-domain coverage, classified
all 113,847 R13-invalid cells using XY only, and built the real continuous
native target. Vertical conversion, FABDEM sampling, frozen Sentinel imagery,
the seven-channel input and the physical residual target were completed.

| Mandatory support gate | Actual fraction | Requirement |
| --- | ---: | ---: |
| Authenticated source-footprint coverage | **1.000000** | ≥0.999999 |
| Continuous T10 valid cells | **1.000000** | ≥0.95 |
| FABDEM strict support on target-valid cells | **1.000000** | ≥0.95 |
| Sentinel four-band joint validity | **1.000000** | ≥0.95 |

The group is a real research supervision source. No split was assigned and
no model was executed or trained. The recorded next stage is
`S02_I16A_M3_SECOND_INDEPENDENT_REAL_TARGET_GROUP_ACQUISITION`; it was not
started automatically.

## Baseline, historical seals and fixed geography

The working tree began clean on `feature/hydrology-sr-v1.1`. HEAD and the
local origin tracking reference were exactly
`6d4c25f27e3e790c39c685909b61481d0e0d1c56`. No fetch, commit or push occurred.

The R13 result was authenticated at
`cd1b4b92e80d9bd12a0d95064aa22d3527d9a8d69e6514f08a4cefb177aa39a8`.
Its historical `REJECT_GEOSAMPA_TIN_SUPPORT` decision, all sealed artifacts,
source receipts and scientific outputs remain unchanged. R12 also remains
unchanged, including its raw-occupancy result at
`61982d9bbd3d368d0cb8d50b5b8ce687c7a09b0a67ad5e3019bbf750f75a775f`.

R12 measured raw 1 m return occupancy. Its 19.2717% result is not interpreted
as geographic terrain coverage. R13 measured support under its constrained
TIN rule. R14 evaluates the continuous surface only after proving complete
delivery, official source-footprint coverage and interpolation-domain support.

| Frozen field | Exact value |
| --- | --- |
| Block | `E326720_N7390300` |
| CRS | EPSG:31983, SIRGAS2000 / UTM zone 23S |
| Bounds | 326720, 7390300, 333120, 7396700 m |
| Area | 40,960,000 m² = 40.96 km² |
| Grid | 640 × 640; 10 × 10 m |
| Affine | `[10, 0, 326720, 0, -10, 7396700]` |
| Source set | Exact 170 R11/R12 GeoSampa MDT 2020 LAZ files |

No block, municipality, source family, grid origin or resolution changed.
No GeoSampa target file was redownloaded, renamed, recompressed or modified.
No GeoSampa 2017, GeoBases, PE3D, SIGSC or alternative block was investigated.

## XY-only delivery and domain audit

Every required sheet was checked for presence, exact hash/size/mtime,
readability, matching nonzero point count, decoded finite XY bounds and
intersection with its official articulation polygon. All **170 passed**.
The original terrain selector remains R12/R13's provenance-bound official
terrain-reduced MDT product. The supplied class 8 values were not relabeled
Ground, filtered to a new class or replaced by a classifier.

The authenticated source-file footprint is each required official articulation
polygon intersected with that file's actual decoded XY bounding extent. Their
union uses the inherited 0.01 m topology precision for coordinate rounding.
The union intersects the entire 40,960,000 m² block:

`SOURCE_DELIVERY_COMPLETE = true`

`SOURCE_FOOTPRINT_INTERSECTION_AREA = 40960000 m²`

`SOURCE_FOOTPRINT_COVERAGE_FRACTION = 1.0`

`MISSING_SOURCE_AREA = 0 m²`

The exact global convex hull was constructed from per-file convex-hull
vertices of all decoded XY in all 170 complete LAZ files. Points outside
the block were included. The entire block lies inside that global Delaunay
domain. The resulting missing-source and outside-global-domain masks are empty.

This proves complete source delivery and source/domain topology. It does
not claim a direct Ground observation in every square metre or identify
individual objects responsible for point voids. Z, imagery, FABDEM, residuals
and model outputs did not enter gap classification.

## All R13-invalid cells classified

Exactly **113,847** R13-invalid cells form **4,587 eight-connected components**.
For every component the causal JSON records cell count, area, bbox, perimeter,
distance to the block boundary, distance to the source-footprint boundary,
missing-source intersection, domain fraction and sheet-coverage fraction.
Component size is descriptive and never determines its class.

| Mutually exclusive component class | Cells | Components |
| --- | ---: | ---: |
| MISSING_SOURCE_GAP | 0 | 0 |
| SOURCE_BOUNDARY_GAP | 0 | 0 |
| OUTSIDE_POINT_DOMAIN | 0 | 0 |
| INTERIOR_LONG_EDGE_GAP | **113,337** | **4,585** |
| MIXED_GAP | **510** | **2** |
| Total | **113,847** | **4,587** |

All components have complete authenticated sheet and global-domain coverage.
The two mixed components include local R13 triangulation-window effects:
**32 individual cells** have some nodes without a local R13 containing triangle.
Their components also contain long-edge-only cells, hence 510 cells receive
the conservative component-level mixed label. This is not missing acquisition.

At cell/node level, 113,815 invalid cells have containing R13 triangles at
all their evaluation nodes and fail only the edge restriction. Across invalid
cells there are 6,969,893 long-edge-rejected nodes and 1,968 absent-local-triangle
nodes. Every reconstructed strict XY support count matched the sealed R13
support count exactly. The full global hull is distinguished explicitly from
R13's local triangulation windows.

The evidence supports interior terrain-sampling/support gaps and local-window
effects within complete source coverage, rather than absent source delivery.
No building identity, water classification or other mechanism was inferred
from imagery or elevations.

## Continuous TIN contract and user clarification

R14 uses the same 2D Delaunay/barycentric linear kernel and Qhull options
`Qbb Qc Qz Q12`. Exact decoded XY duplicates use arithmetic-mean finite Z,
as in R13. R13 inner unique-point buckets are reused read-only; all available
outer points from the same full 170 source files use the same deduplication.
No Z cleaning, ground classification, alternative interpolation kernel,
point-density weighting or empirical terrain correction was added.

The R13 maximum-edge restriction is removed. **There is no replacement
maximum-edge parameter.** A node requires authenticated source coverage,
membership in the full-source Delaunay domain and a finite containing terrain
triangle. Missing-source regions and outside-domain locations remain invalid.

The 100 fixed 1 m-center evaluations per 10 m cell remain unchanged. Each
cell still needs at least **95/100** valid nodes; its value is their arithmetic
mean. The group still needs at least **95%** valid cells.

Memory-safe 320 m cores use an initial 30 m processing halo. A local triangle
is accepted as globally Delaunay only after its queried empty circumcircle
is contained in the loaded source window, or all source points are loaded.
Otherwise the computational window expands deterministically. This certifies
the global surface; it is not an edge-length or coverage tuning rule. The
largest required computational halo was 240 m. All **400 cores** were
globally certified; cores are written without blending or overlap averaging.

The initial two-worker execution was resumed from 151 completed immutable
cores with four workers. No incomplete output needed recovery. The scheduling
receipt records this computational change; all scientific rules stayed fixed.

The original R14 request simultaneously required the mean of every now-valid
node and exact preservation of previously valid R13 cell means. There were
12,589 R13-valid cells with only 95–99 valid nodes, so those requirements could
conflict. The user explicitly clarified:

> Recalcular a média de todos os nós contínuos, registrando as diferenças e dispensando a igualdade com R13.

That amendment is frozen in the adapter contract, support receipt and decision.
All now-valid nodes contribute to the mean. No correction was fitted to retain
old values. The old equality requirement is waived; the interpolation kernel,
fixed grid and 95% gates remain intact.

## Actual recovered support

| Support metric | Value |
| --- | ---: |
| R12 raw-occupancy valid fraction | 0.19271728515625 |
| R13 constrained-TIN valid fraction | 0.72205322265625 |
| R14 continuous-TIN valid fraction | **1.0** |
| R14 valid 1 m evaluations | **100%** |
| R13 valid and R14 valid | 295,753 |
| R13 invalid and R14 valid | **113,847** |
| R13 invalid and R14 invalid | **0** |
| R13 valid and R14 invalid | **0** |

On previously valid cells, the recorded absolute maximum change is
0.2979382586963766 m, RMSE 0.004205918360756146 m, and signed mean change
0.00005501448057344916 m. In total 12,590 prior-valid cell means differ by
more than 1e-8 m. These diagnostics include newly admitted quadrature nodes
and globally certified point context. They did not select the adapter or
alter any threshold.

The corrected native file is
`D:/teste_fathom_SR/S02-I16A-M3-R14/continuous_tin/t10_native_imbituba_continuous_tin.tif`.
Native validity and 0–100 support-count rasters are preserved beside it.
R12 and R13 targets remain unchanged in their original directories.

## Reproducible vertical continuation

The [official IBGE distribution](https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_de_ondulacao_geoidal/aplicativo_desktop_MAPGEO2015/)
was downloaded and extracted with the open-source innoextract 1.9 tool.
The original installer and MAPGEO desktop application were not executed.

| Model artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `setup_mapgeo2015_v1.exe` | 11,818,633 | `607f638c52ba6fab2738e11b6c468cde9f7b2b73d28ab2c6104e70d92798b9ee` |
| `MAPGEO2015_SIRGAS2000.txt` | 9,298,800 | `31eabc15db52cf8e03fa192f477b74964c5e9e10e515465baf76d37f72898d6d` |
| R8 `us_nga_egm08_25.tif` | 80,585,622 | `4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a` |

MAPGEO2015 v1.0 has 492 × 540 nodes, SIRGAS2000/GRS80, 5-arcminute spacing
and undulations in metres. Text coordinate rounding was checked against the
exact lattice within 5e-8 degrees. R14 preregistered float64 bilinear evaluation
of that authenticated nodal grid with strict support and no output rounding.
This is an explicit numerical convention; no GUI-rounding equivalence is claimed.
The 2.5-arcminute EGM2008 grid and NGA/PROJ provenance were authenticated from
R8 and reused without redownload.

The operation was resolved from the authenticated projected source CRS,
its 3D geodetic CRS EPSG:4989, target EPSG:4979, exact block area and installed
EPSG/PROJ database. The unique best available non-ballpark result was the
PROJ-promoted `SIRGAS 2000 to WGS 84 (1)`, derived from EPSG:15894, with
axis-order steps and pipeline `proj=noop ellps=GRS80`.

**Accuracy scope:** this is the published approximately **1 m reference-frame
approximation**, assuming equivalence and ignoring static/dynamic differences.
Specific realization/observation epochs are not supplied. It is not a new
realization-aware Helmert transformation. No parameters were invented, and
the documented accuracy was not assigned directly as vertical elevation error.
Frame vertical accuracy remains unquantified in the contract. The conversion
is reproducible under this documented approximation; no centimetre absolute
elevation-accuracy claim follows from the numerical checks.

Software/database provenance is pyproj 3.7.2, PROJ 9.5.1 and EPSG v11.022,
with the exact `proj.db` hash, operation JSON, area, scope, accuracy and pipeline.

At every frozen cell center:

```text
h_SIRGAS2000 = H_IMBITUBA + N_MAPGEO2015
apply the frozen EPSG/PROJ frame operation to longitude/latitude/h
H_EGM2008 = h_target - N_EGM2008
```

The model samples, both ellipsoidal intermediates and `t10_egm2008.tif`
are persisted on the exact grid. Independent manual-versus-PROJ EGM2008
evaluation differed by at most 6.661338147750939e-15 m, a computational check.
The maximum local gradient of the geoid-difference correction is
6.276586278754452e-6 m/m, approximately 6.28 micrometres sensitivity per
metre of horizontal displacement. It does not estimate terrain-position
error or total vertical uncertainty. No FABDEM bias, plane or offset was fitted.

## FABDEM and frozen Sentinel continuation

Only `S24W047_FABDEM_V1-2.tif` was extracted from the already-authenticated
R3 `S30W050-S20W040_FABDEM_V1-2.zip`. The full archive was preserved and no
new FABDEM archive was downloaded. Release, member linkage, source raster
metadata and hash were authenticated. Heights remain metres/EGM2008, scale
1, offset 0, no `/100` and no round2.

B10 samples native FABDEM directly at the exact T10 pixel centers, using
R4 float64 bilinear accumulation and strict positive-weight source validity.
Zero-weight neighbors are excluded; invalid support is not renormalized or
filled. No intermediate EPSG:3857 raster exists. Strict support on target-valid
cells is **100%**.

Sentinel item **`S2B_23KLP_20260818_0_L2A`** was already frozen by R11.
R0's August 2026 interval and stable cloud/datetime/id rule take precedence
over the unused 2020 fallback. There was no new scene search or post-pixel
scene selection. Only its real B04/B03/B02/B08 COGs were acquired, preserved,
hashed and aligned directly to the frozen grid.

The project multiplier **0.0001** was applied once. The provider item declares
`earthsearch:boa_offset_applied=true`; inherited per-asset `offset=-0.1`
metadata is retained in provenance and not applied a second time, consistent
with [Element84's processing policy](https://github.com/Element84/earth-search/issues/23).
No image-appearance or residual heuristic selected radiometric handling.
The joint four-band valid fraction is **100%**. No SCL/cloud masking,
clipping, mosaicking or fallback scene was introduced.

NDVI is `(nir-red)/(nir+red+1e-6)`, without clipping. Channel 7 is exactly
B10 validity, independent of target and Sentinel validity.

## Real group package and physical diagnostics

Package:
`D:/teste_fathom_SR/S02-I16A-M3-R14/group/M3_G01_GEOSAMPA_MDT2020_E326720_N7390300/`.

| File | Array key / identity |
| --- | --- |
| `m3_g01_input_7ch.npz` | `input`, float64, 7 × 640 × 640 |
| `m3_g01_target_t10_egm2008.npz` | `target`, float64 metres, 640 × 640 |
| `m3_g01_target_validity.npz` | `validity`, binary uint8, 640 × 640 |
| `m3_g01_rtarget.npz` | `r_target`, float64 metres; mutual target/base validity |
| `m3_g01_group_manifest.json` | Array receipts and sealed stage-provenance closure |
| `decision.json` | Final eligible-group decision and result hash |

Channel order is **B10, Red, Green, Blue, NIR, NDVI, B10 validity mask**.
The stack contains raw physical values; no TRAIN normalization or target-scale
fit occurred. Source-specific invalid values remain NaN until a future
normalization contract is applied; all current group cells pass the gates.

`R_target = T10_EGM2008 - B10_FABDEM` on mutually valid cells, exactly.
There is no block/patch centering, offset, detrending, high-pass filter or
per-group standardization. The nonzero residual mean is preserved.

| Quantity, metres | Min | Max | Mean | Population std |
| --- | ---: | ---: | ---: | ---: |
| T10_EGM2008 | 713.899767 | 833.604736 | 763.909482 | 27.137655 |
| B10_FABDEM | 716.000000 | 836.297746 | 764.917053 | 26.480555 |

R_target mean **−1.007571 m**, median **−1.278823 m**, std **3.563172 m**,
MAE versus zero **2.745653 m**. Percentiles are p01 **−11.173633**, p05
**−6.103194**, p50 **−1.278823**, p95 **5.196966**, p99 **9.043206 m**.
These are descriptive diagnostics and did not select geography, adapter,
scene, geoid operation or eligibility.

## Seal, verification and validation

All eleven required diagnostic JSON artifacts, `decision.json` and
`result_manifest.json` are in
`outputs/diagnostics/S02-I16A-M3-R14-geosampa-gap-causal-continuous-mdt/run01/`.

`M3_GEOSAMPA_CONTINUOUS_MDT_RESULT_SHA256 = 594cd17471d0eb98c649ddef3058030516ef4e51f7eb0b978eb1247f0f5ce22e`.

The canonical result manifest binds eleven artifact receipts, the decision
and **5,877 historical/new input receipts**, without self-reference. The
group manifest links sealed native, vertical, FABDEM and Sentinel manifests;
their closures contain all 170 LAZ hashes, source identities, models,
operations, masks and derived-output receipts. Scientific assets remain
outside Git, including complete original downloads and processing checkpoints.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_geosampa_continuous_mdt.py --verify
```

Observed result: **VERIFY_STATUS=PASS**, **READ_ONLY=true**,
**GROUP_ARRAY_IDENTITIES_VERIFIED=true**. It checks hashes/sizes/mtimes,
R13 immutability, source/derived linkage, contracts, exact grids/units,
vertical arithmetic identities, strict base support, band/NDVI identities,
input order/shape, channel 7 and the direct physical residual. It performs
no web request, download, LAZ decode, TIN construction, geoid interpolation,
raster reconstruction, source mutation or model execution.

**R14: 27 tests passed.** They cover missing-sheet protection, interior void
classification, no extrapolation, the same linear kernel, the explicit mean
amendment, unchanged 95% gates, source completeness, exact real causal counts,
global certification, vertical signs/units/provenance, raw physical B10,
real stack/residual identities, independent channel 7, scientific isolation,
offline read-only verification and tamper rejection.

The requested historical R13/R12/R4/R3/R2 suite produced **100 passes and
17 exact-HEAD guard failures**. Sixteen failures explicitly report `WRONG_HEAD`;
the R2 CLI wrapper exits for the same guard, confirmed directly as
`M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`. Historical guards were
not rewritten or bypassed. Across R14 and the historical suite there are
**127 passing tests**, with those 17 historical guards reported separately.
Detailed historical logs and JUnit XML are under the diagnostic `validation/`
directory outside the sealed run file set.

Ruff, format check and `git diff --check` passed for the final repository changes.
The successful final CLI verification receipt is also preserved in `validation/`.
No model forward, training step, optimizer step, split assignment, PEC reference
elevation read, I15 target read, M3_CONFIRM scientific read, provider contact,
production change, G02 acquisition, commit or push occurred.
