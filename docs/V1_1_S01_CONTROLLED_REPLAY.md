# V1.1 S01-I06 — Replay controlado da inferência

## Call graph real identificado antes da instrumentação

Inspeção realizada sobre HEAD `4bffa86`, branch `feature/hydrology-sr-v1.1`,
working tree inicialmente limpo. Os nomes abaixo foram conferidos no código
atual; descrições anteriores não substituem essa inspeção.

```text
scripts/run_real_local_pipeline.py::main
  interfaces/local_pipeline.py::run_real_local_pipeline
    _build_default_executor
      PyTorchModelRunner (SMP U-Net ResNet34, checkpoint real, CPU)
      StacSentinelProvider
      RasterioRealInputStackBuilder
      TiledSuperResolutionRunner + TilePlanner (CLI: 128 / overlap 16)
      RealPipelineExecutor
      RasterioChunkedRealPipelineExecutor (10 arcmin / overlap 45 arcsec)
    RasterioChunkedRealPipelineExecutor.execute
      bbox override ou <=1 chunk -> delegate.execute
      múltiplos chunks -> plan -> delegate.execute por expanded_aoi
        RealPipelineExecutor.execute
          read_fabdem
            _raster_spec_for_processing_aoi
            GridAlignmentService.build_target_grid (10, CRS do source)
            _target_grid_window_from_global_grid
            _read_preprocessed_fabdem_band
              read/read_masks, nodata/finitude, zero_is_nodata explícito
              source float32 * escala -> numpy.round(2)
              bilinear elevação / nearest validade, halo de 1 pixel nativo
          StacSentinelProvider.fetch_sentinel2
            POST /search: bbox WGS84, dates, cloud, collection, limit
            ordenar candidatos por cloud -> primeiro com B02/B03/B04/B08
          align_sentinel2_scene -> _align_sentinel_asset
            _reproject_dataset_band (bilinear)
            NDVICalculator.calculate -> _safe_ndvi
          build_from_aligned -> StackBuilder.build
            schema order, máscaras por canal, escala espectral uma vez
          ModelInput.from_stack
          TiledSuperResolutionRunner.predict
            TilePlanner.plan_for_input
            _slice_model_input
            PyTorchModelRunner.predict
              _validate_model_input -> _load_model
                load_deepdem_smp_unet_checkpoint
                  strip_state_dict_prefix -> build_deepdem_smp_unet
                  load_state_dict + strict key gate -> to(device) -> eval()
              torch.tensor([values], float32, device)
              torch.inference_mode -> loaded.model(tensor)
              _output_to_grid (sem ganho/offset/denormalização)
              ModelOutput (valida finitude)
            _merge_tile_output -> _merge_feather_tile_output
            _finalize_merge (soma ponderada / pesos)
          finalize_residual_model_output
            stack invalid -> -9999
            candidata não finita ou abs(candidata)>50 -> correção 0
            round(float(base)+correção, 2) em Python float
          OutputValidator.validate -> CogExporter.export (float32)
      _write_chunk_atomically (elevações já compostas/arredondadas/exportadas)
      _mosaic_outputs -> _blend_chunk_with_feather
        excluir nodata/não finitos, near-zero na faixa de borda 32 pixels
        máscara geométrica expanded_aoi, pesos distância à borda + 1
        dados por nearest, pesos por bilinear, blend acumulado float32
      _repair_mosaic_with_reference_dem (MDT source escalado/round/bilinear)
      _apply_original_dem_mask_to_mosaic (nearest)
      numpy.round(mosaic, 2) float32 -> CogExporter.export
```

A opção bbox não ativa uma versão diferente do modelo; ela evita a divisão
espacial no executor atual. Para o controle multichunk, uma janela nativa do
source foi entregue como dataset de entrada, sem alterar seus valores ou
reamostrar previamente. O pipeline real construiu os grids. Isso limita
a alocação global do mosaico à ROI, pois o executor atual aloca o grid do
input completo durante o mosaico/reparo. Não será passado o mosaico inteiro
sem bbox ao executor multichunk.

