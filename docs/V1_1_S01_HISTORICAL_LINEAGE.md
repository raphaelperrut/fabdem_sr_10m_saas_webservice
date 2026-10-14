# V1.1 S01-I08 — Autenticação da linhagem histórica do pré-processamento

Investigação encerrada em 2026-10-09, America/Sao_Paulo.

```text
BASELINE_I08 = e87db810dc6b71c4cc0999ca22e64385f2153afb
historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE
HISTORICAL_FORENSICS_GATE = PASS
```

## 1. Objetivo e resultado

Autenticar separadamente A, dados/preprocessing/treinamento/checkpoint, e B,
inputs/execução/montagem do produto C_hist. Não se presume que tenham o mesmo
código, dataset, ambiente ou tensor. Esta etapa é de proveniência; não houve
treinamento, forward, aquisição Sentinel/STAC, variante ou correção de pipeline.

**FACT:** foram recuperadas cópias adicionais, três backups do projeto, objetos
Git de um ZIP antigo, registros de jobs e históricos QGIS. As cópias do notebook
e checkpoint são idênticas às atuais. Não foram recuperados os inputs/targets,
logs ou tensors originais necessários para autenticar A. Os novos registros
também não vinculam os produtos intermediários à criação de C_hist.

**INFERENCE:** o corpus inspecionado está esgotado para esta pergunta. Existem
arcos curtos autenticados por hash, mas nenhuma cadeia defensável
inputs → preprocessing → X → execução → produto histórico das duas linhagens
alvo. Essa ausência não é prova de que os artefatos nunca existiram.

Classificação das afirmações:

- **FACT:** bytes, metadados, código ou registro observado diretamente. Código
  escrito, log referenciando um path e parâmetro declarado não provam sozinhos
  a configuração efetivamente executada.
- **INFERENCE:** conclusão indireta, acompanhada de suas premissas.
- **HYPOTHESIS:** explicação ainda não testada/autenticada; não orientou novas
  variantes nesta etapa.

## 2. Baseline e hashes de preservação

**FACT:** a captura inicial antecedeu a investigação. Branch correta, árvore
limpa, upstream sincronizado, nenhum diff staged/unstaged. O HEAD atual já
continha o commit humano da I07; o baseline desta etapa não é o HEAD da I06.

| Referência / input | Identidade SHA256 ou Git SHA completo |
|---|---|
| Branch | feature/hydrology-sr-v1.1 |
| BASELINE_I08 / HEAD | e87db810dc6b71c4cc0999ca22e64385f2153afb |
| main | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| v1.0.0^{} | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| Checkpoint SHA256 | 47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd |
| source_dem mosaico_fathom_30m_3857.tif | 049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b |
| source_dem mosaico_fathom_30m_3857.tif.aux.xml | bb0c0edf63c2a5584d25ecc9f90e99557681df7230f32d84676296e4ff843ba9 |
| sr mosaico_fathom_sr_10m_3857.tif | 36a758137c5af7d07af8732878e88c0280941196c2871e6d25bab9eb32ba09bf |
| sr mosaico_fathom_sr_10m_3857.tif.aux.xml | 1eefe6342e36f55cb973235f3016d0afc0d3006ffaa758b73c6cef3416cc49c1 |
| baseline mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif | 026ae783b447ec0800e6c55ef09c9256746ba12f7bbe70226a49ef2c50228b2b |
| baseline mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif.aux.xml | d3211edd725fc7e27501416fefe6331d70c478c1568db6b0506259a0cc3b79b1 |

`baseline_start.json` registra SHA antes da análise, checkpoint, Git status
legível, porcelain v2 com branch/untracked, ignored, diff, cached diff e todas
as refs. `preservation_before.json` completa a autenticação de inputs e
sidecars, **738 arquivos I06**, **256 arquivos I07** e **271 arquivos
rastreados**. Preservação é comparação de tamanho/SHA256, não somente mtime.

I06 e I07 mantêm suas classificações e resultados. I08 não promove o replay
atual a histórico nem reinterpreta R=C−B aproximado como residual bruto.

| Dependência | Versão observada |
|---|---|
| Python | 3.12.4 |
| NumPy | 2.4.6 |
| Rasterio | 1.5.1 |
| GDAL | 3.12.4 |
| torch | 2.13.0+cpu (runtime; metadata do pacote 2.13.0) |
| segmentation-models-pytorch | 0.5.0 |
| lightning | não instalado |
| pytorch-lightning | não instalado |
| scipy | não instalado |
| albumentations | não instalado |
| pyproj | 3.7.2 |
| PyYAML | 6.0.3 |
| fsspec | 2026.7.0 |
| tifffile | não instalado |

São versões da auditoria local, não versões inferidas do treino. A versão
Lightning serializada no checkpoint é 2.5.5; Lightning/SciPy/Albumentations
não estão instalados neste ambiente e não foram instalados. PyTorch foi usado
somente para leitura `weights_only=True` e inspeção dos estados.

## 3. Metodologia e escopo fechado

1. Congelar baseline/artefatos e impedir sobrescrita dos JSONs I08.
2. Examinar o checkout e todo Git local alcançável por refs **e reflogs**,
   incluindo refs Codex; procurar nomes e strings especificados pela tarefa.
3. Catalogar arquivos/headers e ler scripts, JSONs, caches, payloads sem
   extensão e sidecars nos paths locais relacionados ao projeto.
4. Ampliar a descoberta por nomes em Downloads, Desktop, Documents,
   OneDrive/Documentos e D:/Download; investigar somente resultados pertinentes.
5. Inspecionar ZIPs sem executar seu conteúdo. O ZIP recuperado do Git continha
   outra base de objetos Git; seus objetos, inclusive não alcançáveis por refs
   atuais, foram examinados num diretório I08 separado.
6. Inspecionar o checkpoint sem instanciar rede ou executar forward.
7. Ler SQLite de jobs e histórico QGIS em modo read-only; relacionar seus
   registros, projeto QGZ e histórico PowerShell aos arquivos por hash/path.
8. Conferir o repositório público explicitamente citado pelo README antigo
   e buscar pontualmente nomes conhecidos no Drive conectado. Nenhum asset
   Sentinel foi consultado ou baixado.
9. Aplicar os gates de X histórico e parar após o corpus delimitado.

Os arquivos `.env`, diretórios de dependências, credenciais e caches de ferramentas
não foram usados como fontes. A descoberta ampla por nome não equivale a ler
documentos pessoais sem relação com o projeto. Não se procurou indefinidamente
em discos antigos, backups não relacionados ou contas remotas desconhecidas.
O path Colab `/content/drive/MyDrive/DEM_Project` não está montado localmente;
a conta Drive conectada não é presumida como a conta do autor original.

