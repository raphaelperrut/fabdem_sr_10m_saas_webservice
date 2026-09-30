# V1.1 / S01-I01 — Auditoria DeepDEM e diagnóstico quantitativo

Data: 2026-09-18. Baseline auditado: `dd292f0060d234f19fc1a9ac9302231aac763d01`.
Branch: `feature/hydrology-sr-v1.1`. Antes de qualquer edição, `git status --short`
estava vazio e `HEAD` e `v1.0.0^{}` resolviam para esse commit. Nenhum commit,
push, merge, mudança de tag ou alteração da inferência foi realizado nesta etapa.

## 1. Conclusão e níveis de evidência

O código de produção trata a saída da rede como correção em metros, sem
denormalização, e a soma ao MDT escalado, arredondado e reamostrado por bilinear.
O notebook disponível constrói um residual de alta frequência de um HR DEM:
`HR - gaussian_filter(HR, sigma=5)`. Não há divisão por constantes, padronização
ou deslocamento explícito do target. Na inferência do notebook, a base da soma
é uma tendência gaussiana do primeiro canal, diferente da base de produção.

Há divergências confirmadas entre esses dois códigos: escala espectral, polaridade
da máscara, construção da base e pré-processamento espacial. Isso não comprova,
sozinho, que o checkpoint foi treinado exatamente com o notebook disponível.
O checkpoint não contém contrato de normalização e registra `epoch=15`, enquanto
o notebook configura `max_epochs=5`. Não se recomenda multiplicar arbitrariamente
o residual ou corrigir o contrato antes de recuperar a proveniência do treinamento.

Classificação usada neste documento:

- **C — código:** comportamento executável do baseline, por leitura de funções e chamadas.
- **N — notebook:** código escrito no notebook original; não comprova execução histórica.
- **K — checkpoint:** metadados e tensores inspecionados em CPU, sem execução de inferência.
- **H — não verificado:** hipótese dependente dos dados, ambiente ou histórico de treinamento.

As células de código relevantes do notebook não têm saídas salvas que comprovem
estatísticas dos rasters de treino. Esta etapa não executou STAC, treinamento ou
inferência geoespacial real. Não foram fornecidos SR e baseline reais para comparação.

## 2. Arquitetura efetiva

Os caminhos abaixo são relativos à raiz do repositório. As linhas referem-se ao
baseline auditado, que não foi alterado nestes arquivos.

| Etapa | Implementação e evidência C |
| --- | --- |
| Composição real | `src/dtm_sr/interfaces/local_pipeline.py:317-378` e `src/dtm_sr/interfaces/worker/runner.py:140-197`: runner PyTorch, stack builder, tiler e executor por chunks |
| Orquestração | `src/dtm_sr/application/workers/real_pipeline_execution.py:212-364`, `RealPipelineExecutor.execute`: ler MDT, STAC, alinhar, stack, inferir, compor, validar e exportar |
| Parâmetros do upload | `src/dtm_sr/application/workers/real_pipeline_worker.py:648-674`, `_execution_config_for_job`: escala vertical e `zero_is_nodata` vêm das opções do MDT |
| Grade | `src/dtm_sr/application/processing/grid_alignment.py:132-169,292-327`, `build_target_grid`: mantém CRS, origem no canto superior esquerdo e dimensões com `ceil` |
| MDT e máscara | `src/dtm_sr/infrastructure/raster/real_input_alignment.py:280-370,691-827`, `read_fabdem` / `_read_preprocessed_fabdem_band` |
| Sentinel-2 | `src/dtm_sr/infrastructure/providers/stac_sentinel_provider.py:255-285,327-342,387-418`: consulta por AOI/data/nuvens, ordena candidatos por cobertura de nuvens, seleciona primeira cena com bandas |
| Alinhamento e NDVI | `src/dtm_sr/infrastructure/raster/real_input_alignment.py:373-416,615-664,831-909`; NDVI antes do fator espectral do stack |
| Stack | `src/dtm_sr/application/processing/stack_builder.py:108-202,284-340`: ordem do schema, máscaras por canal e multiplicação espectral |
| Rede | `src/dtm_sr/ml/deepdem_smp_unet.py:75-159` e `src/dtm_sr/ml/pytorch_model_runner.py:193-221`: SMP U-Net ResNet34, 7→1, `eval`, `inference_mode`, float32 |
| Tiles | `src/dtm_sr/application/processing/tiling.py:16-38,175-221,242-321,370-505`: núcleo padrão 128, halo até 32 pixels, feather por padrão |
| Composição | `src/dtm_sr/application/workers/real_pipeline_execution.py:442-509`, `finalize_residual_model_output` |
| Chunks e mosaico | `src/dtm_sr/infrastructure/raster/chunked_executor.py:67-226,516-637,639-811`; configurações em `application/processing/spatial_chunking.py:12-25` |
| Exportação | `src/dtm_sr/infrastructure/raster/cog_exporter.py:25-39,70-217`, `CogExporter`: float32, nodata -9999, DEFLATE/predictor 3, blocos 512, overviews nearest 2/4/8/16 quando cabíveis |

