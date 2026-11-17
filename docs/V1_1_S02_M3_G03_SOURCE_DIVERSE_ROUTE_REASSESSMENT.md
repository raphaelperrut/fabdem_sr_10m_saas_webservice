# S02-I16A-M3-R18 — G03 USGS 3DEP route reassessment

The current official inventory contains **zero projects compatible with the
unchanged M3 Sentinel temporal contract**. R18 therefore closes the USGS 3DEP
route for the initial G03 under that contract. This result concerns combined
eligibility constraints; it does not invalidate USGS terrain data or the
successful R17 target, VDatum or FABDEM methods.

## Baseline and immutable history

Branch is `feature/hydrology-sr-v1.1`. HEAD and local origin reference were both
`e889daf5e9fee2643dc24a4728221b88cbdb4220`, with a clean entry working tree.
R17 is authenticated at
`ee553c5bcaad4f62b5df425aa8200dc4be8f319fe6854087ee299e4add4a881e`, status
`REJECT_G03_SENTINEL_SUPPORT`, eligible count 2. The R17 offline verifier
authenticated its complete 10,782-input graph and 18 artifacts before new
inventory access. R18 inherits that graph, including G01/G02 and R17's rejected
buffer-attempt diagnostics, without decoding scientific arrays. A second full
receipt check precedes the R18 seal.

G01/G02 remain unchanged, eligible and UNASSIGNED. All R17 contracts, native and
transformed targets, FABDEM rasters, failure artifacts, quarantine files and
result remain unchanged. R17's project `AZ_NWGrandCanyonNP_D25` and block
`E265253p999967_N3982756p000033` are quarantined from R18 reselection.

## Exact R17 causal reproduction

| Interval or quantity | Exact value |
| --- | --- |
| Project acquisition | 2025-05-10 to 2025-05-25 |
| Frozen midpoint rule | 2025-05-17T12:00:00Z |
| Midpoint minus 365 days | 2024-05-17T12:00:00Z |
| Midpoint plus 365 days | 2026-05-17T12:00:00Z |
| Inherited R0 interval | 2026-08-01T00:00:00Z to 2026-08-31T23:59:59Z |
| Intersection | Empty; 0 days |
| Gap to earliest R0 timestamp | 75.5 days |
| Causal classification | `FROZEN_OFFSET_WINDOW_NONINTERSECTION` |

The pure `sentinel_temporal_eligibility` function reproduces the exact saved
R17 midpoint and allowed endpoints before new project enumeration. It preserves
inverted intersection bounds as arithmetic evidence and separately records
`intersection_empty`. A zero-duration single-instant intersection is treated as
nonempty, avoiding an off-by-one eligibility error.

R17 did not query Sentinel catalog availability: its permitted date set was
already empty. Its historical catalog-availability endpoints are consequently
null/unknown. They are not silently replaced with the R0 policy interval or
retroactively assigned values from R18. R18 separately authenticates the current
[Earth Search Sentinel-2 L2A collection metadata](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a):
its declared temporal extent starts at 2015-06-27T10:25:31.456000Z, with an open
upper endpoint. That extent is collection metadata, not a claim of local
cloud-free or pixel-valid coverage.

## Frozen rules and provenance

`m3_g03_frozen_sentinel_contract.json` records exact hashes of R0, R4, successful
R14/R15 Sentinel manifests, R17 project/block/Sentinel contracts, R17 tests and
the R17 builder. R17's public-domain, project-based 1m bare-earth LiDAR evidence
is reused through the authenticated inherited graph. The target-age requirement
remains acquisition start year >=2018 for every work unit.

The unchanged spectral rules are Sentinel-2 L2A; B04/B03/B02/B08; cloud metadata
<=30%; full-block coverage by one item; one 0.0001 reflectance multiplier;
direct sampling to the exact target grid; and >=95% measured four-band support
after freeze. R18 retains R17's explicit target-midpoint ±365-day rule intersected
with the narrower R0 interval and temporal-offset/cloud/ID item ordering. The
older R0/R14 cloud/datetime/ID wording and R15 rule are preserved in the frozen
record, with explicit precedence for the target-date-specific R17/R18 rule.
No rule was relaxed because R17 failed.

All R17 successful scientific adapters remain sealed and unchanged: exact-area
T10 aggregation with >=95% support, official NOAA VDatum NAVD88-to-EGM2008,
the corrected and authenticated record-buffer execution contract, strict R4
FABDEM V1-2 bilinear metres/EGM2008 sampling, NDVI, B10-only channel 7 and
`R_target = T10_EGM2008 - B10`. No scientific adapter executes in this
zero-candidate R18 outcome.

## Current official inventory and pruning proof

