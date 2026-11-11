# S02-I16A-M3-R9 — Evidência pública da linhagem vertical GeoBases

**`M3_R9_STATUS = BLOCKED_PUBLIC_EVIDENCE_INSUFFICIENT`.** A investigação
delimitada não estabeleceu o referencial vertical dos valores publicados do
MDT Sul. Permanecem `L2_ALTIMETRIC_SOURCE_LINKED`, `V0_UNRESOLVED` e
compatibilidade EGM2008 `PARTIAL`. Não houve promoção para L3.

O escopo atualizado é exclusivamente público. `EXTERNAL_CONTACT_ALLOWED=false`,
`EXTERNAL_RESPONSE_DEPENDENCY=false`; mensagens, pedidos preparados e ações de
contato têm contagem zero. A indicação histórica de contato em R8 permanece
apenas na evidência histórica, sem ser propagada ao fluxo R9.

## Autenticação e preservação

**FACT:** a árvore começou limpa, na branch `feature/hydrology-sr-v1.1`, com
HEAD e referência local `origin/feature/hydrology-sr-v1.1` iguais a
`dd39891e6aaa848dd5438f88ea54c70fa822da25`. Não houve fetch, commit ou push.
Origin significa a referência remota local autenticada; não foi afirmada uma
consulta ao estado atual do servidor Git.

| Entrada selada | Estado / SHA-256 autenticado |
| --- | --- |
| R0 | `PASS_DESIGN_ONLY`; `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| R3 | `PASS_AUTHENTICATED_RESEARCH_BASE`; `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| Contrato R4 | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| Grade B10 R4 | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| Proveniência R4 | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |
| R7 | `PASS_CONDITIONAL_EXPANSION_DESIGN`; `3d2b74d97277717c6b0b9e41c0a4a49b1a59c8baef9874471055a8beae33513b` |
| R8 | `BLOCKED_SOURCE_VERTICAL_LINEAGE`; `a22485829ad805a570de6271735c527afa0b062b4402558cc0992b55ad39e4da` |

Os hashes R7/R8 foram lidos dos respectivos `decision.json` e confrontados
com os manifests e seus artefatos. Os contratos R4 conservam FABDEM V1-2,
EGM2008, metros e `DEPLOYMENT_INPUT_MATCH=false`. R7 conserva o cenário
`E2_GEOBASES_ES_TARGETED`, alias aceito `E2_GEOBASES_ES_SUL`, oito origens
distintas, tile prospectivo `S021W041` e zero novos ZIPs regionais.

A autenticação R9 lê os documentos e contratos pertinentes, os artefatos
geodésicos R8 e seus bytes para hashing. Os arquivos de terreno, ZIPs de
terreno e checkpoints permanecem opacos: suas referências são herdadas do
manifest R8 autenticado, sem releitura de valores científicos. Não houve
extração de arquivo nem leitura de elevações para comparação.

## Recurso e elos científicos

