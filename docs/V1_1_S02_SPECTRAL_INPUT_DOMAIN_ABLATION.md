# S02-I07 — ablação causal do domínio espectral de entrada

## 1. Objetivo

Medir a resposta causal do checkpoint a uma única intervenção de domínio numérico
em R/G/B/NIR. **S1 rejeitada por regressões estruturais; manter a escala atual.**
Não houve mudança produtiva, treinamento, ganho residual ou tentativa de reproduzir C_hist.

## 2. Baselines

Branch `feature/hydrology-sr-v1.1`. HEAD inicial/origin feature:
`4e4c608e8dcf0492c29b8ceb63080713eaeb0d83` (`SR_BASELINE_S02_I07`).
Âncora histórica `SR_BASELINE_S02_V1` preservada:
`a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`.
Main, origin/main e commit apontado por v1.0.0:
`dd292f0060d234f19fc1a9ac9302231aac763d01`.
Checkpoint SHA256:
`47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.

## 3. Hipótese e hipótese concorrente

H1: o domínio espectral documental DN-like pode induzir resposta estruturalmente
coerente. H0: multiplicar os canais desloca a rede de domínio, sem melhoria demonstrada.
O experimento prova sensibilidade causal e caracteriza consequências técnicas;
não autentica domínio de treino nem escolhe uma escala por maximizar métricas internas.

## 4. Preservação

Working tree inicial CLEAN. Feature/main/tag verificados no origin em leitura.
`manifest_before.json` preserva 8873 arquivos: tracked files,
S01, S02-I01–I06 completos, capturas originais, inputs e checkpoint.
`manifest_after.json` registra a rechecagem final e os hashes dos novos artefatos.
Nenhum arquivo produtivo, resultado anterior, máscara ou input foi modificado.
Holdout não consumido. Outputs em `outputs/diagnostics/S02-I07-spectral-domain/`,
ignorados pelo Git. Bytecode foi desabilitado para evitar escrita nos runtimes preservados.

Reprodução, depois do manifesto limpo de Fase 0 (`prepare.py` preservado nos outputs):

```powershell
.venv/Scripts/python.exe scripts/ablate_sr_spectral_input_domain.py --phase forwards
.venv/Scripts/python.exe scripts/ablate_sr_spectral_input_domain.py --phase analyze
```

Também existe `--phase all`. Cada fase recusa overwrite; analisar novamente não
faz novos forwards. O snapshot `executed_forwards.py` identifica o código executado
na fase real; `executed_analysis.py` identifica a análise. O código final só teve
ajustes de formatação de literais após a análise, sem alteração das regras/métricas.
SciPy 1.18.1 reutilizado do runtime diagnóstico congelado da I06, sem instalação
ou alteração de dependências produtivas.

## 5. Contrato S0/S1 e regras prévias

S0 é o tensor capturado float32 NCHW, batch1, sete canais na ordem congelada.
S1 é sua cópia, com `np.multiply(..., np.float32(10000), out=...)` só nos índices
1,2,3,4: red, green, blue, nir. DEM/NDVI/mask preservados byte a byte.
Zeros, sinais e valores negativos são multiplicados sem clipping. NDVI não é
recomputado; channel7 não é invertido. Nenhuma reconstrução a partir de rasters:
o stack é remontado exclusivamente das capturas, overlaps autenticados, retiled
pelo planner produtivo, e cada tile entregue é conferido contra a captura.

S1=`DN_LIKE_SCALE_COUNTERFACTUAL`, não AUTHENTICATED_HISTORICAL_INPUT. A multiplicação
não autentica quantização, offset, dtype original, harmonização, clipping,
scene selection, versão Sentinel, GEE/Earth Search ou execução de treino.

`intervention_contract.json` foi escrito **antes de S0/S1**, com bandas de magnitude,
descritor high-pass I06, gates B/E/F, ocean ceiling, flat control e seleção.
Gate D separa preservação q da intervenção integral: o envelope técnico adicional
prévio sinaliza >10% de suporte completo excedendo 10× o bound numérico congelado
de slope/curvature/roughness/relief/gradient. Não é gate de acurácia nem igualdade.
Esse envelope é um controle de segurança desta etapa; a rejeição também é sustentada
pelos gates E/F já congelados, sem depender desse novo controle D.

## 6. Estatísticas de entrada

Global em suportes de tiles repetidos; todos float32, nonfinite=0:

| canal float32 | S0 min / max | S1 min / max | S1 mean / std | S1 P01 / P50 / P99 |
| --- | --- | --- | --- | --- |
| dem_base | 0 / 1741.62573 | 0 / 1741.62573 | 566.544833 / 432.335286 | 0 / 600.305359 / 1621.06091 |
| red | 0 / 1.04916382 | 0 / 10491.6387 | 454.134991 / 946.201359 | 0 / 195.208549 / 5351.03271 |
| green | 0 / 1.04986548 | 0 / 10498.6553 | 503.209153 / 932.27728 | 0 / 306.685745 / 5335.62064 |
| blue | 0 / 1.16567349 | 0 / 11656.7354 | 422.56294 / 934.784231 | 0 / 215.680618 / 5375.67346 |
| nir | 0 / 1.32254755 | 0 / 13225.4756 | 1716.80612 / 1629.70485 | 0 / 1910.57941 / 6768.52457 |
| ndvi | -0.840588629 / 0.999006808 | -0.840588629 / 0.999006808 | 0.403462365 / 0.394244864 | -0.415741789 / 0.468553632 / 0.910119116 |
| nodata_mask | 0 / 1 | 0 / 1 | 0.996226558 / 0.0613123388 | 1 / 1 / 1 |

P01/P05/P50/P95/P99/P99.9, contagens >1000/5000/10000/15000/20000 e n estão
em S0_input_statistics/S1_input_statistics, por ROI/tile e global.
P99.9 é N/A se n<1000. Os quatro canais S1 continuam floating point, não inteiros
DN autenticados. Capturas dos 126 tensors S1 estão em S1_inputs, com hashes
lógicos, shape/dtype/order e hash por canal em S1_tensor_manifest.
30 tiles têm tensor integral idêntico por os espectrais serem zero;
isso é esperado e não representa ausência da intervenção no restante do corpus.

## 7. Autenticação S0

`INPUT_TENSOR_S0_EXACT = true`; `P_RAW_S0_EXACT = true` nos 126 tiles.
Hooks PyTorch reais comprovam a entrega; adapter/runner/checkpoint preservados.
P merged e nove COGs finais S0 também iguais ao baseline produtivo I05/I06.
S0_replay_exact foi escrito após todos os 126 forwards e antes do primeiro S1.
Qualquer divergência teria parado a fase, sem S1. Sem novos forwards S0 extras.

## 8. Resposta P_raw

Comparações por ROI/chunk/tile, DEM-valid, overlap/single coverage, distância
de fronteira (at,1–2,3–16,17–32,>32) e estratos de terreno congelados em raw_delta.
O raw global inclui halos repetidos, com suporte explicitamente diferente do final.
Mean |Δraw|=0.028290542211; RMS magnitude=0.061223267516;
max |Δraw|=1.289914232679.
Changed fraction=0.732035054; inversão de sinal
0.295401434. Pearson S0/S1=0.181190470,
Spearman=0.221666476. Não são erros contra truth.

## 9. Magnitude da resposta

Métricas numéricas nas unidades que o pipeline interpreta como metros; unidade
aprendida pelo checkpoint permanece UNRESOLVED.

| ROI | mean |raw S0| | mean |raw S1| | ratio / banda | max |S1| |
| --- | --- | --- | --- | --- |
| ocean_core | 0.0156022257 | 0.0158859779 | 1.01818665 / SMALL_RESPONSE | 0.136045918 |
| flat_land | 0.0155747873 | 0.0249336102 | 1.60089572 / MODERATE_RESPONSE | 0.214311004 |
| moderate_slope | 0.0194077236 | 0.0529497064 | 2.72828012 / LARGE_RESPONSE | 0.785466313 |
| steep_rough | 0.0164557994 | 0.0543577882 | 3.30326026 / LARGE_RESPONSE | 1.06749666 |
| valley_like | 0.0154777122 | 0.0354797864 | 2.29231465 / LARGE_RESPONSE | 0.345671713 |
| historical_positive_extreme | 0.0156651812 | 0.0503356555 | 3.21321886 / LARGE_RESPONSE | 1.30185521 |
| historical_south_edge_interior | 0.0137557314 | 0.0260851203 | 1.89630922 / MODERATE_RESPONSE | 0.185143754 |
| historical_south_edge_boundary | 0.0129565745 | 0.0250489544 | 1.9333007 / MODERATE_RESPONSE | 0.19821167 |
| multichunk_control | 0.0181897342 | 0.0315948237 | 1.73695907 / MODERATE_RESPONSE | 0.794992387 |

Global ratio=1.972614588056, MODERATE_RESPONSE.
Bandas prévias: <1,25 SMALL; [1,25;2] MODERATE; >2 LARGE. Magnitude aumenta em
9/9 ROIs, de forma desigual. Residual maior não significa residual melhor.

## 10. Estabilidade e Gate B

`OUTPUT_STABILITY = STABLE`. Max |raw S1|=1.301855206490.
Nenhum raw >2, >5, >10, >25, >50 ou >100. Contagens >0,25/>0,5/>1 nos JSONs.
P1 rejected=0; postguard rejected=0; NO_ACCEPTED_MODEL_PREDICTION=0.
Predefinições: >1% de raw DEM-valid com |P|>50 → UNSTABLE_GUARD_DOMINATED;
>10% com |P|>10 → EXTREME_MAGNITUDE_SHIFT; nonfinite/perda de validade rejeitam.
Nenhum threshold foi reduzido, nenhum raw foi clipado.

## 11. Merge e downstream produtivos

```text
captured S0 -> spectral-only float32 intervention -> PyTorchModelRunner.predict
 -> checkpoint CPU real -> P_raw -> TiledSuperResolutionRunner
 -> COSINE_FEATHER + P1/drop50/renormalize -> P_candidate
 -> finalize_residual_model_output (source-invalid, post50, B+P, round2)
 -> COG float32 local -> se multichunk: _mosaic_outputs, chunk merge/repair/mask/round
 -> COG final
