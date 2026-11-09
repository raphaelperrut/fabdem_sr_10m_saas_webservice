# S02-I16A-R0 — Design da remediação por contexto de tile

## 1. Objetivo

Pré-registrar as geometrias e a regra de seleção para o futuro R1 antes de qualquer nova avaliação real do M2. R0 executa autenticação, análise estática e controles sintéticos de tiling.

## 2. Baseline

A branch `feature/hydrology-sr-v1.1`, o HEAD e a referência local de origin foram autenticados em `190d112075929ee24e0317192c9ef8eacdf3bf96`. O parent é `d789909305bb9a2803cd5fc5cb2fb4df2f55e784`.

Os selos de I16A e I16A-DIAG autenticam `I16A_STATUS=FAIL` e `I16A_DIAG_STATUS=PASS`. O rótulo histórico `TILE_CONTEXT` corresponde a `PRIMARY_FAILURE_MECHANISM=TILE_CONTEXT_DEPENDENCE` em R0. O mecanismo secundário permanece `INTRINSIC_RESIDUAL_GEOMORPHOLOGY`.

O M2 é `D:/teste_fathom_SR/S02-I14B/run01/selected_checkpoint.pt`, epoch 49, step 3724. O SHA-256 verificado foi `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`. Epoch e step vêm dos recibos históricos. A autenticação do arquivo leu bytes para o hash, sem desserializar pesos.

## 3. Evidência diagnóstica

C0 falhou no Gate F em 9/9 ROIs e no Gate E em 8/9. O M2 criou 757 novos pits robustos e 757 perdas robustas de descida, com 148 eventos de cada tipo no interior. I16A registrou zero valores válidos não finitos, zero divergências de NoData e determinismo `PASS`.

I16A-DIAG encontrou discordância pré-fusão no mesmo pixel em todas as ROIs. O controle monolítico reduziu o score de costura em `flat_land`. A dose-resposta mostrou eventos interiores mesmo longe dos limites. H2 e H3 ficaram `SUPPORTED`, H1 e H4 `PARTIALLY_SUPPORTED` e H5 `NOT_SUPPORTED`.

## 4. Intervenção causal

A família A mantém suporte nominal 160 e reduz o core. Assim, aumenta a margem sem aumentar o tamanho nominal da entrada usado no treino. A família B mantém core 128 e amplia o suporte. Ambas podem reduzir discordância entre tiles, com maior margem levando a menor discordância, menor score de costura e melhor Gate F como previsão direcional. A avaliação não exige monotonicidade nem dá prioridade a uma família.

## 5. Geometrias congeladas

| Estado | Suporte | Core | Margem por lado | Stride | Overlap adjacente | Área suporte/core | Custo/C0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C0_CURRENT | 160 | 128 | 16 | 128 | 32 | 1,5625 | 1 |
| A1_CORE96 | 160 | 96 | 32 | 96 | 64 | 2,7778 | 16/9 |
| A2_CORE64 | 160 | 64 | 48 | 64 | 96 | 6,25 | 4 |
| B1_SUPPORT192 | 192 | 128 | 32 | 128 | 64 | 2,25 | 36/25 |
| B2_SUPPORT256 | 256 | 128 | 64 | 128 | 128 | 4 | 64/25 |

A margem é `(suporte−core)/2` e o overlap nominal é `suporte−stride`. As cinco identidades são fechadas. Monolítico tem papel de `CONTEXT_ORACLE_DIAGNOSTIC`. Deslocamento de fase, escala do residual e M1 ficam fora da seleção.

## 6. Viabilidade da arquitetura

A inspeção do código SMP instalado confirmou a U-Net ResNet34 de sete entradas e uma saída. Cinco reduções produzem mapas profundos nominais 5×5, 6×6 e 8×8. O encoder preserva o tamanho original como primeiro feature. O decoder interpola para os tamanhos salvos e chega a H×W. O head 3×3 com padding arquitetural de um pixel e fator de upsampling 1 preserva H×W. A classe U-Net desabilita a exigência de divisibilidade na entrada, o que admite as janelas externas recortadas. Os tamanhos nominais 160, 192 e 256 também são múltiplos de 32. A análise foi estática, com os hashes das fontes SMP no contrato.

