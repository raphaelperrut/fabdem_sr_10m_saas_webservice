# S02-I16A-R1 — Avaliação de remediação por contexto de tile

## 1. Objetivo

Avaliar a intervenção de geometria e contexto do contrato R0 no M2 congelado, com os gates e a seleção pré-registrados.

## 2. Baseline

HEAD e referência local de origin autenticados em `e764d664c174bd3675bcd58d384a5c9d40b272c2`. I16A falhou na transferência real 30→10. I16A-DIAG passou e identificou dependência de contexto e geomorfologia intrínseca do residual. R0 passou como design.

## 3. Contrato R0

SHA-256 autenticado `147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb`. As geometrias, os operadores, a normalização, os limiares, os guardrails e o seletor foram mantidos.

## 4. Recibo científico

A tentativa 2 gravou o [recibo de execução](../outputs/diagnostics/S02-I16A-R1-tile-context-remediation-evaluation/run02/execution_receipt.json) em `2026-11-09T13:25:44.042876+00:00`, antes de qualquer forward. O hash auxiliar do estado foi estendido para tensores escalares. O [relatório de run01](../outputs/diagnostics/S02-I16A-R1-tile-context-remediation-evaluation/run01_source/V1_1_S02_TILE_CONTEXT_REMEDIATION_EVALUATION.md) documenta a falha antes do primeiro forward. Seus arquivos, recibos e fontes originais foram preservados. Em run02 houve 768 forwards novos, incluindo as repetições de determinismo, na ordem A1, A2, B1, B2.

## 5. Checkpoint M2

SHA-256 `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`, epoch 49, step 3724. SMP U-Net ResNet34 7→1, CPU determinística, `eval/no_grad`. O hash de cada tensor e buffer do estado conferiu antes e depois. Conversão física com float64 e fator 3,276184347757525.

## 6. Suite de desenvolvimento

As mesmas nove ROIs de I16A têm papel `DEVELOPMENT_DIAGNOSTIC_ONLY`. Confirmação independente exige outras ROIs.

## 7. Identidade das entradas

B_real, RGB, NIR, NDVI, máscara e tensor normalizado mantiveram os digests de I16A antes do slicing. Sentinel e Fathom vieram dos caches autenticados. A escala Fathom já estava aplicada.

## 8. Geometrias congeladas

| Candidato | Suporte | Core | Stride | Margem | Overlap | Área suporte/core | Custo/C0 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 160 | 128 | 128 | 16 | 32 | 1.5625 | 1 |
| A1_CORE96 | 160 | 96 | 96 | 32 | 64 | 2.77778 | 16/9 |
| A2_CORE64 | 160 | 64 | 64 | 48 | 96 | 6.25 | 4 |
| B1_SUPPORT192 | 192 | 128 | 128 | 32 | 64 | 2.25 | 36/25 |
| B2_SUPPORT256 | 256 | 128 | 128 | 64 | 128 | 4 | 64/25 |

## 9. Reuso C0

C0 usou zero forwards novos. A recomposição dos tiles preservados reproduziu SR, residual, estados Gate F e E e modos periódicos reprovados. O agregado hidrológico reproduziu 757/757 eventos totais e 148/148 interiores.

## 10. A1_CORE96

Gate F 0/9. Gate E 1/9. Máximo macro de costura 0.302599 m/px e p95 médio de overlap 2.85518 m. Pits/perdas totais 741/741, interiores 147/147. Elegível = `false`.

## 11. A2_CORE64

Gate F 0/9. Gate E 1/9. Máximo macro de costura 2.83523 m/px e p95 médio de overlap 2.63356 m. Pits/perdas totais 724/724, interiores 137/137. Elegível = `false`.

## 12. B1_SUPPORT192

Gate F 0/9. Gate E 1/9. Máximo macro de costura 2.83342 m/px e p95 médio de overlap 2.60119 m. Pits/perdas totais 756/756, interiores 143/143. Elegível = `false`.

## 13. B2_SUPPORT256

Gate F 0/9. Gate E 1/9. Máximo macro de costura 2.88593 m/px e p95 médio de overlap 1.73433 m. Pits/perdas totais 771/771, interiores 136/136. Elegível = `false`.

