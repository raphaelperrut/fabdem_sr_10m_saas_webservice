# M3 — diagnóstico do treino real

HEAD `938b50ad2413e6d0ee3882008c626dfd2a6440b5`, branch
`feature/hydrology-sr-v1.1`. Âncora one-shot:
`79548e4cfc89f3aa0a710860e27c76202c8648d7c9a4cdfc9b087233443cf67d`.
C2 permanece congelado na época 25, passo 150, checkpoint SHA-256
`ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67`.

## Populações e isolamento

Autenticar o resultado one-shot completo e seus recibos antes de novos valores
diagnósticos. O verificador histórico é reutilizado com apenas sua guarda de
HEAD substituída em memória pela guarda deste sucessor; código/artefatos antigos
não são editados. Registrar `m3_diag_authentication.json` e `m3_diag_plan.json`.
Os resultados anteriores de confirmação já são conhecidos; o plano não reivindica
cegueira retrospectiva. Hipóteses e oráculos são diagnósticos, sem novo gate.

TRAIN é a união única dos cores efetivamente supervisionados nas duas vistas
dos seis meta-patches existentes. Vistas canônicas têm prioridade nas sobreposições,
seguidas pelas deslocadas e pela ordem original de patch, antes de ler valores.
São 77.824 células por grupo. Reportar também a referência canônica de 49.152
células por grupo usada na calibração original. Isso não cria split, patch ou
normalização: distingue população supervisionada do polígono TRAIN, que contém
áreas nunca usadas na loss.

Inferir C2 sobre os pares de suportes 160×160 originais em eval/no-grad e sobre
DEV com a inferência canônica congelada. CONFIRM usa **P salvo no one-shot**,
sem novo forward. Conferir B10/T10/máscara/SR do cache contra os mesmos dados.
Refazer apenas análises diagnósticas do conjunto consumido. O replay das métricas
DEV/CONFIRM deve coincidir exatamente com os registros históricos.

G01/G02, memberships, emenda `TWO_GROUP_FULL_SPAN_STRIPS_V1`, guard bands,
normalização, alvo e checkpoint ficam imutáveis. Zero otimização/retreino, zero
inferência C0/C1/C3 em CONFIRM, zero PEC ou nova avaliação I15. Produção inalterada.

## Métodos

Para os seis domínios G01/G02 × TRAIN/DEV/CONFIRM, calcular R=T10−B10 e P em metros,
mean/median/std/p05/p50/p95, Pearson e Spearman com empates por rank médio.
Sinal: igualdade de sign(P)/sign(R) em |R|≥0,5 m; previsão zero conta como desacordo.
Domínios constantes/indefinidos são null, sem correlação fabricada.

Comparar E0=−R e E1=P−R nos mesmos pixels válidos; reportar MAE/RMSE/bias,
fração estritamente melhorada e mean(|E0|−|E1|). Os bins não sobrepostos são
[0,0.5), [0.5,1), [1,2), [2,3), [3,5), [5,10] e >10 m. Nenhum pixel é filtrado
pela magnitude de resíduo ou desempenho.

Distribuições: R_target, B10, NDVI e módulo do gradiente central de T10 (m/m,
grade de 10 m, stencil completo). TRAIN calcula gradiente antes do recorte dos
cores; DEV/CONFIRM não cruzam seus limites. Reportar suporte, mean/std, KS
empírico determinístico TRAIN–DEV, TRAIN–CONFIRM e DEV–CONFIRM. Sem p-values ou
suposição de independência espacial. As novas estatísticas não calibram o modelo.

Perfis de todas as linhas/colunas DEV e CONFIRM reportam MAE B0/C2 e mean P.
Reportar também as bandas geométricas derivadas de RF85 (raio 42 px) e do halo
16 px (déficit de contexto 26 px junto aos limites dos cores). Essas associações
não identificam causalmente o efeito da geometria sem outro experimento.

Oráculo fixo: alphas 0, 0.25, 0.50, 0.75, 1.00 sobre o mesmo P em DEV/CONFIRM,
sempre os mesmos pixels. Nenhum alpha é escolhido, implementado ou implantado.
H2 requer que pelo menos dois dos três alphas interiores removam ≥50% da piora
G01 em ambas MAE/RMSE e preservem melhoria G02 nas duas métricas. Outros indícios
parciais são separados. O oráculo não prova um erro universal de escala/unidade.

