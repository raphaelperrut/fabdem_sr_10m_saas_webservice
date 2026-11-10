# S02-I16A-M3-R7 — Desenho de expansão da base FABDEM

**Expansão cientificamente justificada agora? Condicional.**
`M3_R7_STATUS=PASS_CONDITIONAL_EXPANSION_DESIGN`. A falta de
cobertura FABDEM é um bloqueio geométrico para GeoBases ES e GeoSampa,
mesmo se as pendências de cada alvo forem resolvidas. O cenário mínimo
pré-registrado é `E2_GEOBASES_ES_TARGETED`. Ele propõe um tile adicional,
`S021W041`, contido em um ZIP já autenticado em R3. A aquisição e a
extração ficam condicionadas à qualificação da entrega e da referência
vertical do alvo.

## Baseline e domínio de controle

A árvore iniciou limpa na branch `feature/hydrology-sr-v1.1`. HEAD,
referência local de origin e consulta direta ao GitHub coincidiram em
`ab5fcfa011fdf700f57b4916f6ac67557f78db52`.

| Evidência autenticada | SHA-256 |
| --- | --- |
| R0, `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| R3, `PASS_AUTHENTICATED_RESEARCH_BASE` | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| R4, contrato de migração | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| R4, grade B10 | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| R4, proveniência | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |
| R5, `BLOCKED_MULTIPLE_CONSTRAINTS`, zero grupos | `ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21` |
| R6, `BLOCKED_MULTIPLE_CONSTRAINTS`, zero grupos | `6e38e28c166bb685720936e2be5f095b85e278dc904c7f7792fd1d56bfa21916` |
| Manifesto dos 12 tiles pai | `7030524df15756f9274707eee775382d4b17527d4a0bfdeb52054c096f43f1a7` |

A união dos suportes nativos dos 12 TIFFs R3 mede **132.527,91 km²**
em EPSG:6933. O envelope longitude/latitude é aproximadamente
`[-52.000138889, -27.999861111, -48.000138889, -24.999861111]`.
O contrato guarda a união, o envelope e os IDs. A base pai permanece
`FABDEM_V1_2_AUTHENTICATED_12_TILE_SET`, grau B4, metros EGM2008,
escala 1, sem arredondamento e com `DEPLOYMENT_INPUT_MATCH=false`.
A fração de 99,989838% de R3 corresponde ao seu perímetro de auditoria
e sua máscara observada. A validade dos tiles adicionais permanece
sem medição.

## Causalidade por família

As áreas são áreas de triagem geométrica. A contagem usa quadrados
completos e disjuntos de 6,4 × 6,4 km em uma malha métrica de origem
fixa, contidos integralmente no polígono. As contagens podem ser
menores que área dividida por 40,96 km² devido ao recorte e à
fragmentação. A folga geométrica de 2.240 m é um teste adicional
de borda. A capacidade de separar os futuros splits com essa distância,
as exclusões históricas e os halos depende do desenho de corpus.

| Família | Pixel / terreno | Área total / dentro / fora (km²) | Blocos brutos total / dentro | Datum | Licença | Entrega | Domínio causal? | Expansão ajuda? |
| --- | --- | ---: | ---: | --- | --- | --- | --- | --- |
| SIGSC estadual | 1 m, MDT bare-earth | 95.801,13 / 63.386,73 / 32.414,41 | 2.168 / 1.445 | Imbituba na família, realização da entrega pendente | Acesso livre, reuso para treino pendente | Seletor Gov.br ou UDESC, sem união de TIFFs autenticada | Parcialmente fora, sem evidência de que o limite impeça blocos | Sem incremento justificado. A área interna nominal já comporta blocos. |
| Blumenau | 0,5 m comprovado em uma folha, MDT LiDAR | 717,00 / 717,00 / 0,00 | 5 / 5 | V0 na folha autenticada | Acesso público, termos de treino pendentes | Uma folha autenticada e articulação oficial com links | Não, a articulação fica dentro | A área válida depende de mais folhas do alvo. |
| GeoBases ES | 5 m, MDT derivado de curvas e pontos cotados | 46.060,77 / 0 / 46.060,77 | 1.012 / 0 | Imbituba/MAPGEO2010 na linhagem, V3 da entrega pendente | Domínio público nos dois catálogos | GeoTIFF no catálogo, identidade e máscara dos arquivos ainda a autenticar | Sim, geométrico | Condicional. Um tile já empacotado cobre a janela proposta. |
| PE3D | 1 m documentado para uso em Recife. Pixel da entrega estadual não autenticado. | 98.087,45 / 0 / 98.087,45 | 2.193 / 0 | V0 para a entrega | Acesso gratuito com cadastro, reuso pendente | Serviço APAC pede token. Área é limite estadual do programa. | Sim para a triagem nominal | Contrafactual. A evidência da entrega e o catálogo Sentinel da janela são insuficientes. |
| GeoSampa 2020 | 0,5 m, GeoTIFF de terreno LiDAR | 1.521,33 / 0 / 1.521,33 | 15 / 0 | Imbituba declarado, realização e V3 pendentes | CC BY-SA 4.0 no portal, vínculo à entrega a confirmar | Raster atestado e descarga municipal documentada | Sim, geométrico | Condicional. A janela mínima proposta tem dois blocos. |

### Santa Catarina

Os índices municipais de Blumenau têm **938 folhas urbanas e 93 rurais
com links oficiais**. As uniões nominais por escala medem 280,18 e
666,88 km² em EPSG:31982 e se sobrepõem. A união total, sem dupla
contagem, mede aproximadamente 717,00 km². Ela comporta cinco blocos
brutos completos, um com a folga de borda testada. Isso confirma
potencial geométrico de folhas contíguas dentro do FABDEM atual.
A folha R6 continua sendo a única autenticada. Nela, 1,387 km² eram
válidos, o maior componente media cerca de 1,36 km², e FABDEM e
Sentinel atingiram 100% no domínio válido da folha. A validade nativa,
o datum e a licença precisam ser verificados na extensão necessária.
[Índice urbano](https://geo.blumenau.sc.gov.br/server/rest/services/voo/Articulacao_1000_2022/MapServer/0) · [Índice rural](https://geo.blumenau.sc.gov.br/server/rest/services/voo/Articulacao_5000_2022/MapServer/0)

SIGSC e o recorte de Florianópolis pertencem à mesma linhagem
estadual. A geometria estadual representa a extensão nominal do
levantamento, sem comprovação dos pixels entregues. Os 1.445 blocos
nominais internos mostram que a barreira a investigar é a entrega,
seguida do datum e da licença, antes de considerar um incremento
FABDEM em Santa Catarina. [Metadado SIGSC](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf) · [Distribuição GeoLab](https://geolab.faed.udesc.br/index.php/downloads/download-mdt)

### GeoBases ES

Os catálogos de 2026 identificam o MDT Norte
`d5ca9fb3-fc4f-43d6-8770-faafb9c16fd7` e o Sul
`9b67cc00-bf3d-4b12-b2ed-153fd919fd5d`. Os envelopes publicados em
EPSG:31984 são, respectivamente,
`[262555, 7825950, 430625, 8021830]` e
`[199335, 7642200, 416010, 7853410]`. Para a triagem, os envelopes
foram recortados ao limite IBGE e unidos sem dupla contagem. Para o
desenho de uma janela, cada setor excluiu a sobreposição dos envelopes.
O footprint é uma aproximação autorizada por metadados do produto,
com a máscara raster ainda por autenticar.

O produto interpola curvas de nível e pontos cotados de MAPES
2012–2015 a 5 m, em metros. O catálogo é público e declara domínio
público para Norte e Sul, o que sustenta o reuso do produto catalogado.
A redistribuição de pesos do conjunto de treino não foi avaliada.
A referência técnica do projeto documenta apoio em Imbituba, altitudes
descritas como ortométricas e MAPGEO2010 na etapa de transformação.
É preciso vincular a realização, o tipo de altura e o processamento
dos derivados de 2026 aos arquivos exatos e comprovar uma rota V3
para EGM2008. O texto técnico não basta para congelar o sinal e a
cadeia de transformação dessa entrega. [MDT Norte](https://ide.geobases.es.gov.br/layers/geonode%3Amapes-2012-2015-mdt-es-norte-5m-epsg_31984/metadata_detail) · [MDT Sul](https://ide.geobases.es.gov.br/layers/mapes-2012-2015-mdt-es-sul-5m-epsg_31984:geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail) · [Referência técnica MAPES](https://ide.geobases.es.gov.br/documents/1258/download)

A janela E2 usa somente a faixa Sul, EPSG:31984, bounds em metros
`[292160, 7677760, 309440, 7707840]`. São **oito blocos contíguos**,
327,68 km² de núcleos, ou 519,7824 km² incluindo a borda. O único
tile FABDEM oficial com interseção positiva é `S021W041`. A
comparação avaliou janelas de um tile antes de considerar pacotes.
A área integral de triagem MAPES intersecta 11 tiles oficiais, listados
na matriz de benefícios. O desenho E2 usa um deles.

### PE3D

O programa oficial confirma cobertura estadual por perfilamento a
laser, acesso público com cadastro e disponibilidade de MDT. A
documentação pública de Recife confirma 1 m para o MDT usado ali.
O serviço estadual de metadados retornou `499 Token Required`.
O limite IBGE é o footprint oficial de triagem do programa. A
resolução e a extensão da entrega exata na janela E3, o datum e
o reuso para treino continuam pendentes. O estado nominal intersecta
19 tiles oficiais, todos fora da base atual. E3 é um contrafactual
de um tile e oito blocos geométricos sobre o limite do programa.
[SRHS PE3D](https://www.srhs.pe.gov.br/programas-acoes/pe3d) · [APAC MDTPE3D](https://geoportal.apac.pe.gov.br/server/rest/services/MDTPE3D/ImageServer?f=pjson) · [Uso do MDT em Recife](https://conselhodacidade.recife.pe.gov.br/sites/default/files/2025-04/Apresenta%C3%A7%C3%A3o%20ProMorar%20CONSELHO%20DA%20CIDADE.pdf)

### GeoSampa

O produto pré-triado em R7 é **o GeoTIFF municipal de 2020**,
separado do LAZ de 2017 avaliado em R5/R6. O atestado técnico
documenta filtragem de terreno, raster de 32 bits, pixel de 0,5 m,
recorte oficial e referência altimétrica ao nível médio do mar em
Imbituba. O catálogo municipal documenta a articulação e a prefeitura
documenta a descarga do MDT 2020 e a licença geral CC BY-SA 4.0.
Realização, vínculo da licença à entrega e redistribuição de pesos
precisam ser conferidos. O limite municipal IBGE aproxima o recorte
de entrega. A área intersecta `S024W047` e `S025W047`. A janela E4
de 188,0064 km² usa só `S024W047` e contém dois núcleos geométricos.
[Atestado técnico de 2020](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/intranet/api/records/892c862e-f564-4b1c-a3d0-9d28052e5d58/attachments/voo2020_ATESTADO-T%C3%89CNICO_PMSP.pdf) · [Articulação](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/resources/datasets/9214d12b-6439-49b5-9e29-e17271b57c78) · [Termos do GeoSampa](https://prefeitura.sp.gov.br/web/licenciamento/w/licen%C3%A7a-para-uso-de-dados-do-geosampa)

## Cenários e custo

| Cenário | Famílias acrescentadas geometricamente | Grupos prospectivos | Blocos incrementais | Tiles novos | ZIPs novos | Bytes novos publicados | Datum / licença pendentes após expansão | Elegível para desenho | Selecionado |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| E0, controle | Nenhuma | 0 | 0 | 0 | 0 | 0 | SIGSC e Blumenau | Sim | Não |
| E1, Santa Catarina | Nenhuma com benefício demonstrado | 0 | 0 | 0 | 0 | 0 | SIGSC e Blumenau | Não | Não |
| E2, GeoBases Sul | GeoBases | 1 | 8 | 1 | 0 | 0 | V3 pendente. Domínio público no catálogo da camada. | Sim, condicional | **Sim** |
| E3, PE3D | PE3D no contrafactual estadual | 1 | 8 | 1 | 1 | 692.517.452 | Ambos pendentes | Não | Não |
| E4, GeoSampa 2020 | GeoSampa | 1 | 2 | 1 | 0 | 0 | V3 e vínculo dos termos à entrega pendentes | Sim, condicional | Não |
| E5, combinação mínima examinada | GeoBases e GeoSampa | 2 | 10 | 2 | 0 | 0 | Pendências de E2 e E4 | Não atende R0 | Não |

R0 exige grupos fonte independentes, separados geograficamente, com
dois para TRAIN, seis para DEV e dois para CONFIRM e pelo menos oito
blocos em cada papel de avaliação. Vários blocos de um levantamento
não estabelecem independência de grupos nem de família. E5 combina
as duas famílias prospectivas no mesmo ZIP, mas não há portfólio
pré-registrado que satisfaça a capacidade de R0. E2 e E4 empatam na
ordem de seleção em famílias, grupos prospectivos, capacidade completa
de papéis e custo. O identificador estável seleciona E2. A janela de
oito blocos é uma diferença geométrica a favor de E2.

O catálogo Sentinel-2 L2A de agosto de 2026, com nuvens ≤30% e
paginação concluída, encontrou pelo menos um item de quatro bandas
que cobre individualmente cada núcleo em E2 (8/8) e E4 (2/2).
Ambos ficaram `CATALOG_FEASIBLE` no escopo por núcleo. Nenhum item
cobriu sozinho a janela inteira com a borda. E3 ficou
`FAILED_CATALOG` no período e na janela fixados (0/8). A escolha
futura das cenas e o suporte dos halos ainda dependem de qualificação.
A validade conjunta de pixels permanece sem medição nas três
janelas. [Catálogo Earth Search](https://earth-search.aws.element84.com/v1)

| Cenário | Tile oficial | Autenticado em R3? | Família | ZIP Bristol | Novo download? |
| --- | --- | --- | --- | --- | --- |
| E0 | `S026W049`, `S026W050`, `S027W049`, `S027W050`, `S028W049`, `S028W050` | Sim | Base pai | `S30W050-S20W040_FABDEM_V1-2.zip` | Não |
| E0 | `S026W051`, `S026W052`, `S027W051`, `S027W052`, `S028W051`, `S028W052` | Sim | Base pai | `S30W060-S20W050_FABDEM_V1-2.zip` | Não |
| E2 e E5 | `S021W041` | Não, membro localizado no diretório do ZIP | GeoBases Sul | `S30W050-S20W040_FABDEM_V1-2.zip` | Não |
| E3 | `S008W036` | Não | PE3D, contrafactual | `S10W040-N00W030_FABDEM_V1-2.zip` | Sim, contrafactual |
| E4 e E5 | `S024W047` | Não, membro localizado no diretório do ZIP | GeoSampa | `S30W050-S20W040_FABDEM_V1-2.zip` | Não |

| ZIP | Bytes publicados | Já autenticado? | Tiles selecionados | Inventário e razão | Autorizado? |
| --- | ---: | --- | --- | --- | --- |
| `S30W050-S20W040_FABDEM_V1-2.zip` | 1.097.127.704 | Sim | 6 E0, 1 E2, 1 E4, 2 E5 | 54 membros. Razão 54:1 para E2 ou E4, 27:1 para E5. | Não há novo download. Extração condicionada. |
| `S30W060-S20W050_FABDEM_V1-2.zip` | 2.135.111.799 | Sim | 6 E0 | 100 membros, razão 100:6 para E0. | Controle |
| `S10W040-N00W030_FABDEM_V1-2.zip` | 692.517.452 | Não | 1 E3 | 37 tiles no índice, razão indicativa 37:1. Total de membros não verificado. | Não |

As interseções usam o índice FABDEM V1-2 autenticado em R3
(`1a624cd20fc888f38903c253c1a845c538cd2906bac82f812e040a4f08ed3f00`).
O custo usa o tamanho publicado integral do contêiner. O diretório
do ZIP local confirmou `S21W041_FABDEM_V1-2.tif`, com os bytes do
membro e metadados raster ainda por autenticar em etapa autorizada.
[Release Bristol](https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/) · [Listagem oficial](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/)

## Pré-requisitos e verificação

O próximo gate é `S02_I16A_M3_TARGET_VERTICAL_REFERENCE_RESOLUTION`,
com foco no MDT GeoBases Sul de 5 m e na cadeia de alturas da entrega
exata. Antes de uma etapa autorizada de extração, é preciso confirmar
também a identidade, a máscara, a cobertura e os termos dos arquivos.
Uma expansão futura terá identidade aditiva com hash do manifesto
pai, manifesto ordenado de tiles e ZIPs e hash determinístico do
conjunto. O protocolo exige autenticação do arquivo original, membro,
CRC, SHA-256 do TIFF, metadados e semântica. A aceitação científica
exige medir separadamente suporte estrito FABDEM e validade conjunta
Sentinel de pelo menos 95%. A grade B10 e `R_target = T10 - B10`
continuam regidos pelo R4.

O R7 encerra no desenho. Os contadores de download de ZIPs, extração,
forwards, treino e leituras PEC, I15 e CONFIRM são zero.

Os quatro artefatos de desenho, a decisão e o manifesto estão em
`outputs/diagnostics/S02-I16A-M3-R7-fabdem-base-expansion-design/run01/`.
O contrato tem SHA-256
`e59311b011f6db15db283c5a6e08d67c5d31a2e87754ea94e2a2ba0b2f1bad95`.
O resultado tem SHA-256
`3d2b74d97277717c6b0b9e41c0a4a49b1a59c8baef9874471055a8beae33513b`.

```powershell
.venv/Scripts/python.exe scripts/design_sr_m3_fabdem_base_expansion.py --verify
```

O verificador somente leitura retornou PASS para seis artefatos
selados e 51 entradas autenticadas, com preservação de hash, tamanho
e mtime. Ruff, formatação e `git diff --check` passaram. A suíte
funcional aprovou 154 testes. Em execução separada, os 13 testes
vinculados a commits históricos acionaram os guards esperados de HEAD.