## 14. Gate F

Os operadores I16A comparam LEGACY nas mesmas coordenadas de cada candidato. Os limites históricos adicionais de multichunk permanecem incluídos. Os períodos testados são 128, 160, 32 e 16 px. Os JSONs contêm primeira diferença, derivadas, faixas e comparações agrupadas e individuais.

| Candidato | Máx. macro | Aumento vs LEGACY | Pass | Fail | ROIs com falha periódica | Modos FAIL |
| --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 2.64836 | 0.779351 | 0 | 9 | 7 | 52 |
| A1_CORE96 | 0.302599 | 0.0173987 | 0 | 9 | 7 | 52 |
| A2_CORE64 | 2.83523 | 0.370987 | 0 | 9 | 7 | 52 |
| B1_SUPPORT192 | 2.83342 | 0.774627 | 0 | 9 | 7 | 52 |
| B2_SUPPORT256 | 2.88593 | 0.780226 | 0 | 9 | 7 | 52 |

## 15. Discordância bruta em overlaps

Cada par compara o mesmo pixel físico válido antes da fusão. As médias dão peso igual às ROIs. Os JSONs têm RMSE, p50, p90, p95, p99, extremos e contagem.

| Candidato | Margem | MAE média (m) | p95 médio (m) | Máximo (m) | Costura macro | Gate F PASS |
| --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 16 | 0.829694 | 3.38314 | 25.5622 | 2.64836 | 0 |
| A1_CORE96 | 32 | 0.564872 | 2.85518 | 45.6814 | 0.302599 | 0 |
| A2_CORE64 | 48 | 0.517129 | 2.63356 | 48.3295 | 2.83523 | 0 |
| B1_SUPPORT192 | 32 | 0.518875 | 2.60119 | 40.5258 | 2.83342 | 0 |
| B2_SUPPORT256 | 64 | 0.335103 | 1.73433 | 62.4829 | 2.88593 | 0 |

## 16. Distância à borda

Média entre as ROIs com suporte por menor distância do par à borda do suporte, em pixels. Traço indica ausência de observações. Os JSONs também separam a distância de cada previsão às bordas do suporte e do core.

| Candidato | 0-3 | 4-7 | 8-15 | 16-31 | >=32 |
| --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 1.2016 | 0.637353 | 0.513813 | — | — |
| A1_CORE96 | 1.48975 | 0.792013 | 0.380047 | 0.0763706 | — |
| A2_CORE64 | 1.30183 | 0.6754 | 0.332421 | 0.0588592 | 0.0242053 |
| B1_SUPPORT192 | 1.07217 | 0.612212 | 0.321763 | 0.0883445 | — |
| B2_SUPPORT256 | 1.04943 | 0.647392 | 0.31888 | 0.054872 | 0.0266776 |

## 17. Atribuição bruto versus fundido

O mosaico de cores mostra as saídas antes do feather. A coluna C0 fixo mede a fusão nos mesmos limites físicos. O produto mantém a guarda de ±50 m pré e pós-fusão.

| Candidato | Mosaico bruto | Fundido | Fundido C0 fixo | Rejeições pré | Rejeições pós |
| --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 2.63063 | 2.64836 | 2.64836 | 0 | 0 |
| A1_CORE96 | 0.376007 | 0.302599 | 2.75305 | 0 | 0 |
| A2_CORE64 | 2.80867 | 2.83523 | 2.83523 | 0 | 0 |
| B1_SUPPORT192 | 2.81705 | 2.83342 | 2.83342 | 0 | 0 |
| B2_SUPPORT256 | 2.85793 | 2.88593 | 2.88593 | 1 | 0 |

## 18. Gate E

Diagnóstico pareado 3×3 com B0 e quantum congelado. A faixa próxima à costura é o complemento da máscara interior fixa, incluindo o contorno externo.

| Candidato | Pits | Perdas | Pits interiores | Perdas interiores | Pits próximos | Perdas próximas | Gate E PASS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 757 | 757 | 148 | 148 | 609 | 609 | 1 |
| A1_CORE96 | 741 | 741 | 147 | 147 | 594 | 594 | 1 |
| A2_CORE64 | 724 | 724 | 137 | 137 | 587 | 587 | 1 |
| B1_SUPPORT192 | 756 | 756 | 143 | 143 | 613 | 613 | 1 |
| B2_SUPPORT256 | 771 | 771 | 136 | 136 | 635 | 635 | 1 |