H3 separa maioria de sinais errados de inversão global (também exigindo ambas
correlações ≤−0.2). H4 decompõe a regressão de MSE em mudança de bias² e variância
centrada; nenhum offset/mean correction é avaliado. H5 é, no máximo, parcialmente
suportada por padrões espaciais sem mudar a geometria. H6/H1 usam distâncias
medidas e o contraste entre os dois grupos, com critérios registrados no plano.

## Saídas e verify

Diretório `D:/teste_fathom_SR/S02-I16A-M3-REAL-TRAINING-DIAGNOSIS/`.
`m3_diag_summary.json` contém os seis domínios, bins, distribuições, perfis completos,
referência TRAIN canônica e decisões H1–H6. `m3_diag_shrinkage.json` reporta todos
os alphas, sem seleção. `decision.json` registra exatamente uma família de
intervenção recomendada, que não é implementada nesta etapa.

Executar `.venv/Scripts/python.exe scripts/diagnose_sr_m3_real_training.py` para
o diagnóstico; com `--verify`, autenticar apenas hashes offline e somente leitura,
sem modelo, inferência ou recomputação científica. Nenhum commit ou push.

## Diagnóstico executado

`M3_REAL_TRAINING_DIAGNOSIS_STATUS=PASS_DIAGNOSIS_COMPLETE`.
O replay de DEV coincidiu exatamente com as métricas de treino e a análise do P
de CONFIRM coincidiu exatamente com o one-shot. Houve seis batches dos pares
TRAIN e dez forwards canônicos DEV, todos de C2; zero novo forward CONFIRM.
O resultado confirmatório anterior continua `REJECT_M3_REAL_CONFIRM`.

O mecanismo primário observado é **amplitude excessiva e cauda negativa de P
em G01_CONFIRM**. R nesse domínio tem média -1,057 m e desvio 2,267 m; P tem
média -3,544 m e desvio 4,076 m. O p05 de P é -12,266 m, contra -4,390 m de R.
Em G01_DEV, P tinha desvio 0,944 m e produzia ganho de MAE de 0,119 m; em
G02_DEV, as pequenas correções produziam ganho de 0,028 m. O ganho DEV era,
portanto, modesto e não demonstrava controle das amplitudes na outra faixa G01.

Em G01_CONFIRM, somente 42,96% dos pixels melhoram. O dano se concentra nos
resíduos pequenos: em |R|<0,5 m, 12.720 pixels têm R médio -0,024 m, mas P médio
-5,282 m; o MAE sobe de 0,245 para 5,288 m nesse bin. Os bins |R|<2 m acumulam
praticamente toda a piora líquida de MAE, compensada parcialmente pelos bins
de resíduos maiores. A concordância de sinal é 75,73%, superior à de G02_CONFIRM:
acertar predominantemente o sinal negativo não impede overshoot. Pearson 0,109
e Spearman 0,198 indicam correspondência fraca de magnitude/ordem local.

G02_CONFIRM tem resíduos maiores: R médio -2,191 m, desvio 5,466 m, enquanto
P médio -2,432 m remove a maior parte do bias B0. Pearson/Spearman são
0,292/0,419; 60,27% dos pixels melhoram. A fração com |R|≥5 m é muito maior
que em G01, permitindo que os benefícios nos resíduos grandes compensem os
danos nos pequenos. O ganho médio de MAE é 0,220 m, contra perda de 1,636 m em
G01_CONFIRM. Isso explica a piora pooled apesar da melhora G02.

O bias é relevante, mas não explica sozinho o caso G01: 25,77% do acréscimo de
MSE decorre do aumento de bias²; 74,23% decorre do aumento de variância centrada
do erro. Nenhuma correção de mean/median ou offset foi aplicada ou testada.

Há evidência secundária de mudança espacial/distribucional. G01_DEV é mais
próximo de TRAIN que G01_CONFIRM nas quatro distâncias KS avaliadas, com
diferenças pequenas em R/NDVI e maior contraste no gradiente. O KS de gradiente
TRAIN–DEV é 0,066 e TRAIN–CONFIRM 0,249. Em G02, CONFIRM é mais próximo de TRAIN
em R, NDVI e gradiente; DEV é mais próximo somente em B10. As distribuições de
R de G02_TRAIN/CONFIRM são particularmente próximas (KS 0,034). Essas associações
ajudam a explicar a assimetria entre grupos, sem provar um mecanismo causal.

