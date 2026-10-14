# S02-I01 — Baseline científico e protocolo de avaliação da SR

Data: 2026-10-14 (America/Sao_Paulo). Estado: protocolo congelado para revisão;
nenhuma hipótese de melhoria foi implementada. Sem commit, push ou merge.

## 1. Objetivo e decisão científica

Congelar **SR_BASELINE_S02_V1** e definir, antes de qualquer candidata, os
insumos, denominadores, métricas e regras de decisão de S02-I02+. Esta etapa
não afirma melhoria da SR. Diferença contra interpolação, consistência
geomorfológica, consistência hidrológica, estabilidade e acurácia contra
referência independente são cinco eixos distintos.

`INDEPENDENT_ELEVATION_REFERENCE = NOT_AVAILABLE` no escopo inventariado.
`EVALUATION_SPLIT = INSUFFICIENT_DATA`. O corpus atual permite regressão técnica
e descrição estratificada, mas não uma conclusão de acurácia ou generalização.
Ausência de referência não invalida este protocolo; torna o gate de melhoria
altimétrica **NOT_ASSESSABLE**, nunca PASS por omissão.

Mantêm-se `historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE` e
`HISTORICAL_FORENSICS_GATE = PASS`. A investigação histórica está encerrada.
Não há teste histórico adicional obrigatório nem objetivo de reproduzir C_hist.

## 2. Baseline e cadeia de evidência

| Item | Estado congelado |
|---|---|
| Identificador | SR_BASELINE_S02_V1 |
| Branch | feature/hydrology-sr-v1.1 |
| HEAD | a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4 |
| origin/feature/hydrology-sr-v1.1 local | a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4 |
| main | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| v1.0.0^{} | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| Checkpoint | models/deepdem_model.ckpt, 293676105 bytes |
| SHA256 checkpoint | 47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd |
| Python / PyTorch | 3.12.4 / 2.13.0+cpu |
| NumPy / Rasterio / GDAL | 2.4.6 / 1.5.1 / 3.12.4 |
| Hardware | Intel64 Family 6 Model 151 Stepping 5; 12 CPUs lógicas; CUDA indisponível |
| Execução | CPU; torch/inter-op/OMP/MKL/OpenBLAS/GDAL = 1 thread; seed 42 |

O origin acima é a referência local, sem fetch nem alegação sobre estado remoto
posterior. `manifest_before.json` foi escrito antes do benchmark; contém software,
hardware, threads, inputs, checkpoint, configuração, timestamp e hash do script.

Os inputs e outputs de referência são as capturas reais I06 de 2026-10-08,
autenticadas por hashes. O commit pai daquela captura era `4bffa86`; os dois
arquivos produtivos então instrumentados e não commitados
(`real_pipeline_execution.py` e `chunked_executor.py`) têm bytes idênticos aos
do HEAD S02. Os demais arquivos produtivos não mudaram desde aquele pai. A
alteração posterior do módulo diagnóstico é documental/diagnóstica e não é usada
como prova de identidade de produção. Ver `capture_compatibility.json`.

O benchmark relê as bases com a função produtiva atual, autentica tensors
comprimidos e seus hashes lógicos, executa o runner atual duas vezes em cada
tensor e verifica P_raw contra a captura. Também usa a mesclagem produtiva atual
para conferir P_candidate. Esta é uma **avaliação offline de capturas autenticadas
com replay atual**, não uma nova aquisição STAC nem uma medição de latência da
cadeia completa. O mosaico multichunk final permanece a captura autenticada;
não houve nova execução integral do mosaico/repair nesta etapa.

## 3. Configuração efetiva preservada

| Parâmetro | Valor / semântica |
|---|---|
| Source | D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif |
| Unidade vertical | convenção operacional em metros após fator explícito 0.01; datum/época não autenticados |
| Preprocessing | máscara GDAL + finitude/nodata; float32 ×0.01; numpy.round(2); bilinear |
| Zero | dem_zero_is_nodata=false; zero válido não é NoData nem água por definição |
| Source nodata | None no mosaico principal; máscara e footprint são considerados separadamente |
| Arquitetura | SMP U-Net, ResNet34, 7 entradas, 1 saída; eval/inference_mode |
| Ordem de canais | dem_base, red, green, blue, nir, ndvi, nodata_mask |
| Normalização DEM | sem normalização inversa ou ganho adicional |
| Escala RGB/NIR | 0.0001 uma vez, B04/B03/B02/B08 |
| NDVI | (NIR−red)/(NIR+red), epsilon 1e−6 com sinal, clip [−1,1], antes da escala espectral |
| Canal de máscara | 1 DEM válido; 0 inválido; tensor float32; não é máscara de água/nuvem |
| Espectral inválido | preenchido com zero por canal; não invalida automaticamente o DEM |
| Grid | EPSG:3857, 10×10 unidades projetadas, alinhamento global do source |
| Tile / halo | core 128 px, overlap/contexto 16 px, merge feather |
| Chunk / overlap | 10 arcmin / 45 arcsec; bbox simples evita split; multichunk usa janela nativa preservada |
| Residual | candidata finita, abs≤50 aceita; >50 rejeita para zero, sem clipping |
| Rounding | composição Python float, round(2), export float32; mosaico round float32(2) |
| Feather chunk | pesos distância à borda+1; dados nearest, pesos bilinear; excluir near-zero na faixa 32 px |
| Near-zero chunk | floor 0.1 m, máximo 5 m; se ≥16 valores acima do floor, mediana≥5 e P05≥1: min(5,max(0.1,0.1×P05)); caso contrário 0.1 |
| Repair | referência é o próprio source escalado/round/bilinear; não ground truth |
| Export | COG float32, nodata −9999, máscara final do source |
| Limite diagnóstico | 1.500.000 pixels ROI/chunk; não é alteração do limite produtivo geral |
| Sentinel | Earth Search https://earth-search.aws.element84.com/v1, sentinel-2-l2a |
| Datas / cloud | 2026-08-01 a 2026-08-31, cloud de cena ≤30%; sem SCL/cloud mask por pixel |

EPSG:3857 não fornece aqui espaçamento físico de 10 m no terreno. Derivados usam
bases locais leste/norte por geodésia WGS84 e limitam variação espacial relativa
a 1%. Não se chama o grid histórico de 11.20588 unidades de “10 m físicos”.

Cenas congeladas: `S2B_22JGR_20260821_0_L2A` (ocean),
`S2B_22JGS_20260821_0_L2A` (flat), `S2B_22JER_20260801_0_L2A`
(moderate e chunk 0), `S2B_22JFQ_20260801_0_L2A` (steep e sul),
`S2B_22JGQ_20260821_0_L2A` (valley e extremo),
`S2B_22JFR_20260801_0_L2A` (chunk 1). Horários, URIs, headers, máscaras e
cloud individuais estão em `stage_stats.json` I06 e são vinculados por hash.
O replay usa os valores preservados, sem reselecionar cenas.

## 4. Inventário e classificação das referências

Inventário recursivo dos sete roots já conhecidos da I08: workspace,
`D:/teste_fathom_SR`, `D:/fabdem_saas/fabdem`, checkout arquivado em
`D:/fabdem_saas/fabdem_sr_10m_saas_webservice-main`, `D:/var`,
`C:/Users/perrut/OneDrive/Documentos/Asimov/GitHub/dem_superresolution` e
`C:/Users/perrut/OneDrive/Documentos/fathomdem_teste`. Dependências, objetos Git
e node_modules foram excluídos. Não é busca em toda a máquina ou nuvem.

`data_inventory.json` é o catálogo completo: path, SHA256, bytes, categoria,
classificação, CRS, affine, dimensões, resolução, bounds, dtype, nodata,
scale/offset, unidades e metadados disponíveis. Valores desconhecidos são
explicitamente null; caminho/filename não autentica resolução original,
unidade vertical, época ou independência. Datasets vetoriais têm hash/categoria;
não são apresentados como rasters altimétricos.

