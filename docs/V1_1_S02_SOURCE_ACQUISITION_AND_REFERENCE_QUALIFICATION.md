# S02-I13A — source acquisition and blinded reference qualification

## 1. Objetivo

Qualificar os novos Fathom e inventariar as referências declaradas PEC A sem
abrir uma comparação altimétrica. Execução local de 21/10/2026.

**I13A_STATUS = BLOCKED_MULTI_SOURCE_HOLDOUT_DESIGN_REQUIRED.** Cada source
individual fornece nove macroblocos elegíveis; nenhum satisfaz o mínimo de vinte.
Não houve seleção de source, combinação de sources, aquisição Sentinel, construção
de shards ou execução de modelos. O inventário e a reserva das referências foram
concluídos.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD publicado do I13:
`e4d62c3af80f28c022a7fe47c13ba5215ca9e46f`.

```text
I13_STATUS = BLOCKED_NEW_COMPATIBLE_SOURCE_REQUIRED
M1_RESULT = REJECT_PROXY
LOSS_CONTRACT_SHA256 = 6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56
HOLDOUT_CONTRACT_SHA256 = 4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d
```

Autenticação completa I09: 886 arquivos; 158 registros dos manifests históricos
I10–I12, reconhecendo exclusivamente os 22 tombstones autorizados do I13.
Checkpoint M1 selecionado, epoch30 e checkpoint legado preservados e autenticados
por hash, sem desserialização para inferência. O source histórico mantém SHA256
`049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.

Os produtos imutáveis do I13 foram autenticados pelos hashes do manifest original;
seus quatro deliverables de código/documentação foram autenticados nos blobs do
commit publicado. Isso permite editar o código no I13A sem falsificar uma
identidade histórica. Nenhum manifest I09–I13 foi reescrito.

## 3. Fathom /100 contract

```text
FATHOM_SCALE_POLICY = USER_CONFIRMED_DIVIDE_BY_100
FATHOM_SCALE_RULE_SOURCE = USER_CONFIRMED_OPERATIONAL_RULE
FATHOM_SCALE_FACTOR = 0.01
FATHOM_SCALE_DIVISOR = 100
FATHOM_SCALE_APPLICATION_COUNT = 1
FATHOM_SCALE_CONTRACT_SHA256 = d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d
```

Contrato em `outputs/diagnostics/S02-I13A-source-acquisition/fathom_scale_contract.json`.
A origem da regra continua sendo a instrução operacional explícita do usuário.
Os novos arquivos têm metadata local corroborante (`VERTICAL_UNITS=centimeters`);
isso não transforma a instrução em documentação externa do fornecedor.

Conversão centralizada em `scripts/fathom_values.py`:

```python
T_native[valid] = np.round(raw[valid].astype(np.float32) / np.float32(100.0), 2)
```

Mask, NoData e finitude são resolvidos no domínio RAW. A saída float32 usa NaN
nos pixels inválidos. `FathomValues` registra domínio e contador; a conversão
aceita somente RAW/0 e retorna METERS/1. Reaplicar sobre METERS ou contador 1
bloqueia. Metadata scale/offset é auditada, nunca aplicada adicionalmente.

Contador 1 descreve o contrato e os testes sintéticos. Os rasters reais foram
inventariados em RAW, sem materializar arrays T_native, pois não há holdout elegível.

## 4. Storage policy

Diretórios preparados em `D:/teste_fathom_SR/S02-I13A/`:
`source_inventory`, `reference_inventory`, `sentinel_cache`, `holdout_shards`, `tmp`.
Todos os futuros dados volumosos deste estágio devem permanecer nessa raiz.
Nenhum raster original foi copiado ou alterado. Os produtos JSON de auditoria
somam aproximadamente 356 KiB no repositório.

Espaço livre medido no D: `398526701568` bytes, aproximadamente `371.157 GiB`.
Preflight de construção: `NOT_REACHED_NO_SINGLE_SOURCE_WITH_20_BLOCKS`.
Estimativa e REQUIRED_FREE permanecem null, pois não há membership nem assets
Sentinel definidos. A fórmula implementada e testada permanece
`ceil(estimated_new_bytes * 1.25) + 2 GiB`, incluindo raw Sentinel, cache shared,
aligned arrays, shards, temporários e metadata. Espaço livre isolado não é um PASS.

## 5. Fathom inventory

| Grupo | Arquivo absoluto | Bytes | Shape H × W |
| --- | --- | ---: | --- |
| FATHOM_AMAPA | `D:/teste_fathom_SR/fathom_treinamento/fathom_amapa/n00w052.tif` | 21155114 | 3600 × 3600 |
| FATHOM_RS | `D:/teste_fathom_SR/fathom_treinamento/fathom_rs/s30w052.tif` | 21048795 | 3600 × 3600 |

```text
FATHOM_AMAPA_FILE_COUNT = 1
FATHOM_RS_FILE_COUNT = 1
FATHOM_AMAPA_SHA256 = 1003831f4a76f4bee4d64ec76dc2692ba2004db65cc5ad3fdd19b41872148963
FATHOM_RS_SHA256 = 9741b2905853d16669f7935141c5ee2f729498c597b0783b5bf8765324126ed9
```

Ambos: GeoTIFF, uma banda int32, NoData `-32768`, máscara GDAL derivada de
NoData, scale 1, offset 0. Compression, blocagem, overviews, WKT completo,
bounds, tags, sidecars e SHA256 individuais estão em `raster_inventory.json`.
A descoberta percorreu as quatro pastas e tentou abrir formatos desconhecidos
com GDAL; nenhum raster candidato ilegível ou adicional foi encontrado.

## 6. Reference inventory

```text
REFERENCE_AMAPA_FILE_COUNT = 16
REFERENCE_RS_FILE_COUNT = 1
```

Amapá: os 16 arquivos `0243-*.tif` em `D:/teste_fathom_SR/referencias/amapa/`.
RS: `D:/teste_fathom_SR/referencias/rio_grande_do_sul/MDT_MI 2952-4-NE.tif`.
Todos são GeoTIFF de uma banda float32, NoData None, scale 1, offset 0,
band unit não declarada, mask flags `all_valid`. SHA256, bytes, shape, WKT,
affine, layout e cobertura de cada arquivo estão selados no inventário.

Somente máscaras GDAL foram contadas. `all_valid` não autentica ausência de
sentinelas numéricos ou NaN não declarados nas elevações; essas bandas não foram
amostradas. Hashes foram calculados por leitura de bytes, sem estatística altimétrica.

## 7. CRS/EPSG audit

| Grupo | EPSG real | CRS / unidade horizontal |
| --- | --- | --- |
| FATHOM_AMAPA | 4326 | WGS 84, graus |
| FATHOM_RS | 4326 | WGS 84, graus |
| REFERENCE_AMAPA | 31976, em todos os 16 | SIRGAS 2000 / UTM zone 22N, metros |
| REFERENCE_RS | 31982 | SIRGAS 2000 / UTM zone 22S, metros |

```text
FATHOM_AMAPA_EPSG = 4326
FATHOM_RS_EPSG = 4326
REFERENCE_AMAPA_EPSGS = [31976]
REFERENCE_RS_EPSGS = [31982]
```

`CRS.to_epsg()` resolveu os 19 arquivos: `EPSG_RESOLUTION=EXACT` na
nomenclatura solicitada. Não se inferiu EPSG pelo nome. O WKT original foi
preservado. A implementação mantém EPSG null/WKT quando a resolução falha.

## 8. Pixel-size audit

| Grupo | abs(a), abs(e), unidades nativas | Ground spacing aproximado em m |
| --- | --- | --- |
| FATHOM_AMAPA | 0.0002777777777777785°, 0.0002777777777777778° | 30.7150766171–30.9220807763 |
| FATHOM_RS | 0.0002777777777777785°, 0.0002777777777777775° | 26.8017818352–30.7923451370 |
| REFERENCE_AMAPA | 2.4999999999589604–2.4999999999590927 m nos dois eixos | 2.5009038208–2.5010004000 |
| REFERENCE_RS | 2.5 m, 2.5 m | 2.5008792280–2.5009305163 |

```text
FATHOM_AMAPA_PIXEL_SIZE = [0.0002777777777777785, 0.0002777777777777778] degrees
FATHOM_AMAPA_GROUND_SPACING_M = [30.71507661711496, 30.922080776318268]
FATHOM_RS_PIXEL_SIZE = [0.0002777777777777785, 0.0002777777777777775] degrees
FATHOM_RS_GROUND_SPACING_M = [26.801781835175262, 30.792345137023506]
REFERENCE_RS_PIXEL_SIZES = [[2.5, 2.5]] metres
```

`REFERENCE_AMAPA_PIXEL_SIZES` contém os 16 pares exatos no `decision.json`;
a faixa acima preserva a pequena variação de representação do affine, sem
substituí-la por resolução inferida do nome. Classe de resolução real das
referências: aproximadamente 2,5 m nativos. Isso não é autenticação de truth10m.

Affine a positivo, e negativo, b=d=0, pixels quadrados nas unidades nativas nos
19 rasters. Os Fathom têm anisotropia física dependente da latitude; graus não
foram tratados como metros. Ground spacing foi calculado por geodésicas no
elipsoide WGS84, nos cantos, meios das bordas e centro. A geometria de macroblocos
reutiliza os extremos conservadores do operador I08/I13.

## 9. Fathom numeric semantics

```text
FATHOM_AMAPA_METADATA_SCALE = [1.0]
FATHOM_RS_METADATA_SCALE = [1.0]
FATHOM_AMAPA_METADATA_SCALE_CONFLICT = false
FATHOM_RS_METADATA_SCALE_CONFLICT = false
FATHOM_AMAPA_NUMERIC_SEMANTICS = USER_CONFIRMED_RAW_DIVIDE_BY_100
FATHOM_RS_NUMERIC_SEMANTICS = USER_CONFIRMED_RAW_DIVIDE_BY_100
```

Metadata scale=1 é armazenamento RAW e não substitui /100. Scale 0.01,
quando declarada, é registrada sem nova multiplicação; escalas diferentes ou
offset não zero bloqueiam conversão até explicação. A regra alcança também
reconstruções futuras do source histórico por `native_meters`; os bytes do corpus
I09 e seus parâmetros de normalização permanecem congelados.

## 10. Reference numeric semantics

`REFERENCE_RAW_TO_METERS_POLICY=FROM_REFERENCE_METADATA_OR_EXPLICIT_CONTRACT`.
Nenhuma referência recebeu /100 ou outra transformação numérica. Nos 17 arquivos,
`REFERENCE_VERTICAL_UNIT_STATUS=UNAUTHENTICATED`: unidade horizontal UTM não
autentica unidade vertical, e magnitude das elevações não foi usada para inferência.

## 11. Source provenance

```text
SOURCE_IDENTITY_CONTEXT = USER_CONFIRMED_FATHOM
FATHOM_AMAPA_SOURCE_PROVENANCE = AUTHENTICATED
FATHOM_RS_SOURCE_PROVENANCE = AUTHENTICATED
```

Autenticação local limitada às declarações embutidas `INSTITUTE=Fathom` e
`LAYERID=TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0`, além de bytes,
grid e regra operacional. v2.0 é texto real da metadata; não se inventou data de
aquisição, cadeia de fornecimento ou certificação externa. O sidecar Fathom RS
contém apenas estatísticas preexistentes, excluídas dos resumos/decisões.

## 12. Reference provenance

```text
REFERENCE_AMAPA_QUALITY_PROVENANCE = USER_DECLARED_ONLY
REFERENCE_RS_QUALITY_PROVENANCE = USER_DECLARED_ONLY
```

A declaração `PEC A, escala 1:25.000, ET-CQDG` permanece
`USER_DECLARED_REFERENCE_CLASS`. A busca recursiva documental encontrou somente
o `.aux.xml` do RS, sem certificação de qualidade, unidade vertical ou datum.
Não foram encontrados relatórios, PDFs, README ou sidecars documentando PEC A.
Estatísticas preexistentes no XML não foram usadas para qualificar a referência.

## 13. Vertical datum

Fathom Amapá/RS: `VERTICAL_DATUM=EGM2008` e `VERTICAL_UNITS=centimeters`
autenticados como metadata local. Campo explícito adicional geoid/height_type
não está presente; não se inferiu por localização.

```text
REFERENCE_AMAPA_VERTICAL_DATUM = UNAUTHENTICATED
REFERENCE_RS_VERTICAL_DATUM = UNAUTHENTICATED
```

O CRS horizontal SIRGAS 2000 não autentica datum vertical. Essa lacuna não impede
a reserva blindada, mas impede claims altimétricos absolutos futuros sem resolução.

## 14. Grid/mosaic compatibility

```text
FATHOM_AMAPA_GRID_ALIGNMENT = EXACT
FATHOM_RS_GRID_ALIGNMENT = EXACT
```

Cada grupo contém um arquivo; não foi necessário materializar VRT ou mosaico.
O código testa CRS, affine, orientação, fase inteira, dtype, NoData, overlaps e
gaps. O teste sintético VRT mantém valores RAW/máscaras, sem reprojeção,
resampling ou escala. Sobreposição não autenticada e gaps retangulares bloqueiam.

Os novos Fathom preservam a classe nominal nativa 1ARCSEC autenticada em metadata,
o contrato RAW/100 e D3/B0 scale-recursive 3x no grid nativo. Não se exigiu 3857,
não se reprojetou o DEM e não se inventou tolerância percentual. O suporte físico
X/Y difere do histórico (28.2454–28.9007 m), especialmente no RS; não se afirma
igualdade isotrópica. Qualificação técnica não elimina o requisito de vinte blocos.

## 15. Old-footprint overlap

Em ambos os sources, interseção geométrica de área positiva = false com cada
grupo: TRAIN35, DEV8, PROXY_EVAL20, I06_BUFFER e M2_INFLUENCING_DIAGNOSTICS.
Polígonos densificados foram transformados do CRS original ao CRS de cada source;
os nomes das pastas não participaram da conclusão. O registro reutilizado do I13
cobre as ROIs I01, I06 com buffers e os 63 blocos completos do corpus/diagnósticos.

`OLD_EXPERIMENT_SPATIAL_OVERLAP_SELECTED_SOURCE=null`, pois não existe source
selecionado. Os resultados por candidato estão em `source_qualification.json`.

## 16. Reference/Fathom geometry overlap

Fathom Amapá intersecta as 16 referências Amapá: cobertura de bounds da referência
aproximadamente 96.9518%–100%, conforme o tile. Fathom RS intersecta a referência
RS com aproximadamente 100%. Pares entre regiões não têm interseção.

`FATHOM_AMAPA_REFERENCE_OVERLAP` e `FATHOM_RS_REFERENCE_OVERLAP` estão detalhados
por arquivo no `decision.json` e `reference_fathom_geometry_overlap.json`.
Frações/áreas foram calculadas com polígonos densificados em projeção local
equivalente; pequenas ultrapassagens de 1 por ~1e-15 são ruído numérico.
São coberturas de bounds, não garantia de cobertura de máscara ou de qualidade.
Não houve alinhamento, resampling, amostragem ou diferença de elevação.

## 17. Eligible macroblocks

| Source | Edge pixels | Menor edge físico aproximado | Completos | Parciais descartados | Elegíveis após máscaras/exclusões |
| --- | ---: | ---: | ---: | ---: | ---: |
| FATHOM_AMAPA | 978 | 30.0393 km | 9 | 7 | 9 |
| FATHOM_RS | 1122 | 30.0716 km | 9 | 7 | 9 |

```text
ELIGIBLE_COMPLETE_BLOCKS_FATHOM_AMAPA = 9
ELIGIBLE_COMPLETE_BLOCKS_FATHOM_RS = 9
```

Regra: `ceil(max(30000/min_ground_spacing, 6*160)/3)*3` pixels. O lattice
começa na origem nativa; edge1065 histórico não foi reutilizado. A máscara RAW
dos nove blocos completos de cada source é integralmente válida e não há exclusões
intersectantes. A contagem depende somente de geometria, máscaras e exclusões.
Mesmo antes das máscaras/exclusões, o limite de cada source já era nove.

## 18. Selected source

```text
SOURCE_ACQUISITION_STATUS = INVENTORIED_SINGLE_SOURCE_EXTENT_INSUFFICIENT
SELECTED_SOURCE_GROUP = NONE
SELECTED_SOURCE_SHA256_OR_MOSAIC_ID = null
SOURCE_SELECTED_WITH_MODEL_PERFORMANCE = false
REFERENCE_VALUES_USED_FOR_SELECTION = false
```

A função I13 mantém prioridade geográfica I12 e ordenação por SHA256 da identidade
canônica, condicionadas a >=20 blocos individuais. Não se juntaram os nove blocos
Amapá aos nove RS. Não houve alteração da loss ou da normalização.

## 19. Holdout membership

`HOLDOUT_BLOCK_COUNT=0`. Membership não foi inventada. Os manifests de source,
membership, Sentinel, shards e patch index contêm recibos `NOT_BUILT`, explicitamente
`artifact_created=false`, com o motivo do bloqueio. Seus hashes de arquivos de
recibo não são publicados como hashes de um holdout válido: os quatro hashes
`NEW_HOLDOUT_*` de dados permanecem null.

O seletor reutilizado/testado exige exatamente vinte e ordena
`SHA256(canonical_JSON([42, source_identity, CRS, transform, pixel_bounds]))`.
Não se promoveu borda parcial e não se usou performance ou elevação de referência.

## 20. Sentinel

Aquisição não alcançada, downloads=0. Contrato I12 copiado em `validation.json`:
sentinel-2-l2a, 01–31/08/2026 UTC, cloud<=30, B04/B03/B02/B08, paginação
completa, ordenação local cloud/datetime/id, primeiro item válido. Seleção e
cache I09 não foram modificados. O cache novo reservado é no D:, e reutilização
futura requer autenticação da identidade real e hash do asset.

## 21. Proxy construction

Não executada nos dados reais. O pipeline I13 usa a função canônica antes de D3:
RAW → mask → /100 → round2 → T_native float32 → D3 → bilinear B0 → residual.
D3 mantém média aritmética 3×3, 9/9, acumulador float64, saída float32.
Reconstrução exige erro <=1e-5 m. Sentinel mantém escala float32 0.0001 uma vez
e NDVI sem clipping com epsilon float32 1e-6.

## 22. Scale-once validation

Testes 0→0; 1→0.01; 100→1; 12345→123.45; -150→-1.50; 999→9.99.
Também: arredondamento após conversão, NoData antes da escala, máscara preservada,
float32, domínio/contador, rejeição de double scale e metadata conflitante.
Teste sintético end-to-end constante: RAW10000 → T100 m → D3 100 m → B0 100 m
→ R0 m, erro de identidade zero. Teste não constante verifica D3 após round2,
suporte inválido 9/9 e separação entre escalas Fathom/Sentinel.

## 23. Shards

Nenhum shard foi criado. Destino reservado em
`D:/teste_fathom_SR/S02-I13A/holdout_shards/`.
O pipeline I13 registra fator0.01, contador1 e domínioMETERS no grid/provenance.
Não houve resumo da distribuição de targets, dificuldade de terreno ou erro B0.
support160/core128/halo16/stride128 e normalização TRAIN-only I09 seguem fixos;
`TARGET_SCALE_M=3.276184347757525`.

## 24. Locks

```text
HOLDOUT_LOCK_STATUS = NOT_BUILT
REFERENCE_TRUTH_LOCK_STATUS = LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION
M1_NEW_HOLDOUT_FORWARDS = 0
M2_NEW_HOLDOUT_FORWARDS = 0
OLD_EVAL_V2_NEW_FORWARDS = 0
```

`holdout_lock.json` desabilita avaliação e registra o estado exigido quando
construído: `LOCKED_UNTIL_M2_DEV_SELECTION`. Não afirma ter selado dados inexistentes.
`reference_truth_lock.json` vincula os hashes das 17 referências ao contrato de
reserva, com zero leitura de bandas de elevação e zero comparações altimétricas.

## 25. Independent reference reserve

```text
REFERENCE_VALUES_BLINDED = true
REFERENCE_USED_FOR_M2_TRAINING = false
REFERENCE_USED_FOR_M2_DEV_SELECTION = false
REFERENCE_USED_FOR_PROXY_HOLDOUT_SELECTION = false
REFERENCE_USED_FOR_LOSS_DESIGN = false
INDEPENDENT_ELEVATION_REFERENCE_AVAILABLE = POTENTIALLY_YES
```

Contrato `independent_reference_holdout_contract_v1.json` criado para
`INDEPENDENT_30_TO_10_ALTIMETRIC_VALIDATION`. Não há declaração de
`INDEPENDENT_10M_TRUTH=TRUE`, nem resampling das referências.

## 26. Validation

Ruff em scripts/tests: PASS; format --check: 111 arquivos já formatados;
testes novos e suíte pertinente I08–I13/M1/loss/corpus: **230 passed**;
git diff --check: PASS. Evidência final em
`code_validation.json` e `post_validation_authentication.json` na raiz do inventário.
Os checks incluem geometria CRS geográfica/projetada, EPSG não resolvido, affine,
spacing geodésico, fases de grid, VRT sem resampling, masks/NoData, blinding,
provenance, requisito de source único, ordenação determinística, storage D:,
preflight e operadores/contratos congelados. A verificação final reautentica os
inputs e os manifests selados por SHA256.

Reprodução do inventário: `.venv/Scripts/python.exe scripts/qualify_sr_new_sources.py`.
Saída é exclusive-create; não sobrescrever evidência existente. Verificação:
`.venv/Scripts/python.exe scripts/qualify_sr_new_sources.py --verify`.
Os JSON pequenos estão em
`outputs/diagnostics/S02-I13A-source-acquisition/`, ignorados pelo Git conforme a
política existente. Apenas scripts, testes e este relatório integram o diff.
Nenhum commit ou push.

## 27. Limitations

As declarações embutidas dos Fathom não são certificação externa de fornecedor.
As referências não possuem comprovação documental PEC A, unidade vertical ou
datum nos arquivos disponibilizados. Máscara `all_valid` não valida elevações
não abertas. Cobertura calculada usa bounds. Ground spacing é aproximado;
o RS tem anisotropia física em longitude/latitude. Nenhuma dessas observações foi
resolvida por comparação altimétrica.

Sem source individual com vinte blocos, não se alcançaram Sentinel, preflight
de construção, proxy, index ou selagem. O comando I13A termina no inventário
bloqueado deste conjunto; um futuro source elegível exigirá a continuação das
fases seladas I13 com o storage externo contratado. Não existe resultado M2 nem
claim de melhoria de acurácia.

## 28. Next stage

```text
I13A_STATUS = BLOCKED_MULTI_SOURCE_HOLDOUT_DESIGN_REQUIRED
NEXT_STAGE = S02_I13B_MULTI_SOURCE_HOLDOUT_DESIGN
FUTURE_REFERENCE_STAGE = S02_POST_M2_INDEPENDENT_REFERENCE_VALIDATION
```

Não iniciar I14. O desenho multi-source requer pré-registro próprio; os dados
disponíveis fornecem apenas dezoito blocos completos mesmo somados. Após eventual
M2 e checkpoint escolhido por DEV, congelar o one-shot proxy e pré-registrar o
operador de comparação da truth antes de abrir resultados contra as referências.