## Semântica de estágios conferida no código

`B_current` local é o canal `dem_base` entregue ao finalizador. `X` é cada
tensor [1,7,H,W] entregue ao forward, incluindo o contexto do tile. Não se
confunde o stack completo pré-tiling com um tensor que chegou ao forward.
`P_raw` é a saída desse forward. O runner a converte para grade sem alterar
a amplitude; o tiler mescla várias saídas antes da composição. Portanto
`P_candidate` é o residual mesclado, e não cada tensor bruto isolado.

`A_local` é a correção finita aceita no domínio válido do stack, após o teste
estrito `abs(P_candidate)>50`. ±50 são aceitos. Rejeição substitui por zero,
sem clipping. `U_local` é a soma Python float antes de round; o exportador
converte a elevação arredondada para float32. Nodata fica fora das métricas
físicas de fechamento. O DTO normalmente recusa NaN/Inf antes do finalizador;
a guarda de não finitos do finalizador também existe e foi testada isoladamente.

No multichunk, o pipeline mescla elevações já quantizadas, com pesos que
dependem de validade/near-zero da saída. Uma decomposição rigorosa deve separar
base ponderada, correções locais ponderadas, quantização local/export,
acumulação float32, substituição por referência e máscara final. Não se assume
que o mosaico seja o blend puro de resíduos brutos.

Não há filtro de 50 m aplicado separadamente a cada forward. Um P_raw de
tile acima de 50 pode participar de uma média cuja candidata seja <=50;
nessa circunstância influencia a correção aceita. Uma candidata mesclada
acima de 50 é descartada no finalizador.

## Contrato de canais, máscara e aquisição

A ordem real, do schema consumido por StackBuilder e validado pelo runner, é:
`dem_base`, `red`, `green`, `blue`, `nir`, `ndvi`, `nodata_mask`.
O tensor inteiro é float32. O dtype uint8 da máscara no schema não é o dtype
entregue ao forward. Canal 7 tem 1 para MDT válido e 0 para MDT inválido;
não é água, nuvem nem validade espectral conjunta. Bandas espectrais inválidas
são preenchidas com zero separadamente, sem inverter a validade do MDT.

Source: fator explícito 0.01, round float32 antes de bilinear. RGB/NIR:
B04/B03/B02/B08 alinhados, fator 0.0001 do schema. NDVI é calculado sobre
bandas alinhadas antes desse fator, `(NIR-Red)/(NIR+Red)`, com denominador
protegido por epsilon 1e-6 preservando sinal e clipping [-1,1]. Não há SCL/
cloud mask por pixel na chamada real; cloud filter seleciona cenas.

P_raw tem unidade bruta da rede sem normalização inversa. O pipeline trata
esses números como metros; a unidade física do target de treinamento continua
não comprovada apenas pelos pesos. Esse limite é preservado no relatório.

## Classificação da execução e limites

Uma execução instrumentada que passe pelo caminho real é classificada
`exact_current_pipeline_replay`. Ela não será chamada de replay histórico:
Sentinel, grid, chunks/máscaras e montagem histórica não foram autenticados.
As coordenadas históricas são âncoras espaciais. Ausência de reprodução de
um artefato não prova que nunca ocorreu. ROIs não representam estatística
global. B-spline não é truth; não há conclusão de acurácia altimétrica ou
qualidade hidrológica. Nenhuma ablação ou tratamento científico foi alterado.

## Instrumentação e prova de invariância

Dois módulos produtivos receberam somente observação opcional, com
`diagnostic_observer=None`: `application/workers/real_pipeline_execution.py`
e `infrastructure/raster/chunked_executor.py`. Os eventos registram stack,
composição local, export, pesos reais do blend, mosaico pré-reparo, referência
de repair e mosaico pré-rounding. Snapshots de arrays do executor de chunks
são cópias protegidas contra escrita, sem expor buffers produtivos mutáveis.

