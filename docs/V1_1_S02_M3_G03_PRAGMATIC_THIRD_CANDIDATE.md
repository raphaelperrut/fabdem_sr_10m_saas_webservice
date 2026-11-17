# S02-I16A-M3-G03 — Pragmatic third candidate

Result: **`REJECT_URUGUAY_MONTEVIDEO_TARGET`**. Earliest hard failure:
**`SCIENTIFIC_RASTER_INACCESSIBLE`**. The official grid was obtained and a real
geometry-only block was frozen, but no scientific MDT TIFF was obtained. G03 was
not built. This is an access failure in this execution, not a terrain-quality
finding.

## Baseline and preserved results

Branch `feature/hydrology-sr-v1.1`; expected and observed HEAD
`8f61559459ac9ac59ad0d3b6727821a1353ae14f`. The entry working tree was clean.
The Medellín result was authenticated at SHA256
`e117fbca509449470f57a1f8396da6b9ac782830b1a3693e0c713ffb359a9f8e`.
Its historical offline verifier passed before acquisition. Its guard was
temporarily replaced in memory by this stage's independently enforced baseline;
no historical code or output was changed.

Every Bogotá and Medellín work-directory file, including validation reports,
and the full inherited G01/G02 receipt graph are preserved. Both historical
failures remain `SCIENTIFIC_RASTER_INACCESSIBLE`, without reinterpretation.
G01/G02 remain unchanged and eligible. Eligible count remains **2**; all splits
are UNASSIGNED. No training, model forward, optimizer step, provider contact,
production change, commit or push occurred. No fourth candidate was selected.

## Official grid, metadata and license

