# S02-I16A-M3-R11 — GeoSampa real group build

**M3_R11_STATUS = BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD**

**GROUP_ELIGIBLE = false; M3_ELIGIBLE_TARGET_GROUP_COUNT = 0.**

The real municipal download was executed. The first required official 2020
MDT package, `3311-433.zip`, contains **only
`MDT_3311-433_1000.laz`**, a compressed point cloud. It contains no GeoTIFF.
The public portal's MDT 2020 option is id 21, levantamento 36, directory
`MDT_2020`, pattern `$$$.zip`. The inspected interface exposes no GeoTIFF
identity for this required source file. The exact missing element is an
official downloadable **0.50 m, 32-bit MDT 2020 GeoTIFF** for the frozen block.

This is evidence about the selected public delivery. It does not contradict
the certificate describing the original delivered raster, and does not prove
that GeoTIFF files do not exist elsewhere. R11 requires official raster
sources; generating a new raster from LAZ would substitute a different
scientific processing path. No point decoding or LAZ rasterization occurred.
Execution stopped at this first source-delivery gate. No further strategy
search, provider contact, GeoBases reopening or downstream acquisitions followed.

## Baseline and historical authentication

Branch `feature/hydrology-sr-v1.1`, HEAD and the local origin tracking ref
were exactly `96c9e6652770f9319d78ce9c74ffd0d4b3b9b7e9`. The initial working
tree was clean. No fetch, commit or push was performed.

The R10 decision and result manifest agree at:

`7b1fefff6ef6284537b34e21ab69b55f03ff98f34d526ff5d43fbf8fe4e4e943`.

All R10 sealed input receipts and artifacts were authenticated by hash,
size and mtime. The R0 design hash remains
`0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146`.
R4 remains FABDEM V1-2, metres, EGM2008, bilinear with strict positive-weight
valid source support, no `/100`, no rounding and no fitted vertical offset.

R10 serializes `PRIMARY_ROUTE=GEOSAMPA_MDT`,
`PRIMARY_TARGET_FAMILY=GEOSAMPA_MDT_2020`, and `CONTINGENCY_ROUTE=null`.
Those exact fields were checked, without rewriting historical evidence.
R11 uses the requested family identifier and `CONTINGENCY_ROUTE=NONE`.

R0 already freezes strict-valid area-weighted T10 downsampling with float64
accumulation and full contributing-area support; its per-cell support rule
is **100%**, rather than the fallback 95%. R0 also already freezes Sentinel
to **2026-08-01 through 2026-08-31**, cloud metadata at most 30%, stable
cloud-cover/datetime/id ordering and one scene without fallback/mosaic.
Those historical rules take precedence over the optional 2020 fallback.

## Authoritative product evidence and licensing

The existing authenticated [PMSP technical certificate](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/api/records/892c862e-f564-4b1c-a3d0-9d28052e5d58/attachments/voo2020_ATESTADO-T%C3%89CNICO_PMSP.pdf)
was reused, SHA-256
`f8ad51889e2142391aea7755d1e1b6757868240ee63ec93597ff09a6071006a9`,
745,684 bytes. Its authenticated text on pages 3–4 confirms:

- LiDAR 2020, approximately 1,544 km², original density 10 pulses/m²;
- terrain MDT from Ground-classified points, approximately 4 pulses/m²;
- original delivered raster GeoTIFF, 32 bits, 0.50 m;
- SIRGAS2000, UTM, Imbituba, MAPGEO2015 reduction, PEC-PCD Class A.

No contradiction was found. The known product facts were sealed once.
There was no new broad product or licensing qualification. R10's municipal
CC BY-SA 4.0 data-license result is reused for this official municipal
MDT 2020 download option, with attribution and share-alike obligations.
Commercial/production interpretation remains separate.

## Complete articulation and geometry-only block freeze

The official [MDT/MDS 2020 articulation](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/resources/datasets/9214d12b-6439-49b5-9e29-e17271b57c78)
was obtained through public WFS, layer
`geoportal:quadricula_folha_mdt_mds_2020`, EPSG:31983.
All **5,401** features were returned, matching both `numberMatched` and
`numberReturned`. All records identify 2020 and levantamento 36.

Full-index SHA-256:
`eb9787f29f31a1ac1d66ac9e13afda1aa717150bf75730f9379aeda1dc55d7d1`.

The footprint is the union of every articulation polygon. The documented
R10 1 cm geometry precision is retained to reconcile millimetric edge
coordinates; interior holes remain in full-block containment tests.
The articulated footprint is approximately 1,655.35 km²; it is an index
extent including peripheral sheet coverage, not a measurement replacing
the certificate's approximate survey area. No target support is inferred
from that index area.

Selection searches **all 10 m-aligned origins** within the full footprint's
bounds using branch-and-bound with a translation-distance upper bound.
It maximizes clearance of the whole square from the outer footprint
boundary, minimizes source files, minimizes FABDEM tiles including a
1-arcsecond bilinear support halo, requires full Sentinel scene geometry
coverage, and breaks remaining ties by ascending easting/northing.
Containment includes interior holes; the clearance score uses the outer
boundary. No elevation, imagery appearance, residual or model score enters.