Os perfis completos mostram tendências extensas em G01_CONFIRM: mean P por
coluna varia de -11,893 a +0,420 m, com Spearman posição/P de +0,980. A piora de
MAE é +1,932 m nas bordas de 42 px e +0,941 m no interior. Nos cores com contexto
teórico completo, a piora ainda é +1,421 m: a falha não se limita às bordas.
As vistas TRAIN registradas têm diferença de fase média de aproximadamente
2e-7 m. Os dados sustentam associação de contexto/posição, mas não isolam
padding, localização geográfica e distribuição dos inputs sem outro experimento.

| Hipótese | Estado | Leitura |
| --- | --- | --- |
| H1_DOMAIN_SHIFT | PARTIALLY_SUPPORTED | Assimetria espacial e de distribuições acompanha a falha; associação observacional |
| H2_OUTPUT_AMPLITUDE_MISCALE | SUPPORTED | Dois alphas interiores fixos removem a maior parte da piora G01 e preservam benefício G02 |
| H3_OUTPUT_SIGN_FAILURE | NOT_SUPPORTED | Correlações positivas e maioria dos sinais corretos; sem evidência de inversão global |
| H4_GROUP_SPECIFIC_BIAS | PARTIALLY_SUPPORTED | Bias G01 piora, mas explica apenas 25,77% do aumento de MSE |
| H5_SPLIT_GEOMETRY_SENSITIVITY | PARTIALLY_SUPPORTED | Tendências e bordas associadas ao dano; interior também regride |
| H6_INPUT_OR_TARGET_DISTRIBUTION_SHIFT | PARTIALLY_SUPPORTED | DEV G01 é mais próximo de TRAIN em 4/4 variáveis, com força desigual |

No oráculo fixo, alpha 0,25 reduz G01_CONFIRM a MAE/RMSE de 1,833/2,388 m;
alpha 0,50 reduz para 2,242/2,966 m, ainda acima de B0 nesse segundo caso,
mas recuperando a maior parte da degradação de alpha 1. Ambos preservam ganho
G02. Todos os cinco alphas, inclusive os resultados DEV, são reportados abaixo.
Isso suporta excesso de amplitude localizado; não demonstra um bug universal
de unidades, sinal ou TARGET_SCALE, nem identifica um alpha de implantação.

**Única família recomendada: A — output shrinkage/regularization.** Nenhum alpha
foi escolhido, nenhum parâmetro foi redesenhado e nenhuma intervenção foi
implementada. O próximo estágio registrado é `S02_I16A_M3_INTERVENTION_DESIGN_ONLY`.
Esta recomendação não transforma a confirmação consumida em dado de validação
novo nem altera a rejeição científica do checkpoint.

Os 14 testes passaram, assim como Ruff, formato e verify offline. Checkpoint,
normalização, memberships, dados e produção foram preservados. Zero treino,
zero C0/C1/C3 em CONFIRM, zero PEC e zero nova avaliação I15. Sem commit/push.
SHA-256 do resultado:
`2f4d690863a9932863afd0e8bf0fa6b38200d9bddf38762a85385ac029d0db76`.

## Tabelas completas dos artefatos

Valores transcritos dos JSONs selados; nenhuma inferência ou métrica científica foi recalculada nesta renderização. Estatísticas de R/P e erros em metros; gradiente em m/m. Valores exatos permanecem nos artefatos.

### R e P nos seis domínios

