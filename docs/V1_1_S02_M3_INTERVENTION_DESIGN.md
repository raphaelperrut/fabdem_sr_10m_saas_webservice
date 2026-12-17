# M3 — desenho da intervenção S025

Branch `feature/hydrology-sr-v1.1`; HEAD
`14e343453587a5588d22a381d04efc0d729a1073`.
Diagnóstico autenticado:
`2f4d690863a9932863afd0e8bf0fa6b38200d9bddf38762a85385ac029d0db76`.
Modelo pai: M3_C2, época 25, passo 150; checkpoint original
`D:/teste_fathom_SR/S02-I16A-M3-TWO-GROUP-TRAINING/checkpoints/M3_C2.pt`,
SHA-256 `ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67`.

## Variante congelada

`SELECTED_INTERVENTION=M3_C2_S025`, `ALPHA=0.25`.

1. Obter a saída normalizada da rede C2 congelada.
2. Preservar a desnormalização original: `P_C2_m=TARGET_SCALE_m*output_normalized`.
3. Aplicar uma única vez `P_S025_m=0.25*P_C2_m`, em metros.
4. Compor `SR_m=B10_m+P_S025_m`.

O alpha não escala B10, SR completo, bandas, máscara, saída normalizada ou
TARGET_SCALE. Não há /100, round2, offset, clipping ou nova correção vertical.
Preservar arquitetura A1 (largura 264, 20 blocos, 25.120.393 parâmetros), pesos,
normalização, preprocessamento, máscaras e geometria de inferência de C2.
Os testes usam apenas álgebra escalar sintética para conferir esse contrato;
esta etapa não entrega nem executa um wrapper de modelo.

Trata-se de uma **variante calibrada**, não de checkpoint retreinado. A implementação
futura referencia o mesmo arquivo .pt/SHA, com descritor de alpha separado;
não precisa copiar ou reescrever os pesos.

## Estado científico da evidência

O usuário escolheu alpha 0,25 a partir da evidência exploratória do diagnóstico.
No conjunto de confirmação já consumido, o oráculo desse alpha melhorou MAE e
RMSE em ambos os grupos:

| Domínio | B0 MAE / RMSE (m) | S025 exploratório MAE / RMSE (m) |
| --- | --- | --- |
| G01_CONFIRM | 1,9547 / 2,5014 | 1,8333 / 2,3881 |
| G02_CONFIRM | 4,7989 / 5,8888 | 4,4322 / 5,5002 |

Esses valores são lidos dos artefatos autenticados, sem nova inferência ou
recomputação. Alpha foi selecionado após observar dados exploratórios; portanto
CONFIRM anterior continua consumido. A rejeição original de C2 permanece válida.
M3_C2_S025 ainda **não foi validado independentemente**. Não otimizar alpha além
do valor fixado, inclusive após a futura confirmação. Nenhuma aceitação de
produção decorre deste desenho.

## Sequência de validação futura

1. Autenticar C2, o diagnóstico e todos os contratos deste desenho.
2. Implementar a composição fixa em metros somente no estágio experimental seguinte.
3. Avaliar G01/G02 históricos exclusivamente como diagnósticos de regressão.
4. Medir estrutura, costuras, periodicidade e hidrologia pelos contratos M3 aplicáveis.
5. Confirmar a variante congelada em um novo bloco GeoSampa geograficamente disjunto,
   sem uso anterior em treino, seleção ou diagnóstico.

Não executar essa sequência científica nesta etapa. A autenticação atual
reutiliza o verificador de diagnóstico, substituindo somente sua guarda de HEAD
em memória pela guarda deste sucessor. Recibos e hashes históricos permanecem
intactos; nenhum código antigo é editado.

## Única tentativa de bloco independente

Reutilizar exclusivamente a linhagem e o pipeline GeoSampa R14/R15. Sem busca
por outra source family e sem requisito G03 de treino. O papel do novo bloco é
`CONFIRMATION_ONLY_NOT_A_G03_TRAINING_GROUP`.

O bloco será integral, 640×640 a 10 m, 6,4×6,4 km (40,96 km²), EPSG:31983,
origem na malha de 10 m. G01/G02 mantêm sua emenda de faixas e memberships;
o novo bloco não altera esses splits nem entra na normalização ou no treino.

Antes de ler novos valores, congelar o inventário oficial de articulações,
cobertura e Sentinel, a lista de exposições anteriores e a geometria escolhida.
Excluir os dois grupos inteiros e todas as outras áreas anteriores de treino,
seleção ou diagnóstico, incluindo ROIs históricas relevantes, com distância
mínima de borda 2,24 km. Se a exposição anterior não puder ser autenticada,
não reivindicar independência.

Reutilizar a enumeração de metadados R15, generalizando a exclusão para o ledger
completo. Ranking fixo: cobertura/entrega oficial completa; maior distância mínima
das áreas expostas; maior distância à borda da articulação; menor quantidade de
LAZ; menor custo de novos tiles FABDEM segundo cache congelado; easting/northing
crescentes. Nenhum Z, resíduo, relevo, NDVI, aparência Sentinel ou resultado de
modelo pode influenciar a escolha.

Somente **um bloco** pode ser tentado. Todos os arquivos oficiais necessários
para esse bloco e sua certificação pertencem à mesma tentativa. Uma falha de
download, cobertura, datum, suporte ou métrica não autoriza trocar coordenadas
ou tentar um segundo bloco.

