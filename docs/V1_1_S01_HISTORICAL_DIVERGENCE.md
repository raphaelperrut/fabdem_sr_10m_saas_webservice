# V1.1 S01-I07 — Localização da divergência histórico × pipeline atual

Investigação em 2026-10-08, branch `feature/hydrology-sr-v1.1`, HEAD
`7bc052f782816e12c0fa59c4e001447e80907b85`. Nenhuma correção foi implementada.

## 1. Resultado e classes de evidência

**Há divergências comprovadas entre o notebook preservado e o pipeline atual,
mas não foi localizada a causa exata do gap do mosaico histórico.** A primeira
diferença de receita aparece na aquisição do MDT: o notebook pede SRTM do GEE,
enquanto o I06 recebe o Fathom local. Na preparação do MDT, o notebook usa
`read(out_shape=..., resampling=cubic)` sobre a grade dimensional do Sentinel;
o atual escala/arredonda o source e usa bilinear numa grade geoespacial explícita.
Essas diferenças precedem a montagem dos sete canais.

Com source, escala, máscara e grade fixos, a primeira fronteira de transformação
isolada e mensurada foi **reamostragem do MDT**: bilinear versus cubic.
O último estágio equivalente desse ensaio é o array nativo preparado para o
warp; a primeira diferença é `B`, antes de Sentinel/stack/inferência. Em
`flat_land`/`steep_rough`, MAE de `B` = 0,011335/0,544289 m. Em `ocean_core`,
ambas preservam zero. Isso é um contrafactual controlado, não reconstrução
literal do notebook nem autenticação da preparação histórica.

**O 7º canal do notebook é documentalmente uma máscara de NoData**, com
**1=NoData e 0=válido**. O atual entrega **1=válido e 0=inválido**. A inversão
altera 100% das células do canal, preservando os outros seis. Seu efeito causal
foi demonstrado com os mesmos pesos em todas as nove ROIs, mas é muito pequeno:
máximo absoluto de mudança de `P_raw` ≤0,000532 na unidade bruta da rede.
Ela é **insuficiente para explicar o gap** nas entradas examinadas.

Retirar somente a escala espectral 0,0001, ou retirá-la junto com a inversão da
máscara, também não reproduziu o regime histórico nas três ROIs iniciais.
Nenhum desses ensaios escolhe o contrato correto para os pesos.

As classes deste relatório são estritas:

- **FACT**: leitura direta de código/commit/artefato, hash ou resultado numérico
  executado. Um FACT sobre código escrito não prova sua execução histórica.
- **INFERENCE**: conclusão sustentada por fatos, com premissas explícitas.
- **HYPOTHESIS**: explicação que ainda exige dados ou teste. Não foi promovida
  a FACT por semelhança de nome, arquitetura, época ou localização.

“Histórico” tem três objetos distintos: **N**, notebook preservado associado
documentalmente ao checkpoint; **G**, versões antigas do serviço no Git;
**C_hist**, mosaico SR antigo fornecido ao I06. Não há uma cadeia autenticada
N → checkpoint treinado → job G → montagem de C_hist. Este relatório não
combina esses objetos numa execução histórica fictícia.

## 2. Baseline do I06 e preservação

Fonte: [relatório I06](V1_1_S01_CONTROLLED_REPLAY.md), manifest, NPZs e JSONs
em `outputs/diagnostics/S01-I06-controlled-replay/`.

**FACT:** nove ROIs, 126 forwards em CPU, todos classificados como
`exact_current_pipeline_replay`; 27 replays de tensor nas três ROIs diagnósticas
foram exatamente iguais no I06. Isso prova o comportamento atual, não o antigo.
Base source int32, escala explícita 0,01; `zero_is_nodata=false`; input float32,
ordem `[dem_base, red, green, blue, nir, ndvi, nodata_mask]`; RGB/NIR ×0,0001;
tiling 128/overlap 16/feather; chunks 10 arcmin/overlap 45 arcsec; residual
mesclado aceito quando finito e |r|≤50; soma à base e round de duas casas.

| ROI | Shape H×W final | MAE P_raw | MAE A_effective | Min/max P_raw |
|---|---|---|---|---|
| ocean_core | 258×258 | 0.0156022257 | 0.0130825184 | -0.127591878 / 0.163418442 |
| flat_land | 258×258 | 0.0155747873 | 0.013056349 | -0.127617866 / 0.163457721 |
| steep_rough | 258×259 | 0.0164557994 | 0.012907545 | -0.165187195 / 0.132739291 |
| moderate_slope | 258×258 | 0.0194077236 | 0.0168468845 | -0.139365807 / 0.160561189 |
| valley_like | 258×258 | 0.0154777122 | 0.0129304661 | -0.127129927 / 0.164254203 |
| historical_positive_extreme | 258×258 | 0.0156651812 | 0.0130009029 | -0.127581432 / 0.163418502 |
| historical_south_edge_interior | 129×258 | 0.0137557314 | 0.00881322871 | -0.161985248 / 0.120445691 |
| historical_south_edge_boundary | 258×258 | 0.0129565745 | 0.00758590967 | -0.163336933 / 0.15627417 |
| multichunk_control | 258×2006 | 0.0181897342 | 0.0151565775 | -0.134489045 / 0.142252594 |

MAE de P_raw acima é amplitude contra zero na unidade bruta não autenticada;
inclui halos repetidos. A_effective segue a convenção métrica do compositor
atual e os pixels finais elegíveis. Não é erro contra um MDT de referência.

Os hashes dos quatro inputs e dos sidecars do manifest I06 foram autenticados
antes dos ensaios. Foram comparados bytes/hashes de **738 arquivos/links do
I06**, antes e depois, e novamente após os controles pareados: todos intactos.
O checkpoint também permaneceu idêntico e todos os estados da rede, incluindo
buffers de BatchNorm, tiveram os mesmos hashes antes/depois.

| Referência / input | Identidade preservada |
|---|---|
| HEAD | 7bc052f782816e12c0fa59c4e001447e80907b85 |
| main | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| v1.0.0^{} | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| Checkpoint SHA256 | 47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd |
| Fonte MDT SHA256 | 049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b |
| C_hist SHA256 | 36a758137c5af7d07af8732878e88c0280941196c2871e6d25bab9eb32ba09bf |
| B-spline SHA256 | 026ae783b447ec0800e6c55ef09c9256746ba12f7bbe70226a49ef2c50228b2b |

Os arquivos de produção, notebook, configs, testes preexistentes, main e tag
permaneceram sem edição. Não houve commit, push ou nova consulta STAC.
As adições são este relatório, o script diagnóstico isolado e novos outputs
ignorados em `outputs/diagnostics/S01-I07-historical-divergence/`.

## 3. Fontes históricas examinadas

O inventário é de evidência disponível no checkout, refs Git locais e artefatos
locais conhecidos. Não foi executado o notebook, retomado treinamento nem
acessado o Google Drive/Colab original. Uma declaração documental de anexos
não equivale a ter os anexos originais nesta sessão.

