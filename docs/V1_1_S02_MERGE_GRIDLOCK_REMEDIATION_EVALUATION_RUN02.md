# S02-I16A-R2-R1 — Avaliação de merge e fase da grade

## 1. Objetivo

Avaliar merge e origem da grade com o mesmo M2 e as mesmas entradas.

## 2. Baseline

HEAD e origin local autenticados em `1e741f41d8302d16651c917393c16c9e2bc68d72`. R1 PASS, `NO_ACCEPTABLE_CANDIDATE`,
SHA-256 `f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa`. Todos os tratamentos históricos reduziram o p95 bruto
e aumentaram a costura nas linhas C0. H2 contexto SUPPORTED, geometria isolada NOT_SUPPORTED.

## 3. Contrato R2

SHA-256 `4cdf3b9f16001f68df4af43b4caa6a9c8f7e1b4dba85b6b5312d0b6129542491`. O R0 anterior mantém SHA-256 `147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb`.
A soma dos pesos efetivos do cosseno atual é unitária. Defeito de implementação NOT_SUPPORTED.

## 4. Recibo de execução

Tentativa exclusiva 2 emitida em
2026-11-09T19:54:15.923406+00:00 antes do primeiro forward.
[Recibo e locks](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run02/execution_receipt.json)

## 5. M2

Checkpoint `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`, epoch 49, global step 3724, experimental proxy.
CPU determinística, `eval()`, `no_grad()`. Estado antes e depois idêntico.

## 6. ROIs

As nove ROIs I16A permanecem `DEVELOPMENT_DIAGNOSTIC_ONLY`. O oráculo tem duas ROIs.

## 7. Gate F decomposto

Comparações congeladas com LEGACY em linhas C0 e linhas históricas extras, com
primeiras diferenças, derivada, contraste e suporte. PSD em 16/32/128/160 px por eixo.
Endpoints sem suporte continuam explícitos. A aprovação exige o Gate F completo.

## 8. C0

Foram reutilizados tiles, residual, Gate F/E e diagnóstico estrutural. Reconstrução
de C0 e P0 conferiu com os produtos selados. F 0/9, borda FAIL 9/9, PSD FAIL 7/9.

## 9. CENTER_VALID

Cores contíguos aceitos uma vez, com `16:144` no tile completo e recorte externo por
offset. Zero forwards novos. Na tentativa 2, os rasters de run01 são reutilizados
e o suporte Gate F é conferido por eixo, tipo de comparação e coordenadas.
A cobertura externa por ROI está nos JSONs.

## 10. LINEAR_POU

Pares lineares complementares autenticados pelo hash dos bytes binário64.
Mesmos tiles, com normalização após a rejeição congelada. Zero forwards novos.

## 11. EXACT_COSINE_POU

Cosseno complementar congelado em 32 amostras e diferente do cosseno atual.
Mesmos tiles e zero forwards novos.

## 12. P4

P0 reutilizado. PX, PY e PXY preservaram a geometria e mudaram somente a origem da grade.
Média aritmética na interseção das quatro máscaras, igual à C0.
Nenhum pixel externo válido excluído.
Custo nominal 4×, antes de overhead, usado apenas no desempate.

| ROI | P0 | PX | PY | PXY | Repetições | Total P4 |
| --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0 | 9 | 9 | 9 | 27 | 54 |
| flat_land | 0 | 9 | 9 | 9 | 0 | 27 |
| moderate_slope | 0 | 9 | 9 | 9 | 0 | 27 |
| steep_rough | 0 | 9 | 9 | 9 | 0 | 27 |
| valley_like | 0 | 9 | 9 | 9 | 0 | 27 |
| historical_positive_extreme | 0 | 9 | 9 | 9 | 0 | 27 |
| historical_south_edge_interior | 0 | 6 | 6 | 6 | 0 | 18 |
| historical_south_edge_boundary | 0 | 9 | 9 | 9 | 0 | 27 |
| multichunk_control | 0 | 51 | 48 | 51 | 0 | 150 |

## 13. Oráculo monolítico

| ROI | F C0 | F mono | 16 m | 32 m | 128 m | 160 m | Pits | Perdas | Endpoints C0 persistentes | Interpretação |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flat_land | FAIL | FAIL | 0.0017364 | 0.00263939 | 0.0217546 | 0.0217546 | 17 | 17 | 4 | Persistência no oráculo |
| steep_rough | FAIL | FAIL | 0.101014 | 0.130522 | 0.18653 | 0.18653 | 55 | 55 | 8 | Persistência no oráculo |

