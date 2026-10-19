# S02-I09 — corpus scale-recursive e preparação congelada de M1

Data: 2026-10-19, America/Sao_Paulo. Etapa de preparação, sem treinamento.
O código é `scripts/build_sr_proxy_corpus.py`; testes em
`tests/unit/test_sr_proxy_corpus_build.py`. Artefatos/dados ignorados pelo Git
em `outputs/diagnostics/S02-I09-proxy-corpus/`; versão ativa em `run05/`.
Decisão e parâmetros numéricos finais constam do fechamento ao fim do relatório.

## 1. Objetivo

Materializar o corpus proxy 3×, congelar Sentinel e normalização TRAIN-only,
registrar batch por memória e entregar os contratos necessários a S02-I10.
Não executar optimizer/scheduler steps, épocas, seleção real de checkpoint,
inferência EVAL de modelo ou transferência 10 m. Somente o probe descartável
de memória pode executar forward/L1/backward sobre TRAIN.

## 2. Baselines e preservação

Branch `feature/hydrology-sr-v1.1`, árvore inicial limpa. HEAD inicial e
SR_BASELINE_S02_I09: `52ce2215fb06d97d2528a24f0b6442c01d8b375d`.
Âncora científica SR_BASELINE_S02_V1:
`a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`.
Main/origin/main/v1.0.0 peeled: `dd292f0060d234f19fc1a9ac9302231aac763d01`;
objeto tag `698ad90ccb23a407c49dc9ce6b047e7b5914b4a2`.
Origin `https://github.com/raphaelperrut/fabdem_sr_10m_saas_webservice.git`;
feature/main/tag conferidos ao vivo por `git ls-remote`, sem fetch.

Checkpoint legado SHA256:
`47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.
Source SHA256:
`049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.
`manifest_before.json` inicial autenticou 11.087 arquivos tracked, checkpoint,
source/sidecar e S01/S02-I01–I08. As versões seguintes acrescentam os arquivos
das tentativas anteriores ao conjunto protegido. Nenhum código produtivo foi editado.

## 3. Motivo do split v2

I08 reservou 44/10/9, suficiente para mínimo 20/5/5, porém insuficiente para
min_eval_blocks=20 do bootstrap. Antes de modelo/prediction/target error EVAL,
o usuário autorizou redistribuir os mesmos 63 macroblocks para 35/8/20.
São 55,56%/12,70%/31,75%; não chamar esse split de 70/15/15.

## 4. Preservação do v1 e versões de execução

`outputs/diagnostics/S02-I08-model-retraining-design/proxy_split_manifest.json`
permanece byte a byte intacto. SHA256:
`0f3679a7d43798eb268e107f117c66cf6c2d458199ae53540df3f991b67ef047`.
Status `PRESERVED_SUPERSEDED_FOR_TRAINING`. Identidade e status entram no v2.

A primeira tentativa selou v2, mas a consulta STAC recebeu HTTP400: o serviço
não possui mapping de ordenação para eo:cloud_cover. Não houve item selecionado,
modelo ou target error consumido. A correção retira a ordenação remota e mantém
paginação completa seguida da mesma ordenação local. Evidências e script da
tentativa ficaram intactos no root original. `run02/` preserva uma execução
anterior à correção final de formatação; não adquiriu dados. `run03/` usa o script
final daquela tentativa, com Ruff/testes aprovados antes do selo. A construção
por ranges remotos foi interrompida devido à latência e preservada parcialmente.
`run04/` usa cache compartilhado de assets completos, com hashes/ETag, e reutiliza
integralmente os 63 itens Sentinel já selados em run03, sem consulta ou seleção
nova. `run05/` aumenta apenas a concorrência de aquisição dos mesmos assets,
preservando run04 parcial: quatro conexões mediram aproximadamente1,4MiB/s e
as leituras independentes em paralelo melhoraram a taxa agregada. Os memberships
e todas as identidades dos assets foram comparados e são
idênticos. Os manifests registram toda essa linhagem;
nenhum manifesto selado foi sobrescrito.

## 5. Assignment v2