| Fonte | Exame e evidência | Classe / limite |
|---|---|---|
| `models/DEM_SuperRes.ipynb` | Todas as 15 células; aquisição, preprocess, treino, inferência e métricas; SHA256 `5a3ca66059f73d889fab050abc3b56a4ad021f74016d0449281463796fe31d1c` | FACT sobre receita escrita; todas as células de código sem outputs e execution_count=null |
| `models/deepdem_model.ckpt` | Hash real, carregamento e metadados de I02/I06, novo carregamento CPU; state_dict 278 entradas, 7→1, epoch=15/global_step=195, Lightning 2.5.5, hyper_parameters ausente | FACT estrutural; não contém ordem semântica, polaridade, DN/reflectância ou unidade dos targets |
| Histórico Git completo alcançável | `git log --all`, refs, histórias de notebook/schema/alinhamento; 18 blobs relevantes conservados em `examined_historical_code.json` | FACT de desenvolvimento; commit não prova produção do mosaico |
| `83ee3e3` | Primeira inclusão do notebook e pointer LFS do checkpoint; notebook local tem o mesmo SHA do blob inicial | FACT de preservação; pointer LFS não é os bytes dos pesos; não é o commit de treinamento |
| `e6911cd`, `6ea6cb9`, `0694882` | Schema inicial valid=1; contrato com fator 0,0001; execução da escala e construção de valid=1 no StackBuilder | FACT; mudança de contrato escrita antes da inclusão do notebook no Git |
| `628da1b`, `0d4334a`, `7d154d9`, `83ee3e3` | MDT bilinear inicial; compositor B+r; escala posterior ao bilinear; introdução de scale/round antes de warp, máscara GDAL e grade global | FACT sobre variantes G; vínculo com C_hist ausente |
| `dd292f0`, `4bffa86`, `7bc052f` | Baseline V1.0, baseline I06 e HEAD; diffs de worker/chunks; observação I06 opcional | FACT; as diferenças I06 são de instrumentação, com invariância documentada e novo merge autenticado |
| Docs `04`, `13`, `14`, model cards/schema, data card e benchmark | Contrato, auditoria inicial, normalização, máscaras, unidade/resolução e métricas | FACT documental; `04` deixa polaridade por padronizar, model card ainda fala em máscaras combinadas, schema/código atuais usam validade do MDT |
| Relatórios e JSONs I01–I05 | Auditoria, proveniência, C−Q, geometria, T=I+R, busca forense e variante 7d154d9 | FACT sobre medições anteriores; B histórico continua approximate e R=C−B não é P_raw autenticado |
| I06 | Todos os hashes de arquivos, 126 tensores/saídas, estágios locais, configs e cenas | FACT de execução atual; reutilizados sem sobrescrever |
| `var/artifacts` | 48 descritores; 20 payloads JSON de metadata/QA lidos integralmente, checksums declarados conferidos e corretos | FACT sobre jobs preservados; nenhum é batch de treino; nenhum autentica a cadeia completa de C_hist |
| `var/cache` | 18 manifests; chunks, grids e opções de execução; rasters catalogados também na busca I05 | FACT sobre jobs/caches; ausência de B/X de treinamento |
| `D:\teste_fathom_SR` | Source, SR, baseline e sidecars autenticados pelo I06; headers de `fathomdem_sr10m_sc.tif`; tiles e metadata/QA externos, examinados também na busca forense I05 | FACT sobre artefatos; montagem/reprojeção final não preservada |
| Scripts/testes/configs | Inspecionadores, diagnósticos I01–I06, smoke, CLI/local worker, testes de stack/schema/NDVI/runner/tiles/alinhamento/metrics e experimentos sintéticos | FACT sobre invariantes verificadas; testes não são exemplos de treino histórico |

O inventário de hashes cobre **269 arquivos rastreados**, mas não afirma que
todos são evidência científica histórica. Os relevantes estão classificados
acima. `tracked_sources.json`, `git_history.json`, `notebook_cells.json`,
`artifact_metadata_inventory.json` e `cache_inventory.json` preservam o detalhe.

**FACT:** os payloads metadata de jobs de 26–28/08/2026 registram
`model.hash_sha256="not_recorded"`, `input_stack_artifact_id=null`, cenas e
opções de chunks/mosaico. As opções source variam: escala 0,01, vários
`zero_is_nodata=true` e outros false, Sentinel 2026-01-01 até 24/25-08, cloud
5%. Portanto não se pode equiparar essas execuções à aquisição I06 de agosto,
cloud 30%, nem atribuir-lhes a inversão da máscara do notebook.

O caso documentado em I05 `job_f5d4bdb2bf39489fa05cc828231cdf59` / artefato
`art_7e1f61b545204b94b1f3de0ff275138e` tem payload com SHA
`364808449b3758777b20141065eadb418ed34f991c1cf74cdc4b50500b612f60`.
O tile externo atual tem SHA
`bcef0d2d6e37571b08defec2079e5d0671a3cb2e4c806287f16df49feb87eaa9`.
Essa diferença de identidade impede usá-lo como cópia do artefato declarado.

Não foram encontrados nos escopos inventariados os arquivos originais McKinley
`input.tif`, `target.tif`, HR/SRTM/Sentinel, batch pós-DataLoader ou logs da
execução `lightning_logs/version_5`. A ausência é local, não uma declaração de
que nunca existiram. O ZIP citado pela auditoria I02 não está no checkout
atual; seu inventário anterior é evidência secundária, não nova inspeção.

## 4. Call graph histórico reconstruível

### 4.1 Notebook N: aquisição, treinamento e inferência escritos

```text
Cell 5 fetch_gee_data
  ee.Image(CGIAR/SRTM90_V4).clip -> export scale=30 (não prova resolução nativa)
  S2_SR_HARMONIZED -> bounds -> dates 2023-06-01/2023-10-31
    CLOUDY_PIXEL_PERCENTAGE <10 -> sort -> first
    select B4/B3/B2/B8 -> export GeoTIFF scale=10, DN sem fator
  visualize min=0/max=3000 -> export separado, não utilizado no stack
Cell 6 download HR NM23_McKinley *_be/*.tif
  gdalbuildvrt -> gdal_translate -> mckinley_hr_dem.tif
Cell 7 preprocess_dataset
  S2 height/width -> target_shape
  SRTM.read(1,out_shape=target_shape,cubic), dtype herdado
  S2.read -> r,g,b,nir
  ndvi=(nir-r)/(nir+r+1e-10), sem cast prévio ou clip
  mask=(srtm==srtm_src.nodata), float32, 1=NoData
  treino: HR.read [cubic se shape difere] -> gaussian_filter(HR,sigma=5)
    target=HR-trend -> target.tif no profile S2, muda só count=1
  input.tif no profile S2, muda só count=7
    [SRTM,R,G,B,NIR,NDVI,mask] (casting ocorre na gravação)
Cell 8 CustomDEMDataset.__getitem__
  crop aleatório 256 -> read input/target -> astype(float32)
  RandomCrop/Rotate90/HorizontalFlip/VerticalFlip/GaussNoise/ToTensorV2
Cell 9 DeepDEMRefinement / DEMDataModule
  SMP Unet(resnet34,in_channels=7,classes=1,activation=None)
  L1Loss(pred,target), sem seleção por máscara
  Adam lr=1e-4 -> batch=4 -> Trainer(max_epochs=5,GPU) -> save checkpoint
Cell 10 inferência Marrakech
  load_from_checkpoint -> eval -> CPU ou CUDA
  input.tif.read().astype(float32) -> [1,7,H,W], imagem inteira
  gaussian_filter(input[0],sigma=5) -> trend
  no_grad -> residual_pred -> synth_dem=trend+residual_pred
  GeoTIFF no profile input, muda só count=1
Cell 12 inspeção profiles/estatísticas input e target
Cell 13 avaliação
  random crops seed NumPy=42 -> ToTensorV2 -> model.eval/no_grad
  valid=(x[:,6:7]<0.5), diff=(pred-target)*valid
  MAE/RMSE por batch -> média simples entre até 10 batches (~40 tiles)
Cell 14 sanity output
  shape/CRS -> trend gaussiano -> correlação trend/output
```

**FACT:** o comentário “median” na aquisição não corresponde à operação:
o código usa `sort(...).first()`. Não há cloud mask por pixel escrita nessa
função. Em `preprocess_dataset`, ajustar shape não verifica CRS/affine/footprint.
Salvar com o profile Sentinel não prova que MDT/HR foram geograficamente
alinhados. Targets e inputs herdam dtype/nodata do arquivo S2 real, ausente.

