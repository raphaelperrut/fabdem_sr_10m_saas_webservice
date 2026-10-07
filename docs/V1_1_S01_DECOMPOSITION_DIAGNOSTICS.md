# V1.1 / S01-I04 — Decomposição bilinear × residual efetivo × B-spline

Data: 2026-10-06. Branch `feature/hydrology-sr-v1.1`.
Pré-condições: árvore limpa, HEAD `6377340`; os quatro commits iniciais foram
`6377340`, `31fa8a9`, `c3f8062`, `9126c1c`. Sem commit, push ou mudança de produção.

## Objetivo e definições

Quantificar quanto da diferença entre o SR observado e o B-spline externo
aparece na diferença de interpolação e no residual efetivo:

```text
C = SR observado, Q = B-spline externo, B = base bilinear reconstruída
T = C-Q; I = B-Q; R = C-B; T = I+R
E[T²] = E[I²] + E[R²] + 2E[IR]
```

`effective_residual` é a terminologia padrão. `C-B` pode incluir rejeição de
predições, arredondamento, float32, máscaras, composição, feathering, reparos,
transformações posteriores e, quando B é aproximada, erro de reconstrução.
Não é `raw_network_residual`. Fechamento algébrico não valida B.

## Gate e caminho de produção identificado

O executor `application/workers/real_pipeline_execution.py::RealPipelineExecutor.execute`
chama `read_fabdem`, prepara o canal `dem_base`, executa o tiler e soma o
residual em `finalize_residual_model_output`. Esse finalizador rejeita correções
não finitas ou de módulo >50 m, substituindo-as por zero, e arredonda a soma
com `round(..., 2)` por padrão. A rede não possui inversa de normalização nesse
caminho. O diagnóstico não chama a rede nem o finalizador.

A base usa o helper **existente e inalterado**:
`infrastructure/raster/real_input_alignment.py::_read_preprocessed_fabdem_band`.
O módulo diagnóstico chama esse helper diretamente em cada janela da grade SR.
Não existe outro interpolador bilinear implementado nesta etapa.

Ordem efetivamente reutilizada:

1. Ler fonte como float32 em janela com halo de um pixel nativo.
2. Consultar `read_masks`, finitude e nodata declarado; aplicar a opção explícita
   `zero_is_nodata` quando solicitada.
3. Multiplicar pelo fator vertical explícito; `numpy.round(..., 2)` em float32.
4. Materializar inválidos com sentinel float32 `-3.4028235e38`.
5. `rasterio.warp.reproject` bilinear para a janela SR; validade por nearest.
6. Retornar NaN onde inválido. Não arredondar B depois da interpolação.

O diagnóstico limita esse adaptador a uma banda, mesmo CRS, grades north-up e
reamostragem sem redução de resolução. A implementação de produção calcula
janelas usando bounds no CRS fonte e halo fixo; usar esse helper para outro CRS,
rotação ou downsampling sem prova introduziria uma falsa equivalência. Esses
casos falham explicitamente antes de publicar produtos.

## Chunking, overlap, feathering e equivalência histórica

`chunked_executor.py::_mosaic_chunk_outputs` mistura **elevações compostas**.
`_blend_chunk_with_feather` lê chunks completos, aplica máscara de AOI e
heurística near-zero na borda, transfere elevações por **nearest** e pesos por
bilinear, acumulando em float32. O código atual, inspecionado nesta etapa,
usa nearest para os dados; não se herda uma descrição imprecisa da auditoria
anterior. Pesos dependem da validade das elevações finais.

`_repair_mosaic_with_reference_dem` prepara o MDT original com escala e round,
usa WarpedVRT bilinear e substitui buracos/cotas próximas de zero quando a
referência é significativa. `_apply_original_dem_mask_to_mosaic` reaplica
validade da fonte por nearest. Depois, há novo arredondamento e exportação.

Reproduzir o helper de entrada não reproduz automaticamente essa base efetiva
de mosaico. Seriam necessárias as geometrias, validade/pesos dos chunks,
seleções de reparo e transformação histórica entre produto nativo e arquivo
analisado. O diagnóstico não inventa essas informações nem usa um manifest
local aleatório como evidência.