Schema `S02-I09-proxy-split.v2`; `SPATIAL_SPLIT_V2=BLOCKED_35_8_20`.
Reutiliza apenas median_elevation_m, median_slope_degrees, roughness_m,
zero_fraction, valid_fraction. Rank estável com average ranks nos empates,
rank-sum, estratos contíguos de até sete blocos, shuffle seed42 e assignment por
déficit com quotas globais exatas. Mudam somente quotas e proporções do I08.
Membership v1, prediction/error, residual previsto, cloud e resposta Sentinel
não participam. Duas execuções em memória exigiram resultados idênticos.

V2 ativo SHA256:
`e65f087a38d41f5cb42ecd0c6957e4272ffd92fb845aec9c8e6a1025e16aac5c`.
Esse hash identifica a versão de execução com geometrias, lineage e script;
I10 precisa verificá-lo, além do manifesto único do corpus.

## 6. Diversidade

Estatísticas das cinco propriedades congeladas por split e contagens de patches
estão em `split_v2_audit.json`. A auditoria exige mais de um valor de elevação
e slope em cada split e não adapta memberships após olhar distribuições.
Dados espectrais não participam da escolha de blocos.

| Split | Macroblocks | Patches |
|---|---:|---:|
| TRAIN | 35 | 1201 |
| DEV | 8 | 272 |
| PROXY_EVAL | 20 | 712 |

## 7. Bootstrap readiness

`SUFFICIENT_N_FOR_PREREGISTERED_CI`: EVAL tem exatamente 20 macroblocks.
Isso permite o cálculo futuro pré-registrado e não é significância observada.
I09 não executa bootstrap de modelo nem mede MAE/RMSE de modelo.

## 8. Seleção Sentinel e call graph produtivo

O código produtivo é autenticado em `sentinel_selection_contract.json`.
`real_pipeline -> StacSentinelProvider.fetch_sentinel2 -> _build_search_payload
-> _search_with_retry -> _scene_from_feature -> _bands_from_assets ->
align_sentinel2_scene -> _align_sentinel_asset -> _reproject_dataset_band ->
StackBuilder`.

Produção faz POST /search, bbox WGS84, collection sentinel-2-l2a, datetime UTC
2026-08-01T00:00:00Z/2026-08-31T23:59:59Z, cloud<=30 e limit10; recebe uma página,
ordena por cloud e retorna a primeira candidata com todas as bandas. Empates
mantêm a ordem não garantida da API. Assets tentam chave da banda/configuração
e alias red/green/blue/nir. Não há composição/mosaic de cenas. Warp contínuo
bilinear e fill por canal; StackBuilder aplica 0,0001 uma vez. O NDVI legado
não é reaproveitado pelo novo corpus.

I09 transforma bbox de cada macroblock para WGS84 com densify21, consulta a mesma
janela/coleção/cloud, pagina todo o resultado com limit100 e ordena localmente
por `(eo:cloud_cover, datetime, id)`. Escolhe a primeira candidata com as quatro
bandas e metadados válidos. Isso elimina o desempate e a seleção de subconjunto
dependentes da ordem da página. Não se ordena por coverage nem por resposta
espectral. A paginação só admite links do mesmo endpoint. Não testar outra janela.

## 9. Manifesto Sentinel

`sentinel_item_manifest.json` só é criado após completar os 63 blocos. Registra
item ID/collection/datetime/bbox/cloud, projection metadata, assets/chaves/bandas,
metadados completos dos itens e hashes, ordem de seleção e coverage geométrica.
Respostas paginadas e item selecionado ficam em `sentinel_queries/`, também
identificados por hash. HEAD dos assets registra Content-Length, ETag,
Last-Modified/version-id quando disponíveis. A versão ativa baixa cada um dos
52 assets uma vez, sob If-Match do ETag selado, exige Content-Length idêntico e
calcula SHA256 dos bytes completos em `sentinel_source_cache_manifest.json`.
Os mesmos assets correspondem a 13 itens STAC distintos. I10 não pode trocar itens.

## 10. DEM proxy

Source de I08: EPSG3857, 7777×10393, int32, nodata None, scale1/offset0,
pixel32,13428739056068 quadrado. T_native=float32(raw)×0,01, round2; zero válido;
datum UNAUTHENTICATED. D3 inalterado: média3×3 completa9/9, acumulador float64,
saída float32, coarse96,40286217168205. Bilinear coarse→nativo com mesma origem
e suporte estrito. R_target_m=T_native−B_proxy, METERS_BY_CONSTRUCTION.
Identidade T≈B+R exige erro absoluto≤1e−5 m. Sem truth10m/interpolação/high-pass.

