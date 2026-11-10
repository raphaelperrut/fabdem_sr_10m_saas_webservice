# S02-I16A-M3-R8 — Referência vertical do MDT GeoBases Sul de 5 m

**`M3_R8_STATUS=BLOCKED_SOURCE_VERTICAL_LINEAGE`.** O levantamento MAPES
atingiu **V1**. A referência técnica identifica Imbituba no apoio
altimétrico e documenta o uso de MAPGEO2010. O GeoBases Sul de 2026
atingiu **L2**, com ligação comprovada às curvas de nível e aos pontos
cotados. A publicação do raster ainda precisa de evidência de preservação
do referencial vertical dos valores Z.

- `GEOBASES_NATIVE_VERTICAL_GRADE = V0` para a entrega raster exata.
- `GEOBASES_EGM2008_COMPATIBILITY = PARTIAL` no sentido de evidência
  geodésica parcial. A transformação completa permanece bloqueada.

As grades MAPGEO2010 v1.0 e NGA EGM2008 foram autenticadas, e os testes
numéricos dos componentes passaram nos oito núcleos de R7. Além da
linhagem, permanecem pendentes a realização e a maré da entrega, o sinal
aplicado no processamento e a aceitação de uma operação 3D
SIRGAS2000 → WGS84.

## Baseline autenticada

A árvore iniciou limpa na branch `feature/hydrology-sr-v1.1`. O HEAD,
a referência local de origin e a consulta direta ao GitHub coincidiram
em `bd19bfb04236aac0ea715b83a688e242e5dadd9c`.

| Evidência | SHA-256 |
| --- | --- |
| R0, desenho histórico | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| R3, base de pesquisa autenticada | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| R4, migração | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| R4, grade B10 | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| R4, proveniência | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |
| R5, bloqueado, zero grupos | `ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21` |
| R6, bloqueado, zero grupos | `6e38e28c166bb685720936e2be5f095b85e278dc904c7f7792fd1d56bfa21916` |
| R7, desenho condicional | `3d2b74d97277717c6b0b9e41c0a4a49b1a59c8baef9874471055a8beae33513b` |

O ID selado de R7 é `E2_GEOBASES_ES_TARGETED`. O pedido de R8 usa
`E2_GEOBASES_ES_SUL` para a mesma janela Sul, identificada pelos oito
núcleos em EPSG:31984, pelo tile prospectivo `S021W041` e pelo custo de
zero novos ZIPs. O tile consta no ZIP autenticado em R3 e a autorização
de aquisição permanece falsa. A base de pesquisa segue FABDEM V1-2
em metros EGM2008, com `DEPLOYMENT_INPUT_MATCH=false`.

## Evidência primária e linhagem

