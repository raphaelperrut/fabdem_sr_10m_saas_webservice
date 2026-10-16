# S02-I05 — ablação da rejeição e segurança do residual

## Decisão

**P1 — PREMERGE_DROP_50_PLUS_POST_50 aceita como ROBUSTNESS_IMPROVEMENT.** Não houve alteração de nenhum produto real: P1 e P2 são bit-exact ao baseline I04 nas nove ROIs. O threshold numérico permanece **50 m**. Nenhuma melhoria de qualidade/acurácia do terreno é reivindicada.

O guard de 50 m é **SAFETY_GUARD_NOT_ACTIVE_QUALITY_CONTROL** no corpus congelado. max |P_raw|=0,165187194943 m, max |P_candidate|=0,163034826517 m; margens de 49,834812805057/49,836965173483 m. Nenhum valor chega a 40 m (NEAR pré-registrado em 80% do guard). **REAL_EXTREME_BLEND_LEAKAGE=NOT_OBSERVED**.

A fixture sintética mostra que P0 pode aceitar um blend influenciado por raw extremo. P1 elimina essa influência e mantém outputs normais exatamente. Essa prova é ROBUSTNESS_TEST, sem inferência de ocorrência no corpus real.

## Baselines e pré-condições

- Branch `feature/hydrology-sr-v1.1`; working tree inicialmente **clean**.
- HEAD produtivo e origin feature confirmados: `852fba1a9f0de6f7c5f173e2c428a02ea487b0ae` (**SR_BASELINE_S02_I05**).
- Leitura ao vivo `git ls-remote origin refs/heads/feature/hydrology-sr-v1.1` confirmou publicação prévia do I04. Nenhum push foi necessário ou realizado.
- Âncora histórica preservada **SR_BASELINE_S02_V1**: `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`; não redefinida pelo baseline incremental.
- `main`, `origin/main`, `v1.0.0^{}`: `dd292f0060d234f19fc1a9ac9302231aac763d01`.
- Checkpoint SHA256 `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.

manifest_before.json preserva **3.803 arquivos**: rastreados, checkpoint, inputs e sidecars, I06 e todos os diretórios S01/I01/I02/I03/I04 existentes. O conteúdo I04 também foi verificado contra seu delivery manifest original. O tiling produtivo I04 foi copiado e autenticado em baseline_tiling.py, para impedir que a implementação candidata redefina o comparador.

## Hipótese e invariantes

HYPOTHESIS_S02_I05: rejeitar só depois do merge permite que raw extremo influencie um P_candidate aceito; excluir a contribuição e seu peso antes do merge pode proteger contra outliers sem mudar o caso normal. A variável é **POLICY_LOCATION**. THRESHOLD_MAGNITUDE ficou em 50 m, sem sweep.

Fixos: modelo/arquitetura/checkpoint, sete canais e ordem, DEM, Sentinel, NDVI/channel 7, máscaras, normalização, grid, core 128/halo 16 px, COSINE_FEATHER, chunk geometry/merge, repair, rounding, NoData e B+residual. Sem treino, residual gain, clipping, novas referências ou holdout consumido.

## Contrato atual e call graph

```text
RealPipelineExecutor.execute -> TiledSuperResolutionRunner.predict
  _slice_model_input -> PyTorchModelRunner.predict
    torch.tensor(float32) -> model forward -> _output_to_grid/_required_float
    -> ModelOutput/_normalize_grid (rejeita NaN/Inf) -> P_raw por tile
  _merge_tile_output(COSINE_FEATHER) -> _merge_feather_tile_output
    -> _axis_merge_weights -> sum(P_raw*w), sum(w) float64
  _finalize_merge -> P_candidate -> ModelOutput (valida finitude)
finalize_residual_model_output
  source-invalid primeiro -> -9999
  !finite(P) ou abs(P)>50 -> A_local=0; senão A_local=P
  B+A_local -> Python round(2) -> float32 COG