## 11. Materialização espectral

Um cache raw alinhado por banda/macroblock, sem duplicação por patch. Assets
compartilhados completos ocupam 9,28 GiB; downloads limitados a 52 workers,
sem alteração de seleção, escala ou grid. Window reads locais dos COGs;
WarpedVRT bilinear diretamente no grid nativo EPSG3857,
sem passagem por 10 m. GDAL pode selecionar overviews COG automaticamente;
esse comportamento é registrado no contrato. Cada warp registra grids source e
target, dtype, nodata, overviews, item/asset, data de aquisição e hash do cache.

reflectance=float32(raw_band)×float32(0,0001) uma vez; sem ganho/clipping/offset
adicional/histogram matching. Assets não finitos/NoData do warp são preenchidos
com zero no canal correspondente; não alteram máscara DEM. Frações zero por
banda e all-spectral-zero são auditadas por bloco, sem mudar o split. Falha de
arquivo/asset bloqueia o corpus inteiro, sem substituição ou rebalanceamento.

## 12. NDVI novo

`float32((nir-red)/(nir+red+float32(1e-6)))`, a partir das reflectances no grid
proxy. Sem clipping e sem NDVI legado. Nonfinite bloqueia. Essa diferença já foi
explicitada no desenho I08; o futuro comparador legado conserva seu contrato.

## 13. Shards

Um diretório por macroblock em `shards/`: inputs.npy CHW com sete canais,
target.npy T_native, residual.npy R_target_m, valid.npy proxy-valid,
dem_valid.npy, coarse.npy e grid.json. Arrays contínuos float32, máscaras bool,
NPY sem pickle, leitura mmap; hashes de arquivo e lógicos incluem shape/dtype.
Ordem `[B_proxy,red,green,blue,nir,ndvi,dem_valid_mask]` congelada. Validador refaz
D3/bilinear/residual, NDVI e identidade, verifica máscara/finitude/shape/dtype.
Não pular shard inconsistente nem bloco selado indisponível.

## 14. Patch index

Suportes vêm do I08, sem seleção por espectrais ou residual. `patch_index.json`
registra ID/block/split, bounds globais/projetados e locais de support/core,
validity e identidade do v2. Support160, core128, halo16, stride128. Loader extrai
views/cópias de patches dos shards; nenhum tensor completo é persistido por patch.

Os shards guardam o bloco inteiro para evitar duplicação. `proxy_valid` descreve
validade numérica, não autorização para usar todo o bloco. Treino, normalização
e avaliação futura devem respeitar o índice congelado: inputs na união dos
suportes, labels/métricas na união dos cores elegíveis. Não avaliar pixels I06
ou guard bands apenas porque estão presentes fisicamente no shard.

## 15. Leakage

63 IDs únicos e disjuntos; mesmos macroblocks1065×1065 e guard band160 do I08,
erosão84 por lado incluindo dependência D3/bilinear4. Audit integral verifica
support e dependency dentro do bloco, nenhuma interseção com I06+buffer,
nenhum overlap de blocos/splits e core central correto. Não remover/repor patches
em função da aquisição. LEAKAGE_CHECK=PASS é obrigatório.

## 16. Channel7 support

Contagem de zeros por TRAIN/DEV/EVAL em `channel7_support.json`, sobre os pixels
proxy-válidos dos shards. A auditoria identifica eventual DEGENERATE_ALL_VALID;
isso não bloqueia, não remove o canal e não autoriza NoData sintético.
Limitação obrigatória no config congelado e template de metadata:

> channel7 was constant one on proxy TRAIN corpus; behavior for mask=0 was
> not learned from empirical TRAIN examples and is guarded operationally.

Não criar holes/cutout/mask augmentation/dropout DEM ou estratégia de nuvens nova.

## 17. Normalização TRAIN-only

