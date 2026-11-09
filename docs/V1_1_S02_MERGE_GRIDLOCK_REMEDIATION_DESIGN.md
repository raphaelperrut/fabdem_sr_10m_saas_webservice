# S02-I16A-R2-R0 — Redesenho de merge e fase da grade

## Decisão e cadeia de custódia

**PASS_DESIGN_ONLY**. Baseline HEAD e referência local de origin `52a63cc2ad51266a1054a08b4cbaa64b110a1282`.
R1 `run02` autenticado em `f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa`. Contrato R0 autenticado em `147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb`.
M2 autenticado em `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`, epoch 49 e global step 3724, pelos recibos selados
e pelo hash dos bytes do checkpoint. I16A FAIL, DIAG PASS, R0 PASS_DESIGN_ONLY.
R1 PASS com `NO_ACCEPTABLE_CANDIDATE`. H2 dependência de contexto SUPPORTED,
resposta à geometria R1 NOT_SUPPORTED, H3 geomorfologia intrínseca SUPPORTED.

Contrato SHA-256 `4cdf3b9f16001f68df4af43b4caa6a9c8f7e1b4dba85b6b5312d0b6129542491`.

- [Contrato congelado](../outputs/diagnostics/S02-I16A-R2-R0-merge-gridlock-remediation-design/run01/merge_gridlock_remediation_contract.json)
- [Decisão](../outputs/diagnostics/S02-I16A-R2-R0-merge-gridlock-remediation-design/run01/decision.json)
- [Decomposição, métricas e fases em precisão de origem](../outputs/diagnostics/S02-I16A-R2-R0-merge-gridlock-remediation-design/run01/gate_f_decomposition.json)
- [Auditoria numérica e espectros sintéticos](../outputs/diagnostics/S02-I16A-R2-R0-merge-gridlock-remediation-design/run01/synthetic_merge_audit.json)

## Gate F histórico

A borda agrega comparações congeladas de primeira diferença, contraste com o interior,
derivada e denominadores, em grupos e limites individuais. A periodicidade preserva os
bins PSD congelados de 16, 32, 128 e 160 px e as direções x/y. O Gate F histórico falha
se algum endpoint falha. Para cada candidato houve 0 PASS de borda, 1 PASS periódico
(`ocean_core`) e 1 ROI sem transecto periódico completo (`multichunk_control`).
O `NOT_ASSESSABLE` da última ROI classifica a atribuição de falha incompleta, mantendo
o FAIL de borda e o FAIL do Gate F. Uma falha de borda pode vir da faixa de controle
interior, mesmo quando o escore de contraste de uma linha é zero.

| Candidato | Borda FAIL | Periodicidade FAIL | Ambos FAIL | Gate F FAIL | p95 bruto médio (m) | Costura nativa (m/px) | Costura C0 fixa (m/px) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 9 | 7 | 7 | 9 | 3.38314 | 2.64836 | 2.64836 |
| A1_CORE96 | 9 | 7 | 7 | 9 | 2.85518 | 0.30260 | 2.75305 |
| A2_CORE64 | 9 | 7 | 7 | 9 | 2.63356 | 2.83523 | 2.83523 |
| B1_SUPPORT192 | 9 | 7 | 7 | 9 | 2.60119 | 2.83342 | 2.83342 |
| B2_SUPPORT256 | 9 | 7 | 7 | 9 | 1.73433 | 2.88593 | 2.88593 |

