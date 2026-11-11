# S02-I16A-M3-R10 — Decisão interna da estratégia de fontes-alvo

**`M3_R10_STATUS = PASS_PRIMARY_TARGET_ROUTE_SELECTED`**

- **PRIMARY_ROUTE:** `GEOSAMPA_MDT`; família congelada **`GEOSAMPA_MDT_2020`**.
- **CONTINGENCY_ROUTE:** `NONE` (`null` no JSON).
- **WHY PRIMARY WON:** evidência municipal específica de MDT entregue, resolução
  explícita, referência vertical documentada, licença de dados e articulação
  pública; catálogo Sentinel favorável e nenhum novo ZIP FABDEM necessário.
- **WHY GEOBASES WAS NOT RESELECTED:** a evidência pública específica do recurso
  Sul está esgotada em **L2/V0** sob R9, com EGM2008 `PARTIAL`; não houve busca
  GeoBases adicional nem evidência nova que altere essa situação.
- **FIRST ELIGIBLE GROUP EXPECTATION:** **HIGH**, qualitativo e condicionado à
  qualificação. O número atual de grupos elegíveis continua **zero**.
- **NEXT_STAGE:** `S02_I16A_M3_GEOSAMPA_TARGET_QUALIFICATION`.

A decisão seleciona a próxima execução; não declara o alvo qualificado.
R10 encerra antes da aquisição de terreno ou da execução dessa qualificação.

## Baseline e contratos preservados

**FACT:** branch `feature/hydrology-sr-v1.1`, árvore inicialmente limpa,
HEAD e referência local `origin/feature/hydrology-sr-v1.1` iguais a
`5dc9bbdb000130b0e341349ed90372a05d34aa72`. Não houve fetch, commit ou push.
Não se afirma uma consulta ao estado corrente do servidor Git.

| Entrada | Estado autenticado | SHA-256 |
| --- | --- | --- |
| R0 | PASS_DESIGN_ONLY | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| R3 | PASS_AUTHENTICATED_RESEARCH_BASE | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |
| Contrato R4 | FABDEM_V1_2, EGM2008, meters, DEPLOYMENT_INPUT_MATCH=false | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| R5 | BLOCKED_MULTIPLE_CONSTRAINTS; zero grupos elegíveis | `ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21` |
| R6 | BLOCKED_MULTIPLE_CONSTRAINTS; zero grupos elegíveis | `6e38e28c166bb685720936e2be5f095b85e278dc904c7f7792fd1d56bfa21916` |
| R7 | PASS_CONDITIONAL_EXPANSION_DESIGN | `3d2b74d97277717c6b0b9e41c0a4a49b1a59c8baef9874471055a8beae33513b` |
| R8 | BLOCKED_SOURCE_VERTICAL_LINEAGE | `a22485829ad805a570de6271735c527afa0b062b4402558cc0992b55ad39e4da` |
| R9 | BLOCKED_PUBLIC_EVIDENCE_INSUFFICIENT | `ee83209d62aabbab1d0a0172802f47514bf26384bac6175f27e5104841ca3d16` |

O hash R9 foi lido de seu `decision.json` e confrontado com o manifest.
Foram autenticados os quatro artefatos R9 e a sua cadeia pertinente de
documentos/contratos. O cenário R7 segue `E2_GEOBASES_ES_TARGETED`, alias
`E2_GEOBASES_ES_SUL`, oito núcleos e um grupo apenas prospectivo. Os arquivos
de terreno e checkpoints excluídos da leitura científica em R9 continuam
opacos; seus recibos históricos são preservados sem leitura de pixels.

**FACT — R0 exato:** a independência de fonte exige:

> Reject Fathom derivatives or targets known to share elevation source lineage
> with deployment Fathom in the overlap. Record and qualify lineage explicitly.

A unidade de split permanece `geographic source groups assigned before patch
creation`. R0 determina agrupar aquisições sobrepostas antes da atribuição
dos splits e excluir sobreposição de polígonos e das janelas contribuintes
da base, incluindo estênceis e halos. O buffer geográfico de 2,24 km não
substitui esses testes. A migração R4 preserva esses cuidados com FABDEM V1-2.