O schema prevê `exact_production_path`, `exact_equivalent_reconstruction`,
`approximate` e `blocked`. Esta implementação **não promove automaticamente**
nenhum arquivo final a um estado exato: execução histórica não comprovada é
`approximate`; geometria incompatível ou `--require-exact-production-base`
resulta em falha segura, sem relatórios ou GeoJSON publicados. Essa recusa não
impede testes sintéticos. Não há flag para declarar equivalência por confiança.

Proveniência registra função/módulo, identidade SHA256 de fonte e sidecars,
escala, CRS/afim/dimensões alvo, grade atual de produção, resampling, rounding,
mask/nodata, chunks, overlap, feather e ausência de evidência da execução.

## Domínios e métricas

SR e Q são lidos em float64, sem reamostragem. Validação e tolerância de cantos
`1e-4` pixel reutilizam S01-I03a. Elegibilidade exige validade C/Q/B.
O relatório separa população comum C/Q e exclusões adicionais causadas por B.

Domínios: global; interior simétrico border=2; fonte exatamente zero e não zero
(global e interior). Zero é a célula nativa selecionada no centro SR, usando a
mesma transferência de atributos da S01-I03c; não é a interpolação B nem água.
Linhas finais e extremos conhecidos também são analisados na borda preservada.

Por componente: count, mean, mean_abs, std populacional, RMSE, min/max,
P01/P05/P50/P95/P99, contagens/frações estritas em módulo >0.1/0.5/1/2/5/10/20/50 m.
Também há >0.01 m, zero exato e P50/P95/P99 de módulo. Contagens, somas e momentos
usam todos os pixels elegíveis; quantis usam o sampler bounded PCG64 existente.
Cada domínio usa `sample_size`; cada classe usa `max(1,sample_size//64)`.

Tolerância configurável `--decomposition-equality-tolerance`, padrão 0.01 m:

- Dominância: residual quando `abs(R)>abs(I)+tol`, interpolação quando
  `abs(I)>abs(R)+tol`, restante comparable.
- Direção: toward quando `abs(T)<abs(I)-tol`, away quando
  `abs(T)>abs(I)+tol`, restante unchanged.
- Sinal: reinforcing/cancelling exigem ambos os módulos >tol, com sinais
  iguais/opostos; restante one_or_both_near_zero.

Reinforcing/cancelling têm count/percent e médias de abs I/R/T. Direção inclui
MAE antes/depois e sua diferença. Correlações Pearson usam merge de momentos
centrados, com origem subtraída, em streaming: I/T, R/T, I/R e módulos I/T, R/T.
Variância nula retorna null. Fechamento algébrico registra máximo/média/RMSE.

Termos quadráticos são exatos até arredondamento float64. Suas razões por E[T²]
podem ser negativas (cross) ou >1; não são percentuais causais. Razões MAE R/I
e R/T não são frações aditivas. Denominador <= `--ratio-epsilon` (1e-12) retorna
null. Termos e razões são registrados por domínio e classe.

## Terreno e histograma

`SourceTerrain`, `_thresholds`, `classify_terrain` e `LABELS` da S01-I03c são
reutilizados diretamente. Radii 90/300 m, distâncias geodésicas locais,
tercis amostrados e máscaras de suporte permanecem iguais. Thresholds são
estimados no domínio C/Q interior, antes de aplicar a validade adicional de B,
para manter a metodologia anterior. A grade nativa da fonte fornece slope,
roughness, curvatura e posição intermediária; o diagnóstico não calcula slope
do SR. `valley_like_context` não é canal; thresholds não foram alterados.

Histograma exato em streaming particiona R com limites
`-20,-10,-5,-2,-1,-0.5,-0.1,-0.01,+0.01,+0.1,+0.5,+1,+2,+5,+10,+20`:
bins negativos `[inferior,superior)`, centro `[-0.01,+0.01]`, positivos
`(inferior,superior]`; caudas `<-20` e `>+20`. O JSON explicita inclusividade
de cada limite; não há lacunas ou dupla contagem.

## Produtos e reprodução

CLI independente `scripts/diagnose_sr_decomposition.py`, módulo dedicado
`sr_decomposition_diagnostics.py`; produção e CLI anterior preservadas.
Produtos padrão: `decomposition_diagnosis.json`, `.md` e
`decomposition_blocks.geojson`, uma feature agregada por janela, escrita
incrementalmente no CRS nativo (GeoJSON legado para QGIS, não RFC 7946).
A codificação dos polígonos reutiliza `native_block_feature`, extraída do
writer diagnóstico anterior sem alterar seu resultado.