## 19. Hidrologia no interior fixo

A máscara a pelo menos 32 px dos limites canônicos e externos tem digest idêntico por ROI entre os candidatos. Os JSONs também guardam os resultados com limites nativos de cada candidato.

| Candidato | ROI | Válidos | F | Máx. costura | Aumento | Modos FAIL | Pares | MAE overlap | p95 | Máx. overlap | Pits | Perdas | Pits int. | Perdas int. | Pits prox. | Perdas prox. | E | Residual MAE | Residual máx. | Não finitos | NoData |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | flat_land | 66564 | FAIL | 1.57687 | 0.383232 | x/128, x/160, y/128, y/160 | 35800 | 0.484474 | 2.31107 | 9.54153 | 20 | 20 | 0 | 0 | 20 | 20 | FAIL | 0.0793094 | 7.29807 | 0 | 0 |
| C0_CURRENT | historical_positive_extreme | 66564 | FAIL | 0.18519 | 0.00608997 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 35800 | 0.514599 | 2.98614 | 11.9283 | 6 | 6 | 0 | 0 | 6 | 6 | FAIL | 0.380378 | 7.60026 | 0 | 0 |
| C0_CURRENT | historical_south_edge_boundary | 66564 | FAIL | 9.70499 | 3.13895 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 35800 | 2.05987 | 8.58644 | 25.5622 | 44 | 44 | 2 | 2 | 42 | 42 | FAIL | 0.834168 | 24.9011 | 0 | 0 |
| C0_CURRENT | historical_south_edge_interior | 33282 | FAIL | 2.46225 | 1.42598 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 14236 | 1.81764 | 7.4749 | 22.5715 | 31 | 31 | 0 | 0 | 31 | 31 | FAIL | 0.936677 | 23.2884 | 0 | 0 |
| C0_CURRENT | moderate_slope | 66564 | FAIL | 1.4622 | 0.421292 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 35800 | 0.524431 | 1.57999 | 6.6497 | 54 | 54 | 1 | 1 | 53 | 53 | FAIL | 0.261845 | 4.62638 | 0 | 0 |
| C0_CURRENT | multichunk_control | 515285 | FAIL | 2.23824 | 0.15669 | — | 315685 | 0.630686 | 2.08565 | 11.5096 | 499 | 499 | 136 | 136 | 363 | 363 | FAIL | 0.442561 | 10.4724 | 0 | 0 |
| C0_CURRENT | ocean_core | 66564 | FAIL | 0.282807 | 0.0494751 | — | 35800 | 0.1388 | 0.570106 | 4.95687 | 0 | 0 | 0 | 0 | 0 | 0 | PASS | 0.0233322 | 3.34372 | 0 | 0 |
| C0_CURRENT | steep_rough | 66822 | FAIL | 4.79221 | 1.16852 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 36308 | 0.944019 | 3.23931 | 15.6563 | 52 | 52 | 7 | 7 | 45 | 45 | FAIL | 0.95855 | 18.7746 | 0 | 0 |
| C0_CURRENT | valley_like | 66564 | FAIL | 1.13048 | 0.263925 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 35800 | 0.352724 | 1.61464 | 8.76681 | 51 | 51 | 2 | 2 | 49 | 49 | FAIL | 0.182418 | 11.581 | 0 | 0 |
| A1_CORE96 | flat_land | 66564 | FAIL | 0 | 0 | x/128, x/160, y/128, y/160 | 131584 | 0.219526 | 1.39337 | 10.2112 | 17 | 17 | 0 | 0 | 17 | 17 | FAIL | 0.0636201 | 8.17566 | 0 | 0 |
| A1_CORE96 | historical_positive_extreme | 66564 | FAIL | 0.0685787 | 0.022068 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 131584 | 0.339447 | 1.94217 | 14.6435 | 6 | 6 | 0 | 0 | 6 | 6 | FAIL | 0.380721 | 7.7458 | 0 | 0 |
| A1_CORE96 | historical_south_edge_boundary | 66564 | FAIL | 0.0702004 | 0.0117001 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 131584 | 1.4099 | 7.35609 | 45.6814 | 36 | 36 | 4 | 4 | 32 | 32 | FAIL | 0.723551 | 14.9837 | 0 | 0 |
| A1_CORE96 | historical_south_edge_interior | 33282 | FAIL | 0.0260282 | 0.00650704 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 65792 | 1.43579 | 7.72832 | 35.9958 | 23 | 23 | 1 | 1 | 22 | 22 | FAIL | 0.835235 | 19.9863 | 0 | 0 |
| A1_CORE96 | moderate_slope | 66564 | FAIL | 0 | 0 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 131584 | 0.292142 | 1.3405 | 4.44141 | 57 | 57 | 2 | 2 | 55 | 55 | FAIL | 0.276116 | 4.66058 | 0 | 0 |
| A1_CORE96 | multichunk_control | 515285 | FAIL | 2.55859 | 0.116313 | — | 1240960 | 0.36612 | 1.60303 | 11.4667 | 494 | 494 | 130 | 130 | 364 | 364 | FAIL | 0.452923 | 10.9831 | 0 | 0 |
| A1_CORE96 | ocean_core | 66564 | FAIL | 0 | 0 | — | 131584 | 0.08387 | 0.337791 | 4.84991 | 0 | 0 | 0 | 0 | 0 | 0 | PASS | 0.0207901 | 3.71002 | 0 | 0 |
| A1_CORE96 | steep_rough | 66822 | FAIL | 0 | 0 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 131712 | 0.69994 | 2.93922 | 16.937 | 44 | 44 | 6 | 6 | 38 | 38 | FAIL | 0.949948 | 16.1429 | 0 | 0 |
| A1_CORE96 | valley_like | 66564 | FAIL | 0 | 0 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 131584 | 0.237117 | 1.05614 | 10.9235 | 64 | 64 | 4 | 4 | 60 | 60 | FAIL | 0.18863 | 11.5552 | 0 | 0 |
| A2_CORE64 | flat_land | 66564 | FAIL | 0.914534 | 0.0976975 | x/128, x/160, y/128, y/160 | 894040 | 0.226663 | 1.431 | 9.88912 | 20 | 20 | 0 | 0 | 20 | 20 | FAIL | 0.0594715 | 8.28258 | 0 | 0 |
| A2_CORE64 | historical_positive_extreme | 66564 | FAIL | 0.182874 | 0.0366172 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 894040 | 0.290076 | 1.6601 | 14.4599 | 5 | 5 | 0 | 0 | 5 | 5 | FAIL | 0.382216 | 7.58756 | 0 | 0 |
| A2_CORE64 | historical_south_edge_boundary | 66564 | FAIL | 10.3702 | 1.56274 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 894040 | 1.31109 | 6.86429 | 48.3295 | 29 | 29 | 0 | 0 | 29 | 29 | FAIL | 0.691344 | 14.8374 | 0 | 0 |
| A2_CORE64 | historical_south_edge_interior | 33282 | FAIL | 2.81173 | 0.451581 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 378044 | 1.11709 | 6.18223 | 35.5534 | 23 | 23 | 0 | 0 | 23 | 23 | FAIL | 0.791018 | 19.9974 | 0 | 0 |
| A2_CORE64 | moderate_slope | 66564 | FAIL | 1.82505 | 0.253003 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 894040 | 0.291663 | 1.37124 | 7.00468 | 60 | 60 | 2 | 2 | 58 | 58 | FAIL | 0.27643 | 4.87128 | 0 | 0 |
| A2_CORE64 | multichunk_control | 515285 | FAIL | 2.56014 | 0.1279 | — | 7852222 | 0.386961 | 1.66882 | 12.353 | 480 | 480 | 126 | 126 | 354 | 354 | FAIL | 0.453928 | 10.9402 | 0 | 0 |
| A2_CORE64 | ocean_core | 66564 | FAIL | 0.303138 | 0.0256169 | — | 894040 | 0.0836237 | 0.328614 | 4.85206 | 0 | 0 | 0 | 0 | 0 | 0 | PASS | 0.0192913 | 3.60998 | 0 | 0 |
| A2_CORE64 | steep_rough | 66822 | FAIL | 5.49109 | 0.673381 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 896372 | 0.68756 | 2.94092 | 23.9499 | 43 | 43 | 7 | 7 | 36 | 36 | FAIL | 0.940082 | 14.6621 | 0 | 0 |
| A2_CORE64 | valley_like | 66564 | FAIL | 1.05834 | 0.110351 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 894040 | 0.259436 | 1.25482 | 13.7313 | 64 | 64 | 2 | 2 | 62 | 62 | FAIL | 0.186833 | 10.6197 | 0 | 0 |
| B1_SUPPORT192 | flat_land | 66564 | FAIL | 0.962057 | 0.221757 | x/128, x/160, y/128, y/160 | 88984 | 0.225473 | 1.34378 | 9.46228 | 22 | 22 | 0 | 0 | 22 | 22 | FAIL | 0.0630855 | 8.26914 | 0 | 0 |
| B1_SUPPORT192 | historical_positive_extreme | 66564 | FAIL | 0.181482 | 0.00547193 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 88984 | 0.250275 | 1.28589 | 11.1038 | 6 | 6 | 0 | 0 | 6 | 6 | FAIL | 0.382656 | 7.54007 | 0 | 0 |
| B1_SUPPORT192 | historical_south_edge_boundary | 66564 | FAIL | 10.4711 | 3.19734 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 88984 | 1.45112 | 7.76916 | 40.5258 | 38 | 38 | 2 | 2 | 36 | 36 | FAIL | 0.89119 | 32.0395 | 0 | 0 |
| B1_SUPPORT192 | historical_south_edge_interior | 33282 | FAIL | 2.70413 | 1.21778 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 34092 | 1.12816 | 6.10803 | 27.1269 | 32 | 32 | 0 | 0 | 32 | 32 | FAIL | 0.984134 | 27.3214 | 0 | 0 |
| B1_SUPPORT192 | moderate_slope | 66564 | FAIL | 1.86099 | 0.530304 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 88984 | 0.30998 | 1.32593 | 5.11991 | 50 | 50 | 1 | 1 | 49 | 49 | FAIL | 0.27703 | 4.41768 | 0 | 0 |
| B1_SUPPORT192 | multichunk_control | 515285 | FAIL | 2.54783 | 0.169073 | — | 813685 | 0.382944 | 1.67775 | 11.9237 | 488 | 488 | 130 | 130 | 358 | 358 | FAIL | 0.452679 | 10.9033 | 0 | 0 |
| B1_SUPPORT192 | ocean_core | 66564 | FAIL | 0.2917 | 0.0505768 | — | 88984 | 0.0710688 | 0.264772 | 5.41045 | 0 | 0 | 0 | 0 | 0 | 0 | PASS | 0.0195719 | 3.59983 | 0 | 0 |
| B1_SUPPORT192 | steep_rough | 66822 | FAIL | 5.34986 | 1.31293 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 89732 | 0.639496 | 2.64266 | 21.9081 | 55 | 55 | 7 | 7 | 48 | 48 | FAIL | 1.01332 | 21.1039 | 0 | 0 |
| B1_SUPPORT192 | valley_like | 66564 | FAIL | 1.13162 | 0.266418 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 88984 | 0.211357 | 0.992741 | 12.028 | 65 | 65 | 3 | 3 | 62 | 62 | FAIL | 0.190366 | 11.6057 | 0 | 0 |
| B2_SUPPORT256 | flat_land | 66564 | FAIL | 0.885809 | 0.201794 | x/128, x/160, y/128, y/160 | 250648 | 0.110723 | 0.623802 | 8.84551 | 18 | 18 | 0 | 0 | 18 | 18 | FAIL | 0.0599357 | 8.17425 | 0 | 0 |
| B2_SUPPORT256 | historical_positive_extreme | 66564 | FAIL | 0.185185 | 0.00608918 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 250648 | 0.138791 | 0.555353 | 9.94267 | 6 | 6 | 0 | 0 | 6 | 6 | FAIL | 0.384373 | 7.68 | 0 | 0 |
| B2_SUPPORT256 | historical_south_edge_boundary | 66564 | FAIL | 10.9825 | 3.2883 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 250648 | 1.05021 | 5.63555 | 62.4829 | 41 | 41 | 2 | 2 | 39 | 39 | FAIL | 1.00332 | 42.3945 | 0 | 0 |
| B2_SUPPORT256 | historical_south_edge_interior | 33282 | FAIL | 2.64852 | 1.17854 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 92236 | 0.752016 | 3.85568 | 36.5376 | 39 | 39 | 0 | 0 | 39 | 39 | FAIL | 1.011 | 31.5469 | 0 | 0 |
| B2_SUPPORT256 | moderate_slope | 66564 | FAIL | 1.85499 | 0.530603 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 250648 | 0.162565 | 0.945489 | 4.41084 | 58 | 58 | 1 | 1 | 57 | 57 | FAIL | 0.280383 | 4.73062 | 0 | 0 |
| B2_SUPPORT256 | multichunk_control | 515285 | FAIL | 2.57588 | 0.171041 | — | 2362645 | 0.227851 | 1.26312 | 15.696 | 483 | 483 | 124 | 124 | 359 | 359 | FAIL | 0.45732 | 11.0421 | 0 | 0 |
| B2_SUPPORT256 | ocean_core | 66564 | FAIL | 0.297514 | 0.0525079 | — | 250648 | 0.0382494 | 0.162837 | 5.23227 | 0 | 0 | 0 | 0 | 0 | 0 | PASS | 0.0189744 | 3.67118 | 0 | 0 |
| B2_SUPPORT256 | steep_rough | 66822 | FAIL | 5.48339 | 1.34669 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 251876 | 0.41174 | 2.02798 | 32.1916 | 58 | 58 | 6 | 6 | 52 | 52 | FAIL | 1.0604 | 22.1132 | 0 | 0 |
| B2_SUPPORT256 | valley_like | 66564 | FAIL | 1.05962 | 0.246474 | x/128, x/160, x/32, x/16, y/128, y/160, y/32, y/16 | 250648 | 0.123778 | 0.539187 | 10.3608 | 68 | 68 | 3 | 3 | 65 | 65 | FAIL | 0.194239 | 10.7714 | 0 | 0 |

