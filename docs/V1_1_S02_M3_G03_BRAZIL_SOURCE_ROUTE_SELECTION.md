# S02-I16A-M3-R19 — Brazil-first G03 source route selection

Final status: **`NO_QUALIFIED_BRAZIL_G03_SOURCE`**. Selected source: **`NONE`**.
Fortaleza, Rio and Indaiatuba were assessed in the prescribed order using public
documents, catalog metadata and HTTP headers. None passed every mandatory gate.
No G03 target or block was constructed, no scientific elevation or spectral
pixel was read, and no heavy DEM was downloaded.

## Baseline and preservation

Branch `feature/hydrology-sr-v1.1`, HEAD and local origin reference were exactly
`48cd184b6e3a2e7ec7902f20e7581a571ef381e0`, with a clean entry working tree.
R18 was authenticated at
`888e23874dbfda6e7e35b96235920e91fb6b3157a2296eafde9beec813701122` using its
offline verifier before candidate research. Its complete inherited graph was
preserved. The R19 authentication records 10,829 inherited files; final checking
also authenticates the new evidence and builder, totaling 10,895 input receipts.
Hashing historical files as opaque bytes does not decode their scientific arrays.

G01/G02 remain unchanged and eligible, with eligible group count 2. All splits
remain UNASSIGNED. All model, training, optimizer, blind-reference and external
contact counters remain zero. No production change, commit or push occurred.
Previously closed routes were not reopened and no fourth candidate was added.

## Gate order and outcome

Within a candidate, the earliest blocker follows the mandatory gate order:
public scientific access; dataset-applicable license; bare-earth semantics;
continuous coverage; resolution; acquisition interval; horizontal reference;
vertical reference; effective vertical realization; reproducible EGM2008 route;
Sentinel metadata compatibility; and independence from the GeoSampa family.
`UNKNOWN` is not a pass. It is also not a claim that a dataset or permission
does not exist anywhere: conclusions are bounded to the authenticated evidence.

| Candidate | Earliest blocker | Additional unresolved or failing gates |
| --- | --- | --- |
| C1 `FORTALEZA_MDT_2023_IDE_SEFIN` | `DATASET_LICENSE_APPLICABILITY_NOT_AUTHENTICATED` | Continuous interior not proven; vertical realization ambiguous; EGM2008 route unproven; frozen Sentinel dates incompatible |
| C2 `RIO_MDT_LIDAR_2019_IPP` | `SCIENTIFIC_RASTER_DOWNLOAD_NOT_AUTHENTICATED` | Continuous coverage and precise flight interval unproven; vertical reference/realization absent; Sentinel dates incompatible |
| C3 `INDAIATUBA_LIDAR_MDT` | `DATASET_LICENSE_NOT_AUTHENTICATED` | Coverage, resolution, acquisition interval, horizontal/vertical references and EGM2008 route unproven; temporal/spatial Sentinel compatibility unknown |

C1 evidence and its rejection were persisted before C2 research; C2 evidence and
its rejection preceded C3 research. A qualified earlier source would stop the
sequence immediately. Each candidate has separate evidence and vertical-audit
JSONs, preserving positive facts and unresolved gates separately.

## Fortaleza