**FACT:** checkpoint tem 15 épocas/195 passos; N configura cinco épocas.
`len=50`, batch=4 daria 13 batches/época; 15×13=195 é **INFERENCE de
compatibilidade aritmética**, não prova do notebook executado. N não registra
save_hyperparameters, versão/commit do clone DeepDEM ou versões completas das
bibliotecas. O clone é citado, mas a rede utilizada está definida localmente
por `DeepDEMRefinement`; não se atribui ao clone uma normalização não escrita.

### 4.2 Variantes G do serviço disponíveis no Git

```text
schema e StackBuilder: valid=1, espectro×0.0001 desde sua criação
628da1b read_fabdem -> target grid -> bilinear -> stack
0d4334a RealPipelineExecutor -> finalize_residual_model_output: B+raw
7d154d9 read_fabdem -> bilinear(D) -> multiplicar escala
  finalizer: máscara, rejeição |r|>50, B+r, round(2)
83ee3e3 read_fabdem -> grade global + janela AOI
  read_masks/finite/nodata -> float32*scale -> round(2) -> bilinear
  tiling feather e mosaico com revisões adicionais
dd292f0 V1.0 -> fluxo produtivo do I06
7bc052f -> mesmo fluxo numérico com observadores opcionais I06
```

`7d154d9` é uma variante anterior factual, já testada como operador aproximado
no I05. Não foi escolhida novamente como “a execução histórica” sem evidência.

## 5. Call graph atual por estágios

Conferido no código do HEAD; parâmetros concretos são os do manifest I06.

```text
scripts/run_real_local_pipeline.py::main
  interfaces/local_pipeline.run_real_local_pipeline -> _build_default_executor
  RasterioChunkedRealPipelineExecutor.execute
    bbox ou um chunk -> RealPipelineExecutor.execute
    multichunk -> planner -> expanded_aoi -> RealPipelineExecutor.execute
      [MDT] RasterioRealInputStackBuilder.read_fabdem
        GridAlignmentService.build_target_grid -> janela da grade global
        _read_preprocessed_fabdem_band
          native read/read_masks + nodata/finite/zero policy
          float32*0.01 -> np.round(2)
          elevation bilinear / validity nearest, halo nativo 1 pixel
      [S2] StacSentinelProvider.fetch_sentinel2
        POST /search -> sort cloud -> primeira cena com B02/B03/B04/B08
      [align] align_sentinel2_scene -> _align_sentinel_asset
        _reproject_dataset_band(bilinear) -> NDVICalculator/_safe_ndvi
      [X] build_from_aligned -> StackBuilder.build -> ModelInput.from_stack
        canais do schema; invalid preenchido 0; espectro×0.0001 uma vez
      [P] TiledSuperResolutionRunner.predict -> TilePlanner
        _slice_model_input -> PyTorchModelRunner.predict
          _validate_model_input -> _load_model
            load_deepdem_smp_unet_checkpoint -> strip model. -> fábrica SMP
            load_state_dict + gate estrito de chaves -> CPU/eval
          torch.tensor([values],float32) -> inference_mode -> forward
          _output_to_grid sem inversa de normalização
        _merge_tile_output/feather -> _finalize_merge -> P_candidate
      [C local] finalize_residual_model_output
        invalid -> -9999; não finito/abs(r)>50 -> r=0
        round(Python float(B)+r,2)
      OutputValidator -> CogExporter float32
    [mosaico] _write_chunk_atomically -> _mosaic_outputs
      _blend_chunk_with_feather (elevações compostas, não P_raw)
      validade/near-zero/pesos/geometria -> acumuladores float32
      _repair_mosaic_with_reference_dem -> _apply_original_dem_mask_to_mosaic
      np.round(2) -> CogExporter
    [QA] estatísticas e comparação com interpolações
science/metrics.MetricsCalculator.compare (quando benchmark chamado)
  candidatos/referência/máscara -> erros altimétricos e geomorfológicos
diagnósticos S01 -> compare_surfaces / diagnose_decomposition / stage_statistics
```

QA/benchmark não é uma transformação inversa escondida entre forward e
compositor. O I07 reutiliza tiler/finalizer em memória para atribuição causal,
sem executar aquisição, export produtivo, cache ou mosaico alternativo.

## 6. Matriz estágio × histórico × atual

| Estágio | N / G histórico disponível | Atual I06 | Estado da comparação |
|---|---|---|---|
| Fonte MDT | N: CGIAR/SRTM90_V4 GEE; HR de McKinley para targets; G: source de job | Fathom int32 local EPSG:3857, escala 0,01 | FACT de receitas distintas; não há source de treinamento original |
| Fonte Sentinel | N: S2_SR_HARMONIZED, 2023, cloud<10%, first sorted; G: cenas/opções próprias dos jobs arquivados | Earth Search L2A, agosto/2026, cloud≤30%, first com quatro bandas | FACT de configuração distinta; pixels históricos indisponíveis |
| Grade/MDT | N: shape S2 + cubic, sem warp afim explícito; G 7d: bilinear e escala posterior | grade global 10 unidades EPSG:3857, scale/round antes de bilinear | Primeira transformação isolada mensurada no I07; nenhuma equivalência literal N↔atual |
| Validade MDT | N: equality com nodata depois de cubic; sem read_masks/finitude | read_masks + finite + nodata; nearest de validade; zero válido no I06 | FACT de regra distinta; é incorreto tratar zero oceânico como NoData por nome |
| Alinhamento S2 | N: export S2 lido diretamente; grade persistida no profile | warp bilinear para grade MDT | FACT; CRSs/transform originais N ausentes |
| RGB/NIR | N: DN escritos sem fator e lidos float32; G: fator 0,0001 | DN alinhados ×0,0001, invalid por banda preenchido 0 | FACT de escala diferente no código; contrafactual real nas três ROIs |
| NDVI | N: aritmética no dtype de leitura, epsilon aditivo 1e-10, sem clip | float, epsilon 1e-6 protegido com sinal, clip [-1,1] | FACT; wrap uint e quantização de N são HYPOTHESIS sem dtype real |
| Persistência X/target | N: profile S2, altera count; cast float32 depois de ler | X construído em memória e convertido float32; NPZs I06 capturam forward | FACT; perda histórica de frações/sinal não quantificável sem input/target.tif |
| Canais | N: SRTM,R,G,B,NIR,NDVI,NoData | B,R,G,B,NIR,NDVI,validade MDT | 7 e ordem semântica geral coincidem; significado/base/escala e polaridade diferem |
| Normalização adicional | N: nenhuma Normalize/z-score escrita, GaussNoise no treino | nenhuma inversa/z-score no runner; factor espectral no stack | FACT sobre código; transformações executadas fora de N desconhecidas |
| Rede/checkpoint | N: SMP Unet resnet34 7→1; treino 5 épocas; inferência imagem inteira | mesma assinatura estrutural, pesos aceitos, CPU/eval; 128/16/feather | Compatibilidade estrutural FACT; equivalência funcional com ambiente original não provada |
| Target/base da soma | N treino: HR−G5(HR); inferência: G5(canal MDT)+r | B_bilinear+r | FACT de definição matemática diferente; unidade efetiva N não comprovada |
| Rejeição/round/output | N: sem limite 50 ou round explícito; dtype profile input | rejeita estrito >50; soma Python float, round2, export float32/-9999 | FACT; output antigo final não revela qual regra intermediária executou |
| Tiles/chunks/mosaico | N: imagem inteira; G: chunks/feather/near-zero/repair evidenciados | todos esses mecanismos atuais; pesos e máscaras capturados I06 | N≠atual; G→C_hist não autenticado; multichunk contrafactual I07 restrito aos chunks locais |
| Métricas de treino | N L1 sem máscara; avaliação máscara<0.5, média de MAE/RMSE de batches | métricas de diferença/amplitude com validade externa e contagens explícitas | Não são a mesma população, referência ou agregação; não comparar números como performance histórica |
| Produto histórico em disco | C_hist 29803×22301, passo ≈11,205882 em EPSG:3857 | grade integral atual 33398×24991, passo 10 | FACT de grid diferente; montagem/reprojeção antiga ausente |

