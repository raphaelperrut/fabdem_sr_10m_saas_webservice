# M3: treino real com dois grupos e seleção DEV

Baseline: branch `feature/hydrology-sr-v1.1`, HEAD
`4154e409c5ea765fc6d3edcb654f13bee226b325`. Sem commit, push ou mudança de produção.
G03 deixou de ser requisito. Somente os grupos G01/G02 GeoSampa já materializados
participam. Seus oito arquivos científicos originais permanecem imutáveis.

## Emenda aprovada antes de treino e métricas

`GEOMETRY_AMENDMENT=TWO_GROUP_FULL_SPAN_STRIPS_V1`.
`ORIGINAL_DEV_GEOMETRY=640x640`.
`AMENDED_DEV_GEOMETRY_G01=640x128` e
`AMENDED_DEV_GEOMETRY_G02=128x640`.
`AMENDMENT_TIMING=PRETRAIN_PREMETRIC`.
`AMENDMENT_REASON=ORIGINAL_GEOMETRY_INFEASIBLE_WITH_TWO_640x640_GROUPS`.
`SCIENTIFIC_RESULT_SEEN_BEFORE_AMENDMENT=false`.

G01: DEV linhas [0,128), confirmação [512,640), TRAIN [144,496).
G02: DEV colunas [0,128), confirmação [512,640), TRAIN [144,496).
O eixo ortogonal sempre abrange [0,640). Os polígonos são definidos exclusivamente
por metadados e coordenadas, antes de extrair patches.

O suporte de cada vista R0 é 160 px, core 128 px e halo simétrico 16 px.
A segunda vista desloca-se 64 px nos dois eixos: a união completa é 224 px.
A guard band adicional é `(224 - 64 - 128)/2 = 16 px = 160 m`.
Essa largura não substitui a contenção: **todo** meta-patch TRAIN de 224×224
deve estar dentro de TRAIN, incluindo o contexto da segunda vista. A fase não
pode consumir a guard band. A seleção pela malha R0 resulta em três meta-patches
TRAIN por grupo, seis no total. A proporção nominal de área TRAIN é 55%; o
suporte completo e a malha fixa reduzem ainda mais os cores supervisionados.
Essa limitação de amostragem é registrada antes de observar métricas.

A auditoria geométrica `m3_coverage_geometry_audit.json` quantifica, nos dois
grupos somados: 45,056 km² de polígonos TRAIN; 21,504 km² na união dos suportes
de entrada efetivamente extraídos; 15,5648 km² na união dos cores supervisionados
das duas vistas; e 9,8304 km² de cores canônicos únicos para normalização.
DEV e confirmação têm, cada um, 16,384 km² de geometria reservada. Esses números
são áreas de footprints, sem leitura científica da confirmação ou seleção por Z.

Cada faixa de avaliação contém cinco cores de 128×128: dez DEV e dez confirmação.
Na inferência, qualquer contexto fora da própria faixa é zero no espaço
normalizado, com máscara DEM zero; não se decodificam pixels de outro split.
As fases canônica e deslocada usam a mesma política. G01 conserva 128 transectos
X completos de 640 px, G02 conserva 128 transectos Y completos de 640 px.

## Contratos reutilizados

O executável autentica o digest do design R0 e os quatro contratos originais,
além dos selos R14/R15 e dos arquivos científicos utilizados. Reutiliza diretamente
SMP U-Net ResNet34 com 24.448.913 parâmetros e a implementação executável A1
do teste original R0 (`A1Synthetic`), sem copiar sua arquitetura: largura 264,
20 blocos e 25.120.393 parâmetros. Essa referência é importada somente quando um
modelo A1 é necessário; seu código faz parte dos recibos autenticados.

M3_C0/C1/C2/C3 correspondem, nessa ordem, às quatro combinações A0/L0, A0/L1,
A1/L0, A1/L1. L0 chama a implementação M2 existente; L1 chama as equações
diferenciáveis do R0. Coeficientes, limiares físicos e escalas não são redesenhados.
Os três arquivos de normalização lógicos INPUT_MEAN, INPUT_STD e TARGET_SCALE
ficam no JSON de normalização autenticado, com pesos e escalas auxiliares.
Somente cores canônicos únicos TRAIN contribuem para qualquer ajuste.

Adam, LR constante 1e-4, semente 42, batch de duas vistas, sem augmentação,
float32, operações determinísticas, máximo 50 épocas e paciência 7 permanecem
conforme R0. O shuffle usa PCG64(42+época). A inicialização é idêntica entre losses
da mesma arquitetura. O ambiente CPU/CUDA e o número de threads são congelados.
Antes de dados reais, executar controles sintéticos e backward/Adam das duas
losses em ambas as arquiteturas. Nenhum proxy ou checkpoint histórico entra no treino.

## Seleção aprovada

Checkpoint: menor MAE macro DEV, mantendo a primeira época no empate. Todos os
candidatos recebem a mesma membership. B0 e SR usam exatamente os mesmos pixels
DEV: `R_target=T10-B10`, `SR=B10+P`, com P convertido de saída normalizada para metros.
Não há nova construção de B10/T10, ajuste vertical, /100 ou arredondamento.

Elegibilidade: saída finita e estável, inferência repetida idêntica e MAE macro
DEV estritamente menor que B0. Ranking: MAE, RMSE, ID lexicográfico. Cada faixa
tem o mesmo peso. RMSE, bias e mediana do erro absoluto também são reportados.
Essa regra explícita substitui a elegibilidade/ranking R0 para este experimento.

