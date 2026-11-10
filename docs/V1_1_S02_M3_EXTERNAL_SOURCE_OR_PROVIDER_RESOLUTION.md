# S02-I16A-M3-R3 — Proveniência externa e qualificação da base de pesquisa

## Decisão

| Trilha | Veredito | Efeito |
| --- | --- | --- |
| `TRACK_A_CURRENT_FATHOM_VERDICT` | `CURRENT_FATHOM_PENDING_PROVIDER` | `P1_PRODUCT_COMPATIBLE`. A identidade, a versão, os tiles de origem e a referência vertical do mosaico local seguem sem resolução. `CURRENT_FATHOM_USABLE_FOR_M3=false`. |
| `TRACK_B_RESEARCH_BASE_VERDICT` | `QUALIFIED` | `B4_RESEARCH_BASE_FULLY_QUALIFIED` para o FABDEM V1-2 como base de pesquisa não comercial com identidade própria. `AUTHENTICATED_REPLACEMENT_AVAILABLE=true`. |

`M3_R3_STATUS=PASS_AUTHENTICATED_RESEARCH_BASE`. O próximo estágio permitido é `S02_I16A_M3_BASE_TERRAIN_MIGRATION_DESIGN`. A base tem identidade distinta do insumo operacional, com `DEPLOYMENT_INPUT_MATCH=false` e `BASE_TERRAIN_MIGRATION_REQUIRED=true`. A licença pública restringe o uso comercial em produção.

## Baseline autenticada

A árvore estava limpa antes da criação dos artefatos R3. Na branch `feature/hydrology-sr-v1.1`, o HEAD, a referência local de origin e a consulta direta ao GitHub coincidiram.