| Candidato | ROI | Borda | Periodicidade | Classe | Modos FAIL |
| --- | --- | --- | --- | --- | --- |
| C0_CURRENT | ocean_core | FAIL | PASS | BOUNDARY_ONLY | — |
| C0_CURRENT | flat_land | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/128, x/160, y/128, y/160 |
| C0_CURRENT | moderate_slope | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | steep_rough | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | valley_like | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | historical_positive_extreme | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | historical_south_edge_interior | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | historical_south_edge_boundary | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| C0_CURRENT | multichunk_control | FAIL | NOT_ASSESSABLE | NOT_ASSESSABLE | — |
| A1_CORE96 | ocean_core | FAIL | PASS | BOUNDARY_ONLY | — |
| A1_CORE96 | flat_land | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/128, x/160, y/128, y/160 |
| A1_CORE96 | moderate_slope | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | steep_rough | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | valley_like | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | historical_positive_extreme | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | historical_south_edge_interior | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | historical_south_edge_boundary | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A1_CORE96 | multichunk_control | FAIL | NOT_ASSESSABLE | NOT_ASSESSABLE | — |
| A2_CORE64 | ocean_core | FAIL | PASS | BOUNDARY_ONLY | — |
| A2_CORE64 | flat_land | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/128, x/160, y/128, y/160 |
| A2_CORE64 | moderate_slope | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | steep_rough | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | valley_like | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | historical_positive_extreme | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | historical_south_edge_interior | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | historical_south_edge_boundary | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| A2_CORE64 | multichunk_control | FAIL | NOT_ASSESSABLE | NOT_ASSESSABLE | — |
| B1_SUPPORT192 | ocean_core | FAIL | PASS | BOUNDARY_ONLY | — |
| B1_SUPPORT192 | flat_land | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/128, x/160, y/128, y/160 |
| B1_SUPPORT192 | moderate_slope | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | steep_rough | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | valley_like | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | historical_positive_extreme | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | historical_south_edge_interior | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | historical_south_edge_boundary | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B1_SUPPORT192 | multichunk_control | FAIL | NOT_ASSESSABLE | NOT_ASSESSABLE | — |
| B2_SUPPORT256 | ocean_core | FAIL | PASS | BOUNDARY_ONLY | — |
| B2_SUPPORT256 | flat_land | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/128, x/160, y/128, y/160 |
| B2_SUPPORT256 | moderate_slope | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | steep_rough | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | valley_like | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | historical_positive_extreme | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | historical_south_edge_interior | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | historical_south_edge_boundary | FAIL | FAIL | BOUNDARY_AND_PERIODICITY | x/16, x/32, x/128, x/160, y/16, y/32, y/128, y/160 |
| B2_SUPPORT256 | multichunk_control | FAIL | NOT_ASSESSABLE | NOT_ASSESSABLE | — |

| Candidato | Pits | Perdas | Pits interiores | Perdas interiores | Guardrail |
| --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 757 | 757 | 148 | 148 | PASS |
| A1_CORE96 | 741 | 741 | 147 | 147 | PASS |
| A2_CORE64 | 724 | 724 | 137 | 137 | PASS |
| B1_SUPPORT192 | 756 | 756 | 143 | 143 | PASS |
| B2_SUPPORT256 | 771 | 771 | 136 | 136 | FAIL |

## Atribuição entre overlap bruto e saída fundida

O p95 bruto compara valores absolutos de dois tiles no mesmo pixel e reúne todos
os pares válidos, inclusive diagonais. A costura fixa compara diferenças entre
pixels adjacentes no produto final e desconta a média de diferenças a mais de 32 px.
A troca de geometria altera os conjuntos de pares, distâncias aos halos e o contexto
das predições. Uma redução de p95 pode ocorrer longe das linhas C0 enquanto o gradiente
fundido, a geometria do residual compartilhado ou o contraste com o interior piora
nessas linhas. A1 ilustra a dependência das coordenadas com escore nativo 0,30260 e
escore nas linhas C0 de 2,75305 m/px.

Se `M=Σ αᵢPᵢ`, com pesos efetivos normalizados, a primeira diferença discreta
é `ΔM=Σ αᵢ(x+1)ΔPᵢ + Σ Δαᵢ Pᵢ(x)`, em que contribuições ausentes têm peso zero
e só se requer uma extensão algébrica nos extremos do suporte. O primeiro termo
preserva gradientes compartilhados entre tiles. O segundo responde à distribuição
espacial do desacordo e aos pesos. O p95 agregado mede a magnitude entre pares,
sem limitar nenhum desses termos em uma linha fixa. O controle discordante
isolou o segundo mecanismo. A diferença entre mosaico bruto de cores e fundido
nos produtos R1 também depende da geometria e da ROI.

Um segundo controle reduziu o desacordo bruto de 4 para 1 m e acrescentou
um degrau compartilhado. O salto fundido na linha subiu de 0 para 1 m/px.
O controle demonstra a dissociação entre as métricas para as mesmas
coordenadas e pesos.

Os pares brutos reproduziram as contagens e os p95 selados nas 45 células. O JSON
separa a banda de 3 px das linhas C0 do restante do overlap, traz deltas pareados
em relação a C0 e correlações descritivas para cada modo com suporte. Pearson
entre p95 bruto e costura C0 fixa, entre ROIs dentro de cada geometria, foi
C0_CURRENT 0.755, A1_CORE96 0.697, A2_CORE64 0.784, B1_SUPPORT192 0.820, B2_SUPPORT256 0.876. A variação entre terrenos e as mudanças simultâneas de
geometria impedem atribuição causal por essas correlações.

