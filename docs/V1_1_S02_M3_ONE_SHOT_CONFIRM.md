# M3 — confirmação one-shot do checkpoint C2

Branch `feature/hydrology-sr-v1.1`; HEAD esperado
`e1ee8b8c25e51450a8da1f5cd738dba5fbdaeaba`.
Resultado anterior autenticado:
`71230d2a1bad9d59aca84be867856163973fa759e02f272a6a878f65eaf82cb2`.
Candidato exclusivo `M3_C2`, época 25, passo 150. Checkpoint:
`D:/teste_fathom_SR/S02-I16A-M3-TWO-GROUP-TRAINING/checkpoints/M3_C2.pt`,
SHA-256 `ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67`.

## Contrato pré-abertura

A regra numérica foi fornecida pelo usuário antes de qualquer leitura científica
de confirmação: regressão catastrófica por grupo significa
`C2_MAE > 1.05 * B0_MAE OR C2_RMSE > 1.05 * B0_RMSE`.
Igualdade em 105% não é catastrófica. Pioras menores ou iguais a 5% são reportadas.

O critério explícito mais recente do usuário substitui a possibilidade inicial
de MIXED por pequena piora do RMSE pooled:

| Condição | Decisão |
| --- | --- |
| MAE pooled melhora estritamente, RMSE pooled não piora e nenhum grupo é catastrófico | PASS_M3_REAL_CONFIRM |
| MAE/RMSE pooled satisfazem as condições acima, mas algum grupo é catastrófico | MIXED_M3_REAL_CONFIRM |
| MAE pooled não melhora ou RMSE pooled piora | REJECT_M3_REAL_CONFIRM |
| Falha de autenticação, execução ou saída não finita/estável | TECHNICAL_FAILURE |

Não há seleção de outro checkpoint ou candidato, tuning, treino, recalibração
ou alteração de máscaras após observar confirmação.

## Geometria e abertura

`TWO_GROUP_FULL_SPAN_STRIPS_V1` permanece congelada. G01 usa linhas [512,640)
e todas as 640 colunas. G02 usa colunas [512,640) e todas as 640 linhas. São cinco
cores por grupo, dez no total; guard bands continuam em 16 px. A membership e
os hashes dos contratos de split/normalização são os do treino.

Antes de abrir, autenticar todos os recibos do resultado anterior, inclusive os
oito arquivos científicos originais G01/G02, os rasters alinhados, código e
checkpoints. Apenas a guarda de HEAD do verificador histórico é substituída em
memória pela guarda autenticada deste sucessor; seus outros checks permanecem
intactos. Nenhum arquivo histórico é editado.

Persistir autenticação e regra com hashes antes do primeiro pixel. Instanciar
somente a arquitetura A1 congelada, carregar C2 estritamente, conferir época,
passo, loss, hashes e perfil de execução. Criar então um claim append-only de
abertura única. Diretório já existente impede nova execução científica, mesmo
após falha parcial. Não existe retomada automática da abertura.

O loader anterior continua recusando confirmação quando usado pelo treino.
Este estágio concede em memória uma autorização temporária e estrita para
`M3_CONFIRM`, após claim/autenticação, somente para as duas caixas congeladas,
uma leitura por grupo. A guarda original é restaurada após cada leitura. TRAIN,
DEV e seus arquivos permanecem imutáveis.

## Inferência e métricas

Reutilizar diretamente o modelo, normalizador, loader, compositor residual e
inferência de cores do treino. Entrada: B10, Red, Green, Blue, NIR, NDVI,
validade B10. `P = saída_normalizada * TARGET_SCALE`; `SR = B10 + P`.
Padding é zero normalizado, máscara DEM zero, fora da própria faixa. Nada muda
na construção de B10/T10, escala espectral ou vertical.

Executar apenas a fase canônica, uma vez por faixa: dez forwards de cores no
total. Não executar inferência repetida, fase de controle, outro candidato ou
avaliação de treino/DEV. Estabilidade significa checkpoint/perfil determinístico
autenticados, eval/no-grad, entradas/saídas finitas e cobertura exatamente uma vez.
O código congela e registra essa definição antes da abertura.

B0 e C2 são avaliados exatamente nos mesmos pixels `T10 válido AND B10 válido`.
Saída não finita falha; nenhum pixel é descartado para melhorar resultados.
Reportar MAE, RMSE, bias e mediana absoluta por grupo, pooled e macro.
Pooled concatena pixels pareados dos dois grupos, inclusive para RMSE e mediana.
Macro preserva a média com peso igual das métricas por faixa usada no treino.
Os critérios primários desta etapa usam **pooled**, sem ocultar regressões por grupo.
Melhoras relativas são frações `(B0-C2)/B0`, não porcentagens já multiplicadas.

Estrutura, hidrologia local robusta, costuras e identidade LOW usam as definições
R0 sobre os mesmos stencils válidos, como diagnósticos `GEOMETRY_AMENDED`.
Slope/roughness/curvature/local relief e PSD/costuras reutilizam os operadores
históricos. O affine do recorte representa sua posição geográfica real.
Preservar os transectos de 640 px: X em G01, Y em G02; detrend linear, Hann e
amplitudes DFT nos períodos 16/32/128/160. Não reduzir transectos longos nem
adaptar numericamente limiares quadrados. Fase e repetição são explicitamente
`NOT_EVALUATED_ONE_SHOT_CANONICAL_ONLY`/`NOT_PERFORMED_ONE_SHOT`.

