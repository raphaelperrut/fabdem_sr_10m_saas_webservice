# S02-I13C — expansão balanceada e holdout proxy

## 1. Objetivo

**I13C_STATUS = PASS.**

Expansão real dos sources Fathom e construção de holdout proxy balanceado, condicionado aos contratos I13B. A aquisição e selagem ocorreram em run02 após o usuário fornecer a pasta Drive e o grid. Run03 conclui tecnicamente a mesma execução após falha DNS em dois assets, com cópia byte a byte dos selos e reutilização dos 30 assets completos. A evidência da execução inicialmente bloqueada permanece intacta, com snapshots exatos dos três entregáveis então validados. I14 não foi iniciado.

## 2. Baseline

```text
BASELINE_HEAD = 672dba78141357eeff9adb8fd44c955c18c3e03b
MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256 = 75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac
MULTI_SOURCE_POLICY = BALANCED_TWO_GEOGRAPHY_10_PLUS_10
```

Branch `feature/hydrology-sr-v1.1`; origin local igual a HEAD. Baseline científico `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`; main/origin/main/v1.0.0 peeled `dd292f0060d234f19fc1a9ac9302231aac763d01`. Nenhum commit ou push.

## 3. Contracts authenticated

Autenticação antes da aquisição e novamente na continuação. I13B `PASS_DESIGN_ONLY`; contrato multi-source `75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac`; parent holdout `4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d`; loss `6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56`; scale `d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d`. Anchors, acquisition keys, exclusões, normalização e reference truth lock reautenticados. `TARGET_SCALE_M = 3.276184347757525`; loss e bootstrap congelados não foram alterados.

## 4. Storage/preflight

```text
FREE_D_BYTES = 398464040960
ESTIMATED_NEW_BYTES = 7207996051
REQUIRED_FREE_BYTES = 11157478712
DISK_PREFLIGHT_STATUS = PASS
```

Todos os novos rasters, GPKG, VRTs, assets, arrays e temporários estão em `D:/teste_fathom_SR/S02-I13C/`. Preflight conservador após membership e antes da primeira consulta; orçamento refinado pelos HEADs antes de GET. Fórmula: ceil(estimativa*1.25)+2 GiB. Repo contém código, testes, documentação e evidência pequena.

## 5. Current sources

Anchors originais reautenticados, sem modificação: Amapá `n00w052.tif`, SHA256 `1003831f4a76f4bee4d64ec76dc2692ba2004db65cc5ad3fdd19b41872148963`; RS `s30w052.tif`, SHA256 `9741b2905853d16669f7935141c5ee2f729498c597b0783b5bf8765324126ed9`. Cada anchor tinha nove blocos elegíveis. EPSG4326, int32, NoData -32768, scale1/offset0, centímetros, EGM2008, AREA_OR_POINT=Point.

## 6. Fathom acquisition

