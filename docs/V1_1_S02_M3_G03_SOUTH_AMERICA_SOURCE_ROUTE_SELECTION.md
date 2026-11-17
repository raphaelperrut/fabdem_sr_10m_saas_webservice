# S02-I16A-M3-R20 — South America G03 source route selection

Result: **`NO_QUALIFIED_SOUTH_AMERICA_G03_SOURCE`**. Selected source: **`NONE`**.
All three candidates were closed at the first mandatory gate, Sentinel temporal
compatibility. No G03 block was frozen or built. Next stage:
**`S02_I16A_M3_G03_GLOBAL_SOURCE_ROUTE_SELECTION`**. That stage is named only.

## Authentication and preservation

The branch is `feature/hydrology-sr-v1.1`; the entry working tree was clean and
HEAD was `ef6dbc36c5bc607e9711f83fd299ad92e40710be`. R19's result manifest was
authenticated at SHA256
`186d2c81d00552eaa27269fe9c763fc8886f07e82d93981784207a4fd694d601`.
The inherited R19 verifier passed before candidate evidence was persisted.
The R20 authentication includes the complete R19 input/artifact closure and
its decision and manifest, preserving G01/G02 and all earlier sealed inputs.
Historical scientific files are hashed as opaque bytes; no arrays are decoded.

G01/G02 remain immutable and eligible. `M3_ELIGIBLE_TARGET_GROUP_COUNT = 2`;
all splits remain UNASSIGNED; `SPLITS_ASSIGNED = false`;
`REAL_MODEL_FORWARDS = 0`; `M3_TRAINING_STEPS = 0`;
`PRODUCTION_CHANGE = false`; `EXTERNAL_CONTACT_ALLOWED = false`.
Target/FABDEM elevation pixel reads and Sentinel spectral pixel reads are zero.
No heavy DEM, scientific raster, Sentinel band or model was downloaded or opened.
No provider correspondence, commit or push occurred. No rejected R16–R19 route,
GEM-15 or fourth candidate was evaluated.

## Frozen Sentinel contract

R20 copies the exact `contract` object from R19 and records the inherited file's
receipt. It preserves collection `sentinel-2-l2a`, L2A product, B04/B03/B02/B08
and red/green/blue/nir asset identities, cloud threshold 30%, single-item full
block coverage, ranking by absolute temporal offset, cloud metadata and item ID,
and the fixed interval `2026-08-01T00:00:00Z/2026-08-31T23:59:59Z`.
The target reference remains the midpoint of the project acquisition extent,
with a maximum absolute offset of 365 days. No historical field is changed.

For rejection only, calendar envelopes bound every possible acquisition
reference date. If even the latest possible date plus 365 days precedes
1 August 2026, the frozen midpoint rule cannot pass. The envelope is not treated
as an exact flight interval. An unknown acquisition interval cannot pass either;
it also cannot justify a definite claim of temporal incompatibility.

No Sentinel catalog item query is needed after proven temporal nonintersection,
or when the target acquisition interval itself cannot be authenticated. All
candidate `items` arrays are empty and `item_query_performed` is false. No item
was ranked or selected and no footprint coverage pass is claimed. This is an
early metadata gate, with no Sentinel asset retrieval.

## Ordered gates and decisions

The evaluator invokes gates lazily in this exact order: Sentinel metadata;
scientific raster access/download; dataset license; bare-earth semantics;
continuous area at least 40.96 km²; T10 resolution suitability; acquisition and
provenance; horizontal reference; vertical reference and realization;
deterministic EGM2008 route; independence from G01/G02/GeoSampa. `UNKNOWN` fails
qualification. A failed or unknown hard gate leaves all later gates
`NOT_REACHED`. A qualified source stops candidate evaluation immediately.

| Order | Candidate | Sentinel compatibility | Earliest blocker |
| --- | --- | --- | --- |
| C1 | `BOGOTA_MDT_2025_IDECA` | false | `FROZEN_OFFSET_WINDOW_NONINTERSECTION` |
| C2 | `MEDELLIN_DTM_2025` | unknown / JSON null | `ACQUISITION_INTERVAL_NOT_AUTHENTICATED` |
| C3 | `URUGUAY_IDEUY_URBAN_MDT_2017_2018` | false | `FROZEN_OFFSET_WINDOW_NONINTERSECTION` |

C1's evidence and vertical-audit artifacts were persisted before C2 research;
C2 was closed before C3 research. Each vertical audit explicitly records that
the vertical gate was not reached, with no authenticated height type, datum or
realization, and no transformation executed. `NOT_REACHED` is not a negative
assertion about a dataset's license, downloads or vertical reference.

## Bogotá