## 7. Semântica espacial

As janelas usam índices semiabertos e ordem linha-coluna. A origem do primeiro core é (0,0). Em um eixo de extensão N, o core k é `[k×stride, min((k+1)×stride, N))`. Seu suporte é `[max(0, início−margem), min(N, fim+margem))`. O último core pode ser menor. O contorno externo usa as janelas recortadas existentes, sem padding adicional.

A saída `[0,0,:input_height,:input_width]` mapeia pixel a pixel para a janela de suporte. O blend usa o suporte recortado inteiro, incluindo o halo. O core tem peso unitário. As sobreposições são acumuladas uma vez por janela na ordem original e normalizadas pelo total de pesos. A affine, o CRS, os centros e a máscara final são os da ROI original.

## 8. Operadores invariantes

R1 deve autenticar e reutilizar arrays I16A idênticos em bytes para B_real, Red, Green, Blue, NIR, NDVI e validade, além das entradas normalizadas. O M2 usa o mesmo state_dict, CPU determinística e `eval/no_grad`. Preservam-se `TARGET_SCALE_M=3.276184347757525`, os floats binary64 de acumulação, `COSINE_FEATHER`, a composição B_real + residual e `PREMERGE_DROP_50_PLUS_POST_50` de ±50 m. O contrato vincula as fontes dos operadores aos respectivos hashes.

## 9. Suite de desenvolvimento

As nove ROIs de I16A são `DEVELOPMENT_DIAGNOSTIC_ONLY`. Toda seleção em R1 será informada por essas ROIs. A confirmação independente exige novas ROIs e uma geometria congelada antes de qualquer acesso à avaliação independente real ou PEC.

## 10. Elegibilidade técnica

Exigir viabilidade estrutural, zero valores válidos não finitos, zero divergências de NoData, determinismo `PASS`, SHA autenticado do M2, produção intacta e referências cegas. A cobertura e a extensão originais são invariantes.

## 11. Aceitação pelo Gate F

Exigir `PASS` nas nove ROIs. Usar a implementação executada em I16A de `boundary_metrics`, `seam_comparison` e `periodicity`, com LEGACY autenticado. As tolerâncias históricas são 2q para score de costura e diferenças por faixa, 4q para derivada e q para incremento de amplitude espectral, com q=0,01 m e períodos 128, 160, 32 e 16 px. Denominadores e comparações individuais seguem os operadores originais.

As linhas internas x/y acompanham o stride de cada candidato. As coordenadas de chunks e tiles LEGACY em `multichunk_control` seguem I16A. Cada comparação usa o LEGACY nas mesmas coordenadas. C0 deve reproduzir o estado histórico antes da seleção. O contrato usa o status por ROI da implementação executada. O texto de pré-registro histórico também descreve agregados macro, que não compunham esse status por ROI na execução. Os scores na malha fixa C0 serão reportados como diagnóstico adicional.

Com stride 64, uma comparação agrupada pode ficar sem controle a mais de 32 px dos limites. R1 deve manter explícita a indisponibilidade, conservar as comparações individuais e reportar seus suportes. Para desempatar candidatos elegíveis, cada ROI precisa fornecer ao menos um par de scores com suporte.

## 12. Guardrail hidrológico

Exigir, respectivamente, no máximo **757** novos pits robustos, **757** perdas robustas de descida, **148** pits interiores e **148** perdas interiores. Usar os contadores Gate E com B0 e a mesma máscara interior fixa de C0, a pelo menos 32 px das linhas internas canônicas e do contorno externo. Isso evita mudar o domínio do limite 148 ao mudar o stride. Reportar também as contagens próximas a costuras e no interior de cada geometria. O guardrail mede não piora e a resolução do Gate E exige uma etapa separada.