## 14. Resultados de borda e Gate F

| Candidato | Elegível | Borda PASS | PSD PASS | F PASS | PSD FAIL endpoints | Costura macro (m/px) | F seam macro / aumento vs LEGACY (m/px) | Pits | Perdas | Pits int. | Perdas int. | E PASS | Não finitos | NoData | Custo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R2_C0_CURRENT | False | 0 | 1 | 0 | 52 | 2.64836 | 0.779351 | 757 | 757 | 148 | 148 | 1 | 0 | 0 | 1 |
| R2_M1_CENTER_VALID | False | 0 | 1 | 0 | 52 | 2.63063 | 0.741591 | 752 | 752 | 148 | 148 | 1 | 0 | 0 | 1 |
| R2_M2_LINEAR_POU | False | 0 | 1 | 0 | 52 | 2.65048 | 0.777462 | 766 | 766 | 148 | 148 | 1 | 0 | 0 | 1 |
| R2_M3_EXACT_COSINE_POU | False | 0 | 1 | 0 | 52 | 2.66549 | 0.780548 | 743 | 743 | 148 | 148 | 1 | 0 | 0 | 1 |
| R2_P4_FOUR_PHASE_AVERAGE | False | 0 | 1 | 0 | 52 | 2.7246 | 0.761765 | 713 | 713 | 135 | 135 | 1 | 0 | 0 | 4 |

| Candidato | ROI | Borda | PSD | F | Costura (m/px) | Modos FAIL | Gate E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R2_C0_CURRENT | ocean_core | FAIL | PASS | FAIL | 0.282807 | — | PASS |
| R2_C0_CURRENT | flat_land | FAIL | FAIL | FAIL | 1.57687 | x/128, x/160, y/128, y/160 | FAIL |
| R2_C0_CURRENT | moderate_slope | FAIL | FAIL | FAIL | 1.4622 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | steep_rough | FAIL | FAIL | FAIL | 4.79221 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | valley_like | FAIL | FAIL | FAIL | 1.13048 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | historical_positive_extreme | FAIL | FAIL | FAIL | 0.18519 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | historical_south_edge_interior | FAIL | FAIL | FAIL | 2.46225 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | historical_south_edge_boundary | FAIL | FAIL | FAIL | 9.70499 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_C0_CURRENT | multichunk_control | FAIL | NOT_ASSESSABLE | FAIL | 2.23824 | — | FAIL |
| R2_M1_CENTER_VALID | ocean_core | FAIL | PASS | FAIL | 0.106766 | — | PASS |
| R2_M1_CENTER_VALID | flat_land | FAIL | FAIL | FAIL | 0.542017 | x/128, x/160, y/128, y/160 | FAIL |
| R2_M1_CENTER_VALID | moderate_slope | FAIL | FAIL | FAIL | 2.23231 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | steep_rough | FAIL | FAIL | FAIL | 4.79971 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | valley_like | FAIL | FAIL | FAIL | 0.855698 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | historical_positive_extreme | FAIL | FAIL | FAIL | 0.160947 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | historical_south_edge_interior | FAIL | FAIL | FAIL | 2.68166 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | historical_south_edge_boundary | FAIL | FAIL | FAIL | 9.73735 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M1_CENTER_VALID | multichunk_control | FAIL | NOT_ASSESSABLE | FAIL | 2.55922 | — | FAIL |
| R2_M2_LINEAR_POU | ocean_core | FAIL | PASS | FAIL | 0.276125 | — | PASS |
| R2_M2_LINEAR_POU | flat_land | FAIL | FAIL | FAIL | 1.54139 | x/128, x/160, y/128, y/160 | FAIL |
| R2_M2_LINEAR_POU | moderate_slope | FAIL | FAIL | FAIL | 1.4906 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | steep_rough | FAIL | FAIL | FAIL | 4.79367 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | valley_like | FAIL | FAIL | FAIL | 1.12252 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | historical_positive_extreme | FAIL | FAIL | FAIL | 0.182752 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | historical_south_edge_interior | FAIL | FAIL | FAIL | 2.47091 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | historical_south_edge_boundary | FAIL | FAIL | FAIL | 9.72423 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M2_LINEAR_POU | multichunk_control | FAIL | NOT_ASSESSABLE | FAIL | 2.25211 | — | FAIL |
| R2_M3_EXACT_COSINE_POU | ocean_core | FAIL | PASS | FAIL | 0.2757 | — | PASS |
| R2_M3_EXACT_COSINE_POU | flat_land | FAIL | FAIL | FAIL | 1.52276 | x/128, x/160, y/128, y/160 | FAIL |
| R2_M3_EXACT_COSINE_POU | moderate_slope | FAIL | FAIL | FAIL | 1.51702 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | steep_rough | FAIL | FAIL | FAIL | 4.81468 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | valley_like | FAIL | FAIL | FAIL | 1.12522 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | historical_positive_extreme | FAIL | FAIL | FAIL | 0.183422 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | historical_south_edge_interior | FAIL | FAIL | FAIL | 2.49458 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | historical_south_edge_boundary | FAIL | FAIL | FAIL | 9.77721 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_M3_EXACT_COSINE_POU | multichunk_control | FAIL | NOT_ASSESSABLE | FAIL | 2.27887 | — | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | ocean_core | FAIL | PASS | FAIL | 0.278737 | — | PASS |
| R2_P4_FOUR_PHASE_AVERAGE | flat_land | FAIL | FAIL | FAIL | 1.25928 | x/128, x/160, y/128, y/160 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | moderate_slope | FAIL | FAIL | FAIL | 1.61194 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | steep_rough | FAIL | FAIL | FAIL | 5.18877 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | valley_like | FAIL | FAIL | FAIL | 1.16079 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | historical_positive_extreme | FAIL | FAIL | FAIL | 0.187046 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | historical_south_edge_interior | FAIL | FAIL | FAIL | 2.6513 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | historical_south_edge_boundary | FAIL | FAIL | FAIL | 9.80121 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | multichunk_control | FAIL | NOT_ASSESSABLE | FAIL | 2.38229 | — | FAIL |