The [official IDECA record](https://ideca.gov.co/mapas/imagenes-de-sensores-remotos/inventario-mdt05)
identifies the Bogotá 2025 MDT. The indexed extract of the
[official Catastro presentation](https://www.catastrobogota.gov.co/sites/default/files/archivos/Presentaci%C3%B3n%20Ortofoto%20Bogot%C3%A1%202025.pdf),
in its MDT temporal-resolution table, identifies the first capture window of
2025, January–March. R20 uses the conservative envelope
`2025-01-01T00:00:00Z` through `2025-03-31T23:59:59Z`. Even its latest possible
reference plus 365 days is `2026-03-31T23:59:59Z`, before the frozen August window.

The original PDF and direct IDECA HTTP retrieval timed out in this session.
The evidence therefore retains a transcribed official indexed temporal extract
and a public web-tool catalog observation. Their SHA256 receipts authenticate
the saved observations, **not the original PDF/HTML bytes**; original-document
hashes are explicitly null. This limits provenance confidence and is recorded
in the candidate evidence. No private mirror or third-party date was substituted.
The PDF skill was consulted for text extraction, but local extraction could not
proceed because the original document was unavailable.

The later scientific-download, applicable-license, bare-earth, 1 m urban-domain,
6.4 × 6.4 km continuous block and vertical gates were not run after this blocker.
The catalog's positive product claims are not promoted to gate passes.

## Medellín

The [official Alcaldía DTM catalog](https://www.medellin.gov.co/giscatalogacion/srv/resources/registries/vocabularies/Tipo/concepts/DTM)
identifies the 2025 City Planner 3D Urban DTM from Procalculo/LuxCarta.
The consulted public description establishes a product year, but does not
authenticate the actual DTM acquisition start and end. Bounded official-domain
queries for capture dates, temporal metadata and the exact DTM title did not
resolve that interval. Direct HTTP retrieval timed out; public web opening of
the resource failed, the SPA exposed a JavaScript shell and the metadata search
API was unavailable through the web tool. These limitations are preserved.

A [related official orthoimage record](https://www.medellin.gov.co/giscatalogacion/srv/resources/datasets/2a1a15b2-4274-401a-854b-68cccf0a8435)
lists satellite-image acquisition dates in 2023–2025 and says the orthorectification
uses the 2025 DTM/DSM. This does not establish the acquisition lineage of the
DTM itself. Those dates were not transferred to the candidate. Neither the
catalog year nor a publication/update date was invented as a flight interval.

Sentinel compatibility is therefore **unknown**, not a proven nonintersection.
The earliest gate fails closed for insufficient authenticated acquisition
metadata. This conclusion is bounded to the evidence accessible in this session;
it does not establish that better documentation cannot exist. No later gate was
run. In particular, `Datum WGS84 / UTM 18N` was not interpreted as proof that Z
is a WGS84 ellipsoidal height.

## Uruguay

The [official IDE urban MDT resource](https://catalogodatos.gub.uy/es/dataset/ide-ortofotos-urbano/resource/c3267e79-10b7-4c69-80be-060aa851dd10?view_id=47278bbb-ac3a-4b52-bb3e-79005eecdd9c)
explicitly identifies the aerophotogrammetric survey of 2017–2018. The resource
ID is `c3267e79-10b7-4c69-80be-060aa851dd10`, in dataset
`e5e7ef3d-569d-4a86-98bb-4b2b7a037d35`, maintained by IDE Uruguay.
The latest possible date in the conservative survey envelope, plus 365 days,
is `2019-12-31T23:59:59Z`, well before August 2026. The catalog's 2026 update
timestamp does not alter the survey date.

The candidate was rejected immediately. Its DAG applicability, scientific tile
download, same-survey continuous area, bare-earth semantics, horizontal and
vertical production references were not authenticated as gate passes. In
particular **EGM2008 is not assumed**; the production vertical audit was not
reached after the temporal failure. No geoid or datum transformation was run.

## Artifacts and offline verification

The work directory is `D:/teste_fathom_SR/S02-I16A-M3-R20/`. It contains
`m3_r19_authentication.json`, `m3_g03_frozen_sentinel_contract.json`,
`m3_g03_south_america_candidate_evidence.json`, separate `m3_g03_bogota_*`,
`m3_g03_medellin_*` and `m3_g03_uruguay_*` evidence/vertical-audit JSONs,
`decision.json`, and an auxiliary `result_manifest.json` sealing the nine
required artifacts, source observations and complete inherited closure.
No selected-source contract exists because no source qualified.

Each source observation records an official URL, evidence limitations, transport,
retrieval time and a receipt. Observation hashes never masquerade as original
document hashes. The result hash is the SHA256 of `result_manifest.json`, stored
as `M3_G03_SOUTH_AMERICA_SOURCE_ROUTE_RESULT_SHA256` in `decision.json`.
This avoids a circular self-hash; the decision is checked against the manifest.

```powershell
.venv/Scripts/python.exe scripts/qualify_sr_m3_g03_south_america_source_route.py --verify
```

Verification is offline and read-only: it authenticates HEAD, R19, the complete
inherited graph, frozen contract, evidence, gate ordering, zero activity counters
and result seal. It uses only saved metadata arithmetic and opaque-byte hashing;
no scientific recomputation, downloads, web access, raster decoding, model
execution or artifact writing occurs. Git optional index locks are disabled.
Research and sealing refuse to modify a closed run. The test module covers the
required order, first-pass stopping, temporal fail-fast behavior, vertical versus
horizontal evidence, GeoSampa independence, baseline and hash tampering, frozen
rules, forbidden binary endpoints, scientific isolation and read-only verification.

Only the three requested R20 repository files are created. No production code,
earlier artifact or source contract is changed.