Contagens verificadas:

| Corpus / busca | Resultado |
|---|---|
| Git atual + refs + reflogs | 155 commits, 1909 objetos, 846 blobs únicos |
| Git dentro do ZIP | 2174 objetos, 1150 blobs; 145 commits / 94 árvores distintas |
| Arquivos locais nos sete roots pertinentes | 2223 arquivos com hashes; 709 headers raster; 0 erros |
| ZIPs externos + ZIP Git | 6 + 1 examinados |
| Notebook | 6 cópias físicas/ZIP + Git local + Git arquivado + dois commits públicos: 1 conteúdo único |
| Checkpoint | 3 cópias soltas + 3 entradas ZIP + LFS arquivado: 1 hash de pesos |
| Jobs/payloads/manifests | 21 jobs; 54/54 checksums confirmados; 18 manifests |
| QGIS | 642 registros, 15 referentes a Fathom; 58 hits nome/warp/merge/clip examinados |
| Drive | busca exata: 0; ampliada: 1 documento de planejamento; 0 artefatos de treino |

As contagens de objetos/cópias se sobrepõem; não são contagens de fontes
independentes. A identidade de uma cópia não acrescenta uma execução observada.

## 4. Inventário completo de evidências

Os inventários completos, com path, origem, SHA256, tamanho e mtime UTC/ns,
estão em [local_inventory.json](../outputs/diagnostics/S01-I08-historical-lineage/local_inventory.json),
[git_search.json](../outputs/diagnostics/S01-I08-historical-lineage/git_search.json)
e [job_records.json](../outputs/diagnostics/S01-I08-historical-lineage/job_records.json).
O suplemento [source_records_supplement.json](../outputs/diagnostics/S01-I08-historical-lineage/source_records_supplement.json)
registra os hashes/tamanhos/mtimes do QGZ e históricos, o SHA da entrada QGS
interna e o hash da representação textual recuperada do documento Drive.
Esse último hash não é apresentado como hash dos bytes nativos de Google Docs.
Para ZIPs há também SHA do arquivo, entradas, tamanhos, datas ZIP sem timezone
e hashes do conteúdo pertinente; para Git, SHA de blob/commit/ref e hits de
strings. Mtime e datas ZIP registram armazenamento/importação, não o treino.

| Fonte / origem | Relação alegada | Relação autenticada / classe |
|---|---|---|
| `models/DEM_SuperRes.ipynb`, Git e cópias externas | Receita do modelo treinado em McKinley | FACT: mesmos bytes/células; execução e associação aos pesos não autenticadas |
| Checkpoint atual, cópias D:/fabdem_saas e Asimov, backups ZIP/LFS | Pesos treinados pela receita preservada | FACT: mesmos bytes e estados; callback contém path version_5, sem dataset/code hash |
| Git atual e reflogs | Versões antigas do preprocessing/serviço | FACT de código preservado; não comprova revisão executada para C_hist |
| ZIP `.github.zip` recuperado do Git | Backup antigo | FACT: objetos Git + LFS; pesos iguais, mesmo notebook, nenhum input/target/log de treino localizado |
| Três ZIPs AGO/SET26 | Snapshot antigo do projeto | FACT de snapshot, mesmos artefatos de modelo; não contêm treino original ou outputs Colab |
| `D:/fabdem_saas/...-main` e `D:/var/dtm_sr/jobs-ui-real.db` | Execução antiga do serviço | FACT: job de junho, hashes de source/checkpoint/output corroborados; geografia fora de C_hist |
| `var/artifacts` / `var/cache` atuais | Jobs produtores dos tiles regionais | FACT: 54 payloads conferem com descritores, incluindo seis do projeto antigo; relação final com C_hist apenas POSSIBLE ou REJECTED |
| `D:/FathomDEM` | Tiles nativos e script de mosaico source | FACT: seis sources regionais coincidem com inputs arquivados por hash; script /100 sem prova de execução/montagem de C_hist |
| `D:/teste_fathom_SR` e `fathomdem_teste/tmp` | SR, intermediários e produtos hidrológicos | FACT dos bytes/headers; nomes de intermediário não autenticam sua posição na cadeia |
| Projeto `hidro_teste_sr.qgz` | Projeto que usa C_hist | FACT: datasource aponta para os três rasters conhecidos; não contém receita de criação do mosaico |
| QGIS `user-history.db`, console history e QGIS3.ini | Processamento/exportação antigos | FACT: uso downstream de C_hist, hillshade/fill/noflow; nenhum registro de criação do C_hist identificado |
| PowerShell ConsoleHost_history | Comandos antigos do runtime | FACT de comandos digitados, sem sucesso/output/versões garantidos; não contém a montagem autenticada de C_hist |
| README Asimov e repositório público nfl0/DEM_SuperRes | Origem documental do notebook | FACT de identidade do blob; não há checkpoints, treinamento/logs/dados no tree publicado |
| Drive conectado | Possível localização de DEM_Project | FACT: busca exata sem hits; busca ampliada encontrou um documento de planejamento, sem linhagem de treinamento/job |
| I01–I07, JSONs diagnósticos e testes | Resultados anteriores e invariantes | FACT de análises anteriores; textos derivados não são novos logs da execução histórica |

O arquivo Git grande não foi ignorado: blob
`ad635684792d3d0f3a1e677ffcf7eef1441dc38c`, `.github.zip`, foi recuperado por
leitura de `git cat-file`, SHA256
`c54df91c42fad7a037a47e0bfd9024a9b866bd129d58e853a41c0cbca5366b8d`.
Suas 1083 entradas incluem `.git/objects` e o LFS dos pesos. A cópia extraída
dos objetos está dentro dos novos outputs I08; não altera `.git` do projeto.
O único blob órfão grande restante (20.079.616 bytes) foi inspecionado: cabeçalho
MZ/PE de executável Windows, sem nome de arquivo num commit alcançável;
não foi executado nem considerado input/target/checkpoint de treinamento.

| ZIP externo | Bytes | SHA256 |
|---|---|---|
| fabdem_sr_10m_saas_webservice_18SET26.zip | 274803281 | f0263aad4ce10b33cde75deec06c76e422512a1619504cdf63a550a9eb3599e0 |
| fabdem_sr_10m_saas_webservice_26AGO26.zip | 275030749 | 97e309294f3001b8a81601bad96a9bedda35caa89cb14a9c6a995a1fa2e3d197 |
| fabdem_sr_10m_saas_webservice_26AGO26_2.zip | 275031735 | 02249aa7e36a9e065df371e4b0c932dc1fd36fbe1119e899e9f7b2e2295931a4 |
| fabdem_sr_10m_saas_webservice-main.zip | 392370 | 683f101df024cde4a25ec0edf9f06c50372f845e85e19e55f19430545f7ad34b |
| dtm_sr_saas_docs.zip | 52260 | 5f04f0f295905fbcf6fad2e2812f8c9112b0cc67b3c5a4295536ad087923648a |
| dtm_sr_saas_docs_com_issues.zip | 144659 | b0dc65b7d88539cdf0f82d3a8077d56d71e18b298163a71da087abce67a15d34 |

