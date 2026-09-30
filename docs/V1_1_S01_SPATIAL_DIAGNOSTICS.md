# V1.1 / S01-I03b — Diagnóstico espacial SR × baseline externo

Data: 2026-09-30. Branch: `feature/hydrology-sr-v1.1`.
Continua a [auditoria](V1_1_S01_DEEPDEM_AUDIT.md) e a investigação de
[proveniência](V1_1_S01_CHECKPOINT_PROVENANCE.md). Não altera inferência,
checkpoint, sete canais, máscaras de produção ou hidrologia.

## 1. Escopo e compatibilidade

`delta = SR - baseline externo`, em metros. O baseline QGIS continua sendo
somente uma entrada desta ferramenta independente. As métricas anteriores,
hashes, grades, distribuição amostrada e campos `diagnosis.json`/`diagnosis.md`
foram preservados; novas seções são aditivas no schema v1.

A validação S01-I03a continua aceitando apenas deslocamento máximo dos quatro
cantos <= `1e-4` pixel. CRS, dimensões, bandas, interpretação Area/Point e
encoding continuam validados. **Nenhuma reamostragem**: valores são comparados
nos mesmos índices. Coordenadas de pontos são centros de pixel da grade SR,
e as diferenças numéricas aceitas da grade baseline permanecem no relatório.

Os arquivos de entrada são abertos somente para leitura. Saídas existentes
não são sobrescritas. Produtos são escritos em diretório temporário dentro
da pasta de saída e publicados após completar comparação/vizinhanças.
A publicação usa hard links no mesmo volume: requer filesystem com esse
suporte (testado em NTFS); evita copiar rasters de vários GB. Uma falha de
publicação ou de escrita posterior dos relatórios pode deixar produtos já
publicados; nesse caso, inspecionar a falha e escolher outra pasta de saída.

## 2. Estatísticas exatas e estimadas

`extended_thresholds` registra contagem e percentual para
`|delta| > 0.1, 0.5, 1, 2, 5, 10, 20, 50, 100, 500, 1000` m.
`signed_thresholds` separa `delta < -t`, para
`t = 1, 2, 5, 10, 20, 50, 100, 500, 1000`, e `delta > t`, para
`t = 1, 2, 5, 10, 20, 50, 100`. Todos são estritos e usam todos os pixels
válidos em comum; percentual = contagem / população válida × 100.
O campo antigo `metrics.absolute_difference_gt_percent` continua com suas
três chaves e o mesmo significado. O observer opcional de residual não mudou.

`histogram` acumula contagens exatas, com fronteiras
`-100,-50,-20,-10,-5,-2,-1,-0.5,-0.1,0.1,0.5,1,2,5,10,20,50,100`.
Intervalos são **[inferior, superior)**; o primeiro é `delta < -100`,
o último é `delta >= 100`. `null` representa extremo ilimitado. Não confundir
o último bin com o contador estrito `delta > 100`: o valor 100 entra no bin,
mas não no contador. Os bins particionam todos os valores válidos sem lacunas.

Contagens, extremos, rankings, estatísticas por bloco e vizinhanças não usam
amostragem. Momentos e diferenças são calculados em float64, sujeitos à
aritmética de ponto flutuante. Mediana/percentis **globais** continuam estimados
quando a população excede a amostra configurada, com método, seed e tamanho
registrados. Medianas das pequenas vizinhanças são exatas.

## 3. Extremos, rankings e coordenadas

`global_extremes` contém mínimo, máximo e maior módulo, com `row`, `column`
zero-based, `x`, `y`, SR, baseline, delta e módulo. Empates escolhem menor linha,
depois menor coluna, independentemente do tamanho de bloco.

`--extreme-count` (padrão 100, mínimo 1) define três heaps com até N entradas.
Cada bloco seleciona candidatos por partição NumPy; empates no corte são
resolvidos em ordem linha/coluna antes da atualização dos heaps. Não se
itera em Python sobre todos os pixels nem se guardam todos os outliers.

- `most_negative`: até N deltas estritamente negativos, ordem crescente.
- `most_positive`: até N deltas estritamente positivos, ordem decrescente.
- `largest_absolute`: até N módulos, ordem decrescente; zero pode participar.

Uma categoria pode ter menos de N pixels. Globais sempre consideram toda a
população, mesmo se ela tiver apenas um sinal. `top_extremes.rankings` referencia
IDs `linha:coluna`; `unique_points` guarda uma única cópia de cada pixel.

