# S02-I16A-M3-G03 — Pragmatic target qualification

Result: **`REJECT_BOGOTA_TARGET`**. Earliest hard failure:
**`SCIENTIFIC_RASTER_INACCESSIBLE`**, limited to a real technical acquisition
failure from this execution environment. **G03 was not built.** This does not
establish that Bogotá's original terrain raster is physically unsuitable or
unavailable to every user.

The old R20 temporal hard reject was waived. Approximate dates, incomplete
production metadata and incomplete vertical realization were classified as
`SOFT_UNCERTAINTY`. None caused the rejection. The binding failure was actual
HTTP connection timeouts on the source access routes, including the download
entry. No empirical result is fabricated to turn an incomplete build into a pass.

## Authentication and preservation

Branch: `feature/hydrology-sr-v1.1`. Entry HEAD:
`be11b96f9f4ec0fbf24dd7a7b13a2f36eb04867d`; entry working tree was clean.
R20 was authenticated at result SHA256
`8468ed9f774745a2d6352bd997e7097bbcc3d1c83492e36fafb3d28ec7a778a1`.
The historical R20 verifier ran successfully before public source research. Its
baseline guard was replaced only in memory by the new stage's independently
enforced HEAD/branch guard. No historical script, contract, result or policy
was rewritten on disk.

The full inherited input/artifact closure is retained in
`g03_r20_authentication.json` and in the final manifest. Historical scientific
files are hashed as opaque bytes without decoding their arrays. G01/G02 remain
unchanged and eligible. `M3_ELIGIBLE_TARGET_GROUP_COUNT = 2` because this attempt
did not produce a third group. All three splits remain UNASSIGNED;
`SPLITS_ASSIGNED = false`; `PRODUCTION_CHANGE = false`.

Real target/FABDEM/Sentinel pixel reads, new scientific target download bytes,
model forwards, training and optimizer steps are zero. No correspondence with
providers occurred. GEM-15, 3DEP, BHGEO, GeoBases, SIGSC and PE3D were not reopened.
No second candidate was evaluated. No commit or push was made.

## Bogotá source and documentary uncertainties