## 7. Investigação específica dos sete canais

Referências diretas ao JSON original de N: SRTM cubic linha 282; NDVI 287;
mask 289; writes 306–312; cast da leitura 368/441; mask da avaliação 588–589.
Os índices de célula são base zero, iguais a `notebook_cells.json`.

| Posição | N: sentido escrito | Atual: sentido executado |
|---:|---|---|
| 1 | SRTM cubic; persistido no dtype S2; a tendência só é aplicada à base da soma na inferência | MDT escalado/arredondado e bilinear, em metros convencionados no I06 |
| 2 | R=B4 DN | red=B04 ×0,0001 |
| 3 | G=B3 DN | green=B03 ×0,0001 |
| 4 | B=B2 DN | blue=B02 ×0,0001 |
| 5 | NIR=B8 DN | nir=B08 ×0,0001 |
| 6 | NDVI sem cast/clip, depois persistido no profile S2 | NDVI float limitado [-1,1] |
| 7 | `np.where(srtm==srtm_src.nodata,1,0).astype(float32)` | `_build_validity_mask_channel`: `0 if is_invalid else 1` |

**FACT N:** o 7º canal corresponde à máscara de NoData por código, gravação
na banda 7 e seleção posterior `valid=(mask<0.5)`. Não é banda óptica,
água, nuvem, SCL ou constante declarada. **FACT atual:** dtype do schema é
uint8, mas o tensor efetivamente entregue à rede é float32 em todos os canais.
O canal é validade do MDT, não validade espectral conjunta.

**FACT Git:** `git blame` atribui a implementação valid=1 a `0694882`;
`e6911cd` já declara essa polaridade no schema inicial. O fator radiométrico
é declarado por `6ea6cb9` e aplicado por `_scale_factor`/`_prepare_channel_values`
em `0694882`. `7d154d9` ajustou a origem documental do canal de máscara, mas
não inverteu a polaridade. A revisão responsável pelo contraste de código não
é necessariamente a revisão produtora de C_hist.

Na primeira captura de `ocean_core`, o MDT é zero e **válido em todos os 20736
pixels**, logo o canal atual é 1. A inversão isolada entrega 0 sem anular
espectro, sem mudar validade externa e sem zerar o output. A igualdade
`srtm==nodata` de N pode diferir da inversão da validade atual em casos de
NaN/internal mask/bordas; I07 testa somente a polaridade sobre a mesma
validade canônica, não afirma reprodução dessas regras de NoData antigas.

| ROI | Canal float32 | Shape | Min / max | Mean | Std | NaN / NoData | SHA256 prefixo |
|---|---|---|---|---|---|---|---|
| ocean_core | dem_base | 258×258 | 0 / 0 | 0 | 0 | 0/0 | 59178cde5d2f93fa |
| ocean_core | red | 258×258 | 0.00914412085 / 0.273747951 | 0.0223996395 | 0.00443178561 | 0/0 | c178837c2af7f651 |
| ocean_core | green | 258×258 | 0.0171959288 / 0.282987595 | 0.0274168974 | 0.00471832189 | 0/0 | 5cf719e5524446de |
| ocean_core | blue | 258×258 | 0.0183803048 / 0.302798033 | 0.0358441775 | 0.00489157985 | 0/0 | 9336918fd97635d7 |
| ocean_core | nir | 258×258 | 0.0121024251 / 0.181156337 | 0.0208911614 | 0.00379044946 | 0/0 | 4f6fa5ee55c0d8f4 |
| ocean_core | ndvi | 258×258 | -0.308788091 / 0.470481545 | -0.0341143895 | 0.0530269773 | 0/0 | 1764b127568435f7 |
| ocean_core | nodata_mask | 258×258 | 1 / 1 | 1 | 0 | 0/0 | 81845eb0af5a87e6 |
| flat_land | dem_base | 258×258 | 1.5351696 / 9.82194805 | 5.72084859 | 1.82948594 | 0/0 | dc39063d750e791e |
| flat_land | red | 258×258 | 0.00933866482 / 0.14611052 | 0.0191730246 | 0.00305608618 | 0/0 | 9d59b526c29b0e03 |
| flat_land | green | 258×258 | 0.0155560561 / 0.150229976 | 0.0345820695 | 0.00502002955 | 0/0 | f00d974f292719e1 |
| flat_land | blue | 258×258 | 0.0103550227 / 0.126085848 | 0.0200708484 | 0.0023932536 | 0/0 | ab1f438ad0b36669 |
| flat_land | nir | 258×258 | 0.109737687 / 0.419001132 | 0.262193055 | 0.0346012985 | 0/0 | 95be524b23bea4ee |
| flat_land | ndvi | 258×258 | 0.258917689 / 0.909242213 | 0.862861213 | 0.0194846923 | 0/0 | 361bd13d326f9351 |
| flat_land | nodata_mask | 258×258 | 1 / 1 | 1 | 0 | 0/0 | 81845eb0af5a87e6 |
| steep_rough | dem_base | 258×259 | 807.377014 / 1741.62573 | 1213.50301 | 236.849874 | 0/0 | 1fcd614e6be0e9a8 |
| steep_rough | red | 258×259 | 0 / 0.3456375 | 0.027438299 | 0.0255234886 | 0/0 | 753ba9f974f4f367 |
| steep_rough | green | 258×259 | 9.99999975e-05 / 0.296764314 | 0.0358823039 | 0.0205161863 | 0/0 | ca2e064c4df87e6a |
| steep_rough | blue | 258×259 | 9.99999975e-05 / 0.21029976 | 0.0220324101 | 0.0128724172 | 0/0 | e142143688e9f856 |
| steep_rough | nir | 258×259 | 0.0080824215 / 1.32254755 | 0.266497105 | 0.0986245452 | 0/0 | ac430cc69bff8310 |
| steep_rough | ndvi | 258×259 | 0 / 0.999006808 | 0.830008675 | 0.11867876 | 0/0 | 619cfd1c2207e55a |
| steep_rough | nodata_mask | 258×259 | 1 / 1 | 1 | 0 | 0/0 | 7b248560d10ae61b |

Estas são estatísticas do stack reconstruído dos tiles capturados de cada
chunk, em float32, não rasters de treino. Os overlaps foram conferidos byte a
byte antes da reconstrução; os hashes de cada X_tile original também foram
conferidos. Fingerprints por canal de cada forward e de cada variante estão
nos JSONs de evidência.

## 8. Fingerprints por estágio

Os fingerprints guardam shape, dtype, min/max/mean/std populacional, contagem
NaN/Inf, contagem NoData pela validade externa e SHA256 lógico. Momentos usam
float64 sobre valores finitos. Zeros não são classificados como NoData.
Shape/dtype são os do array observado: native read é float32 solicitado pelo
preprocess, embora o GeoTIFF source em disco seja int32. Os estágios locais
I06 foram capturados como float64; P_raw/X do forward são float32.

Serialização determinística usada, a mesma do I06:

```text
a = ascontiguousarray(array)
header = json.dumps({dtype:a.dtype.str, shape:list(a.shape)}, sort_keys=True).encode()
SHA256(header + b"\0" + a.tobytes(order="C"))
```

O dtype inclui endianness (`<f4`, `<f8`, `|b1` neste ambiente). O hash lógico
não é o hash do contêiner ZIP/NPZ. O I07 usa `tensor_hash` do I06. Hashes
completos estão nos JSONs; os prefixos de 16 caracteres abaixo servem para
consulta, não como comparação independente de identidade.