### 2.1 Fluxo matemático da execução sem mosaico espacial

Seja `D` a banda 1 do MDT original, `s` a escala vertical configurada e `V` sua
validade: máscara Rasterio > 0, valor finito, diferente de nodata declarado e,
quando `zero_is_nodata=True`, diferente de zero. A escala padrão é 1; a leitura
não aplica automaticamente `dataset.scales` ou `dataset.offsets` do MDT.

```text
D_pre = round_float32(s × D, 2) nos pixels V
B = bilinear(D_pre, grade_alvo, ignorando nodata)
V10 = nearest(V, grade_alvo) E finito(B) E B diferente do sentinel de warp
X = [B, 0.0001×R, 0.0001×G, 0.0001×Blue, 0.0001×NIR, NDVI, V10]
r_tile = f_theta(X_tile)                       # nenhuma inversa de normalização
r_merge = soma(w_tile × r_tile) / soma(w_tile) # feather padrão
c = r_merge se finito e |r_merge| <= 50; caso contrário, 0
Z = round(B + c, 2) se V10; caso contrário, -9999
```

`B` acima é o canal já preparado: pixels inválidos têm preenchimento zero para
a rede e são protegidos pela máscara. A soma ocorre apenas nos válidos. Os seis
canais contínuos são preenchidos com zero onde a máscara do canal os invalida.
Não há z-score, subtração de média do MDT ou divisão do residual no runner.

A grade tem pixels de 10 unidades em CRS projetado (a implementação presume
metros). Para WGS84/CRS84, converte 10 m em graus aproximados na latitude central.
Logo, não é uma malha métrica de 10 m constantes em todo o domínio geográfico.
AOIs/chunks são janelas da grade global calculada a partir do MDT completo.
A leitura do MDT inclui um pixel nativo de halo para bilinear. Não há garantia
de igualdade com interpolação posterior do QGIS, que pode usar outra grade,
algoritmo, máscara, precisão e origem.

### 2.2 Tiles, chunks e efeito sobre o produto

O tensor é `[1,7,H,W]`. O runner extrai `[1,1,H,W]` para uma grade sem transformar
a amplitude. O tiler recorta janelas, infere sequencialmente e usa pesos lineares
de borda separáveis; também existem estratégias crop e average. Médias podem
atenuar divergências entre previsões nas sobreposições, mas não há fator global
de redução do residual. Não se encontrou padding explícito no runner/tiler;
compatibilidade de tamanhos de borda com a versão SMP precisa de ensaio real.

O executor espacial divide AOI WGS84 em chunks de 10 minutos de arco, com 45
segundos de expansão por padrão. Overrides de AOI ou um único chunk delegam
diretamente. Cada chunk seleciona sua cena e executa composição/arredondamento.
Há cache de GeoTIFFs de chunks; retomadas podem pular inferências já prontas.

O mosaico trabalha sobre **elevações já compostas**, não residuais brutos:

1. `_blend_chunk_with_feather` descarta nodata/não finitos e valores próximos de
   zero em uma faixa de 32 pixels nas bordas; o limiar adaptativo fica entre
   0,1 e 5 m (`_near_zero_missing_threshold`, linhas 813-831).
2. Reprojeta dados/pesos por bilinear e combina com pesos de distância à borda.
3. `_repair_mosaic_with_reference_dem` (834-982) pode substituir buracos e
   elevações finais com módulo ≤5 m por uma base bilinear do **MDT original**,
   se essa referência tem módulo >5 m. Apesar do nome `reference_dem_path`,
   a chamada em `execute:183-212` passa `request.fabdem_path` para esse papel.
   A referência independente opcional é outro argumento, usado em QA.
4. `_apply_original_dem_mask_to_mosaic` (985-1105) reaplica máscara original por
   nearest, incluindo a opção de zero, e força -9999 onde ela é inválida.
5. Arredonda o mosaico novamente, exporta float32 e COG.

**Constatação C:** a V1.0 já possui comparações internas com WarpedVRT bilinear
e bicúbico em `_build_scientific_validation` (1116-1295), além do reparo descrito.
Esses caminhos foram preservados. A nova ferramenta não os chama, não gera
interpolação e não usa o baseline externo como entrada da rede.

