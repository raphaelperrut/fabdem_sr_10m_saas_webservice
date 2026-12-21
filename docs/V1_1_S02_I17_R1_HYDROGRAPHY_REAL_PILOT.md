# S02-I17-R1 · Rio do Sul real Fathom pilot

**PARTIAL_REAL_PILOT.** Five double-bank reaches and four standing waters were
processed. The three-reach confluence was evaluated and left unchanged.
No river–reservoir contact was available. This is exploratory engineering
evidence without independent water-level validation or operational approval.

## Frozen inputs and scope

HEAD `ba62aceb39825d5b77e8db9b898a775222ec6ca0`, the I17 result, code,
B0 and prior input hashes were checked. Only 150 m context windows were
read scientifically from the existing EPSG:32722 10 m B0. The ten overlapping
local layers comprised three tile indexes, three no-flow rasters, three
drainage networks and navigation lines. None established both banks.
No overlapping local Sentinel-2 imagery was identified in the checked caches.

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
Two Overpass requests on 2026-12-21 UTC covered 27.27–27.15° S,
49.72–49.54° W. The raw EPSG:4326 geometry, tags, timestamps and receipts are
archived. Banks came from multipolygon relations 939741, 4270863 and 7946011.
Normal cuts bound full mapped ways. Angular bisectors divide the junction
inside the mapped polygon. No buffer defines a bank. The frozen I17 solver
was unchanged. Water outside the reach was excluded from bank sampling.

Flow is **inferred**. OSM node ordering, nearest Fathom network tangent and
robust B0 profiles agreed over the broader paths. Context drops were 0.406,
1.120 and 0.953 m along the western, southern and downstream paths.
Of 1,930 local drainage records, 1,286 usable lines gave 620 convergences
and no divergences at matching endpoints. These lines support orientation,
not a separately validated centerline. B0 and this network are related.

## Results

D8 reverse traversal allows equal heights. Internal counts reach the last axis
cell. External counts reach unchanged water 25–40 m beyond the cut. They do
not demonstrate connectivity to a distant physical outlet.

| Mode | Reversals across eight reaches | External cells | Changed m² | Seconds | Peak traced MB |
|---|---:|---:|---:|---:|---:|
| B0 | 99 | 1,943 | 0 | — | — |
| Rivers | 22 | 5,372 | 576,200 | 0.306 | 1.86 |
| Lakes and reservoirs | 99 | 1,943 | 18,400 | 0.228 | 1.69 |
| Integrated | 22 | 5,372 | 594,600 | 0.307 | 1.85 |

Timing sums calls on ten windows. Memory is the maximum traced allocation
per call, excluding raster I/O and untracked native memory. Integrated output
matched the corresponding single-class output exactly on disk.

| OSM way | B0 dispersion m | Reversals before → after | Internal cells | External cells | Changed m² | Mean / max absolute change m |
|---|---:|---|---|---|---:|---:|
| 660945739 | 0.480 | 12 → 0 | 95 → 526 | 95 → 526 | 47,500 | 0.553 / 3.238 |
| 660993230 | 0.458 | 1 → 0 | 9 → 327 | 327 → 327 | 32,700 | 0.300 / 3.509 |
| 660776438 | 0.800 | 9 → 0 | 334 → 699 | 334 → 699 | 68,600 | 0.741 / 6.087 |
| 660776432 | 0.567 | 16 → 0 | 132 → 1,123 | 0 → 0 | 112,300 | 0.564 / 4.423 |
| 660776423 | 1.053 | 39 → 0 | 518 → 3,151 | 518 → 3,151 | 315,100 | 0.904 / 9.489 |
| 530348132 reservoir | 0.111 | — | — | — | 1,600 | 0.097 / 0.225 |
| 530348139 reservoir | 0.125 | — | — | — | 13,800 | 0.077 / 0.545 |
| 702302848 lake | 0.310 | — | — | — | 1,800 | 0.258 / 0.700 |
| 707390843 reservoir | 0.617 | — | — | — | 1,200 | 0.527 / 1.142 |

Mean transverse standard deviation and standing-water standard deviation fell
to numerical zero on applied features. No existing measured path was lost.
No new strict pit, unauthorized change or validity change was detected.
Repeats and 7 versus 128 row writes agreed exactly. Maximum translation error
at ±800 m was 2.28 × 10⁻¹³ m or less. No mapped pool outlet was available.
Reach 660776432 had no measured external path even on B0, so the preservation
test there cannot establish passage downstream.

**Shoreline caution.** Mean absolute change over changed cells was 0.736 m.
The largest lowering was 9.489 m on 660776423. A descriptive check after
evaluation found 232 of 251 changes exceeding 3 m on the one-cell D8 mask
edge. No selection or thresholds changed. Review bank alignment and coarse
DEM mixing before any wider application.

## Abstentions and reproducibility

Ways 445084917 and 445085180 were screened out before freezing because the
mapped connection 445085181 conflicts with its B0 profile. Of 12 frozen
features, 660931279 and 660935649 failed two-sided bank support and 355582774
was withheld with its connected arms. Their 15, 4 and 3 reversals remain.
Abstention covered 25% of features and 19.93% of authorized area.

Artifacts are under `D:/teste_fathom_SR/S02-I17-R1-HYDROGRAPHY-REAL-PILOT/`.
Per-window GeoTIFFs, masks, profiles, sections and metrics accompany the
frozen manifest. Thirteen tests passed. Offline verification uses
`.venv/Scripts/python.exe scripts/pilot_fathom_hydro_flattening.py --verify`.

Result SHA256 `04ec1528a9363922b1de8b2c77833ad37ceb76ca401cb3545ae44f6a6810b287`

Next stage is PILOT_REVIEW. No training or production changes.