Flags opcionais, todas OFF: `--write-bilinear-base-raster`,
`--write-effective-residual-raster`, `--write-interpolation-component-raster`.
Saídas float32, tiled 512, DEFLATE/predictor 3, NaN nodata, mesma grade SR e
escrita windowed; não são outputs de produção. Não foi criado TIFF real nesta etapa.

Nenhum output existente é sobrescrito. Produtos são preparados em pasta
temporária e publicados após o relatório completo por hard links no mesmo
volume. Uma falha de publicação pode deixar parte publicada; escolher outra
pasta nesse caso. `outputs/diagnostics/` permanece ignorado pelo Git.

Uma inspeção pontual encontrou dependência do helper GDAL em relação ao tamanho
da janela nas últimas linhas: uma janela 1×1/3×2 retornou B inválida onde a
janela padrão 512 retornou valor válido. Os extremos oficiais são extraídos
durante a passagem padrão, nunca reconstruídos em recortes mínimos separados.
Para reprodução, preservar block size e versões. A equivalência windowed foi
testada no caso sintético de produção; não se declara invariância universal
para todas as grades/bordas a partir desse teste. Essa observação reforça a
classificação approximate da execução histórica, sem preencher a borda por
um interpolador alternativo.
Na verificação adicional de sete pixels reais (os dois extremos, dois cantos,
dois limites de blocos e um ponto interior), valores e validade coincidiram
exatamente entre janelas 512 e 1024. É uma checagem localizada, não uma prova
global de invariância ou de proveniência histórica.

RAM de arrays limitada por bloco, patch fonte/halo e amostras. O cache GDAL e
a decodificação dos strips são adicionais; não se promete limite absoluto de RSS.
Hashes adicionam leitura sequencial. Entradas devem permanecer estáveis.

Não há referência altimétrica independente. Aproximar/afastar de Q não indica
melhor/pior acurácia. Correlação e dominância numérica não provam causalidade
geomorfológica nem contribuição isolada da rede. Em modo approximate todas as
conclusões são condicionadas à base reconstruída.

## Validação executada

| Comando | Resultado |
| --- | --- |
| `python -m ruff check .` | Passou |
| `python -m ruff format --check .` | 216 arquivos conformes |
| `python -m mypy src tests` | Sem problemas em 153 arquivos |
| `python -m pytest tests/unit/test_sr_decomposition_diagnostics.py -q` | 36 passaram |
| `python -m pytest tests/unit/test_sr_geomorphic_diagnostics.py -q` | 23 passaram |
| `python -m pytest tests/unit/test_sr_diagnostics.py -q` | 59 passaram |
| `python -m pytest -q` | 422 passaram, 1 ignorado, 1 aviso |

O skip é o smoke manual de checkpoint e o aviso existente é Starlette/httpx.
O Python da `.venv` precisou de execução autorizada fora do sandbox para
iniciar seu interpretador base; não houve instalação de dependências.

Os 36 testes sintéticos cobrem identidade T=I+R; todas as classes de dominância,
direção e sinal, inclusive igualdade na tolerância; momentos/quantis completos;
termos quadráticos positivos/negativos e razões >1; correlação streaming com
grande offset e variância nula; denominadores inseguros; todos os limites do
histograma e seus `nextafter`; zeros da fonte; classes e valley-like reutilizadas;
extremos, últimas linhas e bloco parcial; nodata, NaN e máscara sem cobertura;
GeoJSON; leituras windowed obrigatórias e amostras bounded; rasters opcionais
com métricas invariantes; identidades/proveniência; CLI; recusa de sobrescrita e
falha segura por ausência de equivalência/grade incompatível.

O teste da base chama a API **real** `production.read_fabdem` e compara o
diagnóstico por janelas com o canal retornado por produção, incluindo nodata.
Um spy verifica a chamada ao helper inalterado. Outro teste usa a equação
analítica de um plano físico, avaliada nos centros, como expectativa independente
da implementação de interpolação; verifica escala e política de zero válido.
Esses testes não fazem inferência, STAC, GPU ou alteração de checkpoint.

