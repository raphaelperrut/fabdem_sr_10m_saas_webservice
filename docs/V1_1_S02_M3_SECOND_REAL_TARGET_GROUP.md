# S02-I16A-M3-R15 — second real target group

R15 builds G02 with the final R14 GeoSampa MDT2020 pipeline. G01 remains
immutable and eligible. Neither group receives a TRAIN, DEV or M3_CONFIRM
assignment. No model, optimizer, training, provider contact or production action
is part of this stage.

The authenticated baseline is branch `feature/hydrology-sr-v1.1`, HEAD and origin
`9d3621ed9d4098d0f9e8fc15b2d5d00dc6b2399b`. G01's R14 result is
`594cd17471d0eb98c649ddef3058030516ef4e51f7eb0b978eb1247f0f5ce22e`.
R15 authenticates all 5,877 inputs in that provenance closure, including their
SHA256, size and nanosecond mtime, before selection and again before sealing.

## Frozen geographic selection

The exact R0 leakage contract requires disjoint reference polygons and
contributing source windows including bilinear stencils and all support/phase
halos. It specifies a 2.24 km geographic buffer where feasible. R15 applies
2,240 m without a waiver; the 10 km fallback is therefore inapplicable.

The selector exhaustively enumerates every 10 m aligned southwest origin within
the authenticated 5,401-sheet GeoSampa articulation intersected with the R7
IBGE São Paulo municipal polygon. Candidates must have complete articulation,
complete Sentinel catalog geometry coverage, the prescribed separation and no
known missing source sheet. The inventory losslessly records every feasible
origin using row-wise inclusive step-10 runs.

All candidates use the official anonymous MDT2020 download route demonstrated
by G01. Public route feasibility is a selection prerequisite; actual delivery is
a separate post-freeze gate. Ranking then maximizes edge distance from G01,
maximizes coverage-boundary clearance, minimizes required LAZ files and new
FABDEM archive bytes, and finally sorts ascending easting/northing.

The 2,495,608 feasible origins yield block **E321480_N7346470**, with 157 required
LAZ files and 37,430 m edge separation from G01. Its EPSG:31983 bounds are
`321480, 7346470, 327880, 7352870`. The exact grid is 640 × 640 at 10 m,
40.96 km², affine `[10, 0, 321480, 0, -10, 7352870]`.
The block and deterministic Sentinel choice were saved before target Z reads.
No terrain, residual, image appearance, NDVI or G01 statistics select this block.

## Frozen scientific pipeline

Only official MDT2020 LAZ terrain-product points are used. Each source is linked
to its official articulation, download URL and ZIP member with hash, size, mtime,
point count, bounds, CRS, units, scales, classification and product semantics.
LAS classification is recorded without new ground classification.

Delivery coverage uses the R14 definition: union of official sheets intersected
with decoded source XY bounding extents, with inherited 0.01 m topology precision.
At least 0.999999 of the frozen block must be covered before interpolation.

The implementation directly reuses R14's `continuous_core` and
`certified_global_evaluate`. All full source points, including those outside the
block, are partitioned into computational buckets. Exact decoded duplicate XY
locations use the arithmetic mean of finite Z, following R13/R14. Delaunay
triangulation and barycentric linear interpolation have no maximum-edge rule.
Only nodes inside the authenticated source footprint and global point convex
domain are evaluated. Adaptive computational halos expand until the same global
Delaunay circumcircle certificate succeeds; this never changes a support gate.
Four workers affect scheduling only.

Each 10 m cell uses the same fixed 100 one-metre center nodes. At least 95 must
be valid, and the value is the mean of **all** valid interpolated nodes, preserving
the final R14 user amendment. Per-cell support counts and fractions are saved.
At least 95% of target cells must pass. A failed frozen block is never replaced.

The vertical pipeline reuses the exact G01 MAPGEO2015 v1.0 grid
(`31eabc15db52cf8e03fa192f477b74964c5e9e10e515465baf76d37f72898d6d`)
and R8 EGM2008 grid
(`4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a`).
It runs the unchanged R14 authoritative EPSG/PROJ operation-selection logic for
G02's area. Native height plus MAPGEO2015 yields ellipsoidal height; after the
selected reference-frame operation, EGM2008 undulation is subtracted. The
documented frame accuracy and geoid-gradient sensitivity are separate from
target elevation accuracy. No empirical correction is fitted.

FABDEM V1-2 is sampled directly in metres and EGM2008 onto the frozen grid using
R4 strict positive-weight bilinear support. Authenticated extracted files take
priority over extraction from an authenticated regional archive. There is no
division by 100, rounding, gap fill or residual-based adjustment.

Sentinel uses the sealed R0 August 2026 policy: complete paginated Earth Search
catalog, cloud metadata ≤30%, full block coverage and ascending cloud/datetime/ID.
The frozen item is `S2B_23KLP_20260818_0_L2A`; original G01 COGs are reused
read-only. B04/B03/B02/B08 are aligned directly, multiplied once by 0.0001 and
retain the same provider offset policy as G01. No mosaic, SCL mask, fallback or
scene shopping occurs. NDVI is `(nir-red)/(nir+red+1e-6)`, without clipping.

The raw seven-channel stack is B10, Red, Green, Blue, NIR, NDVI, B10 validity.
Channel 7 never depends on target or Sentinel validity. Target validity is
finite T10; residual validity is finite T10 AND B10 support. The residual remains
`T10_EGM2008 - B10` in metres. No centering, detrending, fitting or normalization
from G02 is allowed. FABDEM support over target-valid cells and joint four-band
Sentinel support must each reach 95%.