Somente após selar v2 e materializar os shards. Seis canais contínuos com
mean/std populacionais ddof0, acumulador float64, algoritmo streaming Chan
em faixas de64 linhas. Usar pixels válidos únicos da união de support160 TRAIN
por macroblock; não contar overlaps repetidos. Função de fit sequer abre
DEV/EVAL. Segunda execução com shards em ordem reversa exige agreement
rtol1e−12/atol1e−10, pré-registrados e testados contra NumPy.

normalization_v1.json vincula TRAIN IDs, split hash, script hash, mean/std,
contagens únicas por bloco/total, target scale e algoritmo/dtype. Todos os
desvios precisam ser finitos e positivos. Channel7 continua0/1. Loader aplica
float32(x−mean_train)/std_train e zero em contínuos inválidos, preservando máscara.

## 18. TARGET_SCALE_M

Std populacional do residual métrico sobre união de cores128 TRAIN válidos
únicos, com contagem separada da união de inputs. Não usar a amostra I08 como
escala, nem clipar outliers. Inferência futura deve aplicar
R_pred_m=R_pred_norm×TARGET_SCALE_M antes de somar à base. Zero/nonfinite bloqueia.

## 19. DEV/EVAL sealing e controles mecânicos

DEV/EVAL usam exatamente parâmetros TRAIN. I09 verifica hashes, arrays,
grids/dtypes/finitude, contagens, loading e aplicabilidade/inversão de escala.
Não publica distribuição/erro de residual EVAL; não executa modelo nesses splits.
Usos proibidos estão listados no v2, incluindo fit, batch size, LR, época,
early stopping, arquitetura/loss/scheduler/augmentation, selection, thresholds,
debug baseado em performance e decisão de retreino.

## 20. Memory probe

Depois do corpus/normalização congelados, subprocessos descartáveis testam
batch1/2/4/8/16 com TRAIN real normalizado. SMP U-Net ResNet34 7→1,
encoder_weights=None, activation=None, seed42, uma thread. Detecção real
CUDA/MPS/CPU; registrar versões, memória baseline/disponível/pico.
Forward/L1 no core128 válido/backward apenas para medir memória e finitude.
Não registrar valor de loss como métrica ou critério de escolha. Hash dos
parâmetros antes/depois deve ser idêntico; os buffers BatchNorm descartáveis
podem mudar no modo train. Não instanciar optimizer nem persistir pesos.

## 21. Batch congelado

Maior candidato estável sem nonfinite com pico≤80% da capacidade mensurável.
Windows: min(memória física disponível, commit disponível) no início do probe,
comparado com PeakWorkingSetSize do processo. CUDA usa memória livre e pico
reserved do dispositivo. Pré-flight conservador pode parar antes de novo
batch quando extrapolação do pico incremental×1,25 exceder o orçamento.
Sem capacidade confiável, escolher o candidato anterior ao primeiro failure;
sem failure boundary e sem medida confiável, bloquear em vez de inventar margem.
Cada subprocesso usa inicialização nova; pesos não são usados no I10.

## 22. Training config congelado

training_config_frozen.json: ID deepdem-fabdem-s2-v1.1-proxy3x-m1,
FROM_SCRATCH, SMP_UNET_RESNET34_7_TO_1, encoder_weights=None, activation=None,
Adam LR1e−4/betas0,9 e0,999/eps1e−8/weight_decay0, schedulerNone, max30épocas,
patience5/min_delta0, seed42, L1_NORMALIZED_RESIDUAL_CORE128, batch medido.
Cada época futura é uma passagem por todos os patches TRAIN do índice congelado;
shuffle seedado por época, sem oversampling ou augmentation inicial.
Mudança exige nova versão de experimento, sem ajustar depois de ver EVAL.

## 23. Evaluation policy

Menor DEV normalized residual MAE com peso igual por macroblock; empate escolhe
época anterior. PROXY_EVAL uma única vez no checkpoint escolhido em DEV, sem
avaliação a cada época, reseleção ou retreino M1 após ver EVAL. FAIL permanece
FAIL; novo treino exige novo experiment ID. Bootstrap futuro por macroblock,
n20, paired M1/B0, 10.000 réplicas seed42, IC percentil95% para diferenças
MAE e RMSE; sem pixelwise p-values. Nada disso foi executado na I09.

## 24. Gates preservados

