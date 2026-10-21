# S02-I13 — novo holdout proxy independente

## 1. Objetivo

Remover exclusivamente os checkpoints intermediários autorizados e procurar source
compatível para construir um holdout independente de 20 macroblocks. Resultado:
**BLOCKED_NEW_COMPATIBLE_SOURCE_REQUIRED**. O cleanup passou; o holdout não foi construído.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD inicial/final
`d3efce9558f614a551634d19448e85a7a2cc39ad`.
Baseline científico histórico `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`.
`main`, `origin/main` e `v1.0.0^{}` preservados em
`dd292f0060d234f19fc1a9ac9302231aac763d01`.
M1 continua **REJECT_PROXY**; nenhuma interpretação de gate foi modificada.

## 3. Checkpoint cleanup authorization

Autorização explícita I13, seções 3–8. A lista canônica foi exclusivamente
`outputs/diagnostics/S02-I12-cleanup/optional_large_candidates.json`, autenticada
contra o manifest final I12: categoria `INTERMEDIATE_M1_CHECKPOINTS`, classificação
`OPTIONAL_LARGE_ARTIFACT`. Nenhuma outra categoria OPTIONAL foi removida.
A raiz utilizada é a definida nas seções 63–64 do contrato I13:
`outputs/diagnostics/S02-I13-new-unseen-proxy-holdout/cleanup/`.

## 4. Cleanup dry-run

`CHECKPOINT_CLEANUP_DRY_RUN_DELETED = 0`.
Foram elegíveis 22 arquivos, 6.460.967.282 bytes = **6.01724468357861 GiB**.
Plano `intermediate_checkpoint_cleanup_plan.json`, SHA256:
`e48efa0a47f8525abf24cb71a08f9669a9c312262d2252f6633055f7ef55f3cd`.

O plano registrou path, filename, epoch, tamanho, SHA256, DEV metric,
optimizer_steps históricos, logical model hash, referências e custo científico.
A leitura foi somente de metadados dos arquivos existentes, com `torch.load`
CPU/weights_only/mmap; nenhum modelo ou optimizer foi instanciado/restaurado.

## 5. Checkpoint deletion

Apply executado com `--category intermediate-m1-checkpoints --plan-sha256` e o
hash acima, após o dry-run. Foram removidos exatamente os 22 arquivos planejados:
epochs 01, 02, 03, 04, 05, 08, 09, 11, 12, 13, 14, 15, 16, 18, 19, 21, 22,
23, 25, 26, 28 e 29. Revalidação de path, classificação, tamanho, SHA e proteção
tracked/canonical antes de cada unlink; eventos de intenção/conclusão persistidos.

`CHECKPOINT_FILES_DELETED = 22`; `CHECKPOINT_GIB_DELETED = 6.01724468357861`.
A estimativa do usuário, 6.92 GiB, supera o conjunto real em
0.90275531642139 GiB. Nenhum arquivo adicional foi incluído para atingir essa estimativa.

## 6. Disk before/after

| Medida no volume do workspace | GiB livres |
| --- | ---: |
| Antes do apply | 6.161186218261719 |
| Imediatamente após os unlinks | 12.12887191772461 |

Os bytes removidos são medidos por arquivo. A variação de espaço livre também
reflete atividade do sistema e metadados; não é usada para inferir bytes deletados.

## 7. Preservation audit

Após o cleanup, 15.052 arquivos do inventário anterior foram verificados,
aceitando somente 22 ausências com tombstones exatos path/SHA/tamanho.
`TRACKED_FILES_DELETED = 0`; arquivos tracked e outputs S01/S02-I01–I12 preservados.

Preservados fisicamente `selected_checkpoint.pt` e a cópia canônica `epoch30.pt`,
ambos SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`.
Preservados selected_checkpoint_metadata.json, checkpoint_selection.json,
training/dev histories, epoch_order_hashes, predictions persistidas, errata01,
relatórios e diagnósticos derivados I11.
Checkpoint legado autenticado:
`47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.