Os chunks limitam algumas etapas, mas o mosaico, `filled`, pesos, exportação em
MemoryFile e partes do reparo ainda alocam arrays globais. A garantia de memória
limitada desta entrega se aplica ao diagnóstico novo, não a todo o pipeline V1.0.
O exportador tenta driver COG; se falhar, retorna GTiff com tiles/overviews e
registra o driver efetivo. Portanto, o nome COG não garante sucesso dessa conversão.

## 3. Contrato dos sete canais

Fonte C: [schema canônico](model_cards/deepdem-fabdem-s2-v0.input_schema.json),
`input_schema.py:21-29` e `stack_builder.py`. Índices abaixo são do tensor (base 0);
o schema e as bandas GeoTIFF usam índice +1. Todo o tensor chega como float32,
inclusive o canal de máscara descrito como uint8 no schema.

| Índice / canal | Origem, unidade e faixa de produção | Pré-processamento / inválidos | Evidência N e compatibilidade K |
| --- | --- | --- | --- |
| 0 / MDT | Banda 1 do MDT; metros após escala declarada; sem limites fixos de elevação | Escala, round 2 casas, bilinear; fator do stack = 1; zero onde inválido | Notebook usa SRTM reamostrado por cubic; não normaliza. K confirma apenas uma das 7 posições, não seu significado |
| 1 / R | Sentinel-2 B04; DN × 0,0001, nominalmente reflectância; sem bound numérico imposto | Bilinear, fator do schema uma vez; zero se MDT ou banda inválidos | Notebook grava R bruto sem fator; identidade semântica não está nos pesos |
| 2 / G | B03, mesma unidade/política do R | Mesmo processamento | Notebook G bruto; escala divergente |
| 3 / B | B02, mesma unidade/política do R | Mesmo processamento | Notebook B bruto; escala divergente |
| 4 / NIR | B08, mesma unidade/política do R | Mesmo processamento | Notebook NIR bruto; escala divergente |
| 5 / NDVI | `(NIR-R)/(NIR+R)`, adimensional, [-1,1] | Denominador protegido com epsilon 1e-6 e sinal; clip; zero se máscara MDT ou NDVI | Notebook usa `+1e-10`, sem clip explícito, sem escala posterior; dtype dos intermediários não comprovado |
| 6 / nodata_mask | Validade do **MDT**, {0,1} | nearest; 1 válido, 0 inválido; não inclui automaticamente falhas espectrais | Notebook faz 1 nodata, 0 válido: polaridade oposta; K não identifica polaridade |

Faixa nominal de reflectância é aproximadamente 0–1 quando o asset é DN na escala
esperada; a implementação não restringe bandas a esse intervalo nem comprova que
todos os assets estejam nesse encoding. O provider fixa `scale_factor=0.0001`,
mas o stack lê o fator do schema, não um fator dinâmico por asset. Não há aplicação
de offsets radiométricos, `raster:bands` ou `dataset.scales/offsets` nos caminhos
auditados. Se o asset já for reflectância física, o stack a divide novamente
por 10.000; se houver offset, o NDVI calculado no DN pode mudar. São riscos
condicionais, não prova de dupla conversão nas cenas efetivamente utilizadas.

NDVI é calculado após alinhamento e antes da escala espectral. Um fator comum
multiplicativo cancela na razão, exceto o efeito do epsilon; offsets não cancelam.
O notebook usa `s2_src.read()` sem conversão prévia explícita para float: se o
dtype for unsigned, operações de diferença/soma podem sofrer efeitos de dtype.
Isso depende dos GeoTIFFs originais ausentes e permanece H.

No caminho Sentinel com mesmo CRS (`_read_dataset_band_same_crs:886`), o código
usa `read` sem `read_masks` e invalida nodata declarado/não finitos. Assim uma
máscara interna com valores finitos e sem nodata pode não ser respeitada.
No warp entre CRSs há delegação ao GDAL, sem reprojeção explícita de máscara
separada equivalente à do MDT. A seleção por nuvens é por cena; a chamada real
ao NDVI não passa máscara de nuvens/SCL por pixel. O NDVI calculator aceita essa
máscara como API, mas isso não significa que ela seja usada na execução real.

## 4. Residual: treinamento × inferência

Fonte N: [DEM_SuperRes.ipynb](../models/DEM_SuperRes.ipynb). As linhas referem-se
ao JSON original; células citadas usam índices zero-based do array `cells`.