**O contrato R0 exige 2 grupos TRAIN, 6 DEV e 2 M3_CONFIRM**, além de pelo
menos oito blocos em cada um dos splits DEV e CONFIRM. Três papéis de split
não significam apenas três grupos. O inventário conserva o texto exato de
independência, unidade, recibos e verificações de vazamento. Um primeiro
grupo é avanço necessário, mas não atende sozinho ao corpus final.

## Critérios e matriz estratégica

A triagem usa somente C1–C13: autoridade, terreno, resolução, área, acesso,
licença, referência vertical, caminho EGM2008, FABDEM, Sentinel, independência,
custo e completude da evidência. Não foram usados RMSE, bias, correlação,
aparência do relevo, desempenho de modelo ou desempenho hidrológico.

Os hard gates precedem o ranking: produto não terreno, resolução superior
a 10 m, licença incompatível, área insuficiente, proveniência não oficial
ou dependência comprovada de interação proibida excluem a rota. Incerteza
documental é registrada separadamente de incompatibilidade comprovada.

| Strategy | Authority | Terrain semantics | Resolution | Area | Access | License | Vertical reference | EGM2008 path | FABDEM cost | Sentinel feasibility | Hard blocker | Prior attempts | First-group potential | Three-group value | Rank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S0 GEOBASES_DEFERRED | IEMA/GeoBases | MDT | 5 m | Grande; R7 oito núcleos | Público | Public Domain | L2/V0; evidência específica esgotada em R9 | PARTIAL, linhagem bloqueada | Zero novo ZIP | Catálogo R7 favorável; pixels não medidos | Exclusão estratégica R9 inalterada | R6–R9 | LOW | Uma família prospectiva | DEFERRED |
| S1 GEOSAMPA_MDT, 2020 | PMSP/SMUL/Fazenda | MDT de terreno entregue, distinto de MDS/MDSN | 0,50 m | Municipal; capacidade geométrica suficiente | Download municipal documentado; objeto exato pendente | CC BY-SA 4.0, obrigações registradas | Imbituba no atestado do MDT | KNOWN_OTHER_RESOLVABLE em pré-screen; operação final pendente | Um tile; zero novo ZIP/byte | Catálogo R7 favorável no núcleo fixado | Nenhum comprovado; seis conjuntos de pendências | R6/R7, metadados | HIGH, condicional | Uma aquisição/família; independência geográfica futura a demonstrar | **1** |
| S2 PE3D | Governo PE/SRHS/APAC | Contexto oficial MDT; produto exato/classificação pendentes | Escala 1:5000 não é pixel; contexto Recife 1 m não autentica a entrega | Programa estadual | Portal exige cadastro/login; serviço exige token | Gratuidade, reuso não comprovado | PUBLIC_METADATA_INSUFFICIENT | Referência exata pendente | Um tile; um ZIP, 692.517.452 bytes | FAILED_CATALOG na janela R7 | Caminhos de entrega identificados exigem autenticação; alternativa anônima não identificada | R6/R7 | LOW | Outra família possível apenas se evidência pública melhorar | NÃO ADMITIDA |
| S3 SIGSC_SANTA_CATARINA | Governo SC/SIGSC | MDT oficial | Classe 1 m | Grande domínio nominal; entrega não autenticada integralmente | Seletores oficiais autenticados | Reuso pendente | Imbituba no projeto; realização do raster pendente | Sem operação final autenticada | Base R3 disponível | Probes anteriores 100% FABDEM/100% Sentinel | Entrega atual exige autenticação; licença e referência da entrega também pendentes | R5–R7 | LOW | Família potencial; não elegível atualmente | DEFERRED |
| S4 PUBLIC_SOURCE_S4 | Não aberta | Não avaliado | Não avaliado | Não avaliada | Não avaliado | Não avaliada | Não avaliada | Não avaliado | Não avaliado | Não avaliado | Condição para abrir S4 não satisfeita | Nenhuma nova | LOW | Não investigada | NOT_OPENED |
| S5 VERTICAL_DATUM_INVARIANT_REDESIGN | Desenho interno | Não é uma fonte | Não se aplica | Não se aplica | Não se aplica | Não se aplica | Exige bloqueio sistêmico | Exigiria desenho científico separado | Sem execução | Sem execução | Trigger não satisfeito | Nenhum redesenho executado | LOW | Não substitui qualificação de dados | NOT_TRIGGERED |