Estrutura, hidrologia, identidade LOW, fase e costuras são diagnósticos nas faixas,
marcados `GEOMETRY_AMENDED`, sem reutilizar limiares dependentes do quadrado.
O PSD usa os operadores históricos sobre transectos longos de 640 px, incluindo
amplitudes dos modos 16/32/128/160. O eixo curto não substitui transectos de 640.
Nenhum desses diagnósticos influencia checkpoint, tuning ou seleção nesta emenda.

A auditoria adicional `m3_spatial_support_audit.json` transforma, apenas por
coordenadas, os centros T10 de todas as regiões de split para as grades nativas
FABDEM e das quatro bandas Sentinel. A união conservadora inclui os quatro
vizinhos bilineares, mesmo quando um peso seria zero. Dez auditorias de grade e
30 comparações entre splits encontraram zero células contribuintes compartilhadas.
Não houve leitura de pixels nessa auditoria. Envelopes retangulares de grades
rotacionadas podem se sobrepor sem compartilhar os stencils efetivamente usados;
por isso a checagem usa os índices das células contribuintes, com seus hashes.

## Confirmação e verificação

M3_CONFIRM tem apenas polígonos, IDs e hashes de geometria. O loader rejeita
explicitamente esse split. Não há normalização, estatísticas, métricas ou ranking
de confirmação. PEC e I15 não são acessados. G03/Bogotá/Medellín/Uruguai não são usados.

`THIRD_SOURCE_FAMILY_AVAILABLE=false`.
Limitação: training/dev/confirm share GeoSampa source family.
Mitigação: strict contiguous spatial splits + guard bands + blind M3_CONFIRM +
later PEC/I15 independent checks. O experimento não estabelece generalização
entre famílias de fontes nem aprovação de produção.

Saídas ficam em `D:/teste_fathom_SR/S02-I16A-M3-TWO-GROUP-TRAINING/`.
`m3_patch_scientific_receipts.json` complementa a membership congelada com
hashes dos suportes físicos e cores, frações válidas por patch/canal e os IDs
compartilhados pelos quatro candidatos. Somente TRAIN/DEV são decodificados;
os dez registros de confirmação permanecem exclusivamente geométricos.
Contratos e metadados são append-only; o checkpoint de um candidato pode ser
substituído enquanto seu treino estiver ativo, antes do selo final. O manifesto
final autentica checkpoints, contratos, histórico de épocas e entradas imutáveis.

Executar `.venv/Scripts/python.exe scripts/train_sr_m3_two_group_real.py` para
o experimento. Executar o mesmo comando com `--verify` para autenticação offline,
somente leitura, sem importar modelos/rasterio ou recalcular métricas.
Após a seleção, parar. A avaliação one-shot depende de um estágio posterior.

Validação antes do treino: 29 testes passaram (17 desta etapa e 12 controles R0).
Dois testes R0 de autenticação pelo HEAD histórico foram excluídos, pois exigem
o commit antigo; esta etapa autentica diretamente os bytes dos contratos selados
e seu próprio HEAD. Ruff, formato e `git diff --check` passaram.

## Resultado executado

`M3_TWO_GROUP_TRAINING_STATUS=PASS_M3_DEV_CANDIDATE_SELECTED`.
Execução real em PyTorch `2.13.0+cpu`, quatro threads, sem CUDA. Os quatro
candidatos foram treinados e encerrados exclusivamente pelo early stopping R0.

| Produto | Épocas executadas | Melhor época / passo | DEV MAE (m) | DEV RMSE (m) | DEV bias (m) | DEV mediana AE (m) |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| B0 | — | — | 3,3982 | 4,6321 | 0,1059 | 2,5571 |
| M3_C0 | 9 | 2 / 12 | 5,0654 | 6,4782 | -2,6579 | 4,1620 |
| M3_C1 | 9 | 2 / 12 | 5,6176 | 7,1663 | -3,4969 | 4,6530 |
| **M3_C2** | **32** | **25 / 150** | **3,3245** | **4,5737** | **-0,2360** | **2,4483** |
| M3_C3 | 14 | 7 / 42 | 3,3583 | 4,6022 | 0,1547 | 2,4971 |

As métricas da tabela são médias com peso igual entre as duas faixas DEV,
incluindo a média das medianas absolutas por faixa. Os valores não arredondados
dos JSONs determinaram a seleção. C2 e C3 melhoraram o MAE de B0; C2 teve o
menor MAE. C0/C1 não foram elegíveis. O bias absoluto de C2 aumentou em relação
a B0; a seleção segue o critério de engenharia aprovado, sem alegar aprovação
dos gates científicos integrais do R0 ou generalização entre famílias de fontes.

Total: 384 passos reais de otimizador (54/54/192/84), além dos quatro passos
sintéticos isolados do ensaio pré-treino. O campo `steps` de cada registro de
candidato é o total executado; o passo do checkpoint selecionado está na entrada
da respectiva época em `epochs` e nos metadados do checkpoint. Todas as inferências
canônicas repetidas foram idênticas e o replay das métricas do checkpoint coincidiu
exatamente com o registro de seleção por época.

Checkpoint congelado:
`D:/teste_fathom_SR/S02-I16A-M3-TWO-GROUP-TRAINING/checkpoints/M3_C2.pt`.
SHA-256: `ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67`.

Resultado: `71230d2a1bad9d59aca84be867856163973fa759e02f272a6a878f65eaf82cb2`.
O `--verify` offline passou, autenticando 86 artefatos e as entradas preservadas,
sem treino, modelo, downloads ou recomputação de métricas científicas.

M3_CONFIRM permanece fechado: dez cores reservados, zero leituras científicas
para seleção, zero métricas e nenhum desempate por confirmação. PEC/I15 não foram
abertos. G01/G02 e seus hashes foram preservados. Produção inalterada; sem commit
ou push. Próximo estágio: `S02_I16A_M3_ONE_SHOT_CONFIRM`. Não executado nesta etapa.
