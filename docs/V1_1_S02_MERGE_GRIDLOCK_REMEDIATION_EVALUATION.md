# S02-I16A-R2-R1 — Avaliação de merge e fase da grade

## Tentativa 1

**TECHNICAL_FAILURE** em `R2_M1_CENTER_VALID / multichunk_control`, na
checagem de preservação do suporte Gate F. O recibo congelado registra
**zero forwards reais**. A execução parou antes de LINEAR_POU, EXACT_COSINE_POU,
P4, do oráculo e da seleção R2.

- HEAD e referência local de origin: `1e741f41d8302d16651c917393c16c9e2bc68d72`.
- Contrato R2-R0: `4cdf3b9f16001f68df4af43b4caa6a9c8f7e1b4dba85b6b5312d0b6129542491`.
- Resultado R1: `f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa`.
- Contrato R0: `147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb`.
- M2: `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`,
  epoch 49 e global step 3724.

## Dados preservados

C0 foi autenticado e reconstruído exatamente a partir de 117 tiles em nove ROIs.
O resultado histórico registra Gate F 0/9, borda FAIL 9/9, periodicidade FAIL 7/9
e guardrails 757/757/148/148 por igualdade. A decisão R1 permanece
`NO_ACCEPTABLE_CANDIDATE`. As nove ROIs têm papel
`DEVELOPMENT_DIAGNOSTIC_ONLY`.

A tentativa preservou os nove pares de rasters CENTER_VALID e os diagnósticos
concluídos das primeiras oito ROIs. A comparação de suporte interrompeu
`multichunk_control` depois que seus rasters foram gravados. O código e o
teste usados na tentativa foram arquivados com o hash e o mtime de origem.

- [Recibo de execução](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run01/execution_receipt.json)
- [Validação pré-execução](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run01/pre_execution_validation.json)
- [Decisão técnica](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run01/decision.json)
- [Selo de preservação](../outputs/diagnostics/S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run01/failure_seal.json)

## Causa e correção

A checagem alinhou endpoints por posição. O JSON histórico ordenava os eixos
alfabeticamente, enquanto a avaliação em memória os produzia na ordem do
operador. Em `multichunk_control`, o grupo vazio de `chunk_y` foi comparado
com um grupo de outro eixo, o que gerou o falso alerta
`FROZEN_GATE_F_SUPPORT_LOST`.

A correção alinha por nome do eixo, tipo de comparação e coordenadas. O teste
de regressão cobre a mudança de ordem, a perda real de suporte e a troca
de coordenadas. Uma checagem somente leitura com o residual já gravado
confirmou que o suporte congelado é preservado. Os critérios do Gate F,
as máscaras e a regra de seleção são os do contrato original.

## Disposição

Sem resultado científico R2 ou hash de resultado completo. A decisão R2 e as
hipóteses H6/H7/H8 seguem pendentes da execução completa. Os contadores de
forward real, otimizador, I15 e PEC são zero. A referência permanece cega e
a produção intacta. Uma nova tentativa exclusiva em `run02` exige autorização
explícita.
