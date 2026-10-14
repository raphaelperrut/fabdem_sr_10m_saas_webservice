# S02-I03 — aquisição e autenticação do referencial vertical e da referência externa

Data: 2026-10-14. Investigação documental e diagnóstica concluída, sem commit/push.

```text
BASELINE_VERTICAL_FRAME = UNRESOLVED
REFERENCE_QUALIFICATION = NOT_AVAILABLE_OR_NOT_QUALIFIABLE
REFERENCE_METADATA_GATE = FAIL
VERTICAL_TRANSFORM = UNAVAILABLE
GATE_C = NOT_ASSESSABLE
REFERENCE_CORPUS_POTENTIAL = INSUFFICIENT
EXTERNAL_ACTION_REQUIRED = true
NEXT_STAGE = EXTERNAL_METADATA_ACTION_REQUIRED
```

Não foi obtida uma referência QUALIFIED para comparação altimétrica com este
source. Houve aquisição de **evidência nova**: artigo original DUNES de 2013,
especificações de qualidade com estatística, estudo temporal de 2020 e rota
oficial adicional de distribuição SIGSC/GeoLab. Permanecem fundamentais a
autenticação do mosaico local e documentos dos produtores. Aplica-se a regra de
parada B; não é uma declaração de inexistência mundial de dados adequados.

## 1. Objetivo e regra epistêmica

Autenticar primeiro identidade/unidade/referencial vertical do source; qualificar
referência externa; somente depois adquirir amostra e executar piloto RAW.
Não foi implementada hipótese de melhoria da SR.

As afirmações usam as seguintes classes, também registradas nos JSONs:

- **FACT:** observação de bytes ou declaração atribuída a documento identificado.
  Uma especificação publicada é fato documental, não uma medição independente
  da qualidade dos dados que ainda não foram adquiridos.
- **INFERENCE:** associação sustentada, sem cadeia completa de autenticação.
- **HYPOTHESIS:** explicação possível ainda não demonstrada.
- **UNRESOLVED:** evidência insuficiente para decidir.

Não foi inferido datum por filename, país, sensor, altitude média, diferença
contra interpolador, nome de estação GNSS ou documentação de produto semelhante.
S01 continua encerrada com `historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE`
e `HISTORICAL_FORENSICS_GATE = PASS`; não foram reabertos testes causais históricos.

## 2. Baseline e preservação

| Identificador | Valor autenticado |
|---|---|
| Branch | `feature/hydrology-sr-v1.1` |
| HEAD documental | `1cf5d1924bdacc20c6498d48bc02f1bdcd01643a` |
| origin/feature/hydrology-sr-v1.1 | `1cf5d1924bdacc20c6498d48bc02f1bdcd01643a` |
| SR_BASELINE_S02_V1 — pipeline | `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4` |
| main e v1.0.0^{} | `dd292f0060d234f19fc1a9ac9302231aac763d01` |
| Checkpoint SHA256 | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| Source SHA256 | `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` |
| S02-I01 relatório SHA256 | `8e612ea4a42a30cf104eb5879972ba9bf74e750554ddb861c87b70d0c9164c79` |
| S02-I01 script SHA256 | `2a2c518d4b7fd1574a1a40139aa4242e8c6573ff0a504b24c9a7def6e4c5e693` |
| S02-I02 relatório SHA256 | `dd03e913b4c62652ab285a1e29337e5b6598fa72831d4f10faac5f23a336449a` |
| S02-I02 script SHA256 | `b85a7fbc741b4bb356b3d0aea3cb8c1632cb24556a5e20fd87dec37d19bb811a` |

**FACT:** `git diff a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4 HEAD -- src models`
é vazio; a verificação final inclui working tree e arquivos produtivos não
rastreados. O HEAD documental não redefine o baseline científico.

O estado observado na abertura estava limpo. O manifest de fase 0 foi gravado
depois de criar o script diagnóstico inicial, antes da nova busca/aquisição;
por isso seu `git_status_initial` já mostra somente esse script não rastreado.
Foram congeladas identidades de **2.089 arquivos**: rastreados, source/sidecar,
1.688 outputs S01, 70 outputs S02-I01 e 52 outputs S02-I02. As listas completas
com SHA256 e bytes estão nos manifests. O hash do novo script no manifest_before
é a versão inicial; manifest_after registra sua versão final revisada.