O diagnóstico usa o executor construído por `_build_default_executor`.
Um decorator associa cada `ModelInput` à chamada, e hooks de entrada/saída
capturam o tensor na chamada real do módulo PyTorch. Nenhum hook retorna
substituição. Não há segunda arquitetura, preprocessing ou forward DeepDEM.
Os hooks são removidos antes dos replays e ao terminar cada ROI.

A fixture `tests/fixtures/controlled_replay_pre_observer.py` conserva o
finalizador e blend numérico anteriores à instrumentação, extraídos de
`4bffa86`. Os testes comparam esse código congelado com o caminho atual,
com observer ausente e presente, incluindo ±50, valores externos ao threshold,
NaN/Inf na guarda isolada, máscaras, quantização e feathering. Ela é somente
uma referência de regressão em testes.

Na ROI real `ocean_core`, houve outra passagem sobre o MESMO stack adquirido,
com o mesmo runner/tiler/finalizador/exportador e sem hooks/observer. Valores
do modelo composto, pixels exportados e bytes do GeoTIFF foram exatamente
iguais; max/mean/RMSE da diferença dos pixels = 0. Não houve nova aquisição
STAC nessa comparação.

## Proveniência executada

Execução real iniciada em `2026-10-08T13:43:35.758370+00:00`, na branch
`feature/hydrology-sr-v1.1`, HEAD
`4bffa86cb7bee1ac19753cd48c98ba0571c0338b`. O working tree estava limpo antes
da tarefa; durante o experimento continha somente os arquivos da própria I06,
sem commit. Os hashes de cada arquivo Python executado estão no manifest.

Status científico: **`exact_current_pipeline_replay`**, nove ROIs executadas.
Isso não altera `base_reconstruction=approximate` do histórico, nem transforma
`R=C-B` histórico em residual bruto autenticado.

Checkpoint `models/deepdem_model.ckpt`, 293676105 bytes:

```text
47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd
```

SMP U-Net/ResNet34, decoder 256/128/64/32/16, 7 entradas, 1 saída, epoch 15,
global_step 195. Carregamento estrito, zero missing/unexpected keys, sem pesos
externos do encoder. `eval()`, `torch.inference_mode`, grad desabilitado;
CPU com uma thread. Python 3.12.4, PyTorch 2.13.0+cpu, NumPy 2.4.6,
Rasterio 1.5.1, GDAL 3.12.4. Não há `hyper_parameters` no checkpoint.

Hashes dos inputs source/SR/B-spline e checkpoint foram verificados antes
e depois. `main` e `v1.0.0` permaneceram em
`dd292f0060d234f19fc1a9ac9302231aac763d01`; HEAD também não mudou.

O primeiro comando concluiu todas as capturas e verificações, mas encontrou
erro de serialização de um booleano NumPy ao montar o Markdown raiz. Nenhuma
captura foi perdida. A emissão foi corrigida e executada com
`--finalize-captured-run`: autentica os quatro inputs, referências Git,
NPZs e hashes lógicos de X; lê os `stage_stats.json` já gravados e emite somente
os dois relatórios raiz ausentes. Nenhuma nova inferência ou aquisição foi
executada, e nenhum tensor/TIFF anterior foi sobrescrito. O relatório registra
separadamente os hashes do código da execução e da finalização. O timestamp
`finished_at_utc` desse relatório é o da finalização documental.

## Seleção e resultados reais por ROI

Seleção determinística, seed 42, grade candidata no raster histórico; as ROIs
de terreno reutilizam `SourceTerrain`/`classify_terrain` e os thresholds I04:
roughness 4.020310575 e 11.858512018 m; curvature −0.000459557094 e
+0.000525580812 m⁻¹. As classes de slope continuam 0–2, 2–5, 5–15, 15–30,
≥30°. Valley-like mantém a definição anterior. A fração de seleção refere-se
à janela histórica candidata; as frações no grid atual são recalculadas e
registradas separadamente. As ROIs não são classes homogêneas.

`ocean_core` apresentou suporte nativo contínuo de zeros válido de 221×221
células ao redor do centro. `steep_rough` contém 46.998% de slope ≥30° e
87.265% de roughness high na grade atual. `valley_like` contém 22.768% da
classe valley-like, sem redefini-la. `flat_land` tem 100% de roughness low
no domínio classificado. Coordenadas abaixo são longitude/latitude WGS84.