| Dataset/família | Categoria | Classificação / limitação |
|---|---|---|
| Fathom source e janelas nativas | SOURCE_DEM | SOURCE_INPUT_NOT_TRUTH; escala operacional explícita |
| FABDEM V1-2 disponível em outro domínio | SOURCE_DEM | SOURCE_INPUT_NOT_TRUTH; não referência independente validada do alvo |
| B-spline existente | INTERPOLATION_BASELINE | COMPARATOR_ONLY; parâmetros geradores não autenticados |
| current_sr.tif e chunks atuais | SR_OUTPUT | PIPELINE_OUTPUT_NOT_TRUTH |
| C_hist, tiles e SRs antigos | HISTORICAL_ARTIFACT | HISTORICAL_ARTIFACT_NOT_TRUTH |
| Stages, máscaras, rasters noflow/fill e redes drn_* | ANCILLARY_DATA | diagnósticos/derivados; nenhuma drainage truth |
| Fixtures de testes | ANCILLARY_DATA | sintéticas; não amostras do terreno |
| Demais candidatos sem proveniência | UNKNOWN | UNVALIDATED_NOT_TRUTH; não promovidos por filename |
| LiDAR/DTM independente, ICESat-2, GEDI, pontos de controle | não encontrado/validado neste escopo | INDEPENDENT_ELEVATION_REFERENCE=NOT_AVAILABLE |

Não se encontrou referência independente **apropriada e validada**, e não se
baixou nenhuma referência nova. DSM, GEDI/copa e MDT bare-earth não serão
intercambiáveis. Antes de incorporar qualquer referência: autenticar origem,
licença, unidade/datum vertical, época, resolução efetiva, semântica terreno/copa,
máscaras, co-registro e incerteza; investigar dependência com treino e source.
A distinção entre precisão interna e avaliação absoluta segue o princípio de
controle independente descrito na [especificação LiDAR USGS](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-data-processing-and-handling-requirements).
Não se alega conformidade normativa ASPRS/USGS deste benchmark.

## 5. Corpus, cobertura e DEV/EVAL

As nove seleções I06 permanecem intactas. Bboxes pedidos e efetivos diferem
quando o pipeline recorta/alinha a janela. `roi_manifest.json` congela os pedidos;
os JSONs por ROI registram bbox efetivo, CRS, shape, método, atributos do source,
frações por classe, zeros, inválidos, Sentinel, tiles/chunks/overlaps.

| ROI | Papel científico/técnico |
|---|---|
| ocean_core | suporte source-zero oceânico validado localmente na S01; teste de alteração indevida |
| flat_land | terreno plano/baixa rugosidade, sem presumir toda a ROI como terra |
| moderate_slope | relevo moderado e mistura de posição/curvatura |
| steep_rough | inclinação alta e rugosidade alta |
| valley_like | classe conjunta posição baixa + concavidade + slope<15°; ROI mista |
| historical_positive_extreme | âncora espacial de regressão; magnitude histórica não é alvo |
| historical_south_edge_interior | pedido recortado: âncora fora do output, não realiza controle interior pretendido |
| historical_south_edge_boundary | footprint sul e comportamento próximo à borda |
| multichunk_control | dois chunks, overlap, feather, máscara final; contém moderate_slope |

Não se fabricou um corpus independente por subdividir essas regiões. Classes
nativas são usadas como estratos internos, não como centenas de réplicas.
O mesmo source regional, ROIs sobrepostas e ausência de controle externo tornam
um split formal de apenas nove nomes enganoso. Nenhuma ROI é rotulada EVAL
independente; todas são `REGRESSION_ONLY`. O benchmark atual pode orientar
diagnóstico exploratório DEV, e não comprovar generalização.

Estratos congelados obrigatórios:

- Slope: [0,2), [2,5), [5,15), [15,30), ≥30°.
- Roughness nativa: ≤4.02031057496774, intermediária, >11.858512018313618 m;
  convenção exata de fronteira em `terrain_thresholds.json`/`classify_terrain`.
- Curvatura Laplaciana: <−0.00045955709379747486, aproximadamente planar,
  >0.0005255808115241179 m⁻¹; positiva = concavidade.
- Posição TPI normalizada a ~300 m: <−0.5, [−0.5,0.5], >0.5; local ~90 m também registrada.
- Elevação nativa em metros: <0, [0,50), [50,200), [200,500), [500,1000), ≥1000
  no domínio operacional [−10000,10000), fora desse domínio exige estrato explícito.
- Fonte-zero válido separado de válido não zero, NoData, fora do footprint e
  espectral inválido. Apenas ocean_core tem proxy oceânico validado neste corpus.
- Tile/core/halo, overlap, chunk, feather/contexto 16/32 px e borda externa/inválida.
- Cena/cobertura espectral: registrar cada cena, proporção inválida por banda e NDVI;
  não atribuir classes de cobertura vegetal sem dados de referência.

Todos os denominadores são contagens exatas do domínio comum finito. Globais
pooled são apenas descritivos; tabelas por ROI e estrato são obrigatórias.
Zeros/oceano não entram disfarçados em uma média de qualidade de terra. O
macro por ROI é descritivo, com mesmo peso por ROI e sem CI de amostras
independentes. Contagens sobrepostas entre ROIs/chunks/halos não são população única.

Extensão futura do corpus requer nova versão de manifest **antes** da hipótese:
novos domínios espaciais, referência independente, costa/água delineadas e
NoData real representativo. A seleção deve usar source/ancilares e regra
determinística geográfica/estratificada, sem olhar resultados de candidata.
Separar DEV/EVAL por blocos geográficos/domínios com buffer superior ao contexto
do modelo e ao alcance de autocorrelação estimado no source. O número de blocos
e poder estatístico devem ser definidos por análise de incerteza e efeito mínimo;
um número arbitrário de tiles não resolve a falta de independência.

## 6. Métricas e denominadores

### Primárias disponíveis agora

São primárias **para estabilidade/regressão técnica**: integridade do grid/máscara,
finitude, determinismo do replay, SEAM_SCORE e envelope de bordas/correções por
ROI e estrato. Não existe métrica primária de acurácia altimétrica disponível.
“Mais próximo do source/B-spline”, “mais residual”, “mais detalhe” e “mais parecido
com C_hist” não são objetivos de qualidade.

### Altimetria contra referência independente

`UNAVAILABLE_NO_INDEPENDENT_REFERENCE`. O contrato futuro, já definido, usa
e=C−R no domínio comum co-registrado, sem ajuste de bias calculado sobre EVAL:
bias=mean(e), MAE=mean|e|, RMSE=sqrt(mean(e²)), mediana, NMAD=1.4826×median|e−median(e)|,
P01/P05/P50/P95/P99, máximo absoluto e frações |e|>0.25/0.50/1/2/5/10 m.
Contagens e perdas de cobertura obrigatórias. MAE estratificada/macro-terra e
RMSE estratificada serão co-primárias quando a referência for incorporada;
nenhum critério numérico absoluto é inventado agora.

O script calcula essas estatísticas para **diferenças** entre superfícies e para
amplitudes contra zero, com nomes `difference`, `C_minus_B` e `mean_abs`.
Esses RMS/NMAD/percentis não são RMSE/NMAD de erro real. Cada comparação usa
sua própria interseção válida, logo não se compara ranking de estatísticas com
denominadores distintos.

### Comparadores efetivamente medidos

1. B_current entregue pelo pipeline, relido com a função produtiva atual por chunk.
2. Bilinear diagnóstico: source float32×0.01, round(2), halo de 3 células nativas,
   GDAL bilinear para o grid salvo e destino float64. É verificação separada;
   não se afirma identidade byte a byte com B_current, que usa halo/rotina próprios.
3. B-spline existente no grid de ~11.20588 unidades, **alinhado explicitamente
   por bilinear** ao grid atual de 10 unidades. A comparação inclui esse alinhamento;
   não é reexecução autenticada do gerador B-spline original.
4. C_current SR congelado, com novo replay de P_raw/P_candidate.

Não se introduziu interpolador novo de produção. Uma nova cubic/B-spline
gerada do zero está `UNAVAILABLE_NOT_ADDED`; o comparador existente é suficiente
para descrição, sem ranking de accuracy. Toda reamostragem está em `resampling.json`.