## 20. Estrutura

Mudança absoluta média contra B0, com peso igual por ROI.

| Candidato | slope | roughness | curvature | local_relief_3x3 |
| --- | --- | --- | --- | --- |
| C0_CURRENT | 1.09284 | 0.107408 | 0.00575057 | 0.516247 |
| A1_CORE96 | 1.06127 | 0.101975 | 0.00540445 | 0.495296 |
| A2_CORE64 | 1.04379 | 0.0995807 | 0.00521952 | 0.484093 |
| B1_SUPPORT192 | 1.10777 | 0.105404 | 0.00581198 | 0.528621 |
| B2_SUPPORT256 | 1.13514 | 0.108523 | 0.00600344 | 0.548226 |

## 21. Residual

Os JSONs por ROI incluem média, média absoluta, desvio padrão, extremos, p01/p05/p50/p95/p99 e excedências absolutas de 0,25/0,5/1/2/5/10/50 m.

| Candidato | Média absoluta (m) |
| --- | --- |
| C0_CURRENT | 0.455471 |
| A1_CORE96 | 0.432393 |
| A2_CORE64 | 0.42229 |
| B1_SUPPORT192 | 0.474893 |
| B2_SUPPORT256 | 0.496661 |

## 22. Custo

A seleção usa a razão geométrica exata de R0. Os forwards são descritivos e incluem a repetição de determinismo em ocean_core.