Os manifests históricos permanecem byte a byte inalterados. A autenticação
aditiva aceita apenas os tombstones `INTENTIONALLY_REMOVED_AFTER_I11_DIAGNOSIS`.
Custo: **LOSS_OF_REEXECUTABLE_INTERMEDIATE_EPOCH_STATE**. Os resultados derivados
I11 continuam evidência histórica; sua reexecução integral requer os estados removidos.
Os validadores antigos que exigem todos esses paths físicos não passam sem essa
camada aditiva. Nenhuma autorização genérica para ignorar arquivos ausentes foi criada.

## 8. I12 contracts

Loss contract SHA256:
`6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56`.
Holdout contract SHA256:
`4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d`.
I11 decision SHA256:
`fbb04822e2754327206206b12c370d52602480694bd755aedeee3ebf9f7cdb5d`.
I12 PASS autenticado; I09 full authentication verificou 886 identidades e os
63 shards ativos. Cache Sentinel I09 (~9.280003635 GiB) permaneceu preservado.

A hipótese continua `CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL`, com
`DOMAIN_BALANCED_WEIGHTED_L1` congelada no I12. Não houve novo desenho de loss,
configuração de treino, normalização ou target scale.

## 9. Source discovery

Sequência executada: cleanup → validação pós-cleanup → autenticação I12 → discovery.
Root local autorizado `D:/teste_fathom_SR/insumos/`; 18 arquivos existentes de
proveniência foram identificados, sem outro root de source elegível indicado.
Não houve busca indiscriminada em disco nem aquisição externa.

A tentativa run01 registrou hashes/metadados de oito rasters, incluindo sete
produtos derivados; nunca leu seus targets/performance. Foi preservada e selada.
A tentativa final **run02** refinou o filtro antes do inventário raster: ignorou
SR/interpolação e diretórios Fill Depressions/findnoflowcells, além de imagery,
temporários e outputs. Ficou um único candidato: o source original.
Supplier/produto/versão não foram inferidos do nome Fathom/FABDEM.
`prior_attempt_audit.json` autentica a tentativa anterior e seu script executado.

## 10. Selected source

**Nenhum source foi selecionado.** O mosaico original é numericamente compatível,
mas não oferece 20 macroblocks completos inéditos. Não foi criado um contrato de
novo source nem inventada identidade para um source inexistente.

## 11. Source compatibility

| Propriedade do único candidato | Valor autenticado |
| --- | --- |
| Path | `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif` |
| SHA256 | `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b` |
| Bytes | 323352469 |
| CRS / shape | EPSG:3857 / 7777 × 10393 |
| Bandas / dtype | 1 / int32 |
| Pixel projetado | 32.13428739056068 m |
| Ground spacing | 28.245413052306876–28.900735868228978 m |
| NoData / scale / offset | ausente / 1 / 0 |
| Semântica operacional | float32(raw) × 0.01, round2 |
| Datum vertical | UNAUTHENTICATED |
| Proveniência | bytes, grid e convenção operacional autenticados; supplier/produto/versão não resolvidos |

A conversão .01 é convenção operacional autenticada, não prova de unidades
originais em centímetros. `compatible_source_requirement.json` especifica classe,
semântica, CRS, resolução física/projetada e extensão mínima. Pequena diferença
legítima de grid exige documentação de compatibilidade; nenhum novo cutoff
percentual foi inventado. Mudança substancial da tarefa física bloqueia.

## 12. Exclusion inventory

`old_footprint_exclusions.json` registra footprints completos TRAIN35/DEV8/EVAL20,
I06 com buffer e ROIs fixas I01. Diagnósticos de corpus I08–I12 reutilizam a união
desses 63 macroblocks. Exclusão espacial usa polígonos e transformação de CRS com
bordas densificadas; não depende de rótulos ou apenas IDs.

## 13. Candidate universe

