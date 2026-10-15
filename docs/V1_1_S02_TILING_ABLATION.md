# S02-I04 — ablação controlada de tile stitching

## Decisão e alcance

**SELECTED_VARIANT = cosine_halo; PRODUCTION_CHANGE = true.** O default produtivo usa `COSINE_FEATHER`. O comparador `FEATHER` linear permanece explícito para backward compatibility e reprodução do baseline. A seleção foi automática, pelas regras registradas antes dos resultados, sem composite score.

O seam score macro caiu **0,0627636%**, de **0,025792087392** para **0,025775899357 m/pixel** (diferença −0,000016188035). O salto de derivada macro caiu de 0,062918624696 para 0,062909799103 m/pixel. **Cinco ROIs melhoraram e quatro regrediram ligeiramente**, dentro do envelope congelado. A melhora é pequena e descritiva; não demonstra relevância prática global. Não houve regressão severa, perda de validade ou mudança do interior final.

A reexecução com **756 novos forwards** confirmou exatamente o produto do remerge offline e o comparador congelado. Três passagens pareadas por estratégia/ROI produziram os mesmos arrays e COGs. O escopo executado vai dos **stacks I06 autenticados até o produto COG**: runner PyTorch, tiling, composição, chunk merge, repair e máscara reais. Sentinel/DEM/alinhamento não foram adquiridos ou recalculados; os tensores congelados foram reconstruídos com concordância exata dos overlaps. Não é benchmark de aquisição STAC nem de latência SaaS ponta a ponta.

**CLAIM_SCOPE = TECHNICAL_IMPROVEMENT_ONLY.** Nenhuma referência independente, treino, ajuste de modelo ou consumo de holdout. Acurácia altimétrica permanece NOT_ASSESSABLE, conforme I02/I03.

## Baseline e preservação

- Branch: `feature/hydrology-sr-v1.1`.
- HEAD documental inicial e final: `505f89b4435da331f3ae10bbedde66912b850e7a`.
- Baseline científico: `SR_BASELINE_S02_V1`, pipeline `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`; não redefinido pelo HEAD documental.
- Checkpoint SHA256: `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.
- `main`, `origin/main`, `v1.0.0^{}`: `dd292f0060d234f19fc1a9ac9302231aac763d01`.
- `origin/feature/hydrology-sr-v1.1`: HEAD documental inicial.
- Capturas I06 comparadas também aos hashes de preservação congelados na I01.

Manifests registram refs/origin, checkpoint, inputs e sidecars, arquivos rastreados, todos os artefatos S01/I01/I02/I03, scorecard/gates, configuração e identidade dos scripts. `delivery_validation.json` faz o rehash final, permitindo apenas o módulo produtivo de tiling e duas atualizações de assertions do default/metadata em testes; todos os dados e relatórios científicos anteriores permanecem byte a byte iguais.

## Hipótese e única intervenção

HYPOTHESIS_S02_I04: parte da descontinuidade espacial é induzida pela composição nas fronteiras de tiles e pode ser reduzida alterando somente TILE_OUTPUT_MERGE. Modelo/arquitetura/checkpoint, sete canais e ordem, DEM, Sentinel, NDVI, channel 7, normalização, grid, P_raw, tile/chunk geometry, threshold de 50 m, repair e NoData semantics ficaram fixos. Sem residual gain.

## CURRENT_STITCHING_CONTRACT e call graph real

```text
ChunkedRealPipelineExecutor.execute
  override de AOI ou um único chunk -> RealPipelineExecutor.execute
  multichunk -> planejamento WGS84 -> delegate.execute em cada expanded AOI
RealPipelineExecutor.execute
  stack -> TiledSuperResolutionRunner.predict
    TilePlanner.plan_for_input -> plan -> TileWindow
    _slice_model_input -> PyTorchModelRunner.predict -> P_raw
    _merge_tile_output(FEATHER baseline)
      -> _merge_feather_tile_output -> _axis_feather_weight
    _finalize_merge = sum(P_raw*w) / sum(w)
  finalize_residual_model_output
    source-invalid -> NoData; !finite(P) ou |P|>50 -> residual 0
    B + A_local -> Python round(2) -> CogExporter float32