Ambiente efetivo: Python 3.12.4; Rasterio 1.5.1/GDAL 3.12.4; NumPy 2.4.6;
pyproj 3.7.2/PROJ 9.5.1; Windows 11 build 26300; Ruff 0.16.2. Laspy e PDAL
não instalados neste venv e não utilizados. A extração textual dos dois PDFs
utilizou pypdf 6.10.0 do runtime de documentos disponível, cuja versão fica nos
derivados `.pdf.text.json`; não houve instalação de pacotes.
`GDAL_PAM_ENABLED=NO`, `PROJ_NETWORK=OFF`. Não houve execução do modelo/GPU.

Raiz dos artefatos novos:

`C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I03-reference-acquisition/`

## 3. Identidade do source

Arquivo: `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif`.

| Propriedade | Observação FACT |
|---|---|
| Bytes | 323.352.469 |
| Grid | 10393 × 7777; EPSG:3857 |
| Passo | 32,13428739056068 unidades projetadas nos dois eixos |
| Bounds | [-5677309,491509709; -3248972,0945199016; -5343337,842659611; -2999063,741483511] |
| Armazenamento | int32; scale 1; offset 0; unidade ausente; NoData ausente |
| Tags | AREA_OR_POINT=Area; sem CRS vertical ou identificação do produto |
| mtime | 2026-09-01T17:28:49Z; não é época de aquisição |
| Sidecar SHA256 | `bb0c0edf63c2a5584d25ecc9f90e99557681df7230f32d84676296e4ff843ba9` |

O sidecar contém estatísticas/histograma, não autentica datum/geóide/produto.
**INFERENCE:** os nomes locais sugerem a família Fathom/FABDEM.
**UNRESOLVED:** fornecedor efetivo, nome/versão, entrega/API, tiles originais,
data de obtenção, época do terreno e eventuais contribuições locais.

Busca reproduzida nos sete roots conhecidos, sem acessar contas/e-mails: 701
arquivos textuais, 277 com ocorrências, quatro arquivos compactados nos roots,
índice de quatro arquivos retidos na investigação anterior e 58 commits com
ocorrências nos refs Git locais. Ocorrência não significa execução ou geração.
Foram revistas as evidências PowerShell/QGIS preservadas e os hashes dos seis
artefatos de histórico/projeto existentes: cinco coincidem com S01-I08; o
histórico PowerShell foi atualizado desde então. Seus quatro matches específicos
do source são chamadas consumidoras de diagnóstico, não comandos de geração.
O banco de histórico QGIS coincide e os registros retidos mostram processamento
hidrológico consumidor. Não se deduziu ordem de criação a partir de mtime.

Os comandos `gdalbuildvrt`/`gdal_translate` do notebook disponível referem-se a
McKinley, não à criação deste mosaico brasileiro. Os três arquivos nomeados
S23W053/054/055_FABDEM_V1-2 foram autenticados como bytes e inspecionados: estão
entre 22–23°S e 53–55°W, fora do source. Não fornecem domínio comum para
autenticar numericamente a transformação do mosaico 26–28°S/48–51°W.

A busca foi limitada ao corpus conhecido; não se afirma inexistência de entrega
original em outros discos, contas ou arquivos do fornecedor.

## 4. Cadeia de geração do source

| Estágio | Evidência e classificação |
|---|---|
| Produto original/versão | UNRESOLVED |
| Tiles originais correspondentes | UNRESOLVED |
| Unidade/datum/geóide originais | UNRESOLVED |
| Mosaicagem/VRT | UNRESOLVED |
| Reprojeção/comando/kernel/vshift | UNRESOLVED |
| GeoTIFF local em EPSG:3857 | FACT, identidade e metadata registradas |
| Leitura operacional no baseline | FACT, float32 × 0,01 e round(2) |

Não foi encontrada ligação autenticada entre os estágios ausentes e os bytes
locais. Nenhuma comparação de valores foi realizada para autenticar um original
não localizado. `source_lineage.json` e `unlinked_original_tiles.json` preservam
essa distinção.

## 5. Datum vertical do baseline

`BASELINE_VERTICAL_FRAME = UNRESOLVED` e `VERTICAL_DATUM_STATUS = UNRESOLVED`.

**FACT:** o multiplicador operacional é 0,01, seguido de arredondamento em duas
casas. **HYPOTHESIS:** o original pode armazenar centímetros. A convenção de
execução não demonstra a unidade física, tipo de altura, datum ou geóide.
O EPSG:3857 observado define somente o referencial horizontal deste arquivo.