| ROI | Estágio | Shape / dtype | Min / max | Mean | Std | NaN / NoData | SHA256 prefixo |
|---|---|---|---|---|---|---|---|
| ocean_core | native_raw | 84×84/float32 | 0 / 0 | 0 | 0 | 0/0 | aeb9b6a13c36dc52 |
| ocean_core | native_scaled_rounded | 84×84/float32 | 0 / 0 | 0 | 0 | 0/0 | aeb9b6a13c36dc52 |
| ocean_core | warp_prepared | 84×84/float32 | 0 / 0 | 0 | 0 | 0/0 | aeb9b6a13c36dc52 |
| ocean_core | B_bilinear | 258×258/float32 | 0 / 0 | 0 | 0 | 0/0 | 59178cde5d2f93fa |
| ocean_core | B_cubic | 258×258/float32 | 0 / 0 | 0 | 0 | 0/0 | 59178cde5d2f93fa |
| ocean_core | X_stack_I06 | 7×258×258/float32 | -0.308788091 / 1 | 0.153205355 | 0.346972078 | 0/0 | 108c1692fbbf9f35 |
| ocean_core | P_raw_primeiro_forward | 1×1×144×144/float32 | -0.11923334 / 0.118213221 | 0.0110162544 | 0.0158974645 | 0/0 | ffbf3199f5244783 |
| ocean_core | B_current | 258×258/float64 | 0 / 0 | 0 | 0 | 0/0 | 4fcc5c4ae7e0061a |
| ocean_core | P_candidate | 258×258/float64 | -0.11923334 / 0.159681849 | 0.0112701255 | 0.0122189423 | 0/0 | 15e0e55d0a418d40 |
| ocean_core | A_local | 258×258/float64 | -0.11923334 / 0.159681849 | 0.0112701255 | 0.0122189423 | 0/0 | 15e0e55d0a418d40 |
| ocean_core | U | 258×258/float64 | -0.11923334 / 0.159681849 | 0.0112701255 | 0.0122189423 | 0/0 | 15e0e55d0a418d40 |
| ocean_core | C_rounded | 258×258/float64 | -0.12 / 0.16 | 0.0108590229 | 0.0123824204 | 0/0 | 1710382db53c6ccf |
| ocean_core | C_current | 258×258/float64 | -0.119999997 / 0.159999996 | 0.0108590227 | 0.0123824203 | 0/0 | 2bc1048fea5df551 |
| ocean_core | Q_round | 258×258/float64 | -0.00499986112 / 0.00499938354 | -0.000411102848 | 0.0027816824 | 0/0 | 5fa115c463069472 |
| flat_land | native_raw | 84×84/float32 | 150 / 996 | 574.585317 | 186.044488 | 0/0 | b01af0c300832124 |
| flat_land | native_scaled_rounded | 84×84/float32 | 1.5 / 9.96000004 | 5.74585318 | 1.86044488 | 0/0 | 21dbc1fe56cd8fa3 |
| flat_land | warp_prepared | 84×84/float32 | 1.5 / 9.96000004 | 5.74585318 | 1.86044488 | 0/0 | 21dbc1fe56cd8fa3 |
| flat_land | B_bilinear | 258×258/float32 | 1.5351696 / 9.82194805 | 5.72084859 | 1.82948594 | 0/0 | dc39063d750e791e |
| flat_land | B_cubic | 258×258/float32 | 1.45594907 / 9.84433079 | 5.72074777 | 1.83461111 | 0/0 | 1120865eacda90b6 |
| flat_land | X_stack_I06 | 7×258×258/float32 | 0.00933866482 / 9.82194805 | 1.13138983 | 2.03300218 | 0/0 | 44b1842c6ad4e796 |
| flat_land | P_raw_primeiro_forward | 1×1×144×144/float32 | -0.119275548 / 0.117894165 | 0.0109972397 | 0.0158709233 | 0/0 | 839264ff56b71426 |
| flat_land | B_current | 258×258/float64 | 1.5351696 / 9.82194805 | 5.72084859 | 1.82948594 | 0/0 | f40372317610480f |
| flat_land | P_candidate | 258×258/float64 | -0.119275548 / 0.159686185 | 0.01124718 | 0.0122014715 | 0/0 | 910d761ce5a5443b |
| flat_land | A_local | 258×258/float64 | -0.119275548 / 0.159686185 | 0.01124718 | 0.0122014715 | 0/0 | 910d761ce5a5443b |
| flat_land | U | 258×258/float64 | 1.56143813 / 9.7521223 | 5.73209577 | 1.82921619 | 0/0 | b73eaef84f6f2356 |
| flat_land | C_rounded | 258×258/float64 | 1.56 / 9.75 | 5.73209648 | 1.82922196 | 0/0 | 1d1c72997bc9f2d3 |
| flat_land | C_current | 258×258/float64 | 1.55999994 / 9.75 | 5.73209648 | 1.82922195 | 0/0 | 9ac69f8c4148ac00 |
| flat_land | Q_round | 258×258/float64 | -0.00499976939 / 0.00499970636 | 7.06869377e-07 | 0.00289195803 | 0/0 | 0d7fc62b3234b207 |
| steep_rough | native_raw | 84×84/float32 | 80294 / 174537 | 121373.133 | 24264.0031 | 0/0 | bcdaa138b144305a |
| steep_rough | native_scaled_rounded | 84×84/float32 | 802.940002 / 1745.37 | 1213.73133 | 242.640031 | 0/0 | 9e1777461a81eae4 |
| steep_rough | warp_prepared | 84×84/float32 | 802.940002 / 1745.37 | 1213.73133 | 242.640031 | 0/0 | 9e1777461a81eae4 |
| steep_rough | B_bilinear | 258×259/float32 | 807.377014 / 1741.62573 | 1213.50301 | 236.849874 | 0/0 | 1fcd614e6be0e9a8 |
| steep_rough | B_cubic | 258×259/float32 | 805.87207 / 1742.62036 | 1213.49749 | 236.966409 | 0/0 | 0b6eb5385aafa41a |
| steep_rough | X_stack_I06 | 7×258×259/float32 | 0 / 1741.62573 | 173.669267 | 433.84693 | 0/0 | 113982a40ab14fc6 |
| steep_rough | P_raw_primeiro_forward | 1×1×144×144/float32 | -0.163034827 / 0.12583895 | 0.00207099069 | 0.0222169394 | 0/0 | a268b5a80ba57fc0 |
| steep_rough | B_current | 258×259/float64 | 807.377014 / 1741.62573 | 1213.50301 | 236.849874 | 0/0 | c788328fd6aa0bb3 |
| steep_rough | P_candidate | 258×259/float64 | -0.163034827 / 0.118561432 | 0.00809057916 | 0.0167981477 | 0/0 | 673a0255419692c4 |
| steep_rough | A_local | 258×259/float64 | -0.163034827 / 0.118561432 | 0.00809057916 | 0.0167981477 | 0/0 | 673a0255419692c4 |
| steep_rough | U | 258×259/float64 | 807.365171 / 1741.6327 | 1213.5111 | 236.842334 | 0/0 | 209f5dada7ea60c0 |
| steep_rough | C_rounded | 258×259/float64 | 807.37 / 1741.63 | 1213.51111 | 236.842344 | 0/0 | 1f7d125f2c195b88 |
| steep_rough | C_current | 258×259/float64 | 807.369995 / 1741.63 | 1213.51111 | 236.842344 | 0/0 | 4e3043c93dbf0333 |
| steep_rough | Q_round | 258×259/float64 | -0.00505285989 / 0.00505227987 | 9.78131298e-06 | 0.00289016534 | 0/0 | 7565031fc6bc4dc8 |

Nas três ROIs iniciais, a leitura nativa observada tem shape 84×84; todas as
grades alvo têm validade plena. Em multichunk, a validade é externa e os
momentos de arrays preenchidos/sentinel incluem seus valores finitos; não
interpretar esses momentos integrais como estatística altimétrica dos válidos.
Os fingerprints detalhados de todos os estágios locais das nove ROIs estão
em `historical_divergence.json`/`roi_*/evidence.json`; os dos forwards estão
em `variants.*.forwards`. Na agregação de P_raw, NoData aparece como null no
fingerprint integral porque a máscara espacial foi removida no flatten; as
contagens canônicas correspondentes estão em
`causal_validation.json::all_input_isolation_checks` e nos registros por tile.
Não se infere NoData a partir do residual ser zero.