| Domínio | Variável | N | mean | median | std | p05 | p50 | p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G01_TRAIN | R | 77824 | -2.128168 | -2.084123 | 3.817461 | -8.781492 | -2.084123 | 3.759186 |
| G01_TRAIN | P | 77824 | -0.603271 | -0.468812 | 0.587529 | -1.721656 | -0.468812 | 0.013619 |
| G01_DEV | R | 81920 | -0.156280 | -0.740767 | 3.940940 | -5.371291 | -0.740767 | 7.497860 |
| G01_DEV | P | 81920 | -0.825601 | -0.558173 | 0.944101 | -2.633526 | -0.558173 | 0.040093 |
| G01_CONFIRM | R | 81920 | -1.057030 | -1.234479 | 2.267102 | -4.389862 | -1.234479 | 2.815460 |
| G01_CONFIRM | P | 81920 | -3.543680 | -1.728477 | 4.075593 | -12.266334 | -1.728477 | -0.005187 |
| G02_TRAIN | R | 77824 | -2.307896 | -1.980666 | 5.376492 | -11.845097 | -1.980666 | 6.033506 |
| G02_TRAIN | P | 77824 | -0.300401 | 0.092748 | 1.522372 | -3.455169 | 0.092748 | 0.508064 |
| G02_DEV | R | 81920 | -0.055524 | 0.703128 | 5.319892 | -10.532776 | 0.703128 | 7.209886 |
| G02_DEV | P | 81920 | 0.141757 | 0.154221 | 0.335912 | -0.419604 | 0.154221 | 0.657018 |
| G02_CONFIRM | R | 81920 | -2.190933 | -2.370816 | 5.466065 | -10.970216 | -2.370816 | 7.133941 |
| G02_CONFIRM | P | 81920 | -2.431564 | -0.281761 | 3.812341 | -11.020058 | -0.281761 | 0.502895 |

### Erros e efetividade

| Domínio | B0 MAE | C2 MAE | B0 RMSE | C2 RMSE | B0 bias | C2 bias |
| --- | --- | --- | --- | --- | --- | --- |
| G01_TRAIN | 3.235732 | 2.869439 | 4.370596 | 4.077984 | 2.128168 | 1.524897 |
| G01_DEV | 2.916436 | 2.797194 | 3.944038 | 3.875640 | 0.156280 | -0.669322 |
| G01_CONFIRM | 1.954672 | 3.591080 | 2.501413 | 5.090843 | 1.057030 | -2.486649 |
| G02_TRAIN | 4.571266 | 4.232634 | 5.850902 | 5.431757 | 2.307896 | 2.007494 |
| G02_DEV | 3.880028 | 3.851873 | 5.320182 | 5.271817 | 0.055524 | 0.197281 |
| G02_CONFIRM | 4.798868 | 4.578424 | 5.888807 | 5.684261 | 2.190933 | -0.240630 |

| Domínio | Pearson | Spearman | Sinal correto (%) | Pixels melhores (%) | mean(absE0-absE1) |
| --- | --- | --- | --- | --- | --- |
| G01_TRAIN | 0.136780 | 0.205924 | 77.700729 | 72.884971 | 0.366293 |
| G01_DEV | 0.248579 | 0.213838 | 62.313636 | 54.697266 | 0.119242 |
| G01_CONFIRM | 0.109145 | 0.198166 | 75.725434 | 42.957764 | -1.636407 |
| G02_TRAIN | 0.351272 | 0.456678 | 58.873455 | 56.851357 | 0.338632 |
| G02_DEV | 0.184931 | 0.161416 | 55.451424 | 53.476562 | 0.028155 |
| G02_CONFIRM | 0.291741 | 0.418508 | 71.016115 | 60.273438 | 0.220445 |

### Bins de magnitude: todos os domínios

**G01_TRAIN**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 7306 | 0.248399 | 0.475264 | 0.226865 | -0.024687 | -0.436952 |
| [0.5,1) | 7191 | 0.747248 | 0.714814 | -0.032434 | -0.184526 | -0.492635 |
| [1,2) | 15251 | 1.513197 | 1.229296 | -0.283900 | -0.760197 | -0.564139 |
| [2,3) | 16672 | 2.495727 | 1.910121 | -0.585606 | -1.678177 | -0.732071 |
| [3,5) | 17898 | 3.807346 | 3.229257 | -0.578089 | -2.510513 | -0.702960 |
| [5,10] | 10504 | 6.805648 | 6.454046 | -0.351602 | -4.061507 | -0.468874 |
| >10 | 3002 | 13.428514 | 12.829666 | -0.598848 | -12.307684 | -0.632461 |

**G01_DEV**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 10353 | 0.251005 | 0.875171 | 0.624166 | -0.006319 | -0.844038 |
| [0.5,1) | 9874 | 0.747140 | 0.960845 | 0.213705 | -0.128928 | -0.852237 |
| [1,2) | 17832 | 1.486923 | 1.327529 | -0.159394 | -0.545420 | -0.894290 |
| [2,3) | 13797 | 2.468442 | 2.079000 | -0.389442 | -1.097107 | -0.863811 |
| [3,5) | 16364 | 3.870884 | 3.451446 | -0.419437 | -1.205165 | -0.810821 |
| [5,10] | 11593 | 6.821684 | 6.583542 | -0.238142 | 1.679912 | -0.676455 |
| >10 | 2107 | 12.311185 | 12.073638 | -0.237547 | 6.475948 | -0.714071 |