## Execução real e resultados

Data: 2026-10-06. Execução real em `outputs/diagnostics/S01-I04-fathom/`,
sem sobrescrever outputs anteriores e sem gerar TIFFs opcionais.

### Metodologia realmente executada

T=C-Q; I=B-Q; R=C-B. C e Q foram comparados na grade existente, sem
reamostragem, em float64. B foi reconstruída pelo helper inalterado
`real_input_alignment._read_preprocessed_fabdem_band`, diretamente na grade SR.
Fonte lida em float32, escala explícita 0.01, numpy.round(2) antes de bilinear;
validade Rasterio/finitude/nodata, transferida por nearest. B não foi arredondada
depois do warp. Zero válido foi mantido como hipótese explícita de reconstrução.

**base_reconstruction.status=approximate**. Nenhum dos 66 metadata/manifests
locais examinados vinculava o SHA256 da fonte. A grade SR tem resolução
aproximada de 11.205882 unidades em EPSG:3857, 29803×22301; o código atual
gera 10 unidades, 33398×24991. Geometria/pesos/validade dos chunks, reparos e
histórico de reprojeção do produto fornecido não foram recuperados.

R é residual efetivo **relativo a B aproximada**, não saída bruta da rede
nem contribuição comprovadamente isolada do DeepDEM. Fechamento algébrico
valida a aritmética, não a proveniência de B.

Blocos 512, sample_size=200000, seed=42, tolerance=0.01 m.
Contagens/momentos usam toda a população elegível; percentis são amostrados
(classes: capacidade 3125). SourceTerrain, limiares e classes da S01-I03c
foram reutilizados, inclusive border=2 como domínio principal de associação.

### Cobertura e métricas reais

Comuns C/Q: 664636703; excluídos pela validade B: 0; elegíveis C/Q/B: 664636703.
Interior border=2: 664428303. Blocos: 2596.

| Domínio | Componente | Count | Média m | MAE m | RMSE m |
| --- | ---: | ---: | ---: | ---: | ---: |
| global | T | 664636703 | -0.015520521 | 1.093361278 | 5.140297907 |
| global | I | 664636703 | 0.000003563 | 0.214402570 | 0.398497048 |
| global | R | 664636703 | -0.015524084 | 1.133872078 | 5.171233032 |
| border=2 | T | 664428303 | 0.016188510 | 1.061894322 | 1.883847814 |
| border=2 | I | 664428303 | 0.000006571 | 0.214404113 | 0.398486163 |
| border=2 | R | 664428303 | 0.016181939 | 1.102423917 | 1.966666741 |

Fechamento T-(I+R):

| Domínio | Máximo abs m | Média abs m | RMSE m |
| --- | ---: | ---: | ---: |
| global | 0.000000000 | 0.000000000 | 0.000000000 |
| border=2 | 0.000000000 | 0.000000000 | 0.000000000 |

### Dominância, direção e sinais

| Domínio | % R dominante | % I dominante | % comparable | % toward | % away | % unchanged | % reforço | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| global | 67.601105983 | 9.983622737 | 22.415271279 | 10.375791570 | 67.110504579 | 22.513703851 | 30.080408153 | 43.116614491 |
| border=2 | 67.606514499 | 9.982045422 | 22.411440080 | 10.374892022 | 67.115227932 | 22.509880046 | 30.081274397 | 43.119445952 |

Interior: MAE antes/depois de R = 0.214404113/1.061894322 m; delta_mean_abs=0.847490210 m.

Toward não significa mais correto; away não significa pior. Q não é verdade de terreno.

### Decomposição quadrática e correlações

| Domínio | E[T²] | E[I²] | E[R²] | 2E[IR] | Closure m² |
| --- | ---: | ---: | ---: | ---: | ---: |
| global | 26.422662573 | 0.158799897 | 26.741651069 | -0.477788393 | 0.000000000 |
| border=2 | 3.548882587 | 0.158791222 | 3.867778070 | -0.477686704 | 0.000000000 |

| Domínio | E[I²]/E[T²] | E[R²]/E[T²] | 2E[IR]/E[T²] |
| --- | ---: | ---: | ---: |
| global | 0.006009988 | 1.012072534 | -0.018082523 |
| border=2 | 0.044744006 | 1.089857997 | -0.134602003 |

