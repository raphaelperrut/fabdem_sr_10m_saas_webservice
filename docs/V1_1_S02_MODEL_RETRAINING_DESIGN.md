# S02-I08 — desenho científico e operacional do novo treinamento SR

Data: 2026-10-19, America/Sao_Paulo. **TRAINING_DESIGN_STATUS = READY** para
construção do corpus e primeiro experimento proxy. Nenhum treinamento executado.
Há 63 macroblocks elegíveis: TRAIN 44, DEV 10, PROXY_EVAL 9. O manifesto EVAL
está selado. A disponibilidade de apenas nove blocos EVAL impede um PASS no
componente bootstrap sob a regra conservadora pré-registrada nesta etapa.
READY não é aprovação de modelo nem autorização de transferência ou produção.

## 1. Motivação

Construir um contrato novo, autenticado por construção, para testar reconstrução
3×. O checkpoint legado é exclusivamente comparador: sua semântica de target e
unidade aprendida continuam não autenticadas. Não reproduzir notebook, C_hist,
B-spline ou SR atual como verdade. Hipóteses distintas: A, aprender reconstrução
proxy em território reservado; B, transferir tecnicamente de 30→10. A não implica B.

O script é `scripts/design_sr_retraining.py`; os controles estão em
`tests/unit/test_sr_retraining_design.py`. Artefatos ignorados pelo Git:
`outputs/diagnostics/S02-I08-model-retraining-design/`.

## 2. Decisões I04–I07 e baselines preservados

I04 trouxe pequena melhora de stitching com COSINE_FEATHER. I05 demonstrou que
50 m é safety guard e adotou P1 preventivo. I06 localizou a pequena magnitude
em P_raw; gain sem fundamento e G5(B)+P rejeitado. I07 quase dobrou magnitude
com RGB/NIR ×10000, mas causou regressões estruturais, hidrológicas e de stitching.
Manter reflectance; encerrar procura de fortalecimento downstream do legado.

Branch: `feature/hydrology-sr-v1.1`; árvore inicial limpa.

| Referência | SHA autenticado |
|---|---|
| HEAD inicial e SR_BASELINE_S02_I08 | `1339df9899731b93aa22238437f47946aeebc037` |
| SR_BASELINE_S02_V1 histórico | `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4` |
| main, origin/main, v1.0.0 peeled | `dd292f0060d234f19fc1a9ac9302231aac763d01` |
| v1.0.0 objeto tag | `698ad90ccb23a407c49dc9ce6b047e7b5914b4a2` |
| Checkpoint legado SHA256 | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |

Origin: `https://github.com/raphaelperrut/fabdem_sr_10m_saas_webservice.git`.
`git ls-remote` confirmou feature/main/tag em leitura antes do desenho. Sem fetch,
commit ou push. `manifest_before.json` preserva 10.222 arquivos, incluindo tracked
files, checkpoint, source e S01/S02-I01–I07; `manifest_after.json` revalida hashes.
Arquivos produtivos não foram editados. Outputs de testes novos ficam separados
em `outputs/diagnostics/S02-I08-tests/`.

## 3. Limitação de truth

Não existe referência independente qualificada de 10 m. O target proxy é o
próprio source nativo antes de degradação conhecida. Isso permite medir erro de
reconstrução sintética, sem autenticar erro altimétrico absoluto, datum vertical,
drainage accuracy real ou melhoria de acurácia a 10 m. As nove ROIs I06 já usadas
em desenvolvimento permanecem REGRESSION_ONLY.

## 4. Scale-recursive supervision

`TRAINING_SUPERVISION = SCALE_RECURSIVE_3X_PROXY`;
`PROXY_TASK = SYNTHETIC_90_TO_30_RECONSTRUCTION`;
`PROXY_TARGET = NATIVE_SOURCE_DEM_AT_TARGET_GRID`;
`EVAL_CLAIM = PROXY_RECONSTRUCTION_ONLY`.

Os nomes 90→30 e 30→10 são nominais. Neste raster, o primeiro experimento é
96,402862→32,134287 unidades projetadas, com razão exata 3. O modelo inicial será
treinado do zero, orientado por Sentinel no grid alvo, para prever correção
métrica da base bilinear. Uma eventual transferência usa os parâmetros TRAIN
congelados, sem adaptação por ROI.