## Independence and provenance

The audit records target overlap, target cells, patch membership, source files
and footprints, edge distance, shared FABDEM tiles and Sentinel items. It uses
conservative source-support envelopes extended on both groups by 2,240 m plus
60 m of source stencil margin, and reports contributing native G02 windows.
These envelopes are disjoint. Sharing `S024W047` and the Sentinel item is reported
separately from geographic independence.

Both groups share the GeoSampa survey and target source family. This pair does
not establish source-family-independent confirmation. A successful R15 stops
at two eligible groups and requests an explicit G03 stage preferably using
another authoritative terrain family. R0's full corpus minima and independence
rules still govern any eventual split freeze; three groups alone would not
satisfy those minima.

Scientific assets stay under `D:/teste_fathom_SR/S02-I16A-M3-R15/`. Required
JSON artifacts and the final decision/result seal are under
`outputs/diagnostics/S02-I16A-M3-R15-second-real-target-group/run01/`.
Compatibility filenames containing `g01` inside **R15 only** are inputs to
unchanged R14 functions; canonical outputs and package files use G02 identities.
G01's directories and implementation are never rewritten.

## Execution and verification

```powershell
.venv/Scripts/python.exe -B scripts/build_sr_m3_second_real_group.py
.venv/Scripts/python.exe -B scripts/build_sr_m3_second_real_group.py --verify
```

The verifier is offline and read-only. It authenticates the result and artifact
seals, the entire inherited G01 closure and all R15 files by hash/size/mtime.
For an eligible group it also checks exact grids, array shapes/order, metre
units, channel 7 against B10 validity, each spectral channel, the NDVI identity,
target identity and the uncentered physical residual. Verification performs no
downloads, LAZ decoding, triangulation, raster reconstruction or model execution.
Failure receipts preserve completed assets and explicitly mark downstream stages
as unexecuted.

Validation covers Ruff, formatting, diff whitespace, R15 real outputs and
offline/tampering/isolation tests, compatible R14 tests, R4 migration and R3
authentication tests. Historical stage tests that authenticate a different
prerequisite HEAD remain unchanged and are reported separately.

## Execution result

**PASS_SECOND_REAL_GROUP_BUILT**. Group
`M3_G02_GEOSAMPA_MDT2020_E321480_N7346470` is eligible. The eligible count is
**2**, with G01 unchanged. All 409,600 target cells are valid; target delivery,
FABDEM strict support and Sentinel joint four-band support are all **1.0**.
All 157 LAZ originals were authenticated: 54,956,720 terrain points and
355,310,693 downloaded ZIP bytes. Existing FABDEM and Sentinel files were reused.
The R15 result closure contains 9,105 input file receipts.

The 400 continuous-TIN cores each obtained the global certificate with the
initial 30 m computational halo. No rule or block changed after Z reads.
The vertical operation is SIRGAS 2000 to WGS 84 (1), with documented nominal
accuracy 1 m. Independent EGM interpolation versus PROJ differed by at most
`1.389999226830696e-13 m`. The maximum geoid-difference gradient is
`1.7156863375925118e-05 m/m`; this positional sensitivity is not terrain RMSE.

Target/source geographic overlap and target source-file overlap are zero. The
conservative support envelopes remain 32,830 m apart. Both groups share
FABDEM tile `S024W047` and Sentinel item `S2B_23KLP_20260818_0_L2A` with
disjoint contributing native pixel windows.

Descriptive diagnostics, computed only after freeze, give target mean/std
771.6507594613408/19.50408296454488 m and B10 mean/std
772.8773142283468/17.728963685169298 m. The uncentered residual mean is
−1.2265547670062127 m, median −0.8112324894833023 m, standard deviation
5.327191169317807 m and MAE versus zero 4.2696160563887755 m. Its p01/p05/p50/p95/p99
are −14.924841458368935, −10.663669343749984, −0.8112324894833023,
6.990553133911777 and 9.979108176838897 m. These values never select, rank or
correct either group. Full extrema and diagnostics are sealed in the statistics
artifact; valid fractions are sealed in the decision and respective manifests.

`M3_SECOND_REAL_GROUP_RESULT_SHA256`:

```text
67651b0b6d3b36b7b6f842a9a24404c3397f5bd789042ddc1ffa382a468074de
```

The standalone offline read-only verifier passes with the result hash above;
all **16 R15 tests pass**, including complete G01/R15 closure verification,
tampering rejection, actual arrays/units/formulas and native window separation.
Ruff, format and diff whitespace checks pass. The compatible R14/R4/R3
regression subset passes **62 tests**. Running those historical files in full
also exposes **8 historical HEAD guard failures**: six R14 verifier/tampering
cases stop at `WRONG_HEAD_OR_ORIGIN`; one R4 verifier and one R3 verifier stop at
`WRONG_HEAD`. Their prerequisite commits differ from R15's authenticated HEAD.
These historical guards and files were preserved without bypasses.

All model/training/optimizer/PEC/I15/M3_CONFIRM scientific-read/contact counters
are zero, production is unchanged, both splits are UNASSIGNED, and no commit or
push was made. The declared next stage is
`S02_I16A_M3_THIRD_SOURCE_DIVERSE_REAL_TARGET_GROUP_ACQUISITION`; R15 does not
start it.
