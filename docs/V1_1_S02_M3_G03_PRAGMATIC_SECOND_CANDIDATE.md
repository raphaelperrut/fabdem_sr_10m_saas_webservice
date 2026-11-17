# S02-I16A-M3-G03 — Pragmatic second candidate

Result: **`REJECT_MEDELLIN_TARGET`**. Earliest hard failure:
**`SCIENTIFIC_RASTER_INACCESSIBLE`**. No real G03 group was built.

The failure is limited to technical acquisition through the official routes
encountered in this run. It does not establish global unavailability or poor
physical quality of the Medellín DTM. No documentary uncertainty, old temporal
rule or incomplete vertical realization caused rejection.

## Baseline and immutable history

Branch: `feature/hydrology-sr-v1.1`. Expected and observed HEAD:
`30cb15ed45dad5e89d65e89529715d9076987811`. The entry working tree was clean.

The Bogotá result was authenticated at SHA256
`10965be4151bd470502aca399bd5f0a7e61db96fd894ef9ccc14616590607f06`.
Its historical verifier ran successfully before source research. Only its
in-memory baseline guard was temporarily replaced by this stage's independently
enforced HEAD/branch guard; no historical file was edited.

Bogotá remains `REJECT_BOGOTA_TARGET`, with earliest hard failure
`SCIENTIFIC_RASTER_INACCESSIBLE`. Its failure is preserved as an access failure,
with no inference about terrain quality. Every Bogotá work-directory file,
including the validation report, is frozen in the new inherited receipt graph.
The complete inherited input graph also preserves G01/G02 and all prior seals.
Historical scientific files are hashed as opaque bytes, without decoding arrays.

G01/G02 remain unchanged and eligible; eligible count stays **2**. All splits
remain UNASSIGNED. No split assignment, production change, training, model
forward, optimizer step, provider correspondence, commit or push occurred.
No GEM-15, other rejected source family, replacement DTM year or third candidate
was used. The next candidate is not chosen in this stage.

## Official source identification