| Questão | Evidência | Conclusão |
| --- | --- | --- |
| Target | Notebook célula 7, linhas 292-303: HR lido por shape/cubic, `trend=gaussian_filter(hr,sigma=5)`, `residual=hr-trend` | N: detalhe de alta frequência, não `HR - base_bilinear_MDT` nem elevação absoluta |
| Escala do target | Célula 8, 366-370: `target_data.astype(np.float32)`; célula 9, 393-407: forward e L1Loss diretos | N: não há normalização explícita/inversa. Unidade herdada do HR, presumivelmente metros, mas datum/unidade do arquivo não estão comprovados |
| Persistência do target | Célula 7, 298-303: profile de S2, altera apenas count e escreve residual | N: dtype e nodata herdados. H: pode quantizar/truncar residual se profile não for float; arquivos necessários para confirmação |
| Base no notebook | Célula 10, 441-449: Gaussian do primeiro canal + residual_pred | N: soma à tendência suavizada, não ao primeiro canal integral |
| Saída bruta em produção | `pytorch_model_runner.py:193-221,428-492`, `predict`, `_output_to_grid` | C: tensor float32 da rede, convertido para grade, sem ganho/offset ou denormalização |
| Soma atual | `real_pipeline_execution.py:460-478` | C: `base_value + residual_value`, ambos tratados como metros |
| Rejeição extrema | Mesma função, 474-477 | C: módulo >50 vira **zero**, não é limitado a ±50. Critério aplicado depois do merge dos tiles |
| Não finitos | `application/ports/super_resolution_model.py:171-180` e finalizador 475 | C: DTO normal normalmente rejeita não finitos antes; guarda no finalizador também existe |
| Arredondamento | `real_input_alignment.py:761-765`; finalizador 478; mosaico 600-602 | C: MDT antes da reamostragem; elevação depois da soma; novamente após mosaico. Não há round do residual isolado |
| Atenuação | `tiling.py:424-505`; `chunked_executor.py:639-811,834-982` | C: merge e reparo podem alterar amplitude; correções pequenas podem desaparecer com precisão centimétrica; não se provou bug de escala multiplicativa do residual |
| Estatística antiga | `_grid_statistics`, `real_pipeline_execution.py:532-554` | C: conta todos os elementos sem máscara; estatística final inclui -9999, e a chamada denominada raw recebe residual já mesclado |

**Não há evidência de um divisor de target a ser invertido.** A discrepância
confirmada é entre bases/entradas documentadas, e não um fator de denormalização
demonstrado. A diferença `COG - B` também inclui rejeição, arredondamento, float32,
mistura e eventual reparo. A diferença `COG - interpolação_QGIS` inclui ainda
diferenças entre a base interna e a interpolação externa. Nenhuma delas equivale,
em geral, à saída bruta da rede.

### 4.1 Inspeção do checkpoint local

Inspecionado com `torch.load(..., map_location='cpu', weights_only=True)`;
não foi utilizado unpickling irrestrito para esta auditoria.

| Item K | Valor |
| --- | --- |
| Arquivo | `models/deepdem_model.ckpt` |
| SHA256 | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| Tamanho | 293676105 bytes |
| `epoch` / `global_step` | 15 / 195 |
| Lightning | 2.5.5 |
| `state_dict` | 278 entradas |
| `model.encoder.conv1.weight` | [64, 7, 7, 7] |
| `model.segmentation_head.0.weight` | [1, 16, 3, 3] |
| Bias da saída | 0.003569479798898101 |
| Chaves de topo | epoch, global_step, pytorch-lightning_version, state_dict, loops, callbacks, optimizer_states, lr_schedulers |
| `hyper_parameters` | Ausente |

As dimensões corroboram 7 entradas e 1 saída e são compatíveis com a arquitetura
declarada. Os pesos não identificam R/G/B/NIR, polaridade da máscara, unidade do
target ou seu fator. Esta inspeção não executou carregamento completo na U-Net;
o loader de produção reconstrói SMP sem encoder pretrained, remove prefixo
`model.`, chama `load_state_dict(strict=False)` e **rejeita** chaves faltantes ou
extras quando a configuração strict (padrão) está ativa.

Para repetir a inspeção mínima no PowerShell, a partir da raiz:

```powershell
& .\.venv\Scripts\python.exe -c "import torch; c=torch.load('models/deepdem_model.ckpt',map_location='cpu',weights_only=True); print(list(c)); print(c['epoch'],c['global_step']); print(c.get('hyper_parameters')); print(c['state_dict']['model.encoder.conv1.weight'].shape); print(c['state_dict']['model.segmentation_head.0.weight'].shape)"
Get-FileHash .\models\deepdem_model.ckpt -Algorithm SHA256
```

## 5. Água, zero e nodata