## Auditoria COSINE_FEATHER

| Propriedade | Implementação atual | Semântica esperada | Confere? | Evidência |
| --- | --- | --- | --- | --- |
| Footprint | Core stride 128, halo de até 16 de cada lado; suporte nominal 160 | Predição recortada ao suporte | Sim | TilePlanner e TileWindow |
| Janela | Core unitário, cosseno no halo; produto separável | Feather com normalização posterior | Sim | _axis_merge_weights |
| Sobreposição | Dois pesos no eixo, quatro produtos no cruzamento | Combinação convexa após a divisão | Sim | Controles de 1, 2 e 4 footprints |
| Acumulação | Numerador e denominador em float binário64, ordem do índice | Dividir pela soma dos pesos positivos aceitos | Sim | _finalize_merge |
| Borda externa/parcial | Recorta suporte e core no ROI; ausência de halo externo | Cobertura até a borda com comprimentos reais | Sim | Casos 259×273 e 129×131 |
| Rejeição | Descarta contribuição inválida ou acima de ±50 m | Renormaliza aceitos; abstenção vira residual zero | Sim | Controle guardado |
| Equivalência a cosseno POU | Duas amostras centrais com peso efetivo 0,5 | Cosseno complementar em toda a largura seria outro operador | Distintos | Máx. diferença 0.193441 |

Em cada eixo de halo com `h≥2`, o peso é `(1−cos(π k/(h−1)))/2`, com `k=0…h−1`
da borda do suporte ao core. Em um halo de um pixel o peso é zero. No overlap de
32 px um core tem peso bruto 1 em cada metade, ao lado do halo do vizinho. A soma
bruta ideal é 1 a 2 em um eixo e chega a 4 no cruzamento. A divisão produz uma
partição de unidade efetiva em todo pixel com peso aceito positivo. A janela
normalizada repete 0,5 em ambos os lados imediatos da linha do core e difere
do cosseno complementar em 32 amostras. O audit não demonstrou defeito na
matemática pretendida do operador.

| 384×384 | Mínimo | Máximo | Média | Máx. \|soma − 1\| |
| --- | --- | --- | --- | --- |
| pre | 1 | 4 | 1.173611111111111 | 3 |
| post | 0.9999999999999998 | 1 | 1 | 2.22e-16 |

Os erros máximos em valor absoluto foram 8.88e-16 m para
K em {0, 1, −3,25}, 1.78e-15 m para o plano e
3.33e-16 m para as oito combinações de modo e eixo, todos
abaixo da tolerância determinística de 1e-12. Os erros do plano ficaram restritos
ao arredondamento na sobreposição. Todos os modos compartilhados foram preservados.

Com resíduos `1+2` e `1−2`, o erro absoluto nas duas amostras da linha foi
[0.0, 0.0] m, contra erro absoluto médio
2 m fora da transição. O maior salto
entre pixels na faixa de overlap foi 0.23220
m/px. O espectro da transição consta no JSON.

## Fase espacial

Para cada modo com suporte estimamos fase assinada no residual bruto de cores
e no fundido por regressão com tendência linear e seno/cosseno na frequência
exata. O JSON expressa a fase do fundido em relação à origem de entrada de cada
tile, limites de core, limites do suporte e limites C0. O ajuste de fase é
descritivo e não altera a PSD congelada. Em eixos de 258 px os endpoints 128 e
160 podem cair no mesmo bin congelado. O ajuste exato permite registrar ambos
separadamente, com o limite de apenas poucos ciclos observados.

Dos 360 modos direcionais, 315 ficaram ambíguos e
45 ficaram sem suporte. O deslocamento histórico
pareado de 64 px só existe para C0 em `flat_land` e `steep_rough`. Nas demais
células, a relação espacial com a grade é observável, mas o teste de deslocamento
com contexto fixo é indisponível. Mesmo nas duas ROIs pareadas, nenhum modo
satisfez as condições de identificação. Os detalhes por modo distinguem alias,
amplitude, coerência e fase observada.