## 15. Periodicidade

| Produto | 16 | 32 | 128 | 160 | Unidade |
| --- | --- | --- | --- | --- | --- |
| R2_C0_CURRENT | 12 | 12 | 14 | 14 | endpoints FAIL |
| R2_M1_CENTER_VALID | 12 | 12 | 14 | 14 | endpoints FAIL |
| R2_M2_LINEAR_POU | 12 | 12 | 14 | 14 | endpoints FAIL |
| R2_M3_EXACT_COSINE_POU | 12 | 12 | 14 | 14 | endpoints FAIL |
| R2_P4_FOUR_PHASE_AVERAGE | 12 | 12 | 14 | 14 | endpoints FAIL |
| P4 / P0 | 0.963775 | 0.961963 | 0.813823 | 0.813823 | razão média PSD |
| flat_land | 0.0017364 | 0.00263939 | 0.0217546 | 0.0217546 | amplitude média (m) |
| steep_rough | 0.101014 | 0.130522 | 0.18653 | 0.18653 | amplitude média (m) |

A tabela mostra amplitudes/razões médias entre eixos suportados.
Cada endpoint, eixo, fase e amplitude está nos diagnósticos por ROI.

## 16. Comparação causal de merge

| Candidato | Tiles C0 idênticos | Operador | Costura macro | PSD endpoints FAIL | Hidro guardrail | Efeito material |
| --- | --- | --- | --- | --- | --- | --- |
| R2_C0_CURRENT | True | COSINE_FEATHER | 2.64836 | 52 | True | False |
| R2_M1_CENTER_VALID | True | CENTER_VALID | 2.63063 | 52 | True | False |
| R2_M2_LINEAR_POU | True | LINEAR_POU | 2.65048 | 52 | False | False |
| R2_M3_EXACT_COSINE_POU | True | EXACT_COSINE_POU | 2.66549 | 52 | True | False |

Cada ROI registra o mesmo hash do arquivo de tiles C0 nas três variantes,
a diferença pixel a pixel contra o residual C0 e os endpoints antes da seleção.

## 17. Resposta de frequência P4

