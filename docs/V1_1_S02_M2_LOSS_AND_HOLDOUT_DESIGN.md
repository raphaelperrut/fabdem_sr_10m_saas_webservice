# S02-I12 — cleanup auditável, loss M2 e contrato do novo holdout

## 1. Objetivo

Executar cleanup SAFE, congelar uma intervenção de loss e pré-registrar um holdout espacialmente novo. Escopo: `CLEANUP_AND_M2_LOSS_AND_HOLDOUT_PREREGISTRATION_ONLY`. As fases foram executadas na ordem 00 cleanup, 01 autenticação, 02 loss, 03 contrato de holdout, 04 validação/relatório. M2 não foi treinado nem avaliado.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD inicial e final `4b5d2c1ee3aa022d9cf9f99e78a3abe28259a936`. A árvore inicial estava limpa. Baseline científico histórico: `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`. Main/origin/main/v1.0.0 peeled: `dd292f0060d234f19fc1a9ac9302231aac763d01`.

Checkpoint legado SHA256 `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`; M1 selecionado SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`. Source externo preservado: `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif`, SHA256 `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.

`baseline_authentication.json` autentica I09 run05, I10 run01/errata e I11 run03. M1 continua `REJECT_PROXY`; nenhum resultado foi reinterpretado.

## 3. Cleanup policy