## 13. Seleção lexicográfica

Um candidato é elegível se cumprir a elegibilidade técnica, Gate F 9/9 e os quatro limites hidrológicos. Selecionar o único elegível, se houver. Sem elegível, emitir `NO_ACCEPTABLE_CANDIDATE` e seguir para `S02_I16A_TILE_CONTEXT_REMEDIATION_REDESIGN`.

Com mais de um elegível, minimizar nesta ordem, sem pesos ou tolerância de empate.

1. Média com peso igual por ROI do maior score de costura suportado do candidato.
2. Média com peso igual por ROI da média das diferenças assinadas candidato menos LEGACY.
3. Soma total de pits e perdas de descida.
4. Soma interior de pits e perdas de descida.
5. Custo geométrico relativo a C0.
6. Soma das diferenças absolutas de suporte e core frente a C0.

Para os itens 1 e 2, a população por ROI é a das comparações agrupadas e individuais com suporte pareado, deduplicadas por eixo e conjunto de coordenadas. O mesmo conjunto de pares alimenta as duas métricas.

## 14. Custo geométrico

O proxy é `(suporte/core)² / (160/128)²`. O seletor usa frações exatas e a tabela exibe os valores relativos. A métrica aproxima a área processada em regiões internas, sem medir tempo, memória de ativações ou efeito de bordas.

## 15. Controles sintéticos

A grade 429×451 com máscara conhecida e residual posicional verificou primeiro e último suporte, posições dos cores, overlap adjacente, centros de pixel e determinismo do plano. Cada célula teve um único core e peso de fusão positivo. Com o operador cosseno existente, todos os candidatos reconstruíram o residual até erro máximo de 5,33×10⁻¹⁵ m e preservaram a máscara. Os testes do seletor incluem rejeição por Gate F 8/9, por contagem 758 e desempates fictícios.

## 16. Referências e I15

`REFERENCE_VALUES_BLINDED=true`, `REFERENCE_USED=false` e `I15_NEW_FORWARDS=0`. R0 autentica metadados selados por uma lista de arquivos permitidos. Predições e alvos de I15 e bandas PEC ficam fora desse acesso.

## 17. Isolamento de produção

`PRODUCTION_CHANGE=false`, `REAL_MODEL_FORWARDS=0` e zero passos de otimizador. Checkpoint, código de produção, configurações e helpers históricos foram preservados. I16B e I16C permanecem bloqueados enquanto não houver remediação aceitável do Gate F.

## 18. Limitações

Os controles validam geometria e o operador de fusão em dados sintéticos. Desempenho, custo real e efeito científico do M2 em suportes 192 e 256 ficam para R1. A avaliação deverá repetir a discordância bruta por pixel e os bins de distância às bordas do suporte e do core, além da separação entre interior e vizinhança das costuras.

## 19. Decisão

`I16A_R0_STATUS=PASS_DESIGN_ONLY`. As cinco geometrias são estruturalmente viáveis. A seleção permanece em aberto.

[Tabela e contrato congelados](../outputs/diagnostics/S02-I16A-R0-tile-context-remediation-design/run01/tile_context_remediation_contract.json) · [Decisão](../outputs/diagnostics/S02-I16A-R0-tile-context-remediation-design/run01/decision.json) · [Controles sintéticos](../outputs/diagnostics/S02-I16A-R0-tile-context-remediation-design/run01/synthetic_controls.json)

`TILE_CONTEXT_REMEDIATION_CONTRACT_SHA256=147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb`

## 20. Próxima etapa

`NEXT_STAGE=S02_I16A_R1_TILE_CONTEXT_REMEDIATION_EVALUATION`. R1 deverá autenticar o SHA-256 do contrato antes do primeiro forward. Se selecionar uma geometria, o resultado será `TILE_CONTEXT_REMEDIATION_SELECTED_ON_DEVELOPMENT_ROIS`.
