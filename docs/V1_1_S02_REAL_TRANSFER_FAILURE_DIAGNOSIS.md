# S02-I16A-DIAG — Diagnóstico da falha de transferência real

## 1. Objetivo

Explicar a falha técnica de 30→10 m com controles sobre escala, contexto de tile, efeito geomorfológico do residual, distribuição de entrada e composição do adapter.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`. HEAD e referência local de origin em `d789909305bb9a2803cd5fc5cb2fb4df2f55e784`. Parent de I16A em `6eb279e20443618d338adeb5fa10d332dc0abb82`.

| Checkpoint | SHA-256 |
| --- | --- |
| M2 | `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f` |
| M1 | `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e` |
| LEGACY | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |

## 3. Falha de I16A

`I16A_STATUS=FAIL` e `TRANSFER_STATUS=REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID`. O M2 falhou no Gate F em 9/9 ROIs e no Gate E em 8/9, com 757 novas depressões robustas e 757 perdas de descida. A contagem de valores válidos não finitos e de divergências de NoData foi zero. O controle de determinismo de I16A passou.

## 4. Hipóteses

As hipóteses foram avaliadas separadamente. H1 trata da extrapolação entre escalas, H2 da dependência da posição no tile, H3 da formação de depressões no interior, H4 das distribuições de entrada e H5 da composição ou do adapter. O pré-registro fixa as regras quantitativas, duas fases, cinco doses, distância de 32 px e limite de memória para a inferência monolítica.

## 5. Autenticação de artefatos

O pré-voo conferiu 301 recibos, incluindo o selo de I16A e seus 188 arquivos, os três checkpoints, o mosaico Fathom, a janela nativa histórica, os arrays TRAIN/DEV de 43 shards e 16 bandas Sentinel originais em cache. A execução reutilizou B0, SR, resíduos efetivos, entradas e os tiles brutos de M1/M2. O residual fundido sem rejeição foi reconstruído a partir dos tiles preservados. I15 serviu como documentação histórica.

Os JSONs por ROI, `domain.json`, `adapter_contract.json`, `preregistration.json`, `decision.json` e o selo estão em `outputs/diagnostics/S02-I16A-transfer-failure-diagnosis/run01/`. Arrays e mapas estão em `D:/teste_fathom_SR/S02-I16A-DIAG/run01/`.

## 6. Controle 90→30 na mesma geografia

T30 usa pixels nativos da fonte Fathom com escala física aplicada uma vez. As janelas alinham o canto superior esquerdo à malha D3 global. L90 usa a média estrita 9/9 de I08 e B30 usa a reconstrução bilinear com suporte estrito. A malha nominal 90→30 tem passos projetados de aproximadamente 96,403→32,134 m em EPSG:3857. As quatro bandas da mesma cena I16A foram reprojetadas para T30 pelo operador I09. Para a cena ausente do cache, a leitura recuperou as quatro bandas do item congelado. Os resultados completos incluem os erros de inclinação, rugosidade, curvatura e relevo local, além dos diagnósticos de borda.

MAE e RMSE estão em metros. A melhora relativa fica indefinida em `ocean_core`, onde B30 coincide com T30. A última coluna mostra o componente de periodicidade do diagnóstico no controle.

| ROI | MAE B30 | MAE M2 | RMSE B30 | RMSE M2 | Melhora % | Gate E | Periodicidade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0 | 0.06771 | 0 | 0.2102 | — | PASS | FAIL |
| flat_land | 0.1085 | 0.2529 | 0.1852 | 0.5405 | -133 | FAIL | FAIL |
| moderate_slope | 1.7 | 1.603 | 2.221 | 2.136 | 5.702 | FAIL | FAIL |
| steep_rough | 5.398 | 4.798 | 7.843 | 6.937 | 11.13 | FAIL | FAIL |
| valley_like | 2.003 | 2.011 | 3.075 | 3.077 | -0.4106 | FAIL | FAIL |
| historical_positive_extreme | 1.998 | 1.937 | 4.197 | 4.139 | 3.049 | PASS | FAIL |
| historical_south_edge_interior | 2.454 | 2.734 | 3.446 | 3.799 | -11.42 | FAIL | FAIL |
| historical_south_edge_boundary | 2.342 | 2.467 | 3.4 | 3.561 | -5.338 | FAIL | FAIL |
| multichunk_control | 2.419 | 2.136 | 3.646 | 3.272 | 11.69 | FAIL | FAIL |
| Macro, peso igual | 2.047 | 2.001 | 3.113 | 3.075 | -14.83 | — | — |

## 7. Contraste entre escalas

O MAE macro de 90→30 caiu de 2.046914 para 2.000739 m (2.26%). M2 venceu em 4/8 ROIs com erro inicial positivo. A média das melhoras relativas por ROI foi −14,83%, influenciada pela piora percentual em `flat_land`, onde o erro inicial era pequeno. O contraste sustenta H1 parcialmente. T30 e L90 compartilham a fonte Fathom. O experimento de treinamento pressupunha que o operador aprendido no proxy seria utilizável em 30→10. I16A foi o primeiro teste real dessa extrapolação, com referência de 10 m reservada para I17.

## 8. Discordância entre tiles brutos

Comparamos o residual de cada par no mesmo pixel físico antes da fusão, no suporte DEM válido. A contagem inclui pares distintos de um mesmo pixel quando há sobreposição múltipla. As diferenças assinadas e absolutas, RMSE, p50/p90/p95/p99 e máximos ficam nos JSONs.

| ROI | Pares | MAE M2 (m) | p95 M2 (m) | Máx M2 (m) | p95 M1 (m) |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 35800 | 0.1388 | 0.5701 | 4.957 | 0.9593 |
| flat_land | 35800 | 0.4845 | 2.311 | 9.542 | 1.297 |
| moderate_slope | 35800 | 0.5244 | 1.58 | 6.65 | 1.858 |
| steep_rough | 36308 | 0.944 | 3.239 | 15.66 | 4.747 |
| valley_like | 35800 | 0.3527 | 1.615 | 8.767 | 1.844 |
| historical_positive_extreme | 35800 | 0.5146 | 2.986 | 11.93 | 2.157 |
| historical_south_edge_interior | 14236 | 1.818 | 7.475 | 22.57 | 6.978 |
| historical_south_edge_boundary | 35800 | 2.06 | 8.586 | 25.56 | 8.362 |
| multichunk_control | 315685 | 0.6307 | 2.086 | 11.51 | 1.897 |

## 9. Distância à borda do contexto

Em 8/9 ROIs, a discordância média do M2 a 0–3 px da borda de suporte mais próxima excedeu a de 8–15 px. `moderate_slope` foi a exceção. A sobreposição de 32 px limita a menor distância do par a 15 px. Os JSONs também reportam as distâncias de cada previsão às bordas do suporte e do core, com os cinco bins pré-registrados.

| ROI | 0–3 px | 4–7 px | 8–15 px | 16–31 px | ≥32 px |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0.2021 | 0.1685 | 0.01462 | — | — |
| flat_land | 0.8402 | 0.4392 | 0.03321 | — | — |
| moderate_slope | 0.4949 | 0.5785 | 0.5035 | — | — |
| steep_rough | 1.438 | 0.7009 | 0.5381 | — | — |
| valley_like | 0.5806 | 0.3055 | 0.08482 | — | — |
| historical_positive_extreme | 0.707 | 0.4605 | 0.3049 | — | — |
| historical_south_edge_interior | 2.566 | 1.01 | 1.502 | — | — |
| historical_south_edge_boundary | 3.27 | 1.33 | 1.193 | — | — |
| multichunk_control | 0.7165 | 0.7429 | 0.4502 | — | — |

## 10. Mudança de fase dos tiles

A origem deslocou +64 px nos dois eixos, preservando entrada, checkpoint, core128/halo16 e feather. A associação usa médias da curvatura discreta absoluta do residual nas faixas exclusivas de 3 px de cada fase e distância ≥32 px da outra fase e da borda externa. A interação exige reversão das duas associações. `flat_land` acompanhou o grid. `steep_rough` mudou de superfície sem demonstrar a mesma associação. A causalidade espacial de fase fica `PARTIAL_OR_WEAK` no conjunto. Os mapas de limites, anomalias e bandas exclusivas estão em `phase_shift_control.npz`.

| ROI | MAE (m) | RMSE (m) | Média (m) | p95 abs (m) | Máx abs (m) | Interação | Segue fase | Pits pós-shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flat_land | 0.04679 | 0.163 | 0.006643 | 0.1864 | 3.223 | 0.04237 | True | 22 |
| steep_rough | 0.3097 | 0.793 | -0.1029 | 1.039 | 12.41 | -0.2293 | ambiguous | 38 |

## 11. Controle monolítico

Uma forward por ROI, sem tiles internos, coube nas duas ROIs pré-definidas. Em `flat_land`, o score médio de borda caiu fortemente nos limites canônicos e parte das depressões persistiu. Em `ocean_core`, esse score subiu ligeiramente. A intervenção isolou a contribuição do contexto de tile em `flat_land`.

| ROI | Borda tiled | Borda monolítica | Redução (m/px) | Pits tiled | Pits monolíticos |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0.07327 | 0.07506 | -0.001792 | 0 | 0 |
| flat_land | 0.3967 | 0.2114 | 0.1852 | 20 | 17 |

## 12. Dose-resposta hidrológica

As superfícies `B0 + αP` usam o residual efetivo preservado e as cinco doses fixas. Cada célula da tabela é a soma sobre as nove ROIs. As médias por ROI são essas contagens divididas por nove. O crescimento monotônico também aparece no interior. Os JSONs guardam para cada ROI × dose os dois contadores, o Gate E, as mudanças estruturais, a amplitude residual e as métricas de borda.

| α | Pits | Downloss | Pits próximos | Downloss próximo | Pits interiores | Downloss interior |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.25 | 107 | 107 | 92 | 92 | 15 | 15 |
| 0.5 | 279 | 279 | 238 | 238 | 41 | 41 |
| 0.75 | 509 | 509 | 419 | 419 | 90 | 90 |
| 1 | 757 | 757 | 609 | 609 | 148 | 148 |

## 13. Interior e vizinhança de costuras

O interior fica a pelo menos 32 px de cada limite interno e do contorno externo. `NEAR_SEAM` é o complemento e inclui o contorno externo. Os JSONs separam também as faixas internas e externas, que podem se intersectar. Na dose 1, 148/757 (19,55%) de cada tipo de evento ficaram no interior, em 5/8 ROIs terrestres. `multichunk_control` concentrou 136 dos 148 eventos interiores. Isso limita a generalização da magnitude e sustenta a presença do efeito em vários terrenos.

| ROI | Pits próximos | Pits interiores | Downloss próximo | Downloss interior | Interior % | Dens. interior | Dens. próximo |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0 | 0 | 0 | 0 | 0 | — | — |
| flat_land | 20 | 0 | 20 | 0 | 0 | 0 | 0.002039 |
| moderate_slope | 53 | 1 | 53 | 1 | 1.852 | 6.854e-05 | 0.001317 |
| steep_rough | 45 | 7 | 45 | 7 | 13.46 | 0.0004654 | 0.001024 |
| valley_like | 49 | 2 | 49 | 2 | 3.922 | 0.0001835 | 0.001506 |
| historical_positive_extreme | 6 | 0 | 6 | 0 | 0 | 0 | 0.0003057 |
| historical_south_edge_interior | 31 | 0 | 31 | 0 | 0 | 0 | 0.001475 |
| historical_south_edge_boundary | 42 | 2 | 42 | 2 | 4.545 | 0.0001355 | 0.001011 |
| multichunk_control | 363 | 136 | 363 | 136 | 27.25 | 0.001196 | 0.001134 |

## 14. Mudança de distribuição das entradas

TRAIN e DEV usam a união única dos suportes 160 dos patches congelados. REAL agrega as observações das ROIs, com possível repetição geográfica entre ROIs. Os seis canais contínuos usam pixels válidos e a normalização TRAIN congelada. A máscara usa todos os pixels dos suportes. As caudas são frações de observações.

| População | Canal | Média | DP | p01 | p05 | p50 | p95 | p99 | Min | Máx | \|z\| > 3 | \|z\| > 5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TRAIN | B | 5.725e-09 | 1 | -1.401 | -1.401 | 0.2963 | 1.397 | 1.65 | -1.404 | 2.248 | 0 | 0 |
| TRAIN | Red | -1.168e-08 | 1 | -0.4115 | -0.4115 | -0.2662 | 1.202 | 4.715 | -0.4115 | 25.02 | 0.01659 | 0.009231 |
| TRAIN | Green | 8.734e-09 | 1 | -0.4813 | -0.4813 | -0.2081 | 1.04 | 4.696 | -0.4813 | 26.14 | 0.0161 | 0.009191 |
| TRAIN | Blue | -2.572e-10 | 1 | -0.3735 | -0.3735 | -0.2146 | 0.7815 | 4.911 | -0.3735 | 28.46 | 0.01637 | 0.009777 |
| TRAIN | NIR | -4.189e-09 | 1 | -0.8426 | -0.8426 | -0.7934 | 1.556 | 2.647 | -0.8426 | 9.79 | 0.007042 | 0.0009868 |
| TRAIN | NDVI | 1.36e-08 | 1 | -1.868 | -1.004 | -0.7774 | 1.424 | 1.473 | -3.249 | 1.695 | 3.992e-05 | 0 |
| TRAIN | mask | 1 | 0 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0 | 0 |
| DEV | B | 0.03127 | 1.026 | -1.401 | -1.401 | 0.4821 | 1.308 | 1.485 | -1.403 | 1.995 | 0 | 0 |
| DEV | Red | 0.2145 | 0.9366 | -0.4115 | -0.4115 | -0.07904 | 1.396 | 4.586 | -0.4115 | 24.88 | 0.01794 | 0.008604 |
| DEV | Green | 0.2575 | 0.9039 | -0.4813 | -0.4813 | 0.01856 | 1.208 | 4.577 | -0.4813 | 25.87 | 0.01744 | 0.008583 |
| DEV | Blue | 0.2034 | 0.9187 | -0.3735 | -0.3735 | 0.01534 | 1.021 | 4.778 | -0.3735 | 27.99 | 0.01773 | 0.009275 |
| DEV | NIR | 0.5375 | 0.8481 | -0.8426 | -0.8426 | 0.6763 | 1.678 | 2.714 | -0.8426 | 9.757 | 0.007292 | 0.0009648 |
| DEV | NDVI | 0.5902 | 0.9524 | -2.239 | -0.9741 | 1.041 | 1.458 | 1.501 | -2.742 | 1.638 | 0 | 0 |
| DEV | mask | 1 | 0 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0 | 0 |
| REAL | B | 0.03197 | 1.122 | -1.401 | -1.401 | 0.09613 | 2.438 | 2.629 | -1.401 | 2.907 | 0 | 0 |
| REAL | Red | 0.2909 | 1.457 | -0.4115 | -0.4115 | -0.1133 | 2.497 | 7.748 | -0.4115 | 16.03 | 0.0436 | 0.02642 |
| REAL | Green | 0.3044 | 1.447 | -0.4813 | -0.4813 | -0.007155 | 2.483 | 7.724 | -0.4813 | 16.11 | 0.04358 | 0.02628 |
| REAL | Blue | 0.3085 | 1.498 | -0.3735 | -0.3735 | -0.03712 | 2.537 | 8.168 | -0.3735 | 18.65 | 0.04456 | 0.02805 |
| REAL | NIR | 0.3238 | 1.118 | -0.8426 | -0.8426 | 0.4769 | 2.108 | 3.677 | -0.8426 | 8.192 | 0.01969 | 0.001899 |
| REAL | NDVI | 0.2011 | 0.9895 | -1.818 | -0.95 | 0.297 | 1.419 | 1.481 | -2.855 | 1.695 | 0 | 0 |
| REAL | mask | 0.9978 | 0.04712 | 1 | 1 | 1 | 1 | 1 | 0 | 1 | 0 | 0 |

## 15. Escala espacial do canal DEM

O canal B em unidades normalizadas descreve amplitude. Os descritores abaixo usam o B físico e a geometria métrica local. O relevo 3×3 usa um suporte físico menor na malha real de 10 m. A rugosidade usa o operador de terreno histórico em janelas físicas. As diferenças combinam geografia, construção do B e espaçamento.

| População | Descritor | Média | p50 | p95 | p99 |
| --- | --- | --- | --- | --- | --- |
| TRAIN | slope | 8.077 | 5.94 | 24.12 | 32.05 |
| TRAIN | roughness | 10.01 | 7.589 | 28.88 | 39.71 |
| TRAIN | curvature | 7.004e-07 | 0 | 0.005455 | 0.01289 |
| TRAIN | local_relief_3x3 | 10.78 | 7.81 | 32.56 | 45.76 |
| DEV | slope | 6.721 | 4.94 | 21 | 29.05 |
| DEV | roughness | 8.31 | 6.256 | 25.28 | 35.17 |
| DEV | curvature | 8.274e-07 | 0 | 0.004611 | 0.01057 |
| DEV | local_relief_3x3 | 8.87 | 6.45 | 27.8 | 40.27 |
| REAL | slope | 10.2 | 7.626 | 32 | 47.55 |
| REAL | roughness | 10.12 | 7.271 | 32.44 | 51.45 |
| REAL | curvature | -1.846e-05 | 0 | 0.01116 | 0.03023 |
| REAL | local_relief_3x3 | 4.295 | 3.003 | 13.93 | 24.41 |

## 16. Mudança espectral

`SPECTRAL_DOMAIN_SHIFT=WEAK`. Na distância máxima de p01/p05/p50/p95/p99 ao TRAIN, REAL excedeu DEV em Red, Green e Blue. Em NIR e NDVI a distância foi menor que DEV. O padrão sustenta parcialmente H4. Este desenho mede deslocamento de distribuição e não isola sua contribuição causal.

| Canal | TRAIN→DEV (z) | TRAIN→REAL (z) |
| --- | --- | --- |
| B | 0.1858 | 1.041 |
| Red | 0.1942 | 3.033 |
| Green | 0.2266 | 3.028 |
| Blue | 0.2396 | 3.257 |
| NIR | 1.47 | 1.27 |
| NDVI | 1.818 | 1.074 |

## 17. Canal 7

Fração válida TRAIN 1.00000000, DEV 1.00000000 e REAL 0.99777491. Só `multichunk_control` tinha pixels inválidos (2263). Nessa ROI a distância mediana dos novos pits ao pixel inválido mais próximo foi 98.00 px, com mínimo de 3.00 px. A máscara é binária e passa sem padronização. A proximidade é descritiva.

## 18. Auditoria do adapter

As nove ROIs passaram. O B_real recomposto a partir do raster autenticado coincidiu com B0. A auditoria comparou máscara, reflectâncias, NDVI e normalização com os caches, recuperou a escala normalizada dos tiles preservados e conferiu uma fusão cosseno independente contra a histórica. A cadeia verificada foi `raw → /100 → round2 → bilinear → normalização TRAIN → residual_norm × TARGET_SCALE_M → fusão com guarda ±50 m → B_real + P`. Os digests e máximos estão em cada JSON de ROI. As comparações suplementares conferiram o vínculo B0–canal 1 em cada ROI e registraram amostras da escala do raster. A saída normalizada do forward original está representada pelos tiles em metros e pela identidade de escala float32 reversível. A revisão do código histórico autenticado sustenta essa etapa.

Rejeições M2 nos tiles e finalizador somaram 0 e 0. A guarda de amplitude não explica a falha observada.

## 19. Contrato proxy e real

| Operação | TRAIN/DEV | I15 histórico | I16A real | Comparação |
| --- | --- | --- | --- | --- |
| Source spacing | ~90 m from strict D3 | ~90 m from strict D3 | Native ~30 m | DIFFERENT |
| Target spacing | ~30 m DEM grid | ~30 m DEM grid | 10 m EPSG:3857 | DIFFERENT |
| Factor | Exact D3 lattice | Exact D3 lattice | Nominal ×3, native affine to fixed 10 m | ANALOGOUS |
| B construction | Bilinear from D3 with strict support | Same frozen strict support | Bilinear from native DEM, nearest validity | ANALOGOUS |
| Spectral grid | Bilinear onto proxy target | Bilinear onto proxy target | Bilinear onto 10 m grid | ANALOGOUS |
| Normalization | Frozen I09 TRAIN mean/std | Same | Same | IDENTICAL |
| Target semantics | Measured T30−B30 | Measured T30−B30 | 10 m prediction over B_real, target blind | DIFFERENT |
| Residual composition | B + residual in metres | B + residual in metres | B + residual in metres, ±50 m safety | ANALOGOUS |
| Mask | DEM flag, strict proxy validity for continuous inputs | Same | Warped DEM flag also gates continuous inputs | ANALOGOUS |
| Tile geometry | 160 support / 128 supervised core | 160 support / 128 scored core | 160 max support / 128 core, clipped exteriors | ANALOGOUS |
| Halo/context | 16 halo, full support | 16 halo, full support | 16 halo where available, halo outputs merged | DIFFERENT |
| Stitching | None, per-patch core loss | None, per-patch core scoring | Cosine feather across supports | DIFFERENT |

## 20. Co-registro Sentinel

As quatro bandas em cada uma das nove ROIs usaram CRS, affine, shape e centros coincidentes com B_real, conforme os recibos de warp. A equivalência subpixel nos cantos foi conferida numericamente. Esse teste cobre registro lógico e resampling, com registro óptico absoluto fora do seu alcance.

| ROI | Máx offset lógico (px) | Resampling |
| --- | --- | --- |
| ocean_core | 0 | bilinear |
| flat_land | 0 | bilinear |
| moderate_slope | 0 | bilinear |
| steep_rough | 0 | bilinear |
| valley_like | 0 | bilinear |
| historical_positive_extreme | 0 | bilinear |
| historical_south_edge_interior | 0 | bilinear |
| historical_south_edge_boundary | 0 | bilinear |
| multichunk_control | 0 | bilinear |

## 21. Espectro espacial do residual

A PSD usa transectos inteiramente válidos nos dois eixos, com remoção de tendência linear e janela Hann. Os JSONs guardam energia por banda, PSD dos bins mais próximos de 16, 32, 128 e 160 px, e energia de períodos ≤4 px. `GRID_LOCKED_ENERGY_RATIO` divide a energia dos bins não DC únicos pelo total da vizinhança de ±2 bins. Em dimensões curtas, períodos diferentes podem ocupar o mesmo bin. A tabela resume a média descritiva dos eixos com suporte para cada ROI e modelo.

| ROI | Grid M1 | Grid M2 | Grid LEGACY | Alta freq. M1 | Alta freq. M2 | Alta freq. LEGACY |
| --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0.1638 | 0.2104 | 0.2714 | 0.1204 | 0.2167 | 0.2123 |
| flat_land | 0.2614 | 0.2603 | 0.2832 | 0.0566 | 0.1244 | 0.2791 |
| moderate_slope | 0.2667 | 0.2505 | 0.3345 | 0.04953 | 0.05003 | 0.31 |
| steep_rough | 0.2585 | 0.2589 | 0.2883 | 0.009213 | 0.0169 | 0.2368 |
| valley_like | 0.2219 | 0.2792 | 0.2806 | 0.03477 | 0.02141 | 0.2813 |
| historical_positive_extreme | 0.2657 | 0.2728 | 0.2523 | 0.01076 | 0.01975 | 0.258 |
| historical_south_edge_interior | 0.2804 | 0.3733 | 0.4318 | 0.01598 | 0.03802 | 0.2431 |
| historical_south_edge_boundary | 0.2493 | 0.2891 | 0.309 | 0.01784 | 0.04052 | 0.2664 |
| multichunk_control | — | — | — | — | — | — |

## 22. Tiles brutos e fusão

O mosaico de cores sem feather mede a assinatura pré-fusão. A sobreposição já revela discordância antes da fusão. Em algumas ROIs o feather reduziu o score na borda canônica e em outras o aumentou. A energia se pode deslocar para dentro da faixa de sobreposição. A coluna efetiva usa SR−B0, e a fusão com ou sem guarda foi igual para M2 dentro da precisão numérica. Isso separa dependência do contexto de um erro algébrico na fusão.

| ROI | Core bruto (m/px) | Fundido (m/px) | Efetivo (m/px) |
| --- | --- | --- | --- |
| ocean_core | 0.03151 | 0.07327 | 0.07327 |
| flat_land | 0.1387 | 0.3967 | 0.3967 |
| moderate_slope | 0.6611 | 0.4646 | 0.4646 |
| steep_rough | 1.221 | 1.148 | 1.148 |
| valley_like | 0.2242 | 0.2633 | 0.2633 |
| historical_positive_extreme | 0 | 0 | 0 |
| historical_south_edge_interior | 1.209 | 1.452 | 1.452 |
| historical_south_edge_boundary | 3.094 | 3.171 | 3.171 |
| multichunk_control | 0.6286 | 0.5521 | 0.5521 |

## 23. M1

M1 também exibe discordância entre predições brutas para os mesmos pixels. A seção 8 compara p95 e os JSONs preservam o perfil completo. Isso dá evidência descritiva de comportamento compartilhado por M1 e M2. Os controles de intervenção foram feitos com M2, portanto a equivalência causal entre os modelos permanece em aberto.

## 24. LEGACY

A amplitude abaixo é a média absoluta do residual em metros. Gates E/F e mudanças estruturais vêm de I16A. Os comparadores servem para contextualizar a falha.

| ROI | M1 (m) | M2 (m) | LEGACY (m) | Pits M1 | Pits M2 | Pits LEGACY |
| --- | --- | --- | --- | --- | --- | --- |
| ocean_core | 0.04583 | 0.02333 | 0.01264 | 0 | 0 | 0 |
| flat_land | 0.127 | 0.07931 | 0.01313 | 112 | 20 | 1 |
| moderate_slope | 0.7666 | 0.2618 | 0.01687 | 288 | 54 | 0 |
| steep_rough | 1.023 | 0.9586 | 0.01311 | 31 | 52 | 0 |
| valley_like | 0.2769 | 0.1824 | 0.013 | 161 | 51 | 0 |
| historical_positive_extreme | 0.3215 | 0.3804 | 0.01283 | 1 | 6 | 0 |
| historical_south_edge_interior | 1.111 | 0.9367 | 0.009282 | 22 | 31 | 0 |
| historical_south_edge_boundary | 0.8447 | 0.8342 | 0.008094 | 45 | 44 | 0 |
| multichunk_control | 0.4379 | 0.4426 | 0.01518 | 487 | 499 | 1 |

## 25. Matriz de hipóteses

| Hipótese | Evidência a favor | Evidência contrária ou limite | Status |
| --- | --- | --- | --- |
| H1 Escala | MAE e RMSE macro melhoraram em 90→30 | 4/8 vitórias, piora relativa média e erro novo no oceano | PARTIALLY_SUPPORTED |
| H2 Tile/contexto | Discordância 9/9, gradiente de borda 8/9 e redução monolítica em flat_land | Fase ambígua em steep_rough, efeito monolítico pequeno e de sinal contrário no oceano | SUPPORTED |
| H3 Geomorfologia do residual | 148 eventos interiores, 5/8 ROIs terrestres e sequência monotônica | 136 eventos interiores concentrados em multichunk_control e dependência de contexto ainda possível no interior | SUPPORTED |
| H4 Distribuição | B e três canais visíveis se afastaram de TRAIN mais que DEV | NIR e NDVI não excederam DEV. A comparação não é intervenção. | PARTIALLY_SUPPORTED |
| H5 Adapter/composição | Diferenças de máscara, malha e uso de halo são reais | Nove auditorias passaram, centros coincidentes e zero rejeição | NOT_SUPPORTED |

## 26. Interpretação causal

O mesmo pixel recebeu resíduos diferentes antes do feather. Alterar o contexto e o posicionamento dos tiles modificou a superfície com entrada e checkpoint fixos. O controle monolítico de `flat_land` reduz a assinatura de borda, enquanto a dose-resposta e os eventos interiores demonstram perturbação geomorfológica do residual. A relevância do contexto não implica que todos os eventos hidrológicos derivem de costuras.

## 27. Cegamento das referências

`REFERENCE_VALUES_BLINDED=true` e `REFERENCE_USED=false`. As bandas de referência PEC e os arrays I15 ficaram fechados. RMSE nesta etapa é contra T30 Fathom no controle diagnóstico. Os testes históricos do holdout usaram metadados, fixtures sintéticas e regras preservadas.

## 28. Isolamento de produção

`PRODUCTION_CHANGE=false`. Checkpoints, API, configurações, operadores e scripts históricos foram preservados. I16B e I16C seguem bloqueados. As superfícies de intervenção são diagnósticas, sem seleção de α, condicionamento hidrológico ou atualização de parâmetros. Nenhum commit ou push.

## 29. Validação

Ruff, formatação e `git diff --check` passaram. Na suíte pertinente, quatro testes históricos falharam porque três esperam os HEADs antigos das próprias etapas e um I15 exige ausência do marcador de consumo. A execução filtrada obteve 524 passes. Os testes novos cobrem autenticação, máscaras, D3, geometria, overlap, fase, dose, distribuição, adapter, PSD, classificação e verificação por recibos.

A execução fez 13 forwards no controle de escala, 18 de fase e 2 monolíticas. CPU determinística, `eval/no_grad`, zero passos de otimizador. `--verify` confere hashes, tamanhos, mtimes e o HEAD por leitura. O selo inclui o relatório, os arrays e os JSONs.

## 30. Limitações

T30 é derivado da mesma fonte que L90. Alterar a malha também altera o número de pixels, os footprints físicos e a fração de borda. O interior de 32 px separa células pelo grid, sem isolar todo o campo receptivo da rede. Houve intervenção de fase em duas ROIs e controle monolítico em duas. A PSD usa resolução finita e apenas transectos completos. A fonte remota ausente do cache teve seus arrays alinhados selados; o objeto COG completo não foi arquivado. A execução usou Python 3.12 do QGIS com os pacotes do ambiente do repositório porque o launcher da venv estava inacessível no sandbox. O SciPy encontrado nessa execução emitiu aviso de compatibilidade com NumPy ao carregar a transformação de distância, usada apenas na análise de proximidade a NoData.

## 31. Decisão

`I16A_DIAG_STATUS=PASS`. `I16A_STATUS=FAIL`.

- `PRIMARY_FAILURE_MECHANISM=TILE_CONTEXT`
- `SECONDARY_FAILURE_MECHANISM=INTRINSIC_RESIDUAL_GEOMORPHOLOGY`

## 32. Próxima etapa

`NEXT_STAGE=S02_I16A_TILE_CONTEXT_REMEDIATION_DESIGN`.
