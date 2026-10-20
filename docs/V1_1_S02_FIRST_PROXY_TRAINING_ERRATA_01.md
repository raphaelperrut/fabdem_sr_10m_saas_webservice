# S02-I10 — errata analítica 01: relative_MAE_improvement

Esta errata corrige exclusivamente a interpretação analítica dos 20 resultados
por macroblock já selados em run01. Ela substitui as afirmações de mediana
indefinida e falha de median_5percent nas seções 14, 21 e 22 do relatório original.
O relatório, código executado, métricas e decisão históricos permanecem intactos.

| Campo | Evidência original | Interpretação corrigida |
| --- | --- | --- |
| Mediana relativa dos 20 blocos | null | 0.20086738231147533 |
| median_5percent | FAIL | PASS |
| baseline_zero | FAIL | FAIL |
| PROXY_ACCURACY_GATE | FAIL | FAIL |
| MODEL_RESULT | REJECT_PROXY | REJECT_PROXY |

Quando MAE_B0 == 0, relative_MAE_improvement = 0 para a mediana, sem epsilon.
Separadamente, baseline_zero exige MAE_M1 == 0. Em r002_c008, MAE_M1 =
0.007595409377389508 m; improvement = 0 e baseline_zero = false. Todos os
20 blocos permanecem na mediana; nenhum limiar ou outra métrica foi alterado.

Não houve treino, optimizer.step ou novos forwards DEV/EVAL. A avaliação lógica
original permanece única. O checkpoint selecionado permanece com SHA256
`4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`. O próximo estágio continua
S02_I11_PROXY_TRAINING_DIAGNOSIS, sem execução automática.

Artefatos corrigidos, explicitamente suplementares e separados do run01:

- [Mediana e improvements por bloco](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/relative_mae_improvement_corrected.json)
- [Gates corrigidos](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/proxy_acceptance_gates_corrected.json)
- [Visão corrigida da decisão](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/decision_corrected.json)
- [Proveniência e contadores](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/correction.json)
- [Validação](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/validation.json)
- [Auditoria de preservação](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/errata01-relative-mae/manifest_after.json)
