# S02-I16A-M3-R16 — BHGEO MDT 2015 qualification

R16 stops at **BLOCKED_G03_LICENSE**. The anonymous 2015 MDT delivery exists,
but applicable terms permitting scientific analysis, transformation and internal
ML training could not be authenticated for its exact XYZ files. This is an
evidence gate failure, not a finding that PBH legally prohibits those uses.
G03 is ineligible; the eligible group count remains **2**.

## Baseline and preservation

Branch `feature/hydrology-sr-v1.1`, HEAD and local origin reference are exactly
`1c7a0a215d758ce5f0447caf7345c2f5bb6da36b`. The working tree was observed clean
before creating the three requested R16 files. Subsequent entry checks permit
only those files. There is no commit, push, production action or external contact.

The R15 result is authenticated against
`67651b0b6d3b36b7b6f842a9a24404c3397f5bd789042ddc1ffa382a468074de`, with
`PASS_SECOND_REAL_GROUP_BUILT` and two eligible groups. Both R14 and R15 closed
provenance graphs are authenticated by SHA256, bytes and nanosecond mtime before
evidence acquisition and again before sealing. G01/G02 targets, source files,
FABDEM, Sentinel, manifests, statistics and arrays are read only as opaque bytes
for hashing. Their scientific values are not decoded or used for selection.

G01 is `M3_G01_GEOSAMPA_MDT2020_E326720_N7390300`.
G02 is `M3_G02_GEOSAMPA_MDT2020_E321480_N7346470`.
Both remain eligible and `UNASSIGNED`. All split assignments remain deferred.

## Official evidence and its limits