| Caso | Entrada/modelo | Final sem chunks | Mosaico por chunks |
| --- | --- | --- | --- |
| Nodata declarado ou máscara interna inválida | Invalida MDT, nearest preserva cobertura, canais preenchidos com zero e canal 7=0 | -9999 | Máscara original reaplicada → -9999 |
| Zero real válido, opção false | Válido se máscara/nodata permitem; pode ser misturado por bilinear; canal 7=1 | Rede pode corrigir sua base | Heurística de near-zero pode removê-lo na borda ou substituí-lo por referência significativa |
| Zero com opção true | Excluído antes de escala/round/resampling, canal 7=0 | -9999 | Reaplicação final exclui a região correspondente |
| Zero com nodata declarado=0 ou máscara inválida, opção false | Continua inválido: false não revoga nodata/máscara | -9999 | -9999 |
| Espectral inválido e MDT válido | Só o canal afetado (e NDVI quando aplicável) recebe zero; canal 7 continua 1 | Pode gerar elevação válida | Mesmo risco, acrescido de mistura de cenas |

O zero não tem significado hidrológico próprio no modelo atual. Valores que
arredondam para zero após a escala não são automaticamente reclassificados por
`zero_is_nodata`, pois a decisão ocorre antes dessas operações. A rede pode
calcular valores onde o MDT foi mascarado, mas o finalizador e a máscara final
descartam-nos. O preenchimento zero do tensor não é reconstrução do leito.

Consequentemente, um rio de margem dupla representado como zero/nodata pode
permanecer sem elevação no produto final. Perde-se a distinção entre ausência de
cobertura e água. Mesmo com opção false, heurísticas do mosaico introduzem um
risco adicional para terreno baixo válido. Não foi reconstruído nenhum pixel.

Separação futura proposta, mantendo proveniência e sem inferir água somente do zero:

- `coverage_nodata_mask`: ausência real de cobertura ou medição utilizável.
- `water_mask`: classificação hidrológica independente e versionada; pode se
  sobrepor a nodata do produto de origem, sem ser automaticamente ausência de cobertura.
- `valid_terrain_mask`: terreno com medição válida, respeitando cobertura e a
  política explícita para água; não é apenas o complemento de `water_mask`.
- `reconstructed_water_mask`: subconjunto de água efetivamente reconstruído,
  distinto de observação original, com método/confiança/proveniência associados.

As máscaras originais precisam ser preservadas como evidência; preencher água
no futuro não deve transformar pixels reconstruídos em observados. O módulo
hidrológico futuro atuará apenas sobre o MDT-SR e precisará de regra explícita
para impedir que a reaplicação atual de máscara apague reconstruções autorizadas.
Nada disso foi implementado nesta etapa.

## 6. Ferramenta independente de comparação

Entrada obrigatória: dois GeoTIFFs de uma banda, já na mesma grade, em metros e
datum vertical compatível. O baseline é produzido externamente pelo usuário.

```powershell
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr.py `
  --sr-path .\meu_mdt_sr_10m.tif `
  --baseline-path .\meu_mdt_interpolado_qgis_10m.tif `
  --output-dir .\diagnosticos\S01-I01 `
  --block-size 512 `
  --sample-size 200000 `
  --seed 42
```

Também aceita o comando solicitado `python scripts/diagnose_sr.py ...` quando o
ambiente do projeto está ativo. Dependências: NumPy e Rasterio (extra `geo`).
O script funciona a partir do checkout sem instalar o pacote DTM-SR.

Saídas iniciais S01-I01: `diagnosis.json` e `diagnosis.md`. A
[S01-I03b](V1_1_S01_SPATIAL_DIAGNOSTICS.md) adiciona GeoJSONs, extremos,
vizinhanças e rasters opcionais de delta/classes; nenhum raster de entrada é escrito. Relatórios existentes
não são sobrescritos. O JSON registra hashes SHA256, incluindo sidecars conhecidos
pelo Rasterio, grades, máscaras declaradas, parâmetros e versões NumPy/Rasterio/GDAL.

Valida CRS não ausente/igual, dimensões, bandas e interpretação Area/Point
estritamente. Desde S01-I03a, aceita ruído numérico de georreferenciamento até
`GRID_ALIGNMENT_TOLERANCE_PIXELS = 1e-4` pixel. Substitui a igualdade exata de
resolução/afim pela distância acumulada nos quatro cantos externos
`(0,0)`, `(width,0)`, `(0,height)`, `(width,height)`: transforma cada canto pelas
duas afins e calcula `hypot(ΔX/resX_SR, ΔY/resY_SR)`. Rejeita somente quando o
máximo é **> 1e-4**; igualdade é aceita, sem arredondamento na decisão.
Não usa tolerância relativa às coordenadas CRS ou `isclose` por coeficiente.
O JSON/Markdown registra `grid_alignment_tolerance_pixels`,
`maximum_grid_corner_offset_pixels` e `resampling = none`. As afins/resoluções
originais continuam registradas. Não há warp, transformação de datum ou
reamostragem; compara os pixels de mesmos índices, preservando valores/máscaras.
Escala/offset GeoTIFF não identidade e unidade vertical declarada diferente de
metros geram erro. Unidade ausente e datum vertical não são verificáveis e ficam
registrados como limitações. Não exige resolução exatamente 10: compara quaisquer
duas grades iguais, registrando a resolução efetiva.