| ROI | Longitude | Latitude | Grid final W×H | MAE P_raw | MAE A_effective | Min/max P_raw |
|---|---:|---:|---:|---:|---:|---|
| ocean_core | −48.113846 | −26.300625 | 258×258 | 0.015602 | 0.013083 | −0.127592 / +0.163418 |
| flat_land | −48.655017 | −26.092518 | 258×258 | 0.015575 | 0.013056 | −0.127618 / +0.163458 |
| moderate_slope | −49.891978 | −26.922701 | 258×258 | 0.019408 | 0.016847 | −0.139366 / +0.160561 |
| steep_rough | −49.273497 | −27.883575 | 259×258 | 0.016456 | 0.012908 | −0.165187 / +0.132739 |
| valley_like | −48.732327 | −27.198088 | 258×258 | 0.015478 | 0.012930 | −0.127130 / +0.164254 |
| historical_positive_extreme | −48.492645 | −27.791801 | 258×258 | 0.015665 | 0.013001 | −0.127581 / +0.163419 |
| historical_south_edge_interior | −49.400435 | −27.999895 | 258×129 | 0.013756 | 0.008813 | −0.161985 / +0.120446 |
| historical_south_edge_boundary | −49.400435 | −27.999895 | 258×258 | 0.012957 | 0.007586 | −0.163337 / +0.156274 |
| multichunk_control | −49.891978 | −26.922701 | 2006×258 | 0.018190 | 0.015157 | −0.134489 / +0.142253 |

P_raw está na unidade numérica bruta não autenticada do treinamento;
A_effective está na convenção métrica da composição atual. MAE significa
mean absolute amplitude contra zero. P_raw inclui observações repetidas de
halo/chunk; A_effective usa pixels finais elegíveis. Seus denominadores não
são intercambiáveis. Foram 126 forwards capturados, 1581580 observações
brutas, todas finitas. Os grids de 258/259 resultam do recorte/alinhamento real
de pedidos de aproximadamente 256 pixels, sem mudar a resolução de 10
unidades EPSG:3857. O controle interior não realizou o papel solicitado.

### Aquisição Sentinel real

Earth Search `https://earth-search.aws.element84.com/v1`, collection
`sentinel-2-l2a`, janela autorizada 2026-08-01 a 2026-08-31, cloud ≤30%.
Não houve substituição sintética nem fonte alternativa. Os assets selecionados
B02/B03/B04/B08 estão integralmente identificados por URI em cada manifest.
Headers reais: EPSG:32722, resolução nativa 10×10, uint16, nodata 0,
scales 1 e offsets 0 no GeoTIFF. Alinhamento bilinear pelo pipeline.

| Item | Data | Cloud % | ROIs |
|---|---|---:|---|
| S2B_22JGR_20260821_0_L2A | 2026-08-21 | 0.031330 | ocean_core |
| S2B_22JGS_20260821_0_L2A | 2026-08-21 | 1.497580 | flat_land |
| S2B_22JER_20260801_0_L2A | 2026-08-01 | 2.768853 | moderate_slope; multichunk 0 |
| S2B_22JFQ_20260801_0_L2A | 2026-08-01 | 6.532069 | steep_rough; ambos controles sul |
| S2B_22JGQ_20260821_0_L2A | 2026-08-21 | 0.009976 | valley_like; extremo positivo |
| S2B_22JFR_20260801_0_L2A | 2026-08-01 | 17.053156 | multichunk 1 |

Horários completos e assets, masks/nodata, CRS/transform e configurações
estão nos JSONs. Cloud filtering da cena não equivale a uma máscara de nuvens
por pixel. A seleção Sentinel histórica continua não autenticada.

### Tensor e máscaras observados