| Estágio N autenticado para o checkpoint | Fingerprint histórico recuperado |
|---|---|
| MDT original/resampled, Sentinel original/alinhado | Indisponível: arrays e profiles originais ausentes |
| input.tif, target.tif e batch após augmentation | Indisponível; dtype no forward seria float32 pela receita, valores não comprovados |
| X entregue ao modelo na execução de treinamento/inferência antiga | Indisponível; state_dict não contém estatísticas de X |
| P_raw, trend e composição antiga pré-export | Indisponível; não é permitido preencher estes campos com contrafactuais I07 |
| C_hist final | Disponível e autenticado por hash I06; fingerprints espaciais reamostrados por nearest registrados separadamente |

## 9. Primeira divergência e último estágio equivalente

### 9.1 Comparação das receitas preservadas N × atual

**FACT:** fontes/épocas e operações já diferem na aquisição. Não existe um
prefixo de arrays históricos autenticados que permita dizer “este MDT/S2 era
idêntico, e somente depois mudou”. A primeira divergência escrita é a fonte
MDT e a configuração de aquisição; a primeira diferença algorítmica na
preparação é grade/reamostragem cubic versus scale/round/bilinear.

Arquivos responsáveis: `models/DEM_SuperRes.ipynb::fetch_gee_data` (célula 5)
e `preprocess_dataset` (célula 7) versus
`real_input_alignment.py::read_fabdem/_read_preprocessed_fabdem_band` e
`grid_alignment.py::GridAlignmentService.build_target_grid`.
`628da1b` introduziu bilinear no serviço; `83ee3e3` introduziu a preparação
atual scale/round/mask antes do warp. Não há commit histórico do treinamento
que comprove qual desses contratos alimentou os pesos.

### 9.2 Fronteiras isoladas causalmente

| Ensaio | Última fronteira comprovadamente equivalente | Primeira diferença | Resultado |
|---|---|---|---|
| Kernel MDT | Mesmo native_raw, máscara, scale/round, sentinel, janela, CRS, affine e validade alvo | B_bilinear versus B_cubic | Diferem em flat/steep; seguem iguais no oceano constante |
| Polaridade canal 7 | Mesmo X canais 1–6, grid, dtype, validade externa e pesos | Canal 7 inteiro invertido | 100% dos valores do canal mudam; efeito raw pequeno em nove ROIs |
| DN/reflectância | Mesmo X canais 1/6/7, grid, validade e pesos | Canais 2–5 multiplicados por 10000 | Efeito raw maior, não fecha gap |
| Soma à base cubic | Mesmo P_candidate capturado e mesma validade/rejeição/round | Base na soma | C muda ~0,544 m MAE em steep; gap restante aumenta |

“Última fronteira equivalente” nesta tabela pertence aos **ensaios pareados**,
não à execução produtora histórica. Para essa execução, **nenhum estágio de
arrays anterior ao output foi autenticado**. O único checkpoint utilizado em
I06/I07 é idêntico; isso é identidade de artefato entre os experimentos atuais,
não prova do checkpoint usado para gerar C_hist.

## 10. Teste causal e controles

As três ROIs iniciais são as seleções I06 `ocean_core`, `flat_land` e
`steep_rough`. Não houve nova seleção otimizada para favorecer uma hipótese.
O script [diagnose_sr_historical_divergence.py](../scripts/diagnose_sr_historical_divergence.py)
implementa ensaios derivados das operações de código documentadas.

1. Autenticar inputs/checkpoint/I06; reconstruir o stack local somente dos
   tiles X salvos, conferindo cobertura, overlaps e hashes.
2. Reutilizar P_raw salvo para o controle de merge/composição: mesmos
   TilePlanner/feather/finalizer atuais. P_candidate e C_rounded foram exatamente
   iguais aos NPZs I06 em todos os dez chunks locais. Essa etapa não faz forward.
3. Rodar somente as entradas alteradas: máscara; DN; máscara+DN; canal MDT
   cubic. Pesos, eval, CPU, uma thread, float32 e tiling permanecem fixos.
4. Gravar gate de candidato após as três ROIs: inversão de máscara com efeito
   raw não zero em todas. Só então expandir **mask_only** às outras seis ROIs.
5. Validar controles pareados no primeiro tile das três iniciais: o forward
   com X intacto foi exatamente igual ao P_raw I06, e repetir mask_only foi
   exatamente igual ao contrafactual salvo. Diferenças nos dois controles =0.
6. Conferir bit a bit os canais preservados em cada forward de cada variante;
   o fator espectral e inversão de máscara também foram conferidos exatamente.
7. Para a primeira transformação isolada (kernel MDT), separar seu efeito
   pela rede do efeito direto da base na soma, reutilizando o MESMO residual.

Foram **207 forwards contrafactuais**, mais **3 controles de X intacto e
3 repetições de mask_only**. Esses controles limitados verificam a atribuição
causal; não repetem o pipeline atual nas nove ROIs. Não houve treinamento,
busca de hiperparâmetros, ganho de residual ou tentativa de “melhorar” o output.

Os espectros DN contrafactuais são `float32(X_espectral)*10000` dos tensores
atuais. O cast float32 impede recuperar necessariamente os bytes DN originais;
não se alega export GEE nem profile Sentinel original. NDVI continua fixo no
ensaio espectral, para isolar a escala. Quantização uint do notebook não foi
inventada ou escolhida sem seu profile histórico.

O teste kernel invoca o helper atual somente para observar a leitura nativa e
autenticar B contra I06. Depois usa os MESMOS dados preparados e grade com
`Resampling.cubic`. Preserva o halo nativo de um pixel do I06; cubic pode usar
tratamento de borda distinto. É um ensaio de troca de kernel no domínio atual,
não o `read(out_shape)` do notebook, nem aquisição SRTM ou grid S2 antigos.

## 11. Resultados por ROI

### 11.1 Efeito da máscara nas nove ROIs

| ROI / chunk | Forwards | MAE ΔP_raw | Max abs ΔP_raw | MAE ΔP_candidate | MAE ΔC_local m | Max abs ΔC_local m |
|---|---|---|---|---|---|---|
| ocean_core | 9 | 2.97157308e-05 | 0.00029787235 | 2.34420753e-05 | 2.3736554e-05 | 0.0100000016 |
| flat_land | 9 | 2.96007191e-05 | 0.000303210691 | 2.33960215e-05 | 2.55393134e-05 | 0.0100002289 |
| steep_rough | 9 | 2.83557202e-05 | 0.000176299363 | 2.72548303e-05 | 3.05394997e-05 | 0.0100097656 |
| moderate_slope | 9 | 1.46774642e-05 | 0.000139791518 | 1.19200432e-05 | 1.26207543e-05 | 0.0100097656 |
| valley_like | 9 | 3.06226892e-05 | 0.000298526138 | 2.45926096e-05 | 2.47883257e-05 | 0.0100021362 |
| historical_positive_extreme | 9 | 2.96118265e-05 | 0.000343396328 | 2.34505154e-05 | 2.47888982e-05 | 0.0100097656 |
| historical_south_edge_interior | 6 | 3.68257395e-05 | 0.000194143504 | 3.6645209e-05 | 3.93587081e-05 | 0.0100097656 |
| historical_south_edge_boundary | 9 | 3.90201399e-05 | 0.000233396888 | 3.86952174e-05 | 3.74037932e-05 | 0.0100097656 |
| multichunk_control / chunk_00000 | 48 | 2.62168687e-05 | 0.000531991478 | 2.14840156e-05 | 2.07805115e-05 | 0.0100097656 |
| multichunk_control / chunk_00001 | 9 | 2.89320264e-05 | 0.000328918919 | 2.37372778e-05 | 2.01265332e-05 | 0.0100097656 |