The [PBH cartographic archive](https://prefeitura.pbh.gov.br/bhgeo/acervo-cartografico)
publishes a 2015 laser-survey point-cloud link under the MDT/MDS heading.
The linked [2015 folder](https://drive.google.com/drive/folders/1Z3k1Y-myviV5anT8at83VT9uqMVUFLkv)
is anonymously readable, with separate MDT and MDS folders. The
[MDT folder](https://drive.google.com/drive/folders/1lCNzaPZjPoSdYhwUyZ5ABKvs381ExpHn)
lists `MDT_*.xyz` files. Only folder HTML was retrieved; MDS files were never
requested. The first HTML page is a partial listing, not an authenticated complete
articulation, file count, point count or footprint. XYZ is a listing observation,
not a decoded source-format probe.

The official [Mapa Altimétrico 2015 catalog](https://ckan.pbh.gov.br/fr/dataset/mapa-altimetrico-2015)
describes terrain, EPSG:31983 and interpolation from 2015 LiDAR, and directs
readers to the archive's MDT/MDS section. Its indexed license field reads
“Aucune licence fournie” (no license supplied). This related derived-product
catalog does not establish a license for the exact XYZ delivery. The archive
page and folder listing also did not supply authenticated applicable terms.

PBH's general open-data guidance discusses broad reuse and dataset-specific
conditions; its scope and any additional terms for the exact XYZ delivery remain
unverified. CC BY labels on other municipal layers and third-party copies cannot
fill that gap. No commercial deployment rights are inferred.

Direct anonymous HTTP to PBH pages/catalog/terms returned 403 during this run.
Those responses are saved as failures, not passed off as metadata. Official page
content and indexed catalog evidence were available through the web tool.
Saved web captures are explicitly labeled tool extracts/search-index snapshots;
they are not original live server HTML or proof of current complete metadata.
The script separately saves the real HTTP bytes, status, URL, UTC retrieval time
and file receipts. No login, connected account, private API or provider contact
was used.

PBH's 2017 geodetic explanation ties the 2015 update to SIRGAS2000. It does not
prove the XYZ vertical datum, height type, native reduction/geoid realization
or reproducible EGM2008 operation. Those remain secondary unresolved items;
the earliest binding blocker is the license. Imbituba and MAPGEO2015 are never
inherited from GeoSampa or inferred from horizontal CRS or FABDEM residuals.

## Stop boundary and artifacts

The exact-license gate stops before the source probe. No target file, point Z,
scientific raster, FABDEM tile or Sentinel pixel was downloaded/read for G03.
No block was selected, no source footprint was invented, and no package was built.
All required downstream JSON filenames exist with `NOT_EXECUTED` and the binding
license gate. Unknown support fractions, area, vertical fields, distances and
overlap are null, rather than fabricated zeros or failed numerical measurements.

The source-family audit distinguishes PBH/PRODABEL BHGEO 2015 from PMSP GeoSampa
MDT2020. Contractor identity is unproven. Family diversity alone does not establish
group eligibility or a completed geographic independence audit.

Scientific-read, model-forward, training, optimizer, PEC, I15, M3_CONFIRM, email,
message and provider-contact counters remain zero. `PRODUCTION_CHANGE=false`.
The next stage is `S02_I16A_M3_G03_SOURCE_DIVERSE_ROUTE_FALLBACK`; R16 does not
evaluate another family or reopen G01/G02.

Evidence lives under `D:/teste_fathom_SR/S02-I16A-M3-R16/public_evidence/`.
Decisions and required manifests live under
`outputs/diagnostics/S02-I16A-M3-R16-third-source-diverse-real-group/run01/`.
The result hash is SHA256 of `result_manifest.json`; `decision.json` adds that
digest without making the manifest self-referential. The manifest seals all
required artifacts, evidence, builder and inherited receipts.

## Execution and verification

```powershell
.venv/Scripts/python.exe -B scripts/build_sr_m3_third_source_diverse_group.py
.venv/Scripts/python.exe -B scripts/build_sr_m3_third_source_diverse_group.py --verify
```

The acquisition command refuses to overwrite outputs. This is a qualification
runner for the observed license-blocked route; it exposes no downstream
scientific builder that could bypass the stop. A changed evidence situation
requires a new explicit stage and implementation review.

Verification is offline and read-only: hashes and saved JSON identities only,
without downloads, source decoding, reconstruction, scientific recomputation,
mutations or model execution. Tests prohibit network/acquisition/writes during
verification, check tampering detection and the inherited provenance closure,
and ensure access, generic policies and other products cannot grant a license.
Success-only G03 numerical tests are inapplicable because the mandatory stop
precedes grid freeze. Compatible R14/R15, R4 migration, R3 authentication and
isolation regressions exercise the frozen scientific rules independently.

## Executed result and validation

`M3_THIRD_SOURCE_DIVERSE_GROUP_RESULT_SHA256` is
`8dd34a50ab5e9b33d6b32d207d4b88bab3349cb000a2e338cd7430aca6455292`.
All 9,118 unique files in the combined R14/R15 receipt closure passed before
acquisition and before sealing. The final R16 closure contains 9,139 inputs.
The public MDT HTML page lists 50 files; completeness is explicitly false.
The two Drive folder requests returned 200. All four direct PBH requests returned
403, with their bytes and retrieval receipts retained.

The explicit `--verify` command passed with the same result digest. All 18 R16
tests passed, including verification with network, acquisition and writes denied.
The strengthened artifact-tampering test was rerun after preserving original
file mtimes in its test copy and passed.

The combined R15/R14/R4/R3/R7 regression run passed 90 compatible tests. Ten
historical tests failed before their intended verifier assertions because their
original exact-HEAD guards reject the R16 baseline: six R14 verifier/tampering
cases, one R4 verifier, one R3 verifier and two R7 authentication/verifier cases.
All ten were reproduced in a separate historical-only run. No historical guard,
receipt or implementation was modified. Separately, all 12 compatible R7
geometry/isolation tests passed, with its two historical cases deselected.

Repository-wide Ruff and `ruff format --check` passed (361 Python files).
`git diff --check` passed. JUnit receipts are stored beside the decision as
`validation_r16.xml`, `validation_r16_tamper.xml`,
`validation_compatibility.xml`, `validation_historical_all.xml` and
`validation_isolation.xml`. They are validation records outside the scientific
result seal. Only the three requested repository files are untracked changes;
large/evidence assets remain outside Git. No commit or push was made.