PE3D não é declarado impossível como família: seus caminhos de entrega
identificados são incompatíveis com a execução anônima atual. A existência
de outra entrega pública permanece **UNRESOLVED**. Nenhum login ou cadastro
foi tentado. Isso também explica a ausência de contingência nomeada: não há
segunda rota concreta admitida para execução sob as restrições atuais.

Os escores são ordinais: 0 bloqueado/ausente, 1 fraco, 2 promissor com
pendências, 3 forte/autenticado no nível de metadados. Não são probabilidades.

| Strategy | Provenance | Terrain | Resolution | Area | Access | License | Vertical | EGM2008 | FABDEM | Sentinel | Independence | Completeness |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S0 | 3 | 3 | 3 | 3 | 3 | 3 | 0 | 1 | 3 | 3 | 2 | 2 |
| S1 | 3 | 3 | 3 | 3 | 2 | 3 | 2 | 2 | 3 | 3 | 2 | 2 |
| S2 | 3 | 2 | 1 | 3 | 1 | 1 | 0 | 1 | 2 | 0 | 2 | 1 |
| S3 | 3 | 3 | 3 | 3 | 1 | 1 | 0 | 1 | 3 | 3 | 2 | 1 |
| S4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| S5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

S4/S5 têm zeros de não aplicabilidade/ausência de investigação; não são
pontuados como fontes empiricamente inferiores. A seleção não soma colunas.
A ordem é resolubilidade vertical/proveniência, terreno, área, licença,
FABDEM, Sentinel, independência e custo. Os campos de cada linha e os
pré-screens documentam a base e o limite de cada julgamento. A exclusão R9
impede que GeoBases vença com pontuação alta nos demais critérios.

## GeoSampa: 2017, 2020 e os produtos de superfície

**FACT:** o registro municipal 2017 é
`6f659d23-762a-4e16-9506-e0bd4f535417`, **Nuvem de pontos MDT 2017**.
Seu resumo registra LiDAR municipal, densidade 5–30 pontos/m², resolução
de 0,50 m, terreno separado da superfície e PEC-PCD Classe A.
[Registro oficial 2017](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/resources/datasets/6f659d23-762a-4e16-9506-e0bd4f535417).