O inventário geométrico do source original está em `source_candidate_geometry.json`.
Foram enumerados 80 tiles: **63 completos**, todos espacialmente expostos, e
**17 parciais**, inelegíveis. Resultado após todas as exclusões: **0 completos inéditos**.
`SOURCE_ORIGINAL_HOLDOUT_ELIGIBILITY = INSUFFICIENT_NEW_BLOCKS`.

A geometria foi recalculada por ground spacing: edge1065 pixels, múltiplo de3,
edge físico mínimo 30081.364900706823 m; support160/core128/halo16/stride128,
guard160, erosion84 e dependency4. O script não fixa1065 para outro grid/latitude.
Somente máscaras de validade foram lidas antes do membership; nenhum target residual
ou atributo de performance foi calculado para seleção.

## 14. Deterministic selection

O script ordena sources qualificados por prioridade geográfica e SHA256 de sua
identidade canônica. Membership usa SHA256 do JSON canônico
`[42, source_SHA256, CRS, transform, pixel_bounds]`, crescente e qualified ID como
desempate, exigindo exatamente20. Não se chegou à seleção por falta de source elegível.
Nenhuma quota foi reduzida e nenhum edge block foi promovido.

## 15. Sealed 20-block membership

**Não construído; HOLDOUT_BLOCK_COUNT = 0.** Não há membership nem universo
selado de source selecionado, nem hashes fictícios. O inventário de exclusões e
candidatos permanece evidência da indisponibilidade, sem constituir holdout final.

## 16. Sentinel selection

Fase não atingida. Nenhuma consulta STAC/HEAD remoto/download foi executada.
O código referencia o contrato I09/I12: sentinel-2-l2a, agosto2026, cloud≤30,
paginação completa, sort local cloud/datetime/id e primeiro item válido B04/B03/B02/B08.
Essas rotinas foram verificadas com dados sintéticos; não constituem aquisição real.

## 17. Sentinel assets/cache

Nenhum asset novo e nenhum manifest Sentinel de novo holdout. Cache I09 intacto.
O caminho condicionado à futura elegibilidade exige identidade item/asset/versão,
ETag/Content-Length e SHA local autenticados para reutilização; novos bytes seriam
If-Match/ETag e hash completo. Não houve execução desse caminho nesta tentativa.

## 18. DEM proxy construction

Fase não atingida. Nenhum novo T_native/B0/R_target foi materializado.
Operadores mecânicos testados sinteticamente: D3 mean3×3 estrito9/9, acumulador
float64/outputfloat32; B0 bilinear com fase/origem I08; residualfloat32 e
identidade em float64 com erro≤1e-5m. Reflectancefloat32×.0001 uma vez; NDVI
com denominador +float32(1e-6), sem clipping; nonfinite bloqueia.
Nenhuma métrica B0, distribuição de target ou performance estrutural foi calculada.

## 19. Shards

**0 novos shards.** A ordem contratual permanece
B_proxy/red/green/blue/nir/ndvi/dem_valid_mask. Materialização futura só após source,
universo, membership, Sentinel e disk preflight. Normalização I09 TRAIN-only e
TARGET_SCALE_M=3.276184347757525 permanecem congelados; não houve refit.

## 20. Patch index

Não criado para holdout inexistente. Helper geométrico de support160/core128,
stride128 e erosão84 testa unicidade de cores e não inclui magnitude/MAE/low-high
ou distribuição de target. Não foram criados patches artificiais para preencher quota.

## 21. Holdout lock

`HOLDOUT_LOCK_STATUS = NOT_BUILT`; nenhum holdout_lock final foi emitido.
O guard de dataset recusa __getitem__ enquanto evaluation_unlocked=false e exige
confirmação de seleção DEV autenticada no futuro. Leitura mecânica é separada.
A ausência de holdout não é apresentada como holdout construído e locked.

## 22. Independence audit

Independência do novo holdout: **NOT_BUILT_NOT_ASSESSABLE**. Campos de overlap
são null, não zeros fabricados. A auditoria geométrica prova que o source original
não tem completos inéditos; não prova existência de um novo holdout.