X é float32/CPU `[1,7,H,W]`; a primeira chamada tem 144×144, exceto no
controle interior sul (129×144), incluindo contexto real. Há janelas parciais:
no ocean_core, por exemplo,
144×146, 146×146, 18×144 e 18×18. Não se removeu contexto manualmente.
Cada forward tem NPZ próprio, hashes do arquivo/dados/conteúdo lógico,
nomes de canais, shape, dtype, estatísticas, modelo/device/grad e proveniência.
O `input_tensor.npz` no topo da ROI é hardlink do primeiro tensor exato;
não representa o stack inteiro não entregue à rede.

Na primeira chamada oceânica, B=0 em 20736 células e a máscara=1 em todas.
As médias red/green/blue/nir foram 0.021722/0.027229/0.035795/0.020437;
NDVI médio −0.029265. Todos esses canais espectrais tinham valores válidos.
Isso prova a entrega do Sentinel ao forward com base zero; a contribuição
causal específica de cada canal não foi isolada, pois não houve ablação.

Todas as ROIs locais apresentaram zero source-invalid e zero output-invalid.
No controle sul de borda, um pixel de blue era espectralmente inválido com
DEM válido: não foi convertido em máscara do modelo. No multichunk, 2544
pixels source-invalid nas grades locais, contando sobreposição, e 2263
output-invalid no mosaico, sem reinterpretá-los como oceano. Source validity,
source nodata, cobertura da leitura, proxy de zero, validade espectral, canal
do modelo e máscara final são registrados separadamente. Não há máscara de
água ou de nuvem adicional.

### Oceano

Resultado obrigatório: **D quanto à explicação dos zeros históricos**.
O experimento atual identifica diretamente um caso que não corresponde à
premissa de zero preservado: P_raw pequeno porém não zero foi aceito e
aplicado, sem anulação por máscara. MAE bruto 0.015602; 69.2223% das
observações têm |P_raw|>0.01. A_local=A_effective, MAE 0.013083, nenhuma
rejeição/máscara; C_current MAE 0.012613 m, intervalo −0.12 a +0.16 m.
Só 7.132985% dos pixels finais são exatamente zero, por rounding, contra
99.718413% de R histórico exatamente zero no proxy oceânico. O canal 7 não
distingue esse oceano: vale 1. Nenhuma dessas medições autentica o mecanismo
que produziu os zeros do mosaico antigo.

### Terreno

| ROI | Slope médio ° | Rugosidade média m | MAE P_raw | MAE A_effective |
|---|---:|---:|---:|---:|
| flat_land | 0.463574 | 0.532579 | 0.015575 | 0.013056 |
| moderate_slope | 7.336947 | 7.986692 | 0.019408 | 0.016847 |
| steep_rough | 27.418945 | 38.217780 | 0.016456 | 0.012908 |
| valley_like | 7.489897 | 8.052260 | 0.015478 | 0.012930 |

P_raw e A_effective **não crescem monotonicamente** de flat a moderate a
steep, apesar do crescimento da rugosidade média. O padrão nessas ROIs é
inconsistente com o crescimento forte do R efetivo histórico por slope;
não constitui teste global nem atribuição causal. Valley-like é uma ROI
mista: não se atribui sua média somente aos 22.768% da classe.

### Âncora positiva

Âncora histórica (19961,24909), transformada pelo próprio raster histórico.
Na célula atual que contém a coordenada, quatro forwards produziram
−0.000849641, +0.005147830, +0.004764813 e +0.013397240.
Base atual 0; candidata/A_effective +0.005876308434; U igual à candidata;
C_current=0.009999999776 m. Máscaras source/model/output=1, accepted=1,
rejected=0. O maior P_raw na ROI inteira foi +0.163418502, sem valores >+50.
O evento histórico T≈+53.145443/R≈+69.730262 não foi reproduzido. Isso não
prova sua causa histórica nem autentica a base histórica.

### Âncora sul e viabilidade do controle

Âncora histórica (22300,15891), 11.584261 unidades acima do limite sul do
source. A ROI pedida como interior foi recortada pelo caminho real para
258×129 e sua borda sul ficou 16.768776 unidades ao norte da âncora:
o ponto ficou **fora da saída atual**. Não há P_raw/correção atual nessa
coordenada para esse controle; não se fabricou contexto ao sul.