Persistir as matrizes canônicas B0/T10/P/SR/máscara pareada para auditoria por
hash, sem necessidade de nova inferência. Nenhuma estatística desses dados
retorna à normalização, aos pesos ou à seleção de checkpoint.

## Isolamento e verificação

`SOURCE_FAMILY_GENERALIZATION=NOT_TESTED` e
`THIRD_SOURCE_FAMILY_AVAILABLE=false`. Esta confirmação testa generalização
espacial dentro da família GeoSampa. PEC Amapá/RS permanece fechado; I15 é
histórico e não é aberto aqui. Sem G03, mudança de produção, commit ou push.

Saídas: `D:/teste_fathom_SR/S02-I16A-M3-ONE-SHOT-CONFIRM/`.
`m3_confirm_rules.json` e `m3_confirm_opening_claim.json` complementam os
artefatos mínimos. O selo final autentica todas as entradas e saídas.

Executar `.venv/Scripts/python.exe scripts/evaluate_sr_m3_one_shot_confirm.py`
uma única vez. O mesmo comando com `--verify` é offline, somente leitura,
autentica hashes e não importa runtimes científicos nem executa inferência
ou recomputa métricas. Após a decisão, parar. Nenhuma checagem externa é
executada automaticamente nesta etapa.

Validação pré-abertura: 23 testes passaram, incluindo autenticação real somente
por bytes/metadados, limites estritos de +5%, regras de RMSE pooled, bloqueio de
segunda abertura e importação do verificador com NumPy/PyTorch/rasterio proibidos.
Nenhum pixel real de M3_CONFIRM foi lido nesses testes.

## Resultado da única abertura

`M3_ONE_SHOT_CONFIRM_STATUS=REJECT_M3_REAL_CONFIRM`.
Inferência finita/estável, com dez forwards canônicos, uma avaliação científica
do split e zero forwards de repetição/fase de controle. Foram avaliados 163.840
pixels pareados, 81.920 por grupo. O checkpoint permaneceu na época 25/passo 150,
com SHA-256 idêntico ao congelado no treino.

| Domínio / produto | MAE (m) | RMSE (m) | Bias (m) | Mediana absoluta (m) |
| --- | ---: | ---: | ---: | ---: |
| G01 B0 | 1,9547 | 2,5014 | 1,0570 | 1,6996 |
| G01 C2 | 3,5911 | 5,0908 | -2,4866 | 2,2761 |
| G02 B0 | 4,7989 | 5,8888 | 2,1909 | 4,2113 |
| G02 C2 | 4,5784 | 5,6843 | -0,2406 | 3,9359 |
| **Pooled B0** | **3,3768** | **4,5241** | **1,6240** | **2,4145** |
| **Pooled C2** | **4,0848** | **5,3957** | **-1,3636** | **3,0386** |
| Macro B0 | 3,3768 | 4,1951 | 1,6240 | 2,9554 |
| Macro C2 | 4,0848 | 5,3876 | -1,3636 | 3,1060 |

No pooled, `DELTA_MAE_M=+0.7079812987950316` e
`DELTA_RMSE_M=+0.8716075164068329`. As melhoras relativas foram negativas:
`RELATIVE_MAE_IMPROVEMENT=-0.2096622564729244` e
`RELATIVE_RMSE_IMPROVEMENT=-0.19265839383515687`.
Portanto o MAE piorou 20,97% e o RMSE piorou 19,27%.

G01 teve pioras de 83,72% em MAE e 103,52% em RMSE, excedendo o limite congelado
de +5% nas duas métricas. G02 melhorou 4,59% em MAE e 3,47% em RMSE. Essa melhora
local não oculta a regressão de G01 nem reverte o resultado pooled. A decisão é
REJECT, e não MIXED, porque o pooled não satisfaz MAE/RMSE; a regra MIXED aplica-se
somente quando o pooled passa e algum grupo excede +5%.

As métricas estruturais, hidrológicas locais, costuras e transectos foram
registradas em `m3_confirm_structural_metrics.json`, sob `GEOMETRY_AMENDED`,
sem novos limiares. Não houve nova inferência para calcular esses diagnósticos.
Nenhum diagnóstico alterou a regra primária ou o checkpoint.

O `--verify` offline passou, autenticando os 11 artefatos científicos/de contrato
e todas as entradas preservadas, sem inferência ou recomputação de métricas.
SHA-256 do resultado:
`79548e4cfc89f3aa0a710860e27c76202c8648d7c9a4cdfc9b087233443cf67d`.

G01/G02, TRAIN, DEV, a geometria de confirmação, guard bands, normalização e
checkpoint permanecem imutáveis. Zero passos de treino, zero avaliações de
C0/C1/C3 em confirmação, zero leituras PEC/I15 e produção inalterada.
Generalização entre source families permanece `NOT_TESTED`.
Próximo estágio: `S02_I16A_M3_REAL_TRAINING_DIAGNOSIS`.
Nenhum diagnóstico adicional, retreino ou checagem externa foi iniciado aqui.
Sem commit ou push.