## 5. Linhagem A — treinamento/checkpoint

```text
dados McKinley/SRTM/S2                         [N: referência, sem bytes originais]
  -> preprocessing cubic / NDVI / NoData      [N: código escrito]
  -> input.tif / target.tif                   [ausentes]
  -> CustomDEMDataset / augmentation          [N: código escrito, sem execução salva]
  -> X e target pós-DataLoader                [ausentes]
  -> execução Trainer / version_5             [logs ausentes]
  -> checkpoint observado                    [bytes/estados autenticados]
       callback: .../version_5/checkpoints/epoch=14-step=195.ckpt
```

**FACT:** o checkpoint incorpora esse path. Isso autentica o **conteúdo da
referência serializada**, não a existência atual de version_5 nem o notebook,
dataset ou configuração que originou o estado. Não há hashes, scene IDs de
treino, manifest de dados, versão Git, config ou metadados de DataModule que
fechem qualquer arco upstream dessa execução.

**INFERENCE:** 50 amostras e batch 4 da receita dariam 13 batches por época;
15×13=195 é compatível com os contadores. Continua insuficiente para vincular
dataset/notebook/checkpoint. Nenhuma coincidência aritmética foi usada como
autenticação. A receita literal de cinco épocas continua diferente do estado
de 15 épocas completas observado.

## 6. Análise do checkpoint

Fonte: [checkpoint_full_metadata.json](../outputs/diagnostics/S01-I08-historical-lineage/checkpoint_full_metadata.json).
Inspeção segura `torch.load(..., map_location='cpu', weights_only=True)`;
nenhum fallback de pickle irrestrito, alteração de arquitetura ou forward.

| Campo | FACT observado |
|---|---|
| epoch / global_step | 15 / 195 |
| Épocas completas / batches totais | 15 / 195 |
| Batch/steps corrente da época | 13 / 13 |
| Lightning version | 2.5.5 |
| State dict | 278 entradas: 232 float32, 46 int64; todas finitas |
| Primeiro layer | model.encoder.conv1.weight: [64,7,7,7] |
| Último layer | model.segmentation_head.0.weight: [1,16,3,3] |
| Optimizer state | 140 entradas; step=195; 1 grupo / 140 parâmetros |
| Campos optimizer | lr=0.0001; betas=[0.9, 0.999]; eps=1e-08; weight_decay=0 |
| Scheduler | lr_schedulers=[]; contadores scheduler=0 |
| Callbacks | ModelCheckpoint monitor=None; best_model_score=None; path version_5/epoch=14-step=195; kth_value=inf (metadata) |
| Val/test/predict | Contadores zero no snapshot; não prova ausência de avaliação externa |
| Metadata de dados/código | hyper_parameters/DataModule/dataset/config/git_sha ausentes |

O JSON conserva a estrutura serializada completa, incluindo loops/callbacks,
todos os grupos/estados de optimizer, scheduler vazio, todas as chaves e todos
os 699 tensors encontrados recursivamente. Tensores são representados por
shape/dtype/min/max/mean/std/zeros/NaN/Inf e SHA lógico; valores não finitos de
metadados ficam explicitamente codificados, nunca confundidos com pesos.

**FACT:** os 278 tensors do state_dict são finitos; 46 buffers
`num_batches_tracked` registram 195. Há 138 entradas de running_mean,
running_var e contadores BatchNorm. Essas estatísticas caracterizam estados
salvos, não identificam canais, reflectância, unidade, dataset ou quantidade
de crops únicos. Não se inverteu BatchNorm para inventar a distribuição de X.

| Estado | Shape serializado | Min / max | Mean / std | SHA256 lógico |
|---|---|---|---|---|
| model.encoder.bn1.running_mean | 64 | -2377.29492 / 2508.39258 | 24.5066575 / 725.964111 | 2c85265708f8a6217fc680a36bcb559dc908403ecab44edc82125401a74a235c |
| model.encoder.bn1.running_var | 64 | 1.63974747e-07 / 6682194.5 | 646062.901 / 1317119.37 | c6367b423464e9201c3000e5b9647bb42c5b2351d511fdbbfa84eb1d76ffc240 |
| model.encoder.bn1.num_batches_tracked | 1 | 195 / 195 | 195 / 0 | fa834e510b90aa20005f646dc6cf80c00dcf3013f2b5ac73c53fe3824a2624ae |

O hash lógico segue a serialização do I06: array contíguo NumPy, header JSON
com dtype/shape ordenado, separador nulo e bytes C. Scalars torch viram arrays
contíguos de uma posição nessa representação; as formas dos layers acima
são as formas reais dos pesos. Hash de array não é SHA do arquivo checkpoint.

**FACT:** não existem top-level `hyper_parameters`, `datamodule_hyper_parameters`,
`datamodule_state_dict`, `dataset`, `config` ou `git_sha`. A varredura dos valores
string recuperou somente Lightning 2.5.5 e paths do callback/strings vazias.
O nome da classe de optimizer não é serializado: campos compatíveis com Adam
não comprovam por si só a classe ou a célula que criou o optimizer.

## 7. Versões do notebook e diff semântico

**FACT:** há uma única versão de conteúdo do notebook, não uma versão
executada recuperada. Git local, reflogs, objetos do Git arquivado, três
cópias soltas, três ZIPs e o repositório público convergem para:

```text
Git blob = 6f3aebb258847121289f0a50f0bb8a0c5acb7c5a
SHA256   = 5a3ca66059f73d889fab050abc3b56a4ad021f74016d0449281463796fe31d1c
bytes    = 26724
células  = 15 (13 de código)
execution_count = null em todas as células de código
outputs preservados = 0
```