The [official IDECA product record](https://ideca.gov.co/mapas/imagenes-de-sensores-remotos/inventario-mdt05)
describes the 2025 MDT as bare-earth terrain excluding vegetation and buildings.
It identifies approximately 44,500 ha of urban/expansion coverage at 1 m, plus
separate 5 m and 10 m domains. Those public claims support the intended product
identity; they do not prove a continuously valid interior or justify including
coarser areas in a 1 m block.

The [official resource record](https://datosabiertos.bogota.gov.co/dataset/modelo-digital-de-terreno-de-la-ciudad-de-bogota-ano-2025/resource/944b3f75-1caa-4103-ae24-2a557ab26b6b?view_id=ad6bc578-b976-4265-add4-16d2fd223bf5)
identifies WMS resource `944b3f75-1caa-4103-ae24-2a557ab26b6b`, dataset
`829501b5-96a2-4f1f-bae5-2dc6ea4f053e`, with Creative Commons Attribution 4.0.
The public CC BY 4.0 statement was accepted for the intended research use;
full contractual license reconstruction was not required. No explicitly
incompatible license was found.

Five uncertainties are recorded separately:

1. Approximate acquisition date. The known product year is 2025. Its calendar
   midpoint, `2025-07-02T12:00:00Z`, is an explicit approximation. The older indexed
   January–March capture statement is not enforced as exact timing.
2. Incomplete production chain. No full survey-contract reconstruction is required.
3. Incomplete vertical realization. This is soft by itself; no unsupported vertical
   operation is invented before obtaining the source.
4. Incomplete original-raster and usable-footprint metadata. The catalog's
   EPSG:4326 envelope is not assumed to be the raster's native horizontal CRS or
   a valid-data mask. Horizontal coordinates do not prove a vertical reference.
5. Waiver of the former temporal hard gate. The old fixed August-2026/365-day
   constraint is not applied in this stage.

The public catalog and directory observations are saved as explicit web-tool
transcriptions. Their SHA256 receipts authenticate the saved observations;
**they are not hashes of original HTML documents**. Original-document hashes
are null where no original HTTP body was obtained.

## Actual acquisition failure

Anonymous direct GET probes were executed with a 10-second connection timeout
and 30-second read timeout. Each response or transport error is preserved in a
separate immutable receipt.

| Route | Actual direct result |
| --- | --- |
| Earth Search API root, connectivity control | HTTP 200; exact response body and headers saved |
| Bogotá CKAN package API, using the dataset UUID | `ConnectTimeout`; no HTTP status or body |
| Bogotá CKAN resource API, using the resource UUID | `ConnectTimeout`; no HTTP status or body |
| Official Catastro ArcGIS directory | `ConnectTimeout`; no HTTP status or body |
| IDECA MDT2025 product page | `ConnectTimeout`; no HTTP status or body |
| CKAN resource download entry | `ConnectTimeout`; no HTTP status or body |

The in-app browser fallback also displayed `ERR_CONNECTION_TIMED_OUT` for the
official IDECA product page. No firewall, proxy, DNS or certificate protection
was changed. Public web-tool extracts remained accessible for some source pages,
but they do not provide downloadable scientific raster samples to the builder.

The [official ArcGIS directory](https://serviciosgis.catastrobogota.gov.co/arcgis/rest/services)
was also inspected through public web metadata, including its imagery,
topography and territorial-planning folders. No inspected service was
authenticated as the selected 2025 scientific raster. Older terrain services
were not substituted. Bounded official-source searches did not establish another
usable scientific delivery for this exact product.

The WMS listing alone is **not** treated as a hard fail. The source cannot be
acquired through the available execution routes in this run; the actual
connection failures are the technical blocker. The result does not claim a
global absence of scientific downloads, and it makes no adverse finding about
the target's elevation quality.

## Stages not reached

No block was frozen: a catalog envelope or total area cannot be substituted for
the usable 1 m urban domain. `BLOCK_ID`, actual bounds and actual raster CRS are
null. No scientific evaluation occurred before block freeze.

No T10, FABDEM subset, Sentinel scene, residual or 7-channel tensor was built.
The required output shapes and policies are recorded as requirements, never as
existing arrays. Target/FABDEM/Sentinel valid fractions and all empirical
statistics are null, rather than zero or synthetic observations.

No vertical method was selected, frozen or executed, and no FABDEM diagnostic
comparison occurred. The missing realization is not classified as a hard fail.
No FABDEM mean/median offset, plane, empirical fit or best-match datum was used.

The new Sentinel policy is recorded independently of the failed historical rule:
Sentinel-2 L2A, B04/B03/B02/B08, ±3 calendar years around the approximate reference,
preference for cloud ≤30% and deterministic nearest-date/cloud/ID ordering.
When no clear scene exists, lowest-cloud metadata takes precedence and later
pixel-validity confirmation remains mandatory. The prospective policy window
is `2022-07-02T12:00:00Z/2028-07-02T12:00:00Z`; it was not queried for scenes.
The Earth Search root control is a connectivity probe, not a scene selection.

## Implementation and tests

The builder contains separate, testable numerical and policy components:
deterministic geometry-only block selection; calendar-year Sentinel bounds and
explicit cloud fallback; aligned 100-cell area means with ≥95 valid 1 m cells;
whole-block validity fractions; immutable vertical-decision receipts before
residual diagnostics; and the frozen seven-channel order and NDVI formula.
Channel 7 is B10 validity alone. Synthetic tests exercise these components;
they are not evidence that a real G03 tensor or empirical validation exists.

Post-freeze diagnostic code reports T10/B10 statistics, residual mean, median,
MAE, RMSE and p01/p05/p50/p95/p99, adjacent differences, row/column medians and
nodata connected components. A near-constant offset of at least 30 m with a
p95–p05 spread no greater than 10 m triggers a diagnostic failure, without
changing the vertical method. These routines were not run on real source data.
Visual checks of stripes, seams, spikes, sign, units, alignment and water-related
pathologies remain not reached because there are no scientific outputs.

The tests cover HEAD/R20 authentication; immutable G01/G02 receipts; soft-gap
classification; deterministic block placement without performance inputs;
Sentinel ±3-year bounds and cloud fallback; vertical freeze and tampering;
forbidden FABDEM fitting; seven channels and B10-only channel 7; target validity
thresholds; deterministic synthetic rebuild; actual transport evidence required
for rejection; result tampering; and offline/read-only verification.

Actual-source deterministic rebuild and empirical acceptance remain not reached.
No claim of real-corpus qualification follows from the synthetic tests.

## Artifacts, verification and next stage

All required JSONs are under
`D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03/`:
`g03_source_evidence.json`, `g03_block_contract.json`, `g03_vertical_decision.json`,
`g03_sentinel_selection.json`, `g03_build_manifest.json`,
`g03_empirical_validation.json`, and `decision.json`. The auxiliary
`g03_r20_authentication.json`, `result_manifest.json`, evidence files and test
report preserve authentication and validation details.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_g03_pragmatic.py --verify
```

Verification is offline and read-only. It checks the current baseline, R20 seal,
complete inherited closure, saved HTTP evidence, technical-failure basis,
artifact hashes and zero scientific/model/contact activity. It does not query
web services, acquire data, reconstruct a block, decode rasters, recompute
scientific statistics or write files. Git optional index locks are disabled.
The result SHA256 is the hash of `result_manifest.json`, stored in the decision
as `M3_G03_PRAGMATIC_RESULT_SHA256`; the decision is verified against that seal.

Next stage: **`S02_I16A_M3_G03_PRAGMATIC_SECOND_CANDIDATE`**. This names the next
stage only; no second candidate is accessed in this execution.

Only the three requested pragmatic-stage repository files are created. G01/G02,
production code and all prior results are unchanged.