O script `scripts/cleanup_sr_diagnostics.py` inventaria diagnostics e os caches root `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `__pycache__`. Cada arquivo recebe exatamente uma classe: PRESERVE_ALWAYS, SAFE_TO_DELETE, OPTIONAL_LARGE_ARTIFACT ou UNKNOWN_PRESERVE. Diretórios recebem classificação agregada e não são removidos recursivamente.

Tracked files e caminhos externos/protegidos são preservados. Somente caches root reconstruíveis, sem referência de provenance, foram SAFE. Duplicação por SHA256 não autoriza apagar um path com função histórica. OPTIONAL e UNKNOWN não são removidos.

## 4. Disk inventory before

`inventory_before.json` registra tamanho, mtime, extensão, experimento/run, tracked status, referências de manifests ativos/relatórios/decisões, hashes conhecidos, classe e motivo. `top_100_largest_files.json`, `size_by_experiment.json` e `directory_inventory_before.json` complementam a análise. Referências por basename em relatórios são tratadas conservadoramente.

| medida | valor no snapshot |
| --- | --- |
| volume total, bytes | 254949715968 |
| disco livre antes, GiB | 6.548851013183594 |
| disco livre após aplicação SAFE, GiB | 7.153850555419922 |
| diagnostics antes, GiB | 25.47091832291335 |
| diagnostics após aplicação SAFE, GiB | 25.538495905697346 |
| outputs antes, bytes | 27349248906 |
| outputs após aplicação SAFE, bytes | 27421809783 |

As medidas de disco são snapshots temporais. A variação do espaço livre inclui atividade externa do sistema/OneDrive; não representa bytes atribuíveis exclusivamente ao cleanup. Os arquivos de auditoria acrescentam volume a diagnostics; as exclusões SAFE ocorreram em caches fora de outputs. A auditoria after e os contratos gerados posteriormente também ocupam espaço. Os bytes efetivamente removidos abaixo são exatos por tamanho lógico dos arquivos.

## 5. Safe cleanup executed

Primeiro foi executado `--dry-run`, com `DRY_RUN_DELETED_FILES=0`. O plano foi congelado com SHA256 `bb48e86f5ad8e158c61b0ae3ad4729df8c4b0e91850a0dcc06e2b04e37f88422`. A aplicação usou `--apply --class safe --plan-sha256 <hash>` e não recalculou candidatos.

Foram removidos **63 arquivos, 100582262 bytes = 0.09367453120648861 GiB**: 34 arquivos mypy, quatro pytest e 25 Ruff. Antes de cada unlink foram verificados root resolvido, classe, proteção Git, tamanho, mtime e SHA256. O plano passou por reautenticação científica antes de qualquer delete. Eventos PREPARED/DELETED foram persistidos com fsync, e `deletion_manifest.json` registra path, bytes, hash, motivo, timestamp e hash do plano.

Uma primeira varredura somente leitura foi substituída por implementação mais rápida da indexação de referências. A tentativa inicial foi bloqueada no primeiro output exclusivo, sem exclusões; seu código e encerramento estão preservados em `cleanup/attempts/`. O plano acima corresponde ao dry-run concluído. Os testes posteriores podem reconstruir caches de ferramentas; isso não altera o histórico das exclusões efetivamente executadas.

## 6. Optional large candidates

| categoria OPTIONAL, não removida | arquivos | GiB | custo de remoção futura |
| --- | --- | --- | --- |
| checkpoints M1 históricos, exceto epoch30 | 22 | 6.01724468357861 | perda de estados por época e de auditorias pelos paths históricos |
| prediction histórica da tentativa I11 run01 | 1 | 0.11453640460968018 | perda do array da tentativa interrompida e de sua provenance por path |
| pairs/features intermediários I11 run02 | 4 | 1.7980961799621582 | redução de reconstrução e auditoria retrospectiva do diagnóstico |
| total | 27 | 7.929877268150449 | autorização separada e tratamento explícito das referências necessários |

`HISTORICAL_PREDICTIONS_GIB` nesta decisão indica a categoria opcional acima. As predictions EVAL M1 e as predictions TRAIN/DEV necessárias ao run03 e à sua origem em run02 permanecem PRESERVE_ALWAYS por dependência ativa. Selected checkpoint e o path epoch30 também são preservados.

O cache Sentinel bruto run05 ocupa **9.280003635212779 GiB** e permanece **PRESERVE_ALWAYS**. Os shards contêm os canais alinhados, STAC IDs/URLs/ETag/SHA estão selados e o loader de treino não usa os COGs brutos. Porém `train_sr_proxy_m1.authenticate_inputs(full=True)` ainda verifica fisicamente os assets por `sentinel_source_cache_manifest.json`: a condição de independência de validação obrigatória não é satisfeita. Não se promete disponibilidade permanente para redownload. `sentinel_raw_cache_audit.json` registra essa distinção.

I09 run02, run03 e run04 foram auditados individualmente e preservados, incluindo respectivamente 9, 149 e 14 arquivos. A tentativa I09 original está registrada em arquivos na raiz do experimento, sem diretório nominal run01; sua lineage continua preservada. I11 run01/run02 mantêm metadados e os arrays necessários; somente as categorias opcionais explicitadas foram identificadas, sem exclusão. Ver `historical_run_audit.json` e `historical_run_lineage_notes.json`.

## 7. Preservation audit

`CLEANUP_STATUS=PASS`. As autenticações antes/depois confirmaram source, legado, M1, I09 split/corpus/normalization/config/contrato, I10 e I11. Os 63 shards foram verificados; os 43 shards TRAIN/DEV seguem carregáveis. Os 886 arquivos aninhados verificados por I09 passaram. Todos os tracked files foram revalidados por SHA256.

`GIT_TRACKED_FILES_DELETED=0`, `SOURCE_FILES_DELETED=0`, `ACTIVE_TRAIN_DEV_SHARDS_DELETED=0`, `CRITICAL_IDENTITIES_PRESERVED=true`. `inventory_after.json` e `cleanup_validation.json` documentam o fechamento da PHASE 00. Scripts, testes, relatórios anteriores, split v2 e produção permanecem preservados.

## 8. I11 decision

I11 escolheu `CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL`. Decision SHA256 `fbb04822e2754327206206b12c370d52602480694bd755aedeee3ebf9f7cdb5d`. Shrinkage, falha near-zero e tradeoff high-residual/identidade têm suporte; associação espectral é WEAK e dominância de amostragem por macroblock não é sustentada. O erro em zero exato melhorou materialmente, portanto não se assume estagnação temporal de H3.

M1 permanece REJECT_PROXY: macro MAE/RMSE, mediana corrigida, fração de blocos, bootstrap e estrutura PASS; baseline_zero FAIL. A errata mantém improvement=0 na mediana quando B0=0 e exige erro M1 exatamente zero no gate separado, sem epsilon.

## 9. Rationale for loss intervention

TRAIN/DEV demonstraram correções espúrias no domínio low-residual enquanto a curva global melhorava. A intervenção mínima aumenta o peso desse domínio e mantém o objetivo global. O limite vem do bin pré-definido I11 e desta instrução I12; os pesos vêm exclusivamente da população TRAIN.

Não se usa r002_c008 nem estatística/performance EVAL para desenhar limite ou pesos. A interpretação é uma hipótese de intervenção a ser testada posteriormente, não demonstração de causalidade exclusiva da L1 ou promessa de melhora.

## 10. Low-residual threshold

`LOW_RESIDUAL_THRESHOLD_M=0.1`. LOW: `abs(R_target_m)<=0.10`; HIGH: `abs(R_target_m)>0.10`. São mutuamente exclusivos e exaustivos no suporte válido; zero exato está em LOW. A comparação usa metros float64, sem epsilon e sem inversão do target normalizado arredondado.

`TARGET_SCALE_M=3.276184347757525`. O limite normalizado, apenas para registro, é `0.030523312910779202`, float64 hex `0x1.f4180dade9691p-6`.

## 11. Exact TRAIN population

Recálculo independente sobre os 1201 patches TRAIN do patch index I09, união dos cores128 válidos únicos. Nenhum shard DEV/EVAL foi carregado para estimar a distribuição. Overlap de core ou patch ID duplicado é bloqueio, não deduplicação silenciosa.

| população | pixels |
| --- | --- |
| N_VALID_TRAIN | 19677184 |
| N_LOW | 3933553 |
| N_HIGH | 15743631 |

`P_LOW_TRAIN=0.19990426475658304`; `P_HIGH_TRAIN=1-P_LOW_TRAIN=0.8000957352434169`. O residual físico é `float64(T_native_float32)-float64(B_proxy_float32)`, com a mesma máscara válida I09. `train_low_residual_population.json` registra os contadores por bloco; nenhum número arredondado do relatório I11 foi usado no cálculo.

## 12. Loss formula

`LOSS_NAME=DOMAIN_BALANCED_WEIGHTED_L1`.

```text
e_i = abs(pred_norm_i - target_norm_i)
w_i = W_LOW  se abs(R_target_m_i) <= 0.10
      W_HIGH caso contrário