No serviço, a inclusão é `83ee3e3f8f4ecf557136d2b907f14ef03a281534`.
A fonte pública já contém o mesmo blob nos commits
`3290c39a8b897c58e956ad6d2398c9c77997dea1` e
`496bf0d03e160c9ebd9fffb7b2e5b71eeda903dc`, de 2025-09-28.
Isso autentica identidade de código preservado e amplia sua origem documental;
não comprova sua execução com os pesos atuais.
[Fonte pública e histórico](https://github.com/nfl0/DEM_SuperRes).

| Origem | Número de observações | Identidade / diff semântico |
|---|---|---|
| Git local (inclui refs/reflogs) | 1 blob / inclusão 83ee3e3 | 6f3aebb… / idêntico |
| Git do ZIP antigo | 1 blob | mesmo blob / idêntico |
| Checkout atual + D:/fabdem_saas + Asimov | 3 arquivos | SHA256 5a3ca660… / idênticos |
| Backups AGO26, AGO26_2, SET26 | 3 entradas | mesmo SHA256 / idênticas |
| nfl0/DEM_SuperRes | 2 commits públicos | mesmo blob / idêntico |

O diff semântico entre todas essas cópias é **vazio**, assim como o diff dos
bytes serializados. Nenhuma edição/autosave com 15 épocas, logs Colab, batch,
stats de input/target ou path version_5 foi recuperada nessas versões.
A API pública confirmou somente a branch `master`; a leitura de tags remotas
foi indisponível no endpoint permitido pelo conector. Essa limitação está em
`public_refs.json`; todas as refs e reflogs **locais** foram examinadas.

| Dimensão | Receita escrita, FACT | Execução associada aos pesos |
|---|---|---|
| MDT | GEE CGIAR/SRTM90_V4, export scale=30; HR NM23_McKinley/OpenTopography | Não autenticada; scale de export não prova resolução nativa |
| Sentinel | S2_SR_HARMONIZED, 2023-06-01/2023-10-31, cloud<10, sort/first, B4/B3/B2/B8, export scale=10 | Assets/pixels/profiles originais ausentes |
| Grade/interpolação | SRTM cubic para shape S2; HR cubic se shape diferente; sem verificação explícita de CRS/affine | Tensor e geometria efetivos desconhecidos |
| Dtype/NoData | profile S2 herdado ao escrever input/target; equality srtm==nodata | Dtypes/nodata reais ausentes |
| Sete canais | SRTM,R,G,B,NIR,NDVI,NoData=1 | Associação semântica aos pesos não autenticada |
| Escala/normalização | Sem ×0,0001 no código; sem Normalize/z-score explícito; NDVI sem cast prévio/clip | Não se presume contrato executado pela ausência na receita |
| Augmentation | RandomCrop/Rotate90/HorizontalFlip/VerticalFlip/GaussNoise/ToTensorV2; crop=256 | Seeds/versões/transformações efetivas desconhecidos |
| Target | HR−gaussian_filter(HR,sigma=5) | input/target/HR originais ausentes; unidade não autenticada |
| Arquitetura/loss/optimizer | SMP Unet ResNet34 7→1, L1 sem máscara, Adam lr=1e-4 | Assinatura compatível, código executado não vinculado |
| Treino | batch=4, len=50, Trainer max_epochs=5 | Snapshot registra 15 épocas/195 passos |
| Inferência/composição | imagem inteira, eval/no_grad, G5(canal MDT)+r, gravação no profile input | Output Marrakech/originais ausentes |

## 8. Input/target histórico e sete canais

```text
AUTHENTICATED_TRAINING_ARTIFACT count = 0
X_hist_authenticated = NOT_AVAILABLE
```

**FACT de busca:** nenhum `input.tif`, `target.tif`, `mckinley_hr_dem.tif`,
SRTM/Sentinel original de treino, tfevents, hparams, metrics.csv ou manifest de
treinamento foi encontrado no corpus pertinente. Os paths citados no notebook
são referências, não artefatos locais.

**FACT:** as TIFFs de sete bandas encontradas são `stages_float.tif` do I06,
com bandas de decomposição/composição; não são inputs históricos. X salvos em
NPZ são tensors atuais do I06 ou contrafactuais I07, identificados por seus
manifests. Nenhum foi reclassificado como input de treinamento.

Para input histórico autenticado seriam necessários os fingerprints por canal
pedidos: shape/dtype/min/max/mean/std/zeros/NaN/Inf/NoData/unique values/SHA.
Todos permanecem **não disponíveis para o treinamento original**. Fornecer
os valores do I06 em seu lugar criaria uma linhagem falsa.

**FACT de código:** banda 7 de N é NoData=1, validade na avaliação é mask<0.5.
No atual, o canal 7 é validade MDT=1. Os efeitos e a insuficiência desse
contraste já estão em [I07](V1_1_S01_HISTORICAL_DIVERGENCE.md).

**HYPOTHESIS:** gravar MDT/NDVI/target no profile Sentinel pode ter quantizado
frações ou sinal. **Não se conclui quantização histórica sem profile real.**
Não se escolheram dtype uint16, NDVI unsigned, unidade ou ganho para simular
dados ausentes. O mesmo vale para canal 1 absoluto/trend, DN/reflectância e
NDVI efetivamente entregues ao DataLoader.

## 9. Linhagem B — produto C_hist

```text
sources regionais nativos -> uploads de jobs              [hashes autenticados]
  -> preprocessing / X / checkpoint de jobs regionais    [parcial documental]
  -> P_raw                                               [arrays ausentes]
  -> composição / chunks / feather / repair              [metadata/caches]
  -> outputs de jobs / dois tiles externos                [alguns hashes autenticados]
  -> seleção / mosaico / warp / cut                       [cadeia ausente]
  -> C_hist com hash I06                                  [arquivo autenticado]
  -> QGIS/noflow/avaliações                               [uso posterior documentado]
```

**FACT:** a identidade de C_hist foi confirmada novamente pelo hash I06.
O arquivo não contém descrição de banda, unidade, data de aquisição, job ID,
checkpoint hash, revisão produtora ou recipe tags: apenas AREA_OR_POINT=Area,
escala=1/offset=0, nodata=None, máscara all_valid. Sidecars fornecem estatísticas,
histogramas e referências de visualização; não a montagem upstream autenticada.

O arquivo `fathomdem_sr10m_sc.tif` existe, SHA256
`4527dc670191efa47b78311e5a15f7a78690ef4282007861a8b40c98fe6f9407`,
mas tem outro shape/grid e nodata=-9999. **CANDIDATE_ONLY:** não há registro
vinculando seus bytes a C_hist. Seu mtime é 2026-08-17T19:47:56Z, mas copiar
ou preservar timestamp impede usá-lo como data segura de produção ou prova
de revisão anterior a um threshold/commit.

O script `D:/FathomDEM/0_mosaic_dem_tiles_intersecting_shp.py` escreve um
mosaico de tiles nativos como float32/100. Usa paths D:/fathom e D:/perseu,
não C_hist; não foi executado. **FACT de receita, não receita autenticada de
C_hist.** Não foi utilizado para reconstruir arrays ou escolher uma variante.

## 10. Jobs/artifacts/caches e vínculos

Critérios de vínculo, separados da classificação global:

- **AUTHENTICATED:** hash de payload confere com descritor/DB ou bytes de outra
  cópia, com papel declarado e corroborado. Autentica somente aquele arco.
- **PROBABLE:** múltiplas evidências independentes corroboram um arco, mas
  falta uma identidade forte ou parte da cadeia.
- **POSSIBLE:** candidato compatível, com papel/execução ainda não demonstrados.
- **REJECTED:** incompatível com o vínculo específico alegado, por hash,
  geografia, conteúdo ou papel. Não significa que o arquivo inteiro é inválido.

**FACT:** 54/54 payloads examinados conferem com os checksums de seus
descritores. Há 21 jobs únicos: 18 regionais no checkout, três no projeto
antigo/SQLite. Os 18 manifests regionais registram config e source hash.
As relações completas estão em [job_lineage_table.json](../outputs/diagnostics/S01-I08-historical-lineage/job_lineage_table.json).

| job_id | Timestamp UTC | source_dem | Scale / zero=NoData | Janela S2 / cloud config | Checkpoint hash | Grid H×W / CRS | Chunks / overlap | Output SHA256 prefixo | Vínculo C_hist |
|---|---|---|---|---|---|---|---|---|---|
| job_32af826ae525419795c638f35dfb2417 | 2026-08-27 23:20:09 | s27w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11080×9970 EPSG:4326 | 36 / 45.0 | 20ea0816fd289f95 | POSSIBLE |
| job_3f36d5e0b90d439d87f3cd78f7869833 | — | s27w049.tif | 0.01 / true | 2026-01-01 → 2026-08-25 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_45ef3f5dc371424b815ab666bddcb464 | — | s27w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_472815de2eca48b781e37773ddcc9317 | 2026-08-27 21:31:04 | s28w050.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | 79e3078e759d6da4 | POSSIBLE |
| job_4763c76d62ca4edd839c38e311bf2d62 | 2026-08-27 20:32:40 | s28w049.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | bc343cf5fa12a72b | POSSIBLE |
| job_55b5ce32d00b49228a179e6e39dc57c1 | — | s28w049.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_8a9a1a4c3a254d56991a68e2cafbfb65 | 2026-08-27 18:45:11 | s27w049.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11080×9970 EPSG:4326 | 36 / 45.0 | bcef0d2d6e37571b | POSSIBLE |
| job_aa1360d9de2c432f94e3c4a86df8a7b9 | 2026-08-28 01:18:08 | s28w050.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | 79e3078e759d6da4 | POSSIBLE |
| job_abed3e705898454cbe0d59ce569b4b46 | — | s27w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_ae48aeb173674d3e8cde0f704a013fd7 | — | s27w050.tif | 0.01 / false | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_b1ef7861731f4d958d750369da97435b | — | s27w049.tif | 0.01 / false | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_d18e4efde3ba4d8983bb9385ed29ee0e | 2026-08-28 00:06:44 | s28w049.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | bc343cf5fa12a72b | POSSIBLE |
| job_d7ae6da583c143dd8458bd4a1f761a3a | 2026-08-26 20:36:27 | s27w050.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11080×9970 EPSG:4326 | 36 / 45.0 | 57d4525ab1555f38 | POSSIBLE |
| job_e780397ee6364866a4e79173cbb7fbe9 | 2026-08-28 02:13:50 | s28w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | 19a5cce973361479 | POSSIBLE |
| job_ec20d5e44ba84666b9d7eb9efb693082 | 2026-08-27 22:26:15 | s28w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11082×9882 EPSG:4326 | 36 / 45.0 | 19a5cce973361479 | POSSIBLE |
| job_f5d4bdb2bf39489fa05cc828231cdf59 | 2026-08-26 19:13:05 | s27w049.tif | 0.01 / false | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | 11080×9970 EPSG:4326 | 36 / 45.0 | 364808449b375877 | POSSIBLE |
| job_fd828b1900d74f788f619d30c746816e | — | s28w051.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_ffc791de21b1487dae513dbed3c99a67 | — | s28w050.tif | 0.01 / true | 2026-01-01 → 2026-08-24 / ≤5.0% | não registrado | — | 36 / 45.0 | — | POSSIBLE |
| job_b73b7421e8274c20a4407cd2c3e53653 | 2026-06-11 18:02:15 | S23W053_FABDEM_V1-2_cut.tif | — / — | — → — / ≤—% | 47b10ff2… | 4390×5504 EPSG:4326 | — / 16 | d0315c8487f12ed0 | REJECTED |
| job_ce09696665754189affbdedb13d894cd | 2026-06-11 18:17:57 | S23W054_FABDEM_V1-2.tif | — / — | — → — / ≤—% | não registrado | — | — / — | — | REJECTED |
| job_fe134fbef12c4f62b0cce0b754b5beb1 | 2026-06-10 12:17:27 | S23W053_FABDEM_V1-2.tif | — / — | — → — / ≤—% | não registrado | — | — / — | — | REJECTED |

Tabela: timestamps de execução/generated_at somente quando presentes; `—`
não é preenchido com mtime. S2 é janela/config declarada, não uma nova consulta.
Grid H×W é do output quando preservado; chunks planejados de cache não provam
conclusão. Os hashes completos, transforms, sources/payloads, source scale,
zero_is_nodata, near-zero, repair e feather estão no JSON e na tabela seguinte.

| job_id | Near-zero | Repair pixels | Feather / merge | Arco corroborado |
|---|---|---|---|---|
| job_32af826ae525419795c638f35dfb2417 | N | 0 | F | AUTHENTICATED (payload) |
| job_3f36d5e0b90d439d87f3cd78f7869833 | — | — | — | somente source/cache/DB |
| job_45ef3f5dc371424b815ab666bddcb464 | — | — | — | somente source/cache/DB |
| job_472815de2eca48b781e37773ddcc9317 | N | 0 | F | AUTHENTICATED (payload) |
| job_4763c76d62ca4edd839c38e311bf2d62 | N | 463 | F | AUTHENTICATED (payload) |
| job_55b5ce32d00b49228a179e6e39dc57c1 | — | — | — | somente source/cache/DB |
| job_8a9a1a4c3a254d56991a68e2cafbfb65 | N | 1025 | F | AUTHENTICATED (payload) |
| job_aa1360d9de2c432f94e3c4a86df8a7b9 | N | 0 | F | AUTHENTICATED (payload) |
| job_abed3e705898454cbe0d59ce569b4b46 | — | — | — | somente source/cache/DB |
| job_ae48aeb173674d3e8cde0f704a013fd7 | — | — | — | somente source/cache/DB |
| job_b1ef7861731f4d958d750369da97435b | — | — | — | somente source/cache/DB |
| job_d18e4efde3ba4d8983bb9385ed29ee0e | N | 463 | F | AUTHENTICATED (payload) |
| job_d7ae6da583c143dd8458bd4a1f761a3a | N | 1 | F | AUTHENTICATED (payload) |
| job_e780397ee6364866a4e79173cbb7fbe9 | N | 0 | F | AUTHENTICATED (payload) |
| job_ec20d5e44ba84666b9d7eb9efb693082 | N | 0 | F | AUTHENTICATED (payload) |
| job_f5d4bdb2bf39489fa05cc828231cdf59 | N | 1024 | F | AUTHENTICATED (payload) |
| job_fd828b1900d74f788f619d30c746816e | — | — | — | somente source/cache/DB |
| job_ffc791de21b1487dae513dbed3c99a67 | — | — | — | somente source/cache/DB |
| job_b73b7421e8274c20a4407cd2c3e53653 | — | — | crop_overlap | AUTHENTICATED (payload) |
| job_ce09696665754189affbdedb13d894cd | — | — | — | somente source/cache/DB |
| job_fe134fbef12c4f62b0cce0b754b5beb1 | — | — | — | somente source/cache/DB |

`F` = expanded_overlap_distance_weighted_feather; `N` = near-zero tratado
como ausente no mosaico; repair é número declarado de pixels substituídos
pela referência. `crop_overlap` de junho é merge de tiles, não feather de
mosaico por chunks. Campos ausentes permanecem ausentes, sem defaults inferidos.

### Arcos autenticados e rejeitados

**FACT:** sources nativos regionais em D:/FathomDEM têm os mesmos hashes dos
uploads preservados. Dois tiles externos atuais são idênticos a outputs
arquivados:

| Job | Tile externo atual | SHA256 | Vínculo |
|---|---|---|---|
| job_8a9a1a4c3a254d56991a68e2cafbfb65 | s27w049_sr_10m.tif | bcef0d2d6e37571b08defec2079e5d0671a3cb2e4c806287f16df49feb87eaa9 | AUTHENTICATED bytes; C_hist POSSIBLE |
| job_d7ae6da583c143dd8458bd4a1f761a3a | s27w050_sr_10m.tif | 57d4525ab1555f380aa6f46c56b213540a61949f18e5a3f10662f4af29292d42 | AUTHENTICATED bytes; C_hist POSSIBLE |

O `s27w049_sr_10m.tif` externo **não** corresponde à cópia declarada por
`metadata(4).json`/job `job_f5d4bdb2bf39489fa05cc828231cdf59`, cujo hash é
`364808449b3758777b20141065eadb418ed34f991c1cf74cdc4b50500b612f60`.
Esse arco de identidade é **REJECTED**; o tile corresponde a outro job.
Mesmo os arcos corretos não provam qual versão entrou em C_hist.

**FACT nova:** job `job_b73b7421e8274c20a4407cd2c3e53653`, 2026-06-11,
registra checkpoint SHA correto, CPU, strict load, zero missing/unexpected,
128/16/crop_overlap e source/output/metadata/QA com hashes corroborados por
SQLite e cópias externas. Seu raw_statistics declarado está em
[-0,120067939, +0,122799113], média 0,012997169; é metadata preservada, não
uma nova captura de P_raw. O footprint [-52,54,-52,01]×[-22,44,-22,04] não
intersecta C_hist: vínculo de produção de C_hist **REJECTED**. Sem X/target e
sem geografia correspondente, esse registro não exige um forward adicional.

Nos jobs regionais concluídos, checkpoint hash aparece `not_recorded`; não se
preencheu com o hash do arquivo atual só porque o model_id é igual. Há dez
outputs regionais, mas só dez metadados do primeiro/representativo chunk;
uma lista de cena nesses JSONs não autentica a aquisição de todos os chunks.

| Job / cena representada no metadata | Item ID | Aquisição declarada UTC | Cloud % declarado |
|---|---|---|---|
| job_32af826ae525419795c638f35dfb2417 | S2A_22JDS_20260801_0_L2A | 2026-08-01T13:39:51.949000+00:00 | 0.028072 |
| job_472815de2eca48b781e37773ddcc9317 | S2B_22JEQ_20260801_0_L2A | 2026-08-01T13:30:04.391000+00:00 | 1.410139 |
| job_4763c76d62ca4edd839c38e311bf2d62 | S2B_22JGQ_20260821_0_L2A | 2026-08-21T13:29:52.789000+00:00 | 0.009976 |
| job_8a9a1a4c3a254d56991a68e2cafbfb65 | S2B_22JGR_20260821_0_L2A | 2026-08-21T13:29:38.595000+00:00 | 0.03133 |
| job_aa1360d9de2c432f94e3c4a86df8a7b9 | S2B_22JEQ_20260801_0_L2A | 2026-08-01T13:30:04.391000+00:00 | 1.410139 |
| job_d18e4efde3ba4d8983bb9385ed29ee0e | S2B_22JGQ_20260821_0_L2A | 2026-08-21T13:29:52.789000+00:00 | 0.009976 |
| job_d7ae6da583c143dd8458bd4a1f761a3a | S2B_22JES_20260801_0_L2A | 2026-08-01T13:29:35.081000+00:00 | 0.01533 |
| job_e780397ee6364866a4e79173cbb7fbe9 | S2A_22JDQ_20260801_1_L2A | 2026-08-01T13:40:20.974000+00:00 | 0.001593 |
| job_ec20d5e44ba84666b9d7eb9efb693082 | S2A_22JDQ_20260801_1_L2A | 2026-08-01T13:40:20.974000+00:00 | 0.001593 |
| job_f5d4bdb2bf39489fa05cc828231cdf59 | S2B_22JGS_20260821_0_L2A | 2026-08-21T13:29:24.213000+00:00 | 1.49758 |
| job_b73b7421e8274c20a4407cd2c3e53653 | S2B_22KCA_20260608_0_L2A | 2026-06-08T13:48:32.154000+00:00 | 0.620904 |

## 11. Diferença de grid e busca de montagem

| Arquivo / grade | W×H | CRS | Passo X / Y em unidades CRS | NoData | Bounds |
|---|---|---|---|---|---|
| mosaico_fathom_30m_3857.tif | 10393×7777 | EPSG:3857 | 32.1342873905607 / 32.1342873905607 | None | [-5677309.491509709, -3248972.0945199016, -5343337.842659611, -2999063.741483511] |
| mosaico_fathom_sr_10m_3857.tif | 29803×22301 | EPSG:3857 | 11.2058818776633 / 11.2058818752522 | None | [-5677309.4915, -3248966.1132, -5343340.5939, -2999063.7415] |
| fathomdem_sr10m_sc.tif | 29777×22161 | EPSG:3857 | 11.215506939221 / 11.276383928023 | -9999.0 | [-5677309.491497341, -3248959.68572619, -5343345.341368158, -2999063.741497273] |
| s27w049_sr_10m.tif | 9970×11080 | EPSG:4326 | 0.0001003107829316 / 9.02562200547978e-05 | -9999.0 | [-49.00013888888889, -26.999900029318272, -48.00004038306084, -25.999861111111112] |
| Grade integral atual sobre source conhecido | 33398×24991 | EPSG:3857 | 10 / 10 | -9999 produto | grade global do manifest I06 |

**FACT:** C_hist tem width=29803, height=22301, EPSG:3857 e passo
(11,205881877663316;11,205881875252231). A grade integral atual sobre o source
conhecido tem passo 10 e 33398×24991. O source EPSG:3857 usa ~32,134287, os
tiles regionais são EPSG:4326 com passo angular dependente da latitude.

**INFERENCE:** para que um mosaico de tiles EPSG:4326 desse origem a C_hist
EPSG:3857, seria necessária transformação de CRS/grid em algum ponto.
Isso é uma implicação geométrica condicionada ao vínculo desses tiles, não
prova de que tal transformação foi executada sobre esses arquivos.

**HYPOTHESIS:** escala Mercator, saída sugerida de GDAL, exportação QGIS,
reamostragem/crop/extent adjustment podem gerar resolução diferente de 10
unidades. A proximidade de um fator ~1,12 não escolhe nenhum desses mecanismos.
Não foi inferido gdalwarp, `-tr`, `-ts`, `-tap`, align_pixels ou bounds snapping
dos números do header, nem atribuída a diferença à rede.

Busca de registros:

- **FACT:** `hidro_teste_sr.qgz` lista os três rasters conhecidos, tiles e
  produtos hidrológicos; preserva datasource/layer IDs, não a criação de C_hist.
- **FACT:** 642 registros do QGIS foram examinados; 15 referem-se a Fathom/tiles;
  58 hits totais por nomes/operações warp/merge/clip foram revisados. O registro
  638 usa C_hist em find_noflow_cells em 2026-09-01; não o cria. Os GDAL warp/clip
  identificados são de outras áreas ou da execução antiga em latitude ~22°.
- **FACT:** histórico PowerShell contém 133 linhas pertinentes a setup/modelo/
  scripts do projeto; não foi encontrada montagem identificável dos bytes C_hist.
- **FACT:** console history QGIS não contém hits dos termos científicos.
  Nenhum VRT/comando merge/warp/cut que feche a cadeia de C_hist foi encontrado.

Fontes detalhadas: `qgis_history_audit.json`, `qgis_processing_matches.json`,
`powershell_history_matches.json`, `qgis_console_matches.json`. Históricos de
comando podem conter tentativas sem execução/sucesso; mesmo um log concluído
que só registra filename não assegura identidade dos bytes atuais.

## 12. Eventos ocean_core, extremo positivo e borda sul

| Evento | Observação histórica preservada | Primeiro estágio histórico autenticado em que aparece | Estágios upstream |
|---|---|---|---|
| ocean_core | FACT I06/I07: preservação de zero no C_hist; receita atual não reproduz a população histórica | C_hist final em disco | Base/X/P_raw/composição/chunk/mosaico pertencentes a C_hist não autenticados |
| historical_positive_extreme | FACT I04/I06: R efetivo≈+69,730262 m relativo a B aproximada; T≈+53,145443 m | C_hist final comparado a referências | Não se pode afirmar +69 m em P_raw; correção equivalente pode incluir base, composição ou montagem |
| historical_south_edge_boundary | FACT I03–I06: colapso equivalente≈−1253 m próximo da última linha | C_hist final comparado à base reconstruída | Chunk edge/feather/repair/warp anterior de C_hist não autenticados |

As observações acima reutilizam os resultados preservados, não novas ROIs ou
experimentos. **INFERENCE:** sem intermediários pertencentes à mesma cadeia,
não se localiza onde surge cada fenômeno. O mecanismo de preservação de zero,
o sinal extremo e o colapso de borda continuam sem atribuição causal histórica.

Caches e metadados que mencionam near-zero/repair demonstram mecanismos em
jobs locais; não provam que produziram esses eventos em C_hist. Esta tarefa
exige essa distinção, mesmo quando a explicação parece plausível.

## 13. X histórico e forward pareado — gates condicionais

```text
FASE_8 = NOT_EXECUTED_NO_AUTHENTICATED_X
FASE_9 = NOT_EXECUTED_NO_AUTHENTICATED_X
new_model_forwards = 0
new_STAC_requests = 0
new_training_or_finetuning = 0
new_counterfactual_variants = 0
```

**FACT:** nenhum X/input histórico pôde ser autenticado. Portanto não existem
X_hist_authenticated, mapeamento pixel a pixel, deltas por canal,
P_hist_input ou P_current_input do I08. Não foram construídos substitutos
com cenas atuais ou checkpoints/canais alterados. I06/I07 não foram repetidos.

Não se respondeu à pergunta de reprodução do regime pela entrega de input
histórico, porque o antecedente obrigatório não existe no corpus autenticado.
A ausência desse teste não é um resultado negativo do forward; é um gate
não satisfeito por falta de evidência histórica.

## 14. Evidência ausente e menor intervalo causal remanescente

| Linhagem / lacuna | Evidência necessária, não recuperada |
|---|---|
| A: dados → preprocessing | HR/SRTM/S2 usados de fato, export GEE/manifests e hashes, profiles/units/datums |
| A: persistência → DataLoader → X | input/target originais, versões das bibliotecas, augmentation/seeds e batch preservado |
| A: X → execução → checkpoint | version_5/logs/events/config e código executado/retomadas vinculados ao mesmo hash |
| B: inputs → X → checkpoint/job | stacks/inputs georreferenciados, preprocessing/config/revisão e checkpoint hash de execução |
| B: forward → composição | P_raw/base/máscaras/rejeição/round anteriores ao export |
| B: chunks → mosaico → C_hist | lista e hashes dos tiles usados, pesos/repair, VRT/warp/cut/export/log de montagem |

Para A, só o estado final e a referência de path são autenticados; o intervalo
upstream continua dados efetivos → preprocessing/persistência → DataLoader/X
→ execução que salvou os pesos. Não há prefixo equivalente autenticado com
o pipeline atual. As divergências da receita escrita não fecham essa lacuna.

Para B, existem arcos source→job→output de outros artefatos, mas o vínculo
output→montagem→C_hist está ausente, assim como X/P_raw dos produtores.
O menor intervalo global defensável para a diferença numérica permanece
**inputs/config efetivos → preprocessing/forward/composição/chunks/repair
→ mosaico/warp/cut → C_hist persistido**. Métricas posteriores estão excluídas:
as diferenças já existem nos pixels e headers dos arquivos.

A diferença de grid necessariamente pertence a definição de grade ou
montagem/reprojeção antes de C_hist. Não se pode reduzir esse intervalo a
“inferência”, “canal 7” ou “warp final” sem os intermediários. Nenhum último
estágio da execução produtora de C_hist foi comprovado equivalente ao atual.

## 15. Classificação final e encerramento forense

```text
historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE
HISTORICAL_FORENSICS_GATE = PASS
```

**INFERENCE, classificação final:** o corpus disponível não permite autenticar
as duas cadeias alvo. Arcos curtos/cópias autenticados não são uma
PARTIALLY_AUTHENTICATED da cadeia central quando não identificam dados/X do
treino ou o produtor/montagem de C_hist. A classificação não nega os hashes e
vínculos locais documentados; limita o alcance da conclusão.

**INFERENCE, gate:** PASS porque riscos grosseiros de contrato já foram
investigados por I01–I07; I08 esgotou novas fontes concretas acessíveis, delimitou
as lacunas e não recuperou evidência que obrigue outro teste causal histórico.
Os ZIPs repetem o notebook/pesos; o histórico QGIS é de uso posterior;
o job com hash correto é de outra área; os demais jobs não fecham C_hist.
Logo não há antecedente material para CONDITIONAL. Perguntas ainda abertas,
isoladamente, não justificam prolongar a investigação ou gerar variantes.

PASS encerra a forense deste corpus. Não autentica acurácia do checkpoint,
não resolve o gap retrospectivo e não aprova nenhuma correção por suposição.

## 16. Arquivos criados, reprodução e validação final

Adições rastreáveis desta etapa:

- `docs/V1_1_S01_HISTORICAL_LINEAGE.md` — este relatório.
- `scripts/inspect_historical_lineage.py` — inspeção read-only por estágio;
  JSONs com criação exclusiva, sem forward/preprocessing ou dependências novas.

Novas evidências estão exclusivamente em
`outputs/diagnostics/S01-I08-historical-lineage/`, ignorado pelo Git:

| Artefato novo | Conteúdo |
|---|---|
| baseline_start / preservation_before / preservation_after | Fase 0, hashes preservados, verificação final |
| git_search / archived_git_search / archived_git_paths | Objetos/commits/refs e fontes antigas, incluindo órfãos |
| git_recovered_github.zip / archived_git_objects/ | Cópia exclusiva do backup recuperado; objetos separados da .git atual |
| git_archive_inventory / archived_unlinked_blob_inspection | Entradas ZIP e inspeção do blob MZ/PE não executado |
| local_inventory / additional_discovery / archive_discovery | Arquivos, headers, copies, hashes e pesquisa ampliada |
| checkpoint_full_metadata | Estados, loops, callbacks, strings e hashes lógicos |
| job_records / job_lineage_table | Descritores/payloads/cache/SQLite e classificação de vínculos |
| qgis_processing_matches / qgis_history_audit / qgis_console_matches | Históricos e paths QGIS examinados |
| powershell_history_matches | Somente linhas pertinentes da história local |
| public_repository_evidence / public_notebook_raw / connector_discovery | Fonte pública, conteúdo byte-idêntico e buscas Drive |
| drive_planning_reference | Texto/documento de planejamento sem relação de execução |
| closure.json / evidence_manifest.json | Decisão do gate e identidade dos novos artefatos |

O inventário JSON contém os registros completos; as tabelas neste relatório
são índices legíveis, não uma omissão de paths/hashes. Não foram criados TIFFs,
novos tensors de entrada, previsões, modelos ou produtos corrigidos.

Comandos de inspeção executados após a captura obrigatória de fase 0:

```powershell
& .\.venv\Scripts\python.exe scripts/inspect_historical_lineage.py --stage git
& .\.venv\Scripts\python.exe scripts/inspect_historical_lineage.py --stage checkpoint
& .\.venv\Scripts\python.exe scripts/inspect_historical_lineage.py --stage local
& .\.venv\Scripts\python.exe scripts/inspect_historical_lineage.py --stage jobs
& .\.venv\Scripts\python.exe scripts/inspect_historical_lineage.py --stage verify
```

As buscas complementares de objetos Git arquivados, SQLite/QGZ, histórico
PowerShell, pool nativo, API GitHub e Drive estão conservadas nos seus JSONs.
Não houve checkout de outra branch, escrita em repositórios externos, execução
de código dos backups ou extração sobre os arquivos originais. Scripts de
treinamento encontrados foram lidos, não executados.

**FACT, verificação final:** branch `feature/hydrology-sr-v1.1`; HEAD/main/v1.0.0 iguais
à fase 0; checkpoint inalterado; 738 arquivos I06 e 256 arquivos I07 com
mesmos tamanhos/SHA256; 271 arquivos preexistentes rastreados e os seis
source/SR/baseline/sidecars inalterados. Nenhum diff produtivo ou staged.

Lint pertinente: Ruff check e format do novo script aprovados. Checks
executados de fingerprint (NaN/Inf/zeros, hash estável e mudança de conteúdo)
e de evidência do notebook aprovados; todos os estágios reais de leitura
concluíram sem erro, assim como a verificação de preservação. Markdown e links
deste relatório verificados. Não foi repetida a suíte produtiva nem I06/I07.

Git status final:

```text
?? docs/V1_1_S01_HISTORICAL_LINEAGE.md
?? scripts/inspect_historical_lineage.py
```

Sem commit ou push. A lista detalhada dos novos arquivos, incluindo objetos
Git recuperados, está em `evidence_manifest.json`; não são alterações na
base de objetos `.git` atual.


## Decisão para a próxima etapa

**Devemos continuar investigando o histórico? Não, neste corpus.** Aplicada a
regra de parada; somente a chegada futura de um artefato novo e vinculável
poderia reabrir uma pergunta específica de proveniência.

**Existe teste histórico adicional obrigatório? Não.** Nenhum X histórico
autenticado ou intermediário de C_hist foi recuperado que exija esse teste.
Não há pendência causal necessária para encerrar a forense histórica.

**Podemos iniciar otimização/melhoria objetiva da SR? Sim.** A próxima etapa
deve medir melhorias contra baselines/referências explícitos, com inputs,
configs e outputs versionados e hashes de execução. O regime antigo não deve
ser usado como alvo para ajustar ganho/canais/interpolação por tentativa e erro.
Esta decisão autoriza a mudança de fase; I08 não implementa essa melhoria.
