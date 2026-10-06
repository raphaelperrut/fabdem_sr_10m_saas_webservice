# V1.1 / S01-I03c — Contexto geomorfológico e estrutura espacial do delta

Início: 2026-09-30. Atualização: 2026-10-01. Branch `feature/hydrology-sr-v1.1`.
Pré-condição verificada: worktree limpo, S01-I03b consolidada em commits
`c3f8062`/`31fa8a9`; nenhum GeoTIFF real no índice. `main` e `v1.0.0`
permanecem em `dd292f0060d234f19fc1a9ac9302231aac763d01`.

Foram lidas a [auditoria](V1_1_S01_DEEPDEM_AUDIT.md), a
[proveniência](V1_1_S01_CHECKPOINT_PROVENANCE.md) e o
[diagnóstico espacial](V1_1_S01_SPATIAL_DIAGNOSTICS.md).
Esta etapa não muda produção, checkpoint ou inferência; não identifica água,
não deriva rede hidrográfica, não condiciona o MDT e não mede acurácia.

## 1. Execução independente e produtos

`scripts/diagnose_sr.py` preserva o modo S01-I03b. A opção
`--geomorphic-diagnostics` ou a presença de `--source-dem-path` ativa S01-I03c.
Metadata de processamento, drenagem e opções categóricas também selecionam
esse modo. Nenhum path de MDT original é adivinhado. Sem fonte, as associações
geomorfológicas recebem `not_executed`; borda, zero, direção e perfis continuam.

Produtos separados: `geomorphic_diagnosis.json`, `geomorphic_diagnosis.md`
e `geomorphic_blocks.geojson`. Os arquivos anteriores `diagnosis.*`, delta,
outliers e pontos não são sobrescritos nem regenerados. O modo novo rejeita
`--write-delta-raster`/`--write-outlier-mask` explicitamente. Não lê o delta
float32 para estatísticas: sempre lê os dois rasters originais em float64.

Saídas categóricas, apenas com flags:

- `--write-terrain-classes`: `terrain_slope_classes.tif`,
  `terrain_position_classes.tif`, `terrain_curvature_classes.tif`.
- `--write-seam-classes`: `processing_seam_distance_classes.tif`, somente
  com geometria de execução válida; usa a menor distância entre layers.

Todos são uint8, nodata 255, tiles 512, DEFLATE/predictor 2 e grade SR intacta.
Legenda nas tags. Pixels inválidos de SR/baseline ou atributo sem suporte
recebem 255. As classes são derivadas independentemente da borda analítica:
rasters podem incluir a borda, enquanto as tabelas de associação a excluem.
Não são COGs de produção e não têm overviews automáticos.

Saídas são preparadas numa pasta temporária e publicadas por hard links no
mesmo volume (NTFS nesta máquina); paths existentes são recusados. Uma falha
de publicação pode deixar parte dos arquivos publicados; escolher nova pasta.
Dados reais ficam em `outputs/diagnostics/`, ignorado pelo Git.

## 2. Domínios, máscaras, precisão e amostragem

`delta = SR - baseline externo`, preservando validade Rasterio, nodata declarado
e finitude de ambos. Zero nunca é implicitamente nodata. CRS/shape/bandas e
encoding obedecem à validação existente; deslocamento dos quatro cantos
<= `1e-4` pixel é aceito. **SR e baseline nunca são reamostrados**.

Contagens, momentos, RMSE, limiares e diferenças adjacentes usam todos os
pixels/pares elegíveis em float64. Percentis usam o sampler existente de
prioridades PCG64 sem reposição; `distribution` informa capacidade, população,
semente e se a estimativa foi necessária. Valores vazios são `null`, não zero.

Cada borda e distribuição direcional usa `sample_size`. Cada classe usa
`max(1, sample_size//64)`, explicitado nos parâmetros; no padrão, 3125 valores
por classe. Isso limita a multiplicação de memória por número de classes.
Percentis entre classes podem ter incerteza amostral; não são testes de
significância. Reproduzir exige os mesmos inputs, blocos, seed e versões.