| Candidato | Custo/C0 | Forwards |
| --- | --- | --- |
| C0_CURRENT | 1 | 0 |
| A1_CORE96 | 16/9 | 141 |
| A2_CORE64 | 4 | 375 |
| B1_SUPPORT192 | 36/25 | 126 |
| B2_SUPPORT256 | 64/25 | 126 |

## 23. Elegibilidade

| Candidato | F PASS | E PASS | Técnica | Guarda hidro | Não finitos | NoData | Determinismo | Δ máx (m) | Elegível |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C0_CURRENT | 0 | 1 | True | True | 0 | 0 | PASS | 0 | False |
| A1_CORE96 | 0 | 1 | True | True | 0 | 0 | PASS | 0 | False |
| A2_CORE64 | 0 | 1 | True | True | 0 | 0 | PASS | 0 | False |
| B1_SUPPORT192 | 0 | 1 | True | True | 0 | 0 | PASS | 0 | False |
| B2_SUPPORT256 | 0 | 1 | True | False | 0 | 0 | PASS | 0 | False |

## 24. Seleção lexicográfica

Elegíveis `[]`. Selecionado `None`. O [recibo de seleção](../outputs/diagnostics/S02-I16A-R1-tile-context-remediation-evaluation/run02/selection_receipt.json) vincula os cinco resultados e a comparação aplicável. A elegibilidade exige Gate F 9/9 e os quatro limites hidrológicos simultaneamente.