Razões diagnósticas: cross pode ser negativo, parcelas podem exceder 1;
não são percentuais causais. Razões de MAE não são frações aditivas.

| Pearson, interior | Count | Correlação |
| --- | ---: | ---: |
| I_T | 664428303 | -0.106642531 |
| R_T | 664428303 | 0.979494390 |
| I_R | 664428303 | -0.304778294 |
| abs_I_abs_T | 664428303 | 0.394007508 |
| abs_R_abs_T | 664428303 | 0.973322024 |

Correlação não prova causalidade.

### Extremos conhecidos e últimas linhas

| Linha/coluna | C m | Q m | B m | T m | I m | R m | Dominância |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 22300/15891 | 304.502990723 | 1557.439941406 | 1557.701416016 | -1252.936950684 | 0.261474609 | -1253.198425293 | residual_dominant |
| 19961/24909 | 74.985443115 | 21.840000153 | 5.255180836 | 53.145442963 | -16.584819317 | 69.730262280 | residual_dominant |

| Linha | Count | MAE T m | MAE I m | MAE R m | abs T>50 | abs I>50 | abs R>50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 22299 | 29803 | 128.851535168 | 0.129548048 | 128.851301938 | 22346 | 0 | 22345 |
| 22300 | 29803 | 577.978766260 | 0.128668521 | 577.978891933 | 23231 | 0 | 23231 |

| Linha | Componente | P50 abs m | P95 abs m | P99 abs m |
| --- | ---: | ---: | ---: | ---: |
| 22299 | T | 153.446044922 | 246.848937988 | 266.539897461 |
| 22299 | I | 0.053955078 | 0.515307617 | 1.066508179 |
| 22299 | R | 153.469848633 | 246.783459473 | 266.498605957 |
| 22300 | T | 687.242187500 | 1107.756362915 | 1195.675166626 |
| 22300 | I | 0.053344727 | 0.513056946 | 1.062648926 |
| 22300 | R | 687.270080566 | 1107.706195068 | 1195.612406616 |

Nas duas últimas linhas, T<-50: 45577 pixels; MAE T/I/R=461.450297100/0.163478124/461.451168520 m; R dominante=100.000000000%; I dominante=0.000000000%.

A localização numérica do fenômeno em R é condicionada a B reconstruída;
não demonstra residual bruto >50 m nem falha específica da rede.

### Source DEM exatamente zero

| Domínio | Count | MAE T | MAE I | MAE R | % T=0 | % I=0 | % R=0 | % abs R>0.01 | % abs R>0.1 | % abs R>1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| source_dem_zero_global | 132010416 | 0.002560185 | 0.001130394 | 0.002027376 | 99.547640241 | 99.549122700 | 99.718544179 | 0.245956349 | 0.180900877 | 0.048172714 |
| source_dem_zero_interior | 131941168 | 0.002561480 | 0.001130962 | 0.002028408 | 99.547431625 | 99.548914862 | 99.718413134 | 0.246073310 | 0.180987484 | 0.048197997 |

Fonte zero não foi denominada água. Domínio não zero também consta no JSON.

### Decomposição por terreno, interior border=2

#### slope_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0_to_2_degrees | 206640053 | 0.047961671 | 0.022683125 | 0.050799460 | 0.134319584 | 0.076800642 | 0.145479253 | 24.640058527 | 6.182570036 | 24.219458074 | 15.488489543 |
| 2_to_5_degrees | 97485289 | 0.471225215 | 0.154614103 | 0.497174087 | 0.613363380 | 0.240849963 | 0.662587908 | 81.137287289 | 16.671647760 | 80.627672961 | 55.794922042 |
| 5_to_15_degrees | 221891016 | 1.141693887 | 0.265005838 | 1.192025886 | 1.471077774 | 0.403665622 | 1.564334612 | 87.070915931 | 12.310254598 | 86.572171538 | 55.607610089 |
| 15_to_30_degrees | 116955633 | 2.560098797 | 0.440398060 | 2.640576443 | 3.174221738 | 0.633014898 | 3.301888634 | 90.560533326 | 9.499611703 | 90.033165825 | 55.284638577 |
| at_least_30_degrees | 21381921 | 4.532894401 | 0.578879280 | 4.684070367 | 5.551268030 | 0.854318837 | 5.740157555 | 93.681203854 | 6.882880168 | 92.859649982 | 56.269364198 |