O alvo é o recurso **IEMA - MAPES 2012-2015 - MDT - ES - 5 METROS -
SUL**, UUID `9b67cc00-bf3d-4b12-b2ed-153fd919fd5d`, publicado em
8 de junho de 2026 por IEMA/GeoBases. O catálogo declara terreno,
elevação em metros, pixel de 5 m, EPSG:31984 e domínio público.
A declaração sustenta o reuso do produto catalogado em pesquisa e
treinamento. Direitos sobre pesos ou implantação da pilha combinada
continuam fora deste gate. [Metadado GeoBases Sul](https://ide.geobases.es.gov.br/layers/mapes-2012-2015-mdt-es-sul-5m-epsg_31984:geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail)

| Evidência | Autoridade e localização | Afirmação | Levantamento | MDT de 5 m | Classe |
| --- | --- | --- | --- | --- | --- |
| Referência técnica MAPES | IEMA, UUID `08a00e1a-620e-11ea-8082-005056841014`, capa e p. 2 do PDF | Contrato 001/2012, concorrência 002/2011, processo 54137624/2011 | Sim | Linhagem de origem | Fato |
| Apoio HV | IEMA, p. 11, pontos de apoio planialtimétrico | “datum vertical referenciado ao Marégrafo de Imbituba-SC” | Sim, apoio suplementar | Vínculo à entrega pendente | Fato |
| Processamento GNSS | IEMA, p. 14, procedimentos de apoio de campo | MAPGEO2010 empregado para transformar altitudes geométricas em altitudes chamadas ortométricas | Sim | Build e processamento derivado pendentes | Fato |
| MDT e restituição | IEMA, pp. 21–24 | MDT original, edição com breaklines e pontos e restituição altimétrica. A p. 23 usa “somando” ao descrever a redução da altura geométrica. | Sim | Sinal efetivo e atributo usado pendentes | Fato, com sinal da implementação em aberto |
| Geração do GeoBases Sul | GeoBases, seção de qualidade do recurso exato | Interpolação espacial de vértices de curvas e pontos cotados do MAPES, via Delaunay e `LinearNDInterpolator`, com vizinho mais próximo na borda | Referencia MAPES | Sim, identifica a origem e o algoritmo espacial | Fato |
| WCS DescribeCoverage | GeoBases, cobertura exata Sul | Grade horizontal 2D EPSG:31984 e passos de 5 m. Campo genérico `GRAY_INDEX` rotulado em `W.m-2.Sr-1`. | — | Evidência do serviço. Sem datum ou confirmação da unidade física da entrega. | Fato |
| Preservação do Z | Catálogo e serviço confrontados | Preservação é plausível, mas o script, o manifesto e a referência vertical da entrega ainda não foram autenticados | — | Pendente | Inferência |

[Referência técnica MAPES](https://ide.geobases.es.gov.br/documents/1258/download) · [Registro do documento](https://ide.geobases.es.gov.br/catalogue/csw_to_extra_format/08a00e1a-620e-11ea-8082-005056841014/IEMA%20-%20MAPES%202012-2015%20-%20REFER%C3%8ANCIA%20T%C3%89CNICA.html) · [WCS DescribeCoverage](https://ide.geobases.es.gov.br/geoserver/ows?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=geonode__mapes-2012-2015-mdt-es-sul-5m-epsg_31984)

| Elo | Estado | Base |
| --- | --- | --- |
| GNSS e controle HV → referência Imbituba | **PROVEN** | Apoio suplementar e controle descritos na referência técnica |
| GNSS processado → conversão MAPGEO2010 | **PROVEN** | Modelo e tipos de altura nomeados no procedimento |
| Apoio → aerotriangulação → estereorrestituição | **PROVEN** | Controle de campo e ajuste ligados ao levantamento |
| Bloco ajustado → MDT, breaklines, curvas e pontos cotados | **SUPPORTED** | Método do projeto documentado, manifesto de atributos ausente |
| Curvas e pontos MAPES → MDT GeoBases Sul de 5 m | **PROVEN** | Catálogo da entrega nomeia os insumos |
| Campos Z dos insumos → valores verticais preservados no GeoTIFF publicado | **UNRESOLVED** | Sem script ou cadeia vertical versionada da entrega |

A descrição de qualidade do recurso Sul contém referências a recorte
ao norte do Rio Doce e codificação de declividade em Byte. Esses trechos
e a unidade radiométrica genérica do WCS precisam de esclarecimento.
Eles tampouco demonstram que a rasterização aplicou uma mudança vertical.
O código oficial de geração não foi localizado nas páginas consultadas.
O grau **L2** descreve a ligação altimétrica comprovada e o elo aberto
de preservação dos valores. [Metadado GeoBases Sul](https://ide.geobases.es.gov.br/layers/mapes-2012-2015-mdt-es-sul-5m-epsg_31984:geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail)

## Terminologia, convenções e cadeia proposta

- **Geométrica ou elipsoidal, `h`** mede a distância referida ao
  elipsoide. Para SIRGAS2000 3D, EPSG:4989, o elipsoide é GRS80 e a
  época de referência do frame é 2000.4. A campanha MAPES ocorreu em
  2012–2015. A época e a realização utilizadas na entrega continuam
  pendentes.
- **Ortométrica, `H`** é a terminologia usada pelo MAPES para a altura
  física obtida com MAPGEO2010. O SGB histórico divulgava altitudes
  **normais-ortométricas** no nivelamento da RAAP antes de REALT-2018.
  A documentação disponível não separa rigorosamente o tratamento
  desses apoios do tipo exato de altura produzido no raster.
- **Normal, `H^N`** caracteriza as altitudes da realização REALT-2018
  da RAAP. hgeoHNOR2020 modela essa relação a partir da altura
  geométrica SIRGAS2000. MAPGEO2015, REALT-2018 e hgeoHNOR2020 são
  referências posteriores, sem vínculo comprovado à entrega.
- **EGM2008**, EPSG:3855, é altura física referida à superfície
  EGM2008. A operação EPSG:3858 usa altura elipsoidal WGS84 em metros
  e uma grade NGA de ondulação, distinta do terreno FABDEM.

[Histórico IBGE MAPGEO](https://www.ibge.gov.br/geociencias/modelos-digitais-de-superficie/modelos-digitais-de-superficie/10855-modelo-de-ondulacao-geoidal.html) · [Rede Altimétrica IBGE](https://www.ibge.gov.br/geociencias/informacoes-sobre-posicionamento-geodesico/rede-geodesica/16283-rede-altimetrica.html) · [NGA EGM2008](https://earth-info.nga.mil/?action=wgs84&dir=wgs84)

| Passo | Entrada → saída | Modelo, versão e autoridade | Fórmula / sinal | SHA-256 de artefato | Reprodução | Incerteza |
| --- | --- | --- | --- | --- | --- | --- |
| Consultar grade de origem | EPSG:31984 → EPSG:4674 | Inversa UTM 24S, PROJ 9.5.1 / EPSG | Longitude e latitude, eixos XY explícitos | `proj.db` no inventário | Sim, horizontal | Sem ganho de precisão vertical |
| Recuperar altura elipsoidal | `H_MAPGEO2010`, se autenticada → EPSG:4989 `h` | MAPGEO2010 v1.0, IBGE/EPUSP depositado no ISG | `h = H + N` na convenção `N = h − H`. O sinal usado no processamento MAPES precisa de confirmação. | `324f832efc26d34977ba4561bd5cbadac0319fb139c13291cab739a612639590` | Grade e interpolação reproduzíveis. Vínculo histórico do TIFF pendente. | RMS nacional de validação 0,28 m. Erro local e realização da entrega em aberto. |
| Transformar frame 3D | EPSG:4989 → EPSG:4979 | Candidato EPSG:15894 no banco EPSG v11.022 | Translações nulas no domínio geográfico 2D. O PROJ promove a operação e a simplifica para `noop`. | `proj.db` no inventário | Candidato reproduzível, ponte 3D não aceita | 1 m nominal da operação 2D, sem limite vertical e de época estabelecido |
| Reduzir à altura EGM2008 | EPSG:4979 `h` → EPSG:3855 `H` | EPSG:3858, NGA / PROJ-data, 2,5′ | `H = h − N`. Interpolação bilinear nos nós da grade. | `4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a` | Sim, componente offline | 1 m na ficha de operação EPSG. Incerteza local do modelo não estimada. |

O modelo MAPGEO2010 é descrito pelos autores como **livre de maré**.
O arquivo ISG deixa o campo de maré em branco, e o estudo dos autores
distingue o modelo e as coordenadas SIRGAS2000 das RRNN em maré média
usadas na validação. O arquivo NGA listado por EPSG:3858 é
`Und_min2.5x2.5_egm2008_isw=82_WGS84_TideFree.gz`. A compatibilidade
dos dois modelos não estabelece a convenção das altitudes físicas da
entrega MAPES. O termo de ordem zero de −0,41 m já foi incorporado
ao MAPGEO2010 publicado. Aplicá-lo outra vez alteraria o modelo.
[Artigo dos autores do MAPGEO2010, §§ 2.2 e 4](https://doi.org/10.1590/S1982-21702012000100006) · [Convenção de sinal IBGE](https://www.ibge.gov.br/geociencias/modelos-digitais-de-superficie/modelos-digitais-de-superficie/10855-modelo-de-ondulacao-geoidal.html) · [Registro EPSG](https://epsg.org/)

## Inventário e verificação numérica

O recibo foi persistido antes de seis transferências, em
`D:/teste_fathom_SR/S02-I16A-M3-R8/vertical_reference/`.
As grades são insumos geodésicos. A guarda de R8 registra zero
downloads do MDT, ZIPs FABDEM ou pixels Sentinel.

| Artefato | Autoridade / versão | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| Referência técnica MAPES, PDF | IEMA / GeoBases | 1.747.513 | `022744ea09f18b591bb61e2a1859414a0b1f3acfc6a50b099254ba1f4897bba7` |
| Catálogo GeoBases Sul, HTML | GeoBases, publicação 2026-06-08 | 35.587 | `8ccad88809da9aa645874a39057c24da768fe13e02311470841dacbc9be88796` |
| `MAPGEO2010.zip` | ISG / IBGE–EPUSP, v1.0, CC BY 4.0 | 1.521.274 | `fa58bcbecf17476050b25f45d977031765407b3de191e05f1a4e541f6ce62e2a` |
| `Brazil_2010_MAPGEO2010_gravG_20201228.isg` | ISG, grade depositada pelos autores, v1.0 | 2.923.810 | `324f832efc26d34977ba4561bd5cbadac0319fb139c13291cab739a612639590` |
| `us_nga_egm08_25.tif` | NGA / PROJ-data, domínio público | 80.585.622 | `4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a` |
| `us_nga_README.txt` | PROJ-data, proveniência do grid | 1.090 | `73bf524a13a3b38b27ab3f1748128445aed1d247ab87e4312b84fa58a085ac12` |

O índice atual do GeoFTP do IBGE lista MAPGEO2015 e hgeoHNOR2020.
O ISG preserva o depósito dos autores do MAPGEO2010 v1.0,
DOI `10.5880/isg.2010.002`. A versão exata usada por MAPES ainda
precisa ser vinculada à entrega. O IBGE registra lançamento v1.0
em 2010 e remoção das opções SAD69 na v1.1, em fevereiro de 2015.
O membro original `MAPGEO2010_SIRGAS.txt` tem SHA-256
`61fdca38445ce49f63b1672be138c1766690f3e426253e7d590b961907635b1d`.
A auditoria verificou 492 × 540 nós de 5′, ordenados norte–sul e
oeste–leste. As duas representações coincidiram em todos os **265.680
nós**. O SHA-256 da grade EGM2008 coincidiu com o publicado no índice
PROJ-data. O inventário sela também o banco EPSG local usado por
pyproj 3.7.2 e PROJ 9.5.1.
[Arquivo histórico GeoFTP](https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_de_ondulacao_geoidal/) · [Depósito ISG](https://new.isgeoid.polimi.it/Geoid/America/Brazil/brazil2010_g.html) · [Índice PROJ-data](https://cdn.proj.org/files.geojson) · [Proveniência NGA/PROJ](https://cdn.proj.org/us_nga_README.txt)

O recibo congelou os centros dos oito núcleos R7, as bordas
densificadas para o teste de domínio, a altura elipsoidal sintética
de 100 m e a tolerância numérica de (10^{-5}) m antes da comparação.
Todos os núcleos têm suporte de interpolação válido em ambas as
grades. A bilinear em MAPGEO2010 coincidiu entre o original e o
ISG. O cálculo manual a partir dos nós EGM2008 e o `vgridshift`
offline concordaram abaixo da tolerância. Para testar apenas esse
componente, as coordenadas numéricas foram usadas como entradas
WGS84 sintéticas, sem adotar uma transformação de frame para o alvo.
O domínio de uma operação 3D aceita continua pendente. Nenhuma altura
do MDT ou do FABDEM entrou na comparação.

## Orçamento de incerteza

| Componente | Evidência | Limite de interpretação |
| --- | --- | --- |
| Controle GNSS MAPES | Requisito de 0,50 m para precisão absoluta da altura geométrica, p. 14 | Especificação, sem variância local |
| MDT MAPES original | EMQ ortométrico reportado inferior a 1,6 m e até 2,5 m em 90% dos pontos, p. 23 | Controle do produto original |
| MAPGEO2010 | RMS nacional 0,28 m contra GPS/nivelamento | Pode compartilhar efeitos de realização e controle |
| Realização, época, maré e sinal da entrega | Indeterminados | Potenciais termos sistemáticos |
| Operação SIRGAS2000–WGS84 | EPSG:15894 declara 1 m em aproximação de domínio 2D | Não oferece incerteza vertical 3D independente |
| EGM2008 | EPSG:3858 declara 1 m na ficha de operação | Sem orçamento regional da grade para estes núcleos |
| Interpolação | Tolerância de reprodução numérica de 0,00001 m | Erro de interpolação físico permanece indeterminado |
| Derivação GeoBases 2026 | Sem validação da entrega exata | Incerteza de geração pendente |

Os componentes têm escopos e dependências diferentes. O resultado
deixa o orçamento combinado em aberto, sem adotar uma precisão única
ou reduzir o gate de supervisão.

## Evidência solicitada ao custodiante

**Mensagem preparada para IEMA/GeoBases, sem envio**

> Para o MDT MAPES 2012–2015 ES Sul de 5 m, UUID
> `9b67cc00-bf3d-4b12-b2ed-153fd919fd5d`, quais camadas e campos de
> altitude das curvas de nível e dos pontos cotados alimentaram o
> GeoTIFF publicado? Os valores preservam a referência do apoio em
> Imbituba e o processamento MAPGEO2010? Precisamos da realização,
> época, tipo de altura, unidade, versão do modelo, convenção de maré
> permanente e sinal aplicado. Houve conversão posterior para
> MAPGEO2015, REALT-2018, hgeoHNOR2020, EGM96, EGM2008 ou outro sistema?
> Podem fornecer o script ou manifesto versionado, a identificação e
> o checksum do GeoTIFF e o esclarecimento das notas de recorte Norte,
> declividade e GRAY_INDEX no recurso Sul?

## Decisão e verificação

`NEXT_STAGE=S02_I16A_M3_GEOBASES_PROVIDER_VERTICAL_LINEAGE_EVIDENCE`.
Os oito núcleos permanecem reservados à qualificação futura. O R8
encerra na evidência geodésica. A cobertura válida do alvo e a
validade conjunta Sentinel seguem sem medição, com contadores zero
para downloads de terreno, extração de `S021W041`, forwards, treino
e leituras PEC, I15 e CONFIRM.

O pacote está em
`outputs/diagnostics/S02-I16A-M3-R8-target-vertical-reference-resolution/run01/`.
O contrato hipotético tem SHA-256
`171d28a26f18edce7a63b9e23feb08145b9afa88327b84f94cede1eb2ed4e0e7`.
O resultado tem SHA-256
`a22485829ad805a570de6271735c527afa0b062b4402558cc0992b55ad39e4da`.

```powershell
.venv/Scripts/python.exe scripts/resolve_sr_m3_target_vertical_reference.py --verify
```

O verificador retornou `PASS` em modo somente leitura. Autenticou 65
entradas e oito artefatos selados, preservou SHA-256, tamanho e `mtime`
e registrou zero requisições web. O maior desvio numérico observado entre
a interpolação manual de EGM2008 e o PROJ foi de `4.27e-14 m`, dentro
da tolerância pré-registrada de `1e-5 m`.

Ruff e a suíte funcional passaram, com 174 testes aprovados. Os 15
testes históricos executados em separado falharam porque exigem o HEAD
exato de suas etapas anteriores. A cadeia de recibos R0–R7 foi
autenticada pelo verificador R8 no HEAD exigido para esta etapa.