## 5. Source grid autenticado

Source: `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif`.
SHA256: `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.
323.352.469 bytes, uma banda int32, EPSG:3857, shape 7777×10393,
nodata None, scale 1, offset 0. Transform:

```text
[32.13428739056068, 0, -5677309.491509709,
 0, -32.13428739056068, -2999063.741483511]
```

Bounds: `[-5677309.491509709, -3248972.0945199016,
-5343337.842659611, -2999063.741483511]`.
Leitura integral confirmou 80.826.361/80.826.361 pixels válidos; zero é válido.
O contrato registra também hash lógico da máscara uint8 row-major, flags GDAL,
sidecars e hashes das evidências usadas. Nenhuma topografia foi inferida de zero.

R_NATIVE_X = R_NATIVE_Y = 32,13428739056068. Pixels quadrados, north-up,
sem shear/rotação. O espaçamento geodésico WGS84 nos cantos varia entre
28,245413 e 28,900736 m; unidades Web Mercator não são distâncias no terreno.
Geometria incompatível retorna BLOCKED_GRID_GEOMETRY e interrompe o desenho.

T_native aplica apenas float32 ×0,01 e round(2), como no contrato produtivo,
com máscara/nodata/finitude antes da conversão. Datum permanece não autenticado.
T_native nunca passa pelo grid produtivo de 10 m.

## 6. Operador de degradação

D3 = média aritmética de cada bloco completo 3×3, acumulada em float64 e
armazenada em float32. Suporte obrigatório 9/9; qualquer pixel inválido invalida
a célula coarse. Sem preenchimento, nearest, B-spline ou modelo.

Coarse usa a mesma origem e transform nativo ×3, com pixel 96,40286217168205.
Descartar uma linha sul e uma coluna leste: 18.169 pixels únicos. Target retido
7776×10392, coarse 2592×3464. Bordas territoriais incompletas de macroblocks
são inventariadas, mas não entram no corpus; isso é distinto do descarte D3.

## 7. B_proxy

GDAL/Rasterio bilinear coarse→grid nativo, mesma origem e CRS, uma thread.
É o mesmo princípio produtivo de interpolação DEM, sem refazer a grade de 10 m.
Uma segunda interpolação do suporte 0/1 exige todos os contribuintes válidos;
impede renormalização de pesos de NoData de preencher buracos. No limite externo
do raster vale o comportamento GDAL; patches ficam afastados por guard band.
O halo de dependência D3/bilinear é quatro pixels target; nenhum patch usa
source pertencente a outro bloco ou à exclusão I06.

## 8. Target residual e controles de identidade

`R_target_m = T_native - B_proxy`; `T_pred = B_proxy + R_pred_m`.
Não se usa T−Gaussian(T), high-pass arbitrário, legado ou interpolação como truth.
O controle analítico teve max |T−(B+R)| = 1,86e−9 m. Os 176 cores reais de TRAIN
tiveram máximo 4,77e−7 m; diferenças são de aritmética float32.

## 9. Unidade de saída

`NEW_MODEL_TARGET_UNIT = METERS_BY_CONSTRUCTION`;
`NEW_MODEL_TARGET_SEMANTICS = TARGET_DEM_MINUS_BILINEAR_BASE`.
São metros da convenção operacional ×0,01, sem alegar datum vertical autenticado.
Treino pode prever R_norm; a composição sempre inverte a escala antes de somar:
`R_pred_m = R_pred_norm * TARGET_SCALE_M`. Não confundir unidade autenticada do
novo target com unidade histórica não recuperada do checkpoint legado.

## 10. Contrato espectral

Sete canais: B_proxy, red, green, blue, nir, ndvi, dem_valid_mask. Máscara final
float32: 1 válido, 0 inválido, sem inversão. Earth Search sentinel-2-l2a,
B04/B03/B02/B08, fator produtivo 0,0001 uma vez, reflectance sem ×10000 adicional,
sem clipping das bandas. Janela inicial produtiva: agosto/2026, cloud de cena
≤30%, sem SCL/cloud mask por pixel. Espectral ausente é zero por banda e não
invalida automaticamente o DEM. A limitação de nuvens permanece explícita.

Na construção I09, reamostrar as bandas bilinear diretamente no grid proxy
nativo, com fonte/seleção produtivas. Na transferência, bandas no grid 10 m.
Salvar itens STAC, assets, máscaras, checksums, datas e versões. Esta etapa
não fez aquisição Sentinel nem construiu o corpus espectral.

O novo contrato usa literalmente a fórmula solicitada:
`float32((NIR-RED)/(NIR+RED+float32(1e-6)))`, após alinhamento das reflectances,
sem copiar NDVI de outro grid e sem clipping. Resultado não finito é erro.
Há uma diferença explícita em relação à implementação legada: ela usa piso com
sinal no denominador e clip [−1,1]. Os valores não são intercambiáveis em geral.
I09 precisa materializar a fórmula nova para treino e para o novo modelo na
transferência; o comparador legado mantém seu próprio NDVI autenticado. Isso
não altera hoje qualquer código produtivo. Essa distinção consta do contrato,
em vez de assumir silenciosamente que a fórmula nova reproduz a antiga.

## 11. Normalização

Mean/std populacionais (ddof=0) de B_proxy/R/G/B/NIR/NDVI, apenas em pixels
válidos únicos do suporte TRAIN elegível. R_target usa std de cores TRAIN válidos
únicos, sem clipping. Não duplicar overlaps ao ajustar estatísticas. Canal7
permanece 0/1. Entradas inválidas recebem zero no domínio normalizado.

`x_norm=(x-mean_train)/std_train`; `R_norm=R_m/TARGET_SCALE_M`.
DEV/EVAL e I06 usam os mesmos parâmetros salvos, sem ajuste por patch/ROI.
Desvio zero, suporte vazio ou não finito bloqueia o fit; não inventar divisores.
`normalization_plan.json` deixa parâmetros reais null: corpus espectral ainda
não existe. O desvio de 2,82 m da amostra diagnóstica não é TARGET_SCALE_M.

## 12. Arquitetura

MODEL_I08_A: SMP U-Net, encoder ResNet34, sete entradas, uma saída,
activation None, encoder_weights None, FROM_SCRATCH. Mesma família do legado
para limitar variáveis; sem fine-tuning, ImageNet silencioso ou architecture
search. A geometria teórica calculada é RF 1023 pixels para encoder conv7/pool3,
blocos [3,4,6,3] e decoder nearest + dois conv3 por nível. O suporte observado
efetivo é limitado pelo patch de entrada 160. Padding não contém observações
externas. O core reduz efeito de borda; não promete RF teórico sem padding.

## 13. Patches

Suporte 160×160, core central 128×128 `[16:144,16:144]`, halo 16 por lado.
Lattice fixa com stride 128, sem seleção por erro de modelo. Largura projetada
5.141,485982; largura física entre 4.519,27 e 4.624,12 m. Somente core válido
contribui à loss. A primeira proposta não faz augmentation ou busca de sampling.
Estratificação futura de TRAIN pode usar terreno prévio; DEV/EVAL preservam
distribuição espacial natural dos blocos e suportes válidos reservados.

## 14. Split espacial

Macroblock edge = max(30 km físicos, 6×patch), arredondado para múltiplo de três
pixels nativos. Isso também satisfaz max(30 km projetados, 6×160×R_NATIVE).
Resultou em 1065 pixels, 34.223,016071 unidades projetadas e pelo menos
30.081,36 m no terreno. A correção conservadora de Mercator evita chamar um
bloco de aproximadamente 26–27 km físicos de bloco de 30 km.

Inventário: 80 blocos; 63 completos elegíveis e 17 bordas incompletas excluídas.
Critérios prévios: bloco completo, fração válida ≥95%, ao menos um patch com
suporte DEM/D3/bilinear válido integral, estatísticas de terreno disponíveis.

Cada bloco é caracterizado integralmente por mediana de elevação, mediana de
slope físico, mediana de std nativo3×3, frações zero e válida. Rank médio em
empates; soma de ranks ordena estratos contíguos de até sete blocos. Shuffle
NumPy seed42 e alocação por déficit estratificado cumprem quotas globais do
método de maiores restos para 70/15/15. Apenas macroblocks recebem assignment.

| Split | Blocos | Patches válidos | Medianas de elevação dos blocos (m) | Medianas de slope (graus) |
|---|---:|---:|---|---|
| TRAIN | 44 | 1536 | 0–1146,89 | 0–20,72 |
| DEV | 10 | 340 | 0–941,69 | 0–18,50 |
| PROXY_EVAL | 9 | 309 | 0–1017,76 | 0–17,29 |

Há terreno plano e elevado em todos os splits; não se alegam regiões geográficas
independentes fora do mosaico. `SUFFICIENT_BLOCK_DIVERSITY` satisfaz mínimo
30 total/20 TRAIN/5 DEV/5 EVAL. Não é evidência de generalização de um modelo.

## 15. Prevenção de leakage e selo

Erosão simétrica de 84 pixels por lado em todos os blocos: 80 para meia guard
band e quatro para dependência D3/bilinear. Suportes observados opostos têm
separação de pelo menos 160 pixels; mesmo blocos vizinhos do mesmo split seguem
a erosão conservadora. Patch inteiro e suporte de degradação/interpolação não
atravessam bloco, split ou exclusão I06. Não se geram patches antes de atribuir
split como unidade estatística; o inventário de suportes é apenas geométrico.

`proxy_split_manifest.json` contém IDs/bounds, pixel bounds, patches, exclusões,
seed, algoritmo, hashes de arquivos e memberships. Criado com exclusividade,
`PROXY_EVAL_SEALED=true`. SHA256:
`0f3679a7d43798eb268e107f117c66cf6c2d458199ae53540df3f991b67ef047`.
I09 deve validar esse hash. Nenhuma métrica EVAL foi calculada. Caracterização
de terreno antes de atribuição usa somente source, nunca prediction/future error.
É proibido usar EVAL para LR, época, normalização, arquitetura, loss ou seleção.

## 16. Exclusão I06

As nove footprints do roi_manifest I01 são as mesmas capturas I06 autenticadas,
incluindo o controle multichunk de aproximadamente 20 km e controles sul
sobrepostos. Cada retângulo recebe buffer de um patch (5.141,485982 unidades
projetadas), convertido para pixel bounds conservadores. Excluem-se patches
cuja dependência D3/bilinear intersecte esses retângulos. IDs/geometrias/buffers
ficam no manifesto; nenhuma ROI foi promovida a EVAL. Regiões restantes dos
macroblocks intersectados podem participar se seus suportes forem disjuntos.

## 17. Distribuição do target

Amostra determinística dos primeiros quatro cores elegíveis por bloco TRAIN:
176 cores, 2.883.584 pixels. Sem consultar residual/erro DEV ou EVAL.

| Estatística R_target_m | Valor (m) |
|---|---:|
| mean | −0,002271 |
| mean_abs | 1,699748 |
| std | 2,818784 |
| RMS | 2,818785 |
| P01 / P05 | −8,343638 / −4,369995 |
| P50 | 0 |
| P95 / P99 | 4,535278 / 8,913696 |
| max_abs | 41,434692 |

Frações positiva 42,8961%, negativa 46,0357%, zero 11,0683%. JSON inclui min/max,
correlações de |residual| com slope/roughness por core e indicação de suporte.
Constantes têm correlação null. A amostra favorece deterministicamente o início
da lattice; não é estimativa espacial integral nem ajuste de normalização.
Esta é a escala de um target conhecido por construção, sem implicar que o novo
modelo aprenderá essa distribuição ou que residual maior seja melhor.

## 18. Otimizador, loss e seleção

Config congelada: Adam, LR 1e−4, betas 0,9/0,999, eps 1e−8, weight decay 0,
sem scheduler; máximo 30 épocas, early stopping patience5/min_delta0, seed42.
L1 de R_pred_norm contra R_target_norm, mean apenas de pixels válidos do core128.
Sem gradient/SSIM/GAN/perceptual/hydrology/spectral-edge loss.

Seleção: menor DEV residual MAE normalizado, macro-average igual por bloco;
empate escolhe época anterior. Salvar época/métrica, optimizer state, parâmetros
TRAIN e config completa. Batch size permanece pendente: I09 deve fixá-lo por
ensaio de memória antes do treino, sem consultar EVAL. Nesta etapa não houve
instanciação de modelo, treino, backward, optimizer.step ou checkpoint novo.

## 19. Baselines proxy

B0 bilinear; B1 bicubic comparador; B2 checkpoint legado no proxy 3× se houver
compatibilidade técnica, usando seu contrato original; M1 novo modelo.
Incompatibilidade B2 deve ser reportada, não corrigida com ganho ou semântica
inventada. B-spline é comparador opcional de interpolação. Único target da tarefa
é T_native; não minimizar MSE(M1,legacy) ou exigir igualdade ao legado.

## 20. Métricas proxy

Por macroblock, estrato de terreno e global macro-average: bias, MAE, RMSE,
mediana, NMAD=1,4826×median(|e−median(e)|), P01/P05/P50/P95/P99, max_abs,
frações |e|>0,25/0,5/1/2/5/10 m. Erro = predição−T_native. Registrar por bloco
MAE/RMSE candidato e bilinear, e improvement relativo `(B0−M1)/B0`. Se B0=0,
M1 deve ter erro zero e improvement recebe zero; denominadores explícitos.

Estrutura contra target: slope, aspect circular onde target slope≥2°, curvature
disponível, roughness, TPI, local relief, gradient; bias/MAE quando aplicável,
suporte pareado e stencils físicos S02. Primárias slope/roughness/curvature/relief.
Hidrologia: strict pits, downslope fraction, flat fraction e relações robustas
locais; consistência proxy, sem drainage accuracy real. Coarse consistency:
D3(T_pred)−L_coarse, bias/MAE/max_abs, apenas diagnóstico na primeira versão.

Bootstrap pareado por macroblock, seed42, 10.000 réplicas, IC percentil95% das
diferenças macro MAE_M1−MAE_B0 e RMSE_M1−RMSE_B0. Sem p-value por pixel.
Mínimo pré-registrado conservador de 20 blocos EVAL para considerar o componente
assessable; os nove atuais dão NOT_ASSESSABLE_SMALL_N. Não mudar o mínimo após
observar métricas. Aumentar diversidade exige outra versão de corpus e novo
pré-registro antes do treino, preservando este selo e a independência espacial.

## 21. Gates proxy

PASS exige cumulativamente: macro MAE M1<B0, macro RMSE M1<B0, mediana de
melhoria relativa por bloco ≥5%, pelo menos 70% de blocos EVAL com melhora de MAE,
e limite superior do IC da diferença de MAE ≤0. Se o IC for não assessable,
não atribuir PASS geral. 4,9% continua FAIL; thresholds não podem ser adaptados.

Gate estrutural: nenhuma primária pode piorar >2% no macro MAE contra target
versus bilinear. Baseline zero exige erro candidato zero. Endpoint indisponível
não vira PASS. Somente checkpoint escolhido em DEV e todos os gates proxy PASS
permitem transferência técnica; com nove blocos, o desenho atual suporta
primeiro treino exploratório e resultados descritivos, sem superar o gate de CI.

## 22. Gates de transferência 30→10

Executar somente após pré-requisitos, em etapa posterior autorizada. Mesmas nove
ROIs, source atual, target10, reflectance atual, máscara atual, COSINE_FEATHER,
P1, threshold50, composição B+R_pred_m. Aplicar input mean/std e target inverse
scale de TRAIN. O novo NDVI segue o contrato explícito da seção10. Comparador
CURRENT_PRODUCTION é o legado, nunca target ou ranking de altitude accuracy.

Gate A obrigatório: CRS/transform/shape/validity/NoData/nonfinite/determinismo,
P1/postguard/COG/readability; qualquer falha REJECT. D: reportar toda a
geomorfologia S02 e intervenções destrutivas, sem exigir igualdade ao legado.
E: robust new pits/downslope loss, strict pits/flats, regras S02; regressão
robusta generalizada (≥3/9 ROIs) rejeita. F: tile/chunk seams, first/second
differences, distance bins e periodicidade; imprint forte rejeita.

Referências numéricas S02 preservadas: seam/first differences baseline+0,02;
second differences baseline+0,04; amplitudes periódicas baseline+q; q=0,01 m.
Gate E usa faixa ambígua ±0,02 e allowance zero para piora robusta. Os arquivos
de gates I01 e contrato I07 estão identificados por hash no manifesto.

Ocean obrigatório: ceiling mean_abs C=0,022613123956531353 m congelado em I01,
pits/flats/slope/roughness/PSD. Flat: roughness P95>legado P95+q ou piora
hidrológica robusta rejeita, mais slope e periodicidade reportados. Sem interpretar
textura maior como melhoria. Registrar mean_abs P_raw/P_candidate/effective,
máximos, quantis e frações de sinal; magnitude maior não é critério positivo.

## 23. Metadata e provenance

ID reservado: `deepdem-fabdem-s2-v1.1-proxy3x-m1`. JSON Schema draft2020-12 em
`checkpoint_metadata_schema.json`: model/architecture, commit/script/split/source
hashes, contratos DEM/Sentinel, ordem/escalas/NDVI/mask, mean/std TRAIN,
TARGET_SCALE_M positivo, target/units/composition, loss/optimizer/LR/epochs,
época selecionada/DEV metric/optimizer state, seed/versões/memberships,
proxy metrics e limitações obrigatórias. Desvios de input devem ser positivos;
hashes SHA256 de 64 caracteres. I09 também deve verificar disjunção dos IDs,
época selecionada≤épocas executadas e autenticar os próprios arquivos referidos.
O script hash no decision identifica o desenho executado; training commit e
training script hash pertencerão ao treinamento futuro, não a um HEAD inventado.

## 24. Claims

O único claim atual é TRAINING_DESIGN_AND_SCALE_RECURSIVE_PROXY_ONLY. Se todos
os gates futuros passarem, será defensável afirmar que o modelo aprende melhor
a tarefa scale-recursive em regiões reservadas e transfere sem regressões
técnicas detectadas no corpus I06. Não afirmar melhoria de altitude accuracy10m.

Estados futuros: REJECT_PROXY, PASS_PROXY_ONLY, PASS_PROXY_AND_TECHNICAL_10M.
Somente o último permite abrir adoção produtiva separada; nenhum promove
checkpoint automaticamente. O modelo produtivo atual permanece preservado.

## 25. Compute, reprodução e validação

Design executado em 27,6 s antes da serialização; preservação inicial em 49,1 s.
CPU Intel Family6 Model151, 12 CPUs lógicas; Python3.12.4, NumPy2.4.6,
Rasterio1.5.1, pyproj3.7.2, PyTorch2.13.0, SMP0.5.0 via package metadata.
Sem import/forward de modelo na execução do script de design. Sem instalação.
80.808.192 pixels nativos retidos: materialização integral de sete canais
float32 seria 2.262.629.376 bytes (~2,11 GiB), excluindo máscaras/targets/cache.
Cada entrada160×160×7 ocupa 716.800 bytes; isso não estima memória de backprop.
I09 deve usar construção por blocos/cache, medir memória e registrar batch size.
Não há ETA de treinamento medido nem nova avaliação de hardware GPU nesta etapa.

```powershell
.venv/Scripts/python.exe -B scripts/design_sr_retraining.py
.venv/Scripts/python.exe -B -m pytest tests/unit/test_sr_retraining_design.py --no-cov
.venv/Scripts/python.exe -m ruff check .
git diff --check
.venv/Scripts/python.exe -B scripts/design_sr_retraining.py --verify
git status --short
```

O diretório padrão já contém resultados: repetir design ou verify recusa
overwrite. Para reprodução usar diretório novo em outputs/diagnostics e manter
este selo. O primeiro comando autentica o HEAD fixo e cria manifest_before quando
necessário; nesta execução a preservação foi iniciada em árvore limpa antes dos
novos arquivos. Testes analíticos cobrem D3/máscara/geometria/bilinear/identidade,
unidades/inversão de escala/TRAIN-only/reflectance/NDVI, core/halo, assignment
seedado, guard bands/I06/selo, metadata, recusa de overwrite e ausência de treino.

Validação final: Ruff em todo o repositório passou; os dois arquivos Python novos
passaram format --check; git diff --check passou. Os 33 testes específicos e a
suíte completa passaram: 647 passed, 1 skipped, um aviso preexistente de
depreciação httpx/Starlette, em 29,83 s. A suíte no sandbox ficou bloqueada no
primeiro TestClient local; após interrompê-la, quatro testes de API isolados
passaram fora do sandbox e a suíte completa terminou nesse mesmo modo. Não se
alterou produção para contornar a limitação do ambiente.

`artifact_audit.json` verificou 63 IDs únicos, memberships, hash do selo, oito
arquivos de evidência, nove exclusões e 2.185 patches: nenhuma violação espacial.
`validation.json` registra checks e logs/JUnit; o manifesto final revalida os
10.222 arquivos protegidos e os hashes dos novos entregáveis. Fixtures de testes
podem conter pesos sintéticos de testes antigos; nenhum checkpoint treinado
foi gerado ou checkpoint produtivo substituído.

```text
?? docs/V1_1_S02_MODEL_RETRAINING_DESIGN.md
?? scripts/design_sr_retraining.py
?? tests/unit/test_sr_retraining_design.py
```

## 26. Próxima etapa e decisões

`NEXT_STAGE = S02_I09_PROXY_CORPUS_BUILD_AND_FIRST_TRAINING`, não iniciada.
Preparar espectrais target-grid, validar suportes, ajustar estatísticas apenas
em TRAIN, fixar batch por memória e materializar treinamento com metadata.
O corpus atual satisfaz o mínimo para primeiro experimento, mas não o mínimo
conservador do CI; sem corrigir isso por novo pré-registro antes do treinamento,
o resultado deverá permanecer descritivo/NOT_ASSESSABLE e a transferência bloqueada.

```text
TRAINING_DESIGN_STATUS = READY
TRAINING_SUPERVISION = SCALE_RECURSIVE_3X_PROXY
SOURCE_NATIVE_RESOLUTION = [32.13428739056068, 32.13428739056068]
PROXY_LOW_RESOLUTION = [96.40286217168205, 96.40286217168205]
PROXY_TARGET_RESOLUTION = [32.13428739056068, 32.13428739056068]
DEGRADATION_OPERATOR = 3X3_VALID_MEAN
PROXY_BASE_INTERPOLATOR = BILINEAR
TARGET_SEMANTICS = NATIVE_TARGET_MINUS_BILINEAR_BASE
TARGET_UNIT = METERS_BY_CONSTRUCTION
TARGET_SCALE_POLICY = TRAIN_STD_ONLY
INPUT_DOMAIN = CURRENT_REFLECTANCE
CHANNEL7 = 1_VALID_0_INVALID
MODEL_ARCHITECTURE = SMP_UNET_RESNET34_7_TO_1
MODEL_INIT = FROM_SCRATCH
LOSS = L1_NORMALIZED_RESIDUAL_CORE128
PATCH_SUPPORT = 160
LOSS_CORE = 128
HALO = 16
SPATIAL_SPLIT = BLOCKED_70_15_15
PROXY_EVAL_SEALED = true
CORPUS_BLOCK_COUNTS = TRAIN 44 / DEV 10 / EVAL 9
PROXY_CORPUS_STATUS = SUFFICIENT_BLOCK_DIVERSITY
INDEPENDENT_10M_TRUTH = ABSENT
TRAINING_EXECUTED = false
PRODUCTION_CHANGE = false
NEXT_STAGE = S02_I09_PROXY_CORPUS_BUILD_AND_FIRST_TRAINING
CLAIM_SCOPE = TRAINING_DESIGN_AND_SCALE_RECURSIVE_PROXY_ONLY
```

Resoluções do bloco acima são unidades projetadas EPSG:3857. Os dados físicos
e a limitação NOT_ASSESSABLE_SMALL_N estão nos contratos e nesta documentação.