**G01_CONFIRM**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 12720 | 0.244695 | 5.287568 | 5.042873 | -0.024013 | -5.282124 |
| [0.5,1) | 11395 | 0.747578 | 3.571933 | 2.824355 | -0.239602 | -3.664077 |
| [1,2) | 24627 | 1.512691 | 3.052854 | 1.540164 | -0.833904 | -3.311572 |
| [2,3) | 17673 | 2.442754 | 2.857461 | 0.414707 | -1.441632 | -3.020730 |
| [3,5) | 12147 | 3.727382 | 3.395717 | -0.331665 | -1.976040 | -3.135723 |
| [5,10] | 3165 | 6.460361 | 5.377081 | -1.083280 | -3.877917 | -2.598088 |
| >10 | 193 | 12.166962 | 11.774155 | -0.392807 | -6.555055 | -0.546305 |

**G02_TRAIN**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 5834 | 0.251373 | 0.403378 | 0.152004 | 0.001132 | 0.090852 |
| [0.5,1) | 5635 | 0.746505 | 0.779760 | 0.033255 | -0.040990 | 0.100662 |
| [1,2) | 10981 | 1.500205 | 1.509344 | 0.009139 | -0.132941 | 0.051670 |
| [2,3) | 10306 | 2.480425 | 2.448805 | -0.031620 | -0.369895 | 0.022838 |
| [3,5) | 16543 | 3.951617 | 3.831449 | -0.120168 | -0.916373 | -0.096214 |
| [5,10] | 20902 | 7.041770 | 6.412176 | -0.629595 | -3.614041 | -0.570152 |
| >10 | 7623 | 12.525971 | 10.944621 | -1.581350 | -10.942292 | -1.543941 |

**G02_DEV**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 7655 | 0.250374 | 0.388006 | 0.137633 | 0.038495 | 0.120932 |
| [0.5,1) | 7937 | 0.747076 | 0.778220 | 0.031144 | 0.175483 | 0.114802 |
| [1,2) | 14481 | 1.480812 | 1.477471 | -0.003341 | 0.343980 | 0.137846 |
| [2,3) | 11674 | 2.486811 | 2.477579 | -0.009232 | 0.500940 | 0.143643 |
| [3,5) | 17912 | 3.924125 | 3.875300 | -0.048825 | 0.827034 | 0.164479 |
| [5,10] | 17184 | 6.758333 | 6.644089 | -0.114244 | 1.526057 | 0.193723 |
| >10 | 5077 | 14.399634 | 14.278828 | -0.120806 | -11.444306 | -0.033948 |

**G02_CONFIRM**

| abs(R) m | N | B0 MAE | C2 MAE | delta MAE | mean R | mean P |
| --- | --- | --- | --- | --- | --- | --- |
| [0,0.5) | 5098 | 0.248490 | 2.091112 | 1.842622 | -0.003526 | -1.796478 |
| [0.5,1) | 5060 | 0.746102 | 2.309138 | 1.563036 | -0.029667 | -1.788021 |
| [1,2) | 10259 | 1.497276 | 2.771305 | 1.274029 | -0.143593 | -1.869201 |
| [2,3) | 9598 | 2.494310 | 3.320178 | 0.825868 | -0.525567 | -2.013788 |
| [3,5) | 17567 | 3.973307 | 4.105697 | 0.132390 | -1.195462 | -2.352447 |
| [5,10] | 26916 | 7.092997 | 5.703347 | -1.389650 | -3.362819 | -2.910031 |
| >10 | 7422 | 11.865546 | 8.998357 | -2.867189 | -8.256716 | -3.076203 |

### Distribuições e representatividade

