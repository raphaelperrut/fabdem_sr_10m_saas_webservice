# S02-I17-R2 · Rio do Sul drainage extraction benchmark

**REJECT_FUNCTIONAL_PILOT.** The integrated surface admitted more possible
water paths but gave a less continuous extracted D8 network at every tested
area. Two previously connected lateral entries were lost at 1 ha. Keep B0 as
the comparator and review shoreline routing before considering deployment.

## Method

At HEAD `b938e308c37e120b6c40049bd1925bdb497b17cc`, R1 and its input chain
were authenticated. No documented operational area was found. The frozen
sensitivity set was 1, 5 and 10 ha, including each cell's own 100 m².
No filename was interpreted as a threshold. The allocation of outlet codes
needed an integer cast before extraction. The original configuration and
freeze are retained alongside the corrected source seal with identical policy.

A common 1,430 × 1,174 UTM 22S window uses original B0 beyond the authorized
R1 footprints. The perimeter and NoData edges are open. Reverse dependencies
include all equal-elevation alternatives. None reached the processing boundary.
This establishes upstream support for this unfilled D8 model only. It cannot
recover contributing areas intercepted by real or DEM-induced depressions.

Steepest positive gradient selects a receiver. Equal flats route by minimum
D8 hop count to draining cells with deterministic tie order. Closed components
collect at one tagged terminal. No filling, breaching or elevation edits were
applied. A physically available route may differ from the single path selected
by D8. Closed pool flats alone are not evidence of defects.

The network is split at junctions and feature boundaries. Scoring includes
outgoing edges whose source is in the nearest water mask or its 40 m corridor.
Centerline distance is measured at river channel source cells. Forward
crossings are measured at 40 m chainage intervals. Multiple crossings are
a parallel-channel proxy that can include re-entry. Segment counts include
corridor splits. Threshold heads and clipped inlets are reported separately
from internal terminal segments. None alone proves a natural headwater or a
defect. Lateral donors exclude the first and last 40 m of river axes.

## All thresholds and surfaces

| ha | Surface | km | Segments | Inside % | Median axis m | Crossed / 301 | Extra crossings | Components | Internal terminal segments |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | B0 | 13.557 | 135 | 79.96 | 13.35 | 132 | 9 | 46 | 30 |
| 1 | River | 10.340 | 152 | 68.89 | 24.78 | 89 | 17 | 80 | 57 |
| 1 | Lake | 13.539 | 136 | 79.68 | 13.35 | 132 | 9 | 47 | 30 |
| 1 | Integrated | 10.321 | 153 | 68.51 | 24.78 | 89 | 17 | 81 | 57 |
| 5 | B0 | 7.838 | 36 | 82.98 | 12.34 | 84 | 1 | 20 | 14 |
| 5 | River | 3.069 | 25 | 73.05 | 20.02 | 39 | 1 | 25 | 17 |
| 5 | Lake | 7.838 | 36 | 82.98 | 12.34 | 84 | 1 | 20 | 14 |
| 5 | Integrated | 3.069 | 25 | 73.05 | 20.02 | 39 | 1 | 25 | 17 |
| 10 | B0 | 5.712 | 26 | 83.22 | 13.93 | 57 | 0 | 16 | 10 |
| 10 | River | 1.679 | 13 | 72.13 | 15.77 | 23 | 0 | 17 | 8 |
| 10 | Lake | 5.712 | 26 | 83.22 | 13.93 | 57 | 0 | 16 | 10 |
| 10 | Integrated | 1.679 | 13 | 72.13 | 15.77 | 23 | 0 | 17 | 8 |

## Feature diagnostics

| OSM way | 1 ha crossed stations B0 → integrated | Land first reaching unit, ha B0 → integrated |
|---|---:|---:|
| 660776423 | 35 → 34 | 122.92 → 109.71 |
| 660776432 | 23 → 11 | 88.41 → 31.31 |
| 660776438 | 14 → 5 | 26.71 → 12.62 |
| 660945739 | 17 → 6 | 91.88 → 53.98 |
| 660993230 | 10 → 0 | 36.26 → 5.82 |
| 660931279 | 5 → 5 | 23.97 → 23.97 |
| 660935649 | 9 → 9 | 21.05 → 21.05 |
| 355582774 | 19 → 19 | 16.86 → 16.86 |
| 530348132 | pool | 0.39 → 0.38 |
| 530348139 | pool | 2.07 → 1.65 |
| 702302848 | pool | 0.02 → 0.10 |
| 707390843 | pool | 0.81 → 0.90 |

The three untreated junction arms retained their lengths and station counts.
The junction remains unresolved. Pool exit edges at 1 ha fell from two to
zero. Without mapped outlets this is inconclusive. There were no extracted
pool exits at 5 or 10 ha on either surface. Summed first-contact area fell
from 431.35 to 278.35 ha. First contact switched units on 0.20 ha, a
conservative gate failure and a capture warning, not independent proof of
incorrect flow. First-contact changes are threshold-independent.

Water pixels with a possible path to the receiving band rose from 1,943 to
5,372, with zero losses. D8 paths through the internal outlet proxies fell
from 340 to 83. At 1 ha, 37 clipped inlets persisted while heads increased
from 53 to 85. At 5 and 10 ha B0 had no qualifying connected lateral entry,
so those thresholds provide no positive retention evidence.

On 660776438, the two lost D8 entries at E636405 N6990965 and E636355 N6990945
retained 1.36 and 2.88 ha, respectively. They stopped on land at or next to
the bank. At the latter cell land stayed at 329.548 m while the lowest adjacent
water rose from 329.505 to 329.578 m. A post-run comparison of closed masks
found 56 formerly draining adjacent land cells now in closed components.
Unchanged land elevations alone did not protect tributary connectivity.

## Large changes, checks and scope

Of 251 changes exceeding 3 m, 217 changed D8 receiver and 13 lost the routed
outlet proxy. The 232 edge cells account for 198 and 10 respectively. None
lost a physically available internal path. Cells at or above threshold among
the 251 changed from 1 to 36 at 1 ha, 0 to 11 at 5 ha and 0 to 0 at 10 ha.
Magnitude was never an acceptance gate.

All four surfaces preserved the valid mask and elevations outside authorized
water. Repeated directions and accumulations matched exactly. The run took
15.83 s including output, with 404.8 MB peak Python-process working set
(excluding the vector conversion subprocess). Twelve tests passed. GeoPackage
inspection confirmed 36,152 LineStrings across all runs including context,
EPSG:32722. GDAL warned about a missing optional TMS definition during export.

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
ODbL. OSM geometry conditioned the surfaces. At 1 ha median distance to the
local Fathom-derived lines rose from 18.95 to 20.56 m. Neither comparison
establishes independent positional or vertical accuracy.

Artifacts in `D:/teste_fathom_SR/S02-I17-R2-DRAINAGE-EXTRACTION-BENCHMARK/`
include `metrics.json` (all units and thresholds), `corrections.csv`,
`drainage.gpkg`, comparison PNGs and georeferenced diagnostics. Unit 0 is
context. Overlay bits 1, 2, 4 and 8 mark water, large change, B0 channel and
integrated channel. Direction offsets are in `grid.json`. Verify offline with
`.venv/Scripts/python.exe scripts/benchmark_fathom_drainage.py --verify`.

Result SHA256 `71c69d4da3a3e65262e58cff57e4faf7909d2e828fbd0a02e043c3f2ef8b7c0f`

Next stage is DRAINAGE_ROUTING_REVIEW. No production approval.