A documentação pública distingue produtos e layers Fathom; a página comercial
descreve fusão de dados locais, enquanto FABDEM publicado deriva de Copernicus.
Nenhum deles identifica estes bytes. Nem o datum publicado de FABDEM nem o uso
de um produto posterior pode ser transferido ao mosaico local sem manifest da
entrega. [Identificadores oficiais de layers](https://api-docs.fathom.global/data/overview_layers.html),
[proveniência geral FABDEM+](https://www.fathom.global/product/global-terrain-data-fabdem/).

## 6. SIGSC: evidência e unidade do endpoint

**FACT documental:** o MDT oficial é fotogramétrico/bare-earth, com grid nominal
de 1 m e precisão altimétrica declarada de 1 m; aquisição 2010–2012. Falta
estatística/confiança dessa precisão, datum vertical e QA do recorte. Acesso livre
é declarado, sem termos completos de reutilização identificados.
[Metadados oficiais, páginas 6–7](https://sigsc.sc.gov.br/1_Metadados_Matriciais_v1.pdf).

**FACT:** nova consulta `DescribeCoverage` 2.0.1 confirma EPSG:31982, espaçamento
1 m, ImagePyramid, formato nativo image/tiff e banda GRAY_INDEX cuja unidade é
`W.m-2.Sr-1`. Não há nil/NoData declarado. A consulta 1.0.0 também identifica
ImagePyramid, banda única, formatos GeoTIFF e de imagem, sem unidade vertical.
São metadados de serviço, não inspeção de pixels de elevação.
[DescribeCoverage 2.0.1](https://sigsc.sc.gov.br/sigserver/SIGSC/wcs?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=SIGSC__MDT-2012).

**HYPOTHESIS:** a unidade radiométrica pode ser um default genérico incorreto.
**UNRESOLVED:** não foi demonstrado se é metadata defeituosa, pirâmide renderizada
ou endpoint numérico preservando o MDT. ImagePyramid/GeoTIFF, por si, não resolvem
a questão. O intervalo float32 permitido não define uma política NoData.

**FACT novo:** UDESC/GeoLab documenta colaboração oficial SEPLAN/DITER/GCART,
adaptação para distribuição em 2026, georreferenciamento/grid de 1 m preservados,
quantização de armazenamento em 0,01 m e seleção de folhas mediante autenticação.
Esse armazenamento não demonstra acurácia centimétrica, nem documenta unidade
do WCS ou datum do source local. [Distribuição oficial GeoLab](https://geolab.faed.udesc.br/index.php/downloads/download-mdt).

Não foi criado cadastro, usado login ou baixada folha/recorte. A unidade do
endpoint não passou a condição de clareza suficiente para o recorte estrutural
opcional. Exigir confirmação do produtor e identidade do GeoTIFF numérico original.
`EXTERNAL_HUMAN_CONTACT_REQUIRED = true`.

## 7. DUNES_BRA: relatório, qualidade e controle temporal

**FACT documental:** catálogo DOI `10.5069/G9DN430Z`, levantamento aéreo de
18/10/2010, Geoid Laser Mapping, USP/FAPESP, EPSG:32722, altura elipsoidal WGS84
em metros; classe ground 2 está presente. O catálogo informa `Use License:
Not Provided`, e DataCite mantém `rightsList=[]`.
[Catálogo original OpenTopography](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.032013.32722.1).

O link do relatório original retorna HTTP404; o equivalente de host S3 testado
retorna HTTP403. Não foi localizado relatório substituto autenticado. A falha
de acesso não prova inexistência definitiva do documento.
[Link publicado do relatório](https://cloud.sdsc.edu/v1/AUTH_opentopography/www/metadata/Report_survey_UniversitySaoPaulo.pdf).

**FACT novo:** recuperado artigo original de 2013, 7 páginas, do repositório USP
(1.333.991 bytes). A seção 3.1, página 2, descreve Optech ALTM3100, processamento
ground e especificações de entrega **0,15 m vertical e 0,5 m horizontal, a 1σ**.
Isso resolve a ausência anterior de uma especificação com estatística; não
substitui relatório de controle, N de pontos, calibração ou QA independente.
[Artigo original, DOI 10.1016/j.geomorph.2012.09.012](https://repositorio.usp.br/bitstreams/32732dce-9fe4-4e6f-b36b-384e4a60e7d3).

Registro LAS: 21.277.716 pontos totais e 13.117.982 classe 2. Não foram lidos LAZs;
retornos/classes são informações do registro, não validação local. Flags withheld,
overlap, densidade ground e acurácia por recorte continuam não medidos. O artigo
de 2020 usa first returns para sua superfície ALS: esse produto não deve ser
confundido com o subconjunto ground proposto aqui.

**FACT novo de controle temporal:** o estudo dos autores de 2020 compara 2010 e
2019 e relata migração de cristas próxima de **5 m/ano**, apesar de volume total
quase constante. O DGPS de 2019 usa a estação GPS de Imbituba; isso não autentica
alturas ortométricas Imbituba para os dados de 2010. Não extrapolar a taxa até
2026 nem aplicar deslocamento/ajuste empírico ao baseline.
[Preprint original, seções 2.1/2.2 e resultados](https://arxiv.org/html/1910.06186v3).

`DUNES_TEMPORAL_CONTROL = UNRESOLVED`: não há máscara estável validada ou época
autenticada do source. A interseção real dos footprints com o source, já calculada
na S02-I02, é 1,073217709 km²; não há interseção com as nove ROIs. O valor não é
área de referência qualificada nem quantidade de sites independentes.

## 8. Alternativas após os workstreams prioritários

| Rota oficial | Evidência obtida | Decisão atual |
|---|---|---|
| São Bento do Sul/GeoBensul | MapServer TilesOnly/Tilemap, descrição/copyright vazios; nome inclui 1m | REJECTED para comparação absoluta; original, datum, época, qualidade e licença não autenticados |
| Joinville/SIMGeo | Índice oficial descreve MDT como shape ZIP e mapa PDF, atualizado em 17/07/2023 | REJECTED; não comprova superfície numérica, suporte ou datum da entrega |
| Florianópolis/GeoPortal | IDE oficial e rota de solicitação de dados geográficos | Lead institucional; nenhum produto altimétrico específico qualificado |
| IBGE/RNs | Rota pontual já examinada em S02-I02 | Sem controle individual monumento→solo/época; não equivale a truth densa |
| GeoLab/curvas derivadas | Redistribuição/derivados da linhagem SIGSC | Não é um segundo levantamento independente |

Fontes: [serviço GeoBensul](https://geo.saobentodosul.sc.gov.br/server/rest/services/Hosted/MDT_S%C3%A3o_Bento_1m/MapServer?f=pjson),
[índice oficial Joinville](https://www.joinville.sc.gov.br/publicacoes/downloads-sistema-de-informacoes-municipais-georreferenciadas-simgeo/),
[IDE Florianópolis e solicitação](https://redeplanejamento.pmf.sc.gov.br/pt-BR/gestao-territorial/geoportal).
Os arquivos ZIP e dados altimétricos dessas rotas não foram adquiridos. Datas de
atualização de índice não foram tomadas como épocas de levantamento.

## 9. Independência

Para a avaliação contra **este** source/checkpoint:

| Candidato | SOURCE_INDEPENDENCE | TRAINING_INDEPENDENCE |
|---|---|---|
| SIGSC MDT | UNKNOWN | UNKNOWN |
| DUNES ground | UNKNOWN | UNKNOWN |
| Alternativas municipais | UNKNOWN | UNKNOWN |

**FACT:** há documentação positiva de cadeias de aquisição distintas: fotografia
aérea oficial e ALS contratado USP/FAPESP. **UNRESOLVED:** se esses dados foram
incorporados no produto exato entregue como mosaico ou no treinamento efetivo do
checkpoint. Produtos Fathom com fusão local tornam relevante identificar a
entrega. O notebook McKinley disponível não autentica todo o treino efetivo.
Não foi usado apenas sensor distinto para declarar independência.

Não se exige prova universal de ausência: manifest da entrega com fontes locais,
identidade Copernicus-only quando aplicável, e manifest de treinamento podem
sustentar LIKELY com claims limitados. Esses elos positivos ainda faltam. O
estado UNKNOWN deve ser reavaliado quando chegarem, sem mantê-lo por automatismo.

## 10. Metadata gate

P = requisito sustentado no nível documental indicado; U = não resolvido.
PASS de cobertura significa envelope relevante; PASS de suporte significa plano
explícito, não execução. Qualificação final exige autenticação dos bytes/amostra.

| Requisito | SIGSC | DUNES ground |
|---|---|---|
| Provenance/superfície | P / P | P / P, somente ground |
| Horizontal | P, EPSG:31982 declarado | P, EPSG:32722 declarado |
| Vertical | U | P no catálogo; realização original não recuperada |
| Unidade | U para WCS/bytes | P, metro no catálogo |
| Qualidade | U, estatística/confiança ausentes | P, especificação reportada 1σ; QA original ausente |
| Época de aquisição | P | P |
| Licença/reuso suficiente | U | U |
| NoData/QA/flags | U | U, política de pontos não resolvida |
| Suporte planejado/cobertura relevante | P / P | P / P, interseção limitada |
| Controle temporal | U | U |
| Independência source/treino | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN |
| REFERENCE_METADATA_GATE | FAIL | FAIL |

A classificação de cada candidato é **REJECTED para avaliação absoluta neste
protocolo, neste momento**. Não significa que o levantamento seja inadequado
em geral. Não há referência PARTIALLY_QUALIFIED autorizada a produzir métricas
altimétricas nesta etapa; as descrições documentais são o único domínio de uso.

## 11. Downloads e integridade

**18 documentos/metadados públicos, 2.159.789 bytes**, todos com URL, timestamp,
headers, URL final, status, bytes e SHA256 em `download_manifest.json`.
Foram 21 tentativas, três sem arquivo persistido:

- relatório DUNES publicado: HTTP404;
- host S3 alternativo do relatório: HTTP403;
- página pessoal de publicações do autor: certificado TLS com hostname
  incompatível; validação TLS mantida, sem contorno.

Obtidos: documentação Fathom API (2); SIGSC PDF/download/DescribeCoverage
2.0.1/DescribeCoverage 1.0.0/geosserviços (5); GeoLab MDT (1); DUNES catálogo,
DataCite, artigo USP2013, arXiv resumo/texto2020, relatório LAS e contato
institucional (7); catálogos municipais SBS/Joinville/Florianópolis (3).
Dois JSONs são derivados textuais dos PDFs, não downloads adicionais.

Dados altimétricos, LAZs, rasters de referência, grandes arquivos e recortes:
**0 bytes**. Nenhum GetCoverage/GetData de elevação foi executado.
O acesso de rede foi usado apenas para os planos explícitos de metadata pública,
com caps de 2 MB por documento e 5 MB para o artigo USP; sem credenciais.

## 12. Referência adquirida

`REFERENCE_QUALIFICATION = NOT_AVAILABLE_OR_NOT_QUALIFIABLE`.
Foi adquirida evidência bibliográfica e de serviço; não uma referência numérica
autenticada. Não existem amostra QUALIFIED, `reference_sample_manifest.json`
ou arquivo de alturas que pudesse habilitar piloto. Ausência desses outputs
condicionais é intencional.

## 13. Operação vertical e horizontal

`VERTICAL_TRANSFORM = UNAVAILABLE`. Source vertical CRS, alvo definitivo,
operação EPSG/PROJ, grid geoidal, versão/hash do grid, acurácia e área de validade
não foram escolhidos porque falta o frame de origem. `PROJ_NETWORK=OFF`;
fallback ballpark e correção por bias observado proibidos. Não se executou
transformação de Z, inferência de datum, dx/dy/dz ou co-registro empírico.

Somente a transformação horizontal conhecida EPSG:3857↔4326 do footprint é
verificável neste estado. O check analítico registra operação, versões e erro
de ida/volta; ele não valida frame vertical nem registra o terreno com a referência.
Não foi selecionada transformação para SIRGAS2000→outro frame sem necessidade.

## 14. Suporte espacial e recorte futuro

Plano não executado: no MDT raster autenticado, definir significado de sample
e agregação por área das células nativas para o polígono exato da célula SR.
O primeiro piloto deve exigir suporte integral, sem extrapolar buracos, e excluir
células tocando a borda/lacunas. Registrar kernel, área, máscara e distorção da
projeção. Não substituir média/área por nearest ou média ingênua de pontos.

Para LiDAR, confirmar QA/classificação/flags, densidade e gaps antes de escolher
ponto→superfície ou ground→célula. A rasterização não é implícita. A escolha de
recorte deve anteceder a observação de diferenças contra a SR e usar cobertura,
estabilidade, terreno e qualidade. Nenhum recorte foi selecionado nesta etapa.
10 m em EPSG:3857 são metros projetados, não suporte constante de 10 m no solo.

## 15. Época e controle temporal

Source: UNRESOLVED; SIGSC: 2010–2012; DUNES: 2010; repetição DUNES: 2019;
Sentinel do baseline: 2026, conforme configuração congelada de S02-I01.
Data do Sentinel não é data da superfície DEM. Não se interpretou discrepância
temporal como erro do modelo; não existe máscara contemporânea validada para
dunas, costa, obras ou outras mudanças. Volume constante não implica células
estáveis. O terreno de uma entrega adaptada em 2026 não passa a ser de 2026.

## 16. Qualificação final e corpus potencial

Nenhum candidato satisfaz os fundamentais em conjunto. A falha transversal de
autenticação vertical do baseline persistiria mesmo se a documentação da
referência estivesse completa. `REFERENCE_CORPUS_POTENTIAL = INSUFFICIENT`
significa corpus **qualificado utilizável hoje**. A extensão estadual SIGSC é
promissora, mas seu número de sites independentes e diversidade utilizável não
foram medidos. DUNES tem interseção pequena, temporalmente móvel e sem as nove ROIs.

Não houve fabricação de sites por subdivisão de tiles, nem novo DEV/EVAL.
O conjunto técnico de nove ROIs continua preservado; `EVALUATION_SPLIT =
INSUFFICIENT_DATA`. Holdout permanece selado e vazio; ledger de consumo vazio.

## 17. Piloto baseline

**NOT_EXECUTED_NO_QUALIFIED_REFERENCE**. SR, B_current, bilinear e B-spline não
foram comparados com alturas externas. Bias/MAE/RMSE/mediana/NMAD/quantis/extremos,
exceedances, N e estratos de erro são indisponíveis, não zero. Não foi criado
arquivo de piloto que pudesse sugerir medição existente. Nenhum ranking.

`EMPIRICAL_COREGISTRATION = NOT_EXECUTED`. Não existe REFERENCE_DEV/calibração
separada que autorize ajuste empírico. Quando o gate permitir, o primeiro piloto
deverá medir RAW no suporte congelado, registrar cobertura/NoData/borda e analisar
erros por slope, roughness, curvature, elevation e posição topográfica, incluindo
padrão espacial e possíveis mudanças reais, sem correção automática.

## 18. Incerteza

SIGSC: precisão declarada 1 m sem estatística/confiança; horizontal desconhecida.
DUNES: especificações reportadas 0,15 m e 0,5 m a 1σ; não recalculadas nesta etapa.
Não há orçamento que combine suporte, registro, epoch mismatch, quantização
física autenticada do baseline e variância entre blocos. Arredondamento operacional
em 0,01 não é prova de precisão altimétrica de 1 cm. Não foram subtraídas
incertezas das diferenças nem aplicadas tolerâncias arbitrárias.

## 19. Minimum Detectable Effect

`MINIMUM_DETECTABLE_EFFECT = NOT_CALIBRATABLE_YET`.
As especificações recuperadas não bastam para definir efeito mínimo futuro.
Exigir domínio temporal defensável, suporte/registro, erros e replicação entre
sites independentes; não inventar 10 cm, 5% ou outro limiar.

## 20. GATE_C e claims

`GATE_C = NOT_ASSESSABLE`. Não há frame vertical autenticado, referência
QUALIFIED adquirida ou piloto reproduzível. Gates científicos anteriores não
foram redefinidos nem promovidos.

### CLAIMS_PERMITIDOS

- Relatar identidade de bytes/metadata do source e operação numérica do pipeline.
- Atribuir aos produtores as características e especificações publicadas.
- Relatar inconsistência de metadata WCS e documentos/termos não recuperados.
- Relatar sobreposição geográfica de footprints com as ressalvas de validade.
- Manter comparações técnicas internas da S02-I01 no domínio ali autorizado.

### CLAIMS_PROIBIDOS

- Atribuir EGM2008, EGM96, Imbituba, altura elipsoidal ou centímetros físicos ao
  source local sem cadeia documental.
- Declarar SR mais acurada, RMSE real/global, recuperação melhor do terreno ou
  superioridade altimétrica sobre interpoladores.
- Usar source, B-spline, C_hist, superfície derivada da SR, first-return DSM ou
  diferença média como ground truth ou transformação de datum.
- Tomar resolução/quantização por acurácia, licença do artigo por licença dos
  pontos, modalidade do sensor por independência, ou usar EVAL para calibração.

## 21. Ações externas necessárias

`EXTERNAL_ACTION_REQUIRED = true`; `EXTERNAL_HUMAN_CONTACT_REQUIRED = true`.
O pacote pronto para revisão está em:

[external_action_packet.md](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I03-reference-acquisition/external_action_packet.md).

Ele especifica pedidos ao custodiante do source/fornecedor, SIGSC/GeoLab,
USP/produtor/OpenTopography e responsável pelo manifest de treinamento. Inclui
identificadores, hashes, perguntas de datum/unidade/QA/licença, rotas publicadas,
alternativas municipais e critério de reentrada. Nenhuma mensagem, compra,
cadastro ou aceite foi realizado. Contato publicado antigo é identificado como
tal; não foi verificada sua entrega atual.

## 22. Reprodutibilidade, validação e limitações

Script diagnóstico novo:

[acquire_sr_reference_evidence.py](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/scripts/acquire_sr_reference_evidence.py).

Ele autentica refs/branch/checkpoint/source, rejeita diferença produtiva,
recusa raiz/outputs existentes, inspeciona metadata, faz busca local limitada,
baixa somente planos de metadata pública com limite, verifica identidades dos
documentos do checklist, calcula gate e valida preservação final. Esta versão
não implementa downloader altimétrico ou executor de piloto; ações não suportadas
são recusadas pelo CLI. Não é necessário código de treino/inferência.

Exemplo de execução da etapa no HEAD documental indicado, cada fase uma vez:

```powershell
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py init
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py source
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py search
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py fetch --plan outputs/diagnostics/S02-I03-reference-acquisition/metadata_plan.json
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py fetch --plan outputs/diagnostics/S02-I03-reference-acquisition/additional_metadata_plan.json
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py assess --plan outputs/diagnostics/S02-I03-reference-acquisition/reference_qualification.json
.venv/Scripts/python.exe scripts/acquire_sr_reference_evidence.py preserve
```

Os planos, a avaliação documental curada, seu gerador `build_assessment.py` e
suplemento de busca estão retidos nos outputs ignorados. Não apagar a execução
para repetir: usar checkout/ambiente separado, preservar os manifests e recriar
inputs declarados. A autenticação estrita do HEAD e recusa de overwrite são
intencionais. Conteúdo remoto pode mudar: os bytes cacheados, hashes e timestamps
definem a evidência desta investigação. Não foi feito novo benchmark de runtime.

Checks finais registrados em `analytic_checks.json`, `manifest_after.json` e
`delivery_manifest.json`: **105 checks analíticos PASS**, Ruff e formatação,
sintaxe sem escrever bytecode,
refusas de overwrite/HEAD/checkpoint/produção, gates fail-closed com requisito
ausente, JSONs/identidades/bytes de downloads e CRS horizontal. Todos os 2.089
arquivos protegidos e refs conferiram no manifest_after, sem divergência.
Nenhum teste da aplicação é necessário porque não há auxiliar
produtivo reutilizável novo. Sem treino, candidata, tuning, consumo de holdout,
ajuste por bias, alteração de S01/I01/I02, main, tag ou checkpoint.

Limitações: busca restrita aos roots/rotas oficiais documentados; ausência de
relatório não comprova ausência permanente; campos declarados no catálogo não
equivalem a QA dos bytes; metadata de distribuição adaptada não autentica o
WCS nem o source; não há terreno contemporâneo ou controle estável adquirido.
Não se contornaram certificados, logins, licenças ou lacunas por inferência.

Novos arquivos no escopo Git: somente este relatório e o script diagnóstico.
Artefatos e caches permanecem em outputs ignorados, com inventário de entrega.
`git status --short` final esperado/validado:

```text
?? docs/V1_1_S02_REFERENCE_ACQUISITION.md
?? scripts/acquire_sr_reference_evidence.py
```

## 23. Decisão da próxima etapa

**NEXT_STAGE = EXTERNAL_METADATA_ACTION_REQUIRED**

Obter as evidências identificadas no pacote, começando pela entrega original do
source e seu referencial vertical. Só então reavaliar metadata gate e decidir
aquisição mínima/piloto. Não iniciar automaticamente corpus, split, ablação,
treinamento ou a próxima etapa.
