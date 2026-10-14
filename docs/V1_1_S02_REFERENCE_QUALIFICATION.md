# S02-I02 — Qualificação de referência independente e corpus DEV/EVAL

Data: 2026-10-14, America/Sao_Paulo. Entrega para revisão; sem commit/push.

## 1. Objetivo e decisão

Qualificar o sistema de medição antes de qualquer melhoria do SR. O resultado
é negativo **para uso avaliativo atual**, apesar de terem sido encontrados
levantamentos promissores. Não significa que inexista LiDAR ou DTM na região.

```text
REFERENCE_QUALIFICATION = NOT_AVAILABLE_OR_NOT_QUALIFIABLE
EVALUATION_CORPUS = INSUFFICIENT
GATE_C = NOT_ASSESSABLE
MINIMUM_DETECTABLE_EFFECT = NOT_CALIBRATABLE_YET
```

Nenhum candidato recuperado tem conjuntamente datum vertical comum resolvido,
independência demonstrada, semântica/suporte validados, qualidade caracterizada
e condições de uso estabelecidas. Não foi defensável executar piloto
altimétrico, criar split ou iniciar treino. Permanecem encerradas a S01 e a
forense histórica: `historical_lineage=NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE`,
`HISTORICAL_FORENSICS_GATE=PASS`. Não se repetiu investigação histórica.

## 2. Baseline e preservação — os dois SHAs

| Item | Valor preservado |
|---|---|
| Branch | feature/hydrology-sr-v1.1 |
| HEAD documental e origin/feature local | 9e7723cf7c9fa5e6bffde4b8592f98700a2b6111 |
| SR_BASELINE_S02_V1, pipeline SHA | a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4 |
| main e v1.0.0^{} | dd292f0060d234f19fc1a9ac9302231aac763d01 |
| Checkpoint SHA256 | 47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd |
| Relatório S02-I01 SHA256 | 8e612ea4a42a30cf104eb5879972ba9bf74e750554ddb861c87b70d0c9164c79 |
| Script S02-I01 SHA256 | 2a2c518d4b7fd1574a1a40139aa4242e8c6573ff0a504b24c9a7def6e4c5e693 |

`manifest_before.json` foi gravado às 2026-10-14T13:32:00.368622Z, antes da
descoberta de referências ou acesso externo. Registra git status inicial
limpo, refs e hashes de **2.033 arquivos protegidos**: todos os rastreados,
checkpoint, S01 e todos os diretórios S02-I01, incluindo tentativas/auxiliares.
Não houve fetch; `origin` designa a referência local. O diff entre os dois
commits não altera `src`/`models`; o commit documental não redefine a baseline.

O pipeline não foi executado. Os números SR da I01 não foram recalculados ou
substituídos. Neste trabalho somente foram lidos os manifestos, geometrias,+metadados e o source para caracterização espacial; nenhuma candidata SR existe.

## 3. Footprint real

`study_area.json` deriva os limites dos grids **efetivos**, não dos nomes de
arquivo nem apenas dos pedidos de bbox. Contém geometrias e bounds integrais
em EPSG:3857/4326 por ROI, união sem duplicar overlaps e envelope do source.
Transformação horizontal: inversa declarada de EPSG:3857 para WGS84, always_xy,
PROJ/pyproj registrados; densificação de 1.000 unidades projetadas antes de
calcular área geodésica no elipsoide WGS84. Não transforma alturas.

- Source: longitude [−51.000139, −48.000021], latitude [−27.999987, −25.999861].
- Envelope source: aproximadamente **65.990,199 km²**, incluindo qualquer água
  ou área fora da validade que esteja dentro do retângulo; não é área terrestre.
- União efetiva das nove ROIs: aproximadamente **72,474706 km²**; o controle
  multichunk contém a seleção moderate e os controles sul se sobrepõem.
- Nenhuma área terrestre/oceânica foi estimada sem máscara apropriada.

| ROI | Bounds EPSG:3857 [xmin,ymin,xmax,ymax] | Bounds EPSG:4326 [lonmin,latmin,lonmax,latmax] |
|---|---|---|
| ocean_core | -5357319.49, -3037633.74, -5354739.49, -3035053.74 | -48.125620, -26.310862, -48.102443, -26.290085 |
| flat_land | -5417539.49, -3011823.74, -5414959.49, -3009243.74 | -48.666585, -26.102840, -48.643409, -26.082026 |
| moderate_slope | -5555239.49, -3115103.74, -5552659.49, -3112523.74 | -49.903565, -26.933002, -49.880389, -26.912338 |
| steep_rough | -5486409.49, -3235573.74, -5483819.49, -3232993.74 | -49.285255, -27.893663, -49.261989, -27.873177 |
| valley_like | -5426149.49, -3149523.74, -5423569.49, -3146943.74 | -48.743930, -27.208328, -48.720754, -27.187714 |
| historical_positive_extreme | -5399479.49, -3224043.74, -5396899.49, -3221463.74 | -48.504350, -27.802082, -48.481173, -27.781579 |
| historical_south_edge_interior | -5500539.49, -3248943.74, -5497959.49, -3247653.74 | -49.412187, -27.999762, -49.389010, -27.989529 |
| historical_south_edge_boundary | -5500539.49, -3248973.74, -5497959.49, -3246393.74 | -49.412187, -28.000000, -49.389010, -27.979534 |
| multichunk_control | -5564003.99, -3115109.91, -5543943.99, -3112529.91 | -49.982298, -26.933052, -49.802096, -26.912387 |