PROXY_EVAL_V2_STATUS = CONSUMED_BY_M1_ONE_SHOT_EVALUATION.
FUTURE_M2_REUSE_OF_EVAL_V2 = PROHIBITED_FOR_UNBIASED_MODEL_SELECTION.
M2_INDEPENDENT_EVAL_REQUIREMENT = NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED.
M1/M2 new-holdout forwards e old-EVAL-v2 new forwards: todos0.

## 23. Disk use

`DISK_PREFLIGHT_FOR_HOLDOUT = BLOCKED`, motivo NOT_REACHED_NO_ELIGIBLE_SOURCE,
**não** diagnóstico de insuficiência de disco para um source selecionado.
Sem membership/assets conhecidos, não há estimativa honesta de bytes de aquisição.
A fórmula futura implementada é estimated_new_bytes×1.25 +2GiB, incluindo raw
assets únicos, aligned/shards, metadata e temporários, antes de qualquer download.
Os 6.01724468357861 GiB removidos não autorizam remover cache/predictions/I11run02
ou outro OPTIONAL. Nenhum desses conjuntos foi removido ou movido.

## 24. Validation

Ruff check: PASS. Ruff format --check: PASS. Git diff --check: PASS.
**150 testes passaram**, incluindo35 testes I13 e115 da suíte pertinente:
I12 loss/cleanup, I11 diagnosis, I10 errata, I08 design e I09 corpus.
Nenhum treino, optimizer.step ou forward de avaliação fez parte da validação I13.
A auditoria final reautentica HEAD/protected refs, source, selected/legacy,
I09 full, I10/errata, I11, I12 e os 15.052 arquivos pré-cleanup, com apenas as22
remoções autorizadas. `artifact_audit.json` e `manifest_after.json` registram o resultado.

Reprodução das verificações locais:

```powershell
.venv/Scripts/ruff.exe check scripts/build_sr_new_proxy_holdout.py scripts/cleanup_sr_intermediate_checkpoints.py tests/unit/test_sr_new_proxy_holdout.py
.venv/Scripts/ruff.exe format --check scripts/build_sr_new_proxy_holdout.py scripts/cleanup_sr_intermediate_checkpoints.py tests/unit/test_sr_new_proxy_holdout.py
.venv/Scripts/python.exe -m pytest tests/unit/test_sr_new_proxy_holdout.py tests/unit/test_sr_proxy_m2_loss_design.py tests/unit/test_sr_proxy_m1_diagnosis.py tests/unit/test_sr_proxy_relative_mae_errata.py tests/unit/test_sr_retraining_design.py tests/unit/test_sr_proxy_corpus_build.py --no-cov -q
git diff --check
```

Não repetir o apply: o plano foi consumido e os arquivos já foram removidos.
Phases usam receipts e exclusive-create; tentativa anterior permanece intacta.

## 25. Limitations

A construção real não foi exercida porque não existe source local elegível.
Os testes dos operadores/Sentinel/guard são sintéticos; não validam um futuro
novo mosaico nem substituem sua qualificação, aquisição e auditoria.
A descoberta é limitada aos roots explicitamente autorizados e à proveniência
local; não afirma inexistência global de outros sources.

O source original conserva datum e produto/versão não autenticados. Não há
claim altimétrico absoluto, melhoria10m, eficácia de nova loss ou resultado futuro M2.
As evidências intermediárias I11 continuam históricas, com perda explícita de
reexecução dos estados de época removidos. O receipt inicial do cleanup mantém o
hash do script do dry-run anterior à formatação Ruff; execution_source_notes.json
registra essa diferença de formatação e a identidade da versão do apply, sem
alterar o plano selado nem o receipt histórico.

## 26. Next stage

**S02_I13_SOURCE_ACQUISITION_REQUIRED**. É necessário disponibilizar source compatível,
com proveniência e semântica numérica autenticadas, que ofereça≥20 macroblocks
completos inéditos após as exclusões. Não houve aquisição automática ou avanço paraI14.
Somente após construção/selagem/auditoria/lock válidos poderá ocorrer o futuro M2
FROM_SCRATCH sob o contrato I12, DEV selection e então one-shot B0/M1/M2.
Nenhum commit/push foi executado; produção permanece inalterada.