R18 freshly downloads the official
[USGS WESM CSV](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/metadata/WESM.csv)
and [project-based 1m index layer 18](https://index.nationalmap.gov/arcgis/rest/services/3DEPElevationIndex/MapServer/18).
Object-ID enumeration followed by bounded 200-ID pages proves complete index
coverage. All 917 records are preserved, grouped into 589 identifiers; repeated
records represent index parts of the same project, not extra projects. Their
identical project names are checked. WESM has 3,308 work units.

Of the 589 identifiers, 588 have known acquisition intervals. **Every one has
an empty intersection with the frozen Sentinel dates**, including projects that
also fail source metadata gates. The latest midpoint anywhere in the index is
`IL_19County_D24`, 2025-07-26T00:00:00Z. Even its plus-365-day limit is
2026-07-26T00:00:00Z, six days before the earliest permitted Sentinel date. It
also fails explicit vertical metadata eligibility. Among the 253 projects
passing the original R17 basic metadata checks, the newest is the quarantined
R17 project and is already temporally incompatible.

The remaining indexed identifier is `-1937`,
`Not_Applicable_19_Arc_Second_Legacy_Data`: it has no qualifying WESM project
lineage or known acquisition interval. It cannot qualify as the required
project-based 1m target. It is retained explicitly in the inventory rather than
being dropped or treated as a temporal match.

An empty project-wide permitted date set excludes **every** possible block in
that project. Geometry, VDatum preflight, FABDEM coverage or cloud metadata
cannot create an allowed date. R18 therefore uses the authorized project-level
early rejection before block enumeration: blocks screened = 0, item searches =
0, eligible project/block pairs = 0. Project/block footprint and downstream
preflight fields are null or `NOT_EVALUATED`, not fabricated passes or coverage
failures. No DEM header, elevation pixel, spectral pixel, terrain diagnostic or
image is needed for this proof.

One collection metadata request is captured by the builder. An earlier web
inspection also opened the collection endpoint, so the decision reports two
Sentinel metadata accesses in total and separately records both scopes. A web
inspection of the USGS layer description is likewise recorded. Screening uses
only the exact metadata bytes and receipts saved by the builder. There were no
Sentinel item searches or spectral asset accesses.

## Decision and artifacts

Final binding status from the observed inventory is
`NO_3DEP_PROJECT_WITH_FROZEN_SENTINEL_COMPATIBILITY` and route status is
`INCOMPATIBLE_WITH_FROZEN_M3_SENTINEL_CONTRACT`. No project, block or item is
selected; all G03 scientific-result fields remain null. No conditional selected
project/block/source/target/vertical/FABDEM/Sentinel/group artifacts are written.
The six required unconditional artifacts plus the decision/result seal are
under `outputs/diagnostics/S02-I16A-M3-R18-g03-route-reassessment/run01/`.
Original official metadata, HTTP receipts and access audit remain under
`D:/teste_fathom_SR/S02-I16A-M3-R18/`, outside Git.

Eligible group count remains 2 and all splits remain UNASSIGNED. Model forwards,
training, optimizer steps, PEC elevation reads, I15 target reads, M3_CONFIRM
scientific reads and external-contact counters remain zero. No production
change occurs. No second source family or later candidate attempt starts.

Next stage is `S02_I16A_M3_G03_NON_3DEP_SOURCE_ROUTE_SELECTION`; it is named here
without being executed. This closes the current 3DEP route under the frozen M3
contract, not the validity of the data or vertical methodology.

## Verification

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_g03_route_reassessment.py
.venv/Scripts/python.exe scripts/build_sr_m3_g03_route_reassessment.py --verify
```

`--verify` hashes saved inputs/artifacts and checks decision identity and
isolation only. It invokes no web request, scientific adapter, clock, source
mutation, reconstruction or model. The sealed run is immutable; subsequent
build invocations are refused. Inventory-only and audit-only commands were used
before sealing to inspect the observed metadata and causal reproduction. This
builder records the observed zero-candidate route closure; it refuses to label
live metadata survivors as zero candidates.

`M3_G03_ROUTE_REASSESSMENT_RESULT_SHA256`:
`888e23874dbfda6e7e35b96235920e91fb6b3157a2296eafde9beec813701122`.

Ten historical HEAD-guard tests were run separately and failed at their original
`WRONG_HEAD` / `WRONG_HEAD_OR_ORIGIN` checks against the R18 baseline. Some
tamper tests consequently report a regex mismatch because the HEAD check fires
before their artifact check. These are recorded as actual failures in
`validation_historical_guards.xml`; no assertion or sealed earlier stage was
changed to make them pass. Compatible tests exclude precisely those guards.

The exact offline verification command passed, authenticating 10,821 sealed
inputs and all six unconditional artifacts. All **26 R18 tests passed**
(`validation_r18.xml`), including semantic temporal-window tampering, metadata
screening with pixel access forbidden, the R17 quarantine, complete preservation
of repeated index parts, and verification with network/clock/process/raster/write
operations forbidden. Ruff, `ruff format --check`, `git diff --check` and
whitespace checks for the three new files passed.

The compatible R17/R16/R15/R14/R4/R3/R7 and isolation suite passed **135 tests**,
with the ten historical guards deselected and reported separately as above
(`validation_compatible.xml`). HEAD and origin remain at the required baseline.
Only the three requested R18 document/builder/test files are repository changes.
No commit, push, training, production change or external contact occurred.
