# S02-I06 — magnitude, semântica e composição do residual

## 1. Objetivo

Localizar a pequena magnitude numérica antes de atribuí-la a threshold, stitching,
composição ou domínio de entrada. **Manter `B + P`; nenhuma alteração produtiva.**
Os centímetros já aparecem em `P_raw` nos inputs congelados. A investigação não
autentica a causa de treino nem mede acurácia altimétrica.

## 2. Baselines

Branch: `feature/hydrology-sr-v1.1`.
HEAD inicial e origin feature: `eef3497aac74fb5d7f65acd8b9f681c498a8b50a`.
`SR_BASELINE_S02_I06` identifica esse commit produtivo, incluindo COSINE_FEATHER e P1.
Âncora histórica `SR_BASELINE_S02_V1` preservada:
`a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`.
Main, origin/main e commit apontado por v1.0.0: `dd292f0060d234f19fc1a9ac9302231aac763d01`.
Checkpoint SHA256: `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.

## 3. Preservação e reprodução

Working tree inicial limpo e origin feature confirmado com `git ls-remote`.
`manifest_before.json` autentica 4912 arquivos, incluindo
tracked files, checkpoint, inputs e S01/S02-I01–I05. `analysis_manifest_after.json`
reverificou todos, sem diferenças; `manifest_after.json` fecha a validação.
Capturas: nove ROIs, dez chunks, 126 tiles. Nenhum novo forward do checkpoint,
treino, holdout, alteração de canal, máscara, escala, threshold, merge ou repair.

`BASELINE_REMERGE_EXACT = true`: P merged exato contra NPZ I05 e C0 exato contra
os nove COGs I05. A comparação inclui pixels NoData. A reexecução científica é
offline: não foi promovida candidata que exigisse três forwards reais.
C0 tem três reconstruções e C1/C2 duas cada; comparações exatas de C, B, U,
A_effective e validade. Gaussian repetido exatamente. Gate A verifica também
CRS, transform, shape, máscara e igualdade entre array e export efetivo.

O script recusa sobrescrita. Consome o manifesto da Fase 0 e as capturas I06
originais; usa os mesmos operadores produtivos para postguard, composição,
round/export, chunk merge e repair. O primeiro replay completo está preservado
em `run_initial/`; o replay final acrescenta checagem efetiva do grid/export e
medição do pós-guard em suporte pareado. Não houve seleção por ranking.

```powershell
.venv/Scripts/python.exe -m pip install --no-deps --target outputs/diagnostics/S02-I06-residual-composition/dependencies scipy==1.18.1
.venv/Scripts/python.exe scripts/ablate_sr_residual_composition.py --output-dir outputs/diagnostics/S02-I06-residual-composition
```

O segundo comando exige resultados ainda inexistentes e o manifesto preservado
antes da análise. `prepare.py` está preservado no diretório de diagnóstico.
SciPy foi instalado apenas em outputs ignorados; dependências produtivas intactas.
Resultados principais: `outputs/diagnostics/S02-I06-residual-composition/`.

## 4. Magnitude por estágio

Médias absolutas, nas unidades que o pipeline interpreta como metros:

| ROI | raw |P| | merged |P| | A_local | A_effective | |C−B| |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0.0156022257 | 0.0131089714 | 0.0131089714 | 0.0131089714 | 0.0126412172 |
| flat_land | 0.0155747873 | 0.0130820042 | 0.0130820042 | 0.0130820042 | 0.0131255555 |
| moderate_slope | 0.0194077236 | 0.0168760608 | 0.0168760608 | 0.0168760608 | 0.0168714682 |
| steep_rough | 0.0164557994 | 0.0129188438 | 0.0129188438 | 0.0129188438 | 0.0131107913 |
| valley_like | 0.0154777122 | 0.0129522721 | 0.0129522721 | 0.0129522721 | 0.012996758 |
| historical_positive_extreme | 0.0156651812 | 0.01301662 | 0.01301662 | 0.01301662 | 0.0128311927 |
| historical_south_edge_interior | 0.0137557314 | 0.00872982047 | 0.00872982047 | 0.00872982047 | 0.009281558 |
| historical_south_edge_boundary | 0.0129565745 | 0.00745848811 | 0.00745848811 | 0.00745848811 | 0.00809438185 |
| multichunk_control | 0.0181897342 | 0.0154785517 | 0.0151650398 | 0.0151760919 | 0.0151816439 |

Global: raw=0.017092016929; merged=0.014114879161;
effective=0.013860829688.
Máximos raw=0,165187194943 e merged=0,163034826517. Nenhum valor excede 0,25.
`residual_stage_magnitude.json` contém n, média, mean_abs, std, RMS, extremos,
P01/P05/P50/P95/P99/P99.9 e frações de sinal/zero por ROI, chunk e tile.
RMS é magnitude numérica, sem truth.

Suportes diferentes são explícitos: raw inclui halos repetidos; merged inclui
suportes locais e overlap entre chunks; A_local usa DEM válido; final usa pixels
únicos. O global raw→merged **não é uma estimativa pareada de cancelamento**.
Em multichunk, B é o DEM base transportado com os mesmos pesos, mapeamentos e
repair do mosaico; não se substitui B por uma amostra arbitrária do source.

## 5. Localização causal da atenuação

Rótulos registrados antes das composições: redução <5% SMALL; 5–25% MODERATE;
>25% LARGE, descritivos, sem quality gate. Raw→merged ratio=0,825817059518,
redução descritiva 17,4183%, MODERATE/MATERIAL_ATTENUATION. O comparador pareado
`|ΣwP/Σw| / (Σw|P|/Σw)` fica entre 0,939408 e 0,992142 nos dez chunks:
cancelamento efetivo 0,79–6,06%, distinguindo pesos geométricos/amostragem da
diferença entre médias de suportes.

Postguard em suporte DEM-válido comum: ratio=1 exato em todos os chunks,
NO_ATTENUATION, sem rejeições. A redução aparente de A_local em multichunk na
tabela decorre da exclusão de source-invalid, não de threshold.
Effective/merged global=0,982001300150, redução descritiva 1,7999%, SMALL;
também envolve suportes diferentes. A_local e effective são iguais nos oito
casos single-chunk. Rounding/export pode aumentar ou diminuir |C−B| por ROI;
não é interpretado como simples ganho físico. `stage_attenuation.json` registra
as quatro razões exigidas, incluindo FINAL_TO_RAW.

Fluxo atual real:

```text
PyTorchModelRunner.predict -> forward capturado P_raw (float32)
 -> TiledSuperResolutionRunner.predict
 -> _merge_tile_output(COSINE_FEATHER, P1, guard compartilhado 50)
 -> _finalize_merge(empty_as_zero=True): P_candidate
 -> finalize_residual_model_output
      source-invalid -> NoData
      finite e |P|<=50 -> A_local=P; senão zero
      U=B+A_local -> round(Python float,2) -> COG float32
 -> se multichunk: _mosaic_outputs + pesos atuais + source repair
      U_final -> round(2) -> COG float32
 -> A_effective=U_final−B_transportado; diferença exportada C−B