O controle de borda contém a âncora a 1.323122 pixels do limite da saída.
Sua borda sul difere −7.628284 unidades da borda histórica solicitada pelo
alinhamento atual. Logo, também não é coincidência histórica exata.
Forwards na célula: −0.054060746, −0.047405630, −0.045484640 e −0.041652422.
Base=1557.780883789 m; candidata=A_local=A_effective=−0.046963586;
U=1557.733920203; C_current=1557.729980469 m;
Q_round=−0.003939735. Source/model/output valid e accepted=1, rejected=0.

Nenhum colapso de centenas de metros foi reproduzido nas duas saídas locais;
mínimos A_effective −0.161476 e −0.162650, mais quantização de cerca de
0.00506 m. O histórico R≈−1253.198425 permanece sem reprodução/autenticação.

Comparação sem reamostragem nos 33282 pixels comuns: B_current idêntica;
nenhuma mudança das máscaras. A primeira divergência entre estágios ocorre
em P_candidate/A_local: max diferença 0.129210405, MAE 0.006485170.
Diferença máxima C_current 0.130004883 m. É uma comparação de outputs com
contexto/tiling diferente, não isolamento válido do papel da borda na âncora
excluída do primeiro controle. As diferenças de U nessa comparação vêm dos
TIFFs float32; fechamentos principais usam NPZ/arrays float64.

### Threshold, fechamento e quantização

Zero observações |P_raw|>50 e zero candidatas válidas >50 em todas as ROIs;
zero rejeições por threshold. Foram 1086990 candidatas aceitas em grades
locais, com sobreposição de chunks contada, além de 2544 mascaradas no
multichunk. Os limites e casos NaN/Inf foram exercitados nos testes offline;
não foram artificialmente introduzidos na inferência real.

No caminho local, A_effective=A_local. Todos os erros máximos/médios/RMSE
de U=B+A, C=U+Q_round e C−B=A+Q_round são **zero em float64** no domínio
válido. Q_round inclui Python `round(...,2)` e cast de export para float32.

| ROI | Max abs Q_round m | MAE Q_round m | RMSE Q_round m |
|---|---:|---:|---:|
| ocean_core | 0.004999861 | 0.002416446 | 0.002811897 |
| flat_land | 0.004999769 | 0.002505471 | 0.002891958 |
| moderate_slope | 0.005026661 | 0.002496352 | 0.002883218 |
| steep_rough | 0.005052860 | 0.002504766 | 0.002890182 |
| valley_like | 0.005000656 | 0.002501841 | 0.002888495 |
| historical_positive_extreme | 0.005008143 | 0.002434653 | 0.002831653 |
| historical_south_edge_interior | 0.005058098 | 0.002499507 | 0.002885173 |
| historical_south_edge_boundary | 0.005057041 | 0.002509420 | 0.002897149 |
| multichunk_control | 0.005004883 | 0.000258529 | 0.001080366 |

Valores um pouco acima de 0.005 m são compatíveis com round seguido de
representação float32 em elevações maiores; não se exige um limite de 0.005
em floats exportados. No multichunk essa tabela mede somente o rounding
FINAL; Q_local_effective é um termo separado na identidade expandida.

### Multichunk

Janela nativa terrestre 624×80, offset col=3526/row=3531, sem mudança de
amostras/máscara/transform nativo. Hash e igualdade de releitura registrados.
Foi escolhida ao redor do centro moderate, com largura >10 arcmin, para
acionar o planner atual. O grid é construído a partir desse dataset de janela
e possui origem diferente do caminho bbox do source completo: isso é
documentado, sem chamar o controle de execução histórica.

Dois chunks, 10 arcmin/overlap45 arcsec/feather atuais. Grids locais
1996×258 e 291×258; janelas efetivas no mosaico [0,0,1995,258] e
[1716,0,290,258]. Bounds/expanded processing AOI reais constam em
`local_chunks[].source_read_metadata`, além dos grids e estatísticas de pesos.
Não houve source==0 no domínio de terreno desse controle.

Usando os pesos e máscaras realmente observados:

