# S02-I11 — diagnóstico causal do primeiro treinamento proxy M1


## 1. Objetivo

Diagnosticar M1 e selecionar uma única hipótese futura com TRAIN/DEV. Trata-se de diagnóstico observacional; mecanismos causais não são identificados por este experimento único.

## 2. Baseline

HEAD `47d87fa2def2fed1e25abdf02fd2380e710d42cf`, branch `feature/hydrology-sr-v1.1`. B0 é B_proxy; o residual físico é float64(T_native) − float64(B_proxy). Mesmos splits I09 run05, suporte160/core128, sem sobreposição dos cores; 35/8/20 macroblocks TRAIN/DEV/EVAL.

## 3. Resultado M1 e errata

M1 permanece **REJECT_PROXY**. Checkpoint SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`. Errata01: MAE_B0=0 atribui improvement=0 à mediana e exige MAE_M1=0 no gate separado baseline_zero; sem epsilon. Mediana corrigida 0.20086738231147533; macro MAE/RMSE, median_5percent, fraction_70percent, bootstrap_upper e structural PASS. Somente baseline_zero FAIL. A melhora de médias e de 18/20 blocos não satisfaz uma conjunção que exige identidade exata em todos os blocos B0=0. No EVAL selado, macro MAE passou de 2.06785250 para 1.56542985 m; macro RMSE de 2.93809314 para 2.22171842 m. Os ganhos médios são compatíveis com redução de erro em residual alto, mesmo havendo correção espúria em residual baixo: a tabela de tradeoff TRAIN/DEV documenta essa combinação. O gate estrutural mede outros endpoints/tolerâncias; seu PASS não implica identidade exata.

## 4. Consumo de EVAL

`PROXY_EVAL_V2_STATUS = CONSUMED_BY_M1_ONE_SHOT_EVALUATION`. Uso atual somente POST_MORTEM_DIAGNOSTIC. `FUTURE_M2_REUSE_OF_EVAL_V2 = PROHIBITED_FOR_UNBIASED_MODEL_SELECTION`. A seleção TRAIN/DEV foi selada antes do post-mortem; autenticar hashes de EVAL não é um novo forward.

## 5. Curva de aprendizado

Unidade da tabela: MAE normalizado; multiplicar pelo scale congelado 3.276184347757525 para metros. Sinal **STRONG**. OLS20–30=-0.00363616108/época; queda relativa20→30=10.254808%. Diferenças e rolling slopes são descritivos, com correlação serial; nenhuma época ótima extrapolada.

| época | DEV MAE | ΔMAE | melhora relativa | slope5 | best-so-far |
| --- | --- | --- | --- | --- | --- |
| 20 | 0.4272432 | 0.000738749 | -0.0017321015 | -0.0053374631 | 0.42650445 |
| 21 | 0.4147667 | -0.012476499 | 0.029202336 | -0.0073908755 | 0.4147667 |
| 22 | 0.41172609 | -0.0030406143 | 0.0073309025 | -0.0058912711 | 0.41172609 |
| 23 | 0.40568038 | -0.0060457062 | 0.014683806 | -0.0057165255 | 0.40568038 |
| 24 | 0.40954077 | 0.0038603941 | -0.0095158513 | -0.0044491171 | 0.40568038 |
| 25 | 0.40523082 | -0.0043099532 | 0.010523868 | -0.0021257071 | 0.40523082 |
| 26 | 0.3961591 | -0.0090717207 | 0.022386552 | -0.0031583531 | 0.3961591 |
| 27 | 0.39868355 | 0.0025244493 | -0.0063723118 | -0.0027375335 | 0.3961591 |
| 28 | 0.39581863 | -0.0028649232 | 0.007185958 | -0.0033991567 | 0.39581863 |
| 29 | 0.38831291 | -0.0075057129 | 0.018962506 | -0.0034176289 | 0.38831291 |
| 30 | 0.38343023 | -0.004882685 | 0.012574099 | -0.003582838 | 0.38343023 |

## 6. Shrinkage do residual

| split | std ratio | meanabs ratio | RMS ratio | OLS slope | intercept | Pearson | Spearman | sign agreement |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TRAIN | 0.59112429 | 0.61134784 | 0.59155811 | 0.41356819 | 0.074013204 | 0.69962983 | 0.65041784 | 0.65569143 |
| DEV | 0.55743481 | 0.57169773 | 0.55754136 | 0.36147909 | 0.029594775 | 0.64846881 | 0.57943104 | 0.60265575 |

Estatísticas pooled são descritivas; as métricas por macroblock estão nos JSON. Spearman usa até200000 pares amostrados com seed42; Pearson/OLS usam todos. Inclinação não é gain produtivo. Magnitude conservadora pode resultar de previsibilidade limitada, otimização ou loss; não se atribui causalidade exclusivamente à L1.

## 7. Target zero

| split | n | fração target=0 | mean pred | meanabs pred | std pred | maxabs | fração pred=0 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TRAIN | 2270703 | 0.11539776 | 0.033456641 | 0.052262854 | 0.073757916 | 6.6600703 | 0 |
| DEV | 699462 | 0.15695505 | -0.0033641812 | 0.01135834 | 0.039455438 | 5.2159886 | 0 |

Quantis assinados/absolutos, frações<=.001/.005/.01/.02/.05 e todos os blocos constam de zero_target_analysis.json. spatial_zero_regions.json conta todos os componentes 4-conectados, incluindo pixels isolados; detalha os dez maiores por bloco/máscara, com área física aproximada, elevação, slope, variância B/spectral e predictions. Regiões são recortadas pela união dos cores elegíveis. No análogo DEV perfeitamente plano r001_c008, as correlações de pred entre vizinhos são 0.85347 e 0.72091. Isso mostra estrutura espacial na falsa correção, além de ruído pixelwise independente; não identifica sua causa. Os demais blocos/máscaras incluem a mesma medida.

## 8. Target near-zero

| split | limite \|target\| | n | B0 MAE | M1 MAE | n não-zero | B0 MAE não-zero | M1 MAE não-zero |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TRAIN | 0.01 | 2487559 | 0.0004322379 | 0.070589296 | 216856 | 0.0049582086 | 0.26248579 |
| TRAIN | 0.05 | 3248513 | 0.0071357317 | 0.12604334 | 977810 | 0.023706566 | 0.29737884 |
| TRAIN | 0.1 | 3933553 | 0.018724014 | 0.17478086 | 1662850 | 0.044292572 | 0.34208518 |
| TRAIN | 0.25 | 5325832 | 0.058333382 | 0.2735709 | 3055129 | 0.10168925 | 0.43805654 |
| DEV | 0.01 | 737344 | 0.00025212064 | 0.030282709 | 37882 | 0.0049073344 | 0.37970664 |
| DEV | 0.05 | 876603 | 0.0048946764 | 0.091763208 | 177141 | 0.02422188 | 0.40925125 |
| DEV | 0.1 | 1019106 | 0.014575685 | 0.14604104 | 319644 | 0.046470974 | 0.4407609 |
| DEV | 0.25 | 1337264 | 0.051822065 | 0.24788953 | 637802 | 0.10865407 | 0.50728756 |

Os nove bins fixos e suas fronteiras foram registrados antes dos novos forwards. Magnitude_bins, MAE, bias, médias e sign agreement por bloco/split constam de residual_calibration_*.json. Nenhum limiar de M2 foi escolhido.

## 9. Análogos DEV

| bloco | B0 MAE | M1 MAE | zero fraction | MAE target<=.1 |
| --- | --- | --- | --- | --- |
| r000_c007 | 1.3001489 | 0.91791392 | 0.13421326 | 0.13800495 |
| r001_c008 | 0 | 0.0064478093 | 1 | 0.0064478093 |
| r002_c001 | 1.5707958 | 1.2232768 | 0.002146403 | 0.54499952 |
| r002_c004 | 2.7101333 | 1.9683526 | 0.0029229058 | 0.84011336 |
| r004_c004 | 2.4316758 | 2.1011799 | 0.00023905436 | 0.64338396 |
| r005_c002 | 1.2492592 | 1.0252784 | 0.00034925673 | 0.55394873 |
| r005_c007 | 2.2940403 | 1.7294816 | 0.10548401 | 0.21274098 |
| r006_c002 | 1.3364191 | 1.0775737 | 0.00017801921 | 0.47603211 |

Os dados espaciais complementam a tabela com terreno/variância; a decisão utiliza esses domínios de desenvolvimento, sem thresholds derivados de EVAL.

## 10. False detail espectral

Sinal **WEAK**.

| split | Pearson textura vs \|pred\| | Pearson parcial | fração blocos positiva | meanabs baixa textura | meanabs alta textura |
| --- | --- | --- | --- | --- | --- |
| TRAIN | 0.059284094 | -0.024183823 | 0.48484848 | 0.181506 | 0.15840925 |
| DEV | 0.33330333 | 0.097344639 | 0.625 | 0.028867508 | 0.35514838 |

Textura=RMS do std local3x3 dos cinco canais, dividido pelos std TRAIN congelados; separador é a mediana TRAIN no domínio |target|<=.1. Bandas e gradientes individuais no JSON. Associações não são feature importance causal; terreno, cobertura espectral e zeros de preenchimento confundem a interpretação.

## 11. Balanço da loss TRAIN

| grupo (sobrepostos) | pixel fraction | L1 fraction |
| --- | --- | --- |
| exact_zero | 0.11539776 | 0.0041905492 |
| abs_le_0.1 | 0.19990426 | 0.024277075 |
| abs_le_0.25 | 0.27066027 | 0.051448753 |
| abs_gt_1 | 0.50851016 | 0.8283306 |
| abs_gt_2 | 0.33079703 | 0.68487937 |
| abs_gt_5 | 0.10923453 | 0.36767161 |

CV dos pesos pixelwise entre blocos=0.16349; razão max/min=3; corr peso/meanabs target=0.1727364907361907. Cada bloco tem patch count, valid pixels e contribuição no JSON. Loss aproximada reavaliada no checkpoint selecionado/eval-mode, não reconstrução das contribuições históricas de gradiente em train-mode. Pixel share mede frequência; L1 share mede erro restante, não demonstra pressão de gradiente suficiente. Seleção DEV equal-macroblock e treino pixelwise usam ponderações distintas.

## 12. Tradeoff macroblock

**SUPPORTED**.

| split | ΔMAE blocos meanabs target<=.1 | ΔMAE blocos meanabs target>1 |
| --- | --- | --- |
| TRAIN | 0.059000616 | -0.61894646 |
| DEV | 0.0064478093 | -0.40705933 |

ΔMAE=M1−B0. Todos os blocos e bins fixos no JSON, sem remover casos desfavoráveis. Observação conjunta não comprova conflito causal da loss.

## 13. Progressão dos checkpoints

| época DEV | MAE zero | MAE <=.1 | std ratio | meanabs ratio |
| --- | --- | --- | --- | --- |
| 1 | 0.067609749 | 0.13012045 | 0.19800478 | 0.17387612 |
| 5 | 0.019163785 | 0.077632072 | 0.13608799 | 0.14591511 |
| 15 | 0.019653358 | 0.12983696 | 0.39452932 | 0.38155812 |
| 25 | 0.030264823 | 0.14396784 | 0.49494207 | 0.49899391 |
| 30 | 0.01135834 | 0.14604104 | 0.55743481 | 0.57169773 |

1/5/15/25/30 preservados;10/20 indisponíveis porque não foram novos melhores checkpoints. Inferência DEV somente, com BN congelado, sem adaptação, optimizer ou seleção de novo checkpoint. A ausência histórica de RMSE DEV por época permanece a limitação aceita em I10; RMSE final existe.

## 14. Post-mortem EVAL

Classe **POST_MORTEM_EVAL_EVIDENCE**; somente predictions persistidas.

| bloco | T constante | B=T fraction | target=0 fraction | B0 MAE | M1 MAE | pred bias | pred std | energia bias constante |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| r002_c008 | True | 1 | 1 | 0 | 0.0075954094 | -0.0050113793 | 0.0096438996 | 0.21261593 |
| r000_c002 | False | 0.00063917372 | 0.00063917372 | 0.54490621 | 0.55907628 | 0.023756589 | 0.69394431 | 0.0011706046 |

r002_c008 falha identidade exata; um bias/padrão pequeno ainda viola B0=0→M1=0. r000_c002 contém residual não-zero: sua regressão não é uma segunda prova de falha baseline_zero. Variabilidade Sentinel, correlações, perfis por distância da borda do core e diferenças entre vizinhos nas seams estão em eval_postmortem.json; não identificam causalidade espectral ou imprint por si sós. Em r002_c008, Sentinel tem std não-zero nos cinco canais; Pearson NDVI/pred é 0.16915 (demais bandas |r|<.081). Bias constante explica21.26% da energia de pred; há também variação espacial. MAE pred a0–1pixel da borda do core é0.01145 m contra 0.00382 m no interior32–64; diferenças entre vizinhos nas seams são0.01187 m contra 0.00420 m fora delas: sinal descritivo de imprint do suporte/tile. Em r000_c002 a razão seam/interior é1.0035 e não há o mesmo perfil de borda; não há suporte para atribuir as duas regressões ao mesmo mecanismo. Essas observações são POST_MORTEM_EVAL_EVIDENCE e não motivam uma intervenção adicional. Nenhum resultado EVAL entra no scorecard/seleção da próxima hipótese.

## 15. Hipóteses

| hipótese | status |
| --- | --- |
| H1 | WEAK |
| H2 | SUPPORTED |
| H3 | WEAK |
| H4 | SUPPORTED |
| H5 | NOT_IDENTIFIABLE_FROM_OBSERVATIONAL_RUN |

H1 exige curva descendente, melhora material de zero/near-zero, ausência de degradação tardia e amplitude mais próxima do target. H2 identifica shrinkage descritivo, sem isolar L1. H3 tem suporte parcial: não-zero persiste, mas erro zero melhora materialmente; o critério temporal de estagnação não é satisfeito. H4 avalia piso low-residual; H5 não é identificável sem experimento controlado. Regras e prioridades de seleção foram registradas antes das novas predictions. A revisão interpretativa de H3 corrige sua rotulagem sem alterar a escolha B e sem novos forwards.

## 16. Única próxima hipótese

**CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL**. Escolha baseada exclusivamente nos sinais TRAIN/DEV registrados em hypothesis_scorecard.json. B é sustentada pelo piso generalizado em TRAIN/DEV, pelo análogo DEV r001_c008 e pela degradação near-zero ao longo do treino. Zero DEV melhora de 0.06760975 para 0.01135834 m entre1→30, enquanto MAE <=.1 sobe de 0.13012045 para 0.14604104 m (na época5 era0.07763207). Entre25→30 também piora nesse domínio. Por isso A não satisfaz a condição de identidade/near-zero não degradada, apesar da curva global descendente. E tem associação inconsistente entre TRAIN e DEV; C não tem evidência de dominância amostral; D não é identificável neste experimento. A classe selecionada é uma hipótese de intervenção para desenho posterior; não demonstra que a intervenção resolverá a falha. Não combina classes, não fixa epochs/loss/pesos/gating e não executa M2.

## 17. Futuro holdout

`M2_INDEPENDENT_EVAL_REQUIREMENT = NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED`. Investigar separadamente geografia/source ampliado, novos macroblocks nunca usados, outro mosaico compatível ou corpus externo. Nenhum holdout foi construído aqui. TRAIN/DEV seguem disponíveis; EVAL v2 permanece benchmark histórico/post-mortem.

## 18. Claims e limitações

Escopo: M1_PROXY_POSTMORTEM_AND_NEXT_HYPOTHESIS_SELECTION_ONLY. M1 melhora médias no proxy e falha baseline_zero. Este estudo descreve curva, calibração, abstention e associações; não valida melhor DEM10m, não promete superioridade M2 ou eficácia de mais epochs/nova loss. Quantis/pooled não substituem gates macroblock; correlação não é causalidade. Uma rede contínua sem restrição de identidade não garante zero matemático com treinamento finito. Os critérios descritivos I11 não alteram nenhum gate I08/I10.

| campo | valor |
| --- | --- |
| M1_RESULT | REJECT_PROXY |
| M1_CHECKPOINT_SHA256 | 4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e |
| ERRATA_APPLIED | True |
| PROXY_EVAL_V2_STATUS | CONSUMED_BY_M1_ONE_SHOT_EVALUATION |
| FUTURE_M2_REUSE_OF_EVAL_V2 | PROHIBITED_FOR_UNBIASED_MODEL_SELECTION |
| PROXY_EVAL_NEW_FORWARDS | 0 |
| TRAINING_HORIZON_SIGNAL | STRONG |
| RESIDUAL_SHRINKAGE | SUPPORTED |
| ZERO_TARGET_PIXEL_FRACTION_TRAIN | 0.11539776 |
| ZERO_TARGET_M1_MEAN_ABS_TRAIN | 0.052262854 |
| ZERO_TARGET_M1_MEAN_ABS_DEV | 0.01135834 |
| NEAR_ZERO_DOMAIN_FAILURE | SUPPORTED |
| SPECTRAL_FALSE_DETAIL_SIGNAL | WEAK |
| TRAIN_LOSS_DOMAIN_IMBALANCE | NOT_SUPPORTED_AS_SAMPLING_DOMINANCE |
| TRADEOFF_HIGH_RESIDUAL_VS_IDENTITY | SUPPORTED |
| BEST_EPOCH_AT_LIMIT | True |
| NEXT_TRAINING_HYPOTHESIS | CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL |
| M2_INDEPENDENT_EVAL_REQUIREMENT | NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED |
| TRAINING_EXECUTED | False |
| OPTIMIZER_STEPS | 0 |
| NEW_CHECKPOINT | False |
| PRODUCTION_CHANGE | False |
| NEXT_STAGE | S02_I12_CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL_DESIGN |
| CLAIM_SCOPE | M1_PROXY_POSTMORTEM_AND_NEXT_HYPOTHESIS_SELECTION_ONLY |

## 19. Validação

Resultados executados em validation.json; auditoria de preservação em artifact_audit.json e manifest_after.json. Testes cobrem fronteiras exatas, errata, regressão/trend, pesos, identidade, proibição de forward EVAL/optimizer, escolha única e overwrite. run01 I11 foi interrompido antes de inferência por hash de buffer escalar; run02 produziu todas as predições e a seleção B, mas superestimou suporte temporal de H3. run03 reutiliza os mesmos bytes de predição, corrige essa interpretação e preserva as tentativas anteriores. Nenhum forward foi repetido para a revisão. manifest_before.json autentica os arquivos preservados; os manifests novos autenticam os artefatos I11. Nenhum commit/push, alteração de produção, treinamento ou checkpoint novo.

## 20. Próxima etapa

`S02_I12_CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL_DESIGN`. Somente desenho posterior; nenhum treino M2 automático.