Cada janela tem no máximo `block_size²` pixels, mesmo para TIFF em strips. Cada
raster contribui sua máscara Rasterio, nodata declarado e finitude. A interseção
é usada nas métricas. Zero é válido, salvo se declarado nodata/mascarado; não
existe `zero_is_nodata` implícito no diagnóstico. Sem interseção válida, erro
explícito e nenhuma métrica é fabricada. A CLI retorna código 2 em falhas esperadas.

Validação real S01-I03a (2026-09-30): os arquivos
`D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif` e
`D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif`
têm EPSG:3857 e, conforme seus cabeçalhos, **29.803 colunas × 22.301 linhas**.
O máximo medido foi `2.4123547441089716e-05` pixel
(`0.0002703256230687323` unidade CRS): comparação aceita. Foram processados
664.636.703 pixels válidos comuns, em 2.596 blocos, sem reamostragem.
Os relatórios locais estão em `outputs/diagnostics/S01-I03a-fathom/`
(diretório ignorado pelo Git). Parâmetros: bloco 512, amostra 200.000, semente 42.
MAE = 1,0933612782006028 m e RMSE = 5,1402979070467225 m são diferenças
entre superfícies; não demonstram ganho de acurácia. Mediana/percentis são estimados.

Regressões S01-I03a: ruído de resolução aceito; deslocamento de meio pixel e
erro acumulado de resolução rejeitados; limite inferior/igual/superior coberto
com `nextafter`; cisalhamento exige inspeção dos quatro cantos; normalização
por eixo cobre pixels anisotrópicos. Rejeições de CRS/shape continuam cobertas.
Ruff, formatter e mypy passaram; diagnóstico: 36 testes aprovados;
suíte completa: 340 aprovados, 1 ignorado e 1 aviso de depreciação Starlette/httpx.

### 6.1 Estatísticas e interpretação

`delta = SR - baseline`. Média positiva significa SR mais alto nessa seleção;
negativa, mais baixo. MAE = média de `|delta|`, RMSE = raiz da média de `delta²`.
São **diferenças entre superfícies**, não erros contra terreno real.

Contagem, mínimo, máximo, média, variância populacional (momentos combinados por
bloco), MAE, RMSE e frações `|delta| > 0,10 / 0,50 / 1,00 m` usam todos os pixels
válidos comuns. Limiares são estritos; diferença igual ao limiar não conta.

Mediana e P01/P05/P50/P95/P99 usam amostragem uniforme sem reposição: atribui
prioridades aleatórias PCG64 e retém as menores `sample_size` globalmente. RAM
dos arrays é O(bloco² + amostra), sem armazenar a distribuição completa. Quando
todos os pixels cabem na amostra, os percentis são exatos (`numpy.percentile`,
interpolação linear). Caso contrário são explicitamente **estimados**, incluindo
a mediana. Método, tamanho, população e semente constam do JSON e Markdown.
Mudança no tamanho dos blocos muda a associação entre pixel e número aleatório;
para reprodução, conservar entradas, seed, block size e versão NumPy.

Cobertura principal = pixels válidos comuns / união de válidos. Também são
fornecidas porcentagens relativas à grade inteira e aos válidos de cada raster.
Em grade afim, isso corresponde à fração de área no plano da grade; em CRS
geográfico não é ponderação geodésica de área. GDAL pode decodificar strips
nativos maiores que a janela e usa cache próprio; não se promete limite rígido
de RSS. Leitura de hashes é sequencial e acrescenta I/O. Os arquivos devem
permanecer estáveis durante a execução.

O módulo existente `application/science/metrics.py` não foi duplicado no pipeline:
ele materializa grades/células/erros completos e calcula derivadas de relevo,
sem validar dois datasets Rasterio. O novo adaptador atende ao contrato de
streaming e baseline externo, sem mudar a API científica existente.

## 7. Observação opcional do residual

Foi adicionado `ResidualDiagnosticObserver` no módulo novo
`infrastructure/raster/sr_diagnostics.py`. É um decorador da porta
`SuperResolutionModel` para um **harness separado**, sem registro nos workers,
CLI de produção ou composição padrão. Recebe o mesmo `ModelInput`, chama o
delegate uma vez e retorna o **mesmo objeto ModelOutput**, sem mudar seus valores
ou metadados. Teste sintético verifica identidade e exclusão de inválidos.

Uso em harness Python que já possua um stack do contrato atual:

```python
import json
from pathlib import Path

from dtm_sr.application.ports import ModelInput
from dtm_sr.application.processing import TiledSuperResolutionRunner
from dtm_sr.infrastructure.raster.sr_diagnostics import ResidualDiagnosticObserver
from dtm_sr.ml.pytorch_model_runner import PyTorchModelRunner, PyTorchModelRunnerConfig

# `stack` deve vir de RasterioRealInputStackBuilder, com dados já alinhados.
runner = PyTorchModelRunner(
    config=PyTorchModelRunnerConfig(
        checkpoint_path=Path("models/deepdem_model.ckpt"),
        architecture="deepdem-smp-unet-resnet34",
        device="cpu",
    )
)
observer = ResidualDiagnosticObserver(runner, sample_size=200000, seed=42)
result = TiledSuperResolutionRunner(model=observer).predict(ModelInput.from_stack(stack))
Path("raw_residual.json").write_text(
    json.dumps(observer.report(), indent=2, allow_nan=False), encoding="utf-8"
)
```

O exemplo é uma composição opt-in, não um comando que busque dados ou modifique
o pipeline. Estatísticas disponíveis: mínimo/máximo, média, std populacional,
mediana/percentis, frações acima de 0,1/0,5/1 em módulo, observações válidas e
não finitas. Unidades são rotuladas como **unidade bruta da rede não verificada**;
não se atribuem metros somente porque o pipeline os presume.

Conta observações por predição válida (`canal 7 == 1` no contrato atual), não
pixels espaciais únicos: halos/chunks repetem posições. Percentis têm a mesma
política de amostragem da comparação. O observer não vê previsões de chunks
recuperados do cache, não mede um residual denormalizado (não existe inversa no
runner) e não representa o residual mesclado ou `COG - B`. Adiciona apenas custo
de diagnóstico no harness opt-in. Sem observações válidas, `report()` falha
explicitamente.

Uma coleta global por pixel único, incluindo chunks em cache e comparação
estágio a estágio, exige expor janelas/IDs e máscaras dos merges. Proposta
posterior: sidecars opcionais por estágio, cobertura disjunta de núcleos,
estatísticas separadas antes/depois de rejeição e `Z-B` pós-mosaico. Não houve
refactor do executor nesta etapa. O QA antigo `raw_model_output_statistics`
não substitui isso: já recebeu o merge e não filtra máscara.

## 8. Plano de ablação reproduzível

Não foi implementado experimento de ablação nem retreinamento. A indefinição
da proveniência torna prematuro escolher um único valor neutro de treinamento.
Zero físico de reflectância não é automaticamente neutro para a rede; zero
também codifica canal inválido na produção e pode ficar fora da distribuição
de treino escrita no notebook.

Após resolver o contrato, congelar checkpoint/hash, AOIs, cenas e hashes de
assets, stack anterior à normalização, máscaras, software, tile/halo, seed e
device. Usar dados locais para eliminar variação de busca STAC. Comparar:

1. Controle: duas execuções idênticas, quantificando a tolerância numérica do device.
2. Remoção da estrutura espacial conjunta de RGB+NIR: permutação conjunta dos
   quatro canais somente entre pixels espectrais válidos, com seed fixa, e
   recálculo de NDVI a partir das bandas modificadas. Manter MDT e máscaras.
3. Substituição por vetor espectral de referência estimado apenas nos dados de
   treino válidos (por exemplo, mediana por banda), transformado pela normalização
   **confirmada**; recalcular NDVI. Registrar vector/estatísticas no manifesto.
4. Grupos RGB versus NIR/NDVI: registrar o acoplamento físico; alteração de R ou
   NIR implica recalcular NDVI. Um ensaio NDVI isolado mede sensibilidade a entrada
   inconsistente, não é evidência limpa de contribuição física independente.

Para cada condição, guardar estatísticas do residual bruto, merge, rejeições,
fração de alterações > limiares, `Z_condição - Z_controle` e diferenças de borda.
Separar água, vegetação e domínios de relevo somente com rótulos independentes.
Repetir permutações com uma lista de seeds registrada; não comparar métricas de
amostras com máscaras diferentes. Alterações são cópias de arrays em harness;
nunca escrever no stack original, checkpoint ou configuração de produção.

Uma resposta às ablações indica dependência das entradas, não ganho de acurácia
nem causalidade física. Medir ganho requer MDT independente bem alinhado/datum
compatível ou validação hidrológica apropriada, com dados fora do treinamento.

## 9. Problemas confirmados, hipóteses e correções propostas