**Associações por terreno, drenagem e seams usam interior border=2** para não
confundir os extremos já conhecidos das duas últimas linhas com o efeito
estudado. Cada atributo tem sua própria máscara de suporte. Percentuais de
classes usam o número elegível daquela análise; tabelas com coberturas diferentes
não devem ser comparadas como se descrevessem a mesma população.

## 3. Borda e zero do delta

`border_sensitivity` usa exclusão simétrica de 0, 1, 2, 5, 10 e 32 pixels:
`border <= row < height-border`, idem coluna. Reporta count, média, MAE,
std populacional, RMSE, min/max, P05/P50/P95 e frações estritas >1/2/5/10/20/50.
`count_delta_lt_minus_50` distingue cauda negativa de extremos positivos.
`last_rows_only_sensitivity` exclui somente a última linha ou as duas últimas,
sem excluir colunas: separa esse efeito da retirada simétrica.

`delta_zero_analysis` registra contagem/percentual exatos para `delta==0` e
módulo <=0,001/0,01/0,05/0,10 m, tanto global quanto interior border=2.
Em `geomorphic_blocks.geojson`, `pct_abs_delta_le_001` significa <=**0,01 m**
e `pct_abs_delta_le_01` <=**0,1 m**; a associação nome→limiar está no JSON.
`pct_delta_exact_zero` é separado. A simbologia no QGIS não define essas classes.

## 4. MDT original: unidade e distâncias físicas

`--source-dem-path` deve identificar o arquivo realmente usado na execução.
`--source-dem-vertical-scale` (padrão 1) multiplica os valores lidos antes
das derivadas. Não é inferido por range. Tags de escala/offset GeoTIFF ficam
registradas no profile, mas não são aplicadas implicitamente: vale somente
o fator explícito sobre os valores brutos, como na leitura de entrada auditada. O resultado
escalado deve estar em metros; essa unidade é uma declaração do usuário.
Hashes e profile da fonte são registrados. SR/baseline não são substitutos.

Derivadas são calculadas **na grade nativa da fonte**, não no SR. Para cada
patch, transforma-se seu centro e deslocamentos de um pixel para WGS84;
distâncias/azimutes elipsoidais fornecem vetores coluna/linha em um plano
tangente local leste/norte, em metros. Isso trata graus e a escala variável
do Web Mercator sem presumir que unidades de mapa sejam distância física.

A matriz J contém esses dois vetores. Gradiente físico = `J^-T [dz/dcol,dz/drow]`.
Derivadas centrais usam stencil 3×3 válido; o Hessiano é transformado pela
mesma matriz local. O método aceita rotação/cisalhamento e aproxima a métrica
como constante por patch. Variação relativa da matriz >1% entre centro e
cantos causa erro explícito pedindo bloco/AOI menor. Não são derivadas
geodésicas exatas de alta ordem; a aproximação é registrada.

`terrain_analysis_crs_or_distance_method`, `horizontal_unit`, `vertical_unit`,
faixa de espaçamentos físicos e máxima variação ficam em `terrain_method`.

Cada centro SR é transformado para a grade fonte e seleciona a célula nativa
mais próxima. **Somente atributos derivados** são transferidos. Todos usam
nearest; classificar após essa seleção equivale a selecionar a classe nativa.
Nenhuma elevação SR/baseline é reprojetada ou interpolada. A análise de zero
da fonte também deriva sua classe da elevação original escalada.

## 5. Definições e classes de terreno

As escalas pedidas são raios locais de 90 m e intermediários de 300 m,
ajustáveis por `--terrain-local-radius-m`/`--terrain-intermediate-radius-m`.
Para respeitar a fonte, os raios efetivos são pelo menos 3 e 10 vezes o maior
espaçamento físico do pixel original, respectivamente, medido no centro da fonte.
Em cada patch, cada raio é convertido por eixo com `ceil(raio/spacing)`;
a janela retangular tem lado ímpar. Portanto, não é um disco nem uma escala
subpixel. Os raios efetivos e a regra de conversão ficam no relatório.

Médias/desvios locais usam somas integrais com referência subtraída para
reduzir cancelamento numérico. Exigem centro válido e pelo menos 80% de
suporte válido da janela nominal; bordas da fonte não são preenchidas.