## 25. Famílias A e B

A, com suporte 160 e core menor, obteve A1_CORE96 0/9, A2_CORE64 0/9. B, com core 128 e suporte maior, obteve B1_SUPPORT192 0/9, B2_SUPPORT256 0/9. A1 e B1 têm a mesma margem de 32 px com diferentes combinações de suporte e stride. A1 reduziu o máximo macro de costura nos limites próprios de 2,648 para 0,303 m/px. Nos limites fixos C0, porém, seu score subiu para 2,753 m/px. B2 obteve o menor p95 médio de overlap, de 1,734 m frente a 3,383 m em C0, mas ultrapassou os dois limites hidrológicos totais (771 contra 757).

| Candidato | Métrica | Δ absoluto vs C0 | Δ relativo vs C0 |
| --- | --- | --- | --- |
| A1_CORE96 | EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC | -2.34576 | -0.885741 |
| A1_CORE96 | MEAN_OVERLAP_MEAN_ABS_DIFF | -0.264822 | -0.31918 |
| A1_CORE96 | MEAN_OVERLAP_P95_ABS_DIFF | -0.527957 | -0.156055 |
| A1_CORE96 | TOTAL_NEW_ROBUST_PITS | -16 | -0.0211361 |
| A1_CORE96 | TOTAL_ROBUST_DOWNSLOPE_LOSSES | -16 | -0.0211361 |
| A1_CORE96 | INTERIOR_NEW_ROBUST_PITS | -1 | -0.00675676 |
| A1_CORE96 | INTERIOR_ROBUST_DOWNSLOPE_LOSSES | -1 | -0.00675676 |
| A1_CORE96 | RESIDUAL_MEAN_ABS_M | -0.0230782 | -0.050669 |
| A1_CORE96 | relative_cost_vs_C0 | 0.777778 | 0.777778 |
| A2_CORE64 | EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC | 0.186868 | 0.07056 |
| A2_CORE64 | MEAN_OVERLAP_MEAN_ABS_DIFF | -0.312565 | -0.376724 |
| A2_CORE64 | MEAN_OVERLAP_P95_ABS_DIFF | -0.749579 | -0.221563 |
| A2_CORE64 | TOTAL_NEW_ROBUST_PITS | -33 | -0.0435931 |
| A2_CORE64 | TOTAL_ROBUST_DOWNSLOPE_LOSSES | -33 | -0.0435931 |
| A2_CORE64 | INTERIOR_NEW_ROBUST_PITS | -11 | -0.0743243 |
| A2_CORE64 | INTERIOR_ROBUST_DOWNSLOPE_LOSSES | -11 | -0.0743243 |
| A2_CORE64 | RESIDUAL_MEAN_ABS_M | -0.0331805 | -0.0728489 |
| A2_CORE64 | relative_cost_vs_C0 | 3 | 3 |
| B1_SUPPORT192 | EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC | 0.185063 | 0.0698784 |
| B1_SUPPORT192 | MEAN_OVERLAP_MEAN_ABS_DIFF | -0.310819 | -0.374619 |
| B1_SUPPORT192 | MEAN_OVERLAP_P95_ABS_DIFF | -0.781949 | -0.231131 |
| B1_SUPPORT192 | TOTAL_NEW_ROBUST_PITS | -1 | -0.001321 |
| B1_SUPPORT192 | TOTAL_ROBUST_DOWNSLOPE_LOSSES | -1 | -0.001321 |
| B1_SUPPORT192 | INTERIOR_NEW_ROBUST_PITS | -5 | -0.0337838 |
| B1_SUPPORT192 | INTERIOR_ROBUST_DOWNSLOPE_LOSSES | -5 | -0.0337838 |
| B1_SUPPORT192 | RESIDUAL_MEAN_ABS_M | 0.0194217 | 0.0426409 |
| B1_SUPPORT192 | relative_cost_vs_C0 | 0.44 | 0.44 |
| B2_SUPPORT256 | EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC | 0.237569 | 0.0897042 |
| B2_SUPPORT256 | MEAN_OVERLAP_MEAN_ABS_DIFF | -0.494591 | -0.596113 |
| B2_SUPPORT256 | MEAN_OVERLAP_P95_ABS_DIFF | -1.64881 | -0.48736 |
| B2_SUPPORT256 | TOTAL_NEW_ROBUST_PITS | 14 | 0.0184941 |
| B2_SUPPORT256 | TOTAL_ROBUST_DOWNSLOPE_LOSSES | 14 | 0.0184941 |
| B2_SUPPORT256 | INTERIOR_NEW_ROBUST_PITS | -12 | -0.0810811 |
| B2_SUPPORT256 | INTERIOR_ROBUST_DOWNSLOPE_LOSSES | -12 | -0.0810811 |
| B2_SUPPORT256 | RESIDUAL_MEAN_ABS_M | 0.0411899 | 0.0904338 |
| B2_SUPPORT256 | relative_cost_vs_C0 | 1.56 | 1.56 |