| Prioridade por dependência | Estado e causa | Correção isolada proposta para aprovação futura |
| --- | --- | --- |
| 1. Proveniência | K/N: epoch/checkpoint diverge do notebook; faltam hyperparameters/contrato/dados originais | Recuperar código efetivamente treinado, versões e rasters input/target, registrar hashes e manifest; comprovar unidade, dtype e datum |
| 2. Contrato espectral e máscara | C/N: fator 1e-4 versus DN bruto e validade 1 versus invalidez 1 | Depois de confirmar treino, criar adaptador versionado de pré-processamento compatível com os pesos; validar com fixtures conhecidas e comparação de tensores |
| 3. Semântica de base/target | C/N: bilinear integral versus tendência Gaussian; target HR-highpass não é HR-base | Definir composição coerente com o treino confirmado em alteração independente. Não acrescentar fator de residual sem evidência |
| 4. Validade espectral | C: caminho mesmo CRS não consulta máscara interna; máscara do modelo só representa MDT | Testar assets com máscaras internas e radiometria explícita; definir alinhamento/máscara por canal em alteração isolada |
| 5. Água e baixas cotas | C: near-zero/reparo e reaplicação conflitam com futura distinção de água e cobertura | Especificar política/máscaras separadas e testar planícies/rios antes de autorizar qualquer reconstrução |
| 6. Observabilidade e geometria | C: QA antigo sem máscara, estatística mesclada; H: padding/efeitos de versão SMP, projetados não métricos | Propor sidecars por estágio e testes reais de borda/grade com invariância; manter diagnóstico novo independente |

Hipóteses ainda não verificadas: amplitude real da rede nas AOIs do usuário,
underfitting ou pouco uso de Sentinel-2; target quantizado por dtype herdado;
NDVI com efeitos unsigned; metadados radiométricos incompatíveis nas cenas reais;
compatibilidade exata entre treino efetivo e notebook; vertical datum comum;
efeito quantitativo de reparo/cache/mosaico no COG entregue. Não se atribui causa
a residual pequeno sem medir as etapas e resolver o contrato.

O notebook exporta o dataset identificado como `CGIAR/SRTM90_V4` com `scale=30`
(célula 5), não FABDEM. Seu treino usa somente McKinley. O pré-processamento
ajusta SRTM/HR ao **shape** Sentinel, sem validar igualdade de CRS/afim nem fazer
warp explícito entre grades; portanto, coincidência espacial e transferência
desse treino ao MDT do usuário também não estão comprovadas. O alvo não é uma
referência independente usada para medir o resultado atual.

## 10. Implementação e verificação

Arquivos novos: `scripts/diagnose_sr.py`,
`src/dtm_sr/infrastructure/raster/sr_diagnostics.py`,
`tests/unit/test_sr_diagnostics.py` e este documento. `docs/INDEX.md` recebe o link.
Nenhum arquivo existente de produção, checkpoint, notebook, schema ou frontend
foi modificado. Nenhuma funcionalidade hidrológica foi adicionada.

Os testes sintéticos cobrem igualdade, deslocamento altimétrico conhecido,
diferenças assinadas/limiares estritos, nodata e máscaras distintas, zero válido,
NaN/Inf, CRS ausente/incompatível, afins/resoluções/shape incompatíveis, mesmo
shape com deslocamento, ausência de interseção, encoding, preservação de entradas,
recusa de sobrescrita, amostragem limitada/reprodutível, leituras obrigatoriamente
em janelas, CLI e observer sem mutação. Não usam internet, STAC, GPU ou checkpoint.

Comandos PowerShell na raiz, usando o ambiente existente:

```powershell
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
python -m pytest -q
```

Resultados: `ruff check` e `ruff format --check` aprovados; Mypy sem problemas
em 144 arquivos; Pytest **318 passed, 1 skipped**, com um aviso de depreciação
Starlette/httpx. O skip é o smoke manual de checkpoint, desativado por padrão
(`RUN_MANUAL_MODEL_SMOKE` não definido). Os 23 casos novos são sintéticos.
Links Markdown: aprovados (49 arquivos). A verificação adicional de estilo
Markdown global encontra erros em dois `frontend/test-results/.../error-context.md`
preexistentes/ignorados pelo Git; eles não foram alterados. O documento novo e
o índice passam na verificação de estilo individual.

Nesta máquina
o sandbox não consegue iniciar o interpretador base da `.venv`; as verificações
usaram execução autorizada fora do sandbox, sem instalar dependências.

## 11. Próxima etapa

Submeter esta auditoria e a ferramenta à revisão. Antes do desenvolvimento
hidrológico, resolver na ordem da seção 9 a proveniência, o contrato das entradas
e a composição do residual; aprovar correções separadamente com preservação de
fixtures V1.0. Depois executar diagnósticos em SR e baseline QGIS reais já
alinhados, estabelecer referências independentes e especificar a separação de
máscaras de água/cobertura. Só então projetar condicionamento exclusivamente do
MDT-SR, sem fazê-lo depender da interpolação externa.