Preservar o MDT terreno-reduzido e o TIN contínuo certificado R14/R15, 100 nós
nativos por célula T10 e exigência ≥95/100, a transformação vertical autenticada
para EGM2008, FABDEM R4 bilinear direto com suporte estrito e Sentinel congelado.
Os 30 m do TIN são um halo **inicial**, que pode crescer pela certificação do
circuncírculo; não impor um limite de halo novo. A distância geográfica não
substitui a auditoria dos pontos/triângulos efetivamente contribuintes e dos
stencils nativos FABDEM/Sentinel contra as áreas expostas.

Caso indisponível ou sem independência/suporte comprovados, registrar
`INDEPENDENT_VALIDATION=UNAVAILABLE_NOT_CONFIRMED`, com a limitação. Não usar o
CONFIRM consumido, PEC/I15, outra família ou segundo bloco como substituição.
Mesmo se disponível, a confirmação comprovará apenas independência geográfica
dentro de GeoSampa; generalização entre source families continuará não testada.

## Critérios congelados de confirmação

Exigir saída finita/determinística, MAE estritamente menor que B0, RMSE menor ou
igual a B0 e os gates por bloco aplicáveis. Usar exatamente o mesmo suporte
T10/B10 válido para candidato e baseline. O contrato inclui cópias autenticadas
dos gates R0, sem inventar limiares:

- Estrutura: MAE de slope/roughness/curvature/local relief ≤1,02×B0 nos mesmos
  stencils; erro baseline exatamente zero exige erro candidato exatamente zero.
- Hidrologia robusta 3×3: pits novos e perdas de ordem de descida ≤B0, por bloco
  e no interior, preservando o domínio robusto de 0,02 m e as regras de costura.
- Periodicidade: aumento de amplitude ≤0,01 m nos modos 16/32/128/160 em ambos
  os eixos com transectos completos de 640 px; costuras e bins ≤0,02 m/px,
  salto derivativo ≤0,04 m/px, nos operadores R0.
- Fase e identidade LOW: limites R0 de média/p95 0,02/0,10 m e 0,05/0,10 m,
  respectivamente, quando aplicáveis. Preservar as verificações técnicas de
  grade, máscara, cobertura única e determinismo.

As faixas históricas mantêm `GEOMETRY_AMENDED` onde faltar suporte ao quadrado
completo e servem apenas a diagnóstico. O novo quadrado restaura os endpoints
dimensionais suportados, não as exigências estatísticas de múltiplos grupos.
O critério de precisão desta solicitação substitui o piso R0 de melhora relativa
de 5%, o RMSE estritamente menor e o bootstrap multi-grupo: não fazer inferência
estatística de múltiplos grupos a partir de um único bloco.

Suporte obrigatório ausente falha fechado; nenhum bloco pode ser omitido ou
substituído. A avaliação independente será um único assessment do candidato
fixo, incluindo fases canônica/controle e suas repetições determinísticas se
necessárias aos gates R0, todas declaradas antes da abertura. Não reajustar alpha,
época, pesos, normalização, geometria ou limiares após a confirmação.

## Execução desta etapa

Saídas em `D:/teste_fathom_SR/S02-I16A-M3-INTERVENTION-DESIGN/`:
contrato, autenticação, decision e result_manifest com SHA-256. A rotina faz
somente leitura de metadados e hashing opaco, sem importar runtimes científicos,
ler pixels, escolher/adquirir bloco ou executar inferência/treino.

Executar `.venv/Scripts/python.exe scripts/design_sr_m3_intervention.py`.
Usar `--verify` para autenticação offline, somente leitura, sem reconstrução do
desenho ou recomputação científica. PEC/I15 permanecem fechados; produção
inalterada; sem commit/push. Próximo estágio:
`S02_I16A_M3_SHRINKAGE_IMPLEMENTATION_AND_VALIDATION`.

## Resultado do design

`M3_INTERVENTION_DESIGN_STATUS=PASS_DESIGN_ONLY`.
`SELECTED_INTERVENTION=M3_C2_S025`, `ALPHA=0.25`,
`INDEPENDENT_VALIDATION=PENDING`.

Contrato SHA-256:
`32ff7f333af36f6293c922cf11558f1ec239da3c6ac062d8230789c7e6d1db9b`.
Resultado SHA-256:
`d0905d68452354cdbfad33b9c03d424ee4d8e182b5872320c2ca06f92f79ea65`.

Os 14 testes passaram, incluindo autenticação real dos artefatos, rejeição de
âncoras erradas, composição escalar em metros, estado consumido de CONFIRM,
uma única tentativa futura, gates originais e execução do design/verify com
PyTorch/NumPy/SciPy/rasterio/pyproj/shapely bloqueados. Ruff e formato passaram.
O comando `--verify` offline passou sem reconstruir o contrato, inferir ou
recomputar métricas científicas.

Zero TRAINING_STEPS, MODEL_FORWARDS, SCIENTIFIC_PIXEL_READS,
ACQUISITION_ATTEMPTS, PEC_REFERENCE_READS e I15_NEW_SCIENTIFIC_READS.
Checkpoint, dados, contratos históricos e produção foram preservados.
A variante não foi implementada e nenhum bloco foi selecionado ou adquirido.
A escolha de alpha permanece exploratória, a rejeição original de C2 continua
válida e não há validação independente concluída. Sem commit ou push.