The [Alcaldía's DTM catalog](https://www.medellin.gov.co/giscatalogacion/srv/resources/registries/vocabularies/Tipo/concepts/DTM)
identifies **Modelo Digital de Terreno (DTM) de Medellín – Resolución 1m Año 2025**,
derived from City Planner 3D Urban, provider Procalculo/LuxCarta. Its description
excludes buildings and vegetation, states 1 m resolution and labels the model
as TIFF. These official product descriptions support bare-earth semantics and
the intended nominal resolution; no scientific TIFF header or data body was
obtained to verify them independently.

The catalog's `WGS84 / UTM Zona 18 Norte` describes horizontal referencing. It
does not establish the type or datum of Z. The vector City Urban service's
separate EPSG:9377 label was not transferred to the DTM. No original-raster CRS,
valid-data footprint or continuous 6.4 km square was invented from municipal
extents or another dataset's geometry.

The source evidence records `SOURCE_URL`. `DOWNLOAD_URL_OR_SERVICE`, `FILE_NAME`,
`FILE_SIZE` and `SHA256` are explicitly null because no verified scientific
delivery or original raster was obtained. Attempted official entry points and
their receipts are listed separately. A catalog's TIFF label is not a file hash.

## Acquisition attempts and evidence limits

All source discovery used official Alcaldía domains. Anonymous direct HTTP GET
probes used 10-second connection and 40-second read timeouts. Their exact
responses or errors were saved before the decision.

| Official route | Direct execution-host result |
| --- | --- |
| DTM catalog resource | `ConnectTimeout` |
| ArcGIS service directory | `ConnectTimeout` |
| GeoNetwork metadata search API | `ConnectTimeout` |
| GeoNetwork CSW records query for DTM | `ConnectTimeout` |
| City Urban 2025 service metadata | `ConnectTimeout` |
| GeoMedellín landing page | `ConnectTimeout` |
| Canonical non-www Alcaldía catalog host | `ConnectTimeout` |
| `banco_de_imagen` directory | `ConnectTimeout` |
| `ServiciosImagen` directory | `ConnectTimeout` |
| Official ArcGIS portal item search for DTM 2025 | `ConnectTimeout` |

The separate Earth Search API-root connectivity control returned **HTTP 200**;
its exact body and headers were retained. It is not a Medellín data source or a
Sentinel scene query. The source failures are not represented as HTTP 404/403:
no HTTP response was received by these direct probes.

Public web-tool inspection exposed some official metadata despite the execution
host's failures:

- The [official service-directory JSON](https://www.medellin.gov.co/servidormapas/rest/services?f=pjson)
  listed the imagery-bank and imagery-service folders. Those observed folders
  were followed, rather than inventing a scientific TIFF filename.
- [City Urban 2025 MapServer](https://www.medellin.gov.co/servidormapas/rest/services/mapas_nacionales/VM_Cartografia_City_Urban_2025/MapServer)
  exposes vector transport, hydrography, vegetation, building and water-body
  layers. Its supported TIFF export format is a rendered-map capability, not
  authenticated delivery of DTM elevation samples. No export or identify values
  were requested, and the vector layers were not substituted for the DTM.
- The [official imagery-bank directory](https://www.medellin.gov.co/servidormapas/rest/services/banco_de_imagen)
  redirected to the Alcaldía's ArcGIS sign-in endpoint. No credentials or
  authenticated session were used. The separate
  [imagery-services directory](https://www.medellin.gov.co/servidormapas/rest/services/ServiciosImagen)
  returned HTTP 503 through public web inspection. The initial general service
  directory query also returned 503, while its JSON representation was readable.
- The official catalog search and portal item-search alternatives did not expose
  a usable raw-raster delivery through the available tools.

All encountered acquisition/discovery routes failed to yield scientific DTM
samples in this run. This is not a claim that every unobserved official endpoint
was tested. No mirror was used and no provider was contacted. No raster pixels
were downloaded, decoded or fabricated.

Web-tool observations are explicitly transcribed observations with hashes of
the saved JSONs. They do **not** claim original HTML/XML source-byte hashes;
`original_document_sha256` is null. Direct request receipts separately preserve
actual errors or actual response bytes. This distinction is retained by the
offline verifier.

## Pragmatic uncertainties

Five documentary issues remain `SOFT_UNCERTAINTY`, independently of access:

1. Acquisition timing: only year 2025 is used. The operational midpoint is
   `2025-07-02T12:00:00Z`, with `TARGET_DATE_STATUS = SOFT_UNCERTAINTY_YEAR_ONLY`.
2. Incomplete vertical realization: horizontal WGS84/UTM 18N is not treated as Z.
3. Incomplete production/acquisition chain: no full contractual reconstruction
   is required to attempt the build.
4. License applicability: the [official GeoMedellín portal](https://www.medellin.gov.co/geomedellin)
   announces Creative Commons adoption under circular 202660000054 of 2026.
   That portal-wide context is not asserted as a dataset-specific license grant
   for an unobserved raster. No explicitly incompatible license was found;
   incomplete applicability did not cause a hard fail.
5. Incomplete original-header and useful-footprint metadata: no area, unit, CRS
   or coverage error is inferred solely from their absence.

The result contains one hard issue: actual technical access failure. The builder
refuses to seal this rejection from documentary issues alone and requires the
saved failed-request evidence plus the successful connectivity control.

## Unreached scientific stages

Following the requested order, acquisition failure precedes block selection.
No 6.4 × 6.4 km block was frozen. `BLOCK_ID`, actual bounds and native raster CRS
are null. Selection was not influenced by Z, slope, residuals, Sentinel
appearance or model performance.

No vertical interpretation was frozen or executed. `VERTICAL_STATUS` is
`NOT_REACHED`, with no FABDEM comparison, offset calibration, plane fitting,
mean/median correction or best-match transform. Unknown realization alone was
not declared technically impossible.

The prospective Sentinel contract preserves the pragmatic ±3-calendar-year
policy: `2022-07-02T12:00:00Z/2028-07-02T12:00:00Z`, L2A B04/B03/B02/B08,
nearest-date/cloud/ID ordering among scenes with cloud ≤30%, and explicit
lowest-cloud fallback only with later valid-pixel confirmation. The old frozen
August-2026/365-day hard gate is not applied. No scenes or spectral assets were
queried or selected because the target was not obtained.

T10, FABDEM B10, Sentinel bands, NDVI, the 7 × 640 × 640 tensor and residual were
not built. Required policies are stored as requirements, not as existing output
arrays: 95% local/native support and 95% target validity, no large-gap filling,
FABDEM V1-2 M3/R4 strict bilinear directly to T10 with no /100 or round2, existing
reflectance scaling and NDVI formula, and channel 7 equal to B10 validity alone.

Target/FABDEM/Sentinel fractions, T10/B10 statistics and residual mean, median,
MAE, RMSE and all requested percentiles are null. Gradient, discontinuity,
nodata, vertical-sanity and visual artifact checks were not run. No physical
suitability judgment is made without scientific outputs.

## Implementation, tests and verification

Only the three requested second-candidate repository files are created. The
builder reuses the immutable pragmatic policy/numerical helpers from the Bogotá
script; its Medellín block wrapper changes only the group identity. It does not
write to Bogotá's directory or reinterpret its result.

Tests cover HEAD and Bogotá authentication; preservation of every Bogotá file
and the G01/G02 closure; official-source host restrictions; metadata-only block
selection; ±3-year Sentinel bounds and deterministic cloud ordering; vertical
freeze before comparison; rejection of FABDEM fitting; correct seven-channel
assembly and B10-only channel 7; local support thresholds; deterministic
synthetic rebuild; real transport evidence required for rejection; refusal of
documentary-only rejection; hash tampering; and offline/read-only verification.
Synthetic numerical tests do not constitute a real Medellín group build or an
actual-source deterministic-rebuild result, which remains not reached.

All requested JSONs are under
`D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03-MEDELLIN/`, alongside the auxiliary
authentication, manifest, immutable evidence and validation report. The result
hash is SHA256 of `result_manifest.json`, recorded as
`M3_G03_PRAGMATIC_SECOND_RESULT_SHA256` in `decision.json`, without a circular
self-hash.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_g03_pragmatic_second_candidate.py --verify
```

Verification is offline and read-only. It authenticates HEAD, the historical
Bogotá result, all inherited inputs and Bogotá files, new evidence, result seal,
zero activity counters and explicit unreached-stage artifacts. It does not
query services, download data, decode arrays, execute a model, rebuild scientific
products or write artifacts. Git optional index locks remain disabled.

Next stage: **`S02_I16A_M3_G03_PRAGMATIC_THIRD_CANDIDATE`**. This stage is named
only. The third candidate will be decided separately.