| Atributo | Definição | Classes (códigos a partir de zero) |
| --- | --- | --- |
| Slope | `atan(norm(gradiente físico))`, graus | [0,2), [2,5), [5,15), [15,30), >=30 |
| Posição, duas escalas | `(z - média local)/std local`; std<=1e-9 m é plano normalizado zero | relative_low <-0,5; neutral [-0,5,+0,5]; relative_high >+0,5 |
| Curvatura | Laplaciano local do z, unidade 1/m; positivo côncavo | convex abaixo do limiar inferior; approximately_planar entre limites inclusivos; concave acima do superior |
| Rugosidade | std populacional na janela local, metros | low <=Q33; intermediate (Q33,Q67]; high >Q67 |
| Zero da fonte | Elevação original × escala | exactly_zero; near_zero_nonzero; other |

Curvatura usa Q33/Q67 amostrais do atributo no AOI interior: limite inferior
= min(Q33,0); superior = max(Q67,0). Isso preserva o sinal físico dos extremos.
`approximately_planar` é uma faixa **relativa ao AOI**, não prova de plano
geométrico. Quantis coincidentes podem produzir classes vazias.
Rugosidade também é relativa ao AOI. Os quantis são ajustados numa primeira
passagem em amostra de atributos, com pesos implícitos dos pixels SR elegíveis
(uma célula fonte pode ser representada por vários pixels SR). Método,
população, tamanho, seed e limiares ficam em `terrain_classification_thresholds`.

A tabela combinada usa posição intermediária:
relative_low+slope<5°, relative_low+slope>=5°, neutral e relative_high.
`valley_like_context` exige simultaneamente posição intermediária baixa,
curvatura classificada côncava e slope<15°. É uma regra exploratória,
não rede hidrográfica e não comprovação de canal.

`--source-near-zero-tolerance` padrão **0,1 m**, inclusivo, aplicado após escala.
Zero exato é separado de near-zero não zero. Nodata declarado=0 continua
inválido; nenhuma semântica de `zero_is_nodata` de produção foi alterada.

## 6. Metadata, seams e overlap

Metadata é opcional e recebe hash. Um metadata.v1 do pipeline com somente
tile size/overlap/feather e sem origem/geometria verificáveis não determina
as bordas no GeoTIFF final, especialmente depois de mosaico/reprojeção.
Nessa situação: `not_executed`, com motivo. Não há defaults históricos.

O adaptador desta etapa aceita um manifesto explícito no arquivo fornecido:

```json
{
  "diagnostic_processing_grid": {
    "crs": "EPSG:3857",
    "width": 100,
    "height": 100,
    "transform": [10, 0, 500000, 0, -10, 7400000],
    "geometry_kind": "full_axis_boundaries",
    "layers": {
      "tiles": {
        "x_edges_pixels": [20, 40, 60, 80],
        "y_edges_pixels": [20, 40, 60, 80],
        "tile_size_pixels": 20,
        "tile_overlap_pixels": 4,
        "feather_strategy": "linear"
      }
    }
  }
}
```

**Exemplo sintético, não valores da execução real.** O campo `chunks` segue
o mesmo esquema. As bordas são coordenadas de borda de pixel, internas à grade,
e cada linha declarada atravessa todo o eixo correspondente. O manifesto só
serve se essa geometria for efetivamente verdadeira. Não estende segmentos
locais nem aceita geometrias curvas como se fossem linhas completas.
CRS, afim, largura/altura devem identificar exatamente a grade SR correspondente.

Distância centro→borda em pixels: [0,1), [1,2), [2,4), [4,8), [8,16), >=16.
A convenção >=16 evita lacuna no limite. Cada layer tem tabela e contraste
near_seam (<2) versus interior (>=16), excluindo border=2 do mosaico.
Tamanhos/overlaps/feather declarados são preservados, mas não estimados.
As faixas de distância investigam a vizinhança de blending; não reproduzem
pesos internos ou identificam a contribuição causal do feather.
Sem geometria real, esse teste permanece pendente; não se chamam as texturas de seams.

## 7. Direção e periodicidade