`extreme_points.geojson` contém uma feature por pixel selecionado; `category`
e `rank` representam sua primeira categoria (prioridade negativa, positiva,
absoluta). `memberships` contém **todas** as categorias e ranks daquele pixel.
Não filtrar exclusivamente `category` para recuperar um ranking sobreposto;
consultar `memberships` ou as listas ordenadas no JSON.

Os dois GeoJSONs usam coordenadas no CRS nativo e membro `crs` explícito,
no formato legado reconhecido pelo QGIS/GDAL. Não são GeoJSON RFC 7946,
que pressupõe coordenadas geográficas WGS84. Não há reprojeção dos rasters
nem conversão das coordenadas vetoriais. X/Y nativos também estão nas propriedades.

## 4. Produtos raster e resumo por blocos

`--write-delta-raster` cria `sr_minus_baseline.tif`: float32, nodata NaN,
grade/CRS/afim SR, tiles 512, DEFLATE com predictor 3 e BigTIFF quando necessário.
Somente os pixels válidos em comum recebem delta. A conversão para float32
arredonda a representação no raster; não altera as métricas float64.
Valores finitos fora da capacidade de float32 provocam erro explícito.

`--write-outlier-mask` cria `delta_outlier_classes.tif`: uint8, nodata 255,
mesma grade, tiles 512, DEFLATE/predictor 2. Classes calculadas em float64:

| Classe | Intervalo em metros |
| --- | --- |
| 0 | -1 <= delta <= 1 |
| 1 | -2 <= delta < -1 |
| 2 | -5 <= delta < -2 |
| 3 | -10 <= delta < -5 |
| 4 | -20 <= delta < -10 |
| 5 | -50 <= delta < -20 |
| 6 | delta < -50 |
| 7 | 1 < delta <= 2 |
| 8 | 2 < delta <= 5 |
| 9 | 5 < delta <= 10 |
| 10 | 10 < delta <= 20 |
| 11 | 20 < delta <= 50 |
| 12 | delta > 50 |
| 255 | inválido em pelo menos uma entrada |

A legenda está no JSON, Markdown e tag `class_legend` do TIFF. Zero continua
válido quando as entradas o declaram válido. Os rasters opcionais não são COGs
de produção e não têm overviews; não é gerado raster redundante `abs(delta)`.

`delta_blocks.geojson` é escrito incrementalmente: um polígono com os quatro
cantos de cada janela, inclusive grades com rotação/cisalhamento. Propriedades:
origem linha/coluna, largura/altura, `valid_count`, `mean_delta`, `mean_abs_delta`,
`rmse_difference`, `max_abs_delta`, `pct_abs_gt_1/2/5/10/20/50`.
Blocos vazios têm contagem zero e estatísticas `null`, nunca zero artificial.
Essas propriedades representam agregados por janela, não valores de cada pixel.

## 5. Vizinhanças e classificação local

`--extreme-neighborhood-radius` (padrão 5, mínimo 0) define até 11×11 pixels
no padrão. Somente até três centros globais únicos são analisados, sem repetir
um centro comum ao mínimo e maior módulo. Janelas são truncadas nas bordas;
leitura continua subdividida em `block_size` quando necessário.

`extreme_neighborhoods` registra centro, limites da janela, contagens válidas
e inválidas por superfície/interseção, distância até a borda da grade e
estatísticas SR/baseline/delta (min/max/média/mediana/std populacional).
Estatísticas usam a mesma interseção válida. Matrizes locais conservam valores
por superfície e usam `null` para inválidos; delta usa a interseção.
`center_sr_near_zero` significa somente `|SR| <= 0.1 m`, nunca água.

`--extreme-threshold` (padrão 50 m, positivo e finito) é o limiar diagnóstico
local. Para centro com `|delta| > limiar`, exclui-se o centro e contam-se
vizinhos válidos em comum cujo módulo excede o mesmo limiar, de qualquer sinal:

- `isolated`: nenhum vizinho excede.
- `locally_clustered`: pelo menos um, mas menos de 50% dos vizinhos válidos.
- `strongly_clustered`: pelo menos 50% dos vizinhos válidos excedem.
- `below_threshold`: centro não excede; igualdade não excede.
- `insufficient_neighbors`: centro excede, mas não há outro pixel válido.

Isso **não mede conectividade**, dimensão global da região ou geomorfologia.
Inválidos reduzem o denominador; consultar sempre as contagens e a truncagem
da janela. Uma região localmente agrupada pode continuar além da janela.
Não foram implementados componentes conexos, máscara de água ou reconstrução.

## 6. Memória e interpretação no QGIS