#### roughness_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| low | 220626982 | 0.079908152 | 0.022496323 | 0.082699119 | 0.201977320 | 0.060460430 | 0.211300239 | 30.052941122 | 5.230522530 | 29.747174804 | 17.109754055 |
| intermediate | 221073239 | 0.799963345 | 0.183803433 | 0.829372948 | 1.074364619 | 0.269785707 | 1.122394666 | 84.510444071 | 14.009540069 | 83.986454824 | 55.222380399 |
| high | 222050978 | 2.299469490 | 0.435737420 | 2.388570764 | 3.069822610 | 0.631475611 | 3.204432441 | 88.122258124 | 11.870546231 | 87.479137786 | 56.930688231 |

#### curvature_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| convex | 221338929 | 1.500848132 | 0.315862227 | 1.559287931 | 2.270609063 | 0.488891437 | 2.371821605 | 84.919043771 | 13.999529202 | 84.381823317 | 56.659797970 |
| approximately_planar | 220578230 | 0.236115354 | 0.013375596 | 0.236806816 | 0.748053184 | 0.040306380 | 0.750195448 | 34.048281646 | 1.718643766 | 33.905509170 | 14.107091167 |
| concave | 222436753 | 1.444194276 | 0.312825416 | 1.506420841 | 2.217039425 | 0.484613342 | 2.323159722 | 83.664310637 | 15.351815534 | 82.872605140 | 58.420275088 |

#### terrain_position_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| relative_low | 137517689 | 1.010093093 | 0.267135652 | 1.053047906 | 1.690422686 | 0.449689616 | 1.776972228 | 78.882270193 | 17.026207443 | 78.068921737 | 54.808102542 |
| neutral | 403943747 | 1.022909361 | 0.169348144 | 1.060262520 | 1.917701917 | 0.347302714 | 1.996330808 | 59.489898478 | 6.566816839 | 59.066685342 | 35.636549413 |
| relative_high | 121092382 | 1.255952633 | 0.305910346 | 1.304577169 | 1.982495291 | 0.487819984 | 2.076119406 | 82.048018512 | 15.555013196 | 81.692175318 | 54.931818089 |

#### combined_terrain_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| relative_low_slope_below_5 | 61823289 | 0.302186844 | 0.126030659 | 0.320188741 | 0.464728294 | 0.218328314 | 0.504585675 | 71.312477406 | 20.197244763 | 70.079916001 | 52.547896635 |
| relative_low_slope_at_least_5 | 75694400 | 1.588274473 | 0.382382946 | 1.651609542 | 2.239423182 | 0.573107400 | 2.351312510 | 85.064887231 | 14.436267412 | 84.593930330 | 56.654122366 |
| neutral | 403943747 | 1.022909361 | 0.169348144 | 1.060262520 | 1.917701917 | 0.347302714 | 1.996330808 | 59.489898478 | 6.566816839 | 59.066685342 | 35.636549413 |
| relative_high | 121092382 | 1.255952633 | 0.305910346 | 1.304577169 | 1.982495291 | 0.487819984 | 2.076119406 | 82.048018512 | 15.555013196 | 81.692175318 | 54.931818089 |

#### valley_like_decomposition

| Classe | Count | MAE T | MAE I | MAE R | RMSE T | RMSE I | RMSE R | % R dominante | % toward | % away | % cancela |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| other_terrain | 586026044 | 1.100844080 | 0.205466032 | 1.141545477 | 1.962819636 | 0.395730055 | 2.046690916 | 66.696943251 | 8.710360320 | 66.244398517 | 40.914917768 |
| valley_like_context | 76527774 | 0.771830927 | 0.284576001 | 0.811445351 | 1.123891650 | 0.421179569 | 1.205393511 | 74.842425183 | 23.169691307 | 74.049366704 | 60.198565295 |

### Achados e interpretações sustentadas

- A associação monotônica com slope permanece em R: seu MAE cresce de
  0.050799460 a 4.684070367 m; em I, de 0.022683125 a 0.578879280 m.
  R é numericamente maior nas cinco classes. Isso não prova origem na rede.