O controle monolítico de `flat_land` reduziu o escore médio de
0.39667 para 0.21143
m/px, redução de 46.70%. Os ajustes monolíticos ainda
têm amplitude acima de 0,01 m e coerência ≥0,5 em x/16, x/32, x/160, y/16, y/32, y/160.
A contribuição de tiling à costura tem suporte. Os modos remanescentes podem
refletir a rede, as entradas ou a geografia; o controle não demonstra remediação
completa nem atribuição exclusiva à rede.

| Hipótese | Status | Evidência e limite |
| --- | --- | --- |
| H6_MERGE_OPERATOR_CAUSAL | PARTIALLY_SUPPORTED | Native-boundary metrics differ between raw core mosaic and feather. Controlled disagreement is redistributed by merge. Primary responsibility for Gate F remains unresolved. |
| H7_GRID_LOCKED_PERIODICITY | UNRESOLVED | The historical phase movement experiment cannot establish mode-level locking. Threshold/alias and support details are reported per mode. |
| H8_INTRINSIC_MODEL_PERIODICITY | PARTIALLY_SUPPORTED | Some coherent modes remain in the historical flat_land monolithic fit. This is one ROI and fixed geography/inputs also contribute structure. No intrinsic-only attribution. |

## Candidatos R2 congelados

| Candidato | Suporte/core/stride/margem | Merge | Fases (x,y) | Forwards novos? | Elegível em princípio? | Custo nominal | Pergunta causal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R2_C0_CURRENT | 160/128/128/16 | COSINE_FEATHER | (0, 0) | Não | Sim, sujeito aos gates | 1× | What does the frozen current merge do? |
| R2_M1_CENTER_VALID | 160/128/128/16 | CENTER_VALID | (0, 0) | Não | Sim, sujeito aos gates | 1× | Does removing feather reduce failures with the same predictions? |
| R2_M2_LINEAR_POU | 160/128/128/16 | LINEAR_POU | (0, 0) | Não | Sim, sujeito aos gates | 1× | Does changing the feather window reduce boundary or periodic failures? |
| R2_M3_EXACT_COSINE_POU | 160/128/128/16 | EXACT_COSINE_POU | (0, 0) | Não | Sim, sujeito aos gates | 1× | Does a full-width complementary cosine improve the merge? |
| R2_P4_FOUR_PHASE_AVERAGE | 160/128/128/16 | COSINE_FEATHER per phase; uniform arithmetic mean | (0, 0), (64, 0), (0, 64), (64, 64) | Sim | Sim, sujeito aos gates | 4× | Do grid shifts suppress modes as predicted by phase cancellation? |
| R2_ORACLE_MONOLITHIC | ROI inteira | Nenhum merge interno | — | Sim, se viável | Não | Excluído | A periodicidade persiste sem tiles internos? |

Os pares POU são definidos nos centros das 32 amostras, com
`t=(2j+1)/64` e pesos `(1−r, r)`. Linear usa `r=t`, cosseno exato usa
`r=(1−cos(πt))/2`. O contrato armazena os arrays e hashes. CENTER_VALID
usa `16:144` em cada eixo completo, com recorte por offsets nas bordas.
O cosseno exato entrou como quinto candidato pela diferença de pesos efetivos.

P4 combina apenas P0, PX, PY e PXY com pesos iguais na interseção dos
pixels válidos. Para um modo axial que acompanha a grade, o ganho é
`|cos(π·64/p)|`, igual a 1 em 16/32, 0 em 128 e aproximadamente 0,309 em
160 px. Um modo independente da fase fica inalterado. Persistência em 16/32
não distingue as duas hipóteses com esse conjunto de fases. O custo nominal
de 4× pode impedir a adoção em produção, mesmo se P4 for elegível.

Elegibilidade exige Gate F completo 9/9, aprovação técnica e as quatro
contagens ≤757/757/148/148 na máscara interior C0. O desempate lexicográfico
usa falhas periódicas, máximo de costura macro, aumento médio macro de
costura, duas somas hidrológicas, custo e distância conceitual, nessa ordem.
Sem elegíveis, a decisão é `NO_ACCEPTABLE_CANDIDATE`.

Próxima etapa `S02_I16A_R2_R1_MERGE_GRIDLOCK_REMEDIATION_EVALUATION`, condicionada à autenticação
do hash congelado antes do primeiro forward novo. Nesta etapa os contadores
de forwards reais, otimizador, I15 e leituras PEC são zero. A referência
permanece cega e a produção permanece intacta.
