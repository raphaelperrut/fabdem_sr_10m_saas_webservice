# S02-I16A-M3-R5 — Requalificação de alvos com FABDEM V1-2

`M3_R5_STATUS=BLOCKED_MULTIPLE_CONSTRAINTS`. Foram examinadas **7 fontes
em 6 grupos candidatos**, incluindo as cinco entradas seladas em R1.
**Zero** fontes ou grupos se qualificaram para supervisão real. TRAIN,
DEV e CONFIRM estão inviáveis com este inventário. Os bloqueios combinam
referência vertical, identidade e licença das entregas, semântica de
terreno e cobertura.

## Baseline autenticada

A árvore iniciou limpa na branch `feature/hydrology-sr-v1.1`. HEAD,
referência local de origin e consulta direta ao GitHub coincidiram em
`2d37a2a57301f23b16c8ddf82d29e249cf01c494`.

| Evidência | SHA-256 |
| --- | --- |
| M3-R0, `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| Inventário selado M3-R1 | `e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65` |
| M3-R3, `PASS_AUTHENTICATED_RESEARCH_BASE` | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| R4, contrato de migração | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| R4, contrato da grade B10 | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| R4, contrato de proveniência | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |

A base é `FABDEM_V1_2_AUTHENTICATED_12_TILE_SET`, grau
`B4_RESEARCH_BASE_FULLY_QUALIFIED`, com elevações em metros EGM2008,
escala 1 e precisão de origem. Os contratos R4 foram lidos e autenticados.
O Fathom tem papel `HISTORICAL_PRODUCTION_BASELINE`, proveniência
`P1_PRODUCT_COMPATIBLE` e datum `UNRESOLVED`. Sua decodificação
mask → /100 → round2 é exclusiva da entrada operacional histórica.
`DEPLOYMENT_INPUT_MATCH=false`. A autorização do FABDEM cobre a trilha
de pesquisa. A implantação comercial depende de licença e avaliação próprias.

## Inventário de fontes

| Fonte | Publicador | Região | Produto | Resolução nativa | CRS horizontal | Datum vertical | EGM2008 | Unidades H/V | NoData | Licença de pesquisa | Proveniência | Elegível | Bloqueios principais |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SIGSC_MDT` | SEPLAN/SIGSC e UDESC GeoLab | Santa Catarina | DTM | 1 m, excelente | EPSG:31982 | Indeterminado para a entrega | Pendente | m/m | Pendente | Termos de treino não autenticados | Levantamento estadual 2010–2012. Folha e bytes não autenticados. | Não | Datum, NoData, licença e entrega. [Metadados SIGSC](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf) · [Distribuição GeoLab](https://geolab.faed.udesc.br/index.php/downloads/download-mdt) |
| `DUNES_BRA` | USP/FAPESP e OpenTopography | Garopaba e Vila Nova, SC | Nuvem LiDAR classificada | DTM raster não autenticado | EPSG:32722 | WGS 84 elipsoidal | Operação identificada, pendente de grade local autenticada | m/m | DTM pendente | Catálogo sem licença | OT.032013.32722.1, DOI 10.5069/G9DN430Z, limite publicado. | Não | DTM, licença, datum e suporte medido insuficiente. [Catálogo](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.032013.32722.1) |
| `FLORIPA_MDT_LEAD` | IPUF | Florianópolis, SC | DTM usado em estudo APP | 1 m no estudo, excelente | EPSG:31982 no estudo | Indeterminado | Pendente | m/indeterminada | Produto do estudo editou células sem dados. Máscara de entrega pendente. | Pendente | Derivação do levantamento SDS. Nenhuma entrega independente autenticada. | Não | Mesmo grupo de SIGSC, datum, licença e entrega. [Método IPUF](https://ipuf.pmf.sc.gov.br/pd2021legacy/upload/MAN_PD2021.405b29140a25549099b1617ac0e66dba.pdf) · [GeoPortal](https://redeplanejamento.pmf.sc.gov.br/pt-BR/gestao-territorial/geoportal) |
| `GEOSAMPA_LIDAR_2017` | PMSP/SMDU e OpenTopography | São Paulo, SP | Nuvem LiDAR classificada | DTM raster da entrada R1 não autenticado | EPSG:31983 | SIRGAS 2000 elipsoidal | Pendente | m/m | DTM pendente | GPLv3 declarada para a nuvem | OT.062020.31983.1, DOI 10.5069/G9NV9GD1, extensão publicada. | Não | Zero sobreposição com os 12 tiles. [Catálogo](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.062020.31983.1) |
| `PE3D_MDT` | SRH Pernambuco | Pernambuco | DTM | Indeterminada. Escala cartográfica insuficiente para estabelecer tamanho de pixel. | Pendente | Indeterminado | Pendente | Indeterminadas | Pendente | Pendente | Release PE3D 2016 no inventário R1. O endpoint de programa retornou 502 na revisão. | Não | Zero sobreposição com os 12 tiles. [Programa PE3D](https://www.srhs.pe.gov.br/programas-acoes/pe3d) |
| `BLUMENAU_MDT_2022_2023` | Prefeitura de Blumenau | Blumenau, SC | DTM de levantamento a laser | Indeterminada. Portal descreve escalas 1:1.000 e 1:5.000. | Pendente para o DTM | Indeterminado | Pendente | Indeterminadas | Pendente | Acesso gratuito anunciado, termos de treino pendentes | Levantamento municipal 2022/2023 e catálogo urbano/rural. Folha e máscara pendentes. | Não | Especificação raster, datum, licença e extensão numérica de entrega. [Catálogo municipal](https://geo.blumenau.sc.gov.br/) · [Levantamento](https://admin.blumenau.sc.gov.br/secao/noticias/108647) |
| `GAROPABA_SFM_2019` | USP e OpenTopography | Dunas do Siriú, SC | DSM SfM-MVS | DTM raster não autenticado | Pendente para um alvo DTM | Indeterminado | Pendente | Indeterminadas | Pendente | Pendente para um alvo DTM | OTDS.072019.32722.1. Campanha na área de dunas já estudada em 2010. | Não | Sem equivalência autenticada a terreno bare-earth. Área compartilhada com DUNES_BRA. [Catálogo](https://portal.opentopography.org/dataspace/dataset?opentopoID=OTDS.072019.32722.1) |

Para cada fonte, a evidência de catálogo identifica o produto ou a
pista. A qualificação exige também uma entrega numérica autenticada
com ID, versão, URL, tamanho, SHA-256, grade, datum, unidade e máscara.
Os bloqueios anteriores a essa leitura dispensaram baixar alvos em R5.
As frações de validade, NoData e lacunas internas dos alvos ficaram
sem medição. O risco de borda e o condicionamento hidrológico também
ficaram pendentes para as entregas efetivas.

## Auditoria de datum

| Fonte | CRS vertical de origem | Relação com EGM2008 | Conversão | Autoridade | Modelo/grade | Versão | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SIGSC e Florianópolis | Indeterminado | Indeterminada | A determinar | Pendente | Pendente | — | `UNRESOLVED` |
| DUNES_BRA | WGS 84 3D, EPSG:4979 após inversão UTM 22S | Altura elipsoidal → gravimétrica | Necessária, m → m | EPSG:3858 e NGA, via PROJ-data | EGM2008 de 2,5′, `us_nga_egm08_25.tif` | PROJ CDN de 2020-01-24 | `UNRESOLVED`. Ausência local, SHA não obtido. [PROJ-data](https://cdn.proj.org/us_nga_README.txt) |
| GeoSampa | SIRGAS 2000 elipsoidal | Altura elipsoidal → gravimétrica | Necessária | Pipeline específico do produto não autenticado | Pendente | — | `UNRESOLVED` |
| PE3D, Blumenau e Garopaba SfM | Indeterminado | Indeterminada | A determinar | Pendente | Pendente | — | `UNRESOLVED` |

O teste de disponibilidade em pyproj 3.7.2 e PROJ 9.5.1 foi executado
offline, com operações aproximadas desabilitadas. Retornou zero
operações disponíveis de WGS 84 3D a EGM2008. A grade de 76,9 MB
permaneceu pendente porque DUNES_BRA também falha nos gates de DTM,
licença e suporte. Nenhum ajuste empírico ou transformação de
elevação foi aplicado.

## Auditoria FABDEM e Sentinel

As sondagens usam pixels de 10,0 m em CRS projetado, com origem
ancorada em múltiplos de 10 m e centros internos ao domínio de
sondagem. SIGSC e Florianópolis usam os recortes administrativos
pré-selecionados pelo R1 em EPSG:31982. DUNES_BRA usa os dois
componentes do limite publicado da coleção em EPSG:32722.
Esses domínios são técnicos. A extensão de um alvo DTM utilizável
depende de uma entrega numérica qualificada.

O teste de suporte usa as máscaras nativas dos TIFFs autenticados e
exige todos os vizinhos de peso bilinear positivo, sem renormalização.
O canal 7 continua exclusivo da validade do B10. A fração Sentinel
usa o mesmo domínio de sondagem, com validade por banda após
alinhamento bilinear e AND das quatro máscaras. Os COGs foram lidos
em janelas limitadas. CRS, afim, dimensões e NoData dos COGs
foram conferidos entre as quatro bandas e contra o catálogo selado
onde esses campos estavam disponíveis. As frações usam o total de
centros de cada domínio, inclusive centros fora do COG selecionado.

| Grupo ou domínio | Tiles FABDEM usados | Potencial T10 | Suporte estrito B10 | Maior componente B10 | Risco de costura | ≥95% | Status |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| SC estadual, sondagem SIGSC | S028W050 | 25.600 | 25.600/25.600, 100% | 2,56 km² | Desconhecido | Sim, na sondagem | Proxy administrativo |
| SC estadual, sondagem Florianópolis | S028W049 | 25.600 | 25.600/25.600, 100% | 2,56 km² | Desconhecido | Sim, na sondagem | Mesmo grupo estadual |
| USP Dunes 2010, limite da coleção | S028W049 | 108.368 | 10.480/108.368, 9,67% | 1,048 km² | Desconhecido | Não | Cobertura estrita insuficiente |
| GeoSampa e PE3D | Nenhum | — | Sobreposição geográfica zero | — | — | Não | Fora do conjunto congelado |
| Blumenau e Garopaba SfM | — | — | Sem medição | — | Desconhecido | Indeterminado | Sem domínio de entrega autenticado |

| Grupo ou domínio | Item Sentinel-2 L2A | Aquisição UTC | B02 | B03 | B04 | B08 | AND | ≥95% | Risco temporal |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| SC estadual, sondagem SIGSC | `S2B_22JFR_20260801_0_L2A` | 2026-08-01 | 100% | 100% | 100% | 100% | 100% | Sim, na sondagem | Médio, terreno de 2010–2012 |
| SC estadual, sondagem Florianópolis | `S2B_22JGQ_20260821_0_L2A` | 2026-08-21 | 100% | 100% | 100% | 100% | 100% | Sim, na sondagem | Médio, levantamento SDS |
| USP Dunes 2010, limite da coleção | `S2B_22JGQ_20260821_0_L2A` | 2026-08-21 | 31,74% | 31,74% | 31,74% | 31,74% | 34.395/108.368, 31,74% | Não | Alto, migração documentada das dunas |
| GeoSampa, PE3D, Blumenau e Garopaba SfM | — | — | — | — | — | — | — | Indeterminado | Sem confronto com cena |

A política reutilizou o catálogo selado de agosto de 2026, o limite
de nuvens de 30% e a ordenação por nuvens, data e ID. Foi escolhido
o primeiro item que intersecta cada domínio, antes da leitura dos
pixels. A política mantém os sete canais R4, escala de refletância
×0,0001 em uma passagem e NDVI sem clipping, sem nova regra SCL.
A medida de suporte avalia validade numérica e espacial. O limiar
de 95% aplica-se ao domínio futuro do alvo. O maior componente
conjunto de B10 e Sentinel em DUNES_BRA foi 1,048 km². A área
completa da coleção é menor que um bloco DEV/CONFIRM de 40,96 km².
[Distribuição dos COGs Sentinel-2](https://registry.opendata.aws/sentinel-2-l2a-cogs/)

## Grupos e capacidade dos papéis

| Grupo | Fontes | Região e aquisição | Área útil qualificada | Fração do alvo | FABDEM | Sentinel conjunto | Regimes reportados | Independência | TRAIN | DEV | CONFIRM | Status |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SC_STATE_AEROPHOTOGRAMMETRY_2010_2012` | SIGSC, Florianópolis | SC, levantamento SDS/SEPLAN | 0 km² | Sem medição | 100% nos proxies | 100% nos proxies | Planície, encosta, vale, costa, urbano | Uma aquisição | Não | Não | Não | Datum, licença e entrega pendentes |
| `USP_DUNES_ALS_2010` | DUNES_BRA | Garopaba/Vila Nova, LiDAR 2010 | 0 km² | Sem medição | 9,67% | 31,74% | Dunas costeiras | Limite publicado. Sobreposição com a pista SfM. | Não | Não | Não | DTM, datum, licença e suporte |
| `PMSP_LIDAR_2017` | GeoSampa | São Paulo, LiDAR 2017 | 0 km² | Sem medição | Fora do domínio | Sem medição | Urbano, colinas, vales | Sem domínio elegível | Não | Não | Não | Sem FABDEM |
| `PERNAMBUCO_PE3D_2014_2016` | PE3D | Pernambuco, LiDAR/ortofotos | 0 km² | Sem medição | Fora do domínio | Sem medição | Costa, vale, planalto | Sem domínio elegível | Não | Não | Não | Sem FABDEM |
| `BLUMENAU_MUNICIPAL_LIDAR_2022_2023` | Blumenau | SC, levantamento municipal | 0 km² | Sem medição | Sem medição | Sem medição | Pendente | Aquisição distinta em catálogo, separação territorial pendente | Não | Não | Não | Entrega, datum e licença pendentes |
| `USP_GAROPABA_SFM_2019_OVERLAPS_2010` | Garopaba SfM | Siriú, 2019 | 0 km² | Sem medição | Sem medição | Sem medição | Dunas costeiras | Área compartilhada com a aquisição 2010 | Não | Não | Não | DSM e sobreposição |

Listas de candidatos TRAIN, DEV e CONFIRM vazias. A capacidade usa
separação entre polígonos de verdade por aquisição, com distância
mínima de 2.240 m em CRS métrico, aplicação das exclusões reservadas e
históricas e dos halos antes de congelar áreas. IDs FABDEM e Sentinel
compartilhados ficam registrados. A separação da verdade independente
governa o split. O piso de três grupos não substitui os requisitos R0
herdados de 2 TRAIN, 6 DEV e 2 CONFIRM, com pelo menos oito blocos
de 640 × 640 em cada um de DEV e CONFIRM. Para um futuro DTM com
resolução mais fina, o contrato prevê agregação física determinística
por área/média antes de qualquer materialização.

## Resultado e verificação

`NEXT_STAGE=S02_I16A_M3_TARGET_SOURCE_BLOCKER_RESOLUTION`. As fontes
mais próximas de um alvo utilizável são os DTMs de SIGSC e Blumenau,
condicionados à confirmação da entrega, datum, máscara, licença
e cobertura real. Esse encaminhamento preserva os limiares de 95%.

O pacote contém seis auditorias, a decisão e o manifesto em
`outputs/diagnostics/S02-I16A-M3-R5-target-source-requalification/run01/`.
O SHA-256 determinístico do manifesto é
`ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21`.

```powershell
.venv/Scripts/python.exe scripts/requalify_sr_m3_target_sources.py --verify
```

O recibo retornou `VERIFY_STATUS=PASS` e `READ_ONLY=true`. Foram
verificados oito artefatos selados e 30 entradas autenticadas, com
preservação de hash, tamanho e mtime durante a execução. O verificador
registrou zero requisições web, downloads e reprocessamentos raster.
Os testes legados de verificação R3 e R4 retornaram `WRONG_HEAD` no
checkout R5, conforme os respectivos guards históricos.

R5 registrou zero leituras de elevação PEC, de alvos I15 e de dados
científicos M3_CONFIRM. Não houve avaliação de desempenho, seleção
de arquitetura ou treino. A1 conserva o resultado histórico de CPU
batch 1 FP32 e GPU segue pendente. A etapa encerra na qualificação,
com corpus, normalização, TARGET_SCALE e residual final reservados
às etapas seguintes.