Resultado obrigatório desta tentativa final (null = artefato não construído,
overlap não avaliável; não significa hash/overlap zero):

```json
{
  "BASELINE_HEAD": "d3efce9558f614a551634d19448e85a7a2cc39ad",
  "CHECKPOINT_CLEANUP_STATUS": "PASS",
  "M1_RESULT": "REJECT_PROXY",
  "I12_REPORTED_INTERMEDIATE_CHECKPOINT_GIB": 6.01724468357861,
  "USER_ESTIMATED_CHECKPOINT_GIB": 6.92,
  "CHECKPOINT_FILES_ELIGIBLE": 22,
  "CHECKPOINT_FILES_DELETED": 22,
  "CHECKPOINT_GIB_DELETED": 6.01724468357861,
  "SELECTED_M1_CHECKPOINT_PRESERVED": true,
  "DISK_FREE_BEFORE_GIB": 6.161186218261719,
  "DISK_FREE_AFTER_CHECKPOINT_CLEANUP_GIB": 12.12887191772461,
  "DISK_PREFLIGHT_FOR_HOLDOUT": "BLOCKED",
  "LOSS_CONTRACT_AUTHENTICATED": true,
  "HOLDOUT_CONTRACT_AUTHENTICATED": true,
  "NEW_SOURCE_STATUS": "BLOCKED_NEW_COMPATIBLE_SOURCE_REQUIRED",
  "NEW_SOURCE_SHA256": null,
  "NEW_SOURCE_CRS": null,
  "NEW_SOURCE_PIXEL_SIZE": null,
  "NEW_SOURCE_VERTICAL_DATUM_STATUS": null,
  "ELIGIBLE_COMPLETE_BLOCKS": 0,
  "HOLDOUT_BLOCK_COUNT": 0,
  "SPATIAL_OVERLAP_TRAIN": null,
  "SPATIAL_OVERLAP_DEV": null,
  "SPATIAL_OVERLAP_EVAL_V2": null,
  "SPATIAL_OVERLAP_I06_BUFFER": null,
  "SPATIAL_OVERLAP_M2_INFLUENCING_DIAGNOSTICS": null,
  "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": false,
  "BLOCKS_SELECTED_WITH_MODEL_PERFORMANCE": false,
  "SENTINEL_SELECTED_WITH_MODEL_PERFORMANCE": false,
  "TARGET_DISTRIBUTION_USED_FOR_SELECTION": false,
  "HOLDOUT_LOCK_STATUS": "NOT_BUILT",
  "M1_NEW_HOLDOUT_FORWARDS": 0,
  "M2_NEW_HOLDOUT_FORWARDS": 0,
  "OLD_EVAL_V2_NEW_FORWARDS": 0,
  "PROXY_EVAL_V2_STATUS": "CONSUMED_BY_M1_ONE_SHOT_EVALUATION",
  "TRAINING_EXECUTED": false,
  "OPTIMIZER_STEPS": 0,
  "NEW_CHECKPOINT": false,
  "PRODUCTION_CHANGE": false,
  "I13_STATUS": "BLOCKED_NEW_COMPATIBLE_SOURCE_REQUIRED",
  "NEXT_STAGE": "S02_I13_SOURCE_ACQUISITION_REQUIRED",
  "CLAIM_SCOPE": "NEW_UNSEEN_PROXY_HOLDOUT_BUILD_AND_SEAL_ONLY",
  "NEW_HOLDOUT_MANIFEST_SHA256": null,
  "NEW_HOLDOUT_SOURCE_CONTRACT_SHA256": null,
  "NEW_HOLDOUT_SENTINEL_MANIFEST_SHA256": null,
  "NEW_HOLDOUT_SHARD_MANIFEST_SHA256": null,
  "NEW_HOLDOUT_PATCH_INDEX_SHA256": null
}
```