```

Planner/geometrias core128/halo16, checkpoint, modelo, CPU, threads1,
interop1 e seed42 fixos. O merge tiled real é também comparado exatamente
ao scalar produtivo sobre cada novo raw. Composição usa exclusivamente B+P;
não se reabriu G5(B)+P nem gain. Single-chunk segue caminho direto; multichunk
usa o operador produtivo atual, com os mesmos source-invalid/repair/reference.
`merged_response.json` registra distribuição, rejeições e diferenças por chunk.

## 12. Efeito no C final e Gate A

Todos os checks A passaram: nonfinite novo, leakage, perda de validade,
diferença de shape/CRS/transform/máscara/export são zero; determinismo exato.
Comparações C_S1−C_S0 e C_S1−B incluem quantis, sinal, RMS magnitude, extremos,
changed pixels e regiões: fronteiras de tile/chunk, interior, overlap,
external edge, source-zero, NoData boundary e estratos. As classificações
finais são reprojectadas nearest a partir dos estratos congelados; em overlap,
o primeiro chunk na ordem fixa fornece o rótulo, sem alterar pesos do produto.

| ROI | changed fraction | mean |C1−C0| | max |C1−C0| | mean |C1−B| | D técnico / E / F |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0.616414278 | 0.008268283 | 0.109999998 | 0.013076137 | PASS / PASS / PASS suportado |
| flat_land | 0.824800192 | 0.0187850796 | 0.140000105 | 0.0207797079 | PASS / FAIL / FAIL |
| moderate_slope | 0.470975302 | 0.0500663279 | 0.789978027 | 0.0553200598 | PASS / FAIL / FAIL |
| steep_rough | 0.879770136 | 0.0562018874 | 1.06994629 | 0.0570937495 | PASS / FAIL / FAIL |
| valley_like | 0.888227871 | 0.0334182069 | 0.36000061 | 0.0330237498 | PASS / FAIL / FAIL |
| historical_positive_extreme | 0.812736614 | 0.0470840497 | 1.18000006 | 0.0493471763 | FAIL / PASS / FAIL |
| historical_south_edge_interior | 0.859383451 | 0.0233441079 | 0.219970703 | 0.0225850471 | PASS / PASS / PASS suportado |
| historical_south_edge_boundary | 0.858361877 | 0.0227988003 | 0.169921875 | 0.0217910839 | PASS / PASS / PASS suportado |
| multichunk_control | 0.547555236 | 0.0242404947 | 0.709991455 | 0.0289278799 | PASS / FAIL / PASS suportado |

Aqui C0/C1 na tabela significam produtos S0/S1, não as composições C1/C2 da I06.
O baseline final B no multichunk é transportado com os mesmos pesos e repair;
não é uma amostra arbitrária do source.

## 13. Descritor high-pass congelado

Exatamente I06: min(positive,negative)≥0,20; mean |boxmean(P)|/RMS(P)≤0,25 para
32/64/128; média da fração PSD axial detrended Hann em períodos≤32≥0,50.
SUPPORTED exige três propriedades em ≥6/9 ROIs; WEAKLY_SUPPORTED ao menos duas
em ≥6; senão NOT_SUPPORTED. O cálculo S0 reproduz o JSON I06 exatamente.

| ROI | propriedades S0→S1 | S1 sinal balanceado / local mean / HF | S1 positive fraction | S1 HF≤32px |
| --- | --- | --- | --- | --- |
| ocean_core | 1→1 | False / False / True | 0.864386155 | 0.803183665 |
| flat_land | 1→2 | True / False / True | 0.64210384 | 0.817173444 |
| moderate_slope | 1→1 | True / False / False | 0.668394327 | 0.417736968 |
| steep_rough | 0→3 | True / True / True | 0.657912065 | 0.518747573 |
| valley_like | 1→3 | True / True / True | 0.517366745 | 0.626929831 |
| historical_positive_extreme | 1→1 | True / False / False | 0.648653927 | 0.324963031 |
| historical_south_edge_interior | 2→2 | True / False / True | 0.768613665 | 0.765947648 |
| historical_south_edge_boundary | 2→2 | True / False / True | 0.756895619 | 0.772754779 |
| multichunk_control | 0→1 | True / False / False | 0.722623403 | N/A |

S0 e S1: `NOT_SUPPORTED`. S1 satisfaz três propriedades em 2/9 (steep e valley),
ao menos duas em 5/9, abaixo do requisito6. Quatro ROIs ganham propriedades
(saldo global +7). Há mudança de padrão, não apenas amplificação constante;
isso não compensa regressões nem autentica target high-pass do checkpoint.
Local means, PSD e propriedades por ROI estão em highpass_semantics.json.

## 14. P versus high-pass de B

H_B=B−G5(B), mesmos arrays T5 congelados da I06: sigma5px, reflect, truncate4,
order0, float64 intermediário. B é Fathom atual, sem provenance de target.

| ROI | ρ Spearman S0 / S1 | S1 Pearson | S1 cosine | S1 sign agreement | R_abs S0 / S1 | S1 R_scale | S1 a / b |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | N/A / N/A | N/A | N/A | N/A | N/A / N/A | N/A | N/A / N/A |
| flat_land | -0.0264677926 / 0.0147712103 | 0.00943864114 | 0.00906995002 | 0.528904513 | 0.125345768 / 0.197901834 | 0.157220764 | 0.00148395037 / 0.00771541177 |
| moderate_slope | 0.0281485644 / 0.00973997219 | -0.0119650541 | -0.0116126829 | 0.523030467 | 0.01009586 / 0.0330840778 | 0.0461395099 | -0.00055206173 / -0.0236048909 |
| steep_rough | -0.0791940499 / -0.0130296062 | 0.0101126856 | 0.0100590418 | 0.477552303 | 0.00237929239 / 0.0104983904 | 0.0132244664 | 0.000133734871 / 0.0103153095 |
| valley_like | -0.00232341335 / -0.0229168425 | -0.0414104437 | -0.0413787334 | 0.492608617 | 0.00632416428 / 0.0160816211 | 0.0154570114 | -0.0006400817 / -0.00181455224 |
| historical_positive_extreme | 0.0113921605 / -0.114233549 | -0.050983991 | -0.0509178306 | 0.430247162 | 0.00670967441 / 0.0254155759 | 0.0262910882 | -0.00134042461 / -0.00506436353 |
| historical_south_edge_interior | -0.104626484 / -0.0756564279 | -0.0638992173 | -0.0534952117 | 0.482813533 | 0.00364047683 / 0.0093747227 | 0.00784868571 | -0.000501524874 / 0.0159231038 |
| historical_south_edge_boundary | -0.0938311369 / -0.0505876752 | -0.0443122555 | -0.0379340873 | 0.478471847 | 0.00324406541 / 0.00941986152 | 0.00769776469 | -0.000341105316 / 0.014545365 |
| multichunk_control | -0.00904394967 / -0.0117797419 | 0.0047478876 | 0.011147211 | 0.508171887 | 0.00365487973 / 0.00684763434 | 0.00483071058 | 2.29356708e-05 / 0.00175728782 |

Mean |H_B|=3,143583056233. Ratio descritivo merged/H_B:
S0=0.004490060835;
S1=0.010031892788.
Os globais têm suportes descritivos (merged local e HB DEM-valid) distintos;
R_abs por ROI na tabela é pareado. H_B incorpora efeito de fill zero perto de
NoData, conforme I06; não é truth nem alvo de ajuste. Nenhuma inclinação a
foi convertida em gain. Correlações pequenas e sinais variados não sustentam
uma relação high-pass globalmente coerente. Ocean HB=0 → razões/correlações N/A.

## 15. Resposta ao terreno

Mesmo método I06: Pearson/Spearman separados para P e |P| contra elevation,
slope, roughness, curvature, TPI local/intermediário, relief e gradient.
Quantis por estrato em terrain_response; atributos de B são fixos.

| ROI | ρ(|P1|, elevation) | ρ(|P1|, slope) | ρ(|P|,roughness) S0→S1 |
| --- | --- | --- | --- |
| ocean_core | N/A | N/A | N/A→N/A |
| flat_land | 0.0160591305 | 0.0209958987 | -0.0559139226→0.0312285902 |
| moderate_slope | -0.120412684 | -0.105255398 | -0.0286597213→-0.137441307 |
| steep_rough | 0.468104814 | 0.359928339 | -0.347254742→0.422528472 |
| valley_like | -0.0845834502 | -0.0666097087 | -0.00121882942→-0.0830978054 |
| historical_positive_extreme | -0.189957334 | -0.0793927766 | 0.116457225→-0.0453018871 |
| historical_south_edge_interior | -0.149569592 | -0.0148338893 | 0.0919068994→0.0136343577 |
| historical_south_edge_boundary | -0.121785942 | -0.0309213126 | 0.0438720851→-0.0171681538 |
| multichunk_control | 0.0545073129 | -0.0563433349 | -0.0507855881→-0.083108647 |

Não se escolhe S1 por correlação maior. A resposta varia entre domínios e inclui
associações positivas/negativas; nenhuma relação equivale a reconstrução correta.

## 16. Sensibilidade espectral causal

Δraw=P_raw(S1)−P_raw(S0) isola a escala conjunta dos quatro canais.
Associações de |Δraw| com os inputs S0 e terreno:

| ROI / chunk | ρ(|Δraw|, R S0) | NIR S0 | NDVI S0 | slope | roughness |
| --- | --- | --- | --- | --- | --- |
| ocean_core / 0 | 0.0475788094 | 0.0428880334 | -0.0112163951 | N/A | N/A |
| flat_land / 0 | 0.0161039056 | 0.0125754015 | -0.011677042 | 0.0374171688 | 0.0667399796 |
| moderate_slope / 0 | 0.825266781 | 0.824801772 | 0.737381511 | -0.110630387 | -0.129351194 |
| steep_rough / 0 | 0.0748698767 | 0.129466154 | 0.0797413757 | 0.280900613 | 0.339393703 |
| valley_like / 0 | 0.0428091588 | 0.00242850731 | -0.0436432295 | -0.0723206881 | -0.0877923985 |
| historical_positive_extreme / 0 | 0.282665837 | 0.155687159 | 0.0652034028 | 0.179802713 | 0.210135941 |
| historical_south_edge_interior / 0 | -0.0110490925 | 0.00150998144 | 0.02105062 | 0.031154386 | 0.0648248405 |
| historical_south_edge_boundary / 0 | -9.83514862e-05 | -0.00317744711 | 0.00171194079 | -0.00917508529 | 0.0135259199 |
| multichunk_control / 0 | 0.883881626 | 0.890942223 | 0.798301926 | -0.08785337 | -0.120223358 |
| multichunk_control / 1 | 0.277527951 | 0.330781472 | -0.130666751 | -0.0671117856 | -0.0665076613 |

JSON inclui G/B/elevation e sinal/magnitude separadamente. É localização da
sensibilidade à intervenção conjunta, não feature importance de canais individuais.
A rede possui contexto espacial; um pixel espectral zero pode receber resposta
de vizinhança não zero. Não se confunde zero local com tensor integral inalterado.

## 17. Ocean_core

B=0 no proxy validado. S1 mean |C−B|=0.013076137009,
max |C−B|=0.129999995232.
O ceiling médio congelado 0,022613123956531353 passa. **Isso não significa
preservação de padrão**: strict pits 232→1484, flat fraction 0,882187→0,232941;
slope médio 0,01970°→0,05308°, roughness média 0,00549→0,01055 m.
Não surgem metros de relevo, mas cresce a textura centimétrica no controle plano.
Gate E robusto não sinaliza esse domínio dominado por empates dentro de q:
não se omitem os pits/flats descritivos porque o contador robusto é zero.
PSD HF≤32 passa de 0,51994 para 0,80318, sem ser interpretado como melhoria.
Ocean_control=PASS_FROZEN_CEILING é estritamente o resultado desse envelope;
não é aprovação global de água. Não se estende z==0 como máscara fora do proxy.

## 18. Flat_land

Raw mean_abs 0,01557→0,02493; max raw0,21431. Slope médio
0.475178176°→0.495269410°;
mean |Δslope|=0.073524333°.
Roughness média muda pouco (0,44440→0,44573), mas strict pits73→509,
dois novos pits robustos e cinco perdas de downslope robusto. F falha jump x
e bins1–2. `FLAT_CONTROL = FAIL_ROUGHNESS_OR_ROBUST_HYDROLOGY`, aqui por hidrologia;
não se vende microtopografia adicional como detalhe útil.

## 19. Steep_rough

Raw mean_abs cresce ×3,30326, max1,06750. O descritor high-pass ganha três
propriedades; ainda há Pearson(P,H_B)≈0,01011 e Spearman≈−0,01303.
Slope médio quase igual (27.654828715°→
27.655133995°), mas mean |Δslope|≈0,11128°.
Pits5→17 e duas perdas de downslope robusto; bins e periodicidade falham F.
Uma melhoria de descritor nessa ROI não determina a decisão das nove.

## 20. Geomorfologia — Gate D

Mesmos stencils físicos e métricas S02, aspect circular apenas com ambos slopes≥2°.
Mudanças globais/estratos, quantis/extremos e row/col do max estão no JSON.
O gate estrito de preservação q é excedido em nove ROIs, esperado para uma
intervenção integral; ele não foi imposto como igualdade. Envelope técnico
prévio passa8/falha1: historical_positive_extreme, roughness, 10,1264% dos
pixels de suporte completo excedem 10q=0,10m (>10% prévio). Esse resultado
limítrofe não é necessário para a rejeição, já sustentada por E/F/flat.

## 21. Hidrologia — Gate E

Somente HYDROLOGIC_CONSISTENCY. Stencil3×3, q=0,01. Células robustas exigem
todos os oito contrastes S0 com módulo>2q; orçamento ambíguo explícito.
Allowance congelado: zero novos pits robustos/zero perda downslope robusta.

| ROI | strict pits S0→S1 | new robust pits | robust downslope loss | flat fraction S0→S1 |
| --- | --- | --- | --- | --- |
| ocean_core | 232→1484 | 0 | 0 | 0.88218689→0.232940674 |
| flat_land | 73→509 | 2 | 5 | 0.00508117676→0.000198364258 |
| moderate_slope | 39→67 | 11 | 15 | 4.57763672e-05→1.52587891e-05 |
| steep_rough | 5→17 | 0 | 2 | 0→0 |
| valley_like | 158→422 | 17 | 31 | 0.000915527344→0 |
| historical_positive_extreme | 180→1236 | 0 | 0 | 0.459030151→0.123641968 |
| historical_south_edge_interior | 7→12 | 0 | 0 | 6.1515748e-05→0 |
| historical_south_edge_boundary | 16→26 | 0 | 0 | 3.05175781e-05→0 |
| multichunk_control | 259→405 | 23 | 31 | 1.76206279e-05→5.87354263e-06 |

Falhas robustas em cinco ROIs, regressão generalizada (regra prévia ≥3/9).
Pits>q, profundidades, downslope e flat estão no JSON. Não há drainage accuracy.
D8/Dinf/depression volume permanecem indisponíveis, sem engine comparável validado.

## 22. Stitching — Gate F

Mesmo COSINE_FEATHER/P1; comparações eixo/localização com envelopes congelados:
seam e primeira diferença allowance2q=0,02m/px; segunda diferença4q=0,04;
modos periódicos allowance q. Bins at,1–2,3–16,17–32,>32 mantidos.
Falhas: flat_land, moderate_slope, steep_rough, valley_like,
historical_positive_extreme. Exemplos: flat jump x +0,0595154; valley jump x
+0,0636821 m/px. Modos PSD falham em moderate/steep/historical_positive.

Seam score isolado diminui em vários eixos enquanto jumps/bins pioram:
não se escolhe pela média nem se oculta a regressão nas faixas vizinhas.
Algumas falhas incluem maior variação no interior, não prova isolada de causa
no stitching; a intervenção causal demonstrada foi a escala espectral.
Multichunk: tiles e chunk x passam endpoints suportados; chunk y N/A.
Série de apenas dois chunks não sustenta periodicidade de chunk. PSD completo
de multichunk é N/A quando não há transectos completos válidos; não se zera NoData
para inventar espectro. South_interior eixo y não tem fronteira suportada.

## 23. Low-frequency drift

Gσ(C_S1)−Gσ(B), sigma5/10/20, mesma metodologia I06. Mean_abs em suporte
estrito válido, com margem4σ; JSON também contém P95/max_abs e bordas com fill.

| ROI | σ5 mean |LF| | σ10 | σ20 |
| --- | --- | --- | --- |
| ocean_core | 0.010388606 | 0.0104665154 | 0.010958207 |
| flat_land | 0.00746834134 | 0.00765437267 | 0.00847527362 |
| moderate_slope | 0.0465846247 | 0.0416942274 | 0.0312598158 |
| steep_rough | 0.0350816122 | 0.030928561 | 0.0182372572 |
| valley_like | 0.0111742124 | 0.00504536955 | 0.00328149044 |
| historical_positive_extreme | 0.0408381274 | 0.0426798845 | 0.0355213861 |
| historical_south_edge_interior | 0.012695064 | 0.0121717519 | N/A |
| historical_south_edge_boundary | 0.0133400059 | 0.0136164351 | 0.0156049869 |
| multichunk_control | 0.0196354141 | 0.0186234452 | 0.0185509159 |

N/A σ20 south_interior é falta de suporte, não zero. Drift varia por domínio,
sem offsets explosivos ou threshold ativo. Menor drift não é claim de acurácia.

## 24. Determinismo

S1 tem três repetições exatas por cada um dos126 tiles (378 forwards): raw
byte-exact float32, inputs lógicos idênticos, merged e C/B/U/A_effective/máscara
exatos. Capturas individuais e forward_manifest por pass; journal registra
início de cada forward real. Nenhuma repetição extra para obter resultado favorável.

## 25. Compute e testes

Forwards totais504=126 S0+378 S1. Sem controles extras de memória ou inferência.
Fase real109,531s incluindo load/capturas/I/O (hash de preservação inicial fora
desse intervalo); análise65,631s, sem forwards. Pico real
1020.84 MiB;
pico da análise 1059.82 MiB.

| ROI | S0 kernel s | S1 median kernel s | ratio |
| --- | --- | --- | --- |
| ocean_core | 0.4218097 | 0.3869616 | 0.917384309 |
| flat_land | 0.3575838 | 0.3603374 | 1.00770057 |
| moderate_slope | 0.3550226 | 0.353034 | 0.994398667 |
| steep_rough | 0.3766288 | 0.3702293 | 0.983008469 |
| valley_like | 0.3747586 | 0.3517247 | 0.938536701 |
| historical_positive_extreme | 0.345015 | 0.3572522 | 1.0354686 |
| historical_south_edge_interior | 0.1931051 | 0.1933235 | 1.00113099 |
| historical_south_edge_boundary | 0.3552302 | 0.3637146 | 1.02388423 |
| multichunk_control | 2.9469508 | 2.93801 | 0.996966084 |

Soma das medianas por tile S1/S0=0.991003081.
Tempo/inputMP S0=3.620496339s;
S1=3.587923026s. Não ultrapassa guardrail10%.
Não se afirma speedup: S0 tem uma observação/tile, S1 três; cache/cold start e
scheduling podem afetar os tempos. Hooks delimitam o kernel real; estatísticas,
serialização, reconstrução e captura são excluídas. Walls completos por ROI/pass
estão no compute e incluem maior overhead diagnóstico de S1.

Ruff projeto/format novos Python: PASS. 223 testes pertinentes passaram, incluindo
21 novos: quatro canais somente; bytes DEM/NDVI/mask; float32, negativos e zero
sem clipping; nonfinite/overflow; ordem; hashes; repeat; P1/COSINE default;
post50/B+P/round/NoData reais; S0 alterado bloqueado antes do model call;
bandas/safety fractions nos limites; descritor6/9; recusa de overwrite.
Suíte com hardlinks/temporários executada com as permissões necessárias.
Nenhum desses fixtures representa novos forwards científicos do checkpoint.

## 26. Decisão

`SPECTRAL_DOMAIN_CLASSIFICATION = DN_LIKE_REJECTED_STRUCTURAL_REGRESSION`.
`SPECTRAL_DOMAIN_DECISION = KEEP_CURRENT_REFLECTANCE`.
`PRODUCTION_CHANGE = false`.
Resposta não é apenas ganho de amplitude: sinais, correlações e PSD mudam,
mas a melhora local do descritor não compensa falhas robustas e controles.
Não há caminho técnico defensável para adotar ×10000 neste checkpoint/corpus.
Isso não prova que o treino histórico usava reflectance nem resolve output units.
Não se testaram escalas intermediárias ou outras composições.

```json
{
  "S0_REPLAY_EXACT": true,
  "SPECTRAL_INTERVENTION": "RGB_NIR_X10000_ONLY",
  "NDVI_UNCHANGED": true,
  "MASK_UNCHANGED": true,
  "DEM_UNCHANGED": true,
  "S1_DETERMINISM": "EXACT_THREE_REPETITIONS",
  "RAW_MEAN_ABS_S0": 0.017092016928899768,
  "RAW_MEAN_ABS_S1": 0.033715961933255365,
  "RAW_MAGNITUDE_RATIO": 1.972614588056443,
  "RAW_MAGNITUDE_BAND": "MODERATE_RESPONSE",
  "RAW_MAX_ABS_S1": 1.301855206489563,
  "P1_REJECTED_RAW_COUNT": 0,
  "POSTGUARD_REJECTED_COUNT": 0,
  "OUTPUT_STABILITY": "STABLE",
  "HIGH_PASS_LIKE_OUTPUT_S0": "NOT_SUPPORTED",
  "HIGH_PASS_LIKE_OUTPUT_S1": "NOT_SUPPORTED",
  "MODEL_TO_BASE_HIGHPASS_RATIO_S0": 0.004490060834710139,
  "MODEL_TO_BASE_HIGHPASS_RATIO_S1": 0.010031892788027085,
  "OCEAN_CONTROL": "PASS_FROZEN_CEILING",
  "FLAT_CONTROL": "FAIL_ROUGHNESS_OR_ROBUST_HYDROLOGY",
  "GATE_A": "PASS",
  "GATE_D": {
    "technical_fail_ROIs": [
      "historical_positive_extreme"
    ],
    "equality_required": false
  },
  "GATE_E": {
    "fail_ROIs": [
      "flat_land",
      "moderate_slope",
      "steep_rough",
      "valley_like",
      "multichunk_control"
    ],
    "generalized": true
  },
  "GATE_F": {
    "fail_ROIs": [
      "flat_land",
      "moderate_slope",
      "steep_rough",
      "valley_like",
      "historical_positive_extreme"
    ],
    "unsupported_endpoints": "N/A; never zero PASS"
  },
  "LOW_FREQUENCY_RESPONSE": "MEASURED_SIGMA_5_10_20_STRICT_AND_EDGE_SUPPORTS",
  "SPECTRAL_DOMAIN_CLASSIFICATION": "DN_LIKE_REJECTED_STRUCTURAL_REGRESSION",
  "SPECTRAL_DOMAIN_DECISION": "KEEP_CURRENT_REFLECTANCE",
  "PRODUCTION_CHANGE": false,
  "NEW_FORWARDS": 504,
  "CLAIM_SCOPE": "SPECTRAL_INPUT_DOMAIN_CAUSAL_ABLATION_TECHNICAL_ONLY",
  "NEXT_STAGE": "MODEL_RETRAINING_DESIGN",
  "next_stage_started": false,
  "ROI_consistency": {
    "magnitude_increases": 9,
    "highpass_properties_improve": 4,
    "aggregate_highpass_property_gain": 7
  },
  "checkpoint_unit": "UNRESOLVED",
  "training_domain_authenticated": false,
  "holdout_consumed": false,
  "gain_tested": false
}
```

## 27. Claims e limitações

Permitidos: sensibilidade causal à escala conjunta, magnitude e estrutura da
resposta, estabilidade, efeitos técnicos D/E/F, diferenças S0/S1 e consistência
limitada com semântica documental. Proibidos: DN-like mais acurado, SR mais correta,
erro/RMSE real menor, treino DN-like provado, maior residual/frequência melhor,
S1=reprodução histórica. C_hist/B-spline não foram comparadores de qualidade.
Unidades/target do checkpoint seguem UNRESOLVED. Corpus diagnóstico finito,
observações espaciais dependentes; sem p-values que assumam independência.
Domínio de treino inclui outras incertezas de source/scene/mask/target que não
foram alteradas aqui. Não se conclui superioridade geral de reflectance.

## 28. Próxima etapa

`NEXT_STAGE = MODEL_RETRAINING_DESIGN`, escolhida porque S1 foi rejeitada e
nenhum contrato espectral alternativo defensável emergiu. Não iniciada.
`CLAIM_SCOPE = SPECTRAL_INPUT_DOMAIN_CAUSAL_ABLATION_TECHNICAL_ONLY`.
Nenhum commit, push, ganho, treinamento ou alteração produtiva.
Arquivos novos: este relatório, scripts/ablate_sr_spectral_input_domain.py e
tests/unit/test_sr_spectral_domain_ablation.py. Validação de refs, hashes,
outputs ignorados e git status em manifest_after.json.
