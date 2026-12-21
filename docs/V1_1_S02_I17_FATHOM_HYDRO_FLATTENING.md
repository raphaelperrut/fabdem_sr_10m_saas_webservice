# S02-I17 · Fathom hydro-flattening

**BLOCKED_REAL_EVALUATION.** The experimental implementation passed synthetic
validation. Operational approval is withheld. No neural model, land correction,
new data acquisition or production change was involved.

## Real input and missing hydrography

The expected HEAD, hybrid rejection and Fathom mosaic hash matched.
The full EPSG:3857 mosaic was masked in its original int32 domain, converted
once with `fathom_values.py` (float32, divide by 100, round to two decimals)
and sampled at 10 m UTM 22S pixel centres (EPSG:32722). Bilinear interpolation
required valid weight ≥ 1 − 1e−12 with no extrapolation. Generation took 225 s.
All 22,517 × 30,034 cells were checked against the separate validity mask.
659,708,572 were valid. This B0 is the only real DEM product in this stage.

The filename and layer inventory covered D: and the repository. Of 320
candidate layers, ten had overlapping envelopes. Three were tile footprints,
three were no-flow rasters, one was a navigation line layer and three were
threshold drainage networks. The local `drn_fathom_30m_t100.gpkg` has 495,534
lines with only fid and geometry. Neither bank positions nor downstream order
are authenticated. Both EDGV templates had empty hydrography tables.
The inventory is a local search and does not establish absence elsewhere.

No real subset was authorized. Evaluation requires verified double-bank water
polygons, directed river axes and network topology, lake/reservoir polygons
with islands and hydraulic identities, and mapped outlets, dams, waterfalls
and other controlling structures or evidence of their absence. No claim about
absolute elevation accuracy is supported.

## Method and synthetic evidence

The caller supplies verified hydraulic units on a common 10 m grid. Polygon
interiors authorize cell centres. Station estimates combine water medians with
two-sided bank medians bounded by water MAD. Weighted decreasing isotonic
regression imposes no minimum slope. Connected reaches share junction levels.
Lake medians anchor declared interfaces. Structures are protected and separate
levels require separate units. A flat-aware D8 traversal follows non-increasing
paths to supplied outlets. Ambiguous contacts and loss of existing outlet
paths trigger abstention. Fits require global unit context before partitioned
writes. Independently fitting clipped tiles is unsupported.

| Synthetic mode | Reversals | Outlet-connected pixels | Changed m² | Mean / max change m | Abstained pixels | Seconds / peak traced MB |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 17 | 182 | 0 | 0 / 0 | 0 | — |
| Rivers | 9 | 1,001 | 84,900 | 0.128 / 0.486 | 744 | 0.083 / 1.003 |
| Lakes and reservoirs | 17 | 1,016 | 137,900 | 0.074 / 0.120 | 96 | 0.075 / 1.008 |
| Integrated | 0 | 2,442 | 287,600 | 0.106 / 0.716 | 96 | 0.110 / 1.008 |

Changes are absolute over changed cells. Memory is Python-traced allocation,
not process RSS. The river-only trial abstained on the three-reach network
at the untreated lake. Integrated processing handled seven units and skipped
one direction-unknown reach (96 of 3,002 eligible water cells). Mean transverse
standard deviation per reach fell from 0.080–0.113 m to numerical zero.
Lake and reservoir dispersion fell from 0.071–0.087 m to zero. No variant
lost an existing outlet path, created a strict pit or changed an unauthorized
cell. This tests specified outlets, not all physical barrier mechanisms.

Nine tests cover geometry, junctions, ambiguity, dams and drops, islands,
NoData, flat routing, vertical shifts and partition consistency.
The work directory `D:/teste_fathom_SR/S02-I17-FATHOM-HYDRO-FLATTENING/`
contains the real B0, inventory, synthetic GeoTIFFs in local coordinates,
profiles, cross-sections, metrics and sealed decision. Use
`.venv/Scripts/python.exe scripts/evaluate_fathom_hydro_flattening.py --verify`
for offline hash checks. The next step is to authenticate local hydrography.

Result SHA256 `44a3077f769f9fe4c635d778cba8e2ed5249915dd9668a0498a4abee57a3f8ac`