O suplemento `footprint_overlays.json` utiliza as malhas estaduais oficiais
do [IBGE, UF 42](https://servicodados.ibge.gov.br/api/v3/malhas/estados/42?formato=application/vnd.geo%2Bjson&qualidade=minima)
e [UF 41](https://servicodados.ibge.gov.br/api/v3/malhas/estados/41?formato=application/vnd.geo%2Bjson&qualidade=minima),
armazenadas com hashes. As interseções situam o envelope source no contexto
de Santa Catarina e Paraná; a união de ROIs intersecta o polígono catarinense.
São malhas **qualidade mínima**, inadequadas para delimitar costa, pequenas
ilhas, água ou jurisdição marítima das ROIs oceânicas. Não se atribuem municípios.
Os nomes Garopaba e São Bento do Sul abaixo identificam produtos dos provedores,
não uma inferência de município para cada ROI.

## 4. Inventário local primeiro

A revisão local terminou antes da primeira busca web. Os sete roots conhecidos
da I08 foram percorridos novamente: workspace; D:/teste_fathom_SR;
D:/fabdem_saas/fabdem; checkout D:/fabdem_saas/fabdem_sr_10m_saas_webservice-main;
D:/var; checkout Asimov/GitHub/dem_superresolution; e Documentos/fathomdem_teste.
Dependências, objetos Git e os próprios outputs I02 foram excluídos.

Foram examinados **710 datasets**, com SHA256 calculado novamente, incluindo
rasters e extensões de nuvem/pontos/vetores, e **12 candidatos de metadados** por
nome, além dos sidecars associados. Resultado: **zero LAS/LAZ/COPC-LAZ e zero
LOCAL_CANDIDATE qualificável**. Os 710 estão registrados como
`REJECTED_LOCAL_REFERENCE`, com razão por arquivo. Fixtures sintéticas,
derivados de drenagem, outputs SR, interpolação e source não foram promovidos.

`local_reference_candidates.json` registra path/hash, CRS/WKT, datum horizontal
quando declarado, resolução nas unidades do CRS, transform, bounds, shape,+dtype/nodata/scales/offsets/tags e sidecars. Datum/unidade vertical, época,
semântica ground e incerteza não comprovados ficam null/UNKNOWN. Resolução
em graus de um FABDEM não foi interpretada como resolução métrica submétrica.
Pontos ou arquivos chamados MDT não adquirem independência pelo filename.

## 5. Busca externa: escopo e evidência

Busca limitada ao footprint e a caminhos científicos razoáveis: SIGSC/órgãos
estaduais, portal municipal, OpenTopography com identificação do levantamento
original, IBGE e NASA/NSIDC. Documentação original Fathom/FABDEM foi consultada
somente para avaliar dependências e datums declarados, sem atribuir identidade
ao mosaico local por semelhança de nome.

Metadados e footprints públicos foram persistidos em `metadata/`, com URLs,
horários, headers, hashes e limites de resposta nos registros `downloads*.json`.
O cache `web_retrievals.json` preserva buscas/leitura documental. Não se usou
agregador como prova final de licença/proveniência quando a fonte original
estava disponível. Não houve contato/envio de mensagem a provedores.

A busca parou após avaliar os levantamentos prioritários e rotas pontuais/
orbitais, porque permanecem bloqueios fundamentais do par referência–baseline.
Não se prolongou a procura por produtos alternativos para contornar esses bloqueios.

## 6. Candidatos encontrados e hierarquia

| ID | Fonte / modalidade | Hierarquia potencial | Resultado para uso atual |
|---|---|---|---|
| EXT_SIGSC_MDT_2010_2012 | DTM oficial fotogramétrico | TIER_2 se completar qualificação | REJECTED |
| EXT_DUNES_BRA_2010 | LiDAR aerotransportado, ground classificado | TIER_1 se datum/qualidade/licença/independência confirmados | REJECTED |
| EXT_SBS_MDT_SERVICE | Serviço municipal rotulado MDT | indeterminada sem especificação de aquisição | REJECTED |
| EXT_IBGE_BDG_RN | Estações geodésicas / referências de nível | TIER_3 após qualificar estações e suporte | REJECTED |
| EXT_SIGSC_MDS | Modelo de superfície | REJECTED por semântica | REJECTED |
| EXT_GAROPABA_SFM_2019 | SfM-MVS explicitamente DSM, sem ground | REJECTED | REJECTED |
| EXT_GAROPABA_TLS_2019 | TLS voltado a DSM, sem ground validado | REJECTED | REJECTED |
| EXT_ICESAT2_ATL08 | Altimetria orbital por segmentos | TIER_4 | rejeitado para truth densa de 10 m |
| EXT_GEDI_L3 | Métricas orbitais agregadas | TIER_4 | rejeitado para truth densa de 10 m |

“Hierarquia potencial” não é classificação QUALIFIED. REJECTED significa
inapto para a avaliação pareada **agora**, não que o levantamento seja ruim
ou que nunca possa ser qualificado. Os critérios confirmados estão em
`reference_qualification.json`: false significa ausente/não confirmado ou
incompatível; não é automaticamente evidência de defeito físico no dataset.

## 7. Candidatos prioritários e motivos de rejeição

**SIGSC MDT.** A [ficha oficial, páginas 6–7](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf)
descreve DTM sem vegetação/edificações, fotogramétrico, grade de 1 m,
especificação altimétrica de 1 m, SIRGAS2000/UTM 22S e aquisição 2010–2012.
Declara acesso livre; não especifica datum vertical, estatística de precisão
ou termos completos de reutilização para este uso. Não se transforma a
especificação em RMSE observado nem acesso público em licença comercial.

O [WCS oficial DescribeCoverage](https://sigsc.sc.gov.br/sigserver/SIGSC/wcs?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=SIGSC__MDT-2012)
confirma offset vectors de 1 m, mas anuncia `GRAY_INDEX` com
`uom=W.m-2.Sr-1`, incompatível com altura. Não há nilValue/NoData declarado
nessa descrição. Isso pode ser erro de configuração de metadados; **não prova**
que os GeoTIFFs originais sejam radiância, mas impede assumir que a saída desse
serviço já é referência altimétrica autenticada. Não houve GetCoverage.

**DUNES_BRA.** O [catálogo original](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.032013.32722.1)
identifica USP/FAPESP e Geoid Laser Mapping, aquisição 2010-10-18, EPSG:32722,
altura declarada elipsoidal WGS84 e licença não informada. A ficha e o
[relatório LAS do distribuidor](https://cloud.sdsc.edu/v1/AUTH_opentopography/www/lasReports/DUNES_BRA.html)
confirmam classes/contagens e atributos. O relatório de levantamento vinculado
retornou 404; a incerteza absoluta não foi recuperada. O registro DOI DataCite
tem rightsList vazio, não resolvendo a licença. Uma indicação CC-BY em
agregador não supera a ausência na evidência primária.

O [footprint do catálogo](https://raw.githubusercontent.com/OpenTopography/Data_Catalog_Spatial_Boundaries/main/OpenTopography_Point_Cloud_Lidar/DUNES_BRA.geojson)
possui duas áreas separadas. Intersecção efetiva com o source: **1,073218 km²**;
intersecção com as nove ROIs: **zero**. O bbox conjunto inclui grande vazio e
não pode ser usado como cobertura. A porção disponível permitiria estudar um
novo site costeiro, não fabricar muitos sites independentes na mesma duna.

**GeoBensul.** O [serviço municipal MDT](https://geo.saobentodosul.sc.gov.br/server/rest/services/Hosted/MDT_S%C3%A3o_Bento_1m/MapServer?f=pjson)
apresenta Raster Layer em MapServer com capabilities `TilesOnly,Tilemap`,
sem descrição de levantamento e copyrightText vazio. EPSG:3857 é o CRS do
serviço; “1m” no nome não autentica resolução nativa, superfície ou acurácia.
Seu envelope intersecta aproximadamente 306,870151 km² do source e nenhuma
ROI atual, mas não é máscara de cobertura válida. A página de downloads não
autoriza datar o MDT pela ortofoto de 2022 listada ao lado.

**IBGE BDG.** A [documentação oficial](https://www.ibge.gov.br/geociencias/todos-os-produtos-geociencias/16327-banco-de-dados-geodesicos.html)
descreve estações materializadas por monumentos. Não se selecionou estação
com REG, incerteza, estabilidade e ligação monumento–terreno comprovados.
Uma altitude precisa no topo de um marco não é automaticamente altura do chão
ou média de uma célula SR. É rota futura de controle geodésico, não truth densa.

**DSM e orbitais.** [SfM Garopaba](https://portal.opentopography.org/dataspace/dataset?opentopoID=OTDS.072019.32722.1)
é explicitamente DSM e pontos classe 0; o
[TLS](https://portal.opentopography.org/dataspace/dataset?opentopoID=OTDS.102019.32722.1)
também não oferece ground autenticado e exibe conflito entre CRS 22S e 22N
embutido. Não se aplicou filtro para transformá-los em DTM.
[ATL08](https://gis.earthdata.nasa.gov/portal/rest/services/C3565574177-NSIDC_CPRD/beta_atl08_100m_land_segment_icesat2_v7/FeatureServer)
usa suporte ao longo da órbita de 100 m; [GEDI L3](https://doi.org/10.3334/ORNLDAAC/2525)
usa células de 1 km. São escalas/semânticas diferentes, sem truth densa
substituta de 10 m. Canopy não é terreno; nem todo produto “LiDAR” é TIER_1.

## 8. Proveniência e metadados

O registro completo é `external_reference_candidates.json`, com origem,
DOI/URLs, evidências locais, modalidade, época, CRS, datum/unidade declarados,
resolução/suporte, licença, lacunas e decisão por candidato.

As evidências digitais recebidas são autenticadas por SHA256. Metadados HTTP
gzip foram preservados nos bytes recebidos; o leitor os descomprime
explicitamente. O ISO XML DUNES não passou pelo parser XML estrito; não se
“corrigiu” silenciosamente seu conteúdo nem se usou o arquivo como prova de
datum. Catálogo, DOI e relatório de registro foram tratados separadamente.

O catálogo aponta o produtor do levantamento, em vez de atribuir a aquisição
ao agregador/distribuidor. Sem arquivos altimétricos aceitos,
`reference_manifest.json` contém lista de referências aceitas vazia e nenhum
hash de pixels/pontos de referência fictício.

## 9. Teste de independência

Para **todos os candidatos externos**, o teste contra o source específico e o
checkpoint aceito permanece:

```text
SOURCE_INDEPENDENCE = UNKNOWN
TRAINING_INDEPENDENCE = UNKNOWN
```

A aquisição aérea parece distinta da observação orbital, mas isso não demonstra
ausência de incorporação do levantamento na geração/correção do source ou nos
dados de treino. O [produtor Fathom](https://www.fathom.global/product/global-terrain-data-fabdem/)
descreve combinação de modelos globais com dados locais de alta resolução;
o [artigo FABDEM original](https://research-information.bris.ac.uk/ws/files/314496213/Hawker_2022_Environ._Res._Lett._17_024016.pdf)
documenta referências de treinamento e transformação vertical, não a linhagem
do nosso arquivo local. O artigo remete a dados de 12 países; o corpo consultado
não autentica inclusão/exclusão dos levantamentos SC. Nenhuma exclusão foi presumida.

O registro separa dependência de Fathom, FABDEM, Copernicus, SRTM, ASTER, MERIT
e DeepDEM. Não se comprovou derivação dos candidatos desses produtos, mas
tampouco foi demonstrada independência adequada. Os documentos S01 já encerrados
não autenticaram o manifesto completo de treino; não se inferem dados de treino
de contadores do checkpoint. UNKNOWN não foi promovido a CONFIRMED ou LIKELY.
Os datasets locais de source/interpolação/SR continuam NOT_INDEPENDENT como truth.

## 10. Semântica de superfície e LAS

O DTM fotogramétrico oficial é semanticamente promissor; o MDS correspondente
não é intercambiável. Para DUNES, o relatório LAS lista 21.277.716 pontos:
13.117.982 ground classe 2, 7.965.033 nas classes vegetação 3/4/5 e 194.701
classe 8. Classe 8 não é incluída automaticamente. Classe 2 exige validação
do produtor e QA; seu nome não prova classificação perfeita.

O catálogo declara 2,13 pontos/m² usando a área nominal; o relatório de
registro usa 0,67 pontos/m² sobre bounding boxes dos tiles. Os denominadores
diferem; nenhum dos dois valores garante densidade ground uniforme por célula.
Returns, scan angle rank e GPS time constam da inspeção do distribuidor.
Scan angle rank preenchido com zero não foi interpretado como voo sem ângulo.
Não foram lidas/rasterizadas nuvens ou filtrados DSMs nesta etapa.

## 11. Datum horizontal

O source é EPSG:3857, baseado em WGS84; a geografia dos footprints usa sua
inversa declarada. SIGSC anuncia EPSG:31982/SIRGAS2000; DUNES anuncia
EPSG:32722/WGS84. CRS de visualização municipal não prova CRS de aquisição.
O conflito TLS impede reparar hemisphere por suposição.

Não se aplicou transformação de elevações nem alinhamento de pixels de
referência. Para futura comparação, registrar operação horizontal formal
com versão, precisão/época e área de validade, desabilitando fallback ballpark
injustificado. Só depois medir deslocamento residual em domínio de calibração.
Não se estimou dx/dy a partir de SR ou futuro EVAL.

## 12. Datum vertical

`VERTICAL_DATUM_STATUS = UNRESOLVED` no par baseline–referência.
O source tem CRS 2D e tags/sidecar sem datum/geóide/época autenticados. O fator
operacional 0.01 converte a convenção numérica para metros no pipeline, não
autentica datum vertical. Zero não define nível médio do mar.

A publicação FABDEM descreve EGM2008 para aquele produto; isso **não** prova
que o mosaico local chamado Fathom foi entregue nesse datum. Não se atribuiu
EGM2008, EGM96, Imbituba ou altura elipsoidal ao arquivo por filename.
SIGSC não declara a referência vertical no PDF recuperado. DUNES declara
elipsoidal no catálogo, mas o relatório LAS não autentica uma operação vertical
e o relatório original não foi recuperado.

Não existe operação EPSG/PROJ vertical escolhida, grid geoidal usado, hash de
grid ou área de validade aplicável a uma conversão executada: todos são null
em `vertical_datum.json`. Isso é bloqueio explícito, não transformação omitida.
Não se estimou offset para chamar de datum. A
[rede altimétrica IBGE](https://www.ibge.gov.br/geociencias/informacoes-sobre-posicionamento-geodesico/rede-geodesica/16283-rede-altimetrica.html.)
também distingue altitudes antigas das normais REALT2018; associar um datum
brasileiro por proximidade geográfica não resolve tipo/ajustamento da altura.

## 13. Co-registro

`coregistration.json`: **NOT_EXECUTED**, dx/dy/dz/método/objetivo/incerteza null.
Não existe REFERENCE_DEV calibrado. Futuros parâmetros empíricos devem ser
estimados exclusivamente em REFERENCE_DEV ou calibração separada, após
transformações declaradas. Qualquer dz precisa justificativa física independente;
não é correção livre de bias. Reportar RAW e COREGISTERED, inclusive coverage,
incerteza e efeito antes/depois, sem remover bias de EVAL para reduzir métricas.

## 14. Resolução e suporte espacial

`spatial_support.json` congela o desenho, **não uma reamostragem executada**.
Para raster de terreno contínuo mais fino com valores de área autenticados:
média ponderada pela interseção das áreas das células de referência com o
footprint físico da célula SR. Comparação primária exige **100% de cobertura
válida** da célula; excluir/reportar suporte incompleto. O limite conservador
é predefinido, não escolhido após olhar erros. Derivados exigem stencil completo
e contexto adicional; nenhuma elevação de borda será inventada.

Para ground points qualificados, preferir ponto→superfície SR contínua em XY
medido, com interpolação bilinear fixada e limites de validade explícitos.
Não se confunde média de pontos amostrados de forma irregular com média areal.
Rasterização ground→10 m só poderá existir em outro procedimento registrado,
com densidade/returns/flags/pesos e suporte definidos. Nearest não vira padrão
automático de truth contínua. As células SR possuem 10 unidades EPSG:3857,
não 10 m físicos nessa latitude.

## 15. Época e mudança real

Source: época de aquisição/fusão **desconhecida**. Sentinel congelado:
agosto/2026, com cenas/horários I01 preservados. SIGSC: 2010–2012; LiDAR
DUNES: outubro/2010; SfM/TLS: levantamento de 2019 conforme catálogos.
Não se data MDT municipal pela ortofoto vizinha.

As dunas são domínio explicitamente estudado para mudança morfológica. Diferenças
de relevo não podem ser atribuídas automaticamente ao SR. Antes de usá-las,
precisa-se de controle temporal/changemask independente. Obras, mineração,
terraplenagem, encostas instáveis, barragens e costa móvel também precisam
ser estratos/exclusões por evidência independente, fixados antes das métricas.
Não se detecta “mudança” removendo pixels porque o erro observado é grande.

## 16. Qualificação final da referência

Nenhuma referência foi QUALIFIED ou PARTIALLY_QUALIFIED para piloto defensável.
Há leads de aquisição úteis, mas faltam elementos fundamentais para o uso
atual: frame vertical comum, independência, condições de uso e qualidade/suporte.
Por isso os candidatos foram REJECTED no checklist atual, sem declarar
irrecuperável a qualificação após chegada de nova evidência.

`REFERENCE_QUALIFICATION = NOT_AVAILABLE_OR_NOT_QUALIFIABLE` aplica-se a este
escopo/data/protocolo. Não equivale a “não existe levantamento independente
em Santa Catarina”. A próxima aquisição precisa resolver os bloqueios em vez
de simplesmente baixar mais pixels de produtos sem metadados suficientes.

## 17. Expansão do corpus

**Zero novos sites ativos**. As nove ROIs permanecem REGRESSION_ONLY, com
geometrias/hashes em `corpus_manifest.json`. Nenhuma passou a DEV ou EVAL
independente. Os footprints DUNES e envelope GeoBensul são inventário prospectivo,
não novas unidades estatísticas qualificadas. A cobertura estadual SIGSC poderia
permitir mais geografia/relevo, mas não foi promovida sem resolver a referência.

Seleção futura deve usar somente geografia, source/referência qualificados,
slope, roughness, curvatura, elevação, posição, costa/água/NoData validados e
disponibilidade de cenas. Representar mais de um domínio, incluindo plano,
baixo/médio/alto slope, rugosidade alta, convexidade/concavidade, posições
baixa/alta e bordas. Nenhum resultado de futura candidata é critério de seleção.

## 18. Independência espacial

`spatial_independence.json` caracteriza **18 transectos determinísticos** do
source nativo, nove por eixo; lags 1,2,4,...,1024 células, distâncias geodésicas,
contagens pareadas, correlação e semivariância. Usam finitos válidos não zero,
sem chamar essa máscara de terra; não houve detrending ou ajuste de modelo.
O lag máximo é da ordem de 29 km e o relevo ainda mostra correlações muito
variáveis: em x, aproximadamente 0,298–0,818 entre transectos nesse lag.

Isso evidencia estrutura regional/não estacionária; **não** é estimativa do
alcance do erro SR→referência, nem fornece N efetivo. Não se escolheu um range
conveniente a partir de um único cruzamento de correlação. O alcance relevante
permanece desconhecido, logo não há buffer final defensável.

O contexto de input pode chegar a 160×160 pixels projetados (core128+2×halo16)
e há overlap de chunks de 45 arcsec. O buffer de sites precisa exceder contexto,
overlap e alcance relevante estimado com dados qualificados. Pixels, tiles,
forwards e parcelas de uma mesma duna não são amostras independentes.

## 19. DEV/EVAL split congelado

```text
EVALUATION_CORPUS = INSUFFICIENT
TRAIN_ELIGIBLE = []
DEV = []
EVAL_HOLDOUT = []
```

`evaluation_split.json` guarda o hash canônico do split e o SHA256 do corpus.
A população técnica de nove ROIs não foi artificialmente repartida.
Sem alturas de referência aceitas, controle de autocorrelação, sites
independentes e análise de poder, não se inventa um holdout defensável.

## 20. Política de consumo de holdout

`EVAL_HOLDOUT_IS_SEALED = true`. **Neste estágio o holdout reservado está vazio**;
o selo é uma política, não prova de que haja um EVAL pronto. O ledger
`holdout_consumption.json` possui zero entradas. Toda futura avaliação formal
de candidata exige autorização e registra candidate_id, timestamp, git SHA,
motivo e resultado. Nenhuma consulta intermediária para tuning, ganho,
checkpoint, loss, preprocessing, arquitetura, threshold, co-registro ou ROI.

Primeiro qualificar e congelar os sites reais. Calibração/co-registro fica fora
do EVAL. Evitar consultas repetidas durante desenvolvimento; qualquer consumo
precisa ser visível e a reutilização adaptativa exige renovação do holdout.

## 21. Piloto baseline contra referência

**Não executado**, porque não há referência com uso piloto defensável.
`baseline_reference_scorecard.json` mantém bias, MAE, RMSE, mediana, NMAD,
P01/P05/P50/P95/P99, máximo e excedências 0.25/0.50/1/2/5/10 como **null**, não zero.
Coverage, perda de referência, edge exclusion, RAW/COREGISTERED não foram
fabricados. Nenhum novo forward foi realizado nesta etapa.

Após qualificar uma referência, executar somente SR_BASELINE_S02_V1 e os
comparadores B_current, bilinear e B-spline espacialmente correspondente,
com domínio comum e estratos da I01: site/slope/roughness/curvatura/elevação/
posição/land-water validado. O objetivo continua sendo validar a medição,
sem ranking por uma MAE pooled. Source/interpolação/histórico nunca são truth.

## 22. Incerteza e efeito mínimo

`uncertainty.json` distingue precisão declarada, acurácia medida e quantização.
O centímetro de composição/exportação não é incerteza do terreno. A especificação
SIGSC de 1 m não veio com definição de estatística/confiança para assumir σ,
RMSE ou erro independente por pixel.

Incertezas vertical/horizontal da referência no site, agregação, co-registro,
covariâncias e mudança temporal não foram caracterizadas numericamente.
Não se subtrai erro da referência do erro observado nem se usa sqrt(N_pixels)
para obter falsa precisão. `MINIMUM_DETECTABLE_EFFECT=NOT_CALIBRATABLE_YET`.
O efeito mínimo futuro exige observações pareadas, unidade site/bloco,
variância espacial, incerteza do suporte e desenho de poder pré-registrados.

## 23. Estado do GATE_C

**GATE_C = NOT_ASSESSABLE**. Nenhum requisito foi dispensado para promover
conveniência. Não é PARTIALLY_READY: ainda não há domínio de erro altimétrico
defensável qualificado. Datum do baseline desconhecido é um bloqueio adicional
mesmo que amanhã se obtenha um DTM externo excelente.

Gates A/B/D/E/F da I01 não foram recalibrados nem confundidos com quality truth.
A preservação desta etapa pode passar enquanto acurácia permanece bloqueada.

## 24. CLAIMS_PERMITIDOS

- Encontraram-se levantamentos/serviços potencialmente úteis, com os atributos
  e lacunas descritos nas fontes e caches.
- O footprint DUNES intersecta 1,073218 km² do envelope source e nenhuma ROI atual.
- O inventário local não contém referência qualificável no escopo examinado.
- A baseline permanece preservada; a caracterização de autocorrelação é do
  source, não de erro ou de generalização do SR.
- Nenhum novo claim de erro altimétrico foi desbloqueado. Continuam válidos
  os claims técnicos de diferença/consistência/preservação restritos da I01.

## 25. CLAIMS_PROIBIDOS

- SR mais acurada, RMSE real ou melhoria do terreno real.
- Superioridade científica contra bilinear/B-spline baseada em média única.
- LiDAR é independente do source/treino só por ser levantamento aéreo público.
- MDT rotulado ou grade de 1 m implica acurácia de 1 m, datum resolvido ou bare-earth validado.
- WMS/tiles coloridos ou WCS com unidade inconsistente já são truth numérica.
- DSM/ground class 2/monumento GNSS são automaticamente equivalentes ao terreno.
- Um offset ajustado no EVAL resolve datum; recortar a mesma duna aumenta N independente.
- Um selo de holdout vazio significa EVAL pronto, ou sucesso em preservação desbloqueia GATE_C.

## 26. Limitações e lacunas exatas

Escopo local limitado aos sete roots; externo limitado às rotas prioritárias,
sem censo de todo levantamento municipal/privado ou nuvem de terceiros.
O relatório de levantamento DUNES não foi recuperado; metadados ISO são
malformados; a página IBGE teve 403 no downloader, mas documentação foi lida
pelo navegador de pesquisa e a especificação da API foi armazenada. O PDF
metodológico FABDEM excedeu o limite de cache, foi interrompido e consultado
pelo leitor web. As falhas estão nos logs, não substituídas por conteúdo inventado.

Não foram resolvidos: identificação/versionamento do produto source,
seu datum/geóide/época e linhagem espacial; referência vertical e unidade
numérica do endpoint SIGSC; condições de uso; incerteza no suporte;
independência de source/treino; máscaras válidas e mudança temporal.
Sem esses elementos, mais downloads não tornam o piloto científico.

## 27. Downloads, execução e reprodução

| Metadata recebido | Bytes | SHA256 inicial |
|---|---:|---|
| sigsc_metadata.pdf | 110286 | c4ed97915cf43e3b… |
| sigsc_download.html | 5910 | f766bac99b0feabc… |
| sigsc_wms_capabilities.xml | 233523 | 3fd1a8d05ebe5130… |
| dunes_metadata.html | 33453 | cd21709bd9d601ad… |
| dunes_las_validation.html | 16848 | 3f4236bb61302108… |
| dunes_boundary.geojson | 32342 | a0857c9ae7258ec9… |
| ibge_SC_boundary.geojson | 1212 | e0374da0c83a6a01… |
| ibge_PR_boundary.geojson | 1362 | 9aadb6a6fa401559… |
| dunes_datacite.json | 2756 | c94b163d75b2a0d2… |
| dunes_iso.xml | 11164 | e5b443a7a8150e65… |
| sigsc_wcs_capabilities.xml | 546022 | 6fc867f1ba6c29d2… |
| sbs_mdt_service.json | 5821 | 3055dfdbf408b67d… |
| sbs_download.html | 4261 | 6f3dd9ee4f33967d… |
| ibge_bdg_api.html | 150770 | 62d1da1b8162297c… |
| fathom_product.html | 174569 | 7986f643f28ba08e… |
| atl08_metadata.json | 14162 | 8a17f0592f0eac10… |
| garopaba_sfm_metadata.html | 91411 | 07b1ba21ea6f2bd7… |
| garopaba_tls_metadata.html | 261442 | b50afcc42c0e5b63… |
| sigsc_mdt_description.xml | 3260 | 2ccd79d858653998… |

**19 respostas de metadata/footprint armazenadas, 1,700,574 bytes** no total. Não inclui caches de busca e scripts; não há amostras altimétricas.

Nenhum GeoTIFF de elevação, LAZ/LAS, ponto de estação ou segmento altimétrico
foi baixado. As respostas incluem apenas metadata/HTML/PDF/JSON/XML e
footprints. Os limites foram 2 MB por resposta, 500 KB no DescribeCoverage;
o PDF FABDEM interrompido não foi persistido. Falha DNS inicial no shell,
404 do relatório e 403 IBGE foram registradas. As consultas públicas limitadas
foram concluídas com acesso de rede autorizado; não houve bypass de login.

Script: `scripts/qualify_sr_reference_data.py`. Fases com escrita exclusiva:

```powershell
$target = 'outputs/diagnostics/S02-I02-reference-qualification-repeat-01'
.venv/Scripts/python.exe scripts/qualify_sr_reference_data.py --phase init --output-dir $target
.venv/Scripts/python.exe scripts/qualify_sr_reference_data.py --phase local --output-dir $target
# Reunir/revisar os mesmos caches metadata e external_reference_candidates.json no novo root.
.venv/Scripts/python.exe scripts/qualify_sr_reference_data.py --phase assess --output-dir $target
.venv/Scripts/python.exe scripts/qualify_sr_reference_data.py --phase preserve --output-dir $target
```

Init recusa root existente; cada fase recusa seus arquivos existentes. O script
não baixa referência implicitamente, não infere independência de nomes e não
executa treino/inferência. A classificação usa confirmação explícita do checklist:
campos fundamentais ausentes rejeitam; campos secundários ausentes impedem
QUALIFIED. O registro de evidências contém julgamento humano documentado,
não uma classificação automática por score agregado.

A Fase 0 desta execução foi escrita antes de existir o script; corresponde ao
mesmo contrato de init agora disponibilizado. `local_execution.json`,
`assessment_execution.json` e `manifest_after.json` distinguem os hashes do
script por fase. O desenvolvimento do diagnóstico não foi uma variante SR.
O checklist final foi conferido contra todas as decisões emitidas; os resultados
observados continuam idênticos. Os inputs protegidos não foram modificados.

Arquivos estruturados incluem: manifests; study_area; inventários local/externo;
overlays; reference_qualification/reference_manifest; vertical_datum;
coregistration; spatial_support/spatial_independence; corpus/evaluation_split;
holdout_consumption; scorecard não executado; uncertainty; stop_decision;
checks e downloads. Todos permanecem ignorados pelo Git em outputs/diagnostics.

## 28. Validação final e arquivos novos

Validação final: **PASS para preservação**, sem desbloquear acurácia.

- Branch/HEAD documental/origin feature conferidos em `9e7723cf7c9fa5e6bffde4b8592f98700a2b6111`.
- SR_BASELINE_S02_V1 preservado em `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`;
  nenhum diff em src/models entre pipeline congelado e HEAD documental.
- Checkpoint, main e tag v1.0.0 preservados; os hashes S02-I01 da seção 2
  foram conferidos novamente.
- **2.033 arquivos protegidos inalterados**, incluindo S01 e todos os outputs
  S02-I01. Os 710 hashes locais coincidem também com o inventário I01; o source
  foi re-hasheado após as análises. Ver `manifest_after.json`/`final_validation.json`.
- Nenhum código produtivo, arquitetura, máscara, ganho, normalização, interpolador
  ou checkpoint alterado. Zero treino, fine-tuning, candidata SR, novo forward,
  ajuste empírico ou uso de EVAL para tuning.
- Ruff check e Ruff format --check do script novo aprovados. Checks de união
  espacial sem dupla contagem, roundtrip CRS, correlação indefinida em constante,
  distinção dos SHAs e não promoção de UNKNOWN/missing para QUALIFIED passaram.
  Todas as decisões observadas continuam idênticas com o checklist final.
- Guards de overwrite testados: init, local e assess recusaram reexecução sobre
  outputs existentes. Não se repetiu a suíte produtiva: nenhum helper produtivo
  reutilizável foi introduzido.

Novos arquivos no escopo Git:

```text
docs/V1_1_S02_REFERENCE_QUALIFICATION.md
scripts/qualify_sr_reference_data.py
```

Os manifests, caches, logs, footprints, inventários, decisões e checks estão em
`outputs/diagnostics/S02-I02-reference-qualification/`, ignorado conforme política
existente. `delivery_manifest.json` lista cada arquivo criado e seu SHA256,
incluindo os metadados recebidos e scripts auxiliares de aquisição de metadata.

Git status:

```text
?? docs/V1_1_S02_REFERENCE_QUALIFICATION.md
?? scripts/qualify_sr_reference_data.py
```

Sem commit, push, merge ou início automático da S02-I03.


## 29. Única recomendação para S02-I03

Adquirir uma referência apta e os metadados do source antes de avaliar qualidade:
obter do fornecedor identidade exata, datum/geóide/época e linhagem do mosaico;
solicitar ao SIGSC o produto numérico original e sua especificação vertical/
qualidade/uso, ou ao produtor do LiDAR a licença, relatório e controle ground.
Depois autenticar um recorte mínimo e a mudança temporal, antes de download
amplo, seleção de sites e desenho DEV/EVAL por blocos. Uma nuvem recente
independente e documentada é alternativa se os produtos de 2010–2012 não
permitirem controle temporal. Não se inicia automaticamente nenhuma aquisição,
ablação ou treinamento posterior.

NEXT_STAGE = REFERENCE_ACQUISITION_REQUIRED