multichunk: blend float32 -> repair -> source mask -> numpy.round(2) -> COG
```

Arquivos/funções e linhas iniciais do contrato **antes da mudança** estão em current_residual_acceptance_contract.json. P_raw sai da rede em float32 e é convertido para Python float/float64; merge e composição locais usam float64; COG e blend de chunks usam float32. `_required_float` converte valores; a rejeição efetiva de NaN/Inf ocorre no DTO `ModelOutput._normalize_grid`, antes do tile merge. O caminho interno values_already_validated só valida shape e não foi ampliado por I05.

Source-invalid é o primeiro branch da composição. Threshold vem depois do merge, antes de B+A e rounding. A_local é P aceito ou zero; A_effective no multichunk inclui a composição efetiva U−base ponderada/repair, sem alterar seu contrato. Pixels fonte zero continuam válidos quando assim declarados; não se introduziu z==0=>water.

## Auditoria real antes de políticas

Todos os 126 tiles/dez chunks/nove ROIs foram autenticados. **1.581.580 observações P_raw**, incluindo halos repetidos e DEM-invalid, e **1.089.534 P_candidate locais** (incluem overlap entre chunks) foram auditados. Esses denominadores não são pixels finais únicos nem amostras independentes. Também há separação DEM-valid/invalid.

Os JSONs incluem n, mean, mean_abs, std, RMS de magnitude (não RMSE de erro real), min/max/max_abs, P01/P05/P50/P95/P99, P99.9 quando n≥1000, frações positiva/negativa/zero exato. Há distribuições por ROI/chunk/tile, cobertura única/overlap, distâncias at/1–2/3–16/17–32/>32 e estratos nativos congelados de slope/curvature/roughness/posição/zero/elevação.

| ROI | n raw | mean_abs raw (m) | max_abs raw (m) | n candidato | mean_abs candidato (m) | max_abs candidato (m) |
|---|---:|---:|---:|---:|---:|---:|
| ocean_core | 94864 | 0.015602226 | 0.163418442 | 66564 | 0.013108971 | 0.159681849 |
| flat_land | 94864 | 0.015574787 | 0.163457721 | 66564 | 0.013082004 | 0.159686185 |
| moderate_slope | 94864 | 0.019407724 | 0.160561189 | 66564 | 0.016876061 | 0.160384424 |
| steep_rough | 95480 | 0.016455799 | 0.165187195 | 66822 | 0.012918844 | 0.163034827 |
| valley_like | 94864 | 0.015477712 | 0.164254203 | 66564 | 0.012952272 | 0.160542093 |
| historical_positive_extreme | 94864 | 0.015665181 | 0.163418502 | 66564 | 0.013016620 | 0.159687214 |
| historical_south_edge_interior | 44968 | 0.013755731 | 0.161985248 | 33282 | 0.008729820 | 0.161476269 |
| historical_south_edge_boundary | 94864 | 0.012956574 | 0.163336933 | 66564 | 0.007458488 | 0.162650451 |
| multichunk_control | 871948 | 0.018189734 | 0.142252594 | 590046 | 0.015478552 | 0.133239329 |

| Descritivo | P_raw | P_candidate |
|---|---:|---:|
| mean | 0.011974724 | 0.012143050 |
| mean_abs | 0.017092017 | 0.014114879 |
| std | 0.019795543 | 0.012611334 |
| rms | 0.023135633 | 0.017507125 |
| min | -0.165187195 | -0.163034827 |
| max | 0.164254203 | 0.160542093 |
| P01 | -0.080485772 | -0.024862579 |
| P05 | -0.011500004 | -0.003711394 |
| P50 | 0.013247947 | 0.013098517 |
| P95 | 0.036328708 | 0.023111846 |
| P99 | 0.076884779 | 0.046605844 |
| P99.9 | 0.109191189 | 0.109555691 |
| positive_fraction | 0.874301015 | 0.911609000 |
| negative_fraction | 0.125698985 | 0.088391000 |
| exact_zero_fraction | 0.000000000 | 0.000000000 |

Contagens estritamente `|P| > nível` (**descritivas, sem candidatos de threshold**):

| Nível (m) | P_raw | P_candidate |
|---|---:|---:|
| 0.05 | 64684 | 14330 |
| 0.1 | 6956 | 2611 |
| 0.25 | 0 | 0 |
| 0.5 | 0 | 0 |
| 1 | 0 | 0 |
| 2 | 0 | 0 |
| 5 | 0 | 0 |
| 10 | 0 | 0 |
| 25 | 0 | 0 |
| 50 | 0 | 0 |

Todos os níveis de 0,25 a 50 m têm contagem zero; NEAR≥40 m também zero. Não há evidência para reduzir 50 m. Menor residual, mais pixels zerados, maior suavidade ou maior proximidade à base não são objetivos de seleção.

## Leakage real e sintético

Para cada pixel local aceito e DEM-valid, foram inspecionados todos os contribuintes com **peso geométrico positivo**. Output disponível com peso zero não é influência. Histograma de cobertura positiva é separado da cobertura de suportes de input usada nos estratos. Extremo contribuinte e P_candidate aceito ocorreram em **zero pixels**, em toda ROI/chunk/estrato. Como o conjunto é vazio em todos os chunks, sua união no mosaico final também é vazia. Não se declara ocorrência real.

A prova sintética usa +51/−5, −51/+5, +100/0, −100/0 e +1000/0,2, com 1/2/4 tiles, overlap COSINE_FEATHER real, bordas externas e máscara NoData. Há 15 combinações; P0 apresenta 36.163 observações de pixels aceitos contaminados somadas sobre fixtures (não ocorrência real). P1 tem **EXTREME_CONTRIBUTION_LEAKAGE=0**. Alterar um valor rejeitado para outro extremo não altera P1: teste contrafactual exato.

Os testes produtivos independentes comparam merge escalar P1 e referência normalizada em overlap fracionário de quatro tiles. NaN/±Inf são rejeitados pelo DTO no caminho real; injeção direta na fronteira do merge confirma drop e fallback finito zero, sem relaxar a validação do runner.

## Políticas e semântica

- **P0**: todos os raws entram no cosine merge; post50 atual permanece.
- **P1**: accepted = finite(raw) AND abs(raw)≤50. P=sum(raw*w,accepted)/sum(w,accepted). Remover valor **e peso**; renormalizar.
- **P2**: diagnóstico somente; rejeitado vira zero, mas seu peso fica no denominador. Mostra a diluição distinta de drop+renormalize; não promovida.

Se sum(weightsAccepted)=0, P1 retorna residual 0 e registra **NO_ACCEPTED_MODEL_PREDICTION**, preservando DEM-valid. Isso é abstenção da rede, não NoData. O postguard de 50 m permanece como defesa final. Endpoints exatos +50/−50 são aceitos; 50,00001/±51 são rejeitados.

## Replay e efeitos reais

**BASELINE_REMERGE_EXACT=true** antes de executar P1/P2. O scalar COSINE_FEATHER do snapshot produtivo I04 e o remerge diagnóstico reproduziram P_candidate exatamente. Composição/downstream reais reproduziram todos os rasters I04, máscara, CRS, transform e shape. A comparação é contra I04, não contra o FEATHER histórico linear.

**P1 e P2:** changed_pixels=0, changed_fraction=0, mean_abs/max_abs/P95/P99 change=0 nas nove ROIs. Raw rejeitado=0, pixels sem contribuição restante=0, rejeição postmerge=0. O replay inclui os mesmos chunks, round, repair e export. As estatísticas de mudança por cada chunk/estrato/overlap e distância constam no scorecard. Igualdade exata integral implica igualdade em qualquer subconjunto final — interior, fronteira, água proxy qualificada, NoData e estratos — sem inventar suporte para água fora de ocean_core.

Gate A exige zero new_nonfinite, invalid_to_valid_leak, valid_to_invalid_loss e diferenças CRS/transform/shape, mais determinismo exato. **PASS**. Gates D/E/F: **INHERITED_BY_EXACT_OUTPUT_EQUALITY**, com hash lógico do array e comparação exata de grid/máscara. Nenhuma métrica geomorfológica ou hidrológica cara foi recalculada. A herança mantém as limitações I04: chunk Y sem fronteira suportada, aspect só onde slope≥2°, ausência de water mask validada fora do proxy e ausência de acurácia altimétrica.

## Implementação produtiva

Três arquivos produtivos, sem mudança em PyTorchModelRunner/modelo, preprocessing, inputs, composição B+A, chunking, repair ou export:

1. `application/processing/residual_acceptance.py`: constante única DEFAULT_MAX_ABS_RESIDUAL_M=50, predicate explícito e semântica compartilhada de modelo absoluto/fake, preservada do contrato anterior.
2. `application/processing/tiling.py`: parâmetro opcional do guard; drop antes de acumular cada valor/peso, retorno zero quando não resta predição; contagens diagnósticas. Reutiliza os mesmos componentes de merge/normalização.
3. `application/workers/real_pipeline_execution.py`: encaminha **execution_config.max_abs_residual_m** ao tiled runner e ao postguard. Ambos usam o mesmo contrato/predicate; não há dois thresholds independentes.

A limitação arquitetural foi documentada no contrato antes da mudança: o merge não recebia configuração residual. A extensão opcional de predict é o mínimo necessário para esse encaminhamento. Chamadas diretas legadas sem guard mantêm P0, inclusive FEATHER; pipeline real ativa P1. Modelos absolutos/fake continuam pass-through, portanto alturas absolutas >50 m não são tratadas como residual. COSINE_FEATHER permanece default. P2 não cria flag ou configuração experimental produtiva.

## Reexecução real e determinismo

Três passagens pareadas P0/P1 nas nove ROIs, CPU/threads/inter-op=1, seed=42, checkpoint e stacks I06 fixos. **756 forwards novos**, mais **252** nos dois processos de memória, total **1.008**. Hash lógico do tensor efetivamente entregue e cada P_raw foram conferidos individualmente. Todos coincidiram com I06. P_candidate e C_I04 coincidiram bit-exact; arrays de três repetições P0/P1 também iguais.

O escopo é stack autenticado → forward real → merge produtivo → composição → COG local → chunk merge/repair/mask → COG final. Não houve nova aquisição Sentinel/STAC ou novo alinhamento, garantindo os mesmos inputs. Não é replay que apenas reaplica merge aos raws nem medição E2E de aquisição SaaS.

## Compute e investigação do guardrail

| ROI | Inference P0 (s) | P1 (s) | Δ inference (%) | Merge P0 (s) | P1 (s) |
|---|---:|---:|---:|---:|---:|
| ocean_core | 0.505988 | 0.528767 | 4.502 | 0.016188 | 0.021214 |
| flat_land | 0.493416 | 0.517909 | 4.964 | 0.016771 | 0.023236 |
| moderate_slope | 0.508636 | 0.512647 | 0.789 | 0.018580 | 0.022779 |
| steep_rough | 0.506351 | 0.514904 | 1.689 | 0.018376 | 0.023594 |
| valley_like | 0.547609 | 0.521118 | -4.838 | 0.016308 | 0.024013 |
| historical_positive_extreme | 0.507381 | 0.521512 | 2.785 | 0.016925 | 0.023062 |
| historical_south_edge_interior | 0.273512 | 0.265689 | -2.860 | 0.007424 | 0.010990 |
| historical_south_edge_boundary | 0.509914 | 0.526596 | 3.272 | 0.018356 | 0.023854 |
| multichunk_control | 4.380570 | 4.458212 | 1.772 | 0.147468 | 0.208355 |

Soma das medianas: inference **8,233376 → 8,367355 s (+1,627%)**. Merge isolado **0,276396 → 0,381097 s (+37,881%)**. O aumento relativo do merge **acionou investigação** e não foi escondido pelo runtime total.

A diferença absoluta de merge é **0,104701 s** por corpus, aproximadamente **66,2 ns por observação raw**. A nova operação é predicate de finitude/faixa e branch por contribuição, mais uma varredura escalar das somas de pesos para contar abstenções; nenhuma matriz grande adicional. Não se recalculam pesos por política nem se altera aritmética de contribuições aceitas.

O pass diagnóstico inclui três controles extras de merge. Seu aumento previsto por 3×Δmerge+Δinference é 0,448081 s, frente a 0,461519 s observado (14,829652 → 15,291171 s, **+3,112%**). A diferença restante é compatível com I/O/variação temporal; não se alega causalidade fina de timings. O overhead foi aceito como pequeno no fluxo de inference, explicitando a regressão relativa isolada do merge. Sem claim de speedup.

Memória em processos novos separados, mesmo corpus/fluxo: pico P0 **977.649.664 bytes**, P1 **975.585.280 bytes** (−0,211%, sem interpretar como melhoria de memória). Working sets finais 778.141.696/767.623.168 bytes. O processo pareado teve pico 999.239.680 bytes, compartilhado e não usado como comparação entre políticas. Timings por megapixel, número de forwards/tiles/chunks, três repetições de merge por chunk e passes estão em production_candidate_scorecard.json; a investigação e o parecer operacional estão em compute_investigation.json. Não há orçamento SLA calibrado ou claim de latência SaaS.

## Testes e validação

**183 testes pertinentes passaram**: nova suíte de rejeição, tiling, I04, capturas/replay, worker real, cache/chunks, planejamento, geomorfologia, pipeline local e runner PyTorch. Casos: normal unchanged; ±51; ±50 aceitos; 50,00001 rejeitado; NaN/Inf no DTO e defesa direta do merge; one good/one bad; all rejected→0; 1/2/4 contribuições; borda externa; NoData; determinismo; pesos COSINE fracionários; postguard ativo; FEATHER compatível; modelo absoluto; wiring de configuração compartilhada.

Um threshold não default de 2 m é usado **somente num teste sintético de wiring**, para detectar literal 50 duplicado. Não é variante científica ou sweep no corpus. O teste inicial teve erro de import da fixture e foi corrigido para o pacote tests.unit; nenhuma asserção científica foi relaxada. Fixtures legadas exigem hardlinks; foram executadas fora do sandbox com temporários em outputs/diagnostics. Nenhum teste anterior foi alterado.

Ruff check de src/tests/scripts, Ruff format dos cinco Python alterados, git diff --check, recusa de overwrite e rehash de manifests/inputs/capturas estão em final_validation.json e manifest_after.json. Os 3.803 arquivos protegidos só permitem a mudança produtiva explícita em tiling.py e real_pipeline_execution.py; o novo contrato não existia antes. S01/I01/I02/I03/I04 e checkpoint permanecem preservados. Sem staging, commit ou push.

## Artefatos e reprodução

Root ignorado pelo Git: outputs/diagnostics/S02-I05-residual-rejection/. Manifests antes/depois, contrato/call graph, policy_definitions, auditorias raw/candidate e resumo por ROI, threshold_activity, real_extreme_blend_leakage, baseline_remerge_exact, scorecards P0/P1/P2, synthetic_robustness, seleção offline, aceitação final, determinismo e compute. selected_policy.json registra a elegibilidade anterior à implementação; acceptance.json registra a decisão produtiva final. Nenhum output foi sobrescrito.

Snapshots de código efetivamente executado: offline_script_snapshot.py e production_script_snapshot.py, autenticados pelos manifests de suas fases. baseline_tiling.py preserva o comparador produtivo I04. A adição posterior de auto-inicialização do script e correções de formatação não alteram política, threshold, dados ou resultados.

```powershell
.venv/Scripts/python.exe scripts/ablate_sr_residual_rejection.py `
  --output-dir outputs/diagnostics/S02-I05-residual-rejection
.venv/Scripts/python.exe scripts/ablate_sr_residual_rejection.py `
  --production-replay --output-dir outputs/diagnostics/S02-I05-residual-rejection