As diferenças raw incluem halos repetidos. As diferenças C usam pixels
locais válidos e base/validade atuais fixas. O controle multichunk apresenta
os dois chunks separadamente: não foi fabricado um mosaico alternativo com
pesos congelados ou políticas near-zero possivelmente diferentes. Logo sua
coluna C não é um delta da saída final mosaicamente mesclada.

Em todas as variantes houve **zero rejeições pelo threshold 50**. A soma de
pixels source-invalid por chunks do multichunk é 2544, contando overlap, como
no I06; a polaridade do input mudou sem modificar essa validade externa.
O controle “interior sul” continua sem conter a âncora histórica sul: a saída
129×258 é o mesmo recorte I06. Não há conclusão causal na coordenada excluída.

### 11.2 Contrastes adicionais nas três ROIs iniciais

| ROI | Variante | Min/max P_raw | MAE ΔP_raw | Max abs ΔP_raw | MAE ΔC B fixo m | MAE gap restante m |
|---|---|---|---|---|---|---|
| ocean_core | mask_only | -0.127575785 / 0.163394839 | 2.97157308e-05 | 0.00029787235 | 2.3736554e-05 | 0.0126194337 |
| ocean_core | dn_only | -0.136045918 / 0.135389268 | 0.0099841213 | 0.110170402 | 0.00826167282 | 0.0130684752 |
| ocean_core | mask_and_dn | -0.136029735 / 0.135400638 | 0.0099843523 | 0.110088132 | 0.00826482768 | 0.0130629167 |
| ocean_core | dem_cubic_only | -0.127591878 / 0.163418442 | 0 | 0 | 0 | 0.012613124 |
| flat_land | mask_only | -0.12760292 / 0.163435072 | 2.96007191e-05 | 0.000303210691 | 2.55393134e-05 | 0.0643977854 |
| flat_land | dn_only | -0.198763981 / 0.214311004 | 0.021687307 | 0.158033736 | 0.0187616432 | 0.0682431928 |
| flat_land | mask_and_dn | -0.198779628 / 0.214440376 | 0.0216912801 | 0.158108614 | 0.0187670514 | 0.0682444493 |
| flat_land | dem_cubic_only | -0.127616107 / 0.163456216 | 2.8459255e-06 | 0.000100076199 | 2.85440021e-06 | 0.064398966 |
| steep_rough | mask_only | -0.165160805 / 0.132720053 | 2.83557202e-05 | 0.000176299363 | 3.05394997e-05 | 4.01108302 |
| steep_rough | dn_only | -1.06749666 / 1.01614094 | 0.0530282932 | 1.06507552 | 0.0559864084 | 4.0142771 |
| steep_rough | mask_and_dn | -1.0683763 / 1.01423609 | 0.0529743677 | 1.06595516 | 0.0559346296 | 4.01426664 |
| steep_rough | dem_cubic_only | -0.165261224 / 0.132746175 | 0.000147199637 | 0.00178088993 | 0.00015040852 | 4.01108081 |

“C com B fixo” isola o efeito da alteração de entrada mediado pela rede.
Todos os números de P_raw são unidade numérica bruta; os deltas C são metros
na convenção da composição atual. Não se igualam automaticamente essas unidades
às do target de treinamento.

### 11.3 Kernel MDT: efeito direto e mediado

| ROI | MAE ΔB m | Max abs ΔB m | MAE ΔC só base m | MAE ΔC input+base m | MAE gap input+base m |
|---|---|---|---|---|---|
| ocean_core | 0 | 0 | 0 | 0 | 0.012613124 |
| flat_land | 0.0113351625 | 0.275411606 | 0.0112985999 | 0.0112978487 | 0.068058912 |
| steep_rough | 0.544288653 | 5.12097168 | 0.544301735 | 0.544300095 | 4.19443728 |

**INFERENCE:** o efeito do kernel no canal da rede é muito menor que o efeito
direto da base na soma para estas entradas. A identidade antes de round, com o
mesmo residual, é `(B_cubic+r)−(B_bilinear+r)=B_cubic−B_bilinear`.
As diferenças finais incluem round/export float32. Em steep, o contraste de
base chega a 5,120972 m, mas não reproduz C_hist; o MAE espacial restante passa
de 4,011085 para 4,194437 m quando input e base usam cubic.

### 11.4 Gap observado e suficiência

| ROI | Pixels válidos finais | MAE C_hist−C_I06 m | Max abs gap m | MAE após mask_only m |
|---|---|---|---|---|
| ocean_core | 66564 | 0.012613124 | 0.159999996 | 0.0126194337 |
| flat_land | 66564 | 0.0643987259 | 1.58653831 | 0.0643977854 |
| steep_rough | 66822 | 4.01108541 | 28.3288574 | 4.01108302 |
| moderate_slope | 66564 | 0.922523274 | 6.92297363 | 0.922521714 |
| valley_like | 66564 | 0.994324765 | 13.9307098 | 0.994322324 |
| historical_positive_extreme | 66564 | 1.42199399 | 79.3499472 | 1.42199714 |
| historical_south_edge_interior | 33282 | 1.89193115 | 9.5769043 | 1.89193385 |
| historical_south_edge_boundary | 66306 | 7.54224535 | 1253.22699 | 7.5422413 |
| multichunk_control | 515285 | 1.3836757 | 24.6047363 | — |

Para tornar o diagnóstico espacial comparável, **C_hist foi transferido por
nearest à grade I06 de cada ROI**. Essa transferência é explícita e não é o
processamento histórico; mede diferença entre produtos sobre a mesma grade,
não loss contra truth. Os próprios grids de origem são distintos.
Os valores de T/R publicados em I03–I05 permanecem nas grades/populações
originais e não foram substituídos por estes números de ROI.

**FACT oceano:** C_hist é zero em 100% do recorte ocean_core comparado aqui,
enquanto C_I06 é zero em 7,132985%. mask_only produz 7,137492%, DN somente
21,691906% e máscara+DN 21,718947%. Nenhum explica a preservação oceânica
histórica. Os 99,718413% de R histórico zero do I06 referem-se à população
proxy oceânica anterior, não a este recorte específico.

**FACT âncoras:** máscara-only não produz P_raw >50 nem o evento histórico
positivo; a mudança de input alcança no máximo 0,0003434 na ROI do extremo
positivo. O gap espacial na ROI sul de borda permanece 7,542241 m de MAE.
Não se atribui seu artefato extremo à rede sem uma base/raw/montagem antiga.

**INFERENCE de suficiência, restrita aos ensaios:** máscara invertida é
insuficiente; retirar escala, isoladamente ou junto da máscara, é insuficiente;
trocar kernel MDT isoladamente no mesmo source/grade é insuficiente. A troca
de kernel também deixa o oceano constante inalterado. Não se descarta uma
interação com aquisição, normalização, targets ou composição históricos ainda
não autenticados. “Insuficiente neste ensaio” não significa “inócua em todos os
domínios” nem prova que o checkpoint foi treinado com o contrato atual.

## 12. Intervalo remanescente obrigatório

Para **N versus atual**, a diferença de receita está localizada antes de X;
o contraste algorítmico mais cedo testado é a reamostragem MDT. Para **C_hist
versus I06**, falta um prefixo autenticado de estágios. O menor intervalo
defensável continua:

```text
inputs efetivos / configuração e construção das grades
  -> preparação MDT/Sentinel -> X -> execução efetiva do checkpoint
  -> composição/validade/tiles/chunks/repair
  -> montagem/reprojeção externa -> C_hist persistido
```

**FACT:** as diferenças já existem nos valores/grids dos GeoTIFFs. Assim,
o cálculo posterior das métricas não é sua causa. A divergência de geometria
necessariamente passa pela definição de grade ou montagem/reprojeção anterior
ao produto final: C_hist tem passo ≈11,205882 em EPSG:3857, distinto do passo
10 da saída atual. Ela não revela se o primeiro tensor antigo já tinha essa
grade ou se houve warp posterior; não se pode deslocar a divergência para um
estágio mais específico apenas pelo header final.