## 26. Resposta H2

`H2_REMEDIATION_RESPONSE=NOT_SUPPORTED`. A regra descritiva do recibo prévio usa ganho de passes e, para suporte completo, reduções maiores que 2q no macro fixo C0 e no p95 médio de overlap em um candidato elegível. Os quatro tratamentos reduziram a discordância bruta no p95 médio, mas elevaram o score de costura nos limites fixos e mantiveram zero passes no Gate F. As falhas periódicas permaneceram em sete ROIs e 52 modos para cada geometria.

| Candidato | Ganho de passes | Queda costura C0 | Queda p95 overlap |
| --- | --- | --- | --- |
| A1_CORE96 | 0 | -0.104691 | 0.527957 |
| A2_CORE64 | 0 | -0.186868 | 0.749579 |
| B1_SUPPORT192 | 0 | -0.185063 | 0.781949 |
| B2_SUPPORT256 | 0 | -0.237569 | 1.64881 |

## 27. Estado remanescente H3

`INTRINSIC_RESIDUAL_GEOMORPHOLOGY_REMAINS=true`. O Gate E fica separado do guardrail de não piora.

## 28. I15 e referências

I15 fechado para predições e alvos, com zero forwards. Referências PEC cegas, sem leitura de bandas.

## 29. Produção

