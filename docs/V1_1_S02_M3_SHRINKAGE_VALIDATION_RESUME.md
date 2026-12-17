# M3_C2_S025 validation resume

**BLOCKED_INDEPENDENT_VALIDATION** on the original block `E351130_N7395490`.
HEAD `da6a1085fd422f81bb966c39cdf18b0b987f7321`, the prior result
`b55ac52879390e13fefb0f16642a034dd28ff7fe603f3c8feed1461a2da37efa`,
the block, intervention, and C2 checkpoint authenticated. The original run
remains intact. No new selection or historical replay occurred.

The prior run had no cached LAZ files. The system DNS lookup and HTTP HEAD
probe failed for `download.geosampa.prefeitura.sp.gov.br`. All three GET
attempts for `4311-221.zip` failed before HTTP with Windows DNS error 11001.
Retries waited 3 and 10 seconds. The official file's availability remains unknown.

Construction stopped before target reads and inference. Independent metrics
and scientific gates remain unevaluated. The model received no verdict.
Training, optimizer steps, alpha changes, PEC and new I15 reads were zero.
Production remained unchanged. The next action is `STOP_REPORT_FAILURE`.

The resume directory is `D:/teste_fathom_SR/S02-I16A-M3-SHRINKAGE-VALIDATION-RESUME/`.
Seven applicable unit tests and simulated transport checks passed.
Offline verification passed with
`.venv/Scripts/python.exe scripts/resume_sr_m3_shrinkage.py --verify`.

Result SHA256 `6e95ac785595df6ebcfbc160dafa63e97a6856c02f3333f4dda8f53cbc58f2ff`.