Arrays usam O(bloco² + amostra + N + raio²); são três heaps limitados por N,
contadores fixos e até três pequenas vizinhanças. Nenhuma lista de todos os
outliers/blocos é mantida em RAM. GeoJSON de blocos cresce em disco conforme
o número de janelas. GDAL mantém cache e pode decodificar strips maiores que
a janela; não se promete limite absoluto de RSS. Hashes adicionam leitura
sequencial. Raios, N e blocos maiores aumentam memória conforme os parâmetros.

No QGIS, abrir primeiro `delta_blocks.geojson`, colorindo por `mean_abs_delta`
ou `pct_abs_gt_10`; depois pontos e classes. Para delta, usar escala divergente
centrada em zero, inicialmente ±10 m, com inspeção separada dos extremos.
Não interpretar a cor uniforme de um bloco como uniformidade pixel a pixel.
Associar diferenças a água, vale ou encosta exige inspeção cruzada com camadas
independentes; esta ferramenta não fornece esses rótulos nem valida acurácia.

## 7. Reprodução e verificação

Na raiz do repositório, PowerShell; selecionar uma pasta de saída nova:

```powershell
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr.py `
  --sr-path 'D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif' `
  --baseline-path 'D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif' `
  --output-dir .\diagnosticos\S01-I03b `
  --block-size 512 `
  --sample-size 200000 `
  --seed 42 `
  --extreme-count 100 `
  --extreme-neighborhood-radius 5 `
  --extreme-threshold 50 `
  --write-delta-raster `
  --write-outlier-mask