# Controles separados de memória: --memory-policy P0 e --memory-policy P1
```

São os comandos da sequência, não autorização para sobrescrever a entrega. Uma repetição offline exige novo diretório, estado produtivo I04 esperado e sem mudanças rastreadas, origin publicado e inputs locais com os mesmos hashes. O script reconhece somente seu próprio arquivo novo como exceção diagnóstica de untracked e registra o status real; esta execução original foi preservada ainda clean, antes de desenvolver o script. O modo produtivo requer seleção P1 e subdiretório ainda inexistente.

## Limitações, claims e próxima hipótese

P1 é **hardening preventivo**. O corpus não demonstra outliers extremos reais nem a utilidade estatística de 50 m; a prova de segurança usa falhas injetadas. Não há referência independente/frame vertical autenticado, drainage accuracy ou evidência para threshold tuning. I04 e a âncora histórica continuam identificáveis e não substituem ground truth.

Permitido: proteção sintética contra influência de raw extremo, equivalência normal exata, invariantes herdados e custo operacional medido. Proibido: maior acurácia altimétrica, menor erro real/RMSE contra truth, melhor reconstrução do DTM real, ganho de qualidade do terreno ou superioridade científica global. B-spline/C_hist não foram usados como truth.

**THRESHOLD_MAGNITUDE_DECISION=KEEP_50**. Baixar o guard por suavidade ou menor magnitude apagaria potencialmente a rede sem evidência de melhoria. **NEXT_STAGE=RESIDUAL_MAGNITUDE_AND_COMPOSITION_ABLATION**: investigar por que as correções são pequenas e seu papel na SR, sob hipótese própria. **A próxima etapa não foi iniciada.**