**FACT:** o alvo é **IEMA - MAPES 2012-2015 - MDT - ES - 5 METROS - SUL**,
UUID `9b67cc00-bf3d-4b12-b2ed-153fd919fd5d`, publicação 2026-06-08. O catálogo
declara MDT, 5 m/pixel, elevação em metros, EPSG:31984 e domínio público.
O produto Norte `d5ca9fb3-fc4f-43d6-8770-faafb9c16fd7` não foi aceito como
substituto. [Metadados oficiais Sul](https://ide.geobases.es.gov.br/layers/geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984/metadata_detail).

**FACT, herdado de R8:** a referência técnica IEMA
`08a00e1a-620e-11ea-8082-005056841014` documenta apoio ligado ao marégrafo
de Imbituba-SC e uso de MAPGEO2010, com terminologia ortométrica. Sua cadeia
contratual inclui Contrato 001/2012, Concorrência 002/2011 e Processo
54137624/2011. Esta constatação diz respeito ao levantamento original.
[Referência técnica autenticada em R8](https://ide.geobases.es.gov.br/documents/1258/download).

| Link | R8 evidence | R8 state | R9 evidence | Authority | R9 state | Resolved? |
| --- | --- | --- | --- | --- | --- | --- |
| GNSS/controle → alturas físicas | PDF p. 11 e 14 | PROVEN | Reuso do PDF selado | IEMA | PROVEN | Sim, no levantamento |
| Alturas de controle → ajuste fotogramétrico | PDF pp. 14–16 | PROVEN | Evidência anterior preservada | IEMA | PROVEN | Sim, no levantamento |
| Ajuste → restituição altimétrica | PDF pp. 21–24 | SUPPORTED | Referências relacionadas às camadas | IEMA / GeoBases | SUPPORTED | Sem manifesto de entrega |
| Restituição → Z das curvas | Descrição do projeto | SUPPORTED | IDs regionais, atributo Cota e terminologia de altura | GeoBases | SUPPORTED | Versão de entrada não vinculada |
| Restituição → Z dos pontos cotados | Descrição do projeto | SUPPORTED | Esquema WFS expõe cota | GeoBases | SUPPORTED | Referência exata não comprovada |
| Curvas + pontos → MDT 5 m | Catálogo Sul | PROVEN, famílias de origem | Mesma descrição de interpolação | GeoBases | PROVEN, famílias de origem | Sim para famílias; não para campos/versões |
| MDT 5 m → valores do recurso Sul publicado | Catálogo e WCS | UNRESOLVED, preservação vertical | ISO atual sem declaração vertical explícita | GeoBases | UNRESOLVED | Não |

**HYPOTHESIS:** interpolação direta pode conservar a semântica vertical dos
insumos. **UNRESOLVED:** não foi localizada prova pública de que essa cadeia
foi a efetivamente executada na entrega publicada. A hipótese não é usada
para promover o grau.

## Semântica dos campos de origem

| Object | Horizontal CRS | Vertical reference | Height type | Realization/version | Units | Transformation applied? | Evidence grade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MAPES survey/control | SIRGAS2000 / UTM 24S | Imbituba, MAPGEO2010 no processamento histórico | Ortométrica, terminologia original | Build exata da entrega ainda aberta | m | Conversão histórica descrita em R8 | E2_OFFICIAL_PROCESS_DESCRIPTION |
| MAPES contours | EPSG:31984 nos metadados | UNRESOLVED para a versão usada pelo gerador | Ortométrica segundo catálogo | Camadas publicadas em 2023-05-05; entrada exata desconhecida | m no contexto do projeto | Reprocessamento antes do gerador desconhecido | E1_INDIRECT_OFFICIAL_METADATA |
| MAPES spot heights | UNRESOLVED no metadado de camada indisponível | UNRESOLVED | UNRESOLVED para o insumo exato | UUID e versão do insumo desconhecidos | UNRESOLVED no esquema isolado | UNRESOLVED | E1_INDIRECT_OFFICIAL_METADATA, apenas XSD |
| GeoBases South 5m MDT | EPSG:31984 | UNRESOLVED | UNRESOLVED | Publicação 2026-06-08; execução não versionada | m, catálogo | UNRESOLVED | E2_OFFICIAL_PROCESS_DESCRIPTION |

**FACT:** os catálogos regionais das curvas identificam:

| Camada candidata | UUID | Campo / tipo | Limite do vínculo |
| --- | --- | --- | --- |
| Curva ES 01, Norte | `308679e1-2a17-4205-a802-f0b28f7d59a8` | `Cota`, valor inteiro na descrição | Inventário; não substitui o Sul |
| Curva ES 02, Sudoeste | `e4770c8e-532a-4713-8217-4602d5377e87` | `Cota`, valor inteiro na descrição | Candidata regional; sem prova de inclusão no gerador |
| Curva ES 03, Centro-Sul | `52e7cf6c-8e9b-43bb-ba1a-9143077f0d8f` | `Cota`, valor inteiro na descrição | Candidata regional; sem prova de inclusão no gerador |
| Pontos ES 01/02/03 | Não recuperados | `cota`, `xsd:double`; geometria `gml:PointPropertyType`; X e Y numéricos | XSD disponível; não informa datum, unidade vertical ou execução |

[Curvas 02](https://ide.geobases.es.gov.br/layers/geonode:Curva_de_Nivel_ES_Parte_02)
e [curvas 03](https://ide.geobases.es.gov.br/layers/geonode:Curva_de_Nivel_ES_Parte_03/metadata_detail)
ligam os produtos ao projeto e às referências técnicas. As páginas dos
pontos indicadas pelo [registro técnico relacionado](https://ide.geobases.es.gov.br/documents/1222)
retornaram a página de falha do serviço; o CSW não recuperou seus registros
na consulta específica. O XSD foi recuperado pelo `DescribeFeatureType`,
sem `GetFeature` e sem ler feições.

**UNRESOLVED:** nomes de campos candidatos não demonstram qual atributo ou
coordenada Z foi efetivamente interpolado. Não foram autenticados identidade,
versão, realização vertical e eventuais operações das duas entradas exatas.
`MAPES_CONTOUR_DATASET_ID` e `MAPES_SPOT_HEIGHT_DATASET_ID` ficam `null`;
os UUIDs candidatos das curvas são registrados separadamente.

## Busca pública delimitada

Foram preservados **28 snapshots**, sendo **16 respostas utilizáveis** e
**12 respostas de falha** (seis páginas dos pontos e seis consultas de esquema
das curvas). Três snapshots são dedicados ao recurso Sul: página, detalhe e
ISO; não constituem três descobertas científicas independentes. Nenhum
artefato novo satisfaz L3. URLs, bytes, SHA-256, mtime, autoridade e classificação
de cada entrada constam no inventário JSON e no recibo de aquisição externo.

| Artifact | Official authority | Resource ID | URL/source identity | Relevant statement | Resource-specific? | Evidence grade | Changes L2? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| target_layer.html + target_detail.html (2) | GeoBases | UUID Sul | `/layers/geonode:mapes-2012-2015-mdt-es-sul-5m-epsg_31984` e `/metadata_detail` | Famílias de insumos e descrição espacial | Sim | E2_OFFICIAL_PROCESS_DESCRIPTION | Não |
| target_iso.xml (1) | GeoBases CSW | UUID Sul | `GetRecordById`, ISO completo | Snapshot atual; dateStamp 2026-06-08T15:42:16Z | Sim | E2_OFFICIAL_PROCESS_DESCRIPTION | Não |
| mapes_index.html (1) | GeoBases | Projeto MAPES | `https://geobases.es.gov.br/links-para-mapes1215` | Links oficiais de produtos e referência | Projeto | E1_INDIRECT_OFFICIAL_METADATA | Não |
| reference_links.html (1) | GeoBases / IEMA | Documento relacionado 22799002-eb6a-11ed-a967-5e0aaf9589fd | `/documents/1222` | Relação de camadas e referência do projeto | Projeto | E1_INDIRECT_OFFICIAL_METADATA | Não |
| Curva_de_Nivel_ES_Parte_01/02/03, layer/detail (6) | GeoBases | Três UUIDs acima | `/layers/geonode:Curva_de_Nivel_ES_Parte_XX` | Cota e descrição ortométrica | Não para a execução Sul | E1_INDIRECT_OFFICIAL_METADATA | Não |
| Curva_de_Nivel_ES_Parte_01/02/03, schema/gs_schema (6) | GeoBases WFS | Tipos de camada | `/geoserver/ows` e `/gs/ows`, DescribeFeatureType | Exceção de tipo não encontrado | Não | E0_NONE | Não |
| Pontos_Cotados_ES_Parte_01/02/03, layer/detail (6) | GeoBases | Não recuperado | Links `/layers/geonode_data:geonode:Pontos_Cotados_ES_Parte_XX` | Página de falha, sem metadado científico | Não | E0_NONE | Não |
| Pontos_Cotados_ES_Parte_01/02/03, schema (3) | GeoBases WFS | Tipos de camada | DescribeFeatureType, sem feições | `cota` numérico e estrutura de atributos | Não para a execução Sul | E1_INDIRECT_OFFICIAL_METADATA | Não |
| spot_catalog_search.xml + variants (2) | GeoBases CSW | Consulta por família | GetRecords limitado | Zero registros na busca por título; variantes retornam derivados, sem os insumos exatos | Não | E1_INDIRECT_OFFICIAL_METADATA | Não |

As buscas por UUID, termos específicos de interpolação, camadas de origem,
MDT/Imbituba e repositório oficial não localizaram implementação ou manifesto
da execução. Não foram seguidos links de dados raster, exportações de feições,
arquivos regionais, sistemas de contato ou autenticação. Nenhum repositório
de implementação foi encontrado nos links pertinentes consultados.
Não se repetiu a descoberta dos modelos geodésicos de R8.

**UNRESOLVED, limite de cobertura:** uma busca sem resultado não prova que
um artefato inexista. Os links de origem indisponíveis limitam a investigação.
Todos os caminhos pertinentes identificados foram inspecionados ou tiveram
sua indisponibilidade registrada; não surgiu novo caminho público oficial
para o processamento. Esse é o ponto de parada delimitado de R9.

## Auditoria de processamento

| Artifact | Authority | Version/date | Input layers | Input Z fields | Vertical operation | Output raster | Evidence grade | L3 impact |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Descrição pública | GeoBases | Publicação 2026-06-08; execução desconhecida | Famílias MAPES | Não especificados | Não explicitada | UUID Sul | E2_OFFICIAL_PROCESS_DESCRIPTION | Insuficiente |
| Script / notebook / workflow executável | Não localizado | Não autenticada | Não autenticadas por versão | Não autenticados | UNRESOLVED | Vínculo não estabelecido | E0_NONE | Nenhum |
| Log / manifesto / histórico de comandos | Não localizado | Não autenticada | Não autenticadas | Não autenticados | UNRESOLVED | Vínculo não estabelecido | E0_NONE | Nenhum |

**FACT:** o metadado cita extração de vértices, blocos 2000 × 2000 pixels,
buffer 250 m, interpolação SciPy, preenchimento de borda e compactação.
**UNRESOLVED:** isso não fornece código completo, versão, campos de entrada,
operação vertical, identidade do arquivo de saída ou unidade dos insumos.
Os trechos sobre Norte e conversão de declividade para Byte impedem aceitar
dtype/NoData como propriedades autenticadas da entrega Sul. São limitações
de metadado; não são duas afirmações explícitas de datum vertical distintas,
portanto não acionam o status de conflito vertical.

## Progresso relativo a R8 e decisão

| Item aberto em R8 | Classificação R9 | Resultado |
| --- | --- | --- |
| Campos e versões de entrada ligados ao raster | UNCHANGED | Campos candidatos acrescentados; vínculo exato ausente |
| Ausência de reprocessamento vertical ou operação documentada | UNCHANGED | Nenhuma prova pública localizada |
| Notas de recorte Norte e codificação de declividade | UNCHANGED | Persistem no snapshot atual |
| Unidade radiométrica genérica do WCS versus metros do catálogo | UNCHANGED | R8 preservado; sem nova confirmação da entrega |
| Build MAPGEO2010, ajuste, tipo de altura, época e maré | UNCHANGED | Não resolvidos para o raster |
| Operação 3D SIRGAS2000 ↔ WGS84 aceita | UNCHANGED | Bloqueio independente preservado |
| Conhecimento do catálogo das fontes candidatas | PARTIALLY_RESOLVED | UUIDs das curvas, terminologia e campo cota dos pontos; sem ganho de grau |

**Elo ausente:** nenhum artefato público autoritativo inspecionado estabelece
se os valores Z do recurso GeoBases `9b67cc00-bf3d-4b12-b2ed-153fd919fd5d`
preservam a referência MAPES Imbituba/MAPGEO2010 ou sofreram transformação
vertical posterior durante a geração do raster de 5 m.

As perguntas sobre uso direto dos Z das curvas e dos pontos, preservação,
transformação aplicada em 2026, datum, superfície, tipo de altura, realização
e modelo permanecem **UNRESOLVED**. Nenhum dos sistemas candidatos
MAPGEO2015, REALT-2018, hgeoHNOR2020, EGM96, EGM2008 ou alturas elipsoidais
foi atribuído ao raster por inferência. Também não foi atribuída a ele a
referência Imbituba/MAPGEO2010 do levantamento.

`NEXT_STAGE = S02_I16A_M3_TARGET_SOURCE_STRATEGY_DECISION`, inteiramente
interno. R9 encerra sem executar esse redesenho. L3 continuaria distinto de
V3; os modelos autenticados e os oito testes de domínio R8 ficam preservados,
assim como a necessidade da ponte 3D e das convenções restantes.

## Artefatos e verificação

Diretório selado:
`outputs/diagnostics/S02-I16A-M3-R9-geobases-public-vertical-lineage-evidence/run01/`.

- `geobases_vertical_lineage_public_evidence.json`;
- `geobases_5m_source_vertical_lineage.json`;
- `geobases_5m_processing_artifact_audit.json`;
- `geobases_mapes_altimetric_source_audit.json`;
- `decision.json` e `result_manifest.json`.

Os snapshots públicos e o recibo de aquisição estão em
`D:/teste_fathom_SR/S02-I16A-M3-R9/`, fora do Git. O manifest determinístico
é calculado sobre os artefatos, a decisão sem hash autorreferente e os
recibos dos insumos congelados, incluindo mtime. Seu SHA-256 é:

`M3_GEOBASES_PUBLIC_VERTICAL_LINEAGE_RESULT_SHA256 = ee83209d62aabbab1d0a0172802f47514bf26384bac6175f27e5104841ca3d16`.

```powershell
.venv/Scripts/python.exe -B scripts/resolve_sr_m3_geobases_public_vertical_lineage.py --verify
```

Recibo: `VERIFY_STATUS=PASS`, `READ_ONLY=true`, seis artefatos selados,
84 entradas autenticadas, preservação de hash, tamanho e mtime, zero contato.
O verificador não faz rede nem escreve arquivos; reconstitui os quatro
artefatos e a decisão a partir dos snapshots. O teste de isolamento bloqueia
socket, urlopen e métodos de escrita, além de comparar recibos antes/depois.

Validação: **32 testes R9 passaram**. A execução ampliada de R9/R8/R7/R6/R5,
migração R4, autenticação R3 e isolamento R2 teve **167 passes e 13 guardas
históricas de HEAD**. Todas as 13 interrupções foram `WRONG_HEAD`; o teste
R2 que encapsula o CLI retorna `CalledProcessError`, cujo stderr foi
confirmado separadamente como `M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`.
Não foram alteradas nem contornadas essas guardas. Ruff, format --check e
git diff --check passaram.

Permanecem zero: download do alvo, download/extração FABDEM, Sentinel,
leituras PEC/I15/M3_CONFIRM, comparação de alturas, forwards, treinamento e
passos de otimizador científico. PEC segue cego, I15 fechado, corpus/T10/B10
não materializados, R_target não calculado, normalização e TARGET_SCALE não
computados; produção sem alteração e implantação FABDEM sem aprovação.