```

Sem flags raster, a CLI produz os dois relatórios e os dois GeoJSONs. A API
`compare_surfaces` continua podendo operar sem `output_dir`: nesse caso retorna
estatísticas/rankings/vizinhanças, mas não persiste produtos nem lista de blocos.
`write_reports` mantém retorno dos dois caminhos de relatórios. Não depende
de GeoPandas, internet, STAC, GPU ou checkpoint.

Verificações locais: Ruff aprovado; formatter aprovado;
mypy sem problemas em 146 arquivos; 59 testes de diagnóstico aprovados;
suíte completa 363 aprovados, 1 ignorado (smoke manual de checkpoint),
1 aviso de depreciação Starlette/httpx. Testes sintéticos cobrem rankings com
empates versus ordenação independente, centros em afim com cisalhamento,
limiares/histograma, limites das classes, nodata/NaN/Inf/máscaras, produtos,
blocos vazios, vizinhanças/bordas/isolamento/agrupamento, entradas preservadas,
leituras/escritas limitadas por janela, heaps limitados, CLI, overflow float32,
invariância das métricas com produtos ligados e falhas sem produtos parciais.

## 8. Execução real e investigação dos extremos

Executada nesta máquina local após os testes, com os parâmetros da seção 7
e saída `outputs/diagnostics/S01-I03b-fathom/`, ignorada pelo Git.
**Todas as métricas antigas e identidades SHA256 dos inputs coincidiram
exatamente com o relatório S01-I03a.** População: 664.636.703 pixels;
2.596 blocos; 200 pontos únicos para três rankings de 100. Deslocamento máximo
das grades: `2.4123547441089716e-05` pixel; `resampling = none`.

### 8.1 Menor delta e maior módulo

| Campo | Resultado |
| --- | ---: |
| Linha / coluna (zero-based) | 22300 / 15891 |
| X / Y do centro, EPSG:3857 | -5499231.219641113 / -3248960.5102590625 |
| SR | 304.50299072265625 m |
| Baseline | 1557.43994140625 m |
| Delta | -1252.9369506835938 m |
| Posição | última linha da grade; borda sul |
| Vizinhança efetiva | 6 linhas × 11 colunas, truncada pela borda |
| Válidos / inválidos em comum | 66 / 0 |
| Pixels com módulo >50 m, incluindo centro | 22 |
| Vizinhos >50 m, excluindo centro | 21 / 65 |
| Classificação local | locally_clustered |
| SR local min / max | 303.4146728515625 / 1570.29248046875 m |
| Baseline local min / max | 1552.9599609375 / 1565.3499755859375 m |

Não corresponde a SR próximo de zero nem baseline próximo de 1253 m.
As quatro primeiras linhas da janela têm diferenças aproximadamente de
-0,51 a +5,22 m; a penúltima linha, aproximadamente -279 m; a última,
aproximadamente -1250 m. As matrizes completas estão em `diagnosis.json`.
O extremo não é isolado; há uma descontinuidade concentrada na borda.

Verificação adicional **sobre a classe 6 já gerada**, lendo as cinco últimas
linhas em janelas de até 512 colunas: sequências horizontais são contadas
carregando a sequência aberta entre janelas. Evidência local adicional salva
em `edge-investigation.json` (inspeção desta execução, não produto padrão da CLI).

| Linha | Pixels delta < -50 | Sequências horizontais | Maior sequência | Colunas inclusivas da maior |
| --- | ---: | ---: | ---: | --- |
| 22296 | 0 | 0 | 0 | — |
| 22297 | 0 | 0 | 0 | — |
| 22298 | 0 | 0 | 0 | — |
| 22299 | 22346 | 9 | 18233 | 0–18232 |
| 22300 | 23231 | 5 | 22052 | 0–22051 |

A soma 22.346 + 23.231 = **45.577** coincide com a contagem global exata
`delta < -50`: todos esses pixels estão nas duas últimas linhas. Os 100
deltas mais negativos estão na última linha, entre colunas 11914 e 15905.
Isso demonstra faixas extensas, não apenas um pequeno grupo de pixels.
Não foi necessário executar componentes conexos globais.

O SR declara nodata ausente e máscara `all_valid`. O baseline declara nodata
`-3.4028234663852886e38`, mas não há pixels excluídos na população comparada.
Não há inválidos declarados na vizinhança. Isso não prova que valores preenchidos
em etapas anteriores sejam medições válidas: essa proveniência ainda é necessária.

**Hipótese:** artefato de borda em alguma etapa anterior de geração, mosaico,
reprojeção/exportação ou recorte de um dos produtos. A concentração nas últimas
duas linhas sustenta investigar essa hipótese, mas os dois arquivos finais não
identificam qual operação a causou. Não atribuir automaticamente ao residual
DeepDEM, nem chamar a faixa de água. Nenhuma correção funcional foi proposta
como concluída ou aplicada.

### 8.2 Maior delta positivo

Linha 19961, coluna 24909; centro EPSG:3857
`(-5398176.576868345, -3222749.9525528476)`. SR = 74,98544311523438 m;
baseline = 21,84000015258789 m; delta = **53,145442962646484 m**.
Vizinhança 11×11 inteiramente válida; três pixels ultrapassam +50 m,
incluindo o centro. Classificação `locally_clustered` (2/120 vizinhos acima).
Existem zeros válidos nos dois rasters nessa janela; isso não identifica água.
Não é uma borda externa da grade: distância mínima até ela é 2339 pixels.

### 8.3 Distribuição espacial e limites da interpretação

| Limiar absoluto estrito (m) | Contagem | Percentual |
| --- | ---: | ---: |
| 2 | 115444917 | 17.36962711792942 |
| 5 | 22033698 | 3.3151491484814977 |
| 10 | 1550589 | 0.23329873192392747 |
| 20 | 63246 | 0.009515875321739491 |
| 50 | 45580 | 0.006857881876559562 |
| 100 | 41624 | 0.00626266948727326 |
| 500 | 17983 | 0.002705688674553984 |
| 1000 | 3722 | 0.000560005185268861 |

Dos 45.580 pixels >50 m em módulo, 45.577 são negativos e apenas três positivos.
Há diferenças >1 m em 2.129 blocos, >5 m em 2.009 e >10 m em 1.345.
Os maiores MAEs por bloco ocorrem na faixa sul: janela com origem
`row=22016,column=15872` tem MAE 7,5089641 m e RMSE 67,2058792 m.
O maior percentual >10 m ocorre em bloco interior com origem
`row=19968,column=16384`: 6,3922882%; blocos adjacentes ao sul/sudeste têm
5,0895691% e 4,6482086%. São hotspots agregados espacialmente próximos.

Os produtos mostram estrutura espacial e permitem investigar diferenças de
1–10 m, mas não demonstram sua coerência geomorfológica. Não foram consultadas
camadas independentes de água, declividade, vales ou uso do solo. Permanece
em aberto se os hotspots interiores acompanham encostas ou outras feições.
MAE/RMSE continuam diferenças entre superfícies, sem validação de acurácia.

Produtos verificados: delta float32 ~1,238 GB; classes uint8 ~55,61 MB;
blocos ~1,79 MB; pontos ~97 kB; JSON e Markdown. CRS, shape, afim,
nodata e compressão dos rasters foram conferidos após a escrita.
Nenhum raster absoluto redundante foi criado. A etapa termina com os produtos
para análise do usuário; não inicia mudanças de inferência ou hidrologia.