| Entrada | Resultado ou SHA-256 |
| --- | --- |
| HEAD e origin | `8432d1256b1cb5c07ddf2beb2a86a8c458ad7686` |
| M3 R0, `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| M3 R1, `BLOCKED_VERTICAL_REFERENCE` | `e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65` |
| M3 R2, `BLOCKED_VERTICAL_REFERENCE` | `f44e660e22154c4449686866f0a0afe2514e5df79778c117dad47d12c8cbf3b8` |
| `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif`, 323.352.469 bytes | `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` |

A decodificação operacional confirmada pelo usuário continua definida em `scripts/fathom_values.py`. Ela mascara primeiro os valores raw inválidos, divide os válidos em `float32` por 100 e arredonda para duas casas uma única vez. A auditoria de cobertura usou somente a geometria horizontal do mosaico. Para o FABDEM, o código usou o metadado NoData e a máscara nativa.

## Trilha A — entrega Fathom operacional

| Evidência | Autoridade | Identificador imutável | Vínculo com a entrega | Produto | Versão | IDs de tiles | Datum | Unidades | NoData | Grau | Suficiente para P3 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GeoTIFF operacional autenticado e inventário R2 | Custódia local | SHA-256 da baseline | Identifica os bytes locais | Indeterminado | Indeterminada | Indeterminados | EPSG:3857 horizontal. Vertical indeterminado. | Regra operacional de decodificação | Sem definição da entrega | P1 | Não |
| Catálogo das Américas | Fathom | `10.5281/zenodo.14523356` | Ausente | FathomDEM Americas | v1.0 | Sem vínculo com tiles locais | EGM2008 para o catálogo | cm para o catálogo | Indeterminado | P1 | Não |
| Camadas estáticas | Fathom | `TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0` | Ausente | FathomDEM API | v2.0 | Sem vínculo com tiles locais | Indeterminado para a entrega | Indeterminadas | Indeterminado | P1 | Não |

A busca pública pelo nome do mosaico e o inventário de arquivos de entrega acessíveis em `D:/teste_fathom_SR`, combinados com a linhagem selada em R2, não identificaram um manifesto ou uma resposta vinculada ao SHA local ou à cadeia da entrega. `SUPPLIER_CONFIRMATION=PENDING`. [Catálogo FathomDEM Americas](https://zenodo.org/records/14523356) · [Camadas oficiais da API Fathom](https://api-docs.fathom.global/data/static_layers.html)

## Trilha B — FABDEM V1-2

| Campo | Evidência autenticada |
| --- | --- |
| Produto, versão, publicador e data | FABDEM V1-2, University of Bristol, publicado em 17 de janeiro de 2023 |
| Identidade | DOI `10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn`, repositório `s5hqmjcdj8yo2ibzi9b4ew3sn` |
| Tipo e processamento | `BASE_TERRAIN_30M_CLASS`. Estimativa de terreno com remoção de vieses de florestas e construções do Copernicus GLO-30, edição 2021_1. O changelog V1-2 descreve realinhamento e correções de reamostragem. |
| Grade nativa | 1 segundo de arco em cada eixo, `PixelIsPoint`. GeoTIFF COG de 3.600 × 3.600, `float32`, DEFLATE com preditor 2. |
| Referência horizontal | WGS 84, EPSG:4326 |
| Referência vertical | EGM2008, EPSG:3855, declarado no README V1-2 |
| Unidades | Metro na definição de EPSG:3855. Valores armazenados em metros, com escala 1 e offset 0. Os tiles não declaram uma unidade de banda separada. |
| NoData | Os 12 TIFFs oficiais declaram `-9999` na tag GDAL 42113. As máscaras GDAL coincidiram com a declaração. O README não enumera o valor numérico. A especificação GDAL documenta a semântica da tag. |
| Licença | CC BY-NC-SA 4.0. A pesquisa e o treino com finalidade não comercial são compatíveis. A redistribuição não comercial exige atribuição, aviso de licença e ShareAlike quando se compartilha material adaptado. Preservar a atribuição e o aviso do Copernicus. O uso comercial requer licença separada. A redistribuição de pesos de um modelo futuro fica fora desta análise. |

[Registro Bristol](https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/) · [README V1-2](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/readme.txt) · [Changelog](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/FABDEM-V1-2%20Changelog.pdf) · [Especificação NoData do GDAL](https://gdal.org/en/stable/drivers/raster/gtiff.html#nodata-value) · [Licença da release](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/license.txt) · [Texto legal CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en)

### Índice, arquivos e bytes

O índice oficial é uma `FeatureCollection` com 19.011 polígonos nominais de 1° em WGS 84 com ordem longitude, latitude. O campo `tile_name` identifica o tile. `file_name` e `zipfile_name` registram aliases do catálogo. SHA-256 do índice `1a624cd20fc888f38903c253c1a845c538cd2906bac82f812e040a4f08ed3f00`, igual ao de R2. A interseção de área positiva com o perímetro de Fathom reproduziu 12 IDs e foi congelada em `download_receipt.json` antes do primeiro download. [Índice oficial](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/FABDEM_v1-2_tiles.geojson)

O usuário autorizou os dois ZIPs regionais completos. Ambos foram preservados em `D:/teste_fathom_SR/S02-I16A-M3-R3/fabdem_v1_2/`. O HTTPS, tamanho e ETag vincularam as transferências ao catálogo. O Bristol não publicou SHA-256 para esses objetos na listagem consultada. Os SHA-256 abaixo são calculados localmente. A extração validou o CRC-32 de cada membro e preservou os bytes do TIFF. O recibo original retém os nomes com latitude de três dígitos do índice. O manifesto dos tiles registra também os nomes oficiais dos membros, que usam dois dígitos, e os caminhos finais. Os IDs do conjunto permaneceram os mesmos. [Listagem oficial dos objetos](https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/)

| Objeto | Bytes | SHA-256 | ETag |
| --- | ---: | --- | --- |
| `S30W050-S20W040_FABDEM_V1-2.zip` | 1.097.127.704 | `6464b6d2bfc71d0f591b1fb92aae2ee66b13c4d8e806cc8f5df08e0db74c6c56` | `"6390b81e-4164d718"` |
| `S30W060-S20W050_FABDEM_V1-2.zip` | 2.135.111.799 | `94f2ff249657d970f8830f1e13f50cb3ddd814414120ab6bcadb2c60bc905b93` | `"6390b7c6-7f433877"` |

| ID congelado | Arquivo oficial | ZIP | SHA-256 | CRS | Resolução | NoData | Fração válida no tile | Interseção nativa com Fathom (km²) | Status |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `S026W049` | `S26W049_FABDEM_V1-2.tif` | S30W050-S20W040 | `6d22a002bce620ef96e131bfc2a2815e3c550fa7737d637c9c32cdc3a73385d4` | EPSG:4326 | 1″ | −9999 | 100,0% | 0,000001 | Autenticado |
| `S026W050` | `S26W050_FABDEM_V1-2.tif` | S30W050-S20W040 | `57708c0f132764b992f7d406292cc87cea5961bf2739d13b615d65153c0140a5` | EPSG:4326 | 1″ | −9999 | 100,0% | 0,000001 | Autenticado |
| `S026W051` | `S26W051_FABDEM_V1-2.tif` | S30W060-S20W050 | `a83bc5aca0803050378a33dfd57ac0c85810f771916f3847b3add0e940d48d54` | EPSG:4326 | 1″ | −9999 | 100,0% | 0,000001 | Autenticado |
| `S026W052` | `S26W052_FABDEM_V1-2.tif` | S30W060-S20W050 | `cc7f71a63145b8f943f1219f39b55e8beb08ed0b3cbeb44806cd6a6a9fd17ba5` | EPSG:4326 | 1″ | −9999 | 100,0% | < 0,000001 | Autenticado |
| `S027W049` | `S27W049_FABDEM_V1-2.tif` | S30W050-S20W040 | `fcc825f7d563f8a6443ed4eec0c6febe2d96291ac1de185702cfc2c19095aa37` | EPSG:4326 | 1″ | −9999 | 100,0% | 11.045,107798 | Autenticado |
| `S027W050` | `S27W050_FABDEM_V1-2.tif` | S30W050-S20W040 | `d5cf763d624d6ff14166f3832c9f28b09a465c4a9c2d0d43b980637e4c7a57b8` | EPSG:4326 | 1″ | −9999 | 100,0% | 11.045,107798 | Autenticado |
| `S027W051` | `S27W051_FABDEM_V1-2.tif` | S30W060-S20W050 | `47e887474b1ebf6e4e1514dbc41023c3681ffd223c8f88cd4e21b20821295f51` | EPSG:4326 | 1″ | −9999 | 100,0% | 11.045,107798 | Autenticado |
| `S027W052` | `S27W052_FABDEM_V1-2.tif` | S30W060-S20W050 | `3e223c9f386d4ba23ae1f7d7db7179929965b49876443b27ff3b115f97eb367a` | EPSG:4326 | 1″ | −9999 | 100,0% | 0,000001 | Autenticado |
| `S028W049` | `S28W049_FABDEM_V1-2.tif` | S30W050-S20W040 | `3ea30ed99b7d1fb08c7974be67f2b1e61a8e707fdc408a5d0ad855566bbbe2b3` | EPSG:4326 | 1″ | −9999 | 100,0% | 10.949,390036 | Autenticado |
| `S028W050` | `S28W050_FABDEM_V1-2.tif` | S30W050-S20W040 | `5c5d3e83773c7aa1bc73434f856f77292c1f34649266cb311babb991b85cc202` | EPSG:4326 | 1″ | −9999 | 100,0% | 10.949,390036 | Autenticado |
| `S028W051` | `S28W051_FABDEM_V1-2.tif` | S30W060-S20W050 | `b7a713e82c7f29baf743b8acd2ff6f1cf9e6d3b1ec8dfe3e187306942d62899a` | EPSG:4326 | 1″ | −9999 | 100,0% | 10.949,390036 | Autenticado |
| `S028W052` | `S28W052_FABDEM_V1-2.tif` | S30W060-S20W050 | `eaa05e75dc54c03e4b9a666653a19f7569de704bcee6e8ed455f925a9439aa85` | EPSG:4326 | 1″ | −9999 | 100,0% | 0,000001 | Autenticado |

### Cobertura e viabilidade

- União nominal dos 12 polígonos do catálogo de **132.527,755 km²**. União nativa dos suportes dos GeoTIFFs de **132.527,912 km²**. A interseção nominal cobre os **65.990,199 km²** do perímetro operacional.
- A interseção nativa com pixels válidos mede **65.983,494 km²**, ou **99,989838%** do perímetro. Restam **6,706 km²** nas bordas fora do suporte nativo congelado. O registro `PixelIsPoint` desloca os limites em relação aos polígonos nominais.
- A interseção nativa contém **um componente contíguo** e **zero buracos NoData ou não finitos**. Todos os 12 tiles têm 12.960.000 pixels finitos válidos. Seis tiles contêm centros de pixel dentro do perímetro. Nos demais, o catálogo intersecta o perímetro em faixas marginais e o suporte nativo coincide apenas na borda ou em interseções subpixel. A auditoria JSON conserva a área recortada e a contagem por centro separadamente. Áreas calculadas em EPSG:6933.
- `QUALIFIED_TECHNICALLY_NOT_YET_SUFFICIENT_FOR_SPLITS`. A extensão permite planejar uma reprojeção determinística para uma futura grade, mas a disponibilidade de verdade independente precisa sustentar TRAIN, seis grupos e oito blocos DEV, dois grupos inéditos e oito blocos CONFIRM e a separação espacial recomendada de 2,24 km em R0. O tamanho dos blocos é 640 × 640 pixels. Nenhuma partição foi materializada.

## Solicitação pronta para o fornecedor ou custodiante

**Assunto — identificação da entrega de elevação `mosaico_fathom_30m_3857.tif`**

Precisamos autenticar a proveniência do arquivo `mosaico_fathom_30m_3857.tif`, SHA-256 `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`. Poderiam enviar o manifesto da entrega ou da cadeia de custódia, com o produto e versão exatos, ID de pedido, arquivos de origem, IDs dos tiles e respectivos checksums? Precisamos do CRS e datum horizontal da origem e da entrega, da referência vertical, do tipo de altura, do geóide e da época aplicável. Incluam o dtype, a unidade armazenada e a unidade física, a escala e o offset, a semântica de NoData e máscara e o tratamento de água e zeros válidos. Se houve transformações, pedimos a sequência de conversão vertical, reprojeção e mosaicagem com parâmetros e software, além de checksum ou outro identificador imutável que vincule essas informações a este arquivo ou aos seus insumos.

Solicitação preparada. O envio fica a cargo do custodiante do projeto.

## Isolamento e verificação

Sentinel mantém viabilidade de catálogo em PASS e validade conjunta de 95% sem medição. A1 em CPU FP32 batch 1 mantém os resultados anteriores de forward, backward e alocação Adam. A NVIDIA T1000 tem 8 GB e o PyTorch do projeto é CPU-only. O uso de memória GPU permanece pendente de ambiente isolado.

O R3 registrou zero leituras de elevação PEC, de targets I15 ou de M3_CONFIRM, zero comparações de altura entre bases, zero forwards reais e zero passos de treino ou otimização. A execução encerrou na qualificação da base, com o checkpoint, código e insumos de produção preservados.

`M3_EXTERNAL_SOURCE_RESOLUTION_RESULT_SHA256`

`792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33`

O [script](../scripts/resolve_sr_m3_external_base_source.py) grava os manifestos em `outputs/diagnostics/S02-I16A-M3-R3-external-source-or-provider-resolution/run01/`. O comando abaixo verifica hashes, tamanhos e mtimes em modo somente leitura, sem reexecutar a cobertura ou abrir rasters pelo GDAL.

```powershell
.venv/Scripts/python.exe scripts/resolve_sr_m3_external_base_source.py --verify
```

Os [testes R3](../tests/unit/test_sr_m3_external_base_source_resolution.py) passaram nos 23 casos e cobrem a separação das trilhas, a exigência de vínculo P3, a contagem de tiles, o bloqueio por evidência insuficiente e o isolamento. A execução das suítes anteriores e dos testes de isolamento no HEAD R3 obteve 134 aprovações. Seis casos de autenticação e verificação R0/R1/R2 exigem os HEADs históricos das próprias etapas e rejeitaram o HEAD R3.
