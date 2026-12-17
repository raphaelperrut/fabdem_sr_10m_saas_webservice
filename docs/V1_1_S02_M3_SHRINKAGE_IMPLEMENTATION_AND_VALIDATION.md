# M3_C2_S025 experimental implementation and independent validation

The frozen calibrated variant composes `SR = B10 + 0.25 * P_C2_m` after the
unchanged C2 inference routine has denormalized its residual into metres. No
production code, checkpoint, architecture, normalization, masks or preprocessing
is changed. Alpha is applied once. Alpha zero and one are identity regression
checks; consumed G01/G02 predictions replay the exploratory alpha 0.25 result.
They do not independently validate this variant. Original C2 rejection remains
valid. No training, tuning, PEC access or new I15 scientific evaluation is allowed.

The authenticated intervention contract controls acceptance. A complete metadata
inventory selects one block on the existing 10 m GeoSampa lattice by the frozen
geometric ranking, excluding full historical source domains and G01/G02 with
2240 m minimum edge separation. Coordinates, canonical patch membership and the
one-attempt claim are hashed before any new target elevation read. Selection has
no elevation, residual, optical-appearance or model-performance input.

The isolated R15 adapter reuses the original official GeoSampa acquisition,
R14 certified continuous TIN, EGM2008 conversion, R4 FABDEM and Sentinel routines.
Actual source-file XY envelopes and native bilinear stencils must independently
prove support separation. The initial TIN halo is not treated as a maximum.
The first unavailable required official file stops the one block attempt;
there is no replacement block or source fallback.

If construction succeeds, canonical and control64 inference, each repeated, are
preregistered technical checks of one frozen candidate on one block. Identical
paired T10/B10 masks score B0 and S025. MAE must strictly improve and RMSE must not
worsen. Applicable frozen structural, hydrological, seam, PSD, phase and LOW
identity gates remain unchanged. Missing required support fails closed.
Geographic validation within GeoSampa does not test source-family generalization.

Run `.venv/Scripts/python.exe scripts/validate_sr_m3_shrinkage.py` once.
Run `.venv/Scripts/python.exe scripts/validate_sr_m3_shrinkage.py --verify` to
authenticate existing inputs and artifacts offline, read-only, without inference
or scientific recomputation. The default run refuses an existing output directory.

Artifacts and the final decision are stored in
`D:/teste_fathom_SR/S02-I16A-M3-SHRINKAGE-VALIDATION/`.

## Recorded execution

Status: `BLOCKED_INDEPENDENT_VALIDATION`. HEAD and all inherited immutable
receipts authenticated. Both historical alpha 0.25 CONFIRM replays exactly
matched the stored diagnosis; no model forward was used for those regressions.

The sole frozen evaluation block is `E351130_N7395490`, bounds
`[351130, 7395490, 357530, 7401890]` in EPSG:31983. Its minimum edge distance
from the historical exposure ledger is 18010 m. The block requires 159 official
LAZ deliveries. The first required file, `MDT_4311-221_1000.laz`, could not be
acquired because the official host `download.geosampa.prefeitura.sp.gov.br`
failed DNS resolution in this execution environment (`getaddrinfo`, errno 11001).
This establishes an acquisition/infrastructure blocker in this attempt; it does
not establish invalid target data or a model rejection.

No new target elevation data was obtained, no independent block was constructed,
and no new C2/S025 model forward ran. Independent accuracy, structural,
hydrological and determinism results remain unavailable, explicitly null or
`NOT_RUN`. There was one block acquisition attempt, no fallback block, zero
training/optimizer steps, zero PEC/new I15 scientific reads, and no production
change. G01/G02 and historical inputs remained unchanged under the final hash
authentication. The original C2 rejection and consumed CONFIRM status remain valid.

The 12 unit tests and exact offline `--verify` command passed. The result
SHA256 is
`b55ac52879390e13fefb0f16642a034dd28ff7fe603f3c8feed1461a2da37efa`.
`NEXT_STAGE = STOP_REPORT_FAILURE`. No independent confirmation is claimed.