Cada pixel âncora de uma janela é pareado com seu vizinho direito e inferior.
Halo de uma coluna/linha evita perder pares entre blocos. Cada par é contado
uma única vez; ambos os pixels precisam ser válidos. Há resultados globais
e com os dois membros do par dentro de border=2.

Média |dx|/|dy| é exata; P95/P99 são amostrados conforme capacidade.
Unidade: **m de delta por par adjacente**, não derivada por metro horizontal.
Diferenças de anisotropia podem vir do terreno, da grade ou de ambos.
Blocos reportam as médias direcionais e os demais campos solicitados de
intensidade/zero. GeoJSON usa CRS nativo com membro `crs` legado para QGIS.

Periodicidade: cinco linhas e cinco colunas em posições 10/30/50/70/90% do eixo
cruzado; perfil central contíguo de até 8192 amostras, leitura subdividida.
Perfis com inválidos são descartados, sem preencher buracos. Remove tendência
linear, aplica Hann e rFFT 1-D. Reporta os três maiores bins na banda de períodos
4..comprimento/4 pixels e sua fração de potência na banda; perfis muito pequenos
não são analisados. Não há FFT 2-D do raster.

Com pelo menos três bordas regularmente espaçadas declaradas, compara período
espectral com o espaçamento da grade (tolerância exploratória de 5%). Sem essa
geometria, não associa picos a tiles/chunks. Não é teste de significância:
harmônicos, tendências residuais, autocorrelação do relevo e escolha dos perfis
podem produzir picos. Não atribuir causalidade por coincidência de período.

## 8. Drenagem opcional

`--reference-drainage-path` aceita FeatureCollection GeoJSON externa com
LineString/MultiLineString válidas (até 32 MB). CRS pode estar no membro legado;
ausência significa WGS84 conforme convenção GeoJSON. Formatos como Shapefile/GPKG
devem ser convertidos externamente, preservando CRS. Nada é derivado da SR/baseline.
A independência é uma declaração do usuário, não verificável apenas pela geometria.

Distância à polilinha em projeção azimutal equidistante WGS84 centrada no AOI.
Admite AOI até 500 km do centro; registra distância máxima e excesso aproximado
de escala transversal esférica `c/sin(c)-1`. É uma aproximação regional, não
distância elipsoidal exata ponto→linha. Segmentos longos/esparsos podem exigir
densificação externa. Bandas: [0,20), [20,50), [50,100), [100,250), >=250 m.
Sem vetor, registra `not_executed` e continua.

## 9. Memória, custo e segurança dos arquivos

RAM aproximada: O(B² + P + S + V), onde B é bloco, P é patch fonte com halo,
S é orçamento de amostragem e V é a geometria vetorial limitada. Há seis
distribuições de borda, duas de últimas linhas e quatro direcionais, cada uma
com capacidade S; classes usam S/64. Arrays temporários de seleção também são
limitados pelo bloco. Patch fonte maior que dois milhões de pixels é recusado.
Não são materializados SR, baseline ou delta completos; não há raster auxiliar
float32 persistente nem lista de todos os pixels/classes.

Com fonte: duas passagens pelo domínio (quantis de atributos, depois tabelas).
Sem fonte: uma passagem, mais perfis pequenos. A leitura direcional usa B+1
de halo. GDAL pode decodificar strips maiores e usa cache adicional; hashes
adicionam leitura sequencial. Não há promessa de RSS fixo. Vetor externo é
limitado em tamanho; operações geométricas podem ampliar sua representação.

## 10. Reprodução

Ambiente existente `.venv`, raiz do repositório. **Não executar o comando completo
até conhecer o caminho e fator efetivos.** Os placeholders não são sugestões
de arquivos nem fatores inferidos:

```powershell
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr.py `
  --sr-path 'D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif' `
  --baseline-path 'D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif' `
  --source-dem-path 'CAMINHO_EXATO_DO_MDT_ORIGINAL' `
  --source-dem-vertical-scale VALOR_EXATO_DA_EXECUCAO `
  --output-dir .\outputs\diagnostics\S01-I03c-fathom `
  --block-size 512 --sample-size 200000 --seed 42
```