multichunk: _mosaic_outputs
  _blend_chunk_with_feather -> _repair_mosaic_with_reference_dem
  -> _apply_original_dem_mask_to_mosaic -> numpy.round(float32,2)
  -> CogExporter
```

`TileWindow` distingue core não sobreposto e input expandido; a predição cobre todo o input, sem output padding adicional. Core/stride **128 px**; halo capturado **16 px** por lado; suporte interior **160×160 px**; overlap entre suportes adjacentes **32 px**. Cores finais são truncados e halos clipped ao grid. O default de halo do módulo é 32 px, mas **não foi usado neste corpus**. Os planos completos por ROI/chunk estão no contrato JSON.

FEATHER baseline é separável: eixo vale 1 em `[core_start,core_end)`; no halo esquerdo vale `(p-input_start)/(core_start-input_start-1)`; no direito `(input_end-1-p)/(input_end-core_end-1)`; halo de largura ≤1 tem peso 0. O peso 2D é o produto dos eixos. `counts` é soma float64 de pesos, não contagem inteira. Acumulação sequencial em ordem row-major; divisão explícita ao final; cobertura ausente lança erro antes da divisão.

As regiões externas pertencem ao core com peso 1, mesmo sem vizinho. Cobertura única continua normalizada; os JSONs registram histogramas de cobertura 1/2/4. A máscara source é aplicada após o merge e não participa dos pesos de tile. Todos os P_raw capturados são finitos.

Chunk size **10 arcmin**, halo **45 arcsec** por lado. Merge de chunk usa distância 2D mínima até a borda +1, máscara geométrica do expanded AOI, nearest para alturas e bilinear para pesos, média incremental float32. Mantém a política adaptativa near-zero nas bordas de 32 px, repair com DEM source significativo e reaplicação da máscara. **Esse algoritmo não mudou.**

## Variantes e pré-registro

Baseline + exatamente três variantes, geometria fixa; pesos não negativos, dependentes somente da geometria, com normalização explícita. Sem pesos por valor previsto, terreno, Sentinel ou erro observado.

1. `core_crop`: peso 1 no core e 0 nos halos; normalização explícita.
2. `distance_partition`: rampa separável ao longo do overlap completo de 2h; à esquerda `clip((p+0.5-input_start)/(2h),0,1)`; à direita simétrica. A rampa entra no core em h pixels; não existe rampa na borda externa.
3. `cosine_halo`: conserva plateau/core e geometria do baseline; para cada rampa linear t aplica **w(t)=(1−cos(πt))/2**. Derivada contínua zero nos endpoints; peso 2D `w_row*w_col`; divide pela soma dos pesos.

Fallback offline: se todos os pesos geométricos fossem zero mas houvesse output disponível, usar o primeiro disponível em ordem fixa, com peso 1. No corpus/produção não é necessário: cada pixel pertence a um core com peso 1, garantindo cobertura inclusive na borda externa. Nenhuma soma não normalizada ou ganho implícito é permitido.

A pré-inspeção descartou tratar o FEATHER atual como uma variante nova. `variant_definitions.json` foi escrito antes de qualquer candidata. A/D/E/F e quantum q=0,01 m vieram da I01. Regressão local de seam/first difference/bins ≤2q=0,02 m/pixel; segunda diferença ≤4q=0,04. Cada fronteira/ROI é reportada; perdas de suporte não podem virar PASS. Exigem-se redução estrita do macro seam e derivada macro não crescente. Nenhum efeito mínimo arbitrário adicional foi recalibrado após ranking.

A ordem é A → ausência de regressão local/B → seam → derivada → interior → D/E → água/NoData → compute. Se várias passassem, a ordem de simplicidade pré-registrada seria core_crop, distance_partition, cosine_halo. Apenas cosine_halo passou. A assinatura espectral usa o mesmo PSD da I01 e amplitude modal `sqrt(PSD/n)`, com envelope de aumento q; runtime >10% é guardrail operacional e não gate científico.

## Reprodução exata antes das variantes

**BASELINE_REMERGE_EXACT = true**, em todos os dez chunks das nove ROIs. P_raw e tensores autenticados por SHA256; input tensor também por hash lógico ao novo forward. `_merge_tile_output(FEATHER)` e `_finalize_merge` reproduziram P_candidate float64 exatamente. A composição produtiva reproduziu A_local, U, accepted/rejected e máscaras no NPZ float64/bool; o produto float32 exportado coincidiu exatamente. Não se iniciou variante antes da conferência de todas as ROIs.

Os stage TIFFs I06 serializam U local em float32; sua comparação usa exatamente essa conversão. A igualdade float64 é verificada separadamente contra o NPZ, sem tolerância. Na produção, a implementação escalar math.cos é conferida contra a fórmula NumPy offline com limite numérico 1e−12 m antes da composição; **todos os produtos finais coincidiram exatamente**.

## Resultados das três variantes

Macro: média igual das nove ROIs; dentro da ROI, média dos endpoints suportados por chunk/eixo. Não é média ponderada por tamanho nem intervalo de confiança de amostras independentes.

| Variante | Macro seam | Δ seam | Macro segunda diferença | Decisão |
|---|---:|---:|---:|---|
| core_crop | 0.028837896 | 0.003045809 | 0.066811036 | REJECT |
| distance_partition | 0.026020030 | 0.000227942 | 0.063307835 | REJECT |
| cosine_halo | 0.025775899 | -0.000016188 | 0.062909799 | PASS |

core_crop excedeu o limite de mean_abs da correção num estrato de valley_like e piorou os dois macros. distance_partition também piorou os dois macros. Os motivos completos estão em selected_variant.json; nenhuma tentativa foi omitida.

| ROI | Baseline seam | core_crop | distance_partition | cosine_halo | Δ cosine |
|---|---:|---:|---:|---:|---:|
| ocean_core | 0.025164483 | 0.031200446 | 0.025639780 | 0.025189260 | 0.000024777 |
| flat_land | 0.023779843 | 0.029151112 | 0.024341947 | 0.023740807 | -0.000039036 |
| moderate_slope | 0.029453406 | 0.031562575 | 0.029559968 | 0.029461463 | 0.000008057 |
| steep_rough | 0.012776408 | 0.015149078 | 0.012929004 | 0.012764083 | -0.000012324 |
| valley_like | 0.024452987 | 0.028863787 | 0.024999398 | 0.024482808 | 0.000029821 |
| historical_positive_extreme | 0.024826760 | 0.029506407 | 0.025422741 | 0.024814863 | -0.000011898 |
| historical_south_edge_interior | 0.043841030 | 0.044246709 | 0.043687774 | 0.043729542 | -0.000111488 |
| historical_south_edge_boundary | 0.036025818 | 0.036579956 | 0.035884737 | 0.035970732 | -0.000055086 |
| multichunk_control | 0.011808052 | 0.013280998 | 0.011714917 | 0.011829537 | 0.000021485 |

SEAM_SCORE da I01: `max(0,mean(abs(diff(residual))) at boundary −mean(abs(diff(residual))) distance>32px)`. Residual é C−B, com o mesmo suporte. A primeira diferença é a distribuição `at`; salto de derivada é `abs(r[c+1]−2r[c]+r[c−1])`. Os JSONs contêm estatísticas completas por ROI/eixo/chunk e cada fronteira, não apenas os macros.

| ROI | Derivada baseline | Derivada cosine | Δ derivada | A/B/D/E/F |
|---|---:|---:|---:|---|
| ocean_core | 0.065736433 | 0.065813953 | 0.000077519 | PASS |
| flat_land | 0.066054193 | 0.066025323 | -0.000028870 | PASS |
| moderate_slope | 0.068205841 | 0.068166215 | -0.000039626 | PASS |
| steep_rough | 0.071437626 | 0.071524250 | 0.000086624 | PASS |
| valley_like | 0.065616430 | 0.065655199 | 0.000038769 | PASS |
| historical_positive_extreme | 0.066318633 | 0.066328324 | 0.000009691 | PASS |
| historical_south_edge_interior | 0.068039059 | 0.067845544 | -0.000193515 | PASS |
| historical_south_edge_boundary | 0.088651790 | 0.088574077 | -0.000077713 | PASS |
| multichunk_control | 0.006207616 | 0.006255307 | 0.000047691 | PASS |

## Distribuições por distância e preservação do interior

A tabela mostra Δ da mean abs first difference, mesma média entre eixos/chunks suportados de cada ROI. Os JSONs fornecem n, percentis, min/max e cada fronteira. Nenhum bin excedeu a tolerância congelada; não se esconde a existência de aumentos abaixo da tolerância.

| ROI | at | 1–2 px | 3–16 px | 17–32 px | >32 px | max abs ΔC interior |
|---|---:|---:|---:|---:|---:|---:|
| ocean_core | 0.000029070 | 0.000085825 | -0.000305925 | -0.000007267 | 0.000004293 | 0.000000000 |
| flat_land | -0.000036175 | 0.000006204 | -0.000240017 | 0.000006421 | 0.000002861 | 0.000000000 |
| moderate_slope | 0.000011592 | 0.000031092 | -0.000385108 | 0.000008406 | 0.000003535 | 0.000000000 |
| steep_rough | 0.000064447 | -0.000003485 | -0.000408067 | 0.000003971 | 0.000004544 | 0.000000000 |
| valley_like | 0.000025498 | 0.000011073 | -0.000246200 | 0.000001700 | -0.000004323 | 0.000000000 |
| historical_positive_extreme | -0.000016319 | 0.000003900 | -0.000331203 | -0.000007963 | -0.000004422 | 0.000000000 |
| historical_south_edge_interior | -0.000116866 | 0.000054884 | -0.000605417 | 0.000004653 | -0.000005378 | 0.000000000 |
| historical_south_edge_boundary | -0.000044475 | 0.000033221 | -0.000458102 | 0.000005485 | 0.000010611 | 0.000000000 |
| multichunk_control | 0.000013973 | 0.000013005 | -0.000387165 | 0.000004412 | 0.000000580 | 0.000000000 |

**ΔC final a >32 px é exatamente 0 em todas as ROIs.** O P_candidate interior difere no máximo por arredondamento float64 da média normalizada (<1e−12 m), dentro de q. Para multichunk, a exclusão do stitching é a união das faixas ≤32 px de todos os chunks projetadas ao grid final; não se usa uma grade artificial de fronteiras iniciada no mosaico.

As tabelas secundárias completas C_candidate−B e candidate−baseline incluem mean, mean_abs, std, RMS de magnitude (não erro contra truth), P01/P05/P50/P95/P99, min/max/max_abs, frações positivas/negativas/zero. Há suportes separados para overlap/cobertura única, interior, borda externa e borda inválida; estratos nativos e suas classes ficam congelados.

| ROI | mean C−B | mean_abs C−B | RMS magnitude | max abs ΔC |
|---|---:|---:|---:|---:|
| ocean_core | 0.010902740 | 0.012641217 | 0.016485266 | 0.010000005 |
| flat_land | 0.011296862 | 0.013125556 | 0.016862485 | 0.010000229 |
| moderate_slope | 0.014862573 | 0.016871468 | 0.020049832 | 0.010009766 |
| steep_rough | 0.008130910 | 0.013110791 | 0.018880169 | 0.010009766 |
| valley_like | 0.011187213 | 0.012996758 | 0.016695980 | 0.010002136 |
| historical_positive_extreme | 0.011076260 | 0.012831193 | 0.016654015 | 0.010009766 |
| historical_south_edge_interior | -0.000303584 | 0.009281558 | 0.017899218 | 0.010009766 |
| historical_south_edge_boundary | -0.001484998 | 0.008094382 | 0.016404141 | 0.010009766 |
| multichunk_control | 0.014797246 | 0.015181644 | 0.016688665 | 0.020019531 |

## Geomorfologia — Gate D

Recalculados slope, aspect circular (ambos slopes≥2°), Laplaciano/curvature, roughness, local relief 3×3, gradient e TPI local/intermediária. Base física geodésica, mesmos stencils da I01. Não se interpreta mais rugosidade como melhoria. Profile/plan curvature permanecem indisponíveis.

Gate fora das regiões de stitching: gradient limitado por q×L1 das colunas da base inversa; slope por atan da norma desse limite; Laplaciano por q×L1 do stencil; roughness≤q; relief≤2q. TPI com std>q usa intervalo de numerador±2q/std±q; std≤q usa deslocamento não normalizado≤2q. Aspect não é gate primário. Suporte de cada métrica exige footprint completo fora de stitching; boxes grandes sem suporte são N/A, com n explícito.

| ROI | max abs Δslope fora (°) | Δcurvature fora | Δroughness fora (m) | Δrelief fora (m) | D |
|---|---:|---:|---:|---:|---|
| ocean_core | 0.000000000 | 0.000000000 | 0.000000001 | 0.000000000 | PASS |
| flat_land | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |
| moderate_slope | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |
| steep_rough | 0.000000000 | 0.000000000 | 0.000000001 | 0.000000000 | PASS |
| valley_like | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |
| historical_positive_extreme | 0.000000000 | 0.000000000 | 0.000024468 | 0.000000000 | PASS |
| historical_south_edge_interior | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |
| historical_south_edge_boundary | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |
| multichunk_control | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | PASS |

Diferenças no domínio inteiro e aspect mascarado estão nos JSONs; o gate de preservação se aplica fora do suporte que a hipótese intervém.

## Hidrologia — Gate E

Somente HYDROLOGIC_CONSISTENCY. Célula robusta: diferenças de altura baseline com todos os oito vizinhos fora de ±2q, stencil 3×3 válido comum. **Novos pits robustos=0 e perdas robustas de downslope=0** em todas as ROIs, também no suporte próximo ao stitching. Ambíguas são orçamento de trocas, nunca evidência positiva. Frações abaixo têm o denominador mostrado.

| ROI | n 3×3 | robustas | ambíguas | pits strict candidata | pits>q | downslope fraction | flat fraction |
|---|---:|---:|---:|---:|---:|---:|---:|
| ocean_core | 65536 | 3 | 65533 | 232 | 3 | 0.272232056 | 0.882186890 |
| flat_land | 65536 | 8968 | 56568 | 73 | 31 | 0.983383179 | 0.005081177 |
| moderate_slope | 65536 | 55125 | 10411 | 39 | 39 | 0.997940063 | 0.000045776 |
| steep_rough | 65792 | 59078 | 6714 | 5 | 5 | 0.999255229 | 0.000000000 |
| valley_like | 65536 | 43994 | 21542 | 158 | 147 | 0.991149902 | 0.000915527 |
| historical_positive_extreme | 65536 | 27012 | 38524 | 180 | 4 | 0.612854004 | 0.459030151 |
| historical_south_edge_interior | 32512 | 28631 | 3881 | 7 | 7 | 0.998585138 | 0.000061516 |
| historical_south_edge_boundary | 65536 | 57094 | 8442 | 16 | 16 | 0.998931885 | 0.000030518 |
| multichunk_control | 510765 | 438024 | 72741 | 259 | 243 | 0.998304504 | 0.000017621 |

Contagens/frações baseline e candidata, depths e ambiguidades constam nos JSONs. Nenhum claim de drainage accuracy, rede, conectividade ou volume.

## Água, zero e NoData

Gate A: zero new_nonfinite, invalid_to_valid_leak, valid_to_invalid_loss, diferença de CRS/transform/shape; três repetições exatas. ocean_core é o único proxy de água qualificado: mean_abs C=0,012641217220 m, abaixo do teto I01=0,022613123957 m. Nas outras ROIs water accuracy/behavior específico é NOT_ASSESSABLE por falta de máscara validada; zero válido é estrato separado, não água. Não existe nova regra z==0=>water.

O multichunk preserva os 2.263 pixels inválidos do mosaico e as máscaras source capturadas. Nenhuma elevação foi expandida para NoData. Repair foi executado com o algoritmo real e os mesmos inputs, sem mudar seus parâmetros.

## Frequência e multichunk — Gate F

PSD axial da I01: transectos completos, detrend linear, Hann, sem zero fill sobre NoData. Comparados bins mais próximos a 128 (stride), 160 (suporte), 32 (overlap) e 16 px (halo/feather). Não há redução uniforme em todos os bins; o maior aumento de amplitude modal é 0,000020079072 m, dentro de q. Os PSDs, powers, frequencies e frações estão nos JSONs. Não se reivindica redução geral de periodicidade nem de energia alta frequência; a resolução espectral de ROIs curtas limita a separação de modos.

`multichunk_control` obrigatório: tile score local subiu 0,000021484828 m/pixel, abaixo do envelope. As fronteiras de chunk usam footprint expandido e centro de overlap reais: chunk seam X caiu 0,000149882010 m/pixel; salto de derivada caiu 0,000646648085. Chunk Y permanece NO_SUPPORTED_BOUNDARY (footprints Y idênticos), não zero PASS. A fronteira Y interna em 256 px sem terceiro vizinho válido tem derivada N/A explicitamente, mantendo a primeira diferença quando suportada.

Essa mudança não elimina nem muda a estratégia de chunk stitching. Não é possível inferir periodicidade de chunks a partir de apenas dois chunks.

## Reexecução produtiva, determinismo e compute

Runner real DeepDEM SMP U-Net ResNet34, CPU, torch threads/inter-op=1, seed=42, mesmos tensores de sete canais, tile/chunk configs congelados. Três pares baseline/candidata, sem download e sem novo preprocessing. 756/756 P_raw e tensors entregues iguais às capturas; 126 tiles e dez chunks por passagem. Outputs candidatos idênticos ao remerge offline e entre três repetições. Baseline produtivo linear também idêntico ao S02.

| ROI | Inference baseline mediana (s) | Candidata (s) | Δ runtime (%) | Tempo candidata/MP (s) |
|---|---:|---:|---:|---:|
| ocean_core | 0.480729 | 0.478668 | -0.429 | 7.191094 |
| flat_land | 0.475839 | 0.472674 | -0.665 | 7.101038 |
| moderate_slope | 0.470888 | 0.479836 | 1.900 | 7.208647 |
| steep_rough | 0.488121 | 0.491986 | 0.792 | 7.362632 |
| valley_like | 0.490327 | 0.497383 | 1.439 | 7.472257 |
| historical_positive_extreme | 0.517378 | 0.533202 | 3.058 | 8.010358 |
| historical_south_edge_interior | 0.266997 | 0.257600 | -3.520 | 7.739904 |
| historical_south_edge_boundary | 0.470963 | 0.475177 | 0.895 | 7.138643 |
| multichunk_control | 4.063141 | 4.092763 | 0.729 | 7.907987 |

Soma das medianas de inference produtiva: **7,724382 → 7,779288 s (+0,7108%)**. Maior aumento por ROI: **3,0585%**, abaixo do guardrail operacional >10%. O tempo do pass diagnóstico (inclui reconstrução, I/O, COG e três controles adicionais de merge) soma 13,917855 → 13,953810 s (+0,2583%); não é E2E SaaS. Memória do processo pareado: working set 1.037.602.816 bytes; pico de vida 1.229.275.136 bytes, compartilhado entre estratégias.

Para isolar memória foram executados **dois processos novos**, um por estratégia, com o mesmo corpus e fluxo produtivo. Pico RSS baseline=**978.546.688 bytes**; candidata=**988.459.008 bytes** (**+1,013%**); working sets finais=800.509.952/803.500.032 bytes. Não há aumento material observado, nem claim de redução de memória. Os controles acrescentaram 252 forwards autenticados e confirmaram os produtos da Fase 3; **total de forwards reais I04=1.008**. O replay offline inicial executou zero forwards. Detalhes em `memory_control/*/memory.json` e `memory_control/summary.json`.

Merge offline NumPy é muito mais rápido que o baseline Python antigo; essa diferença de implementação não é usada como claim de speedup SaaS. A produção pré-calcula os pesos dos dois eixos uma vez por tile, para evitar avaliar cosine por pixel. Os controles de merge com a mesma implementação produtiva estão em production_compute.json.

## Implementação e validação

**Único arquivo produtivo modificado:** `src/dtm_sr/application/processing/tiling.py`. Enum/default COSINE_FEATHER; linear FEATHER permanece numericamente idêntico. Precomputação geométrica dos eixos e transformação cosine, mesma acumulação normalizada. Nenhuma mudança em runner/modelo/inputs/threshold/chunking/preprocessing/repair/export.

Testes novos verificam normalização/convexidade, cobertura única e overlap, bordas externas, simetria, determinismo, ausência de divisão por zero, shape, halos 0/1 e caso sintético de step/seam; controles de rejeição local, hidrologia robusta e métricas indisponíveis. Duas assertions de default/metadata antigas foram atualizadas para cosine_feather, sem alterar resultados científicos congelados.

**139 testes pertinentes passaram** (tiling, novo diagnóstico, replay, worker real, cache/chunks, planejamento espacial, geomorfologia e pipeline local). Ruff check/format dos cinco arquivos Python alterados passaram; git diff --check e comparação final de manifests registrados em delivery_validation.json. Tests usam fixtures sintéticas, sem treino ou download. Hardlinks legados exigiram execução de testes fora do sandbox, com temporários exclusivamente em outputs/diagnostics.

## Artefatos, tentativas e reprodução

Root: `outputs/diagnostics/S02-I04-tiling-ablation/`, ignorado pelo Git. Manifests before/after do root e acceptance.json são a **Fase 1** (production ainda false naquela ocasião). `production_acceptance.json`, production_candidate_scorecard.json, production_determinism.json e production_compute.json registram a adoção final; manifests produtivos estão em production/. O rehash final está em delivery_validation.json.

Cada variante tem nove JSONs e rasters reconstituídos, local merge summaries e hashes. As definições/gates foram preservadas; scripts exatos de cada fase estão em phase1_script_snapshot.py e phase3_script_snapshot.py. Outputs não sobrescrevem capturas.

Tentativas de desenvolvimento preservadas em `...-incomplete-01/02/03`: 01 tratava incorretamente o caminho single-chunk como mosaic; 02 comparava U float64 com TIFF diagnóstico float32 sem sua conversão serializada; 03 já reproduzia o baseline inteiro e parou em uma segunda diferença sem stencil válido na fronteira final de multichunk. As correções respeitam as fórmulas congeladas; não foram novas variantes nem alterações de tolerância. O tratamento de TPI seguiu o intervalo já normativo de Gate D da I01. Nenhum ranking visual ou ROI omitida.

```powershell
.venv/Scripts/python.exe scripts/ablate_sr_tiling_merge.py `
  --output-dir outputs/diagnostics/S02-I04-tiling-ablation
# Fase 1 exige o estado produtivo anterior à adoção; recusa dir existente.
.venv/Scripts/python.exe scripts/ablate_sr_tiling_merge.py `
  --production-replay --output-dir outputs/diagnostics/S02-I04-tiling-ablation
# Fase 3 exige seleção válida e subdiretório production ainda inexistente.
```

Os comandos descrevem a sequência original, não uma autorização para sobrescrever a entrega. Para repetir, usar novo output root e restaurar o estado da Fase 1 mantendo os comparadores autenticados. Recusas de overwrite foram verificadas após a entrega, sem executar forward. O snapshot da Fase 3 foi recuperado byte a byte, com SHA256 idêntico ao manifest de execução, removendo apenas a edição posterior que permite a atualização da assertion de metadata no teste legado; essa edição não alterou fórmulas nem resultados.

## Claims e próxima etapa

Permitido: menor seam score **macro neste corpus**, menor salto de derivada macro, continuidade técnica ligeiramente maior sob os gates avaliados, invariantes e custo de replay medidos. Relatar as quatro regressões locais toleradas. A mudança foi causalmente isolada por P_raw fixo e reproduzida por novos forwards iguais.

Proibido: better terrain accuracy, more accurate elevation, lower real RMSE, menor erro real do terreno, reconstrução melhor do DTM real ou superioridade científica global. Ausência de truth/datum qualificados, split independente e water masks limita generalização; essas ROIs continuam regression-only e não são holdout consumido.

Prioridade proposta para a próxima hipótese: **B — threshold/rejeição de residual**, dado o efeito pequeno e misto de stitching e os saltos residuais que persistem. A — chunk stitching fica como hipótese separada, apoiada nos diagnósticos multichunk; não foi implementada aqui. Esta priorização não prova causalidade do threshold. **Nenhuma próxima hipótese foi iniciada.**

Sem commit e sem push. Lista exata de modificações e git status em delivery_validation.json.
