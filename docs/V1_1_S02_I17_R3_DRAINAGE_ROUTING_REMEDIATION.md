# S02-I17-R3 · Rio do Sul drainage routing remediation

**PARTIAL_FUNCTIONAL_RECOVERY.** The standalone DEM recovered both lateral
connections and improved station coverage over B0 at 1, 5 and 10 ha using
ordinary R2 routing. It retained less contributing land, more multiple
crossings and more closed bank cells than B0. No product is approved.

## Controls and methods

At HEAD `4367fcdb8bb2b4aaccdd824a5a05805223fa84d9`, the complete R2
metric tables and accumulation rasters for B0 and HF were reproduced before
intervention. The same 1,430 × 1,174 window, no-fill D8, 40 m corridors,
thresholds and vectorizer were reused. Policy and sources were sealed before
candidate evaluation. All directions are exploratory. © [OpenStreetMap
contributors](https://www.openstreetmap.org/copyright), ODbL. OSM conditioning
geometry and Fathom-derived lines provide no independent accuracy evidence.

* **HF-R1** changes only water receivers. Reverse least-cost paths to existing
  outlet proxies penalize distance from the axis and backward travel. Flow
  never climbs. B0-axis is the same routing intervention on B0.
* **HF-R2** restores the B0 contact elevation at each qualified lateral
  obstruction, propagating a cap along the least total lowering path to the
  outlet. Only 37 water cells changed, averaging 0.07693 m with a maximum
  lowering of 0.07765 m. R2 D8 processes this surface.
* **HF-R3** uses the HF-R2 DEM with HF-R1 routing. Its specialized directions
  must accompany the DEM to reproduce this result.
* **Standalone** adds convergence to the HF-R2 equal-level runs using a
  frozen float32 spacing of 0.00003052 m per weighted step. Outlets and
  repaired paths are protected. This raised 4,548 cells by a mean 0.00167 m
  and maximum 0.00635 m. Ordinary R2 D8 used the float64 output. Centimetre
  rounding could remove the signal. No deepening or bank smoothing was used.

The four eligible reaches were 660776423, 660776438, 660945739 and 660993230.
Reach 660776432 lacked a verified external path. Its HF elevations, the
untreated confluence and the pools without mapped outlets were left unchanged.

## Routing diagnosis

HF gave 6,495 physically connected internal cells but only 83 D8 hits.
Of the other 6,412, 5,530 first stepped across equal elevations and 882
descended. 482 left their mapped unit immediately. Following the receivers
to termination put 6,395 outside the authorized masks and 17 in the untreated
junction. These are limitations of using one local descent path, including
transverse dispersion. Reproduction and conservation checks found no R2
implementation drift. Outlet proxies are not independently surveyed outlets.

Both 1 ha lateral entries on 660776438 were blocked. At E636405 N6990965,
water changed from level with land to 0.07765 m higher. At E636355 N6990945
it went from 0.04276 m below land to 0.02956 m above. HF-R1 alone left both
blocked. HF-R2, HF-R3 and standalone restored both. At 5 and 10 ha B0 had no
qualifying connected lateral entries, so preservation there is uninformative.

Of the 251 previously flagged corrections, HF lost 13 routed outlet paths
including ten of the 232 edge cells. HF-R2 lost ten including seven edge
cells. HF-R1, HF-R3 and standalone lost none in that subset. Elevation change
magnitude did not determine acceptance.

The land-first-contact switches were the same in HF and all its variants.
18 cells switched from 660776432 to 660776438 and two from 660776438 to lake
702302848. This 0.20 ha is a capture warning, not proof of the correct outlet.
55 new closed bank cells persisted after repair, including 30 near 660993230.
The 1 ha extra crossings on 660776438 rose from zero on B0 to 12 on HF-R3
and six on standalone. Receiver tracing showed distinct branches that merge
downstream. On 660776423 counts fell from ten on HF to three on HF-R3 and
four on standalone. Parallel crossings are a proxy for fragmentation.

## Functional results

Counts separated by slashes are for **1 / 5 / 10 ha**. D8 hits are water
cells reaching an internal outlet proxy. Physical external passage was 1,943
for B0 and B0-axis and 5,372 for all HF variants, without measured path loss.

| Variant | D8 hits | Connected lateral entries | Land ha | Closed bank cells added | Stations crossed / 301 | Extra crossings |
|---|---:|---|---:|---:|---|---|
| B0 | 340 | 2/0/0 | 431.35 | 0 | 132/84/57 | 9/1/0 |
| HF | 83 | 0/0/0 | 278.35 | 56 | 89/39/23 | 17/1/0 |
| B0-axis | 969 | 3/1/1 | 431.35 | 0 | 132/86/58 | 11/1/0 |
| HF-R1 | 4,714 | 13/5/3 | 278.35 | 56 | 215/179/157 | 14/5/4 |
| HF-R2 | 339 | 2/0/0 | 282.82 | 55 | 100/49/26 | 17/1/0 |
| HF-R3 | 4,714 | 15/5/3 | 282.82 | 55 | 215/179/157 | 25/9/4 |
| Standalone | 4,054 | 9/3/2 | 270.13 | 55 | 198/155/128 | 16/3/2 |

| Variant | Components | Terminal segments | Length km | Inside % | Axis median m | Axis p95 m |
|---|---|---|---|---|---|---|
| B0 | 46/20/16 | 30/14/10 | 13.56/7.84/5.71 | 80.0/83.0/83.2 | 13.35/12.34/13.93 | 47.61/38.48/37.30 |
| HF | 81/25/17 | 57/17/8 | 10.32/3.07/1.68 | 68.5/73.1/72.1 | 24.78/20.02/15.77 | 52.92/53.29/54.14 |
| B0-axis | 46/20/16 | 30/14/10 | 13.52/7.88/5.75 | 79.9/83.1/83.3 | 12.39/11.24/13.13 | 47.61/38.40/37.26 |
| HF-R1 | 59/18/12 | 35/10/5 | 12.92/8.77/7.28 | 82.2/89.9/92.6 | 3.80/2.89/2.76 | 47.58/33.60/25.11 |
| HF-R2 | 77/26/18 | 52/17/8 | 10.77/3.58/1.87 | 70.1/75.7/72.7 | 24.44/19.73/16.20 | 52.83/51.86/54.14 |
| HF-R3 | 57/18/12 | 33/10/5 | 13.43/8.96/7.29 | 82.8/90.1/92.6 | 3.94/2.98/2.76 | 46.88/33.10/25.11 |
| Standalone | 67/21/14 | 39/14/7 | 12.64/7.83/6.13 | 80.6/87.7/91.2 | 5.58/3.94/3.81 | 47.64/36.14/32.28 |

## Checks and artifacts

16 tests passed. No cycles, uphill edges, changes outside authorization or
validity differences were observed. Direction and accumulation repeats were
exact. Per-unit assembly and 7/128-row partition checks preserved the results
with shared context. Elevation translation error was at most 1.14e−13 m under
±800 m. The run took 30.77 s, peak Python working set 490.4 MB excluding
OGR. GDAL warned about an optional TMS definition. Reopening the GeoPackage
confirmed 63,181 line features in EPSG:32722.

The work directory is `D:/teste_fathom_SR/S02-I17-R3-DRAINAGE-ROUTING-REMEDIATION/`.
B0 and HF reuse R1. HF-R2 and standalone have separate elevation rasters.
Direction codes use the R2 grid. Auxiliary masks identify changed receivers.
Per-feature metrics, paths and capture lists accompany three comparative maps.
Run `.venv/Scripts/python.exe scripts/remediate_fathom_drainage.py --verify`
for offline verification.

Result SHA256 `6ecf2a5de7f4355a2b315cba24e4c602c2a5c36c5748c0a3bc928086c17b1b08`

Next stage is REVIEW_LATERAL_CAPTURE_AND_ROUTING. Review land-to-water capture
and branching around 660776438 and 660993230 before further changes.