Metadata/drenagem somente se forem fornecidos e corresponderem à execução.
Para a parte que independe da fonte, substituir os dois argumentos source
por `--geomorphic-diagnostics` e usar outra pasta (`S01-I03c-fathom-without-source`).
Não ativar flags de delta/outlier. Para classes novas, usar somente as flags
uint8 descritas na seção 1. O diretório deve não conter esses produtos anteriores.

## 11. Testes e critérios de interpretação

Testes sintéticos cobrem bordas e eliminação de extremos, zeros e inválidos,
classes/combinações, plano com slope analítico, bacia/elevação parabólica,
curvatura/posição/rugosidade, escala vertical, CRS geográfico/Web Mercator,
transferência entre grids/CRSs, estatísticas e classe vazia, halos direcionais,
metadata ausente/incompleto/incompatível/válido, contraste de seam, GeoTIFF
uint8, vetor externo, sinal periódico conhecido, preservação dos inputs e CLI.
Não usam internet, STAC, GPU, checkpoint ou dados reais.

Os relatórios separam `observations`, `interpretations`, `open_hypotheses` e
respondem às 15 perguntas em `questions`. A família A (terreno) é registrada
nas tabelas por atributos; família B (processamento) nas análises de borda,
metadata/seams, direção e perfis. Nenhuma causa é escolhida automaticamente.
Ausência de metadata impede atribuição a uma grade, não demonstra ausência
de artefatos. Ausência da fonte impede associação geomorfológica, não autoriza
usar baseline/SR como substituto. Aguarda-se análise humana antes de qualquer
mudança de inferência ou desenvolvimento hidrológico.

## 12. Execução real parcial: resultados e evidências

Foi executado o modo `--geomorphic-diagnostics`, sem MDT fonte, metadata ou
drenagem, com os dois paths reais da seção 10, blocos 512, amostra 200000 e
seed 42. Produtos locais, ignorados pelo Git:
`outputs/diagnostics/S01-I03c-fathom-without-source/geomorphic_diagnosis.json`,
`geomorphic_diagnosis.md` e `geomorphic_blocks.geojson`.
O resumo de uniformidade e as respostas textuais foram completados a partir
dos agregados desses blocos; isso não exigiu outra passagem pelos rasters.

Hashes de SR/baseline conferem com S01-I03b. As métricas globais de count,
média, MAE, std, RMSE e extremos reproduzem os valores históricos. Alinhamento:
`2.4123547441089716e-05` pixel, tolerância `1e-4`, sem resampling. Os produtos
S01-I03b, inclusive o delta de 1.237.915.464 bytes, permaneceram intactos.

### Observação: borda

| Borda simétrica (px) | Válidos | RMSE (m) | MAE (m) | Mínimo (m) | Count delta < -50 m |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 664636703 | 5.140297907 | 1.093361278 | -1252.936951 | 45577 |
| 1 | 664532499 | 2.152060510 | 1.067561206 | -279.339355 | 22345 |
| 2 | 664428303 | 1.883847814 | 1.061894322 | -44.247885 | 0 |
| 5 | 664115763 | 1.884093668 | 1.062094174 | -44.247885 | 0 |
| 10 | 663595023 | 1.884405761 | 1.062341280 | -44.247885 | 0 |
| 32 | 661306143 | 1.885558793 | 1.063180699 | -44.247885 | 0 |

A queda de RMSE entre borda 0 e 2 é **63,3514%**. Entre borda 2 e 32,
o RMSE aumenta apenas **0,0908%**. Excluindo somente a última linha,
RMSE=2,151966691 m; somente as duas últimas, RMSE=1,883690288 m.
Isso quantifica a concentração do efeito nas linhas já identificadas.

Em border=2, permanecem **três pixels positivos acima de +50 m**; portanto,
não desapareceram todos os valores de módulo >50 m. O máximo continua
53,145442963 m. As frações interiores >1/2/5/10 m são, respectivamente,
33,377359754%, 17,366824905%, 3,309061324% e 0,226357606%.

**Interpretação:** as duas últimas linhas dominam parte importante do RMSE
global. A análise interior estabiliza após retirá-las, e diferenças moderadas
continuam presentes. **Hipótese em aberto:** a causa dos extremos de borda;
não é atribuída automaticamente à SR, ao baseline ou à interpolação externa.
As tabelas interiores não substituem nem corrigem as métricas históricas.