L_M2 = sum(w_i * e_i) / sum(w_i)
```

As somas cobrem somente pixels válidos dos cores do batch. Os halos não entram. O target normalizado continua sendo o float32 residual/scale de I09; o target em metros para membership deve ser carregado separadamente em float64, como metadado da loss, sem novo canal do modelo. A implementação de referência é `weighted_l1`/`core_weighted_l1` no script de design. Pesos e redução usam float64; os erros normalizados mantêm a semântica do target M1.

## 13. Weights

`W_LOW=0.5/P_LOW_TRAIN=2.501197263644344`.

`W_HIGH=0.5/P_HIGH_TRAIN=0.6249252157904361`.

As formas racionais são `9838592/3933553` e `9838592/15743631`. No TRAIN completo, cada domínio tem massa de ponderação exata 1/2; a massa total é 1. Os pesos são estimados uma vez e congelados. O denominador de cada batch é a soma dos pesos presentes; não se recalculam frequências ou pesos por batch. Se um batch tem domínio único, o peso constante cancela. Isso não garante 50/50 de valor de erro ou gradiente em cada batch.

LOSS_CONTRACT_SHA256: `6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56`. O treino futuro deve autenticar esse hash, população, split e normalization antes de qualquer atualização. Não há lambda específica para zero, terceiro domínio, gating, clipping, penalty extra ou ajuste por DEV/EVAL.

## 14. Unchanged M1 settings

| configuração | valor congelado |
| --- | --- |
| arquitetura | SMP U-Net ResNet34, 7→1, activation=None |
| inicialização | FROM_SCRATCH, encoder_weights=None, seed42 |
| optimizer | Adam, lr=1e-4, betas=(0.9,0.999), eps=1e-8, weight_decay=0 |
| scheduler | None |
| batch | 16 |
| horizonte | max_epochs=30, patience=5, min_delta=0 |
| dispositivo/threads | CPU, 1 |
| augmentation | None |
| dados | mesmos TRAIN/DEV I09, normalization, target scale e patch geometry |
| canais | B_proxy, red, green, blue, nir, ndvi, dem_valid_mask |
| composição | B_proxy+R_pred_m |

Sentinel/reflectance/NDVI/mask e políticas de sampling/seed continuam congelados. `M2_unchanged_settings` preserva o contrato completo relevante. Não se aumenta o horizonte junto com a mudança de loss.

## 15. M2 isolation

M2 futuro será inicializado do zero; não carrega pesos nem optimizer M1 e não continua epoch30. A única classe causal alterada será LOSS. Não há mudança de arquitetura, optimizer, batch, horizonte, entradas espectrais ou pós-processamento. Nenhum checkpoint novo foi criado nesta etapa e não houve transferência 30→10.

## 16. Future DEV diagnostics

Por época: global macro MAE, exact-zero MAE, MAE em target absoluto<=0.10 e >0.10, pred/target std ratio e meanabs ratio. Somente **DEV global macro normalized residual MAE**, equal-macroblock e com earliest tie, seleciona checkpoint. Os diagnósticos não autorizam reseleção retroativa nem constituem gates novos.

## 17. EVAL v2 consumed

`PROXY_EVAL_V2_STATUS=CONSUMED_BY_M1_ONE_SHOT_EVALUATION`.

`FUTURE_M2_REUSE_OF_EVAL_V2=PROHIBITED_FOR_UNBIASED_MODEL_SELECTION`.

`EVAL_V2_USED_FOR_LOSS_DESIGN=false`. A autenticação lê bytes opacos para SHA256; o design de pesos não abre predições EVAL para análise ou tuning. `PROXY_EVAL_NEW_FORWARDS=0`. EVAL v2 permanece histórico/post-mortem, sem independência para seleção final de M2.

## 18. New holdout contract

`holdout_contract_v1.json` exige no mínimo20 macroblocks completos, preferindo exatamente20 com regra determinística. Prioridade: nova geografia/mosaico compatível; extensão comprovadamente inédita; por último área nunca usada do mesmo source. Os 17 edge blocks excluídos não serão promovidos para completar contagem.

Mesma tarefa proxy3×, T_native, D3 com9/9 válidos, B_proxy bilinear, residual, sete canais, contratos Sentinel/reflectance/NDVI, support160/core128/halo16/stride128, guard160 e erosão84. Macroblock respeita max(30km ground,6×largura física do patch), arredondado a múltiplo3. Normalization/target scale vêm do TRAIN existente e não são refeitos no holdout.

Os 35 IDs TRAIN, oito DEV e 20 EVAL v2, suas identidades qualificadas por source e geometrias, são proibidos; I06+buffer também é excluído. I13 deverá inventariar/autenticar a união de **todos** os footprints diagnósticos anteriores que influenciaram M2. Renomear blocos/source não contorna a exclusão espacial.

O futuro universo e as exclusões serão selados primeiro. Candidatos completos elegíveis são ordenados pelo SHA256 de JSON canônico `[42,source_SHA256,CRS,transform,pixel_bounds]`, com desempate por ID qualificado; escolhem-se os primeiros20, ou bloqueia-se por falta de candidatos. Nenhuma prediction, erro M1/M2, resposta espectral ou performance participa. Os atributos admissíveis são apenas pré-modelo.

O source futuro deve autenticar path/identity, SHA256, CRS, shape, dtype, transform, nodata, scale/offset, datum vertical e provenance. Datum não autenticado impede claim altimétrico absoluto. Não houve aquisição de source, seleção real de membership, consulta Sentinel ou materialização de shards aqui.

HOLDOUT_CONTRACT_SHA256: `4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d`.

## 19. Future bootstrap/gates

Bootstrap paired por macroblock, 10000 réplicas, seed42, percentile CI95 [2.5,97.5]. Comparação primária M2−B0; secundária M2−M1 exige executar M1 no mesmo holdout novo. O acesso a resultados ocorrerá após membership/contratos e checkpoint M2 selecionado por DEV estarem selados; não haverá tuning ou reseleção após o one-shot.

Mantêm-se todos os gates proxy I08/I10: macro MAE/RMSE M2<B0; mediana relativa>=5%; >=70% blocos melhoram; upper CI da diferença MAE<=0; regressão estrutural primária<=2%. Baseline_zero continua exigindo M2 MAE exatamente0 se B0 MAE=0, sem epsilon; o improvement usado na mediana nesse caso é0. Endpoint indisponível/suporte insuficiente impede PASS conforme o contrato original. Zero/LOW são diagnósticos obrigatórios, sem gate novo.

## 20. Limitations

O novo weighting é um desenho a testar: não demonstra loss melhor, resolução de baseline_zero, identidade matemática exata ou DEM10m superior. A massa50/50 é de pesos do corpus e não comprova pressão de gradiente suficiente. Os resultados M1 e as limitações históricas I10/I11 continuam preservados.

OPTIONAL não significa inutilidade científica. Remover raw cache perderia reprodutibilidade offline e ainda quebraria verificações físicas atuais; disponibilidade futura remota não é garantida. O holdout não existe nesta etapa e nenhum claim independente de M2 pode ser feito.

## 21. Validation

Ruff, formatação, testes novos, suíte pertinente e `git diff --check` estão registrados em `loss-design/validation.json`. Os testes cobrem roots/proteção/plan hash/no-delete dry-run, identidades críticas, paths duplicados, TRAIN/DEV, fronteiras exatas, população única, pesos/massa, loss sintética/gradiente finito/invalid/halo, ausência de optimizer, settings congelados, exclusões e bootstrap/gates/overwrite.

A auditoria final revalida os manifests I09/I10/I11 e SHA256 dos tracked files. `manifest_after.json` autentica os outputs de cleanup/design e os quatro deliverables novos. Git permanece no mesmo HEAD com somente arquivos I12 novos em docs/scripts/tests. Não houve commit, push ou alteração de produção.

| campo | resultado |
| --- | --- |
| CLEANUP_STATUS | PASS |
| DISK_TOTAL_BYTES | 254949715968 |
| DISK_FREE_BEFORE_BYTES | 7031775232 |
| DISK_FREE_AFTER_BYTES | 7681388544 |
| PROJECT_OUTPUT_BYTES_BEFORE | 27349248906 |
| PROJECT_OUTPUT_BYTES_AFTER | 27421809783 |
| DIAGNOSTICS_BYTES_BEFORE | 27349190299 |
| DIAGNOSTICS_BYTES_AFTER | 27421751176 |
| DISK_FREE_BEFORE_GIB | 6.548851013183594 |
| DISK_FREE_AFTER_GIB | 7.153850555419922 |
| DIAGNOSTICS_BEFORE_GIB | 25.47091832291335 |
| DIAGNOSTICS_AFTER_GIB | 25.538495905697346 |
| SAFE_DELETE_FILES | 63 |
| SAFE_DELETE_GIB | 0.09367453120648861 |
| DELETED_BYTES | 100582262 |
| DELETED_GIB | 0.09367453120648861 |
| OPTIONAL_LARGE_FILES | 27 |
| OPTIONAL_LARGE_GIB | 7.929877268150449 |
| SENTINEL_RAW_CACHE_GIB | 9.280003635212779 |
| INTERMEDIATE_CHECKPOINTS_GIB | 6.01724468357861 |
| HISTORICAL_PREDICTIONS_GIB | 0.11453640460968018 |
| CRITICAL_IDENTITIES_PRESERVED | true |
| GIT_TRACKED_FILES_DELETED | 0 |
| SOURCE_FILES_DELETED | 0 |
| ACTIVE_TRAIN_DEV_SHARDS_DELETED | 0 |
| DRY_RUN_DELETED_FILES | 0 |
| I12_STATUS | PASS |
| BASELINE_HEAD | 4b5d2c1ee3aa022d9cf9f99e78a3abe28259a936 |
| M1_RESULT | REJECT_PROXY |
| I11_HYPOTHESIS | CHANGE_LOSS_FOR_ZERO_AND_LOW_RESIDUAL |
| PROXY_EVAL_V2_STATUS | CONSUMED_BY_M1_ONE_SHOT_EVALUATION |
| EVAL_V2_USED_FOR_LOSS_DESIGN | false |
| LOW_RESIDUAL_THRESHOLD_M | 0.1 |
| TRAIN_VALID_CORE_PIXELS | 19677184 |
| TRAIN_LOW_PIXELS | 3933553 |
| TRAIN_HIGH_PIXELS | 15743631 |
| P_LOW_TRAIN | 0.19990426475658304 |
| P_HIGH_TRAIN | 0.8000957352434169 |
| W_LOW | 2.501197263644344 |
| W_HIGH | 0.6249252157904361 |
| LOSS_NAME | DOMAIN_BALANCED_WEIGHTED_L1 |
| LOSS_EXPECTED_WEIGHT_MASS_LOW | 0.5 |
| LOSS_EXPECTED_WEIGHT_MASS_HIGH | 0.5 |
| M2_ARCHITECTURE_CHANGE | false |
| M2_OPTIMIZER_CHANGE | false |
| M2_MAX_EPOCHS_CHANGE | false |
| M2_BATCH_CHANGE | false |
| LOSS_CONTRACT_SHA256 | 6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56 |
| HOLDOUT_CONTRACT_SHA256 | 4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d |
| M2_INDEPENDENT_EVAL_REQUIREMENT | NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED |
| NEW_HOLDOUT_BUILT | false |
| TRAINING_EXECUTED | false |
| OPTIMIZER_STEPS | 0 |
| NEW_CHECKPOINT | false |
| PROXY_EVAL_NEW_FORWARDS | 0 |
| PRODUCTION_CHANGE | false |
| NEXT_STAGE | S02_I13_NEW_UNSEEN_PROXY_HOLDOUT_BUILD |
| CLAIM_SCOPE | CLEANUP_AND_M2_LOSS_AND_HOLDOUT_PREREGISTRATION_ONLY |

## 22. Next stage

`NEXT_STAGE=S02_I13_NEW_UNSEEN_PROXY_HOLDOUT_BUILD`.

I13 localizará/adquirirá source novo, construirá e selará20 macroblocks elegíveis com membership definido sem performance, materializará B0/target/Sentinel e congelará o holdout. Não avaliará modelos. Somente depois do holdout selado, I14 poderá treinar M2 do zero com esta loss autenticada. Nenhuma dessas etapas é iniciada automaticamente.