```

Funções em `src/dtm_sr/application/processing/tiling.py`,
`src/dtm_sr/application/workers/real_pipeline_execution.py` e
`src/dtm_sr/infrastructure/raster/chunked_executor.py`. O single-chunk conserva
o caminho direto do executor, sem introduzir mosaic extra.

## 6. Relação com terreno

Pearson e Spearman separados para P e |P| contra elevation, slope, roughness,
curvature, TPI local/intermediário, relief 3×3 e gradient. Atributos físicos da
grade S02 e estratos nativos congelados; quantis e mean_abs por estrato no JSON.
Exemplos de Spearman da magnitude **merged**:

| ROI | ρ(|P|, slope) | ρ(|P|, roughness) | ρ(|P|, elevation) |
| --- | --- | --- | --- |
| ocean_core | N/A | N/A | N/A |
| flat_land | -0.0462342821 | -0.0559139226 | 0.0832707945 |
| moderate_slope | 0.00543312847 | -0.0286597213 | -0.0238865693 |
| steep_rough | -0.292334785 | -0.347254742 | -0.535185287 |
| valley_like | 0.0236208855 | -0.00121882942 | 0.0590778886 |
| historical_positive_extreme | 0.083156262 | 0.116457225 | 0.111418443 |
| historical_south_edge_interior | 0.0405788876 | 0.0919068994 | -0.181286816 |
| historical_south_edge_boundary | 0.00316082765 | 0.0438720851 | -0.071008125 |
| multichunk_control | -0.0352980191 | -0.0507855881 | 0.142508392 |

Não há crescimento universal com complexidade. `steep_rough` mostra associação
negativa com slope/roughness/elevation; várias ROIs têm associações pequenas.
O residual não é constante: há variância, estrutura espacial e caudas
decimétricas, embora a média absoluta seja centimétrica em todas as ROIs.
Correlação com concavidade/convexidade não demonstra reconstrução do terreno.
No ocean plano as correlações de terreno são indefinidas, não zero inventado.

## 7. Relação com Sentinel e domínio atual

`SPECTRAL_RESPONSE = WEAK` pelo descritor registrado:
OBSERVED exige |ρ Spearman(P,canal)|≥0,30 em ao menos três ROIs; WEAK basta
alguma ≥0,10. São associações observacionais, não feature importance causal.
Maior |ρ| de canal no sinal raw: blue em steep_rough, aproximadamente 0,15685.
JSON separa sinal e magnitude e inclui gradientes locais por pixel dos canais.
Essas associações fracas não excluem sensibilidade a intervenções na escala.

Todos os inputs autenticados, float32, com halos repetidos contabilizados:

| Canal float32 | min / max | mean / std | P01 / P50 / P99 |
| --- | --- | --- | --- |
| dem_base | 0 / 1741.62573 | 566.544833 / 432.335286 | 0 / 600.305359 / 1621.06091 |
| red | 0 / 1.04916382 | 0.0454134991 / 0.0946201359 | 0 / 0.0195208546 / 0.535103261 |
| green | 0 / 1.04986548 | 0.0503209153 / 0.093227728 | 0 / 0.0306685753 / 0.533562076 |
| blue | 0 / 1.16567349 | 0.042256294 / 0.0934784231 | 0 / 0.0215680618 / 0.537567351 |
| nir | 0 / 1.32254755 | 0.171680612 / 0.162970485 | 0 / 0.191057943 / 0.676852438 |
| ndvi | -0.840588629 / 0.999006808 | 0.403462365 / 0.394244864 | -0.415741789 / 0.468553632 / 0.910119116 |
| nodata_mask | 0 / 1 | 0.996226558 / 0.0613123388 | 1 / 1 / 1 |

Documentalmente: Fathom atual versus SRTM no notebook; RGB/NIR atuais ×0,0001
versus leitura DN-like histórica. NDVI pode cancelar um fator comum na fórmula,
mas isso não autentica dtype, offsets ou NoData históricos. Máscara atual
1=válido, notebook 1=inválido. Nenhum input foi alterado nesta etapa.

## 8. Checkpoint output contract

Leitura segura CPU `torch.load(weights_only=True)` e load strict do adapter,
sem predict. Lightning 2.5.5, epoch=15, global_step=195, 278 state keys.
Há state_dict, loops, callbacks, optimizer_states e lr_schedulers; não há
hyper_parameters, dataset metadata, loss metadata, target/output/residual scale,
unidade ou target autenticados. Head reconstruído Conv2d(16,1,3×3), Identity;
ausência de ativação delimitadora não informa unidade. Running mean/var do BN
são buffers internos, não normalizers autenticados de entrada/target.

`CHECKPOINT_OUTPUT_UNIT = UNRESOLVED`.
`CHECKPOINT_TARGET_SEMANTICS = UNRESOLVED`.
O contrato **atual de aplicação** declara residual_dem_meters; isso não autentica
a unidade aprendida pelo checkpoint. Nenhum fator inverso ausente foi demonstrado.

## 9. Evidência de treino disponível

Varredura dos textos autenticados por target_scale, output_scale, residual_scale,
normalization, inverse transform, gaussian_filter, sigma=5, highpass, HR,
residual e SRTM. `training_artifact_contract.json` guarda hashes, contagens,
contextos e células documentais. A varredura é limitada ao corpus preservado;
ausência de transformação encontrada não prova que nunca existiu fora dele.
O notebook contém max_epochs=5, enquanto o checkpoint registra epoch=15:
não há binding autenticado entre essa execução e o checkpoint atual.

## 10. Semântica histórica documentada

Notebook `models/DEM_SuperRes.ipynb`, células zero-based 7–10:

```text
SRTM reamostrado cubic + Sentinel read() -> R,G,B,NIR
 -> NDVI=(NIR−R)/(NIR+R+epsilon) + mask inválido=1 -> stack sete canais