Discovery local inicial inspecionou treze rasters por bounds, sem entrar nas referências. Depois o usuário indicou [FATHOMDEM no Drive](https://drive.google.com/drive/folders/13eVkICfj7BRrjhshIlIy01zEH7nGMGJy). Primeiro foi obtido `fathom.gpkg` (520192 bytes, SHA256 `36daff14b7270e90160514b89b25125e585a1aff4c88475e5ab5fc228b2caacd`): 1969 polígonos EPSG4326. Todos os oito vizinhos foram comparados pelo polígono real, não somente por nome. Só três TIFFs foram adquiridos, na ordem permitida.

| Tile | Bytes | SHA256 | Origem |
| --- | ---: | --- | --- |
| n01w052.tif | 21425954 | `079fc0503d24f079b95c633eee700f74886bf6a5616348cc3f28eb454b641c57` | [Drive](https://drive.google.com/file/d/1O9JrCQlIfYOjMOEhQuBTRyUe_Zl6mwjN/view) |
| s31w052.tif | 13603443 | `a1d03db26f4fe6c618f1bceae6919f83526e578345047df2036ce092d30cb538` | [Drive](https://drive.google.com/file/d/1iBXObokjjPxhn0Ab0RyFhQOPSeAEh0sO/view) |
| s30w051.tif | 20185746 | `0720423f010d632364a954f0817b70e9a076be9c5f67770252f171d6beb9c1ab` | [Drive](https://drive.google.com/file/d/1XMe_zMKUY4JuTJzFhVlqGdZT0blCdxQA/view) |

Receipts de origem, timestamps, metadata e mapeamento estão em `drive-source-acquisition/`; run02 vincula-os em `drive_acquisition_provenance.json` e consolida todos os campos por candidato em `fathom_external_acquisition_manifest_v1.json`. Sem URLs assinadas persistidas. Provenance: USER_CONFIRMED_FATHOM; LOCAL_METADATA_AUTHENTICATED; DOWNLOAD_SOURCE_RECORDED; EXTERNAL_VENDOR_AUTHENTICATION_UNRESOLVED.

## 7. Candidate availability

| Grupo | Direção | Status no build | Edge |
| --- | --- | --- | ---: |
| FATHOM_AMAPA | NORTH | AVAILABLE_LOCAL | 978 |
| FATHOM_AMAPA | SOUTH | NOT_ATTEMPTED_AFTER_CAPACITY_REACHED | None |
| FATHOM_AMAPA | EAST | NOT_ATTEMPTED_AFTER_CAPACITY_REACHED | None |
| FATHOM_AMAPA | WEST | NOT_ATTEMPTED_AFTER_CAPACITY_REACHED | None |
| FATHOM_RS | SOUTH | REJECTED_MECHANICALLY | 1131 |
| FATHOM_RS | EAST | AVAILABLE_LOCAL | 1122 |
| FATHOM_RS | WEST | NOT_ATTEMPTED_AFTER_CAPACITY_REACHED | None |
| FATHOM_RS | NORTH | NOT_ATTEMPTED_AFTER_CAPACITY_REACHED | None |

`AVAILABLE_LOCAL` em run02 significa arquivo já materializado do Drive e reautenticado; os receipts vinculados registram o download anterior. Ordem Amapá NORTH/SOUTH/EAST/WEST; RS SOUTH/EAST/WEST/NORTH. Após capacidade suficiente, os demais não foram adquiridos. O manifesto contém acquisition keys, bounds esperados/reais, hashes, timestamps e motivos.

## 8. Mechanical rejection log

Somente RS SOUTH foi rejeitado: metadata compatível, porém geometria real ampliada mudou edge para1131. Motivo `BLOCK_EXTENSION_EDGE_CHANGED`. Rejeição individual seguida de EAST, sem reanchor, snap, resampling, reprojeção ou alteração de quotas.

## 9. RS south edge check

```text
RS_SOUTH_STATUS = REJECTED_MECHANICALLY
RS_SOUTH_RECALCULATED_EDGE = 1131
RS_SOUTH_REJECTION_REASON = BLOCK_EXTENSION_EDGE_CHANGED
```

Inspeção do raster real precedeu a rejeição e a aquisição de EAST. Edge congelado1122 foi mantido.

## 10. Accepted source-group members

```text
AMAPA_ACCEPTED_NEW_TILES = ['D:\\teste_fathom_SR\\S02-I13C\\fathom_amapa\\n01w052.tif']
RS_ACCEPTED_NEW_TILES = ['D:\\teste_fathom_SR\\S02-I13C\\fathom_rs\\s30w051.tif']
AMAPA_SOURCE_GROUP_MEMBER_COUNT = 2
RS_SOURCE_GROUP_MEMBER_COUNT = 2
```

Amapá: anchor+n01w052; RS: anchor+s30w051. Dois VRTs separados, RAW, sem escala, reprojeção, blend ou resampling. Anchors originais preservados; edge978/1122; índices negativos no norte do Amapá.

## 11. Source-group contracts

```text
SOURCE_GROUP_AMAPA_CONTRACT_SHA256 = 6cb78449a97c1a3285674d72145bc692ac41bf7d2e3811ab8a8ae7f6d40cf1a0
SOURCE_GROUP_RS_CONTRACT_SHA256 = ee74cb61888054bd574c2829e39dd2cfe767303b70ea6bbdcaa41aecb117c0ed
```

Schemas I13B verificados: membros/hashes, VRT, geometria, lattice, capacidade e exclusões. Contratos selados antes dos universos e da seleção.

## 12. Candidate universes

```text
CANDIDATE_UNIVERSE_AMAPA_SHA256 = c5407f4c15fe47da29729ca2a418fca9eb71d0b7f1790a6a420e74c22256c7bd
CANDIDATE_UNIVERSE_RS_SHA256 = 3cf152d38a6d609e86156cf0ba93fb6df598a5a8114d1c3e658b1e87ba52b6b7
```

Enumeração ancorada com bounds, complete/incomplete, masks RAW, suporte e overlap histórico. Exclusões TRAIN35, DEV8, EVALv2_20, I01, I06+buffer e footprints de diagnóstico congelados. Nenhum atributo de terreno, Sentinel, referência ou performance participou da elegibilidade.

## 13. Eligibility counts

```text
ELIGIBLE_COMPLETE_BLOCKS_AMAPA = 18
ELIGIBLE_COMPLETE_BLOCKS_RS = 18
BALANCED_CAPACITY_PASS = True
```

Dezoito elegíveis por geografia; excesso de uma não compensa outra. Sem segundo anel ou terceira geografia.

## 14. Deterministic membership10+10

```text
HOLDOUT_BLOCK_COUNT = 20
HOLDOUT_AMAPA_BLOCKS = 10
HOLDOUT_RS_BLOCKS = 10
SOURCE_SELECTED_WITH_MODEL_PERFORMANCE = False
REFERENCE_VALUES_USED_FOR_SELECTION = False
```

Seletor I13B: SHA256(canonical_JSON([42,source_group,source_group_contract_sha256,CRS,lattice_anchor,pixel_bounds])), crescente; qualified_id lexical em empate. Dez por grupo, concatenados Amapá+RS.

## 15. Membership seal

```text
BALANCED_HOLDOUT_MEMBERSHIP_SHA256 = 82a11c3b188d84c1a7b3df73a88265b043db88faf324e9cb649eec9b3f95df8f
```

Membership, source contracts e universos têm receipts causais anteriores ao primeiro query Sentinel. A continuação reutilizou exatamente o mesmo selo e as mesmas cenas; não executou nova enumeração, seleção ou query. `technical_interruption_receipt.json` preserva o código executado antes da alteração técnica e identidades dos arquivos promovidos/parciais. `technical_continuation_receipt.json` identifica o código continuador.

## 16. Sentinel acquisition

```text
SENTINEL_DOWNLOAD_COUNT = 32
SENTINEL_UNIQUE_ITEM_COUNT = 8
SENTINEL_UNIQUE_ASSET_COUNT = 32
BALANCED_HOLDOUT_SENTINEL_MANIFEST_SHA256 = 0336ec01e1354438a57407ea5df02083bf7e8deb8905f48f8c9f82642da8dcdc
```

Janela agosto2026, sentinel-2-l2a, cloud<=30, B04/B03/B02/B08. Paginação completa e sort local (cloud,datetime,id), primeiro item válido. 20 consultas/seleções seladas para8 cenas/32 assets, 4814750787 bytes de fonte. Downloads completos com If-Match, tamanho, SHA256 e raster válido antes da promoção. Quatro workers; recibo por asset. Dois arquivos promovidos pela execução anterior foram adotados somente mediante receipt de interrupção, bytes/hash, raster e HEAD com ETag/versão/tamanho idênticos. Parciais preservados e reinício em novo path; nunca cache válido.

## 17. Proxy construction

```text
TARGET_SEMANTICS = METERS_BY_CONSTRUCTION
TARGET_RECONSTRUCTION_MAX_ABS_ERROR_M = 9.5367431640625e-07
```

Operadores congelados reutilizados: T_native em metros; D3 mean3x3 estrito9/9 com acumulador float64 e saída float32; B_proxy por bilinear B0; R_target=T_native-B_proxy; identidade<=1e-5 m. Bandas Sentinel warp bilinear e escala0.0001 exatamente uma vez; NDVI=(NIR-RED)/(NIR+RED+1e-6), sem clip. Nenhum MAE B0, distribuição, magnitude ou dificuldade do holdout foi exportado.

## 18. Fathom scale verification

```text
FATHOM_SCALE_POLICY = USER_CONFIRMED_DIVIDE_BY_100
FATHOM_SCALE_APPLICATION_COUNT = 1
```

Exclusivamente `scripts/fathom_values.py`: RAW/máscara/NoData antes da divisão, /100 uma vez, round2, float32 metros. FathomValues bloqueia reaplicação; VRT permanece RAW. Referências não recebem essa conversão.

## 19. Shards

```text
SHARD_COUNT = 20
BALANCED_HOLDOUT_SHARD_MANIFEST_SHA256 = 7071ba6c4b13d20f2ebe1669853321e44685f2f03515cab11e132897592cbed4
```

Cada shard em D: contém B_proxy, red, green, blue, nir, ndvi, dem_valid_mask, T_native, R_target_m, proxy_valid; grid.json e shard.json vinculam grupo, bloco, membership, transform e assets. Somente finitude, máscaras e identidade mecânica foram verificadas.

## 20. Patch index

```text
PATCH_COUNT = 850
BALANCED_HOLDOUT_PATCH_INDEX_SHA256 = ab4022346008b38dd21563da84cb44f4d3a0ad5816ed057c8c3e3dc499d82e78
```

Support160, core128, halo16, stride128 e margem84 conforme helper congelado. Identificadores únicos; cada patch vincula source_group, bounds e identidade do shard.

## 21. Holdout manifest

```text
BALANCED_PROXY_HOLDOUT_MANIFEST_SHA256 = bf38ea6ea92d0307a07d88dd8b29509b1c902f76246b6d78236ca33bc883e83b
```

Manifesto vincula membership, Sentinel, shards, patch index, source contracts, universos, normalização e scale congelados.

## 22. Locks

```text
HOLDOUT_LOCK_STATUS = LOCKED_UNTIL_M2_DEV_SELECTION
```

Lock vincula membership e holdout manifest. Sem liberação de avaliação, sem forward. `--attempt run03 --verify` autentica em modo somente leitura; execução final comparou bytes e mtimes antes/depois.

## 23. Reference blinding

```text
REFERENCE_VALUES_BLINDED = True
REFERENCE_TRUTH_LOCK_STATUS = LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION
```

Dezessete referências autenticadas somente por bytes/locks. Nenhuma leitura de elevações ou uso dos footprints para aquisição/seleção. REFERENCE_USED_FOR_M2_TRAINING, DEV_SELECTION, PROXY_HOLDOUT_SELECTION e LOSS_DESIGN permanecem false.

## 24. Zero forwards/training

```text
M1_NEW_HOLDOUT_FORWARDS = 0
M2_NEW_HOLDOUT_FORWARDS = 0
OLD_EVAL_V2_NEW_FORWARDS = 0
TRAINING_EXECUTED = False
OPTIMIZER_STEPS = 0
```

Checkpoint M1 autenticado por hash, sem deserialização. Nenhum novo checkpoint, optimizer ou treino.

## 25. Validation

322 testes passaram (41 I13C +281 anteriores): I08/I09/I10/I11/I12/I13/I13A/I13B/I13C e errata relativa. Ruff passou; format --check:115 arquivos; git diff --check passou. Integração real exige sources, Sentinel, shards e lock reais; testes sintéticos não substituem essa evidência. Receipts finais vinculam código, testes, relatório e verificação somente leitura. A evidência inicial bloqueada é verificável contra snapshots exatos de código/testes/relatório; não foi reescrita para representar o novo resultado.

## 26. Limitations

Origem é a pasta fornecida pelo usuário, com produto e metadata localmente autenticados; autenticação externa do fornecedor permanece unresolved. Holdout proxy, sem claim truth PEC A e sem performance avaliada. Continuação foi técnica, mantendo todos os selos científicos. Parciais anteriores permanecem em D: como evidência e não contam como cache. Nenhuma política científica foi adaptada. Run02 permanece registrado como BLOCKED_SENTINEL_ACQUISITION por getaddrinfo failed; run03 não reexecutou enumeração, seleção ou consultas Sentinel. A linhagem está em technical_prior_attempt.json e o hash da membership é idêntico entre as duas tentativas.

## 27. Decision

```text
I13C_STATUS = PASS
CLAIM_SCOPE = BALANCED_MULTISOURCE_PROXY_HOLDOUT_BUILT_AND_LOCKED
```

Resultado derivado somente do decision/manifest/receipts reais de run03. A tentativa inicial permanece registrada como bloqueada antes de receber a origem Drive.

## 28. Next stage

```text
NEXT_STAGE = S02_I14_FIRST_M2_WEIGHTED_LOSS_TRAINING
```

I14 não iniciado. Treinamento e seleção M2 pertencem à próxima etapa; holdout permanece bloqueado até M2 dev selection.