Sem alterar I08: macro MAE M1<B0 e RMSE M1<B0; mediana block improvement≥5%;
fração EVAL com melhora de MAE≥70%; upper95% CI diferença MAE≤0. Primárias
estruturais sem piora macro>2% versus B0. B0=0 exige erro candidato0.
Metadados/contratos de métricas e gates são copiados para
evaluation_contract_frozen.json; baseline bilinear, target apenas proxy nativo.

## 25. Provenance

proxy_corpus_manifest.json identifica por um hash único split/source/Sentinel,
asset cache/shard manifest/patch index/normalização/contratos/script. I10 deve
verificar esses hashes e todos os shards usados. Os receipts de fases impedem
misturar versões; source e checkpoint são reautenticados na CLI.
checkpoints futuros seguem schema I08 e checkpoint_metadata_template.json;
training commit/script/época/métrica/optimizer state ainda pertencem ao futuro.

## 26. Limitações

Sem truth independente de 10 m ou datum autenticado; supervisão é reconstrução proxy.
Os 63 blocos pertencem a um mosaico regional. Sem SCL/cloud por pixel, sem
composição temporal ou garantia de cobertura integral por uma única cena;
ausência espectral é zero auditado. Channel7 constante não ensina mask0.
Readiness de CI não é demonstração de accuracy. Memória de probe não mede
tempo de 30 épocas e não cria estado de optimizer Adam; a margem é conservadora,
e o treinamento futuro deve respeitar config/dispositivo congelados.

## 27. Validação

29 testes específicos I09 aprovados antes da construção da versão ativa. A suíte
completa sobre o script final passou: **676 passed, 1 skipped**, em 29,11s.
Há um aviso preexistente de depreciação httpx/Starlette.
Testes de API executados fora do sandbox devido ao bloqueio TestClient
já demonstrado na I08. Ruff e format --check dos novos Python obrigatórios.
Validação final acrescenta artifact audit, hashes das fases, preservação de
S01/S02-I01–I08, git diff --check e status. Sem commit/push.
O escopo final de preservação contém 11.269 arquivos, incluindo evidências das
tentativas anteriores. Resultado e hashes de fechamento constam de
`artifact_audit.json` e `manifest_after.json` na versão ativa.

## 28. Próxima etapa e fechamento

S02-I10 só pode iniciar se corpus, normalização, probe, contratos e auditorias
passarem. Esta etapa não inicia I10 automaticamente. Falha de bloco/contrato
exige S02_I09_CORPUS_REPAIR_REQUIRED e nova versão de output; não alterar dados
ou memberships selados para contornar uma falha.


Fechamento da versão ativa: os 63 shards e 252 warps locais foram materializados;
52 assets de 13 itens STAC estão cacheados uma única vez, com tamanho/ETag e
SHA256 de bytes completos. A auditoria independente confirmou bit a bit
raw×float32(0,0001), NDVI e grids nas 252 janelas. O controle mecânico de DEM
nos 63 blocos teve max roundoff 9,5367431640625e−7 m, abaixo do envelope 1e−5 m.
Esses checks não são métricas de desempenho de modelo.

Normalização: 21.416.960 pixels únicos de inputs TRAIN e 19.677.184 pixels únicos
de cores TRAIN; ddof=0, Chan float64, ordem reversa dentro de rtol=1e−12/atol=1e−10.
TARGET_SCALE_M=3,276184347757525 m. Não se usou o desvio da amostra I08. Zeros
espectrais físicos participam do fit em pixels DEM/proxy válidos; source inválido
recebe zero no domínio normalizado. Channel7 nunca é standardizado.

Channel7 zeros: TRAIN 0/39.697.875; DEV 0/9.073.800; EVAL 0/22.684.500.
DEGENERATE_ALL_VALID confirmado; nenhuma máscara sintética foi criada.
A limitação consta de training_config_frozen e checkpoint_metadata_template.

Probe real CPU, CUDA=false e MPS=false, PyTorch 2.13.0+cpu e SMP 0.5.0.

| Batch | Pico RSS (bytes) | Capacidade disponível inicial (bytes) | Parâmetros inalterados |
|---|---:|---:|---|
| 1 | 626810880 | 8800018432 | true |
| 2 | 638251008 | 8738734080 | true |
| 4 | 663388160 | 8787795968 | true |
| 8 | 841752576 | 8837783552 | true |
| 16 | 1206034432 | 8860856320 | true |

