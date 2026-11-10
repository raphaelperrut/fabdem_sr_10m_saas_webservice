# S02-I16A-M3-R2 · Linhagem do mosaico Fathom e referencial vertical

**`M3_R2_STATUS=BLOCKED_VERTICAL_REFERENCE`**
**`LOCAL_FATHOM_PROVENANCE_GRADE=P1_PRODUCT_COMPATIBLE`**

O mosaico operacional tem identidade de arquivo autenticada. A busca encontrou metadados públicos compatíveis e registros locais que consomem o mosaico, mas nenhum vínculo entre o SHA-256 local e o produto, a versão, a entrega e o referencial vertical. Também não há uma substituição de pesquisa com todos os requisitos autenticados nesta etapa.

## Baseline e cadeia autenticada

A árvore de trabalho estava limpa no início. O HEAD e a referência local `origin/feature/hydrology-sr-v1.1` correspondiam a `d0872a85cb13f43d6ffac65558a6d1ce94c5beef`.

| Entrada | Estado ou SHA-256 |
| --- | --- |
| Design M3-R0 · `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| Qualificação M3-R1 · `BLOCKED_VERTICAL_REFERENCE` | `e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65` |
| Resultado científico da remediação M2 R2 | `c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7` |
| Checkpoint M2 congelado | `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f` |
| `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif` | `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` |

M2 continua `ACCEPT_PROXY`, `REJECT_REAL_TRANSFER` e `EXHAUSTED_WITHOUT_ACCEPTABLE_CANDIDATE`. O SHA do resultado anterior R2 de remediação e o SHA desta etapa M3-R2 identificam experimentos distintos.

## Mosaico local e codificação operacional

GeoTIFF de 323.352.469 bytes, uma banda int32, 10.393 × 7.777 células, passo 32,13428739056068 m projetados, blocos de uma linha, sem compressão e registro `Area`. A transformação afim é `[32.13428739056068, 0, -5677309.491509709, 0, -32.13428739056068, -2999063.741483511]`. O GeoKey projetado é EPSG:3857, Web Mercator horizontal. O diretório TIFF não contém GeoKey vertical, tag de NoData nem tag de software de criação. O GDAL informa máscara `all_valid`, escala 1, offset 0 e unidade ausente. As chaves e os domínios TIFF/GDAL estão no manifesto local.

As cinco janelas fixas de 3 × 3 do insumo operacional retornaram 45 de 45 valores válidos inteiros, incluindo nove zeros válidos. Exemplos raw são 109593, 36641, 13139 e 0. O ensaio confirma a representação inteira dessas amostras. A leitura operacional aplica máscara no domínio raw, converte com `float32(raw)/100.0` e arredonda a duas casas, uma única vez. Nenhum NoData adicional foi inferido pelos valores.

| Campo | Resultado |
| --- | --- |
| `CURRENT_LOCAL_HORIZONTAL_CRS` | EPSG:3857, Web Mercator |
| `CURRENT_LOCAL_VERTICAL_REFERENCE` | UNRESOLVED |
| `CURRENT_LOCAL_STORED_UNIT` | Unidade oficial indeterminada. Representação int32 observada |
| `CURRENT_LOCAL_PHYSICAL_UNIT` | Unidade oficial indeterminada. O pipeline opera em metros após a conversão convencionada |
| `PRODUCT_VERTICAL_REFERENCE` | EGM2008 / EPSG:3855 declarado para FathomDEM v1.0 Americas e para Copernicus GLO-30 DGED nos registros respectivos |
| `LINEAGE_EVIDENCE_GRADE` | P1_PRODUCT_COMPATIBLE |

## Metadados públicos por produto

Consulta em 10/11/2026. As linhas são snapshots de metadados de produtos distintos.

| Produto e versão | Publicador | Horizontal | Vertical | Unidade armazenada / física | Tipo e cobertura | Evidência e compatibilidade | Prova de linhagem local |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FathomDEM v1.0 Americas | Fathom / Zenodo | WGS84, EPSG:4326 | EGM08, EPSG:3855 | cm / m após conversão | Terreno estimado, ~30 m, oeste de 30°W a partir de 60°S, tiles 1° Point | Compatibilidade de área e escala. CC BY-NC-SA 4.0. Registro do DOI retornou HTTP 200 e a API direta do Zenodo expirou. [Registro DataCite do DOI 10.5281/zenodo.14523356](https://api.datacite.org/dois/10.5281/zenodo.14523356) | Ausente |
| FathomDEM v2.0 | Fathom API | A confirmar para a entrega exata | A confirmar para a entrega exata | A confirmar | Terreno, catálogo global a 1″, NW_OFFSET | Layer `TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0`. Entrega requer acesso autorizado. [Static Layers](https://api-docs.fathom.global/data/static_layers.html) | Ausente |
| FathomDEM+ v2.0 | Fathom API | A confirmar para a entrega exata | A confirmar para a entrega exata | A confirmar | Terreno com fusão de fontes locais, rota de 1″ | Layer `TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM_PLUS-ELEVATION-v2.0`. Família distinta e potencial dependência dos alvos de alta resolução. [Static Layers](https://api-docs.fathom.global/data/static_layers.html) · [Anúncio da Fathom](https://www.fathom.global/newsroom/fathom-launches-fathomdem/) | Ausente |
| FABDEM V1-2 | Universidade de Bristol | WGS84 no índice, amostras históricas EPSG:4326 | Pendente de recibo para a entrega exata | A confirmar para os tiles de interesse | Terreno estimado por remoção de viés de vegetação e edifícios, 1″ | DOI `10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn`, CC BY-NC-SA 4.0, upstream Copernicus 2021_1, Point e COG documentados. [Registro Bristol](https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/) · [Changelog](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/FABDEM-V1-2%20Changelog.pdf) | Ausente |
| Copernicus DEM GLO-30 DGED 2022_1 | Copernicus / ESA / Airbus | WGS84-G1150, EPSG:4326 | EGM2008, EPSG:3855 | m / m | DSM global, 30 m, incluindo estruturas e vegetação | Referência upstream documentada. Licença GLO-30 com atribuição. O datum upstream descreve o Copernicus. [Catálogo Copernicus](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) · [Product Handbook 5.0](https://dataspace.copernicus.eu/sites/default/files/media/files/2024-06/geo1988-copernicusdem-spe-002_producthandbook_i5.0.pdf) · [Documento que identifica a versão 2022_1](https://land.copernicus.eu/en/technical-library/algorithm-theoretical-basis-document-high-resolution-ice-products-europe/%40%40download/file) | Ausente |

O artigo do produtor descreve FathomDEM e FABDEM como métodos diferentes de derivar terreno a partir de Copernicus. Os códigos de NoData da documentação genérica da API não foram transferidos para o GeoTIFF de v1.0 Americas nem para o mosaico local. [Artigo e documentação FathomDEM](https://www.fathom.global/academic-papers/fathomdem-research-paper/) · [Fathom API Basic Usage](https://api-docs.fathom.global/usage.html)

## Busca local e hipóteses

A busca limitou-se ao repositório, aos refs Git locais e ao índice nominal de `D:/teste_fathom_SR/`. Foram registrados 114 caminhos candidatos no Git, 12 commits pelo literal do mosaico, seis commits pelo regex de produtos/ferramentas e 20 caminhos locais candidatos. O primeiro registro localizado, commit `6377340b224a25b22876e48f4409ad5c863beec5`, menciona o caminho do raster como entrada consumida. A busca excluiu arquivos de credenciais, histórico privado, pastas pessoais, diretórios PEC, I15 e dependências de dados dos VRTs. A triagem de nomes não prova ausência de registros fora dos locais autorizados.

| Artefato e caminho | Tipo e SHA-256 | Produto/versão, tiles ou reconstrução | Grau para o mosaico |
| --- | --- | --- | --- |
| `insumos/mosaico_fathom_30m_3857.tif` | GeoTIFF · `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` | Identidade local, grade e codificação. Nenhum identificador de entrega | P1 em conjunto com catálogo v1 |
| `insumos/mosaico_fathom_30m_3857.tif.aux.xml` | PAM · `bb0c0edf63c2a5584d25ecc9f90e99557681df7230f32d84676296e4ff843ba9` | Estatísticas e histograma do arquivo. Nenhum datum, lista de origem ou comando de geração | Sem avanço |
| `tiles/metadata(4).json` | Recibo SR · `917083a8eb7c2a371fa8e36d342fc4911d066da65cbfca1e8a5e60b3f7091886` | Exportação `s27w049_sr_10m.tif`. Identidade downstream sem vínculo com a geração da base | Sem avanço |
| `S02-I13C/source_groups/FATHOM_RS.vrt` | VRT · `0ed6218dac44e34333caa176c0633636acde4cbf03db4dc942da408f61810ec9` | Nomes `s30w051.tif`, `s30w052.tif`. Grupo proxy fora do footprint local | Sem avanço |
| `S02-I13C/source_groups/FATHOM_AMAPA.vrt` | VRT · `2e836522549db65a7e6e68eeecf001d5399e4054e1b78f7d8581ab04afd258a2` | Nomes `n00w052.tif`, `n01w052.tif`. Grupo proxy fora do footprint local | Sem avanço |
| I03 · `source_lineage.json` | Recibo histórico · `dec32e7c909e26ba17e0ce4cff55dab643d3943a9f126001130a614e7ef36964` | Cadeia registra lacunas entre tiles, mosaico e reprojeção | Sem avanço |
| I03 · `unlinked_original_tiles.json` | Recibo histórico · `6e265197c4f38a8e9c6ab97212a33ca3dedafaa58464de42cd667567986da54e` | Hashes, nomes FABDEM V1-2 e footprints dos três tiles S23W053/054/055. Sem interseção. Os arquivos fora do escopo de R2 não foram reabertos | Compatibilidade nominal de outro local |

| Hipótese | Evidência a favor | Lacuna | Estado |
| --- | --- | --- | --- |
| H_FATHOM_V1 | Cobertura e escala do produto v1.0 compatíveis com o domínio e a convenção raw local | Entrega, IDs e receita ausentes. EPSG:3857 e Area são propriedades locais | PARTIALLY_SUPPORTED apenas como compatibilidade |
| H_FATHOM_V2 | Layer v2.0 publicado e metadados históricos v2 em grupos proxy | Os VRTs proxy estão em outras regiões. Nenhum vínculo com a entrega local | UNRESOLVED |
| H_FABDEM | Release Bristol e nomes históricos da família | Os três tiles históricos estão fora do footprint e sem vínculo de entrega | UNRESOLVED |
| OTHER | Uma grade reprojetada pode derivar de outras fontes | Nenhuma identificação positiva | UNRESOLVED |

O critério P3 exige manifestos oficiais de versão e origem, hashes dos tiles e processo histórico determinístico congelado. A saída precisa reproduzir os bytes ou coincidir exatamente em dimensões, CRS, transform, máscara NoData e valores raw válidos. P3_SUPPLIER_AUTHENTICATED exige declaração da autoridade com vínculo imutável à entrega ou ao SHA local. Compatibilidade de produto, semelhança de valores ou um bom ajuste não satisfazem nenhum dos dois critérios.

**Reconstrução** `UNRESOLVED`, sem tentativa. Não foi possível congelar a lista ordenada de tiles, a reprojeção, o alinhamento, a extensão, o resampler, o tratamento NoData, a escala, o dtype e as opções de criação. Hash reconstruído ausente. Identidade de bytes e de raster `NOT_TESTED`. Nenhum arquivo de terreno público foi baixado.

## Alternativas de pesquisa

| Alternativa | Disponibilidade documentada | O que falta para autenticar a substituição |
| --- | --- | --- |
| FathomDEM v1.0 Americas | Produto ~30 m, área compatível, EGM2008 e cm no registro | Identificar e autenticar tiles exatos, hashes, política de NoData e cobertura válida. Verificar licença para uso pretendido |
| FathomDEM v2.0 / FathomDEM+ v2.0 | IDs distintos no catálogo API, ambos com opção de 1″ | Entrega autorizada, documentação da codificação e do datum específicos, máscara, cobertura e origem das contribuições locais quando aplicável |
| FABDEM V1-2 | Dois arquivos regionais no catálogo Bristol. Doze polígonos de tiles intersectam o envelope local, S026 a S028 e W049 a W052 | Identificar bytes e NoData dos tiles, qualificar vertical e codificação da entrega e validar cobertura. O índice e o diretório usam grafias diferentes para S20 nos nomes dos ZIPs. [Índice oficial de tiles](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/FABDEM_v1-2_tiles.geojson) · [Diretório Bristol](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/) |
| Copernicus GLO-30 DGED 2022_1 | Produto de 30 m com datum e unidades públicos | Apenas controle DSM nesta auditoria. Seu conteúdo de superfície difere da base de terreno pretendida |

`AUTHENTICATED_REPLACEMENT_AVAILABLE=false`. Uma alternativa futura receberá identidade científica própria e `DEPLOYMENT_INPUT_MATCH=false` para o mosaico atual. Uma migração exige etapa de design explícita, checagem de independência, nova qualificação dos alvos e compatibilidade com implantação antes de qualquer afirmação de transferência. A validade Sentinel-2 ≥95% continua `UNMEASURED`.

## Auditoria de hardware

| Item | Observação |
| --- | --- |
| Plataforma | Windows AMD64 |
| GPU | NVIDIA T1000 8GB, 8.192 MiB |
| Driver e compatibilidade reportada | NVIDIA 596.51, CUDA 13.2 no `nvidia-smi` |
| Ambiente do projeto | Python 3.12.4, PyTorch 2.13.0+cpu, `torch.cuda.is_available()=False` |
| Ambiente CUDA isolado | Nenhum encontrado nos diretórios de ambiente do repositório e da raiz de dados consultados |
| A1 preservada de R1 | 264 canais, 20 blocos, 25.120.393 parâmetros. CPU FP32 batch 1 passou forward, backward e Adam |
| R2 | GPU `PENDING_ISOLATED_ENVIRONMENT`. Pico pareado `PENDING`. Zero sondagens de modelo e zero instalação ou modificação de pacotes |

## Solicitação pronta para o fornecedor ou custodiante

**Assunto — identificação da entrega de elevação `mosaico_fathom_30m_3857.tif`**

Precisamos autenticar a proveniência desta entrega para uma qualificação de supervisão altimétrica. O arquivo operacional chama-se `mosaico_fathom_30m_3857.tif` e tem SHA-256 `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`. A data de entrega, os arquivos originais e seus hashes ainda são desconhecidos. Poderiam fornecer:

1. O nome e a família exatos do produto de terreno entregue.
2. A versão, o release e, se aplicável, o ID do layer da API.
3. Os IDs dos tiles, arquivos ou pedidos originais, com datas e hashes disponíveis.
4. O CRS e datum horizontal da origem e da entrega final.
5. O datum ou superfície vertical, o tipo de altura, o modelo geoidal e a época aplicáveis.
6. A unidade armazenada, o dtype e eventuais fatores de escala e offset.
7. A unidade física de elevação após decodificação.
8. A semântica de NoData, máscara, água e zeros válidos.
9. O histórico de transformações verticais e, se disponíveis, a ordem de mosaicagem, os parâmetros de reprojeção e o software utilizado.
10. Um manifesto ou checksum oficial que vincule essas informações aos arquivos fornecidos e a este mosaico, diretamente pelo SHA-256 ou por uma cadeia de custódia com identificadores imutáveis.

Solicitação preparada, sem envio. `SUPPLIER_CONFIRMATION=PENDING`.

## Decisão, verificação e próximo passo

- **Fato.** Identidade dos bytes, CRS horizontal, armazenamento raw e regra de decodificação foram conferidos.
- **Inferência.** FathomDEM v1.0 Americas é compatível com a área e a escala esperadas.
- **Hipótese.** FathomDEM v1.0, v2.0, FABDEM ou outra origem podem explicar a entrega local.
- **Indeterminado.** Família, versão, tiles, unidade oficial, datum vertical e processo de geração do mosaico local.

O [script](../scripts/resolve_sr_m3_vertical_reference.py) selou recibo de execução, auditoria, linhagem, metadados de produto, inventário de substituição, hardware, manifesto e decisão. Os [testes](../tests/unit/test_sr_m3_vertical_reference_resolution.py) exercitam a separação entre P1/P3, a rejeição de aproximações, o vínculo de fornecedor, o isolamento e o verificador.

**SHA-256 do resultado** `f44e660e22154c4449686866f0a0afe2514e5df79778c117dad47d12c8cbf3b8`

Executar `.venv/Scripts/python.exe scripts/resolve_sr_m3_vertical_reference.py --verify`. O modo somente leitura autentica os artefatos e este relatório sem web, downloads, reconstrução, modelos, leitura PEC ou acesso a alvos I15.

O recibo `PASS` conferiu 9 arquivos selados, incluindo este relatório, e 19 entradas locais. Passaram Ruff, a checagem de formato, `git diff --check` e 80 testes, sendo 29 novos, 25 de R1, 12 de R0 e 14 de isolamento histórico. Quatro testes de R0 e R1 vinculados aos HEADs anteriores ficaram fora do recorte. A verificação de R2 reautenticou os dois resultados históricos no HEAD atual.

**Próxima etapa** `S02_I16A_M3_EXTERNAL_SOURCE_OR_PROVIDER_RESOLUTION`. Obter evidência oficial da entrega ou qualificar uma substituição de pesquisa com identidade própria. PEC, I15 e M3_CONFIRM permaneceram fechados. Não houve construção de corpus, cálculo de resíduo, inferência real, treinamento ou alteração em produção.