```text
U = B_weighted_or_repaired
  + A_model_weighted_or_zero_on_repair
  + Q_local_weighted_or_zero_on_repair
  + float32_blend_error_or_zero_on_repair

B_current = B_weighted_or_repaired
A_effective = U - B_current
C_current = U + Q_round
```

Fechamento expandido exato: max/mean/RMSE=0 em 515285 pixels válidos.
Soma de pesos idêntica à produção, diferença máxima 0; range 0–258;
71703 pixels têm múltiplas contribuições. Há 2263 pixels sem contribuição,
output-invalid, e **zero substituições por referência repair** nesse caso.

A_effective não é somente a média ponderada das correções aceitas:
diferença máxima 0.005080388, MAE 0.002392650, RMSE 0.002790986 m.
Inclui quantização local/export e acumulação do mosaico. Diferença de blend
float32 para a expectativa float64: max 0.000091553, MAE 0.000003144,
RMSE 0.000011959 m. Diferença entre correções locais sobrepostas:
MAE 0.005695058, max abs 0.131016599 m. Feathering combina essas diferenças
com pesos reais; não é uma soma de resíduos brutos.

### Replay dos tensores

Todos os nove forwards de cada uma de ocean_core, flat_land e steep_rough
foram repetidos, 27 replays model-level. X salvo foi novamente autenticado
e comparado por hash na entrada real do forward. P_raw foi **exatamente
igual em todos**: max/mean/RMSE diferenças = 0. O checkpoint e o caminho
PyTorch eram os mesmos; não houve nova aquisição Sentinel. Não foi alterado
o modelo para impor determinismo.

## Respostas às 23 perguntas obrigatórias

1. Ordem: dem_base, red, green, blue, nir, ndvi, nodata_mask.
2. Canal 7: validade do DEM, 1 válido/0 inválido, float32 no forward; não oceano/nuvem.
3. X exato float32/CPU [1,7,H,W], cada tile com contexto e NPZ próprio; primeiro 144×144, exceto interior sul 129×144.
4. P_raw sem ganho/offset; unidade de treinamento não comprovada, tratado como metros pelo pipeline atual.
5. P_raw participa de feathering antes da validação; não é automaticamente A_local.
6. Conversão tensor→grid e merge de tiles; nenhuma denormalização identificada.
7. Rejeição estrita abs(P_candidate)>50 ou não finito; ±50 aceitos quando válidos.
8. Zero acima do threshold, zero rejeições nas ROIs reais; máscara de source atua separadamente.
9. Candidata rejeitada vira correção zero; source-invalid vira nodata −9999. DTO normalmente barra NaN/Inf antes.
10. Local: A_local; multichunk: U−base ponderada/reparada, incluindo quantização local/acumulação.
11. Sim, erro máximo/médio/RMSE zero em float64, inclusive identidade expandida multichunk.
12. Max |Q_round| global 0.005058098 m, com round de duas casas e export float32.
13. No atual, sinal pequeno não zero aplicado sem máscara; só 7.133% de C fica zero. Explicação dos zeros históricos: D.
14. P_raw não cresce monotonicamente: 0.015575→0.019408→0.016456 em MAE nessas ROIs.
15. A_effective também não: 0.013056→0.016847→0.012908.
16. Não reproduzido: candidata da âncora +0.005876308; maior bruto da ROI +0.163418502.
17. Nenhum >+50 observado. Em geral, raw >50 pode influir em merge ≤50 aceito; candidata >50 é zerada.
18. Colapso histórico não reproduzido: correção na âncora de borda −0.046963586; final 1557.729980469 m.
19. Há diferença pequena em P_candidate no overlap; base/máscaras idênticas. Interior não realizado: âncora fora desse output.
20. Sim para a identidade correta; A_effective difere do blend model-only até 0.005080388 m por quantização/acumulação.
21. Sim, exatamente em 27 replays, diferença zero e mesmo X por hash.
22. Comprovados para estas execuções: input/forward, canais/máscaras, thresholds, composição, pesos, rounding e determinismo.
23. Desconhecidos para o histórico: Sentinel, grids/chunks/masks/feathering/montagem completos, unidade semântica do target e causas dos artefatos.