The first acquisition was the
[official urban MDT grid](https://catalogodatos.gub.uy/dataset/e5e7ef3d-569d-4a86-98bb-4b2b7a037d35/resource/c3267e79-10b7-4c69-80be-060aa851dd10/download/mdt_urbana_grilla.geojson):
HTTP 200, **2,375,879 bytes**, SHA256
`3231b135288f628d2398edb5178af9821a3e9dd89cacbe361f4aeaa5c96bff91`.
The exact response body, headers and receipt are retained.

The [official catalog API](https://catalogodatos.gub.uy/api/3/action/package_show?id=ide-ortofotos-urbano)
also returned HTTP 200, 10,476 bytes, SHA256
`1cf9379b7782208f428f8905d795bd91e03c8fb428f9d613f9ef75560e6263e6`.
It identifies the MDT resource and declares `odc-uy`, Licencia de DAG de Uruguay,
with its official license-document link. The license is accepted for the stated
research use; no contractual reconstruction is imposed.

The grid contains 2,753 total features. Filtering only
`localidad == MVD` and `remesa == 01` yields **477 current Montevideo sheets**.
The [official RU01 report](https://www.gub.uy/infraestructura-datos-espaciales/sites/infraestructura-datos-espaciales/files/inline-files/Informe_de_Metacalidad_RU01.pdf)
documents a historical delivery of 485 sheets and July 2017 flights. It describes
urban 1 m MDT, removal of above-ground objects during stereo restitution,
orthometric EGM2008 heights and SIRGAS-ROU98/UTM referencing, including EPSG:5382.
The current/historical count difference is a soft uncertainty; eight missing
index entries are not invented or silently treated as available.

Original PDF downloads failed with connection/reset or timeout errors. Public
official report text was inspected through the web tool; PDF screenshot retrieval
returned cache miss. The saved observation records the relevant report pages
and metadata facts. Its hash authenticates the observation JSON, not original
PDF bytes. This documentary limitation is soft and did not cause rejection.

## Deterministic frozen block

Only grid properties and XY geometry were used. Placeholder third coordinates
in the GeoJSON were explicitly discarded. Geometry was transformed from CRS84
to the documented EPSG:5382 with `always_xy=True`, ballpark operations disabled.
The block is selected on a declared 100 m lattice: maximize complete-block
clearance from the union's outer and inner boundaries, then choose ascending
easting and northing. This is the best candidate on that frozen lattice, not a
claim of an unconstrained continuous-space optimum.

| Property | Frozen value |
| --- | --- |
| Block ID | `M3_G03_URUGUAY_MONTEVIDEO_MDT2017_E574900_N6140400` |
| Horizontal CRS | `EPSG:5382` |
| Bounds | west 574900; south 6140400; east 581300; north 6146800 |
| Extent | 6,400 × 6,400 m; 40.96 km² |
| Required T10 grid | 640 × 640 cells at 10 m |
| Minimum coverage-boundary clearance | approximately 2,795.905 m |
| Required official sheets | 72 |

The 72 sheets have positive-area intersection with the block; sheets touching
only its edge are excluded. Their union covers the complete block geometrically.
Approximate 1 km sheets in the geographic grid do not imply exactly 49 native
sheets for this projected square. All selected entries remain MVD/Remesa 01.

This freeze was saved before the first scientific-sheet request. Target,
FABDEM and Sentinel pixel-read counters at freeze are zero. No elevation,
slope, residual, spectral appearance or model performance affected selection.
Geometric coverage does not imply 95% measured target validity; that check
requires actual scientific files.

## Scientific-sheet acquisition failure

The exact TIFF URLs came from `mdt_geotiff` in the frozen grid. A
[public official directory listing](https://visualizador.ide.uy/descargas/datos/CU_Remesa_01/01_MDT_MDS/01_Ciudad_MVD/04_MDT_GeoTIFF_Resolucion_100cm/)
also lists the first selected file. The indexed listing is not evidence that
the builder obtained its bytes.

Seven actual sheet requests were preserved:

| Planned sheet / attempt | Result |
| --- | --- |
| `J29A4O4`, original HTTPS URL | connection closed without a response |
| `J29A4O4`, conventional browser headers | connection error |
| `J29A4O4`, same public file over HTTP | HTTP 302, empty body, redirect to the original HTTPS URL |
| `J29A4O4`, TLS 1.2 compatibility request | read timeout |
| Central `J29C1M8` | read timeout |
| Central `J29C1M5` | connection error |
| Central `J29C1M7` | connection error |

Timeout bounds were 15 seconds for connection and 90 seconds for reads.
Certificate/hostname verification was retained; no validation was disabled.
The browser fallback to the official directory also timed out. HTTP was tested
only for the same already-selected public file and yielded no scientific body.

The three inaccessible central sheets account for approximately **5.570%** of
the frozen block geometrically. Even complete delivery of all remaining sheets
would cover at most approximately **94.430%** without these three, under these
current access failures. These are geometry-based delivery bounds, **not a
measured T10 valid fraction or a claim that the source terrain contains gaps**.

Zero scientific TIFF bodies were obtained. The remaining planned sheets were
not all requested: the common official file origin had already failed for four
needed sheets, including the three central sheets, with retries. No raw file
outside the frozen 72-sheet plan was requested. There is no claim that every
possible unobserved distribution endpoint was tested or that the files are
globally unavailable.

The download manifest retains all 72 planned IDs/URLs/filenames, the seven exact
request receipts and actual errors. Original scientific-file sizes and SHA256s
are null. The empty redirect body's saved hash is clearly an HTTP response-body
hash, never a raster hash. No scientific source identity or measurement is
fabricated.

## Pragmatic decision and unreached science

Three soft uncertainties are recorded: the 477-versus-485 index count, absence
of original PDF bytes despite accessible official text, and the unknown exact
flight day within documented July 2017. None is a hard blocker.

There is one hard failure: necessary scientific TIFFs could not be acquired in
this execution. No mosaic, T10, B10, Sentinel bands, NDVI, tensor or residual was
built. Their metrics and diagnostic results remain null.

The official vertical documentation supports direct EGM2008 orthometric metres.
However, `VERTICAL_STATUS` is not promoted to PASS because no downloaded raster
could be checked against that documentation. No alternate datum, fitted FABDEM
offset, mean/median correction or plane was tried. FABDEM comparisons are zero.

The prospective Sentinel policy uses July 2017's operational month midpoint,
`2017-07-16T12:00:00Z`, and the calendar window
`2014-07-16T12:00:00Z/2020-07-16T12:00:00Z`. L2A B04/B03/B02/B08, complete
coverage, clear-scene preference and deterministic date/cloud/ID ordering are
preserved. A cloud fallback requires usable pixels and a soft uncertainty.
No scene query or spectral-pixel access occurred after target acquisition failed.
The earlier R20 temporal hard gate was not applied.

The build manifest records requirements separately from actual outputs:
95% target validity and local support, no large-gap filling, FABDEM V1-2 strict
bilinear directly to T10 with no /100 or round2, frozen M3 reflectance and NDVI,
and channel 7 equal to B10 validity alone. T10/B10 statistics, residual
percentiles, gradients, discontinuities, nodata topology and visual mosaic/sanity
checks were not run. There is no negative terrain-quality finding.

## Artifacts, tests and offline verification

All requested JSONs are under
`D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03-URUGUAY/`. Auxiliary authentication,
vertical-decision, result-manifest, evidence and test-report files preserve the
audit trail. All historical inputs and the actual new grid/catalog/receipt bytes
are sealed. The result SHA256 is that of `result_manifest.json`, recorded in the
decision as `M3_G03_PRAGMATIC_THIRD_RESULT_SHA256`, avoiding a circular self-hash.

Tests exercise the baseline and historical preservation; maximum-clearance and
lexicographic selection; holes and necessary-sheet filtering; native EGM2008
without fitting; vertical freeze before residual comparison; ±3-year Sentinel
policy; seven channels and B10-only channel 7; support thresholds; deterministic
synthetic rebuild; frozen current-index identities; acquisition-failure evidence;
result tampering; and offline/read-only verification. Synthetic tests do not
constitute a real-source G03 rebuild, which remains not reached.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_g03_pragmatic_third_candidate.py --verify
```

Verification authenticates saved bytes and structural contracts offline and
read-only. It does not access the web, decode a raster, rerun geometric source
selection, compute scientific statistics, execute a model or write outputs.
Historical scientific files are hashed opaquely. Git optional index locks are
disabled. Further research or mutation of a sealed run is refused.

Next stage: **`S02_I16A_M3_G03_PRAGMATIC_FOURTH_CANDIDATE`**. It is named only;
no fourth source is chosen or accessed here. Only the three requested repository
files are created. No commit or push is performed.