Não há evidência para afirmar qual foi o **último estágio da execução antiga
comprovadamente equivalente**: nenhum array intermediário dessa execução foi
vinculado ao mosaico. Delimitar somente “pós-processamento” excluiria possíveis
inputs distintos; delimitar somente “canal 7” contradiz a insuficiência causal
medida e excluiria grid/montagem sem prova.

## 13. Limitações e evidência faltante

| Evidência faltante | O que permitiria localizar |
|---|---|
| Código/notebook realmente executado, outputs, versões e clone SHA, edits/retomadas do treino | Distinguir N escrito do contrato efetivo associado aos 15 epochs/195 steps |
| `lightning_logs/version_5` e checkpoint original epoch=14-step=195 com hash | Vincular execução original aos mesmos pesos; logs/loss não são deduzidos do optimizer state |
| McKinley input/target/HR/SRTM/S2 e profiles/scales/offsets/units/nodata/masks | Quantizar ou descartar quantização de NDVI/MDT/target; fechar aquisição/normalização e unidade |
| Batch pós-DataLoader + targets + P_raw original, com hashes | Encontrar a primeira diferença X/forward efetiva; avaliar funções/ambiente mantendo input igual |
| Input/base/Sentinel/forward do job produtor das ROIs antigas | Fechar a fronteira MDT/S2→X e testar o checkpoint contra entrada histórica autenticada |
| Metadata com checkpoint hash e revisão/config real de cada job | Distinguir jobs G que já usam validade=1 das receitas N; não confiar em `not_recorded` |
| Tiles/chunks/máscaras/pesos/repair e output pré-montagem antigos | Separar raw, composição e blend/reparo; localizar zeros, extremos e borda sul |
| Comandos/manifest de mosaico/warp/cut/fill de `fathomdem_sr10m_sc.tif` até C_hist, com hashes | Explicar a grade ≈11,205882, footprint e artefatos de borda sem atribuir tudo à inferência |

Outros limites: ROIs não são estatística global; nearest de comparação não
autentica geometria antiga; B-spline não é truth; não há referência altimétrica
independente; unidade original do target desconhecida; kernel atual/GDAL não
é execução SciPy/Rasterio original; máscaras internas e pixels inválidos podem
fazer a lógica de N diferir da inversão canônica testada; multichunk não teve
mosaico contrafactual; métricas N por batch não equivalem a momentos globais.

**HYPOTHESIS ainda aberta:** N pode ter sido editado/retomado; os arquivos
persistidos podem ter quantizado sinais/frações; o treinamento pode ter usado
normalização não preservada; inputs/cenas originais podem mudar a resposta;
zeros e extremos podem ter surgido em máscara/repair/montagem. Nenhuma dessas
hipóteses foi declarada causa localizada ou usada para corrigir o pipeline.

## 14. Conclusão e próximos passos derivados da evidência

**Localização de código concluída:** receita MDT/grade difere antes da rede;
o canal 7 é NoData=1 em N e validade=1 no atual; escala espectral e definição
da base da soma também diferem. **Validação causal concluída:** efeitos foram
medidos com inputs/pesos fixos, controles exatos e expansão condicionada para
nove ROIs. Nenhum dos contrastes executados é suficiente para explicar o gap.

**Localização exata da execução produtora histórica permanece não resolvida**,
com intervalo e ausências explícitos na seção 12. Não há suporte para uma
correção de polaridade, ganho do residual ou troca de interpolador agora.

Os próximos passos dependem de recuperação, nesta ordem:

1. Recuperar o input/batch original vinculado ao checkpoint e os metadados de
   treinamento. Conferir primeiro a fronteira de persistência/leitura antes
   de rodar qualquer novo forward.
2. Vincular o job produtor aos rasters usados nas ROIs e a C_hist por hashes;
   recuperar a montagem/reprojeção externa que explica os headers diferentes.
3. Com X antigo autenticado, comparar todos os canais e o mesmo forward;
   somente depois comparar base, máscaras, composição, tiles e mosaico.
4. Recuperar os estágios de oceano/extremo positivo/borda sul para testar o
   mecanismo correspondente; não repetir simplesmente o replay atual.

Nenhuma correção foi implementada. A investigação desta sessão para após
documentar as localizações comprovadas, a validação causal e os limites da
localização histórica.

## 15. Artefatos, reprodução e verificações

Raiz das novas evidências: `outputs/diagnostics/S01-I07-historical-divergence/`.
Consulta direta: [manifest e resultados](../outputs/diagnostics/S01-I07-historical-divergence/historical_divergence.json),
[controles causais](../outputs/diagnostics/S01-I07-historical-divergence/causal_validation.json)
e [código histórico examinado](../outputs/diagnostics/S01-I07-historical-divergence/examined_historical_code.json).

| Artefato | Conteúdo |
|---|---|
| `historical_divergence.json` | Manifest executado, inventário, gate, fingerprints e resultados das nove ROIs |
| `causal_validation.json` | Controles pareados, isolamento de canais, NoData agregado e composição direta do kernel |
| `candidate_gate_before_expansion.json` | Efeito causal das três iniciais antes da expansão |
| `roi_*/evidence.json` | Evidência de cada ROI/chunk, diferença espacial entre produtos |
| `roi_*/chunk_*/variant/forward_*/counterfactual.npz` | X/P_raw alterados; nunca sobrescrevem capturas I06 |
| `roi_*/chunk_*/variant/local_stages.npz` | X completo local, P_candidate, correção aceita, C com base fixa e validade externa |
| `source_probe.npz`, `kernel_composition.npz` nas três iniciais | Native read/prepared, B bilinear/cubic, efeitos diretos/totais de composição |
| `examined_historical_code.json` | Textos/hashes/SHAs completos de 18 blobs Git examinados |
| Inventários `tracked_sources`, `git_history`, `notebook_cells`, `artifact_metadata`, `cache` | Fontes/refs/células e conteúdo de metadados legível sem rede |
| `I06_preservation_before/after.json` | Identidade dos 738 arquivos I06 |
| `executed_script.py` | Cópia exata do código do ensaio principal; `validated_script.py` conserva o código dos controles; a versão final também automatiza a cópia de proveniência |

Comandos executados na raiz, no ambiente existente, sem novas dependências:

```powershell
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:OPENBLAS_NUM_THREADS='1'
& .\.venv\Scripts\python.exe scripts/diagnose_sr_historical_divergence.py
& .\.venv\Scripts\python.exe scripts/diagnose_sr_historical_divergence.py --validate-captured-run
```

O ensaio recusa output-dir existente; controles recusam sobrescrever
causal_validation.json. Para repetir, usar um diretório novo, preservando
a cópia do script executado conforme seu hash. Esta reprodução é de ensaios
contrafactuais, não de uma execução histórica que continua sem seus inputs.

Verificações executadas: autenticação de todos os X capturados; overlaps exatos;
merge/composição baseline exatamente iguais nos dez chunks; controles de
forward/repetição exatos nas três ROIs; isolamento de canais conferido em
19 combinações ROI/chunk/variante; estado/checkpoint/refs/I06 intactos.
Ruff check e format do script aprovado; Markdown e links do relatório
verificados. Não houve alteração produtiva que exigisse repetir a suíte
completa. Os próprios ensaios/controles são as verificações numéricas desta
etapa; a suíte de 512 testes do I06 não é apresentada como reexecutada no I07.

Ambiente executado: Python 3.12.4, PyTorch 2.13.0+cpu, NumPy 2.4.6,
Rasterio 1.5.1, GDAL 3.12.4; CPU, uma thread. Ensaio principal registrado em
2026-10-08T19:56:19Z–19:57:01Z (16:56–16:57 em America/Sao_Paulo), após
inventário e autenticação inicial. O timestamp não é de treinamento antigo.