## Outputs e comando executado

Raiz: `outputs/diagnostics/S01-I06-controlled-replay/`, com
`controlled_replay.json`, `controlled_replay.md` e `replay_manifest.json`.
Cada uma das nove ROIs tem `input_manifest.json`, `input_tensor.npz`,
`stage_stats.json`, `current_sr.tif`, `stages_float.tif`, `stages_masks.tif`.
Chunks/forwards possuem capturas próprias e `local_stages.npz` float64.
P_raw é gravado por forward na sua grade real, sem inventar um P_raw único
na grade do mosaico. Superfícies TIFF float32, máscaras uint8, NPZ sem pickle
ou checkpoint. Os outputs permanecem ignorados pelo Git.

738 arquivos/links, tamanho lógico total aproximadamente 134.7 MB; maior
arquivo 17.24 MB. Não foi produzido nenhum TIFF de mosaico completo.
O budget explícito é 1500000 pixels por ROI/chunk; o maior mosaico possui
517548. Tensores completos anteriores não são retidos em memória, e as
estatísticas usam os accumulators existentes com amostra máxima de 200000.
Momentos/contagens são completos; percentis multichunk podem ser estimados,
com método/sample_size registrado. Memória também inclui o modelo/stack
do executor real, não apenas os snapshots diagnósticos.

```powershell
$env:MODEL_DEVICE="cpu"
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr_controlled_replay.py `
  --source-dem-path "D:\teste_fathom_SR\insumos\mosaico_fathom_30m_3857.tif" `
  --historical-sr-path "D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif" `
  --baseline-path "D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif" `
  --source-dem-vertical-scale 0.01 `
  --checkpoint-path ".\models\deepdem_model.ckpt" `
  --output-dir ".\outputs\diagnostics\S01-I06-controlled-replay" `
  --device cpu --seed 42 `
  --temporal-start "2026-08-01" --temporal-end "2026-08-31" `
  --stac-api-url "https://earth-search.aws.element84.com/v1" `
  --stac-collection-id "sentinel-2-l2a" --max-cloud-cover 30
```

O mesmo comando, acrescido de `--finalize-captured-run`, foi usado para emitir
os relatórios ausentes depois da correção de serialização, sem novos forwards.
Agora ambos os modos recusam sobrescrever relatórios já existentes. A
finalização recupera o manifest original da pasta; não redefine inputs pela CLI.

## Validação final

- `python -m ruff check .`: aprovado.
- `python -m ruff format --check .`: 226 arquivos conformes.
- `python -m mypy src tests`: aprovado, 158 arquivos.
- Nova suite: **50 passed**; sem internet/GPU/checkpoint real.
- Base sensitivity: 40 passed; decomposition: 36; geomorphic: 23; diagnostics: 59.
- Suites anteriores e suite completa: **512 passed, 1 skipped, 1 warning**, cobertura 82%.
- Skip existente: smoke real opt-in exige `RUN_MANUAL_MODEL_SMOKE=1`; a I06
  executou separadamente o checkpoint real em CPU nas nove ROIs.
- Warning existente do TestClient Starlette/httpx; nenhuma dependência foi alterada.

Evidências textuais em `outputs/diagnostics/s01_i06_validation_*.txt` e
`s01_i06_full_validation.txt`. Foram testados defaults None, referência
pré-refatoração, tensor/hash/replay, masks/source/Sentinel, threshold,
quantização, fechamento, overlap/pesos/repair, bbox/janelas parciais,
limites antes de alocação, TIFF/NPZ, proteção de overwrite, STAC blocked
e recuperação segura de relatório/booleanos NumPy.

Os fatos desta etapa são do pipeline atual e destas ROIs. A geometria atual
não autenticou a execução histórica, nem resolveu a inviabilidade do
controle interior da âncora sul. Não há inferência de acurácia altimétrica,
qualidade hidrológica ou contribuição causal isolada do Sentinel. Não houve
commit ou push.