HR -> G5(HR) -> target=HR−G5(HR) -> target.tif
dataset crops float32 -> augmentation -> Unet activation=None -> L1Loss
inferência float32: trend=G5(input[0]); synth_dem=trend+residual_pred
```

`NOTEBOOK_TARGET_SEMANTICS = FACT_DOCUMENTAL`.
`CHECKPOINT_WAS_TRAINED_EXACTLY_THIS_WAY = NOT_AUTHENTICATED`.
O writer de target herda perfil Sentinel; os artefatos efetivos de treino,
inclusive dtype/unidades do target salvo, não estão autenticados. Não se inferiu
treino métrico correto apenas da expressão matemática escrita. S01 não foi reaberta.

## 11. High-pass do DEM base

`H_B=B−G5(B)`. SciPy 1.18.1, sigma=5 pixels, order=0, mode=reflect,
truncate=4, radius/axes/output=None. B capturado é float64, logo intermediários
float64; notebook de inferência lê float32 e teria intermediários float32.
Não é reprodução histórica: DEM/source, domínio, contexto e dtype diferem.

| ROI | mean |H_B| (m) | R_abs | R_scale | Pearson / Spearman P,H_B | a / b |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0 | N/A | N/A | N/A / N/A | N/A / N/A |
| flat_land | 0.104367338 | 0.125345768 | 0.0715159371 | -0.0509814251 / -0.0264677926 | -0.00364598439 / 0.011293649 |
| moderate_slope | 1.67158229 | 0.01009586 | 0.00638171263 | -0.00239890718 / 0.0281485644 | -1.53091362e-05 / 0.0148760957 |
| steep_rough | 5.42969998 | 0.00237929239 | 0.0022246947 | -0.0773839834 / -0.0791940499 | -0.000172155738 / 0.00811899307 |
| valley_like | 2.04806066 | 0.00632416428 | 0.00401866252 | -0.0460323369 / -0.00232341335 | -0.000184988427 / 0.0111885465 |
| historical_positive_extreme | 1.93997789 | 0.00670967441 | 0.00323438466 | 0.046887032 / 0.0113921605 | 0.000151650697 / 0.0112481933 |
| historical_south_edge_interior | 2.3979882 | 0.00364047683 | 0.0056843176 | -0.0751103597 / -0.104626484 | -0.00042695114 / -0.000290134588 |
| historical_south_edge_boundary | 2.29911767 | 0.00324406541 | 0.00513869546 | -0.035899704 / -0.0938311369 | -0.000184477646 / -0.00147060703 |
| multichunk_control | 4.14925824 | 0.00365487973 | 0.000764919096 | -0.0205153062 / -0.00904394967 | -1.56925494e-05 / 0.0146392188 |

Global mean |H_B|=3.143583056233 m, cerca de
222.714 vezes a média merged descritiva.
O ratio global solicitado P/H_B=0.004490060835
usa suportes descritivos ligeiramente distintos. A verificação em **mesmo suporte
válido** dá 0.004435142581.

Os B inválidos capturados contêm zero. A filtragem literal pode contaminar
pixels válidos próximos de NoData; eles não são removidos silenciosamente da
composição. Separadamente, suporte estrito com kernel completo e margem de 20px:
mean |H_B|=2.235006596736 m,
mean |P|=0.012718633083,
ratio=0.005690646776.
Logo a disparidade persiste sem essa contaminação. Por chunk, H_B estrito é
0 no ocean, 0,1127 no flat, 1,6418 moderate, 5,6927 steep, 1,9747 valley,
2,0751 historical_positive, 2,2958 south_interior, 2,2315 south_boundary,
2,3146/3,2557 multichunk. `composition_causal_control.json` registra suportes.

## 12. C0 / C1 / C2

Exatamente três composições, mesmo P congelado e downstream:
C0=`B+P`; C1=`G5(B)+P`; C2=`G5(B)` controle, nunca candidata produtiva.
Antes de round/chunk, C1−C2=P e C1−C0=−H_B: isso separa suavização de reposição.
Após o downstream real:

| ROI | mean |C1−C0| / max (m) | mean |C1−C2| (m) | D | E | F |
| --- | --- | --- | --- | --- | --- |
| ocean_core | 0 / 0 | 0.0126412172 | PASS | PASS | PASS suportado |
| flat_land | 0.104390511 / 1.61000001 | 0.0130800433 | FAIL | FAIL | FAIL |
| moderate_slope | 1.67157334 / 9.53997803 | 0.0168737752 | FAIL | FAIL | FAIL |
| steep_rough | 5.42969517 / 38.5400391 | 0.0129350113 | FAIL | FAIL | FAIL |
| valley_like | 2.04808756 / 16.8899994 | 0.012972774 | FAIL | FAIL | FAIL |
| historical_positive_extreme | 1.94001774 / 54.8599989 | 0.0128725573 | FAIL | PASS | FAIL |
| historical_south_edge_interior | 2.39802513 / 14.1500244 | 0.00871394682 | FAIL | PASS | FAIL |
| historical_south_edge_boundary | 2.29912568 / 35.4599609 | 0.00747486273 | FAIL | PASS | FAIL |
| multichunk_control | 4.10296081 / 108.869995 | 0.0151617716 | FAIL | FAIL | FAIL |

C1 altera toda a superfície terrestre, não apenas stitching, e P não repõe
o detalhe removido. Não se prefere C2 por menor residual ou maior suavidade.
Ocean_core tem B=0 em todo suporte capturado: G5(0)=0 e C1=C0 exatamente,
inclusive bordas externas; C2 difere ao remover o residual corrente. Pits,
flats e perturbações centimétricas existentes no ocean não são reinterpretados
como acurácia de água nem como licença para uma máscara global z==0.

## 13. Diagnósticos de semântica high-pass

Descritor pré-registrado, não gate de provenance: sinais minoritários≥20%,
mean |box mean(P)|/RMS(P)≤0,25 nas três janelas e fração PSD de períodos≤32px≥0,50.
SUPPORTED exige as três propriedades em ≥6 ROIs; WEAKLY_SUPPORTED ao menos duas
em ≥6. Os limiares não foram escolhidos para ganho/composição produtivos.

| ROI | fração positiva | box32 / 64 / 128 mean |local mean| / RMS(P) | HF≤32px | propriedades satisfeitas / 3 |
| --- | --- | --- | --- | --- |
| ocean_core | 0.959016886 | 0.694957331 / 0.679355136 / 0.679775125 | 0.519944893 | 1 |
| flat_land | 0.958971817 | 0.694472689 / 0.679098929 / 0.679516378 | 0.520830671 | 1 |
| moderate_slope | 0.969037317 | 0.747908858 / 0.74866231 / 0.748848038 | 0.548367062 | 1 |
| steep_rough | 0.845993834 | 0.584636283 / 0.558198278 / 0.513471353 | 0.365908535 | 0 |
| valley_like | 0.958881678 | 0.693785146 / 0.679830233 / 0.680224048 | 0.525466727 | 1 |
| historical_positive_extreme | 0.959437534 | 0.69044197 / 0.676771718 / 0.677095671 | 0.510254615 | 1 |
| historical_south_edge_interior | 0.360555255 | 0.24158985 / 0.169376695 / 0.0824028849 | 0.366892064 | 2 |
| historical_south_edge_boundary | 0.362087615 | 0.234072518 / 0.185194962 / 0.128398821 | 0.491430954 | 2 |
| multichunk_control | 0.987296351 | 0.90903844 / 0.91530658 / 0.93273454 | N/A | 0 |

`HIGH_PASS_LIKE_OUTPUT = NOT_SUPPORTED`. Nenhuma ROI satisfaz as três; apenas
as duas ROIs south satisfazem duas. Em sete ROIs há forte predominância positiva,
e médias locais persistentes. P versus H_B tem |Pearson|≤0,078 nas ROIs não planas.
PSD axial com detrend linear e Hann, energia/frações HF e similaridade de sinal,
cosine e regressão descritiva estão nos JSONs. A inclinação `a` da tabela é
exclusivamente caracterização; jamais vira gain. Correlações com Laplacian
(curvature disponível) e gradient constam em terrain_relationships.
Multichunk não possui transecto completo válido para PSD em ambos os eixos:
resultado NO_COMPLETE_TRANSECT, sem preencher NoData com zero para inventar PSD.

## 14. Geomorfologia — Gate D

Calculados slope, aspect apenas quando ambos slopes≥2°, curvature, roughness,
TPI local/intermediário, local relief e gradient. Grade física e limites q=0,01
propagados pelos mesmos stencils I01/I04. C1 é INTERVENTION integral:
nenhuma herança automática de PASS. C0 passa, C1 falha preservação nas oito
ROIs terrestres. Em steep_rough, slope médio 27,6548°→25,0478° e mean |Δslope|
4,38888°. Isso caracteriza suavização/intervenção; não prova pior acurácia real.
`geomorphology.json` contém baselines, candidatas, diferenças e limites de cada
métrica para C0/C1/C2, sem descartar o interior.

## 15. Hidrologia — Gate E

Somente HYDROLOGIC_CONSISTENCY. Strict pits, profundidade>q, downslope e flats
por stencil válido 3×3. Célula robusta exige diferenças basais para todos os
oito vizinhos >2q em módulo, conforme gate congelado; orçamento ambíguo explícito.

| ROI | strict pits C0 / C1 | novos pits robustos | perda downslope robusta | flat C0 / C1 |
| --- | --- | --- | --- | --- |
| ocean_core | 232 / 232 | 0 | 0 | 0.88218689 / 0.88218689 |
| flat_land | 73 / 22 | 0 | 9 | 0.00508117676 / 0.00871276855 |
| moderate_slope | 39 / 10 | 7 | 10 | 4.57763672e-05 / 0 |
| steep_rough | 5 / 0 | 0 | 1 | 0 / 0 |
| valley_like | 158 / 15 | 7 | 48 | 0.000915527344 / 0.000289916992 |
| historical_positive_extreme | 180 / 153 | 0 | 0 | 0.459030151 / 0.383575439 |
| historical_south_edge_interior | 7 / 0 | 0 | 0 | 6.1515748e-05 / 0 |
| historical_south_edge_boundary | 16 / 0 | 0 | 0 | 3.05175781e-05 / 0 |
| multichunk_control | 259 / 26 | 15 | 33 | 1.76206279e-05 / 0 |

C0 passa. C1 falha em flat_land, moderate_slope, steep_rough, valley_like e
multichunk_control. Reduzir contagem total de pits não compensa novos pits
robustos ou perda de downslope robusto. Não há claim de drainage accuracy.
Depression volume, D8/Dinf connectivity e acumulação continuam indisponíveis
por ausência de engine validado e comparável, sem substituto inventado.

## 16. Stitching — Gate F

COSINE_FEATHER/P1, core128, halo16, suporte interior160 e overlap32 intactos;
chunk merge intacto. Medidos |primeira diferença|, segunda diferença/jump,
SEAM_SCORE=max(0, média at−média interior>32), e bins at,1–2,3–16,17–32,>32.
`stitching.json` separa ROI/chunk/eixo tile e fronteiras reais de chunk.
Tolerâncias S02/I04 preservadas. C0 passa endpoints suportados com delta zero;
C1 falha F em oito ROIs. Em steep_rough eixo x: Δseam≈0,0898454 m/px e
Δderivative≈0,334570 m/px. A associação à grade sob mudança global de B não
prova que o código de stitching gerou o novo padrão.

PSD de superfície e C−B, energia detrended, frações HF e períodos16/32/128/160
estão no scorecard. Frequências não suportadas são N/A, não PASS fabricado.
Chunk period permanece UNRESOLVED: dois chunks não sustentam periodicidade.
Fronteiras inexistentes e derivative sem suporte são explicitamente parciais.

## 17. Low-frequency drift

LF_delta=Gσ(C)−Gσ(B), sigma5/10/20, calculado em C exportado. A tabela usa
somente suporte completo válido e fora da margem externa 4σ. JSON também
reporta pixels válidos incluindo os efeitos de fill zero nas bordas.
P95 é quantil assinado, acompanhado de mean_abs/max_abs; não se chama menor LF melhor.

| ROI | σ5 mean |LF_delta| | σ10 | σ20 |
| --- | --- | --- | --- |
| ocean_core | 0.0111911003 | 0.0113331891 | 0.011276379 |
| flat_land | 0.0704528978 | 0.0431542258 | 0.0274105105 |
| moderate_slope | 1.0436001 | 0.546810645 | 0.167761235 |
| steep_rough | 3.74158167 | 2.46362097 | 1.18865324 |
| valley_like | 1.17083467 | 0.528335635 | 0.123452132 |
| historical_positive_extreme | 1.38552483 | 0.995389915 | 0.754095179 |
| historical_south_edge_interior | 1.57178968 | 1.15253685 | N/A |
| historical_south_edge_boundary | 1.48942722 | 1.02723589 | 0.531270478 |
| multichunk_control | 1.39482633 | 0.704121342 | 0.269017823 |

N/A em south_interior σ20 significa suporte insuficiente, não zero.
C1 produz drift de metros em ROIs de relevo, inclusive interior estrito.
Esse efeito de baixa frequência é parte da intervenção extensa de suavização.

## 18. Gain authorization

`GAIN_ABLATION = NOT_AUTHORIZED`; `GAIN_SOURCE = null`.
Não foi autenticado K para target/output scaling ou inverse transform omitido.
Não foram testados 2P/5P/10P/100P, não houve sweep, busca visual ou seleção
por reduzir residual/aproximar source. Regressão P≈aH_B+b não autoriza 1/a.

## 19. Composition decision

`COMPOSITION_DECISION = KEEP_CURRENT_B_PLUS_P`.
`NOTEBOOK_COMPOSITION_STATUS = REJECT_COUNTERFACTUAL_MATERIAL_CHANGE`.
C1 remove estrutura extensamente, com retorno de P muito menor, e falha D/E/F.
Provenance do target segue não autenticada. C2 é controle causal.
`PRODUCTION_CHANGE = false`; nenhum arquivo produtivo modificado.
A conclusão rejeita a adoção deste contrafactual no corpus atual, sem provar
qual era a composição correta para uma execução histórica desconhecida.

## 20. Origem provável da pequena magnitude

`SMALL_RESIDUAL_ORIGIN = MODEL_FORWARD_ON_CURRENT_INPUT_DOMAIN`.
H1: magnitude pequena já observada no output raw, condicional aos inputs atuais;
não se conclui que seja propriedade intrínseca para todo input/checkpoint.
H2: unidade/semântica unresolved; nenhuma transformação inversa demonstrada.
H3: fórmula high-pass/trend é fato documental, binding com checkpoint ausente;
contrafactual atual não é admissível para produção. H4: diferença de domínio
espectral é material e merece intervenção isolada; não foi provada a causa
da amplitude baixa nesta etapa.

Evidência S01-I07 reutilizada, sem novos forwards:

| ROI / chunk | controle I07 | mean |Δraw| | max |Δraw| |
| --- | --- | --- | --- |
| ocean_core / chunk_00000 | mask_only | 2.97157308e-05 | 0.00029787235 |
| ocean_core / chunk_00000 | dn_only | 0.0099841213 | 0.110170402 |
| flat_land / chunk_00000 | mask_only | 2.96007191e-05 | 0.000303210691 |
| flat_land / chunk_00000 | dn_only | 0.021687307 | 0.158033736 |
| steep_rough / chunk_00000 | mask_only | 2.83557202e-05 | 0.000176299363 |
| steep_rough / chunk_00000 | dn_only | 0.0530282932 | 1.06507552 |

Mask-only tem cobertura das nove ROIs (dez chunks); DN-only somente três ROIs.
DN produz efeito muito maior que mask nessas três. Não reproduzir C_hist em
I07 não refuta sensibilidade ao domínio DN-like; as perguntas são diferentes.

## 21. Limitações, determinismo e validação

Sem referência independente qualificada nem frame vertical autenticado;
B-spline/C_hist não foram usados como truth. Corpus finito e selecionado;
observações espaciais dependentes, sem p-values que presumam independência.
Suposições métricas são do pipeline atual, não autenticação do treino.
Gaussian literal em chunks finitos, reflect e zero-fill inválido: diagnóstico
com suporte estrito separado; não houve alteração furtiva para normalized convolution.
Comparações globais de estágios têm suportes distintos; razões pareadas
disponíveis para pós-guard, cancelamento e P/H_B. PSD não é radial isotrópico.

`DETERMINISM = EXACT_OFFLINE_REPLAY`; baseline e arrays/export repetidos exatos.
Ruff no projeto: PASS; format dos novos Python: PASS; git diff --check: PASS.
Suíte pertinente: 195 passed, incluindo 13 testes analíticos novos. Primeira
tentativa no sandbox: 175 passed/20 failures por hardlinks/temporários;
mesma suíte fora do sandbox: 195 passed; validação final em 10,82s, sem mudar produção.
Testes: constantes/dtype, impulso unitário/simetria/suporte41, determinismo,
identidades C1−C2 e C1−C0, contaminação NoData fora do suporte estrito,
regressão conhecida sem gain, ocean constante/ratios indefinidos,
sinal versus magnitude, rótulos descritivos e recusa de sobrescrita.
Os testes novos exigem SciPy opcional; sem runtime diagnóstico, usam skip explícito.

Compute do replay final: 107.612s até resultados/decisão,
antes do hash final; pico working set do processo 1375.14 MiB,
incluindo load de metadata/arquitetura. Novos forwards do checkpoint=0,
treinos=0. Comparação de custo produtivo N/A, produção intacta.
Outputs ignorados por Git. Arquivos novos: script de ablação, este relatório e
`tests/unit/test_sr_residual_composition.py`. Sem commit e sem push.

## 22. Claims permitidos e proibidos

Permitidos: magnitudes observadas, razões e seus suportes, associações
descritivas, localização da saída pequena antes do downstream, fatos escritos
no notebook, metadata ausente/encontrada e efeitos dos contrafactuais.
Proibidos: maior acurácia, menor erro real, melhor DTM real, gain ótimo,
composição correta por aparência e notebook=checkpoint provenance.
`CLAIM_SCOPE = DIAGNOSTIC_CAUSAL_LOCALIZATION_AND_STRUCTURAL_COUNTERFACTUALS_ONLY`.

## 23. Próxima etapa e decisão completa

`NEXT_STAGE = SPECTRAL_INPUT_DOMAIN_ABLATION`.
Escolhida por pequena saída já no forward, escala inversa não demonstrada,
composição contrafactual rejeitada e discrepância espectral documental com
sensibilidade I07 observada. **Não iniciada.**

```json
{
  "RAW_MEAN_ABS": 0.017092016928899768,
  "MERGED_MEAN_ABS": 0.014114879161449895,
  "EFFECTIVE_MEAN_ABS": 0.013860829688006499,
  "MERGE_ATTENUATION": {
    "ratio": 0.8258170595176497,
    "relative_reduction": 0.17418294048235028,
    "descriptive_band": "MODERATE",
    "classification": "MATERIAL_ATTENUATION",
    "quality_gate": false
  },
  "POSTGUARD_ATTENUATION": 1.0,
  "FINAL_ATTENUATION": {
    "ratio": 0.9820013001501814,
    "relative_reduction": 0.01799869984981861,
    "descriptive_band": "SMALL",
    "classification": "MINOR_ATTENUATION",
    "quality_gate": false
  },
  "CHECKPOINT_OUTPUT_UNIT": "UNRESOLVED",
  "CHECKPOINT_TARGET_SEMANTICS": "UNRESOLVED",
  "HIGH_PASS_B_MEAN_ABS": 3.1435830562329334,
  "MODEL_TO_BASE_HIGHPASS_RATIO": 0.004490060834710139,
  "HIGH_PASS_LIKE_OUTPUT": "NOT_SUPPORTED",
  "NOTEBOOK_COMPOSITION_STATUS": "REJECT_COUNTERFACTUAL_MATERIAL_CHANGE",
  "GAIN_ABLATION": "NOT_AUTHORIZED",
  "GAIN_SOURCE": null,
  "COMPOSITION_DECISION": "KEEP_CURRENT_B_PLUS_P",
  "SMALL_RESIDUAL_ORIGIN": "MODEL_FORWARD_ON_CURRENT_INPUT_DOMAIN",
  "PRODUCTION_CHANGE": false,
  "GATE_A": "PASS_ALL_COMPOSITIONS",
  "GATE_D": {
    "C0": "PASS",
    "C1": [
      "flat_land",
      "moderate_slope",
      "steep_rough",
      "valley_like",
      "historical_positive_extreme",
      "historical_south_edge_interior",
      "historical_south_edge_boundary",
      "multichunk_control"
    ]
  },
  "GATE_E": {
    "C0": "PASS",
    "C1": [
      "flat_land",
      "moderate_slope",
      "steep_rough",
      "valley_like",
      "multichunk_control"
    ]
  },
  "GATE_F": {
    "C0": "PASS_SUPPORTED_ENDPOINTS",
    "C1": [
      "flat_land",
      "moderate_slope",
      "steep_rough",
      "valley_like",
      "historical_positive_extreme",
      "historical_south_edge_interior",
      "historical_south_edge_boundary",
      "multichunk_control"
    ]
  },
  "DETERMINISM": "EXACT_OFFLINE_REPLAY",
  "NEXT_STAGE": "SPECTRAL_INPUT_DOMAIN_ABLATION",
  "next_stage_started": false,
  "CLAIM_SCOPE": "DIAGNOSTIC_CAUSAL_LOCALIZATION_AND_STRUCTURAL_COUNTERFACTUALS_ONLY",
  "new_forwards": 0,
  "holdout_consumed": false,
  "hypotheses": {
    "H1": "small numerical raw output observed conditional on current inputs",
    "H2": "UNRESOLVED: no authenticated output unit or inverse scale",
    "H3": "documentary highpass/trend formula, checkpoint linkage NOT_AUTHENTICATED",
    "H4": "documentary spectral scale mismatch, I07 sensitivity reused; causal source of weak amplitude not established"
  }
}
```
