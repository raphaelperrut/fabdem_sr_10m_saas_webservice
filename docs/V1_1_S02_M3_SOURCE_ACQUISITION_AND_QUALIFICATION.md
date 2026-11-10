# S02-I16A-M3-R1 · Aquisição e qualificação de fontes para supervisão real 30 → 10 m

**`M3_R1_STATUS=BLOCKED_VERTICAL_REFERENCE`**
**`M3_REAL_SUPERVISION=BLOCKED_VERTICAL_REFERENCE`**

O mosaico local de Fathom foi autenticado por SHA-256 e inspecionado em nível de metadados. Seu referencial vertical continua indeterminado. Das cinco entradas inventariadas, três têm interseção geométrica com o mosaico, duas delas na mesma linhagem estadual. Nenhuma fonte ou grupo está elegível para TRAIN, DEV ou CONFIRM.

## Baseline e escopo

A árvore de trabalho estava limpa no início. O HEAD e a referência local `origin/feature/hydrology-sr-v1.1` correspondiam a `36d8e94c12a29a5947722325c8974ea002c9296f`. R1 autenticou o manifesto `PASS_DESIGN_ONLY` de R0, os quatro contratos, a decisão de R0, o resultado científico de R2 e o checkpoint de M2.

| Evidência | SHA-256 |
| --- | --- |
| Design M3-R0 | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| Resultado científico R2 | `c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7` |
| Checkpoint M2 congelado | `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f` |
| Mosaico local de Fathom | `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` |

M2 permanece `ACCEPT_PROXY`, `REJECT_REAL_TRANSFER` e `EXHAUSTED_WITHOUT_ACCEPTABLE_CANDIDATE`. I15 permaneceu fechado. Os MDTs reservados de Amapá e Rio Grande do Sul e os alvos de M3_CONFIRM ficaram cegos. Foram consultados metadados públicos e geometrias, com zero amostras de elevação baixadas e zero leituras de pixels de Fathom ou Sentinel. Nenhum B10, T10, resíduo ou split final foi materializado.

## Inventário de fontes

| ID e publicador | Região e produto | Resolução nativa | CRS horizontal | Datum e unidade vertical | NoData e licença | Sobreposição Fathom | Sentinel | Elegível |
| --- | --- | --- | --- | --- | --- | ---: | --- | --- |
| SIGSC_MDT · Governo SC, SIGSC e UDESC | Santa Catarina, DTM fotogramétrico 2010–2012 | 1 m, excelente | EPSG:31982 | Datum indeterminado. Distribuição GeoLab documenta quantização em 0,01 m | NoData não confirmado. Acesso público, termos de uso em treinamento e redistribuição a confirmar | ~51.169,11 km² de proxy estadual | Quatro bandas e geometria confirmadas no ponto de triagem. Validade conjunta pendente | Não. Datum, NoData, licença e independência frente à entrega Fathom pendentes |
| DUNES_BRA · USP/FAPESP e OpenTopography | Garopaba e Vila Nova, nuvem ALS de 2010 | Nuvem de pontos, sem resolução raster nativa | EPSG:32722 | Elipsoide WGS84, m | Raster e NoData pendentes. Licença não fornecida | ~1,073 km² no footprint publicado | Quatro bandas no catálogo. Validade conjunta pendente | Não. Área menor que um bloco de avaliação, DTM a qualificar, licença e compatibilidade vertical pendentes |
| FLORIPA_MDT_LEAD · IPUF | Florianópolis, DTM usado no método municipal de APP | 1 m, excelente | SIRGAS 2000 / UTM 22S no estudo | Datum e codificação do arquivo não documentados | NoData e licença da entrega não confirmados | ~682,91 km² de proxy municipal | Quatro bandas e geometria no ponto de triagem. Validade conjunta pendente | Não. O estudo identifica o levantamento estadual SDS de 2012, a mesma linhagem do SIGSC |
| GEOSAMPA_LIDAR_2017 · PMSP e OpenTopography | São Paulo, nuvem ALS de 2017 | Nuvem de pontos, sem resolução raster nativa | EPSG:31983 | Elipsoide SIRGAS 2000, m | NoData raster não aplicável à nuvem. Catálogo declara GNU GPLv3 | 0 km² | Fora da área da consulta de Fathom | Não. Fora do mosaico e sem DTM numérico qualificado nesta entrada |
| PE3D_MDT · SRHS-PE | Pernambuco, programa DTM de aerolevantamento LiDAR | Pixel da entrega exata não confirmado em metadado do produtor | Não autenticado para a entrega exata | Datum e unidades não autenticados | NoData e licença de treino a confirmar. Acesso público com cadastro | 0 km² | Fora da área da consulta de Fathom | Não. Fora do mosaico e especificação do raster exato não autenticada |