| Grupo | Variável | TRAIN mean / std | DEV mean / std | CONFIRM mean / std | KS TRAIN-DEV | KS TRAIN-CONFIRM | KS DEV-CONFIRM | DEV mais próximo? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G01 | B10 | 783.087495 / 26.557578 | 757.730016 / 16.873037 | 750.498131 / 25.717772 | 0.384484 | 0.483602 | 0.379346 | sim |
| G01 | NDVI | 0.255888 / 0.205855 | 0.218195 / 0.185605 | 0.304839 / 0.231102 | 0.083889 | 0.100399 | 0.182800 | sim |
| G01 | R_target | -2.128168 / 3.817461 | -0.156280 / 3.940940 | -1.057030 / 2.267102 | 0.205422 | 0.209288 | 0.136304 | sim |
| G01 | gradient | 0.094547 / 0.102811 | 0.106692 / 0.110406 | 0.050990 / 0.057382 | 0.065521 | 0.249240 | 0.286050 | sim |
| G02 | B10 | 776.461783 / 16.438966 | 782.806579 / 15.239371 | 760.837927 / 18.097198 | 0.141266 | 0.359351 | 0.469250 | sim |
| G02 | NDVI | 0.825608 / 0.036345 | 0.817226 / 0.068509 | 0.821078 / 0.045953 | 0.171600 | 0.025475 | 0.190088 | não |
| G02 | R_target | -2.307896 / 5.376492 | -0.055524 / 5.319892 | -2.190933 / 5.466065 | 0.231330 | 0.034396 | 0.251978 | não |
| G02 | gradient | 0.343161 / 0.194652 | 0.245877 / 0.136920 | 0.418877 / 0.188220 | 0.213631 | 0.194410 | 0.405446 | não |

### Perfis espaciais completos e resumos

Todos os valores por linha/coluna estão em m3_diag_summary.json, campo spatial/profiles, com origin_rc e shape. A tabela resume cada perfil integral; não seleciona janelas.

| Domínio | Eixo | B0 MAE min / max | C2 MAE min / max | mean P min / max | Spearman posição / P |
| --- | --- | --- | --- | --- | --- |
| G01_CONFIRM | rows | 1.396933 / 2.533179 | 2.337517 / 4.926662 | -4.437267 / -0.921814 | -0.583118 |
| G01_CONFIRM | columns | 0.611950 / 3.966127 | 0.928755 / 11.962384 | -11.893167 / 0.419876 | 0.980329 |
| G01_DEV | rows | 2.049869 / 4.609284 | 2.008555 / 4.238028 | -1.883463 / -0.190810 | 0.909512 |
| G01_DEV | columns | 1.065406 / 8.110827 | 0.937047 / 8.441191 | -2.292377 / -0.204619 | -0.601212 |
| G02_CONFIRM | rows | 2.734793 / 7.643598 | 2.249188 / 8.153083 | -10.599176 / 0.077884 | 0.669463 |
| G02_CONFIRM | columns | 3.762892 / 5.871227 | 3.648316 / 5.389530 | -4.198818 / -1.244002 | -0.737251 |
| G02_DEV | rows | 1.627570 / 9.528268 | 1.683224 / 9.307451 | -0.625403 / 0.399200 | -0.398549 |
| G02_DEV | columns | 2.613508 / 5.542763 | 2.559583 / 5.498503 | 0.042787 / 0.254755 | 0.350823 |

### Oráculo fixo de shrinkage: nenhuma escolha de alpha

**DEV**

| alpha | G01 MAE | G01 RMSE | G02 MAE | G02 RMSE |
| --- | --- | --- | --- | --- |
| 0.00 | 2.916436 | 3.944038 | 3.880028 | 5.320182 |
| 0.25 | 2.840256 | 3.889318 | 3.870604 | 5.305784 |
| 0.50 | 2.793260 | 3.859375 | 3.862807 | 5.292916 |
| 0.75 | 2.779489 | 3.854785 | 3.856559 | 5.281591 |
| 1.00 | 2.797194 | 3.875640 | 3.851873 | 5.271817 |

**CONFIRM**

| alpha | G01 MAE | G01 RMSE | G02 MAE | G02 RMSE |
| --- | --- | --- | --- | --- |
| 0.00 | 1.954672 | 2.501413 | 4.798868 | 5.888807 |
| 0.25 | 1.833255 | 2.388084 | 4.432188 | 5.500231 |
| 0.50 | 2.241995 | 2.965610 | 4.255971 | 5.327554 |
| 0.75 | 2.873416 | 3.941161 | 4.323520 | 5.391560 |
| 1.00 | 3.591080 | 5.090843 | 4.578424 | 5.684261 |