### Observação: zero e near-zero

| Critério inclusivo | Count global | Percentual global |
| --- | ---: | ---: |
| delta == 0 | 131452853 | 19.778151343% |
| abs(delta) <= 0.001 m | 132535844 | 19.941096151% |
| abs(delta) <= 0.01 m | 142183698 | 21.392694288% |
| abs(delta) <= 0.05 m | 177153695 | 26.654214882% |
| abs(delta) <= 0.10 m | 205586139 | 30.932107431% |

Dos 2596 blocos, 461 têm todos os pixels válidos com delta exatamente zero;
477 têm pelo menos 99% zero e 480 têm pelo menos 99% em módulo <=0,1 m.
Em border=2, a fração zero exato é 19,773937595%.
**Interpretação:** existem áreas de uniformidade numérica real, não apenas
efeito do stretch. A correspondência com cada região vista no QGIS deve ser
conferida no mapa de blocos. **Hipótese em aberto:** por que essas superfícies
coincidem nessas áreas; zero não identifica nodata ou água por si só.

### Observação: direção e perfis

| Interior border=2 | Pares válidos | Média absoluta exata (m/par) | P95 estimado | P99 estimado |
| --- | ---: | ---: | ---: | ---: |
| dx | 664406006 | 0.168530712 | 0.672363281 | 1.398439331 |
| dy | 664398504 | 0.195669537 | 0.784974670 | 1.730194397 |

A média absoluta vertical é cerca de **16,1%** maior que a horizontal no
interior. No domínio global, dx=0,168551775 e dy=0,221549077 m/par.
**Interpretação:** anisotropia descritiva detectada, inclusive depois de
excluir a borda. **Hipótese em aberto:** terreno, processamento ou ambos.

Os dez perfis de até 8192 pixels apresentam picos variados. Exemplos: períodos
819,2/128/910,22 pixels na linha 2230; 1365,33/98,70/99,90 na linha 6690;
546,13/455,11/372,36 na coluna 8940. A coluna 26821 é constante no trecho
amostrado. Todos os perfis e potências estão no JSON. Não há teste de
significância nem evidência suficiente de período dominante persistente.
Sem geometria real, **não se associa o pico de 128 pixels a um tile histórico**.

### Evidências pendentes e limites

A família A (associação com slope, posição, concavidade, rugosidade, zero da
fonte e classe combinada) está implementada e testada sinteticamente, mas
**não executada nos dados reais**: faltam path do MDT original e fator vertical
efetivo. Não foram adivinhados. A família B tem medidas de borda, direção e
perfis; a associação com chunks/tiles/overlap permanece pendente de geometria
da execução. Drenagem independente não foi fornecida.

Assim, a explicação geomorfológica versus processamento permanece inconclusiva.
Não há evidência independente de acurácia altimétrica. Não se recomenda mudança
funcional do DeepDEM a partir destes resultados isolados.

Uma observação de memória durante a passagem real mostrou aproximadamente
1,86 GB de working set; não é medição do pico. Os inputs usam strips de uma
linha por 29803 colunas; cache/decodificação GDAL também contribuem. O consumo
dos acumuladores e arrays permanece limitado conforme a seção 9.

## 13. Verificação final

Executados com o Python da `.venv` no PATH:

| Comando | Resultado |
| --- | --- |
| `python -m ruff check .` | Passou |
| `python -m ruff format --check .` | 212 arquivos conformes |
| `python -m mypy src tests` | Sem problemas em 151 arquivos |
| `python -m pytest tests/unit/test_sr_diagnostics.py -q` | 59 passaram |
| `python -m pytest tests/unit/test_sr_geomorphic_diagnostics.py -q --no-cov` | 23 passaram |
| `python -m pytest -q` | 386 passaram, 1 ignorado, 1 aviso |

O teste ignorado depende do checkpoint manual; o aviso existente refere-se
à depreciação Starlette/httpx. Sem commit, push, staging de outputs reais ou
modificações nos módulos de produção. `main` e `v1.0.0` continuam no commit
verificado na abertura desta etapa.