**FACT:** o anúncio municipal situa o voo entre maio e julho de 2017 e
descreve download LAZ pelo portal, na opção MDT. Não é evidência de um
GeoTIFF 2017 específico. [Instruções municipais 2017](https://prefeitura.sp.gov.br/noticia/sao-paulo-oferece-imagens-feitas-a-laser-do-territorio-da-cidade).

**FACT, com limite:** o termo de referência, p. 18, exige Imbituba após o
processamento; p. 24 contempla modelo municipal de diferenças geoidais;
pp. 29–30 tratam da geração e articulação do terreno. Trata-se de
especificação, sem prova da realização de cada entrega. Além disso, o
`LI_Lineage` do registro MDT 2017 descreve alturas de objetos por MDS−MDT,
em tensão com seu título/resumo. Essa anomalia impede tratar o registro
inteiro como prova inequívoca de um arquivo de terreno. O status 2017 é
`KNOWN_OTHER_UNRESOLVED`; não se transferiu a ele a evidência de 2020.

**FACT:** o registro `9214d12b-6439-49b5-9e29-e17271b57c78` é a
**articulação MDT/MDS 2020**, e não o raster. O atestado municipal associado
ao registro técnico `892c862e-f564-4b1c-a3d0-9d28052e5d58` descreve, nas
pp. 3–4, a entrega LiDAR e o MDT GeoTIFF de terreno, com referência Imbituba;
o processamento da nuvem é associado a MAPGEO2015. A p. 4 especifica
0,50 m, 32 bits, terreno classificado e área de projeto de 1.544 km².
[Articulação oficial 2020](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/resources/datasets/9214d12b-6439-49b5-9e29-e17271b57c78)
e [atestado público](https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/api/records/892c862e-f564-4b1c-a3d0-9d28052e5d58/attachments/voo2020_ATESTADO-T%C3%89CNICO_PMSP.pdf).

O documento distingue MDT, MDS e MDSN. A família escolhida é somente o
**MDT 2020**, sem alturas normalizadas de objetos. A notícia municipal
confirma opções separadas de download dos produtos de 2020 para a cidade.
[Disponibilidade municipal 2020](https://prefeitura.sp.gov.br/w/noticia/portal-geosampa-ganha-camadas-sobre-patrimonio-ambiental-e-melhoramentos-viarios).

**INFERENCE limitada de viabilidade:** `KNOWN_OTHER_RESOLVABLE` indica um
caminho geodésico plausível a qualificar, não uma transformação aceita.
Altura exata, realização, convenção de maré, incerteza, vínculo aos arquivos,
modelo e operação EGM2008 ainda devem ser autenticados. A grade MAPGEO2010
de R8 não pode ser aplicada automaticamente à família 2020/MAPGEO2015.

**FACT:** a licença municipal é de **dados**, CC BY-SA **4.0**, tratada no
SEI 6066.2020/0003044-4. O pré-screen registra atribuição, aviso de licença
e share-alike aplicável a dados adaptados. O vínculo aos arquivos e a
interpretação da pilha/pesos permanecem separados da autorização de uso
científico dos dados. [Licença oficial dos dados GeoSampa](https://prefeitura.sp.gov.br/web/licenciamento/w/licen%C3%A7a-para-uso-de-dados-do-geosampa).

**UNRESOLVED:** a identidade dos objetos estáticos de terreno ainda não foi
verificada. A página pública do aplicativo respondeu HTTP 200 com uma
interposição JavaScript/segurança, que não foi contornada. O catálogo,
CSW, anexos técnicos e WFS foram acessados anonimamente. As instruções
municipais não exigem login para esse fluxo; isso não substitui testar a
entrega específica na próxima etapa.

## Janela e custo mínimo, exclusivamente por geometria

O pré-screen recuperou 650 polígonos de articulação de 2020, completos no
recorte limitado, pelo WFS oficial `geoportal:quadricula_folha_mdt_mds_2020`.
Foram considerados os núcleos canônicos de 6.400 m inteiramente contidos
no município e na união das folhas, com buffer de 2.240 m. A ordenação foi
pela lista lexicográfica dos códigos de articulação, depois afastamento da
borda e XY. Usou-se tolerância geométrica de 1 cm para unir bordas numéricas
das folhas; isso não preenche máscaras de dados nem lacunas de terreno.

| Item | GeoSampa, principal | PE3D, comparador geométrico R7 |
| --- | --- | --- |
| CRS da janela | EPSG:31983 | EPSG:31985 |
| Origem do núcleo | 326400, 7392000 m | 211200, 9120000 m |
| Núcleo | 326400,7392000 até 332800,7398400 m | Um núcleo R0 |
| Área antes do buffer | **40,96 km²** | **40,96 km²** |
| Suporte GeoSampa | 324160,7389760 até 335040,7400640 m | Buffer herdado de 2.240 m |
| Folhas GeoSampa que intersectam o suporte | 409 códigos, de 3311-132 a 3445-344; lista completa no JSON | Produto exato não autenticado |
| Tile FABDEM V1-2 necessário | **S024W047** | **S008W036** |
| ZIP regional | S30W050-S20W040_FABDEM_V1-2.zip | S10W040-N00W030_FABDEM_V1-2.zip |
| Tamanho publicado do ZIP | 1.097.127.704 bytes | 692.517.452 bytes |
| ZIP novo necessário | **0**; ZIP autenticado em R3 | **1** |
| Bytes novos de rede FABDEM | **0** | **692.517.452** |
| Extração de tile futura | Uma; não realizada em R10 | Uma, após aquisição/qualificação futura |
| Sentinel | Catálogo R7 favorável no mesmo núcleo | FAILED_CATALOG na janela R7 |

Índice e tamanhos são os oficiais FABDEM V1-2 autenticados em R3, sem nova
versão ou download. A janela GeoSampa tem interseção geométrica nula com
a base atual R3 e com a janela prospectiva GeoBases R7; o tile novo está
contido em arquivo regional já adquirido. Não foi reprocessado esse ZIP.

O município IBGE preservado no contrato R7 admite **15 núcleos completos**
na malha canônica, **quatro** quando se exige o buffer completo. São
estimativas geométricas, não 15/quatro grupos elegíveis. Sua área aproximada
de 1.521,17 km² usa um limite administrativo diferente do valor nominal de
projeto do atestado. O recorte de articulação R10 admite dois núcleos com
buffer; apenas um foi fixado. Máscaras, água, cobertura real e independência
continuam sem avaliação científica.

O catálogo Sentinel é reutilizado do selo R7 para a mesma área física:
agosto de 2026, nuvens até 30%, lista ordenada por núcleo. Não houve nova
consulta Sentinel nem leitura de pixels. A validade conjunta real das
quatro bandas continua `null`; o gate futuro permanece **≥95%**, com as
regras determinísticas de R0, sem mosaico ou escolha por desempenho.

**INFERENCE de custo:** GeoSampa evita nova transferência regional FABDEM,
mas não custo zero de qualificação. Restam seis conjuntos de pendências:
arquivos/versionamento, referência/operação vertical, máscaras/cobertura,
suporte FABDEM, validade Sentinel e independência/vazamento. Bytes de terreno
GeoSampa ainda são desconhecidos. O esforço foi classificado moderado.

## PE3D, SIGSC e S5

**FACT:** a SRHS documenta PE3D estadual, ortofotos e perfilamento laser,
início em 2014 e lançamento em 2016, escala 1:5.000 e 1:1.000 em 17 cidades.
Também documenta gratuidade e criação de cadastro/login.
[Programa oficial](https://srhs.pe.gov.br/programas-acoes/pe3d)
e [anúncio de acesso digital](https://srhs.pe.gov.br/mais/noticias/pe3d-mapeamento-digital-de-todo-o-territorio-do-estado-esta-agora-disponivel-e-com-acesso-livre-na-internet).

**UNRESOLVED:** escala não fornece pixel. O contexto oficial de uso de MDT
PE3D de 1 m no Recife, já registrado em R7, não autentica resolução,
classificação, datum, licença ou identidade da entrega exata desta janela.
O [serviço APAC MDTPE3D](https://geoportal.apac.pe.gov.br/server/rest/services/MDTPE3D/ImageServer?f=pjson)
retornou erro 499, `Token Required`. A página inicial não ficou acessível no
probe; não foi criada conta. As páginas óbvias de programa/notícia não
ofereceram documento técnico público que resolvesse referência vertical ou
licença de reuso. O pré-screen encerrou nesse ponto, sem busca aprofundada.

**FACT, herdado de R6:** SIGSC conserva proveniência estadual de terreno,
classe de 1 m e probes anteriores favoráveis, inclusive 100% de suporte
FABDEM e Sentinel nos exemplos avaliados. Conserva também as pendências de
realização vertical da entrega, licença de treinamento/reuso, seletores
autenticados e cobertura efetiva não autenticada. Não houve nova busca SC.

**S5 = NOT_TRIGGERED.** O teste exige ao menos três famílias independentes
fortes em terreno, resolução, área e acesso/licença plausíveis, bloqueadas
principalmente por referência vertical. Apenas GeoBases entra nesse
conjunto sob a evidência atual. SIGSC também falha em entrega/licença;
PE3D tem produto, resolução, entrega e licença abertos; GeoSampa tem um
caminho documental vertical ainda promissor. Não se transforma insuficiência
multidimensional em prova de bloqueio vertical sistêmico.

## Próxima execução e limites

`S02_I16A_M3_GEOSAMPA_TARGET_QUALIFICATION` deverá passar todos estes gates:

1. Autenticar os arquivos e a versão **MDT 2020**, articulação e identidade;
   rejeitar MDS/MDSN ou alturas de objetos.
2. Vincular a licença aos dados e registrar atribuição/share-alike.
3. Autenticar referência nativa, tipo de altura, realização/maré, incerteza
   e operação determinística EGM2008 antes de construir T10.
4. Preservar o núcleo congelado e seu suporte; medir cobertura efetiva,
   NoData e máscaras da entrega sem selecionar área por resíduos.
5. Autenticar e extrair S024W047 do ZIP R3, preservando os tiles atuais e
   a versão V1-2; medir suporte real da base.
6. Aplicar a seleção Sentinel R0 e exigir validade conjunta real ≥95%.
7. Qualificar linhagem independente e vazamento, polígonos e halos. O
   primeiro grupo só existe como elegível depois de todos os gates passarem.
8. Preservar integralmente os mínimos 2/6/2 grupos e oito blocos DEV/CONFIRM;
   falhar fechado em requisitos obrigatórios sem suporte.

Roadmap não vinculante: primeiro um grupo GeoSampa; futuras famílias PE3D
ou SIGSC só se evidência pública resolver seus bloqueios. Geografias
adicionais e aquisições distintas não são independentes por presunção.
2017 e 2020 sobrepostos devem ser agrupados antes dos splits. Não foi
atribuído nenhum grupo a TRAIN/DEV/CONFIRM nem iniciado outro ciclo de busca.

## Artefatos, hash e validação

Saída: `outputs/diagnostics/S02-I16A-M3-R10-target-source-strategy-decision/run01/`:

- `m3_target_source_strategy_inventory.json`;
- `m3_target_source_strategy_matrix.json`;
- `geosampa_strategy_prescreen.json`;
- `pe3d_strategy_prescreen.json`;
- `decision.json` e `result_manifest.json`.

Os 18 probes públicos (16 respostas HTTP 200, incluindo payloads de acesso
restrito/interposição, e duas falhas de transporte) estão em
`D:/teste_fathom_SR/S02-I16A-M3-R10/public_metadata/`. O recibo registra
autoridade, URL/final URL, propósito, status, tamanho, SHA-256 e mtime.
Nenhuma rota `/intranet/` foi requisitada, mesmo quando constava em links
dos metadados. A extração local autenticada dos PDFs está em `inputs/pdf_text.json`
no diretório diagnóstico; as páginas 3–4 do atestado foram renderizadas e
inspecionadas. Os originais permanecem intactos.

| Artefato público principal | Bytes | SHA-256 |
| --- | --- | --- |
| Termo 2017 | 738744 | `d42408ff6920d64c36928e7abcddbfb6c19bc1736e3ed28b7fb06425ccbb2f3b` |
| Atestado 2020 | 745684 | `f8ad51889e2142391aea7755d1e1b6757868240ee63ec93597ff09a6071006a9` |
| Licença de dados | 175065 | `c4a1996ad2bac401d27b521693d257c35008b0bff834dd864a8518cf5d943939` |
| Articulação limitada 2020 | 338225 | `751dd5c79030c13ec46e433a44f42b3e1a84e99f4f1519d8771128fd13b575a6` |

`M3_TARGET_SOURCE_STRATEGY_DECISION_RESULT_SHA256 = 7b1fefff6ef6284537b34e21ab69b55f03ff98f34d526ff5d43fbf8fe4e4e943`.

O hash é o SHA-256 do manifest canônico, sem autorreferência; ele vincula
os quatro artefatos, a decisão e os recibos dos insumos congelados.

```powershell
.venv/Scripts/python.exe scripts/decide_sr_m3_target_source_strategy.py --verify
```

Recibo: **VERIFY_STATUS=PASS**, **READ_ONLY=true**, **seis artefatos selados**,
**110 entradas autenticadas**, hash/tamanho/mtime preservados. O verificador
reconstitui geometria, pré-screens, matriz e decisão offline. Seus contadores
de rede, downloads, logins, criação de conta e mutações são zero.

**34 testes R10 passaram.** A suíte ampliada R10/R9/R8/R7/R6/R5/R4/R3 e
isolamento R2 teve **199 passes e 15 guardas históricas de HEAD**. As
interrupções são `WRONG_HEAD`; o wrapper CLI R2 retorna `CalledProcessError`
e seu stderr foi confirmado como `M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: WRONG_HEAD`.
As guardas antigas foram preservadas. Ruff, format --check e git diff --check
passaram.

Não houve aquisição de terreno, novo ZIP ou extração FABDEM, pixels Sentinel,
comparação de alturas, T10/B10/R_target, patches, normalização, TARGET_SCALE,
forward, treinamento ou passos de otimizador. PEC permanece cego, I15
fechado e M3_CONFIRM sem leitura científica. Contato externo, mensagens e
pedidos preparados são zero. Produção e autorização de implantação FABDEM
permanecem inalteradas.