The official [MDT 2023 layer](https://ide.sefin.fortaleza.ce.gov.br/camadas/IMAGEAMENTO:mdt_2023)
identifies a bare-earth raster from airborne LiDAR collected in December 2023,
producer ESTEIO, Contract 14/2023-SEUMA, declared coverage 390 km² and minimum
density four points/m². Its description identifies SIRGAS2000 and the Imbituba
vertical datum. The matching WCS 2.0.1 DescribeCoverage metadata identifies
EPSG:31984, 0.5 m grid vectors, a 56,177 × 45,879 grid and NoData -32767.
These are metadata observations, not elevation samples or measured valid support.

The official download link responds to **HEAD 200**, content type `image/tiff`,
Content-Length 4,341,691,978 bytes. Only headers were saved. The portal labels the
button as a ZIP download, but its actual URL and response identify a TIFF;
the audit preserves this distinction rather than downloading it to investigate.

The current [official license terms](https://ide.sefin.fortaleza.ce.gov.br/licencas),
updated 29 October 2026, apply their CC BY 4.0 default to SEFIN-produced data,
subject to layer metadata exceptions, and exclude third-party institutional
layers. This MDT is attributed to a SEUMA contract and ESTEIO. The inspected
record does not authenticate whether that default covers this particular
product. Its linked ISO record, UUID `7ae47f29-3a61-44a6-8da9-39c02ea0f144`,
returned 403 through the available record/CSW interfaces. The older blanket
license wording visible in search results was not substituted for current terms.
This is an unresolved applicability gate, not a legal assertion that reuse is
forbidden. No provider was contacted.

The contract number and producer are authenticated by the official layer.
A full contract/processing/delivery report proving the effective raster height
realization was not located in bounded official searches. Same-number documents
from another municipality were excluded. The WCS band advertises the generic
unit `W.m-2.Sr-1` despite terrain semantics; the audit records that inconsistency
and does not treat it as authenticated height units.

The declared area and bounding envelope alone do not prove a continuously
covered 40.96 km² interior. No coverage-validity measurement or raster inspection
was performed to turn that unknown into a pass.

## Vertical realization audit

Imbituba names a datum origin, while SIRGAS2000/UTM identifies horizontal
coordinates. Neither alone identifies the raster's effective height type,
network adjustment, conversion model, epoch or tide convention.

The [official IBGE methodological report](https://biblioteca.ibge.gov.br/visualizacao/livros/liv101841.pdf)
was downloaded with a receipt and reviewed on PDF pages 9 and 14 (printed pages
7 and 12), including visual review. It distinguishes older normal-orthometric
heights, the normal heights resulting from REALT-2018, and geometric GNSS
heights. MAPGEO2015 and hgeoHNOR2020 are not interchangeable labels for an
unspecified dataset. Generic IBGE documentation does not prove which processing
realization was applied to Fortaleza's raster.

Fortaleza's effective realization, source conversion model, height type and
reproducible route to EGM2008 remain unauthenticated. No MAPGEO2015 or
hgeoHNOR2020 operation was selected by assumption. No geoid correction, vertical
conversion, fitted FABDEM offset, empirical mean/median, plane or best-match
comparison was executed. The same rule applies to the other candidates.

## Rio

The official [IPP/PCRJ MapServer](https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Cartografia/Modelo_Digital_de_Terreno__Lidar_2019__escala_1_10_000_/MapServer)
and its item metadata identify terrain derived from 2019 LiDAR, resampled to
5 m, EPSG:31983. The service's own `licenseInfo` explicitly states CC BY 4.0.
That grant is recorded for the identified published MDT service; no license is
asserted for an unseen raw file. Metadata, layer, iteminfo and Esri XML were
saved with exact hashes. An ArcGIS Online item lookup error body was retained
as a diagnostic rather than accepted as an item record.

No scientific raw-raster download URL or coverage/download interface was
authenticated in the consulted official records. A MapServer's supported TIFF
image export is insufficient proof of access to the original height samples.
Rendered maps, identify values and image exports were not requested.

The service authenticates the survey year, but not a sufficiently precise flight
interval, vertical datum or effective realization. Its horizontal map units,
database z precision/tolerance fields and `Supports Datum Transformation` flag
do not establish a vertical operation. No Imbituba reference was transferred
from another Rio product or year. Its bounding envelope also does not prove a
continuously covered target interior. These are additional unknowns even apart
from the earliest access blocker.

## Indaiatuba

The official [MDT page](https://www.indaiatuba.sp.gov.br/engenharia/geoprocessamento/mdt/)
describes TRIMBLE HARRIER 68i LiDAR and filtering/classification to remove
above-ground objects. It states horizontal and vertical accuracy claims, which
are not raster spacing or evidence of a vertical datum. Its linked MDT ZIP
responds to **HEAD 200**, 258,385,935 bytes; the archive body was not downloaded.

No dataset-applicable license, survey interval, grid resolution, coverage polygon,
horizontal CRS, vertical datum or effective realization was authenticated for
that specific download. The HTTP Last-Modified timestamp of 18 March 2024 was
not treated as acquisition time. A separate
[2024 procurement notice](https://www.indaiatuba.sp.gov.br/administracao/licitacoes/editais-publicados/4196/)
was captured as context; it was not linked to this existing ZIP. Its project
dates, area or technical specifications were not transferred to the download.
The final candidate received the same mandatory gates without relaxation.

## Frozen Sentinel metadata checks

The exact R18 Sentinel contract and its receipt are frozen in R19 unchanged:
Sentinel-2 L2A; B04/B03/B02/B08; cloud <=30%; one item covering the required
block; the midpoint ±365-day constraint intersected with
`2026-08-01T00:00:00Z/2026-08-31T23:59:59Z`; and temporal-offset/cloud/ID ranking.
The inherited contract's historical source-family field is preserved for identity;
it does not reopen that former target route or classify Brazilian candidates as it.

For each candidate, the [Earth Search metadata API](https://earth-search.aws.element84.com/v1/search)
was queried in that exact R0 interval and completely paginated. Only item IDs,
timestamps, cloud metadata, footprints and band-asset metadata were inspected.

| Candidate region | Metadata items | Temporal compatibility |
| --- | ---: | --- |
| Fortaleza | 16 | False: December 2023 cannot satisfy the frozen offset and August 2026 interval |
| Rio | 8 | False: any acquisition reference within 2019 is too early |
| Indaiatuba | 32 | Unknown: the target acquisition interval and coverage are unauthenticated |

Fortaleza's month and Rio's year were represented as conservative calendar
envelopes for rejection arithmetic. Their envelope midpoints are diagnostic
values, not invented exact flight timestamps. Even the latest possible reference
within either envelope plus 365 days is before August 2026. Thus the negative
temporal result holds for every possible date within the authenticated month or
year, without changing the frozen rule. Rio's precise-interval gate remains
unknown rather than being promoted by that diagnostic calculation.

The regional discovery boxes are not frozen G03 blocks. Rio uses the official
item extent; Fortaleza's box encompasses the described raster extent; Indaiatuba's
box is a regional discovery envelope and is not claimed as a target footprint.
No spatial-compatibility pass was manufactured when temporal eligibility or
source coverage was unresolved. No scene, band, cloud threshold, coverage rule
or acquisition date was replaced after inspection. No pixels, NDVI, residuals,
slope, curvature, terrain difficulty, hydrology or model performance informed
the decision.

## Artifacts, verification and next stage

Required JSONs and all small source documents, metadata, HTTP receipts, failed
retrieval diagnostics and document-review files are under
`D:/teste_fathom_SR/S02-I16A-M3-R19/`. There are nine unconditional sealed
artifacts. No `m3_g03_selected_brazil_source_contract.json` exists because no
source was selected. Source receipts distinguish successful metadata responses,
HEAD-only access, 403 errors and the rejected WCS-version exception.

```powershell
.venv/Scripts/python.exe scripts/qualify_sr_m3_g03_brazil_source_route.py --verify
```

Verification authenticates the saved evidence and inherited closure offline and
read-only. It performs no downloads, source selection, clock lookup, scientific
recomputation, raster decoding or model execution. The sealed builder refuses
further research or mutation; the earlier metadata-fetch commands were used
before sealing. A subsequent invocation without `--verify` is refused.

`M3_G03_BRAZIL_SOURCE_ROUTE_RESULT_SHA256`:
`186d2c81d00552eaa27269fe9c763fc8886f07e82d93981784207a4fd694d601`.

Next stage: **`S02_I16A_M3_G03_BRAZIL_SOURCE_ROUTE_REASSESSMENT`**. This stage is
named only; no new candidate or external contact is initiated.

The exact offline verification command passed, authenticating all 10,895 input
receipts and nine required artifacts. All **29 R19 tests passed**; the report is
`D:/teste_fathom_SR/S02-I16A-M3-R19/validation_r19.xml`. Tests cover the baseline
and R18 identity, full inherited preservation, fixed order and early stopping,
unknown realization and horizontal/vertical separation, temporal nonintersection,
binary-body guards, HEAD-only access, GeoSampa independence, frozen-window and
vertical-audit tampering, and read-only verification with network, clock,
subprocess, raster and write operations forbidden.

Ruff, `ruff format --check`, `git diff --check` and whitespace checks passed.
HEAD and origin remain at the authenticated baseline. Only the three requested
R19 document/builder/test files are repository changes. No commit or push was
performed; scientific source arrays and previous stage seals remain unchanged.