| Frozen field | Value |
| --- | --- |
| Block | `E326720_N7390300` |
| Intended group | `M3_G01_GEOSAMPA_MDT2020_E326720_N7390300` |
| CRS | EPSG:31983, SIRGAS2000 / UTM zone 23S |
| xmin / ymin | 326720 / 7390300 m |
| xmax / ymax | 333120 / 7396700 m |
| Area | 40,960,000 m² = 40.96 km² |
| Grid | 640 × 640, exact 10 m, north up |
| Affine | `[10, 0, 326720, 0, -10, 7396700]` |
| Outer-boundary clearance | 6078.195517923075 m |
| Evaluated selection nodes | 156,594 |
| Required MDT packages | 170; exact IDs and URLs in block contract |
| Required FABDEM tile | `S024W047` |
| Selected Sentinel item | `S2B_23KLP_20260818_0_L2A` |

The complete Earth Search catalog was paginated to an empty terminal page:
46 scene records, followed by zero records. Only metadata were acquired.
The selected item passes the sealed metadata rule and complete spatial
coverage check. Joint pixel validity remains unmeasured.

The block contract mtime precedes the first source-package acquisition.
Target elevation reads before and after freeze are zero. LAS header metadata
were inspected without decoding point records.

## Preserved real acquisition and first blocker

Public download path:

`https://download.geosampa.prefeitura.sp.gov.br/PaginasPublicas/downloadArquivo.aspx?orig=DownloadMapaArticulacao&arq=MDT_2020%5C3311-433.zip&arqTipo=MAPA_ARTICULACAO`

| Asset | Bytes | SHA-256 |
| --- | --- | --- |
| `3311-433.zip` | 3,272,571 | `ba796c803029a0bb7cd18ce76d0e0edf205c17e6b03561c5acc43fecce91113d` |
| Member `MDT_3311-433_1000.laz` | 3,272,395 | Exact member hash in source manifest |

The server labels the binary ZIP as text/html; inspection used ZIP magic
and its real member directory, rather than trusting Content-Type.
LAS metadata identifies EPSG:31983. Bounds, header point count, source
linkage, member hash, archive hash and mtime are preserved. These are
metadata, not decoded terrain samples. No original file was modified.

The other 169 source packages were not downloaded after this binding
format failure. Target support, FABDEM support and Sentinel pixel support
are **null/unmeasured**, not failed numeric coverage tests. T10_NATIVE,
MAPGEO2015 acquisition, EGM2008 evaluation, T10_EGM2008, B10 and the input,
target and residual arrays were not produced. The vertical transform is
not the binding blocker because its execution stage was never reached.

Work root: `D:/teste_fathom_SR/S02-I16A-M3-R11/`. Originals remain under
`geosampa/source/`; public metadata, full footprint, geometry freeze and
HTTP receipts remain under `receipts/`.

## Seals and offline verification

Diagnostics are in
`outputs/diagnostics/S02-I16A-M3-R11-geosampa-real-group-build/run01/`.
The eight requested evidence/contract/manifest/statistics artifacts,
`decision.json` and `result_manifest.json` are present. Downstream manifests
explicitly say not executed and contain no fabricated scientific assets.
The group manifest describes the intended grid/order/units and explicitly
states that no array has been materialized. It is not an eligible group.

`M3_GEOSAMPA_REAL_GROUP_BUILD_RESULT_SHA256 = a6bf45096683c2b051b37a5409f2969784c0cd9c0fcd76280668f4c9553ad8de`.

The hash binds the canonical result manifest without self-reference,
including all output receipts, the decision and historical/new source receipts.

```powershell
.venv/Scripts/python.exe scripts/build_sr_m3_geosampa_real_group.py --verify
```

Result: **VERIFY_STATUS=PASS**, **READ_ONLY=true**, **WEB_REQUESTS=0**.
Verification checks pinned result hash, canonical decision bytes, artifact
and input hash/size/mtime identities, the frozen grid, certificate and real
archive/member/header identities. `GROUP_ARRAYS_VERIFIED=false` is explicit.
Actual 7-channel and residual identity tests cannot pass without the real
arrays; tests check their absence and reject any eligibility claim instead.

The build script supports the recorded acquisition/reuse and geometry-freeze
stages through this first actual blocker. It does not claim that the
unreached raster, vertical or spectral stages have been implemented or executed.

## Validation and isolation

R11: **17 passed**. Tests cover real receipts and geometry, full articulation,
catalog selection/pagination, source format and provenance, freeze chronology,
offline read-only verification, tamper rejection, and fail-closed eligibility.
A small metadata-only geometry fixture also checks branch-and-bound against
an exhaustive origin search; it is not a synthetic scientific group.

Combined R11/R10/R4/R3/R2 isolation suite: **117 passed, 6 failed**.
Five failures are explicit historical `WRONG_HEAD` guards, and the R2 CLI
isolation wrapper exits on the same historical guard (confirmed directly:
`M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`). These guards were
left intact. No historical HEAD was monkeypatched or bypassed. R11 independently
authenticates the relevant historical sealed receipt closure at the current HEAD.

Ruff, format check and git diff check **passed** for the final repository changes.
No training, model forward, optimizer step, split assignment, PEC elevation
read, I15 target read, M3_CONFIRM scientific read or production change occurred.
Emails, messages and provider-contact actions remain zero. No commit or push.