Batch congelado 16: pico 1206034432 bytes, 13,61% da capacidade inicial mensurável.
Todos os probes tiveram
outputs/loss/grads finitos e hashes de parâmetros iguais antes/depois.
BACKWARD_MEMORY_PROBE_ONLY=true; nenhum valor de loss foi usado como métrica.

optimizer steps=0; training epochs=0; new trained checkpoints=0;
PROXY_EVAL model evaluations=0; production changes=0.
S02_I10_FIRST_PROXY_TRAINING é a próxima etapa e não foi iniciada.

Decisões completas:

```json
{
  "SPLIT_V1_STATUS": "PRESERVED_SUPERSEDED_FOR_TRAINING",
  "SPLIT_V1_SHA256": "0f3679a7d43798eb268e107f117c66cf6c2d458199ae53540df3f991b67ef047",
  "SPLIT_V2_STATUS": "SEALED",
  "SPLIT_V2_SHA256": "e65f087a38d41f5cb42ecd0c6957e4272ffd92fb845aec9c8e6a1025e16aac5c",
  "SPLIT_V2_COUNTS": {
    "TRAIN": 35,
    "DEV": 8,
    "PROXY_EVAL": 20
  },
  "BOOTSTRAP_CI_DESIGN_READINESS": "SUFFICIENT_N_FOR_PREREGISTERED_CI",
  "LEAKAGE_CHECK": "PASS",
  "SENTINEL_SELECTION_CONTRACT": "DETERMINISTIC_CLOUD_DATETIME_ID_PAGINATED",
  "SENTINEL_ITEM_MANIFEST_SEALED": true,
  "CORPUS_BUILD_STATUS": "READY",
  "CORPUS_MANIFEST_SHA256": "218d667bc0c3ef356e4999bb9484d15bb7c165617dd0ee82bad629919df9e6b4",
  "PATCH_COUNTS": {
    "TRAIN": 1201,
    "DEV": 272,
    "PROXY_EVAL": 712
  },
  "CHANNEL7_TRAIN_SUPPORT": "DEGENERATE_ALL_VALID",
  "INPUT_MEAN": [
    566.5155061733259,
    0.026262427729219013,
    0.0304515277243328,
    0.02289043526782289,
    0.12334811077166262,
    0.3144721690738374
  ],
  "INPUT_STD": [
    404.256456538713,
    0.06382048516664957,
    0.0632676759101349,
    0.061290347588475624,
    0.1463944802641172,
    0.40450516603415193
  ],
  "TARGET_SCALE_M": 3.276184347757525,
  "NORMALIZATION_FIT_SPLIT": "TRAIN_ONLY",
  "DEV_CONSUMED_FOR_TUNING": false,
  "EVAL_CONSUMED_FOR_TUNING": false,
  "PROXY_EVAL_V2_SEALED": true,
  "TRAINING_DEVICE": "cpu",
  "MEMORY_PROBE": "BACKWARD_MEMORY_PROBE_ONLY",
  "BATCH_SIZE": 16,
  "PARAMETER_UPDATE_STEPS": 0,
  "TRAINING_EXECUTED": false,
  "NEW_CHECKPOINT": false,
  "PRODUCTION_CHANGE": false,
  "NEXT_STAGE": "S02_I10_FIRST_PROXY_TRAINING",
  "NEXT_STAGE_STARTED": false,
  "CLAIM_SCOPE": "PROXY_CORPUS_FINALIZATION_AND_TRAINING_PREREGISTRATION_ONLY",
  "training_epochs": 0,
  "PROXY_EVAL_model_evaluations": 0
}
```

Status Git ao fechamento:

```text
?? docs/V1_1_S02_PROXY_CORPUS_FINALIZATION.md
?? scripts/build_sr_proxy_corpus.py
?? tests/unit/test_sr_proxy_corpus_build.py
```

Para verificar os outputs ativos, usar explicitamente
`--output-dir outputs/diagnostics/S02-I09-proxy-corpus/run05`; o root contém a
tentativa inicial preservada. Fases concluídas recusam overwrite, inclusive
verify após manifesto final existente. Cada nova execução requer novo root
e manifest_before preservando refs/arquivos antes das fases.
