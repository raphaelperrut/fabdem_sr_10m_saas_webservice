# S02-I13B — pré-registro do holdout multi-source balanceado

## 1. Objetivo

**I13B_STATUS = PASS_DESIGN_ONLY.** Pré-registrar vinte macroblocos, dez Amapá
e dez Rio Grande do Sul, e o bootstrap pareado estratificado antes da aquisição
adicional. Não foram construídos holdout, targets, shards, patch index ou
checkpoint. Não houve download, forward, treinamento ou optimizer step.

O contrato aditivo está em
`outputs/diagnostics/S02-I13B-multisource-holdout-design/multi_source_holdout_contract_v1.json`.

```text
MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256 = 75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac
AMENDMENT_SCOPE = SOURCE_COMPOSITION_AND_STRATIFIED_RESAMPLING_ONLY
CLAIM_SCOPE = MULTISOURCE_HOLDOUT_PREREGISTRATION_ONLY
```

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`, HEAD
`e0daa4bc20b168326b1dfda7236c3ad864fd0a63`, igual à referência local
`origin/feature/hydrology-sr-v1.1`. Não houve fetch ou consulta de disponibilidade.

```text
SR_BASELINE_S02_V1 = a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4
main/origin/main/v1.0.0 peeled = dd292f0060d234f19fc1a9ac9302231aac763d01
M1_RESULT = REJECT_PROXY
LOSS_CONTRACT_SHA256 = 6d9b1e294b5e5e83b4b72917d3941cc4d2919556ebd9c5ea9c4e76d112d55b56
PARENT_HOLDOUT_CONTRACT_SHA256 = 4af0cdf5457711d8f7c4a2aaf4ee4dab1eb1b8d596e702b708db7cb6014f242d
FATHOM_SCALE_CONTRACT_SHA256 = d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d
```

Os hashes do manifest e da decisão I13A foram fixados antes da execução:
`19f4bf0f7dc49f5c48581f547d2780e12ee85f607842499630d2fd05e2c1e8ff` e
`abed572b7e2df96deec8fedff467569d014b15cd9f4526554d4180ef645ae602`.
Foram reautenticados seus produtos, recibos de validação, código publicado,
identidades dos inputs, contratos e locks. Os artefatos I12/I13A não foram editados.

## 3. Motivo do bloqueio I13A

`I13A_STATUS=BLOCKED_MULTI_SOURCE_HOLDOUT_DESIGN_REQUIRED`.

| Grupo atual | Arquivo | SHA256 | Blocos elegíveis |
| --- | --- | --- | ---: |
| FATHOM_AMAPA | `D:/teste_fathom_SR/fathom_treinamento/fathom_amapa/n00w052.tif` | `1003831f4a76f4bee4d64ec76dc2692ba2004db65cc5ad3fdd19b41872148963` | 9 |
| FATHOM_RS | `D:/teste_fathom_SR/fathom_treinamento/fathom_rs/s30w052.tif` | `9741b2905853d16669f7935141c5ee2f729498c597b0783b5bf8765324126ed9` | 9 |

Ambos: EPSG:4326, 3600×3600, aproximadamente 1/3600 grau por pixel,
north-up, int32, NoData -32768, metadata scale1/offset0. Bytes e metadata
foram reautenticados. A contagem foi refeita somente com máscaras RAW,
geometria e exclusões; os universos atuais reproduziram o digest do I13A.

Os dezoito candidatos atuais não constituem holdout final. Membership atual
continua ausente e `HOLDOUT_BLOCK_COUNT_CURRENT=0`.

## 4. Alternativas consideradas

| Composição | Decisão nesta versão | Motivo |
| --- | --- | --- |
| 9+9=18 | REJECT | Reduz N depois de conhecer a disponibilidade |
| 9+9+2, terceira geografia | REJECT | Terceiro estrato muito pequeno e nova geografia desnecessária |
| 11+9 ou 9+11 | REJECT | Peso geográfico desigual |
| 10+10 | SELECTED | Preserva N20 e balanceamento geográfico |

São decisões pré-M2. Nenhuma performance, target, referência, terreno ou imagem
Sentinel participou da escolha.

## 5. Por que não aceitar18

O requisito de pelo menos vinte, preferindo exatamente vinte, antecede a descoberta
de 9+9. A disponibilidade atual é motivo para expansão de cobertura, sem reduzir
o experimento. O contrato continua exigindo exatamente vinte selecionados.

## 6. Por que não 9+9+2

Um terceiro estrato de dois blocos introduziria outra geografia com representação
pequena. Nesta versão somente FATHOM_AMAPA e FATHOM_RS são permitidos.
O source histórico I09, seus 63 blocos expostos e seus 17 blocos de borda não
podem completar quotas. Se uma geografia não puder ser expandida, bloquear e
pré-registrar outro desenho.

## 7. Desenho10+10

```text
MULTI_SOURCE_POLICY = BALANCED_TWO_GEOGRAPHY_10_PLUS_10
TARGET_HOLDOUT_BLOCKS = 20
TARGET_AMAPA_BLOCKS = 10
TARGET_RS_BLOCKS = 10
SOURCE_GROUP_WEIGHT_AMAPA = 0.5
SOURCE_GROUP_WEIGHT_RS = 0.5
```

FACT: há duas geografias atuais qualificadas e sem interseção com as exclusões
antigas; cada uma possui nove blocos completos elegíveis. FACT: N20 precede essa
contagem. DESIGN DECISION: peso geográfico igual para impedir dominância de uma
região, facilitar bootstrap estratificado e explicitar a generalização geográfica.
Não se afirma otimalidade estatística universal.

As referências potenciais das mesmas regiões continuam reservadas separadamente;
nem seus valores nem seus footprints definem os candidatos de expansão ou seleção.

## 8. Source groups

Cada grupo futuro inclui o tile atual e um ou mais tiles adicionais qualificados,
com VRT próprio e identidade dos membros. Não existe um mosaico contínuo único
ligando Amapá ao RS. Preferir VRT; sem reprojeção, resampling ou overlap conflitante.

Schemas futuros foram congelados em `source_group_contract_amapa.schema.json` e
`source_group_contract_rs.schema.json`, dentro do diagnostics I13B. Eles definem os
campos dos futuros `source_group_contract_amapa.json` e
`source_group_contract_rs.json`: grupo, anchor/path/hash, lattice, CRS, pixel
geometry, dtype, NoData, hash da escala, produto, membros/hashes, identidade VRT,
capacidade e auditoria das exclusões. São schemas, sem representar contratos de
grupos já adquiridos ou selados.

Aceitação nesta versão: EPSG4326, 1 arcsec, b=d=0, north-up, fase inteira de
pixel com tolerância1e-7 pixel, tolerância relativa de resolução1e-12, int32,
NoData-32768, metadata scale1/offset0 e tags locais idênticas às atuais:
`INSTITUTE=Fathom`,
`LAYERID=TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0`,
`VERTICAL_UNITS=centimeters`, `VERTICAL_DATUM=EGM2008`, `AREA_OR_POINT=Point`.
Esta versão fixa v2.0; outra versão exige explicação e emenda explícita.
Contradição bloqueia com `BLOCK_SOURCE_GROUP_EXTENSION_METADATA_MISMATCH`.

A conversão futura reutiliza exclusivamente `scripts/fathom_values.py`:
RAW → mask/NoData → /100 uma vez → round2 → float32 METERS. A regra tem origem
`USER_CONFIRMED_OPERATIONAL_RULE`; metadata é auditada sem escala adicional.
Não existe implementação paralela no I13B.

## 9. Lattice anchors

| Grupo | Origem affine x, y em graus | Edge pixels | Menor edge físico I13A |
| --- | --- | ---: | ---: |
| AMAPA | -52.00013888888889, 1.000138888888889 | 978 | 30.0393449315 km |
| RS | -52.00013888888889, -28.999861111111112 | 1122 | 30.0715992191 km |

O affine completo de cada tile foi preservado, incluindo suas pequenas diferenças
binárias a/e, em `lattice_anchor_amapa.json` e `lattice_anchor_rs.json`.
Os índices (row0,col0) são zero no anchor atual e podem ser negativos ao expandir
ao norte/oeste. Para row=r, col=c e edge=e, pixel bounds são
`[c*e,r*e,(c+1)*e,(r+1)*e]`, sempre relativos ao anchor original.

A origem do futuro VRT não redefine o lattice. O teste verifica inclusive que
alterar um objeto metadata posterior não modifica o affine já reservado. A regra
física I13A é recalculada no footprint expandido para confirmar o mesmo edge;
mudança bloqueia a extensão, sem retile para obter a quota.

## 10. Expansão Fathom requerida

Déficit: pelo menos um novo bloco elegível por grupo; dois no total. Planejamento:
esperados pelo menos dois tiles adicionais regulares, um por geografia, sem
garantia de disponibilidade ou validade.

Os exemplos de origem livre 7200×3600 dão 21 completos Amapá e 18 RS. Com o
anchor congelado, a previsão muda conforme a direção:

| Grupo | Norte | Sul | Leste | Oeste |
| --- | ---: | ---: | ---: | ---: |
| AMAPA, edge978 | 18 | 21 | 21 | 18 |
| RS, edge1122 | 18 | 18* | 18 | 18 |

São `GEOMETRIC_EXPECTATION_ONLY`, sem masks/exclusões dos tiles novos. Ao norte
ou oeste, não se pode reancorar para aproveitar uma fração adicional de bloco.

*A expansão sul do RS prevê edge físico1131, incompatível com os1122 congelados.
`BLOCK_EXTENSION_EDGE_CHANGED` deve impedir essa extensão se confirmada. A ordem
canônica não foi alterada para evitar esse candidato; no I13C registrar a rejeição
mecânica e seguir o próximo permitido. Não foi consultado ou adquirido esse tile.

## 11. Neighbor candidate ordering

Os quatro vizinhos foram derivados dos bounds WGS84 reais. Cada lado é deslocado
por uma largura/altura de tile real, mantendo os offsets de meio pixel.
Filenames são somente hints. Diagonal sem borda compartilhada não é elegível
como primeira expansão. Identidade do footprint inclui CRS/bounds.

```text
ACQUISITION_KEY = SHA256(canonical_JSON([42, source_group_id, candidate_neighbor_bounds]))
```

Canonical JSON: sort_keys=True, separators=(',',':'), ensure_ascii=False,
allow_nan=False; bytes UTF-8. Ordenar digest crescente.

| Grupo | Ordem | Direção | Hint de filename | Acquisition key |
| --- | ---: | --- | --- | --- |
| AMAPA | 1 | NORTH | n01w052.tif | `013bd419dccbb94f5707d1141c5c54c72f0276c7aed5e2042dc74db0ec86bb31` |
| AMAPA | 2 | SOUTH | s01w052.tif | `6566d867c791b1f103b9c8539636baa447ca9d64cd58c8a8e9a00ced7a3ac2f2` |
| AMAPA | 3 | EAST | n00w051.tif | `a89dfc35638bab06c254552fd9def4fac76d5752cfbace90e0c7cf9639806886` |
| AMAPA | 4 | WEST | n00w053.tif | `c1ff96de461d1d4a677725b39541147210b8f460836ec2964d70855d065258b7` |
| RS | 1 | SOUTH | s31w052.tif | `2f310a1835006d4091949631ff7196fafe78a8a64956477d3609d109c39d667f` |
| RS | 2 | EAST | s30w051.tif | `8d291574be0ed3498ee94b3d1ae9aab2186697666c7863b34c7ae7400a80518e` |
| RS | 3 | WEST | s30w053.tif | `9d021c8af39864b90b0a6a9a5e12a8caaf72e873cf117194383cebf349ac0ca6` |
| RS | 4 | NORTH | s29w052.tif | `d95d704bf6ef5fa077afc7323b820432752a4f486ba2bf39ab8a824cfce27ebe` |

Os oito bounds completos e offsets inteiros esperados estão nos
`neighbor_candidates_{amapa,rs}.json` e no `fathom_expansion_plan_v1.json`.
Availability permanece `NOT_QUERIED_DESIGN_ONLY`. No I13C usar o primeiro
AVAILABLE na ordem, sujeito a todos os gates mecânicos. Rejeição:
`REJECTED_MECHANICALLY`, com prova do motivo. Continuar pela ordem até a capacidade
necessária; se esgotar esses quatro footprints, bloquear e pré-registrar expansão
adicional. Não abrir um novo anel ou terceira geografia silenciosamente.

## 12. Eligibility rule

Antes de selecionar, exigir simultaneamente >=10 completos elegíveis em cada
grupo. Um excedente do outro não compensa o déficit:
`BLOCKED_INSUFFICIENT_BALANCED_MULTI_SOURCE_CAPACITY`.

Aplicar grid/mask RAW, geometria válida, support/dependency e exclusões reais:
TRAIN35, DEV8, EVALv2_20, I06+buffer, I01 ROIs e todos os footprints de diagnóstico
que influenciaram M2. O overlap atual zero não autoriza novos tiles sem auditoria.
Não usar terreno, residual, erro B0/M1/M2, Sentinel ou valores/footprints PEC A.

## 13. Deterministic membership futuro

No I13C selar primeiro os dois source-group contracts e depois os dois candidate
universes. Somente então calcular, dentro de cada grupo:

```text
SELECTION_KEY = SHA256(canonical_JSON([
  42, source_group_id, source_group_contract_sha256,
  CRS, lattice_anchor, pixel_bounds
]))
```

`lattice_anchor` é o objeto completo selado no I13B, e pixel_bounds usa o frame
do anchor. Digest crescente, qualified ID lexical em empate, primeiros dez de
cada geografia. Concatenar AMAPA e RS com `source_group` explícito, sem terceiro
source. O helper foi exercitado somente com universos sintéticos; nenhuma
membership real foi selecionada ou selada neste estágio.

## 14. Block/source weighting

Cada macrobloco tem peso1/20=0.05. Dez por grupo implicam peso geográfico0.5/0.5.
Não ponderar por pixels, área física, resolução, magnitude ou classe de terreno.
Nenhuma alteração dos parâmetros de normalização TRAIN-only I09.

## 15. Stratified bootstrap

`STRATIFIED_PAIRED_MACROBLOCK_BOOTSTRAP`, 10000 replicates, seed42, CI percentil
95%, [2.5,97.5], método linear. Em cada réplica, sortear dez dos dez blocos
AMAPA com reposição e dez dos dez RS com reposição; concatenar e calcular a média
das vinte diferenças pareadas com pesos1/20. Usar os mesmos block draws para
candidate e baseline. Não usar bootstrap irrestrito dos vinte.

PRNG congelado: `numpy.random.Generator(PCG64(42))`; gerar matriz10000×10 AMAPA,
depois matriz10000×10 RS, e concatenar colunas. Comparação primária futura M2-B0;
secundária M2-M1. O `bootstrap_contract_v2.json` registra essa política.

As 10000 réplicas executadas agora usaram exclusivamente IDs/diferenças
sintéticos. Todas preservaram10+10 e pairing. Nenhuma métrica real foi aberta.

## 16. Gates preservados

O I12 permanece byte a byte intacto. O contrato aditivo altera somente composição
de sources e resampling estratificado. Permanecem os gates globais:

- Macro MAE M2 < B0 e macro RMSE M2 < B0.
- Mediana de melhoria relativa de MAE por bloco >=5%.
- Pelo menos70% dos vinte blocos melhoram MAE.
- Upper CI da diferença pareada MAE <=0.
- Regressão estrutural primária <=2% e regra baseline_zero exata.

Loss `DOMAIN_BALANCED_WEIGHTED_L1`, threshold0.10 m, W_LOW2.501197263644344,
W_HIGH0.6249252157904361 e P_LOW_TRAIN0.19990426475658304 permanecem congelados.
`TARGET_SCALE_M=3.276184347757525`. Não houve refit de loss, INPUT_MEAN/STD,
target scale, arquitetura, treino, seleção DEV ou construção proxy.

O futuro relatório one-shot deve apresentar MAE/RMSE/fração de melhorias e
diagnósticos estruturais por geografia e apontar melhora global com piora em
uma região: `SOURCE_HETEROGENEITY_DIAGNOSTIC=REQUIRED`. Isso é descritivo;
nenhum novo gate source-specific ou tuning pós-one-shot foi introduzido.

Sentinel futuro permanece sentinel-2-l2a, 01–31/08/2026 UTC, cloud<=30,
B04/B03/B02/B08, paginação completa, sort local cloud/datetime/id, primeiro item
válido e somente após membership selada.

## 17. References continuam blindadas

As17 referências tiveram somente suas identidades e registros já inventariados
autenticados. Não foram abertas bandas de elevação, nem usados seus footprints
para direção de expansão, eligibility ou membership. Proxy e truth são distintos:
não se exige colocalização dos vinte blocos com as referências.

```text
REFERENCE_VALUES_BLINDED = true
REFERENCE_TRUTH_LOCK_STATUS = LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION
REFERENCE_AMAPA_QUALITY_PROVENANCE = USER_DECLARED_ONLY
REFERENCE_RS_QUALITY_PROVENANCE = USER_DECLARED_ONLY
REFERENCE_AMAPA_VERTICAL_DATUM = UNAUTHENTICATED
REFERENCE_RS_VERTICAL_DATUM = UNAUTHENTICATED
```

SIRGAS horizontal não define datum vertical. A etapa reservada continua
`S02_POST_M2_INDEPENDENT_REFERENCE_VALIDATION`: após treino M2, checkpoint DEV,
one-shot proxy, resultado congelado e protocolo de truth pré-registrado.

## 18. Storage

Todos os grandes artefatos futuros: `D:/teste_fathom_SR/S02-I13C/`, com
`fathom_amapa/`, `fathom_rs/`, `sentinel_cache/`, `holdout_shards/`, `tmp/`.
Esses diretórios futuros não foram materializados nesta etapa de desenho.
Somente JSON pequenos foram criados no diagnostics ignorado do I13B.

O espaço livre de aproximadamente371 GiB observado no I13A é histórico; não é
preflight atual. Recalcular o D: no I13C e, antes dos downloads, exigir
`ceil(estimated_new_bytes*1.25)+2 GiB`. Insuficiência bloqueia.

## 19. Validation

Testes novos:51; suíte pertinente: **281 passed**. Ela cobre também aquisição I13A, holdout I13,
design I08, corpus I09, treino M1, diagnóstico, errata relativa e loss I12.
Ruff: PASS; format --check:113 arquivos já formatados; git diff --check: PASS.
Evidência final em
`code_validation.json`, `post_validation_authentication.json` e no recibo final
do diagnostics I13B. Os testes cobrem mismatches de HEAD/ref/identidade/metadata,
quotas, schemas/anchor, vizinhos reais, ordem/hash, source histórico/terceiro,
seleção futura selada, blinding, bootstrap10+10/pareado e conversão canônica.

CLI: `.venv/Scripts/python.exe scripts/design_sr_multisource_holdout.py`.
Saída exclusive-create; preservar os arquivos já gerados. Verificação posterior:
`.venv/Scripts/python.exe scripts/design_sr_multisource_holdout.py --verify`.
Nenhum commit ou push. O diff é limitado aos três arquivos novos solicitados.

## 20. Limitations

A disponibilidade dos oito tiles candidatos não foi consultada. Capacidade
geométrica não garante NoData, grid, produto, suporte ou independência espacial.
Versão/tag/scale foram fixadas nas atuais nesta emenda; divergências exigem
explicação e emenda, sem harmonização oportunista. A previsão de bloqueio do sul
RS não é uma inspeção de um novo raster adquirido.

O desenho 50/50 não é afirmação de otimalidade universal ou de representatividade
de todo o Brasil. Não há resultado M2, holdout pronto, novo claim altimétrico ou
truth10m autenticada. Os helpers de seleção/bootstrap não autorizam sua aplicação
a dados reais antes das selagens/unlocks previstos.

## 21. Acquisition requirement

```text
CURRENT_AMAPA_BLOCKS = 9
CURRENT_RS_BLOCKS = 9
CURRENT_TOTAL_BLOCKS = 18
AMAPA_BLOCK_DEFICIT = 1
RS_BLOCK_DEFICIT = 1
TOTAL_BLOCK_DEFICIT = 2
EXPECTED_MINIMUM_ADDITIONAL_FATHOM_TILES = 2
```

Dois novos blocos não significam adquirir dois pequenos recortes de raster.
Expandir regularmente os source groups por tiles edge-adjacent segundo a ordem
congelada. Não exigir exatamente um novo tile por grupo: continuar pelos
candidatos permitidos caso masks/exclusões/alinhamento não permitam atingir dez.
Não completar quota com outra região nem deslocar lattice/edge.

## 22. Next stage

```text
BASELINE_HEAD = e0daa4bc20b168326b1dfda7236c3ad864fd0a63
TARGET_HOLDOUT_BLOCKS = 20
TARGET_AMAPA_BLOCKS = 10
TARGET_RS_BLOCKS = 10
MULTI_SOURCE_POLICY = BALANCED_TWO_GEOGRAPHY_10_PLUS_10
SOURCE_GROUP_WEIGHT_AMAPA = 0.5
SOURCE_GROUP_WEIGHT_RS = 0.5
BOOTSTRAP_POLICY = STRATIFIED_PAIRED_MACROBLOCK_BOOTSTRAP
BOOTSTRAP_REPLICATES = 10000
BOOTSTRAP_SEED = 42
REFERENCE_VALUES_BLINDED = true
REFERENCE_TRUTH_LOCK_STATUS = LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION
TRAINING_EXECUTED = false
OPTIMIZER_STEPS = 0
M1_FORWARDS = 0
M2_FORWARDS = 0
SENTINEL_DOWNLOADS = 0
HOLDOUT_BUILT = false
I13B_STATUS = PASS_DESIGN_ONLY
NEXT_STAGE = S02_I13C_BALANCED_SOURCE_EXPANSION_AND_HOLDOUT_BUILD
CLAIM_SCOPE = MULTISOURCE_HOLDOUT_PREREGISTRATION_ONLY
```

I13C deve autenticar este novo hash e os hashes parent/escala, expandir cada grupo,
confirmar anchor/edge, exigir>=10+>=10 elegíveis, selar contratos e universos,
selecionar10+10, selar20 e somente então executar preflight/Sentinel/proxy/shards/
patch index/lock. Ainda zero forwards M1/M2. Somente um I13C PASS permite abrir
I14 e o primeiro optimizer.step M2 FROM_SCRATCH. I14 também deverá autenticar
o hash do contrato aditivo. Nenhuma dessas etapas posteriores foi iniciada.
