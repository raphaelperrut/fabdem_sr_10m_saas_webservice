# S02-I16A-M3-R6 — Resolução de bloqueios das fontes de alvo

| Resultado | Estado |
| --- | --- |
| Grupos elegíveis em R5 / R6 | 0 / 0 |
| Bloqueios resolvidos / restantes | 2 / 15 linhas da matriz, com as exclusões e resoluções parciais incluídas nas 15 |
| Novos arquivos de alvo autenticados | 1 TIFF municipal de Blumenau |
| Novos alvos com compatibilidade EGM2008 V3 | 0 |
| TRAIN / DEV / CONFIRM | Inviável / inviável / inviável |
| Status | `BLOCKED_MULTIPLE_CONSTRAINTS` |

A árvore iniciou limpa na branch `feature/hydrology-sr-v1.1`. O HEAD,
a referência local de origin e a consulta ao GitHub coincidiram em
`abaa89b723c01ad2019a5afeb30e03d556c76cfb`. O manifesto de R5 autenticado
registra 7 fontes, 6 grupos e nenhum elegível.

| Baseline selada | SHA-256 |
| --- | --- |
| M3-R0, `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| M3-R3, `PASS_AUTHENTICATED_RESEARCH_BASE` | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| R4, migração | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| R4, grade B10 | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| R4, proveniência | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |
| M3-R5, `BLOCKED_MULTIPLE_CONSTRAINTS` | `ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21` |

A base de pesquisa é FABDEM V1-2 B4, com 12 tiles, metros EGM2008,
escala 1, sem arredondamento histórico e `DEPLOYMENT_INPUT_MATCH=false`.
Os limiares de suporte estrito B10 e validade conjunta das quatro
bandas Sentinel-2 L2A permanecem em 95%.

## SIGSC e Florianópolis

| Campo | Estado R5 | Evidência R6 | Estado R6 | Autoridade | Suficiente? |
| --- | --- | --- | --- | --- | --- |
| Produto | MDT estadual | Publicação de 20/05/2016 e distribuição GeoLab de 2026 derivada do mesmo levantamento | Família identificada | A1 | Sim, para o produto |
| Levantamento | 2010–2012 | Concorrência 0010/2009, processo REP 09/00619694, contrato 005/2010 SDS–Engemap/Hipparkhos. O MPSC cita relatório Engemap de 2013, 210 p. | Linhagem contratual confirmada | A2/A3 | Sim, para a família |
| Resolução e precisão | 1 m | Metadado declara pixel de 1 m e precisão altimétrica de 1 m, sem identificar a estatística | Confirmadas como declarações do produtor | A1 | Sim, para o produto |
| Semântica | Terreno | MDT bare-earth, sem feições artificiais ou vegetação | Confirmada no metadado | A1 | Sim, para o produto |
| CRS horizontal | EPSG:31982 | SIRGAS 2000 / UTM 22S no metadado e WCS | Confirmado | A1 | Sim, horizontal |
| Datum vertical | Indeterminado | O parecer MPSC identifica Imbituba no cartograma que representa o MDT SDS de 2013 | V1 na família. V0 para a entrega exata. | A3 | Parcial |
| Tipo de altura | Indeterminado | O parecer não documenta o tipo de altura do TIFF | Pendente | A3 | Não |
| Realização vertical | Indeterminada | O contrato e a data antecedem REALT-2018. O ajuste e os apoios usados na entrega não constam nas evidências públicas examinadas. | Pendente | A1/A2/A3 | Não |
| Unidades | Metros de elevação declarados para a família | GeoLab declara quantização de 0,01 m. O WCS publica `GRAY_INDEX` com `W.m-2.Sr-1`. | Encoding dos TIFFs pendente | A1 | Não |
| NoData | Indeterminado | DescribeCoverage não documenta o NoData dos TIFFs entregues | Pendente | A1 | Não |
| IDs | Indeterminados | Recortes declarados na articulação sistemática 1:50.000. Derivados 93 IDs cartográficos reais do MID IBGE com interseção positiva. | Lista nominal selada. IDs efetivamente entregues pelo SIGSC indisponíveis na interface pública. | A1/IBGE | Parcial |
| Cobertura raster | Proxies administrativos | Login Gov.br no seletor estadual e autenticação exigida no mapa UDESC | 0 TIFFs SIGSC autenticados. União, área válida e componentes sem medição. | A1 | Não |
| Licença | Pendente | Metadado declara acesso livre e finalidade científica. As políticas gerais de dados abertos consultadas não vinculam termos à entrega SIGSC/GeoLab. | `L1_FREE_ACCESS_ONLY`. Reuso em treinamento e redistribuição de pesos pendentes. | A1 | Não |
| FABDEM estrito | 100% nos dois recortes de R5 | A cobertura de TIFFs continua indisponível | Sem medição no domínio real | R5 autenticado | Não |
| Sentinel conjunto | 100% nos dois recortes de R5 | A cobertura de TIFFs continua indisponível | Sem medição no domínio real | R5 autenticado | Não |

Os 93 IDs correspondem aos registros 1:50.000 disponíveis nas três
camadas do MID 2021, filtrados por Santa Catarina e pela união dos
suportes nativos dos 12 tiles FABDEM. A lista tem finalidade de busca e
conferência de manifesto. A cobertura altimétrica e a disponibilidade
de cada TIFF dependem do índice de entrega. O WCS foi consultado
somente via DescribeCoverage. O cadastro do SIGSC original e o mapa
GeoLab exibiram as respectivas exigências de autenticação.
[Metadado SIGSC, pp. 6–7](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf) · [Nota de consolidação](https://sigsc.sc.gov.br/3_Nota_Explicativa_Metodologia%20de%20Consolidacao_do_Aerolavantamento-SC_v1.pdf) · [Contrato no TCE-SC](https://consulta.tce.sc.gov.br/RelatoriosDecisao/Voto/3356198.HTM) · [Parecer MPSC, pp. 16, 31 e 61](https://www.mpsc.mp.br/documents/d/guest/i-parecer-2021-001-cme-etsa) · [SIGSC Downloads](https://sigsc.sc.gov.br/download/) · [GeoLab](https://geolab.faed.udesc.br/index.php/downloads/download-mdt) · [IBGE MID](https://www.ibge.gov.br/geociencias/cartas-e-mapas/folhas-topograficas/31409-mapa-indice-digital.html) · [Política de dados abertos de SC](https://www.dados.sc.gov.br/sr/dataset/politica-de-transparencia-e-dados-abertos)

O método municipal de APP identifica o levantamento SDS como entrada.
Florianópolis continua em `SIGSC_STATEWIDE`. A evidência revisada do
GeoPortal municipal não vinculou o recorte de R5 a uma aquisição
independente de elevação. [Método IPUF](https://ipuf.pmf.sc.gov.br/pd2021legacy/upload/MAN_PD2021.405b29140a25549099b1617ac0e66dba.pdf) · [GeoPortal](https://redeplanejamento.pmf.sc.gov.br/pt-BR/gestao-territorial/geoportal)

## Referência vertical

| Fonte | Referência nativa | Realização | Tipo de altura | Ponte candidata | Componentes autorizados | Ajuste empírico | Reproduzível | Incerteza | Grau | Elegível |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SIGSC e Florianópolis | Imbituba na evidência de família | Não vinculada à entrega | Não documentado | Hipótese via altura elipsoidal, condicionada à realização | IBGE hgeoHNOR2020 e NGA EGM2008 | Não | Não | Não fechada | V1 na família, V0 na entrega. V2 somente na hipótese condicionada. | Não |
| Blumenau | Sem datum vertical no TIFF | Indeterminada | Indeterminado | Pendente | Nenhum componente de origem autenticado | Não | Não | Indeterminada | V0 | Não |
| MAPES ES, PE3D, GeoSampa | Datum da entrega exata não autenticado no R6 | — | — | — | Triagem encerrou no gate geográfico | Não | Não | — | V0 para a entrega | Não |

O IBGE documenta `H^N_REALT2018 = h_SIRGAS2000 − η`. Uma hipótese
condicionada inverte essa relação com `h_SIRGAS2000 = H^N_REALT2018 + η`,
passa por uma transformação 3D de frame validada e aplica
`H_EGM2008 = h_WGS84 − N_EGM2008`, em metros. O hgeoHNOR2020
modela a relação SIRGAS 2000/GRS80 com altitudes normais REALT-2018.
O segundo modelo é NGA EGM2008 em WGS 84, grade PROJ
`us_nga_egm08_25.tif`, 2,5′. O ajuste de origem, o tipo de altura,
a compatibilidade de maré permanente, a etapa de frame, a
interpolação e os hashes das grades precisariam ser fechados para
o domínio e a incerteza requeridos. A confirmação precisaria usar
referências geodésicas independentes ou exemplos oficiais. O R6
registrou essa hipótese documental sem executar uma transformação
vertical. [IBGE hgeoHNOR2020](https://www.ibge.gov.br/geociencias/modelos-digitais-de-superficie/modelos-digitais-de-superficie/31283-hgeohnor2020-modeloconversaoaltitudesgeometricasgnss-datumverticalsgb.html) · [IBGE REALT-2018](https://www.ibge.gov.br/geociencias/informacoes-sobre-posicionamento-geodesico/rede-geodesica/16283-rede-altimetrica.html) · [NGA/PROJ-data](https://cdn.proj.org/us_nga_README.txt)

## Alternativas dirigidas e cobertura autenticada

| Família | Autoridade | Pixel nativo | Terreno | Interseção FABDEM | Vertical | Licença | Download | Motivo e status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IEMA MAPES 2012–2015, ES | GeoBases/IEMA | 5 m | MDT interpolado a partir de curvas e pontos cotados | 0 km², envelope oficial do projeto | V0 no R6 | L2, catálogo da camada declara domínio público | 0 | Fora do domínio. Pista futura com licença de catálogo. [Projeto](https://geobases.es.gov.br/links-para-mapes1215) · [Camada 5 m](https://ide.geobases.es.gov.br/layers/mapes-2012-2015-mdt-es-sul-5m-epsg_31984:geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail) |
| PE3D | SRHS-PE | Indeterminado para o TIFF | Programa estadual LiDAR com MDT | 0 km², limite IBGE de Pernambuco | V0 no R6 | L1, cadastro gratuito | 0 | Fora do domínio. As escalas de mapeamento não estabelecem o tamanho do pixel. [Programa PE3D](https://www.srhs.pe.gov.br/programas-acoes/pe3d) |
| GeoSampa MDT | PMSP | Indeterminado para o TIFF | MDT LiDAR municipal 2017 | 0 km², envelope publicado da campanha | V0 no R6 | L0 no MDT. A licença catalogada para LAZ pertence à nuvem. | 0 | Fora do domínio. [GeoSampa](https://download.geosampa.prefeitura.sp.gov.br/PaginasPublicas/downloadArquivo.aspx?arq=tutorial_mapa.pdf&arqTipo=TUTORIAL&orig=DownloadTutorial) · [Envelope da campanha](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.062020.31983.1) |
| Blumenau 2022–2023 | Prefeitura de Blumenau | 0,5 m | MDT LiDAR municipal | 1,387 km² de pixels válidos na amostra | V0 | L1, download público. Reuso para treino e redistribuição de pesos pendentes. | 1 | Entrega autenticada. Grupo bloqueado por datum, licença e área contígua. [Catálogo](https://geo.blumenau.sc.gov.br/) · [Índice oficial rural](https://geo.blumenau.sc.gov.br/server/rest/services/voo/Articulacao_5000_2022/MapServer/0) |

A folha rural oficial `SG-22-Z-B-IV-2-NE-E-III` foi vinculada ao
RAR de 14.648.486 bytes no índice municipal. O recibo foi gravado antes
da transferência. O membro `SG-22-Z-B-IV-2-NE-E-III.tif` tem
52.370.312 bytes e SHA-256
`e46992a2d4b45bf25e6c12fc4464c50bbea7a0f4c43c7183d9cec9eef5a68dab`.
O GeoTIFF é float32, 4.544 × 2.879, EPSG:31982, PixelIsPoint,
0,5 × 0,5 m, unidade de banda metro, escala 1, offset 0 e NoData
−32767. O retângulo georreferenciado mede 3,270 km². São válidos
5.548.238 de 13.082.176 pixels nativos, 42,41%, em dois componentes.
A união válida mede 1,387 km² e está dentro do footprint FABDEM.
O maior componente mede cerca de 1,36 km², ante 40,96 km² para um
bloco de 640 × 640 a 10 m.

Na grade técnica de 10 m sobre o domínio válido, os 13.854 centros
passaram a validade estrita do FABDEM `S027W050` e a validade conjunta
das quatro bandas do item `S2B_22JFR_20260801_0_L2A`, selecionado
pela ordem selada de R5. O resultado de 100% em ambos os gates
aplica-se à área válida da folha medida. A auditoria guarda os dois
componentes, a grade, os IDs e os hashes. A amostra municipal
não fornece cobertura numérica do SIGSC.
[Arquivo municipal oficial](https://geo.blumenau.sc.gov.br/voo/SG-22-Z-B-IV-2-NE-E-III_MDT_raster.rar)

## Grupos e papéis

| Grupo | Família | Footprint autenticado | Área válida | FABDEM | Sentinel conjunto | Vertical | Licença | Independência geográfica | Independência de família | Elegível | Papel |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| SC estadual 2010–2012 | SIGSC, incluindo Florianópolis | Pendente | — | — | — | V1 família / V0 entrega | L1 | Grupos pendentes de cobertura real | Uma linhagem estadual | Não | Nenhum |
| Folha `SG-22-Z-B-IV-2-NE-E-III` | Blumenau LiDAR 2022–2023 | GeoTIFF e máscara | 1,387 km² | 100% | 100% | V0 | L1 | Área técnica insuficiente | Campanha distinta em relação ao SIGSC | Não | Nenhum |

O piso exige três regiões geográficas independentes e duas famílias,
preservando os requisitos R0 de 2 grupos TRAIN, 6 DEV e 2 CONFIRM e
oito blocos em cada um de DEV e CONFIRM. A distância mínima entre
polígonos de verdade é 2.240 m. Distância e linhagem são registradas
separadamente. CONFIRM deve preferencialmente usar uma família
distinta da usada em TRAIN. `DUNES_BRA` permanece despriorizado no
perímetro publicado de R5, com 9,67% FABDEM e 31,74% Sentinel.

## Progresso em relação a R5

| Classe | Progresso | Evidência e ação |
| --- | --- | --- |
| Proveniência e encoding de uma folha municipal | `RESOLVED` | Articulação oficial, objeto, membro e bytes autenticados. Pixel, unidade e NoData medidos. |
| Cobertura real e suporte de uma folha municipal | `RESOLVED` | Máscara real e duas medições de 100% no domínio válido. Escopo de uma folha. |
| Referência vertical SIGSC | `PARTIALLY_RESOLVED` | Imbituba vinculado à família em fonte A3. Pedir a realização, o tipo de altitude e o vínculo à entrega. |
| Entrega e cobertura SIGSC | `PARTIALLY_RESOLVED` | Identificados contrato, relatório de origem, articulação nominal e serviço público. Solicitar índice de entrega e amostra. |
| Autenticação dos seletores SIGSC/UDESC | `NEW_BLOCKER` | A lista real exige conta ou evidência do custodiante. |
| Licença de treino SIGSC e Blumenau | `UNCHANGED` | Obter termos vinculados a cada entrega. |
| Área contígua municipal | `NEW_BLOCKER` | A folha confirma o pixel, mas o maior componente é pequeno. Exigir uma extensão contígua de várias folhas. |
| Cobertura de fontes externas | `NEW_BLOCKER` para MAPES, `UNCHANGED` para PE3D e GeoSampa | A interseção é zero dentro do conjunto congelado. |
| Semântica ou suporte de Garopaba/DUNES | `UNCHANGED` | Evidência R5 preservada. |

**Pergunta pronta para o custodiante SIGSC/SEPLAN, sem envio**

> Para o MDT do levantamento 2010–2012, contrato 005/2010, poderiam
> fornecer o índice e o manifesto das folhas da entrega de 2016 e da
> adaptação GeoLab de 2026, com IDs, links, footprints e checksums?
> Precisamos do CRS horizontal, datum vertical, tipo de altitude,
> realização ou ajuste altimétrico, vínculo a Imbituba/SGB/RNs, geóide
> aplicado e versão, unidades, escala, offset e NoData. Qual licença
> ou autorização rege o reuso em pesquisa e treinamento, incluindo
> as condições para redistribuir rasters e pesos?

## Decisão e verificação

`NEXT_STAGE=S02_I16A_M3_FABDEM_BASE_EXPANSION_DESIGN`. O MAPES oferece
uma pista concreta de MDT de 5 m fora do domínio congelado. As pistas
locais de SIGSC e Blumenau têm pendências distintas além do datum.
O R6 encerra para revisão da evidência e mantém o corpus para um gate
futuro. As contagens de forwards, passos de treino, leituras PEC,
alvos I15 e leituras científicas de CONFIRM são zero.

As seis auditorias, a decisão e o manifesto estão em
`outputs/diagnostics/S02-I16A-M3-R6-target-source-blocker-resolution/run01/`.
O SHA-256 do manifesto é
`6e38e28c166bb685720936e2be5f095b85e278dc904c7f7792fd1d56bfa21916`.

```powershell
.venv/Scripts/python.exe scripts/resolve_sr_m3_target_source_blockers.py --verify
```

O recibo retornou `VERIFY_STATUS=PASS` e `READ_ONLY=true` para
oito artefatos e 41 entradas autenticadas, com preservação de hashes,
tamanhos e mtimes. A verificação registrou zero consultas web,
downloads, extrações, processamento raster e execuções de
transformação vertical.

Ruff, formatação e `git diff --check` passaram. A suíte de R6 e os
testes históricos compatíveis com o checkout somaram 142 testes
aprovados. Em execução separada, os 11 testes vinculados ao HEAD
original de R0 a R5 acionaram os respectivos guards `WRONG_HEAD`.