Evidência de fonte consultada em 10/11/2026:

- **SIGSC.** O catálogo descreve DTM de terreno sem feições artificiais ou vegetação, precisão altimétrica declarada de 1 m e EPSG:31982. A distribuição de 2026 é adaptação do mesmo levantamento. A descrição histórica do WCS usava unidade radiométrica e não qualificava o GeoTIFF numérico nem NoData. [Metadados oficiais do SIGSC, pp. 6–7](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf) · [Distribuição oficial UDESC/GeoLab](https://geolab.faed.udesc.br/index.php/downloads/download-mdt) · [Auditoria histórica do WCS](V1_1_S02_REFERENCE_ACQUISITION.md#6-sigsc-evidência-e-unidade-do-endpoint)
- **DUNES_BRA.** O catálogo documenta ground class 2, aquisição em 18/10/2010, CRS e altura elipsoidal. O estudo original informa especificações de entrega de 0,15 m vertical e 0,5 m horizontal a 1σ. O estudo de 2019 sustenta o risco de mudança temporal nas dunas. [Catálogo OpenTopography](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.032013.32722.1) · [Artigo original no repositório USP](https://repositorio.usp.br/bitstreams/32732dce-9fe4-4e6f-b36b-384e4a60e7d3) · [Estudo temporal dos autores](https://arxiv.org/html/1910.06186v3)
- **Florianópolis.** O método municipal declara MDT de 1 m proveniente do aerolevantamento contratado pela SDS em 2012. A malha municipal é um proxy de área, não uma entrega altimétrica. [Método do IPUF, seção 1.1](https://ipuf.pmf.sc.gov.br/pd2021legacy/upload/MAN_PD2021.405b29140a25549099b1617ac0e66dba.pdf) · [GeoPortal municipal](https://redeplanejamento.pmf.sc.gov.br/pt-BR/gestao-territorial/geoportal)
- **GeoSampa.** A entrada é a coleção LAZ de 2017, com classes de solo, vegetação, edifícios e água. As propriedades catalogadas aplicam-se a essa coleção. [Metadados OpenTopography da PMSP](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.062020.31983.1) · [Distribuição oficial AWS](https://registry.opendata.aws/pmsp-lidar/)
- **PE3D.** A página estadual descreve aquisição com laser iniciada em 2014, lançamento em 2016, escala estadual 1:5.000 e levantamentos municipais selecionados em 1:1.000. A escala cartográfica é distinta do espaçamento nativo de um raster. [Programa oficial SRHS-PE](https://www.srhs.pe.gov.br/programas-acoes/pe3d)

## Auditoria de datum

| Fonte | Referencial vertical | Evidência | Estado | Conversão e autoridade |
| --- | --- | --- | --- | --- |
| Mosaico Fathom local | Indeterminado | GeoTIFF e PAM autenticados, EPSG:3857 horizontal, histórico de linhagem | UNRESOLVED | Indeterminada até documento do custodiante vincular o SHA ao produto e à entrega |
| SIGSC | Indeterminado | PDF oficial e distribuição GeoLab | UNRESOLVED | Exige altura de referência e datum do produto exato, além do frame Fathom |
| DUNES_BRA | Elipsoide WGS84 | OpenTopography | AUTHENTICATED para a fonte | Frame de destino Fathom ainda indeterminado. Operação e grade sem seleção |
| Florianópolis | Indeterminado | Método municipal e linhagem estadual | UNRESOLVED | Exige documento da entrega estadual e do frame de destino |
| GeoSampa LAZ | Elipsoide SIRGAS 2000 | OpenTopography | AUTHENTICATED para a fonte | Frame de destino Fathom indeterminado, além da ausência de interseção |
| PE3D | Indeterminado para a entrega exata | Documentação do programa | UNRESOLVED | Exige especificação altimétrica da entrega e frame de destino |

O GeoTIFF local tem 10.393 × 7.777 células int32, pixels projetados de 32,134287 m em ambos os eixos, EPSG:3857, sem NoData declarado e máscara reportada `all_valid`. Os limites WGS84 são aproximadamente −51,000139 a −48,000021 e −27,999987 a −25,999861. A regra de implantação mascara o raw inválido, aplica `float32(raw)/100.0` uma vez e arredonda a duas casas. Essa convenção de execução não identifica o tipo de altura, datum ou geóide. O fator é exclusivo do mosaico Fathom.

Para resolver o bloqueio, falta um manifesto ou declaração oficial da entrega vinculando o SHA do mosaico ao produto, versão, layer e tiles de origem. O documento precisa especificar altura de referência, datum, unidades, geóide e versão quando aplicáveis, época e histórico de reprojeção, mosaico e eventual conversão vertical. Essa vinculação também é necessária para verificar se a entrega incorporou algum dos levantamentos candidatos. O produto público FABDEM é evidência do próprio produto publicado. A documentação atual não vincula seus metadados aos bytes locais. Nenhum offset empírico foi ajustado e nenhuma transformação ou grade vertical foi escolhida. [Auditoria histórica do projeto](V1_1_S02_REFERENCE_ACQUISITION.md#5-datum-vertical-do-baseline) · [Identificadores oficiais Fathom](https://api-docs.fathom.global/data/overview_layers.html) · [FABDEM V1-2 da Universidade de Bristol](https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/)

## Cobertura e reserva geográfica

| Fonte ou linhagem | Área nominal km² | Interseção / maior componente km² | Regimes indicativos | TRAIN / DEV / CONFIRM | Restrição de independência |
| --- | ---: | ---: | --- | --- | --- |
| SIGSC · estadual 2010–2012 | 95.801,13 | 51.169,11 / 51.169,11 | Planícies, encostas, vales, litoral | Bloqueados | Malha administrativa é proxy. Exigir tiles válidos e prova de linhagem Fathom |
| DUNES_BRA · USP 2010 | 10,83 | 1,073 / 1,073 | Dunas litorâneas | Bloqueados | Componente pequeno, sobreposto à região estadual, mudança costeira documentada |
| Florianópolis · estadual 2010–2012 | 682,91 | 682,91 / 682,91 | Planícies costeiras, urbano e morros | Bloqueados | Mesma linhagem do SIGSC e envelope contido no inventário estadual |
| GeoSampa · PMSP 2017 | 1.629 publicados, envelope 3.474,59 | 0 / 0 | Urbano, morros e vales | Bloqueados | Fora do footprint Fathom autenticado |
| PE3D · Pernambuco | 98.087,45 de proxy estadual | 0 / 0 | Litoral, vales e planalto | Bloqueados | Fora do footprint Fathom autenticado |

As áreas são interseções de geometrias de metadados, medidas em projeção equivalente EPSG:6933. Nenhum km² foi qualificado como cobertura numérica válida. A série SIGSC e a entrada de Florianópolis contam como uma linhagem. O piso de três grupos de R1 não reduz as cotas congeladas de R0, que requerem 2 TRAIN, 6 DEV e 2 CONFIRM, com pelo menos oito blocos em DEV e em CONFIRM. Não há reserva provisória. Uma futura proposta precisa checar footprints de referência, janelas fonte Fathom, exclusões históricas e PEC e o buffer R0 de 2,24 km. Para SC, EPSG:31982 é a opção métrica preliminar para a grade norte-acima de 10 m ancorada na origem do CRS.

## Sentinel e capacidade de armazenamento

O POST paginado ao Earth Search usou a extensão do mosaico, coleção `sentinel-2-l2a`, agosto de 2026 e nuvens ≤30%. Foram preservados parâmetros, duas páginas de resultados e 37 IDs, metadados e chaves/URLs das bandas disponíveis. A triagem por fonte usa a primeira cena compatível na ordem de nuvens, data e ID, sem fallback por cobertura. Para o SIGSC, houve 23 itens com quatro bandas intersectando a geometria. O ponto de triagem encontrou `S2B_22JFR_20260801_0_L2A`. Florianópolis e DUNES encontraram `S2B_22JGQ_20260821_0_L2A` nos respectivos pontos. A geometria das cenas cobriu a parte intersectante dos suportes de triagem. Os 95% de validade conjunta exigidos por R0 seguem sem medição. A receita conserva B04/B03/B02/B08, fator 0,0001 aplicado uma vez e NDVI com epsilon 10⁻⁶ sem clipping. [Documentação do Earth Search v1](https://element84.com/geospatial/introducing-earth-search-v1-new-datasets-now-available/)

O volume D: tinha aproximadamente **376,5 GB livres**. Para o envelope SIGSC, a estimativa de armazenamento Float32 é 383,2 GB para toda a malha estadual, ou 204,7 GB para a interseção geométrica. Somam-se cerca de 2,05 GB para T10, 52,8 GB para um corpus pareado denso sob a hipótese de ~31.231 suportes por área e 60,3 GB se forem retidas as 50 épocas de quatro candidatos com pesos e dois momentos do Adam. Esses números excluem imagens, máscaras adicionais, espaço temporário e metadados. O tamanho de download comprimido e os tiles elegíveis não foram autenticados. O JSON registra as mesmas estimativas por entrada.

## Sondagem sintética de memória A1

A arquitetura de R0 foi instanciada em precisão float32 com 264 canais, 20 blocos e 25.120.393 parâmetros. Ambiente do projeto em Windows, Python 3.12.4, PyTorch 2.13.0+cpu, Intel Core i5-12500, 12 processadores lógicos e 33,91 GB de RAM detectada. O driver 596.51 detectou uma NVIDIA T1000 de 8 GiB. O PyTorch local não dispõe de CUDA nem cuDNN.

| Arquitetura | Dispositivo | Precisão e entrada | Batch | Forward | Backward | Adam | Pico | Estado |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- |
| A1 congelada | CPU | FP32, 1 × 7 × 160 × 160 | 1 | PASS, saída 1 × 1 × 160 × 160 | PASS, gradientes finitos | PASS, 252 tensores de estado | ~1,61 GB de working set do processo | Funcional em CPU |
| A1 congelada | CUDA | FP32, N × 7 × 160 × 160 | 1/2/4/8 | — | — | — | — | Backend CUDA indisponível |

O lote funcional em CPU levou ~13,08 s, com dois forwards sintéticos e um passo sintético do Adam. `A1_MEMORY_STATUS=GPU_NOT_AVAILABLE` e `A1_MAX_TESTED_BATCH_PASS=1`. A meta-região de 224 px fornece dois tensores de 160 px. O pico do lote pareado com L0 e L1 e a viabilidade em GPU seguem pendentes para o perfil de treino. Nenhuma arquitetura, precisão ou geometria foi ajustada em função da sondagem.

## Riscos e bloqueios

| Risco | Resultado da qualificação |
| --- | --- |
| Datum e incerteza | Referencial Fathom indeterminado. Nenhuma conversão determinística pode ser autenticada nesta etapa |
| Registro horizontal | Áreas medidas por metadados, com CRS candidato. Nenhum registro subpixel medido |
| Defasagem temporal | SIGSC e DUNES antecedem as imagens em mais de uma década. Risco urbano, fluvial, costeiro e de vegetação, com mobilidade de dunas documentada |
| Contaminação DSM | Nuvens incluem retornos de superfície. Exigir derivação ground documentada antes de T10 |
| Emendas da referência | `UNKNOWN`. Sem amostras altimétricas ou teste de costuras |
| Água | Tratamento de água, vazios, breaklines e eventual hidroflattening ainda não qualificados para o raster final |
| Licença | Acesso público não autentica uso em treinamento ou redistribuição. GeoSampa tem licença declarada, mas está fora do mosaico |
| Cobertura | Zero grupos elegíveis. O maior envelope por si só não garante pixels válidos, independência ou suficiência de splits |
| Armazenamento | Envelope completo SIGSC em Float32 excede o espaço livre. Subconjunto, compressão e espaço temporário ainda precisam de estimativa autenticada |

## Decisão e verificação

O [script](../scripts/qualify_sr_m3_sources.py) selou inventário, fontes qualificadas, datum, cobertura, memória, GeoJSON de footprints, manifesto e decisão em `outputs/diagnostics/S02-I16A-M3-R1-source-acquisition-and-qualification/run01/`. O [conjunto de testes](../tests/unit/test_sr_m3_source_qualification.py) cobre os bloqueios, a separação geográfica, A1, adulteração e verificação em modo somente leitura.

`M3_SOURCE_QUALIFICATION_RESULT_SHA256=e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65`

Executar `.venv/Scripts/python.exe scripts/qualify_sr_m3_sources.py --verify`. O recibo retornou `PASS`, com 8 arquivos do resultado e 12 entradas locais autenticadas. Hash, tamanho e mtime dos recibos conferidos. Zero downloads, buscas web, sondagens de memória, recomputações científicas, forwards reais, leituras PEC e acessos a alvos I15 durante a verificação.

Ruff, formato dos arquivos Python novos e `git diff --check` passaram. Passaram também 27 testes novos, 12 testes pertinentes de R0 e 14 testes históricos de isolamento. Dois testes de R0 que exigem o HEAD anterior foram excluídos desse recorte. Um teste histórico adicional de pré-voo falhou porque `assert_unused` captura o caminho real de I15 nos argumentos padrão e encontra o marcador consumido, embora o teste substitua as variáveis de saída por caminhos temporários. O bloqueio ocorreu antes de qualquer acesso aos alvos ou execução de forwards.

Próxima etapa `S02_I16A_M3_SOURCE_EXPANSION_OR_DATUM_RESOLUTION`. Obter a identificação vertical e a linhagem da entrega exata de Fathom e ampliar a busca de aquisições independentes com cobertura útil. R1 encerrou após a qualificação, com zero aquisição em massa, passos de treino científico ou alterações em produção.