| ROI | P0 | PX | PY | PXY | P4 C0 fixo | 16 razão | 32 razão | 128 razão | 160 razão | Gate F |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0.141626 | 0.138681 | 0.00445861 | 0 | 0.278737 | 1.01728 | 1.11548 | 0.437352 | 0.437352 | FAIL |
| flat_land | 0.780449 | 0.796556 | 0.0113212 | 0 | 1.25928 | 0.957225 | 0.935484 | 0.816563 | 0.816563 | FAIL |
| moderate_slope | 0.817165 | 0.119659 | 0.804068 | 0 | 1.61194 | 0.958003 | 0.96545 | 1.04561 | 1.04561 | FAIL |
| steep_rough | 2.29685 | 2.37811 | 0 | 0 | 5.18877 | 1.00108 | 0.996518 | 0.840794 | 0.840794 | FAIL |
| valley_like | 0.52663 | 0.555074 | 0 | 0 | 1.16079 | 0.938018 | 0.968894 | 0.982098 | 0.982098 | FAIL |
| historical_positive_extreme | 0 | 0 | 0 | 0 | 0.187046 | 1.01175 | 1.01898 | 1.04079 | 1.04079 | FAIL |
| historical_south_edge_interior | 1.45183 | 0.272805 | 1.2255 | 0.0814777 | 2.6513 | 0.912423 | 0.807696 | 0.662857 | 0.662857 | FAIL |
| historical_south_edge_boundary | 4.85701 | 4.81775 | 1.37132 | 0.151964 | 9.80121 | 0.914416 | 0.887201 | 0.684521 | 0.684521 | FAIL |
| multichunk_control | 1.09701 | 1.10068 | 0.00891838 | 0.0299761 | 2.38229 | — | — | — | — | FAIL |

P0/PX/PY/PXY exibem o máximo agrupado nas suas linhas. P4 exibe o máximo
congelado de C0. As linhas deslocadas são apenas diagnósticas. O modelo
ideal de translação mantém 16/32 px, cancela 128 px e retém cerca de 31% em 160 px.
As razões PSD também refletem a resolução dos bins, inclusive quando 128 e 160 compartilham um bin.

## 18. Interpretação do oráculo

Persistência forte foi definida como FAIL em ambas as ROIs com retenção de pelo
menos metade dos endpoints periódicos reprovados em C0. ROIs persistentes
observadas: flat_land, steep_rough.

## 19. Guardrails hidrológicos

Limites inclusivos 757/757/148/148. Cada ROI conferiu o hash da máscara interior C0.
O guardrail é secundário; os JSONs incluem contagens próximas à costura e Gate E.

## 20. Estrutura

Slope, roughness, curvature e local relief 3×3 foram comparados a B0 pelos operadores
congelados, com uso descritivo.

## 21. Residuais

Os JSONs por ROI registram média, média absoluta, desvio-padrão, percentis,
mínimo, máximo e frações acima de 0,25/0,5/1/2/5/10/50 m.

## 22. Elegibilidade técnica

Cobertura, grid, NoData, finitude, entrada e suporte congelado foram conferidos.
Ocean_core repetiu os três forwards de fase em ordem inversa e os merges
foram acumulados na ordem canônica. Os replays de merge também conferiram.

## 23. Elegibilidade científica

Exige aprovação técnica, Gate F completo 9/9 e quatro guardrails.
Oráculo fora da seleção.

## 24. Seleção lexicográfica

Usa as sete chaves exatas do contrato. Sem combinação ponderada.
Seleção: nenhuma.

## 25. Matriz de hipóteses

| Hipótese | Evidência a favor | Evidência contra ou limite | Status |
| --- | --- | --- | --- |
| H6 merge | Nenhuma variante material | O efeito em métricas é distinto da elegibilidade | NOT_SUPPORTED |
| H7 grid-lock | 0 modos acompanharam a fase, 0 também atenuaram em P4 | 16/32 são invariantes ao deslocamento ideal de 64 px; há bins compartilhados | UNRESOLVED |
| H8 periodicidade intrínseca | flat_land, steep_rough | Dois oráculos com entradas fixas. A geografia também pode contribuir. | SUPPORTED |

## 26. I15 e referência

I15 fechado, referência PEC cega, zero downloads, leituras de alvo e passos de otimizador.

## 27. Produção

Checkpoint de produção, API, tiler, merge e configuração preservados.
I16B e I16C bloqueados.

## 28. Validação

[Validação pré-execução](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run02/pre_execution_validation.json) e
[manifesto selado](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run02/result_manifest.json). `--verify` confere
hash, tamanho e mtime por leitura.

## 29. Limites

Os resultados medem remediação na suite de desenvolvimento. O oráculo não
estabelece generalização nem atribuição exclusiva à rede.

## 30. Decisão

`PASS` · `NO_ACCEPTABLE_CANDIDATE`.
Forwards novos totais 386. SHA-256 do resultado
`c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7`. [Decisão JSON](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run02/decision.json)

## 31. Próxima etapa

`S02_I16A_M3_RETRAINING_DESIGN`.