Checkpoint, produção e helpers históricos preservados. Zero passos de otimizador. I16B e I16C permanecem bloqueados.

## 30. Validação

Ruff, formatação, git diff e 165 testes passaram antes da tentativa. O teste de regressão exercita o buffer escalar de BatchNorm e a distinção de shape entre um escalar e um vetor unitário. A verificação do resultado usa apenas recibos e hashes.

## 31. Limitações

Stride 64 pode deixar o agrupamento Gate F sem suporte a mais de 32 px. Os estados indisponíveis e as comparações individuais foram preservados. O conjunto de pares de overlap varia com a geometria. O determinismo real foi repetido em ocean_core. O custo é geométrico.

## 32. Decisão

`I16A_R1_STATUS=PASS`. `TILE_CONTEXT_REMEDIATION_DECISION=NO_ACCEPTABLE_CANDIDATE`.

`TILE_CONTEXT_REMEDIATION_RESULT_SHA256=f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa`

[Decisão](../outputs/diagnostics/S02-I16A-R1-tile-context-remediation-evaluation/run02/decision.json) · [Manifesto](../outputs/diagnostics/S02-I16A-R1-tile-context-remediation-evaluation/run02/result_manifest.json)

## 33. Próxima etapa

`NEXT_STAGE=S02_I16A_TILE_CONTEXT_REMEDIATION_REDESIGN`.
