# S02-I16A-M3-R17 — USGS 3DEP source-diverse G03 fallback

The frozen route uses one official USGS project-based 1m bare-earth DEM project,
`AZ_NWGrandCanyonNP_D25`. Its target acquisition interval is 2025-05-10 through
2025-05-25; midpoint is 2025-05-17T12:00:00Z. G01/G02 remain immutable, eligible
and UNASSIGNED. R17 assigns no TRAIN, DEV or M3_CONFIRM role and performs no
training, model inference, optimizer, production or external-contact action.

## Authentication and lineage

The initial working tree was clean. Branch `feature/hydrology-sr-v1.1`, HEAD
and local origin tracking reference were exactly
`5f2146c6e0a834d88dd4917993cb4b9e54b8b544`.
R16 is authenticated at
`8dd34a50ab5e9b33d6b32d207d4b88bab3349cb000a2e338cd7430aca6455292`,
with `BLOCKED_G03_LICENSE` and eligible count 2. Its complete input closure and
artifact seals are checked by SHA256, byte size and nanosecond mtime. G01/G02
scientific arrays are hashed as opaque bytes, without decoding their values for
selection. A second complete preservation check precedes the result seal.

The official [USGS 1m collection metadata](https://data.usgs.gov/datacatalog/metadata/USGS.77ae0551-c61e-4979-aedd-d797abdcde0e.xml)
and both selected tile XML records explicitly identify topographic bare-earth,
LiDAR-derived, project-based 1m elevation in metres/NAVD88 and public-domain
status. Metadata has no licensing-permission requirement; the USGS disclaimer
and attribution/modification terms remain recorded. BHGEO, GeoSampa, OPR,
LPC, S1M and arc-second DEMs are not G03 target inputs.

The [official WESM dictionary](https://www.usgs.gov/ngp-standards-and-specifications/wesm-data-dictionary-general-attributes)
defines the project, work-unit, acquisition, EPSG and geoid fields. The saved
nationwide WESM CSV has 3,308 work units. The official project-based 1m index
has 917 project records. Metadata filtering retains CONUS LiDAR projects with
acquisition starting in 2018 or later and explicit horizontal/NAVD88/geoid
metadata. Projects are ranked by the required metadata and geometry criteria,
then acquisition midpoint. Geometry is evaluated lazily in date order: once a
newer project has an eligible interior, older dates cannot outrank it. Rejected
metadata records, the complete source inventory and ranking are retained.

Both work units in the selected QL1 project identify GEOID18 and NAD83(2011).
The UTM12 original contractor DEM report and mapping report authenticate that
lineage and Fugro processing. The original 0.5m source DEM is hydro-flattened;
the selected target is the USGS standard project-based **1m** derivative. Official
hydro-flattening is retained. The contractor report was read and its relevant
page visually checked after block freeze; its shaded-relief figure did not
participate in selection.

## Geometric block freeze and target adapter

The authoritative 1m project coverage is used, rather than an administrative
polygon. Both published UTM zones are considered. A deterministic branch-and-bound
search certifies the global maximum square-boundary clearance on each source
phase-aligned 10m lattice. Its bound is the Lipschitz change in clearance under
translation of the entire square. Candidates outside the necessary eroded-center
domain are pruned. No elevation, slope, relief, residual or spectral pixel is
accessed by the selector.

UTM12 wins with 9,715.260252060196m boundary clearance, compared with
1,500.22085365214m in UTM11. The unique optimum fixes the choice before the
lower-priority source-file/archive-cost tie-breaks become relevant.

The frozen EPSG:26912 block bounds are
`[265253.9999671249, 3982756.000033167, 271653.9999671249, 3989156.000033167]`.
The grid is exactly 640 x 640, 10m pixels and 40,960,000m². Its affine is
`[10, 0, 265253.9999671249, 0, -10, 3989156.000033167]`.
Source georeferencing contains small non-integer translations. These are retained,
not rounded or relabeled. The two required standard source tiles are
`USGS_1M_12_x26y399_AZ_NWGrandCanyonNP_D25.tif` and
`USGS_1M_12_x27y399_AZ_NWGrandCanyonNP_D25.tif`.

Project and geometric block contracts were saved before source Z reads. FABDEM
tile IDs and the inherited Sentinel temporal constraint are sealed separately in
`receipts/m3_g03_block_ancillary_contract.json`; that annex references the immutable
geometric contract and changes no selection or grid. The annex was recorded after
native aggregation, before FABDEM sampling or any Sentinel access. This timing is
retained explicitly rather than backdating it into the original block contract.

Every source is authenticated with official URL/product identity, original bytes,
SHA256, mtime, dimensions, CRS, resolution, NoData and project linkage. The two
files total 621,150,450 bytes. HTTP range transport pins ETag and validates exact
Content-Range/size for every contiguous range. Interrupted unsealed transport
prefixes are not trusted as scientific sources.

Aggregation uses exact source-pixel overlap areas with float64 accumulation. Each
nominal 10km tile owns its core rectangle; duplicate 6m overlap halos are excluded,
so source support is neither double-counted nor blended. Finite support must reach
95m² per 100m² target cell. The exact aligned 10x10 case is the finite arithmetic
mean with at least 95 valid cells. Target downsampling never uses bilinear or
ground reclassification. `g03_t10_navd88.tif` has **1.0 valid fraction**.

## NOAA vertical transformation

The current official [VDatum download index](https://vdatum.noaa.gov/download/data/)
advertises version 4.8. The authenticated software ZIP actually includes the
GEOID18 and EGM2008 grids, so separate supplemental-grid acquisition was stopped
when that was established. Only the bundled, authenticated grids are scientific
inputs. The package includes OpenJDK 11.0.2, which is used without installation.

The delivered standard raster is EPSG:26912/NAD83, whereas the original survey
uses NAD83(2011)/EPSG:6341. These identities are recorded separately; the standard
raster is not relabeled. VDatum consumes NAD83(1986) geographic coordinates from
the delivered UTM grid, NAVD88 orthometric metres and GEOID18. It requires
WGS84_G1674 output horizontal reference for EGM2008, with `EGM2008` as the output
model. Initial rejected CLI configurations are retained as execution diagnostics,
without being treated as scientific transformation results or alternative methods.

The successful command uses `ihorz:NAD83_1986:geo:deg`,
`ivert:NAVD88:m:height:GEOID18`, `ohorz:WGS84_G1674:geo:deg`,
`overt:EGM2008:m:height:EGM2008`, and `region:4`. The Java numeric locale is fixed
to en_US so decimal commas cannot corrupt CSV output. The pinned engine's default
input/output epoch sentinels are both 0.0, as reported by its logs; no epoch is
fitted or overridden. Inspection of the pinned NOAA implementation shows that
its internal default uses its frame reference epoch and an execution-year value
initialized from the calendar year. The separate clock contract therefore pins
the **2026 execution year** for offline reproduction. It does not reinterpret
2026 as the survey's native coordinate epoch. Regeneration in a different year
is refused unless the original offline clock environment is reproduced; the
read-only verifier works in later years. No production host clock was changed.
The separate explicit-epoch diagnostic is not used as a scientific input or a
replacement operation. The engine's printed height precision is 0.00001m.

The nine-point probe covers all four block corners, center and four interior
locations. Heights are nearest-cell native T10 values for the boundary probes.
Commands, input/output coordinates, model/region identifiers and logs are saved.
The transformation contract is frozen before full-grid materialization. The same
NOAA operation is scheduled in deterministic contiguous batches with bounded JVM
memory; batching changes only execution resources and is separately recorded.
The earlier unsealed single-file execution is not used as a scientific output.

The first full-grid attempt exposed a vendor file-buffer failure: after record
1,024, the program returned finite heights and success while failing to propagate
the input elevation correctly. The original finite/count checks were insufficient.
That unsealed raster, its full-transform manifest and associated contracts were
copied with matching hashes into `vertical/rejected_buffer1024` and removed from
the active output paths. Raw execution files remain as rejected diagnostics.
No rejected heights were used in a residual, package or training operation.

The official runtime `vdatum.inf` documents `max_records`, including a commented
65,536-record example. Only that buffer setting was changed from 1,024 to 65,536;
the source ZIP, engine JAR, geoid grids and scientific operation remain unchanged.
The original and active configuration receipts and rejection reason are preserved.
Each new batch has at most 8,534 records. Before accepting it, rows 0, 1, 1,023,
1,024, 2,047, 2,048 and the final row are independently transformed in a small
file and compared with the batch outputs. This checks the observed failure
boundary without fitting heights or substituting a vertical method. New execution
names prevent reuse of the rejected batch cache. A fresh nine-point probe and
network-restricted file probe authenticate the corrected runtime configuration.

A separate nine-point file probe ran in the default sandbox with network access
restricted and no escalation. All six output columns matched the authenticated
probe exactly. Runtime-directory diagnostic log writes were denied in that
sandbox; the scientific CSV and per-file transform log still completed. The
offline-capability receipt seals these files and the observed execution context.

All valid T10 cell-center heights are transformed by VDatum itself. Horizontal
projection conversion uses PROJ only to express input coordinates, never to
substitute a vertical operation. EGM2008-minus-NAVD88 statistics are descriptive
after transformation. There is no fitted offset, plane, manual geoid subtraction,
FABDEM comparison, normalization or datum selection by numerical agreement.

## FABDEM and Sentinel contracts

The minimum official FABDEM V1-2 archive is
`N30W120-N40W110_FABDEM_V1-2.zip`, containing required tiles `N035W114` and
`N036W114`. Archive and extracted members are authenticated. B10 uses the frozen
R4 strict positive-weight bilinear rule directly on the G03 grid, in metres and
EGM2008, without division by 100, rounding, filling or fitted correction.
The frozen R3 `official_filename` rule maps the index's padded latitude names
(`N036W114`) to the release member names (`N36W114_FABDEM_V1-2.tif`); both identities
are recorded. This filename normalization does not change the selected tiles.

R17 requires Sentinel within 365 days of the survey midpoint, unless the inherited
contract is narrower. Its allowed interval is therefore
`2024-05-17T12:00:00Z` through `2026-05-17T12:00:00Z`, intersected with the sealed
R0 interval `2026-08-01T00:00:00Z/2026-08-31T23:59:59Z`. The intersection is empty.
An online catalog request cannot produce an admissible item, so no catalog or
spectral-pixel access is needed to establish this failure. No scene or date window
is silently substituted. Sentinel validity is unmeasured/null, rather than a
fabricated numerical fraction. All four bands, scale, NDVI and B10-only mask
contracts remain recorded, but no seven-channel package or residual is built.

## Verification and result

```powershell
.venv/Scripts/python.exe -B scripts/build_sr_m3_g03_usgs3dep_group.py
.venv/Scripts/python.exe -B scripts/build_sr_m3_g03_usgs3dep_group.py --verify
```

The offline verifier authenticates saved receipts and JSON decisions only. It
does not open scientific rasters, invoke VDatum, download, reconstruct, mutate
sources or execute a model. Required downstream artifacts not reached after the
binding gate are explicit `NOT_EXECUTED` records. The result manifest seals the
inherited closure, builder, evidence, source/derived assets and required artifacts.
Incomplete unused transport files are excluded from scientific provenance.

The corrected complete transformation passed for all 409,600 valid target cells.
All 48 batches passed independent boundary-record validation. Descriptive
EGM2008-minus-NAVD88 differences, in metres, are:

| Statistic | Value |
| --- | ---: |
| Mean | -0.6326823576 |
| Median / p50 | -0.6358170092 |
| Standard deviation | 0.0186580319 |
| Minimum | -0.6588634901 |
| Maximum | -0.5609463513 |
| p01 | -0.6570422225 |
| p99 | -0.5805319709 |

Native target valid fraction is 1.0. Strict FABDEM support over the transformed
target is 0.99517822265625, above 0.95. Neither these statistics nor the rejected
execution's values influenced project, block, source, grid or datum selection.

Final status is **`REJECT_G03_SENTINEL_SUPPORT`**, binding reason
`EMPTY_STRICT_TEMPORAL_INTERSECTION`. No admissible Sentinel date exists under
both frozen intervals. G03 remains ineligible, eligible target-group count stays
2, and G01/G02 remain unchanged and eligible. All splits remain UNASSIGNED.
All prohibited-action counters remain zero. No stack, residual or G03 eligible
package was materialized. Next stage is
`S02_I16A_M3_G03_SOURCE_DIVERSE_ROUTE_REASSESSMENT`.

`M3_G03_USGS3DEP_RESULT_SHA256`:
`ee553c5bcaad4f62b5df425aa8200dc4be8f319fe6854087ee299e4add4a881e`.

Decision and sealed manifest are under
`outputs/diagnostics/S02-I16A-M3-R17-g03-usgs3dep/run01/`. Large source, runtime,
accepted derived and rejected diagnostic assets remain under
`D:/teste_fathom_SR/S02-I16A-M3-R17/`, outside Git. The result seal includes the
entire inherited closure and forensic rejected-attempt receipts; inclusion of
those diagnostic bytes does not designate them as accepted scientific outputs.

The compatible R16/R15/R14/R4/R3/R7/isolation suite passed 108 tests, with ten
historical baseline guards deselected. Those ten guards were run separately and
reproduced their expected historical `WRONG_HEAD` / `WRONG_HEAD_OR_ORIGIN`
failures against the present R17 baseline. Their assertions and sealed earlier
stages were not changed. JUnit reports are saved alongside the R17 diagnostics.

Final R17 validation passed **27 tests** (`validation_r17_final.xml`). The exact
command `.venv/Scripts/python.exe scripts/build_sr_m3_g03_usgs3dep_group.py --verify`
passed offline and read-only, authenticating 10,782 sealed input files and all 18
required artifacts against the result digest above. Ruff, `ruff format --check`
and `git diff --check` passed. The R17 tests cover independent buffer-boundary
checks, read-only verification with scientific/network/process/write operations
forbidden, and rejection of a tampered artifact. No earlier guard was weakened.

Final branch, HEAD and local origin reference remain at the authenticated
baseline. Only the three requested R17 source/document/test files are repository
changes. No commit or push was performed. The auxiliary-annex timing deviation
and rejected VDatum buffer attempt remain explicit in this report and receipts;
the rejected G03 is not represented as a fully eligible training group.