### Geomorfologia

Reutilizam-se `physical_basis`, `SourceTerrain`, `terrain_attributes` e
`classify_terrain`: gradientes centrais físicos, slope=atan(|∇z|), Laplaciano
de curvatura, roughness=desvio populacional local, TPI normalizada (90/300 m)
e local relief=max−min em 3×3. Slope/curvatura exigem stencil 3×3 completo;
momentos locais exigem ≥80% de suporte. As bordas sem suporte são excluídas,
não inventadas por padding de elevação.

Aspecto é azimute downslope, diferença circular ((a−b+180)%360)−180, somente
quando **ambas** as superfícies têm slope≥2°. A convenção evita aspecto
arbitrário em plano, problema também explicitado na [documentação GDAL](https://gdal.org/en/stable/programs/gdaldem.html).
O estimador usado é o do repositório, não se presume equivalência com Horn/GDAL.
Profile curvature e plan curvature: **UNAVAILABLE**, não são substituídas
silenciosamente pelo Laplaciano. Sem referência, derivados caracterizam
estrutura/preservação, sem demonstrar terreno correto.

### Frequência, detalhe e estabilidade espacial

PSD por eixos x/y em transectos inteiramente válidos, detrend linear, janela
Hann e energia espectral; fração em período≤4 px; potência em bins mais próximos
de 16/32/128 px, autocorrelação lag 1 em x e energia quadrática do Laplaciano.
Bins, frequências e transectos válidos estão nos JSONs. Não se preenche NoData
com zero para FFT. Radial PSD e autocorrelação 2D completa estão **UNAVAILABLE**;
comparação x/y permite diagnóstico de anisotropia sem supor isotropia. O tamanho
de chunk não tem ciclos suficientes no corpus para inferir periodicidade:
**UNRESOLVED**. Maior energia não passa nenhum gate de qualidade.

### Hidrologia defensável

`HYDROLOGIC_CONSISTENCY`: em stencil 3×3 inteiramente válido, contar células
pit estritas (centro menor que todos os oito vizinhos), profundidade até o
vizinho mínimo, pits com profundidade>0.01 m, fração com downslope estrito,
fração com drop>0.01 m e fração com amplitude local≤0.01 m. 0.01 é o quantum
da exportação, não parâmetro calibrado de canal. Um pit de uma célula não é
uma depressão/bacia, e profundidade local não é profundidade de preenchimento.
Pits com plateaus não são identificados como depressões por esse estimador.

Número de depressões, profundidade de fill, volume, D8/D∞ pareados atuais,
acumulação, densidade e conectividade estão **UNAVAILABLE**. Há arquivos
históricos derivados, mas não infraestrutura validada e pareada dos inputs
atuais. Não se usa rede SR como verdade da SR. Preencher depressões requer
política explícita de outlets/NoData/limite e algoritmo validado; o
[Priority-Flood de Barnes et al.](https://arxiv.org/abs/1511.04463) é uma referência
metodológica futura, não um procedimento executado nesta etapa. Menos pits
pode apagar depressões reais e não significa melhoria hidrológica.

### Intervenção do modelo

P_raw: observações dos forwards, repetidas em halos/chunks; unidade física do
target de treinamento não autenticada. P_candidate: residual após feather de
tiles, antes do threshold. A_local/A_effective: correção aceita; no multichunk
A_effective inclui quantização local e float32 do blend, não somente a rede.
C_final−B_base inclui ainda rounding final. Não se confundem seus denominadores.

Registram-se média, mean_abs contra zero, std, extremos, percentis, frações
positiva/negativa/zero, rejeição/denominador e Pearson com slope, roughness,
curvatura, bandas e NDVI. Pearson indefinido em constantes retorna null,
nunca zero como correlação observada. Correlações espectrais com valores de
preenchimento são descritivas e não causais; as contagens de invalidez por
banda acompanham os resultados. P_raw usa suporte repetido; candidate e
correções locais usam células únicas dentro de cada chunk; overlaps de chunks
ainda repetem posições. Relação com bordas/overlaps é reportada separadamente.

## 7. Seams, bordas, zero/NoData e invariantes

Seja R=C−B no mesmo grid. Para cada fronteira interna, medir |R[c]−R[c−1]|,
com os pixels válidos dos dois lados. `SEAM_SCORE = max(0, média na fronteira −
média no interior a distância>32 px)`, em m/pixel. Não é um score de acurácia.
Reportar também |R[c+1]−2R[c]+R[c−1]|, contagem, bins 0/1–2/3–16/17–32/>32
e distribuições completas resumidas. Ausência de interior ou fronteira suportada
produz status indisponível, não zero aprovado.

Tile core a cada 128 px é medido no grid de cada chunk, com coordenadas salvas.
Cobertura por mais de um tensor identifica overlap/contexto; estatísticas
overlap/single-coverage são separadas. Chunk usa bordas dos footprints expandidos
e centro do intervalo sobreposto; são fronteiras explicitamente derivadas,
não se alega que cada centro é uma linha de corte rígida no blend. Metadados
I06 preservam pesos, near-zero excluído e diferenças de correção no overlap.
Feather é uma faixa contínua: os bins são contexto diagnóstico, sem alegar
que todo pixel a 16 px possui o mesmo peso.

Borda externa: amplitude de R em distâncias 0,1–2,3–16,17–32,>32 px.
Borda inválida: bandas de distância Chebyshev aos pixels inválidos registrados,
sem tratar zeros como inválidos. Uma associação com fronteira pode refletir
contexto/terreno, não prova causal de seam. Comparar sempre o mesmo local entre
baseline e candidata para remover esse confundimento.

Máscaras distinguem: validade do DEM, source-zero válido, espectral inválido,
inválido exportado e footprint. Água/terra independente e coast line estão
**UNAVAILABLE**. Nenhuma regra geral zero→água ou zero→NoData é adotada. O proxy
ocean_core é local; demais zeros não recebem semântica de oceano. Não há NoData
declarado no source principal; inválidos multichunk incluem footprint/recorte.
Teste real de múltiplos sentinelas nodata e lacunas internas precisa de corpus
adicional, e não é declarado aprovado por este conjunto.

Invariantes: grid/CRS/shape/extent/resolução, máscara esperada congelada,
nenhum NaN/Inf novo em suporte válido, export legível/dtype/nodata, threshold
seguro inalterado nesta etapa, source/checkpoint/input hashes, repetibilidade
no mesmo ambiente, ausência de saltos extremos novos e nenhuma alteração
dos outputs S01. Qualquer mudança futura intencional de contrato exige outra
versão do baseline/protocolo antes de avaliar a hipótese.

## 8. Resultados medidos e scorecard baseline

### Inventário medido

**710 arquivos / 15.838780 GB** de datasets, todos com SHA256. Nenhum candidato UNKNOWN ou referência independente validada neste inventário.

| Categoria | Arquivos |
|---|---|
| SR_OUTPUT | 393 |
| ANCILLARY_DATA | 302 |
| SOURCE_DEM | 7 |
| HISTORICAL_ARTIFACT | 7 |
| INTERPOLATION_BASELINE | 1 |

### Grids e caracterização das ROIs

Bbox efetivo em EPSG:3857, mostrado a 0.01 unidade apenas para leitura; precisão integral nos JSONs.

| ROI | Bbox efetivo [xmin,ymin,xmax,ymax] | W×H | Válidos / inválidos | Tiles / chunks |
|---|---|---|---|---|
| ocean_core | -5357319.49, -3037633.74, -5354739.49, -3035053.74 | 258×258 | 66564 / 0 | 9 / 1 |
| flat_land | -5417539.49, -3011823.74, -5414959.49, -3009243.74 | 258×258 | 66564 / 0 | 9 / 1 |
| moderate_slope | -5555239.49, -3115103.74, -5552659.49, -3112523.74 | 258×258 | 66564 / 0 | 9 / 1 |
| steep_rough | -5486409.49, -3235573.74, -5483819.49, -3232993.74 | 259×258 | 66822 / 0 | 9 / 1 |
| valley_like | -5426149.49, -3149523.74, -5423569.49, -3146943.74 | 258×258 | 66564 / 0 | 9 / 1 |
| historical_positive_extreme | -5399479.49, -3224043.74, -5396899.49, -3221463.74 | 258×258 | 66564 / 0 | 9 / 1 |
| historical_south_edge_interior | -5500539.49, -3248943.74, -5497959.49, -3247653.74 | 258×129 | 33282 / 0 | 6 / 1 |
| historical_south_edge_boundary | -5500539.49, -3248973.74, -5497959.49, -3246393.74 | 258×258 | 66564 / 0 | 9 / 1 |
| multichunk_control | -5564003.99, -3115109.91, -5543943.99, -3112529.91 | 2006×258 | 515285 / 2263 | 57 / 2 |

| ROI | Slope média ° | Roughness média m | Curvatura média m⁻¹ | Elevação média m | % source-zero válido |
|---|---|---|---|---|---|
| ocean_core | 0.000000 | 0.000000 | 0.000000000 | 0.000000 | 100.000 |
| flat_land | 0.463574 | 0.532579 | 0.000000030 | 5.721215 | 0.000 |
| moderate_slope | 7.336947 | 7.986692 | -0.000034595 | 612.369978 | 0.000 |
| steep_rough | 27.418945 | 38.217780 | 0.000000323 | 1213.540100 | 0.000 |
| valley_like | 7.489897 | 8.052260 | 0.000038617 | 30.318362 | 0.000 |
| historical_positive_extreme | 10.207325 | 13.666563 | -0.000216812 | 70.564929 | 55.021 |
| historical_south_edge_interior | 14.149033 | 17.523239 | 0.000106127 | 1535.957451 | 0.000 |
| historical_south_edge_boundary | 14.102843 | 17.782557 | -0.000159682 | 1547.266305 | 0.000 |
| multichunk_control | 10.286733 | 12.071421 | -0.000093889 | 591.502514 | 0.000 |

Cobertura de estratos (observações válidas somadas, com sobreposições; **não** população única):

| Estrato | Classes / contagens comuns |
|---|---|
| slope | 0=218099; 1=133256; 2=443396; 3=162102; 4=57146 |
| roughness | 0=203988; 1=466502; 2=339897 |
| curvature | 0=390853; 1=254222; 2=368924 |
| position_intermediate | 0=202607; 1=561644; 2=239428 |
| valley_like | 0=887142; 1=116537 |

Os códigos seguem a seção 5 e `classify_terrain`: slope 0–4 crescente, roughness 0–2, curvatura 0 convexa/1 planar/2 côncava, posição 0 baixa/1 neutra/2 alta. Todas essas classes têm suporte, mas há desbalanceamento e dependência espacial. Costa/água delimitada, transição terra–água validada e lacunas NoData internas reais não têm cobertura qualificada. A transição de footprint inválido está presente somente no controle multichunk.

### Scorecard de intervenção e comparadores

| ROI | mean abs P_raw | mean abs P_candidate¹ | mean abs A_effective | mean abs C−B m | max abs C−B m |
|---|---|---|---|---|---|
| ocean_core | 0.015602 | 0.013083 | 0.013083 | 0.012613 | 0.160000 |
| flat_land | 0.015575 | 0.013056 | 0.013056 | 0.013098 | 0.154990 |
| moderate_slope | 0.019408 | 0.016847 | 0.016847 | 0.016843 | 0.156128 |
| steep_rough | 0.016456 | 0.012908 | 0.012908 | 0.013101 | 0.162842 |
| valley_like | 0.015478 | 0.012930 | 0.012930 | 0.012966 | 0.158409 |
| historical_positive_extreme | 0.015665 | 0.013001 | 0.013001 | 0.012824 | 0.160000 |
| historical_south_edge_interior | 0.013756 | 0.008813 | 0.008813 | 0.009357 | 0.164795 |
| historical_south_edge_boundary | 0.012957 | 0.007586 | 0.007586 | 0.008203 | 0.164307 |
| multichunk_control | 0.018190 | 0.015142 | 0.015157 | 0.015160 | 0.133911 |

¹ P_candidate reúne células locais válidas, com repetição de overlap entre chunks. P_raw tem unidade bruta não autenticada e repete halos. Demais amplitudes seguem a convenção operacional métrica. **Zero candidatas rejeitadas pelo threshold de 50** em todas as ROIs; denominadores exatos nos JSONs.

| ROI | mean abs C−bilinear m | mean abs C−B-spline alinhada m | mean abs B_current−bilinear m |
|---|---|---|---|
| ocean_core | 0.012613 | 0.012613 | 0.000000000 |
| flat_land | 0.013098 | 0.021113 | 0.000000119 |
| moderate_slope | 0.016843 | 0.208615 | 0.000015229 |
| steep_rough | 0.013101 | 0.678526 | 0.000026249 |
| valley_like | 0.012966 | 0.253673 | 0.000000664 |
| historical_positive_extreme | 0.012824 | 0.273541 | 0.000001532 |
| historical_south_edge_interior | 0.009357 | 0.315695 | 0.000030517 |
| historical_south_edge_boundary | 0.008203 | 0.304015 | 0.000030452 |
| multichunk_control | 0.026693 | 0.319073 | 0.011991729 |

Essas diferenças incluem grid, interpolação e arredondamento; **nenhuma coluna é erro contra terreno real**.

GLOBAL descritivo: 1014773 observações válidas somadas; mean abs C−B pooled=0.013889 m; macro com peso igual por ROI=0.012685 m. Separando source não zero: n=911585, mean abs=0.014036 m. Nenhuma dessas médias mede qualidade; os estratos permanecem obrigatórios.

### Geomorfologia e frequência

| ROI | mean abs Δslope ° | mean abs Δcurvatura m⁻¹ | mean abs Δroughness m | mean abs Δrelief m | Aspecto: n / mean abs Δ° |
|---|---|---|---|---|---|
| ocean_core | 0.019774 | 0.000127739 | 0.005520 | 0.008879 | 0 / NA |
| flat_land | 0.017631 | 0.000184810 | 0.001032 | 0.006606 | 1131 / 0.272329 |
| moderate_slope | 0.018298 | 0.000195493 | 0.000915 | 0.007411 | 62286 / 0.168977 |
| steep_rough | 0.015690 | 0.000199020 | 0.001454 | 0.008153 | 65213 / 0.069443 |
| valley_like | 0.017223 | 0.000188472 | 0.000987 | 0.006714 | 42335 / 0.138401 |
| historical_positive_extreme | 0.018104 | 0.000158764 | 0.003225 | 0.008158 | 30573 / 0.047638 |
| historical_south_edge_interior | 0.022222 | 0.000220891 | 0.001597 | 0.009924 | 31851 / 0.133454 |
| historical_south_edge_boundary | 0.018208 | 0.000207058 | 0.001291 | 0.009157 | 63265 / 0.143772 |
| multichunk_control | 0.014989 | 0.000167331 | 0.000767 | 0.005990 | 487214 / 0.123384 |

| ROI | HF residual x/y (período≤4px) | Autocorr. lag1 x | Energia Laplaciano SR / B |
|---|---|---|---|
| ocean_core | 0.204563 / 0.235047 | 0.736647 | 0.000000072 / 0.000000000 |
| flat_land | 0.259120 / 0.316066 | 0.720636 | 0.000000311 / 0.000000230 |
| moderate_slope | 0.322357 / 0.311726 | 0.676970 | 0.000027019 / 0.000026908 |
| steep_rough | 0.272390 / 0.219388 | 0.754875 | 0.000385594 / 0.000385434 |
| valley_like | 0.264332 / 0.313089 | 0.715836 | 0.000051409 / 0.000051266 |
| historical_positive_extreme | 0.259027 / 0.272907 | 0.724861 | 0.000205305 / 0.000205230 |
| historical_south_edge_interior | 0.262881 / 0.233974 | 0.757859 | 0.000075395 / 0.000074918 |
| historical_south_edge_boundary | 0.284274 / 0.251174 | 0.708412 | 0.000073977 / 0.000073785 |
| multichunk_control | NA / NA | 0.663668 | 0.000085147 / 0.000085256 |

Diferenças são SR versus B_current, não referência. PSD completa e potência nos bins próximos de 16/32/128 px estão nos JSONs; ainda não permitem atribuir detalhe ao terreno ou provar periodicidade de chunks.

| ROI | Pearson P_raw:slope | roughness | curvatura | NDVI |
|---|---|---|---|---|
| ocean_core | NA | NA | NA | -0.001354 |
| flat_land | -0.002363 | -0.008753 | -0.008873 | 0.024804 |
| moderate_slope | 0.014636 | 0.008536 | 0.021314 | 0.018877 |
| steep_rough | -0.050786 | -0.058877 | 0.019217 | 0.131562 |
| valley_like | -0.004102 | -0.017396 | 0.004727 | -0.027505 |
| historical_positive_extreme | 0.005487 | 0.009160 | -0.000895 | 0.006680 |
| historical_south_edge_interior | -0.053483 | -0.016515 | 0.078054 | 0.050309 |
| historical_south_edge_boundary | -0.035719 | -0.032861 | 0.010179 | -0.011981 |
| multichunk_control | -0.008209 | -0.006136 | 0.004608 | -0.027664 |

NA indica correlação indefinida, por exemplo terreno constante. Correlações não demonstram causalidade; as correlações com todas as bandas também estão nos JSONs.

### Seams e bordas

| ROI | Tile x máximo | Tile y máximo | Chunk x | Borda: mean abs R | Interior>32px: mean abs R |
|---|---|---|---|---|---|
| ocean_core | 0.030357 | 0.019972 | NA | 0.055438 | 0.011230 |
| flat_land | 0.028264 | 0.019295 | NA | 0.056473 | 0.011820 |
| moderate_slope | 0.033719 | 0.025188 | NA | 0.058536 | 0.014960 |
| steep_rough | 0.000000 | 0.025553 | NA | 0.061547 | 0.009924 |
| valley_like | 0.029240 | 0.019666 | NA | 0.056118 | 0.011662 |
| historical_positive_extreme | 0.029813 | 0.019840 | NA | 0.055332 | 0.011368 |
| historical_south_edge_interior | 0.043841 | NA | NA | 0.053439 | 0.004206 |
| historical_south_edge_boundary | 0.044491 | 0.027560 | NA | 0.062244 | 0.004253 |
| multichunk_control | 0.000946 | 0.023725 | 0.000233 | 0.034624 | 0.014563 |

Scores em m/pixel; amplitudes em m. Máximo é entre chunks da mesma ROI, não entre pixels. O controle multichunk não possui fronteira em Y, pois os footprints em Y coincidem: **NO_SUPPORTED_BOUNDARY**, não score zero. Borda>interior e scores positivos demonstram associação mensurável com contexto/fronteira. O baseline apresenta **perturbação de borda e seams mensuráveis** no residual. Não se detecta salto catastrófico nas capturas; não se conclui ausência global de artefatos ou acurácia da superfície.

No overlap multichunk I06 existem 71.703 comparações de correções locais: mean abs=0.005695058 m, máximo absoluto=0.131016599 m. Isso é desacordo antes do blend, diferente de salto no mosaico final. Repair registrado=0 pixels; near-zero excluído nas bordas desses dois chunks=0. O controle sul chamado interior não contém a âncora pretendida; não é evidência de ausência de artefato nessa âncora.

### Hidrologia, zero e máscaras

| ROI | n stencil | Pits estritos B / SR | SR pits depth>0.01 | Downslope>0.01 B / SR | Flat≤0.01 B / SR |
|---|---|---|---|---|---|
| ocean_core | 65536 | 0 / 241 | 4 | 0.000000 / 0.047348 | 1.000000 / 0.879028 |
| flat_land | 65536 | 85 / 74 | 31 | 0.962265 / 0.955673 | 0.004715 / 0.004990 |
| moderate_slope | 65536 | 41 / 41 | 40 | 0.997498 / 0.997910 | 0.000061 / 0.000046 |
| steep_rough | 65792 | 2 / 6 | 6 | 0.999194 / 0.999270 | 0.000030 / 0.000000 |
| valley_like | 65536 | 180 / 159 | 147 | 0.985748 / 0.988388 | 0.001434 / 0.000885 |
| historical_positive_extreme | 65536 | 0 / 192 | 3 | 0.462341 / 0.492096 | 0.530106 / 0.454956 |
| historical_south_edge_interior | 32512 | 2 / 8 | 8 | 0.998124 / 0.998585 | 0.000246 / 0.000062 |
| historical_south_edge_boundary | 65536 | 3 / 14 | 14 | 0.998367 / 0.998917 | 0.000122 / 0.000031 |
| multichunk_control | 510765 | 249 / 262 | 247 | 0.997654 / 0.998228 | 0.000033 / 0.000018 |

Comparações estritas no float32 exportado podem mudar ao redor de 0.01 por ULP; a coluna depth>0.01 é diagnóstico numérico literal, não classificação robusta de bacias. O GATE_E usa a banda ±2q. No oceano o baseline cria microvariação e pits de uma célula sobre uma base perfeitamente plana; não há justificativa para chamá-los drenagem real.

| ROI | Zeros source válidos | mean abs C nesses zeros | % C exatamente zero nesses zeros | Não finitos novos | Leak local |
|---|---|---|---|---|---|
| ocean_core | 66564 | 0.012613 | 7.133 | 0 | 0 |
| flat_land | 0 | NA | NA | 0 | 0 |
| moderate_slope | 0 | NA | NA | 0 | 0 |
| steep_rough | 0 | NA | NA | 0 | 0 |
| valley_like | 0 | NA | NA | 0 | 0 |
| historical_positive_extreme | 36624 | 0.156717 | 9.240 | 0 | 0 |
| historical_south_edge_interior | 0 | NA | NA | 0 | 0 |
| historical_south_edge_boundary | 0 | NA | NA | 0 | 0 |
| multichunk_control | 0 | NA | NA | 0 | 0 |

Ocean_core: C varia de −0.12 a +0.16 m, e somente ~7.13% dos pixels permanecem zero após round. Historical_positive_extreme também contém source zero, sem máscara de água independente para generalizar a semântica. As máscaras locais relidas coincidem exatamente com as capturas e B_current tem diferença máxima zero. O mosaico final coincide com a máscara I06 autenticada: 2.263 pixels inválidos no controle multichunk. Isso é teste de preservação do footprint capturado, sem validar todas as formas possíveis de NoData.

| ROI | Cenas Sentinel | Inválidos blue/red/NIR locais¹ |
|---|---|---|
| ocean_core | S2B_22JGR_20260821_0_L2A | 0/0/0 |
| flat_land | S2B_22JGS_20260821_0_L2A | 0/0/0 |
| moderate_slope | S2B_22JER_20260801_0_L2A | 39989/39989/39989 |
| steep_rough | S2B_22JFQ_20260801_0_L2A | 0/2/0 |
| valley_like | S2B_22JGQ_20260821_0_L2A | 0/0/0 |
| historical_positive_extreme | S2B_22JGQ_20260821_0_L2A | 0/0/0 |
| historical_south_edge_interior | S2B_22JFQ_20260801_0_L2A | 0/0/0 |
| historical_south_edge_boundary | S2B_22JFQ_20260801_0_L2A | 1/0/0 |
| multichunk_control | S2B_22JER_20260801_0_L2A; S2B_22JFR_20260801_0_L2A | 262271/262271/262271 |

¹ Denominadores locais com repetição em overlaps de chunks; não fração de nuvens. A invalidez espectral não converte DEM válido em NoData.

### Custo computacional e limites numéricos

| ROI | Diagnóstico s | Replay 1 s | Replay s/MP output | CPU/Wall | RSS MiB / pico processo MiB | Export bytes |
|---|---|---|---|---|---|---|
| ocean_core | 1.446 | 0.544 | 8.171 | 0.951 | 738.8 / 800.0 | 30263 |
| flat_land | 1.400 | 0.485 | 7.279 | 0.982 | 743.2 / 800.0 | 143240 |
| moderate_slope | 1.356 | 0.469 | 7.041 | 0.968 | 633.0 / 800.0 | 229391 |
| steep_rough | 1.394 | 0.481 | 7.205 | 0.953 | 642.0 / 800.0 | 270724 |
| valley_like | 1.359 | 0.463 | 6.958 | 0.977 | 645.4 / 800.0 | 215987 |
| historical_positive_extreme | 1.362 | 0.456 | 6.856 | 0.975 | 640.4 / 800.0 | 140772 |
| historical_south_edge_interior | 0.761 | 0.265 | 7.958 | 0.986 | 632.1 / 800.0 | 130012 |
| historical_south_edge_boundary | 1.428 | 0.487 | 7.319 | 0.974 | 662.3 / 800.0 | 248408 |
| multichunk_control | 11.934 | 3.885 | 7.507 | 0.971 | 934.5 / 1001.1 | 1680485 |

Modelo pré-carregado em 4.106 s; 126 forwards por passagem, 252 executados para duas repetições no total. RSS é amostra ao fim de cada ROI; o pico é cumulativo da vida do processo, **não pico isolado por ROI**. GPU: não utilizada. O diagnóstico inclui métricas, I/O e duas passagens; Replay 1 inclui autenticação/DTO/runner da primeira passagem. Download Sentinel, alinhamento original, mosaico/repair/export novos e latência ponta a ponta não foram medidos.

| ROI | q m | Teto max abs C−B m | Teto SEAM tile x/y m/px |
|---|---|---|---|
| ocean_core | 0.01 | 0.170000 | 0.050357 / 0.039972 |
| flat_land | 0.01 | 0.164990 | 0.048264 / 0.039295 |
| moderate_slope | 0.01 | 0.166128 | 0.053719 / 0.045188 |
| steep_rough | 0.01 | 0.172842 | 0.020000 / 0.045553 |
| valley_like | 0.01 | 0.168409 | 0.049240 / 0.039666 |
| historical_positive_extreme | 0.01 | 0.170000 | 0.049813 / 0.039840 |
| historical_south_edge_interior | 0.01 | 0.174795 | 0.063841 / NA |
| historical_south_edge_boundary | 0.01 | 0.174307 | 0.064491 / 0.047560 |
| multichunk_control | 0.01 | 0.143911 | 0.020946 / 0.043725 |

Teto chunk x no multichunk = 0.020233 m/pixel. Para cada estrato com suporte, teto de mean abs C−B = valor baseline no JSON +0.01 m. Valores internos sem arredondamento são normativos; arredondamento das tabelas é apenas apresentação. São guardas de preservação: exceder o envelope não prova erro real, mas impede aceitação automática sem uma hipótese e endpoint externo previamente qualificados.

Estado baseline: **GATE_A=PASS**, B/D/E/F=BASELINE_ANCHOR (limites medidos, sem candidata), **GATE_C=NOT_ASSESSABLE**. O protocolo não concede um selo de qualidade absoluta ao próprio baseline.


A caracterização nativa registra source-zero por célula nativa mais próxima;
isso não equivale a B_current==0 depois do bilinear. O suplemento
`zero_domains.json` separa os domínios: ocean_core tem 66.564 zeros em ambos;
a ROI historical_positive_extreme tem 36.624 células nativas zero, mas
35.883 pixels de base zero; 741 células nativas zero recebem base bilinear não
zero. A mean abs C nessa seleção nativa (0.156717 m) inclui mistura bilinear
perto da transição, e **não** é amplitude da rede: mean abs C−B nesses pixels
é 0.012549 m; no domínio B==0, mean abs C é 0.012573 m. Essa diferença de
suportes não deve ser convertida em vazamento de NoData nem erro em água.

O bilinear diagnóstico direto difere mais de B_current no multichunk
(mean abs 0.011992 m), pois B_current final é a base observada ponderada no
mosaico dos chunks, com suas grades/transfers. Cada base **local** foi relida
pela rotina produtiva com diferença máxima zero. Portanto C−B_current e
C−bilinear direto são comparações diferentes também nesse controle.

Plano versus íngreme: flat_land tem mean abs C−B=0.013098 m e steep_rough
0.013101 m; moderate_slope=0.016843 m. A intervenção não cresce monotonicamente
com inclinação/rugosidade. O slope médio da base é zero no oceano e o slope
médio introduzido pela SR é 0.019774°, uma alteração de consistência local,
sem evidência de terreno subaquático recuperado.

Os JSONs completos incluem estatísticas de todos os estratos e derivados,
correlações, frequências, fronteiras, máscaras e custo. As tabelas deste relatório
não substituem denominadores, masks e provenance dos arquivos estruturados.

## 9. Gates congelados de aceitação e regressão

Não há composite score. Estados: PASS, FAIL, NOT_ASSESSABLE e UNAVAILABLE.
Uma métrica ausente nunca é imputada como zero/melhoria. O baseline é a âncora
dos limites de preservação; isso não é declaração de que ele é cientificamente
ideal. Uma variante pode passar preservação e continuar sem evidência de melhora.

Definir, por ROI, **q=max(0.01 m, 2×ULP_float32(max|B|))**, calculado no baseline.
Aqui o centímetro domina; o valor por ROI está em `scorecard.json`.
`acceptance_gates.json` registra a aplicabilidade dos gates. Em particular,
o campo numérico `water_mean_abs_ceiling_m` do scorecard bruto só é aplicável
a ocean_core, onde o proxy foi validado; em qualquer outra ROI ele é
**NOT_ASSESSABLE_NO_VALIDATED_WATER_MASK**, inclusive quando houver source-zero. Esse quantum
é precisão operacional da composição/exportação, **não** incerteza do terreno.
Replays produziram igualdade exata; a tolerância de determinismo no mesmo
ambiente é portanto zero. Os envelopes de borda usam diferenças de primeira
ordem (até 2q) e segunda ordem (até 4q), pela soma dos valores absolutos dos
coeficientes de diferenças finitas; não foram escolhidas percentagens depois
de ver uma variante.

| Gate | Decisão predefinida |
|---|---|
| GATE_A — integridade | obrigatório/binário: hashes/contrato correto; grid e máscara esperada idênticos; NaN/Inf novo=0; vazamento inválido→válido=0; output válido; duas execuções iguais no mesmo ambiente. Qualquer falha invalida o benchmark da variante |
| GATE_B — regressões severas | avaliar cada ROI e cada estrato com suporte comum; nenhuma classe pode ser omitida por piorar. Para endpoints de preservação C−B, aumento de mean_abs≤q e máximo≤máximo baseline+q; para diferenças de primeira derivada≤baseline+2q; segunda≤baseline+4q. Contagem válida não pode cair. Esses são limites conservadores de estabilidade, não testes de verdade do terreno |
| GATE_C — qualidade principal | NOT_ASSESSABLE para elevação real sem referência; é proibido substituí-lo por proximidade ao interpolador. Futuro endpoint externo exige referência e avaliação bloqueada com CI por blocos, efeito mínimo maior que ruído/referência/quantização, registrado antes das variantes |
| GATE_D — geomorfologia | PASS apenas como preservação quando diferenças candidata−baseline de slope/curvatura/roughness/TPI/relief estiverem no envelope propagado de q; excedência bloqueia aceitação automática e exige hipótese/justificativa previamente registrada. Sinal/detalhe visual não aprova |
| GATE_E — hidrologia/consistência | não aumentar pits robustos nem perder downslope robusto, conforme banda ambígua de quantização descrita abaixo. Não pode aprovar HYDROLOGIC_ACCURACY; fill/rede/conectividade indisponíveis |
| GATE_F — seams/bordas | para cada fronteira suportada, SEAM_SCORE candidata≤baseline+2q m/pixel; primeira derivada≤baseline+2q; segunda≤baseline+4q; amplitude de borda/máximo de correção≤baseline+q. Mesmo grid, bins e denominadores; métricas indisponíveis não são PASS |

A tolerância SEAM_SCORE de 2q é uma guarda conservadora ancorada no quantum
da primeira diferença. Como o score subtrai duas médias, não é o limite
máximo teórico para qualquer perturbação de amplitude q (esse seria 4q).
Mantém-se a guarda mais estrita e registra-se a distribuição completa para
não confundir FAIL de preservação com prova de perda de acurácia.

Regra de propagação GATE_D: no mesmo stencil, testar diretamente perturbação
candidata−baseline e seus derivados. Limite de gradiente é q×norma por linha da
base inversa (soma dos coeficientes centrais); limite de slope é arctan do limite
do gradiente em graus (Lipschitz da função atan). Laplaciano usa q vezes soma
dos módulos dos coeficientes do stencil físico, incluindo termo misto. Roughness
populacional muda no máximo q e relief no máximo 2q se cada elevação muda ≤q.
TPI normalizada pode ser instável em plano: onde std≤q, não usar diferença
normalizada como gate; usar deslocamento local em metros≤2q. Onde std>q, usar
intervalo resultante de perturbar z e médias/std nos limites ±q. Aspecto nunca
é gate primário; só com slope≥2° e suporte comum. Esse gate de preservação não
é um mandato de copiar interpoladores; uma hipótese que vise mudar morfologia
precisará do endpoint independente do GATE_C para justificar a mudança.

Regra GATE_E: comparar nas mesmas células, separando **robustas** (diferenças
de altura a todos os oito vizinhos fora da faixa ±2q) e ambíguas (dentro dela).
Mudança de contagem robusta de pits para pior=0; perda robusta de downslope=0.
Reportar o conjunto ambíguo e seu máximo orçamento de trocas (sua contagem),
sem considerá-lo evidência positiva. A fração total deve ser acompanhada de
numerador/denominador. Os JSONs fornecem baseline de pits e flats; esse teste
pareado robusto será executado quando existir uma candidata, sem recalibrar q.
Não se supõe que eliminar pit seja sempre desejável.

Antes de existir referência, o veredito máximo permitido é **aceita para
estabilidade/consistência da hipótese declarada**, nunca “SR mais acurada”.
Para aceitar **melhoria científica de elevação**, C tem de ser avaliável e
positivo, A obrigatório, B/D/E/F sem regressão inaceitável. Gates sem cobertura
devem ser supridos ou restringir explicitamente o domínio do claim.

Para referência futura, os limites de regressão MAE/RMSE por estrato ainda são
**NOT_CALIBRATABLE_WITH_CURRENT_DATA**: dependem da incerteza e co-registro da
referência, repetibilidade e efeito mínimo relevante. Não são substituídos por
5% arbitrários. Calibrá-los numa fase de qualificação de dados, congelá-los,
e só então iniciar candidatas/treino. Uma melhoria global com dano forte em
qualquer estrato é rejeitada; suporte insuficiente implica inconclusivo.

Custo: registrar qualidade e custo em colunas separadas. Não há orçamento de
produção/SLA e repetição suficiente de wall time para gate numérico defensável
de runtime/memória; **COMPUTE_BUDGET=NOT_CALIBRATED**. Comparar máquina, threads,
warmup, cache e três ou mais repetições futuras, separando download, alinhamento,
forward, merge e export; pré-registrar o orçamento antes de alegar eficiência.
Não converter o custo offline em latência SaaS.

### Template de comparação para próximas versões

| Eixo | BASELINE | VERSÃO A | VERSÃO B |
|---|---|---|---|
| Integridade | PASS neste ambiente/corpus | preencher | preencher |
| Altimetria GLOBAL e por slope/roughness | NOT_ASSESSABLE | não preencher como erro real sem referência | idem |
| Geomorfologia por ROI/estrato | estatísticas seção 8 / JSON | mesmos stencils e máscaras | idem |
| Hidrologia/consistência | pits/flats/downslope medidos | mesmos denominadores e banda ambígua | idem |
| Seams/bordas | seção 8, eixos e suportes explícitos | comparar ao mesmo local + limite | idem |
| Água/NoData | ocean_core / máscaras / domínios zero distintos | aplicabilidade explícita | idem |
| Runtime/memória | replay CPU medido; E2E indisponível | mesmo escopo; repetir para eficiência | idem |
| Veredito | âncora; qualidade absoluta não avaliada | PASS/FAIL/inconclusivo por gate | idem |

`scorecard_template.json` fornece a estrutura vazia correspondente, sem criar
valores fictícios para versões futuras ou imputar ausência de referência.

## 10. CLAIMS_PERMITIDOS

- “A SR difere da base/bilinear/B-spline alinhada em X, neste domínio válido.”
- “O residual tem esta distribuição por slope, roughness, curvatura e posição.”
- “O SEAM_SCORE é X neste grid/fronteira; uma variante reduziu o mesmo endpoint.”
- “Preserva a máscara, finitude e grid neste corpus e ambiente.”
- “Apresenta alteração de slope/PSD/pits locais em relação ao baseline interno.”
- “Tem este custo de replay CPU nas entradas congeladas.”

## 11. CLAIMS_PROIBIDOS

- “SR é X% mais acurada” ou “tem RMSE altimétrico real de X”.
- “Recupera melhor o terreno real” sem referência independente qualificada.
- “Supera B-spline em accuracy”; B-spline não é ground truth.
- “Mais high-frequency/residual/detalhe visual implica melhor SR”.
- “Mais semelhante ao histórico implica qualidade”; C_hist não é alvo.
- “Menos sinks/canais derivados prova drenagem correta” sem controle externo.
- “Fonte-zero é água/NoData em geral”; “flat_land é terra validada em cada pixel”.
- “Nove ROIs/todos os tiles são amostras independentes”, “generaliza globalmente”.
- “Precisão centimétrica de exportação é acurácia centimétrica do terreno”.
- “Tempo do replay é latência ponta a ponta” ou “máscara de cena é cloud mask por pixel”.

## 12. Protocolo obrigatório S02-I02+

```text
SR_BASELINE_S02_V1 + inputs/corpus/config congelados
    ↓
uma hipótese escrita, endpoint e efeito mínimo pré-registrados
    ↓
uma mudança mínima e identificada; uma variável por ablação
    ↓
mesmo corpus, máscaras, cenas, denominadores e métricas
    ↓
scorecard BASELINE / A / B, todas as métricas e estratos
    ↓
GATE_A → GATE_B → GATE_C/D/E/F, com indisponibilidade explícita
    ↓
aceitar no domínio autorizado / rejeitar / inconclusivo
```

Cada variante deve guardar git SHA e diff, checkpoint/config hashes, seed,
versions, hardware/threads, timestamps, inputs, ROI manifest, outputs/hashes,
tempo/memória e motivo da decisão. A baseline não é reamostrada/ajustada para
facilitar uma candidata. Perturbações que mudem grid ou máscaras exigem um
experimento separado com contrato explícito antes dos resultados.

Pré-registro: hipótese, intervenção, endpoint primário, estratos, controles,
limites, riscos de falha, custo aceitável e stopping rule. Não escolher ROI,
métrica, threshold ou ganho depois de ver a candidata. Reportar também
ablação nula, falhas e tentativas, com controle de multiplicidade quando houver
múltiplas hipóteses. Usar DEV para escolha; avaliar EVAL uma vez por decisão,
registrando consumo do holdout e substituindo-o quando a reutilização causar
adaptação. Não treinar até a separação e a referência serem qualificadas.

Para replay das entradas congeladas, reconstruir cada chunk com os tensores
capturados, verificar concordância dos overlaps e cobertura; o script atual
já faz essa autenticação e a conferência do merge. Uma futura variante pode
usar essas mesmas entradas, mantendo o baseline em execução separada. Para
conclusão ponta a ponta, também reexecutar e instrumentar todos os estágios
de mosaico/repair/export nas duas versões, com assets Sentinel fixos. Isso
não é requisito de forense histórica nem uma melhoria iniciada nesta etapa.

## 13. Reprodutibilidade e arquivos

```powershell
.venv/Scripts/python.exe -m ruff check scripts/establish_sr_scientific_baseline.py
.venv/Scripts/python.exe -m ruff format --check scripts/establish_sr_scientific_baseline.py
.venv/Scripts/python.exe scripts/establish_sr_scientific_baseline.py `
  --output-dir outputs/diagnostics/S02-I01-scientific-baseline-repeat-01
```

O diretório precisa ser novo e estar em outputs/diagnostics. A rodada final
foi executada entre 2026-10-14T13:03:17.930005Z e 13:05:31.212840Z
(10:03–10:05 no horário do usuário). O tempo total inclui inventário/hashes,
não deve ser confundido com runtime do modelo. As duas repetições geraram
126/126 comparações exatas de forwards, 1.581.580 observações brutas por
passagem; o merge de P_candidate também coincidiu exatamente.

Os suplementos e tabelas usam os scripts diagnósticos arquivados em
`outputs/diagnostics/S02-I01-report-support/`: `build_tables.py` lê os JSONs
finais e gera tabelas/coverage/global; `check_zero_domains.py` mede os dois
domínios zero e emite a aplicabilidade dos gates. O segundo grava manifest
próprio antes da execução, sem forward. `final_validation.json` e
`delivery_manifest.json` registram a verificação e hashes da entrega, incluindo
os suplementos posteriores ao manifest_after principal. Esses arquivos
não alteram o baseline numérico.

Foram preservadas tentativas de desenvolvimento do **diagnóstico**, não
variantes SR: `S02-I01-scientific-baseline-incomplete-01` (serialização de
NoData NaN; JSON parcial inválido), `...-incomplete-02` (argumento keyword-only
do runner; inventário completo, sem métricas ROI) e
`...-validation-03` (rodada completa de validação, substituída pela correção
que impede um centro de footprint Y idêntico de ser chamado seam).
`S02-I01-diagnostic-validation` contém preflight oceânico/multichunk. Cada
rodada usou diretório novo; nenhuma sobrescreveu capturas S01. A recusa de
output existente foi testada com exit 2 e está em `overwrite_refusal.txt`.
Nenhuma seleção dependia de uma candidata futura ou de ganho de qualidade.

O diretório precisa ser novo e estar em outputs/diagnostics. O script recusa
overwrite e HEAD/branch/checkpoint diferentes do baseline. Cada repetição
produz novo manifest; timestamps/runtime/hashes dos relatórios podem variar,
entradas e resultados numéricos determinísticos devem coincidir. Os sete
roots locais precisam existir como inventariados para repetir o mesmo catálogo;
portabilidade exige copiar inputs com hash preservado e registrar paths novos.

Outputs ignorados pelo Git conforme política existente em `.gitignore`:
`outputs/diagnostics/S02-I01-scientific-baseline/`. Não alterar a política.
Manifests antes/depois autenticam checkpoint, insumos, conteúdo rastreado,
S01 e outputs. Checks analíticos em `analytic_checks.json`: plano conhecido,
pit isolado, seam de degrau conhecido, aspecto circular e estatísticas finitas.
Não foram adicionados helpers produtivos ou suíte de testes duplicando código.

## 14. Respostas objetivas e limitações antes de treino

1. Baseline: **SR_BASELINE_S02_V1**, SHA/checkpoint da seção 2, entradas I06 autenticadas.
2. Corpus: nove ROIs preservadas + estratos nativos congelados; cobertura detalhada na seção 8.
3. DEV/EVAL defensável: **não**, `INSUFFICIENT_DATA`; nenhuma independência artificial por tiles.
4. Ground truth independente: **não disponível/validado** no escopo.
5. Referência válida: **nenhuma**; source, B-spline, histórico e drenagens derivadas não são truth.
6. Claims proibidos sem referência: acurácia, erro real, recuperação do terreno e superioridade altimétrica.
7. Primárias atuais: integridade, preservação, determinismo, seams/bordas; acurácia NOT_ASSESSABLE.
8. Secundárias: derivados geomorfológicos, PSD/gradientes, pits/flats, correlações e custo.
9. Regressão: cada ROI/estrato, máscaras, correção extrema, seams, bordas, derivadas e consistência local.
10. Gates: A–F, com C não avaliável sem endpoint externo; ausência não vira PASS.
11. Estratos: slope, roughness, curvatura, elevação, TPI/valley, zero/validade/água quando conhecida, cena e fronteiras.
12. Invalidação automática: contrato/hash incorreto, novo não finito, grid/CRS errado, máscara corrompida,
    output ilegível, determinismo inesperado, alteração protegida ou borda acima do envelope de segurança.
13. Seams: valores e interpretação na seção 8; score mensurável não prova causalidade nem erro do terreno.
14. Bordas: seção 8; há perturbação associada a contexto e limitações do controle sul, sem criar nova correção.
15. Plano versus íngreme: seção 8; amplitudes de correção não são função monotônica do relevo nem qualidade.
16. Água/zero/NoData: seção 8; zero válido é corrigido, proxy oceânico local não é máscara de água geral.
17. Hidrologia defensável: pits locais/flats/downslope como consistência; acurácia/rede/volume indisponíveis.
18. Antes de treino: referência independente com datum/época/semântica/uncerteza, regiões independentes,
    DEV/EVAL por domínio, cobertura costa/água/NoData real, proveniência/target de treino,
    prevenção de vazamento source/treino/referência, gates altimétricos e orçamento computacional calibrados.

O corpus técnico e o protocolo estão congelados. A falta de referência e de
split limita decisões futuras; não justifica reabrir a investigação histórica
nem implementar ajuste de SR nesta etapa. **S02-I02 não foi iniciada.**

## 15. Validação final

Verificação final em `final_validation.json`:

- Branch e HEAD/origin feature preservados em `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`.
- `main` e `v1.0.0^{}` preservados em `dd292f0060d234f19fc1a9ac9302231aac763d01`.
- SHA256 do checkpoint conferido novamente e inalterado.
- 1.958 arquivos protegidos idênticos entre snapshot inicial da tarefa e snapshot
  final; o benchmark final re-hasheou esse conjunto e os 710 datasets ao terminar.
  Inclui **1.688 arquivos S01**, preservados byte a byte. Os sidecars externos
  source/SR/B-spline também foram conferidos novamente.
- Zero diff rastreado/produtivo, zero staged; nenhuma alteração de arquitetura,
  checkpoint, canais, normalização, máscara, interpolador, threshold, feather,
  repair ou export. Nenhuma alteração de main/tag, treino, fine-tuning, commit,
  push ou merge.
- 126 forwards ×2 com igualdade exata; bases locais e merge também conferidos.
  Nenhum novo NaN/Inf válido ou vazamento local para inválidos observado.
- Checks analíticos de plano, pit, seam conhecido, aspecto circular e estatísticas
  passaram. Ruff check e Ruff format --check do script diagnóstico passaram.
  Não foram adicionados helpers reutilizáveis produtivos; não se repetiu a suíte
  produtiva por uma mudança restrita a diagnóstico/documentação.
- Recusa de output-dir existente verificada (exit 2). Os resultados anteriores
  das tentativas e todos os arquivos S01 permaneceram conservados.

Arquivos novos no escopo versionável:

```text
docs/V1_1_S02_SCIENTIFIC_BASELINE.md
scripts/establish_sr_scientific_baseline.py
```

Artefatos ignorados criados: diretório final `S02-I01-scientific-baseline/`
(manifests antes/depois, inventário, compatibilidade, corpus, thresholds,
reamostragens, nove resultados ROI, checks analíticos, scorecard, Markdown,
coverage/global, domínios zero, gates, template, validação e hashes da entrega),
`S02-I01-report-support/`, `S02-I01-diagnostic-validation/`, duas tentativas
incompletas e a rodada de validação substituída, descritas na seção 13.
A lista exata de arquivos/hash da entrega está em `delivery_manifest.json`.

Git status:

```text
?? docs/V1_1_S02_SCIENTIFIC_BASELINE.md
?? scripts/establish_sr_scientific_baseline.py
```

Entrega para revisão. A S02-I01 encerra aqui; não iniciar S02-I02 automaticamente.