- A associação com roughness também permanece em R: MAE de 0.082699119,
  0.829372948 e 2.388570764 m, versus 0.022496323, 0.183803433 e 0.435737420 m
  em I. A associação anterior não aparece principalmente em I nesta reconstrução.
- Nas áreas approximately_planar, R não é universalmente próximo de zero:
  MAE 0.236806816 m e 24.061402161% com módulo >0.1 m.
- Na fonte exatamente zero interior, R é exatamente zero em 99.718413134%
  dos pixels. O MAE de 0.002028408 m descreve uma população majoritariamente
  zero, com exceções; não uma igualdade em todos os pixels.
- Valley-like tem R menor que other_terrain (MAE 0.811445351 versus
  1.141545477 m), embora I seja maior (0.284576001 versus 0.205466032 m).
  Há cancelamento em 60.198565295% e reforço em 37.027002772%. A menor T
  é compatível com R menor e cancelamento; não se explica por I especialmente pequeno.
- slope: MAE I varia de 0.022683125 a 0.578879280 m; MAE R de 0.050799460 a 4.684070367 m. A associação deve ser avaliada separadamente em cada componente da tabela.
- roughness: MAE I varia de 0.022496323 a 0.435737420 m; MAE R de 0.082699119 a 2.388570764 m. A associação deve ser avaliada separadamente em cada componente da tabela.
- Approximately_planar: MAE R=0.236806816 m, abs R>0.1 m em 24.061402161% da classe.
- Valley-like: MAE T/I/R=0.771830927/0.284576001/0.811445351 m; cancelamento=60.198565295%, reforço=37.027002772%.
- Dominância e sinais descrevem diferenças entre superfícies relativas a B aproximada; não medem acurácia nem recuperam verdade geomorfológica.

### Limitações e evidências

Sem identidade inequívoca da execução histórica e sem reconstrução do mosaico
composto, feathering/reparos e reprojeções, não há atribuição isolada ao DeepDEM.
A escala foi explícita; a política histórica de zero não foi recuperada.
Percentis dependem da amostra; terreno depende da resolução nativa e suporte
das derivadas. Valley-like não é canal. Não há referência altimétrica independente.
O helper apresentou sensibilidade em recortes mínimos da borda; os extremos
oficiais vêm das janelas 512. Sete pixels coincidiram entre janelas 512/1024
na verificação localizada, sem prova universal de invariância.

Produtos reais ignorados: decomposition_diagnosis.json, decomposition_diagnosis.md
e decomposition_blocks.geojson. Nenhum TIFF real foi gerado ou versionado.

### Comando real executado

```powershell
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr_decomposition.py `
  --sr-path "D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif" `
  --baseline-path "D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif" `
  --source-dem-path "D:\teste_fathom_SR\insumos\mosaico_fathom_30m_3857.tif" `
  --source-dem-vertical-scale 0.01 `
  --output-dir ".\outputs\diagnostics\S01-I04-fathom" `
  --block-size 512 --sample-size 200000 --seed 42 `
  --decomposition-equality-tolerance 0.01
```

OPENBLAS_NUM_THREADS, OMP_NUM_THREADS e MKL_NUM_THREADS foram definidos como 1
no processo diagnóstico. Sem inferência ou instalação de dependências.

### Verificação dos produtos e identidades

Os 2596 polígonos somam 664636703 pixels válidos. Não houve exclusão por B.
Hashes de SR, Q, fonte e sidecars coincidiram com a S01-I03c; thresholds de
curvatura/rugosidade coincidiram exatamente. MAE T global reproduziu o valor
anterior; RMSE diferiu somente em aproximadamente 1.8e-15 m, compatível com
a aritmética de soma/BLAS. Nenhum produto real anterior foi sobrescrito.

Fechamento global T-(I+R): máximo 4.440892098500626e-16 m;
média absoluta 3.1242103218262765e-24 m; RMSE 2.6068983765244117e-20 m.
Closure quadrática global 1.4210854715202004e-14 m² e interior
6.217248937900877e-15 m². As tabelas arredondam esses valores para zero;
o JSON conserva a precisão completa. Essa verificação não valida B historicamente.

SHA256 da fonte: `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.
Os demais hashes e identidades de sidecars estão em `inputs` no JSON.
