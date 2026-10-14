# DTM-SR V1.1 — Consolidação das análises científicas até S01-I08

> Documento vivo de consolidação dos diagnósticos e achados científicos realizados até a etapa S01-I08.
>
> Escopo deste documento: registrar o que já foi analisado, observado e concluído até aqui.
> Não contém passos futuros, propostas de implementação futura ou plano de próxima etapa.

## 1. Objetivo geral da análise

O objetivo das etapas S01 foi verificar o comportamento científico do pipeline de super-resolução do MDT antes de introduzir qualquer condicionamento hidrológico.

A comparação principal utiliza:

- **MDT-SR** produzido pelo pipeline DeepDEM;
- **baseline externo** obtido por interpolação cúbica B-spline no QGIS;
- **MDT original** de entrada, quando necessário para caracterização geomorfológica.

A comparação SR × baseline é definida por:

```text
delta = SR - baseline_externo
```

As métricas MAE e RMSE descritas neste documento são, salvo indicação em contrário, **diferenças entre superfícies**. Elas não representam erro altimétrico contra terreno real, pois não foi utilizada referência independente de verdade de terreno.

---

# 2. S01-I01 — Auditoria do contrato de inferência DeepDEM

## 2.1. Objetivo

Verificar como o checkpoint DeepDEM é efetivamente utilizado em produção e comparar esse contrato com os elementos recuperáveis do material de treinamento/notebook.

## 2.2. Comportamento de produção identificado

A auditoria mostrou que o comportamento efetivo do pipeline é:

```text
SR_final = DEM_base_bilinear + residual_da_rede
```

O valor bruto produzido pela rede é tratado como **residual altimétrico**, e não como MDT absoluto.

Também foi identificado que:

- não há etapa explícita de denormalização da saída da rede antes da soma;
- a soma do residual ocorre sobre uma base DEM bilinear;
- o arredondamento da elevação ocorre depois da composição final;
- correções de magnitude superior a aproximadamente ±50 m são rejeitadas pelo mecanismo de proteção da inferência;
- a arquitetura do checkpoint é compatível com uma entrada de 7 canais e uma saída de 1 canal.

## 2.3. Evidências recuperadas do treinamento

O notebook analisado define como alvo uma componente de alta frequência:

```text
target = HR - Gaussian(HR, sigma=5)
```

Essa definição é compatível conceitualmente com uma saída residual.

Entretanto, a auditoria encontrou diferenças ou lacunas entre notebook e produção em aspectos como:

- escala dos canais espectrais;
- semântica/polaridade de máscara;
- composição da superfície final;
- base utilizada para a reconstrução;
- tratamento de zero, água e nodata.

## 2.4. Achado principal

A arquitetura e o checkpoint são estruturalmente compatíveis com uma rede residual, mas os pesos isoladamente não permitem provar de forma completa:

- unidade física do target;
- normalização do target;
- convenção de máscara;
- significado semântico de zeros;
- contrato completo dos canais espectrais.

Portanto, o contrato de produção ficou documentado, mas a proveniência semântica do treinamento permaneceu parcialmente incompleta.

---

# 3. S01-I02 — Proveniência do checkpoint e experimentos sintéticos

## 3.1. Objetivo

Verificar a integridade estrutural do checkpoint e recuperar o máximo possível de sua proveniência.

## 3.2. Integridade estrutural

Foi confirmado carregamento estrito do checkpoint, sem chaves ausentes ou excedentes.

Foi recuperada a referência:

```text
lightning_logs/version_5/checkpoints/epoch=14-step=195.ckpt
```

A informação do checkpoint indica:

```text
15 epochs
195 steps
```

Esse registro não coincide com a indicação de 5 epochs presente no notebook usado como evidência auxiliar.

## 3.3. Limites da proveniência

Não foi possível provar apenas a partir dos pesos:

- unidade física do alvo;
- normalização do alvo;
- semântica completa de máscara;
- interpretação científica dos sete canais.

## 3.4. Experimentos sintéticos

Foram implementados experimentos sintéticos para verificar efeitos de:

- máscara;
- escala espectral;
- composição da saída;
- persistência em GeoTIFF;
- contrato estrutural de entrada/saída.

Esses experimentos validam o comportamento do código e as hipóteses testadas, mas não devem ser interpretados como previsões reais do checkpoint sobre terreno.

## 3.5. Achado principal

O checkpoint é estruturalmente utilizável pelo pipeline existente, mas a reconstrução integral do contrato científico de treinamento não é possível somente a partir dos pesos e do notebook disponível.

---

# 4. S01-I03a — Comparação quantitativa SR × baseline externo

## 4.1. Dados analisados

SR:

```text
D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif
```

Baseline externo:

```text
D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif
```

Ambos em EPSG:3857, com:

```text
width  = 29803
height = 22301
```

## 4.2. Alinhamento de grade

Foi identificada uma diferença numérica muito pequena nos coeficientes affine/resolução dos dois rasters.

O deslocamento máximo nos cantos foi:

```text
2.4123547441089716e-05 pixel
```

Foi adotada tolerância diagnóstica de:

```text
1e-4 pixel
```

Resultado:

```text
resampling = none
```

Portanto, os pixels foram comparados por índice, sem interpolação ou reprojeção adicional.

## 4.3. Métricas globais iniciais

População comparada:

```text
664,636,703 pixels
```

Distribuição:

| Métrica | Valor |
|---|---:|
| mínimo | -1252.936951 m |
| máximo | +53.145443 m |
| média | -0.015521 m |
| mediana | 0.000000 m |
| desvio-padrão populacional | 5.140274 m |
| P01 | -5.924561 m |
| P05 | -2.960512 m |
| P50 | 0.000000 m |
| P95 | +2.970100 m |
| P99 | +5.955232 m |
| MAE entre superfícies | 1.093361 m |
| RMSE entre superfícies | 5.140298 m |

Diferenças absolutas:

| Limiar | Fração dos pixels |
|---|---:|
| \|delta\| > 0.1 m | 69.0679% |
| \|delta\| > 0.5 m | 48.6226% |
| \|delta\| > 1.0 m | 33.3774% |

## 4.4. Interpretação

A SR não é numericamente equivalente à interpolação B-spline.

A distribuição central é aproximadamente centrada em zero, com P05 e P95 de magnitude semelhante.

O extremo negativo de aproximadamente -1253 m, contudo, era incompatível com a distribuição central e exigiu investigação espacial específica.

---

# 5. S01-I03b — Espacialização das diferenças e investigação dos extremos

## 5.1. Produtos diagnósticos

Foram produzidos:

```text
diagnosis.json
diagnosis.md
extreme_points.geojson
delta_blocks.geojson
sr_minus_baseline.tif
delta_outlier_classes.tif
```

O raster:

```text
sr_minus_baseline.tif
```

possui aproximadamente 1.15 GB e representa:

```text
SR - baseline
```

em `float32`, exclusivamente como produto espacial para inspeção.

As métricas quantitativas foram calculadas diretamente dos rasters originais com aritmética `float64`.

## 5.2. Limiarização ampliada

Resultados globais:

| Limiar | Percentual |
|---|---:|
| \|delta\| > 1 m | 33.3774% |
| \|delta\| > 2 m | 17.3696% |
| \|delta\| > 5 m | 3.3151% |
| \|delta\| > 10 m | 0.2333% |
| \|delta\| > 20 m | 0.00952% |
| \|delta\| > 50 m | 0.00686% |
| \|delta\| > 100 m | 0.00626% |
| \|delta\| > 500 m | 0.00271% |
| \|delta\| > 1000 m | 0.00056% |

## 5.3. Assimetria dos extremos

Para `delta > +50 m` foram encontrados apenas:

```text
3 pixels
```

Para `delta < -50 m`:

```text
45,577 pixels
```

Isso demonstrou que a cauda extrema negativa não representava uma distribuição simétrica do comportamento geral.

## 5.4. Extremo negativo principal

Pixel:

```text
row    = 22300
column = 15891
```

Valores:

```text
SR       = 304.502991 m
baseline = 1557.439941 m
delta    = -1252.936951 m
```

O SR não estava próximo de zero nesse ponto.

## 5.5. Localização espacial da cauda extrema

A investigação das últimas linhas mostrou:

```text
row 22296: 0 pixels com delta < -50 m
row 22297: 0 pixels com delta < -50 m
row 22298: 0 pixels com delta < -50 m
row 22299: 22,346 pixels com delta < -50 m
row 22300: 23,231 pixels com delta < -50 m
```

Logo:

```text
todos os 45,577 pixels com delta < -50 m
estão nas duas últimas linhas do raster
```

O fenômeno também forma longas sequências horizontais contíguas.

## 5.6. Achado principal

O extremo de -1252.94 m e a cauda negativa severa são um **fenômeno de borda espacialmente concentrado**, e não um comportamento distribuído da SR.

A causa física ou algorítmica dessa descontinuidade não foi provada.

Não foi atribuída automaticamente a:

- água;
- DeepDEM;
- baseline;
- reprojeção;
- interpolação;
- máscara.

---

# 6. S01-I03c — Diagnóstico geomorfológico e estrutura espacial

## 6.1. MDT original confirmado

MDT original:

```text
D:\teste_fathom_SR\insumos\mosaico_fathom_30m_3857.tif
```

Características:

```text
CRS        = EPSG:3857
resolução  = ~32.134 m na grade projetada
width      = 10393
height     = 7777
dtype      = int32
nodata     = não declarado
```

Fator vertical utilizado na execução:

```text
0.01
```

Logo, para o diagnóstico:

```text
elevation_m = raw_elevation * 0.01
```

## 6.2. Transferência dos atributos geomorfológicos

A análise de terreno foi derivada do MDT original.

Para associar os atributos à grade SR, foi usado:

```text
nearest native source cell at SR pixel centers
```

A análise documenta conversão das distâncias horizontais para metros físicos com base geodésica local.

Foram usadas escalas de terreno de aproximadamente:

```text
90 m
300 m
```

---

## 6.3. Sensibilidade à borda

Resultados:

| Borda excluída | RMSE entre superfícies |
|---:|---:|
| 0 px | 5.140298 m |
| 1 px | 2.152061 m |
| 2 px | 1.883848 m |
| 5 px | 1.884094 m |
| 10 px | 1.884406 m |
| 32 px | 1.885559 m |

A exclusão de 2 pixels reduz o RMSE em aproximadamente:

```text
63.35%
```

Entre `border=2` e `border=32`, a variação é somente cerca de:

```text
0.09%
```

Com `border=2`:

```text
delta < -50 m = 0 pixels
```

Permanecem somente três pixels positivos com `delta > +50 m`.

## 6.4. Achado da borda

A métrica global de RMSE de 5.14 m era fortemente influenciada pela descontinuidade das duas últimas linhas.

O comportamento interior estabiliza em torno de:

```text
RMSE ≈ 1.884 m
MAE  ≈ 1.062 m
```

Apesar disso, diferenças métricas continuam amplamente presentes no interior:

```text
|delta| > 1 m = 33.3774%
|delta| > 2 m = 17.3668%
|delta| > 5 m = 3.3091%
```

Portanto, retirar o artefato de borda não elimina a diferença sistemática entre as duas superfícies.

---

## 6.5. Delta exatamente zero

No domínio global:

```text
delta == 0:
131,452,853 pixels
19.7782%
```

Além disso:

```text
|delta| <= 0.10 m:
205,586,139 pixels
30.9321%
```

Dos 2596 blocos de diagnóstico:

```text
461 blocos = 100% delta zero
477 blocos >= 99% delta zero
480 blocos >= 99% com |delta| <= 0.1 m
```

---

## 6.6. Relação entre delta zero, elevação zero e áreas oceânicas

No domínio interior utilizado para associação geomorfológica:

```text
source_dem == 0:
131,941,168 pixels
19.8578%
```

Dentro dessa classe:

```text
delta == 0:
131,344,044 pixels
99.5474% da classe
```

Outros resultados da classe `source_dem == 0`:

```text
MAE  = 0.002561 m
RMSE = 0.096591 m
P05  = 0
P50  = 0
P95  = 0
P99  = 0
```

Portanto, a grande população de `delta == 0` está quase totalmente associada às regiões onde o MDT original é exatamente zero.

A inspeção espacial do `mosaico_fathom_30m_3857.tif` sobre imagem Bing Satellite mostrou que a extensa região de valores zero no setor leste/direito do mosaico coincide predominantemente com o Oceano Atlântico e acompanha de forma plausível a linha de costa.

Dessa forma, **neste mosaico Fathom específico**, `source_dem == 0` é interpretado como um **proxy espacial confiável de água/oceano para fins diagnósticos**.

Essa interpretação é específica deste conjunto de dados e **não estabelece uma regra geral** de que elevação zero deva ser tratada como água ou nodata em outros MDTs.

A associação observada entre `source_dem == 0` e `delta == 0` é coerente com grandes áreas oceânicas em que SR e baseline permanecem praticamente idênticos.

---

# 7. Associação com declividade

A associação entre magnitude do delta e declividade é fortemente monotônica.

| Declividade | Pixels | MAE | RMSE | % \|delta\| > 1 m | % \|delta\| > 5 m |
|---|---:|---:|---:|---:|---:|
| 0–2° | 206,640,053 | 0.04796 m | 0.13432 m | 0.182% | 0.00056% |
| 2–5° | 97,485,289 | 0.47123 m | 0.61336 m | 9.121% | 0.00460% |
| 5–15° | 221,891,016 | 1.14169 m | 1.47108 m | 46.857% | 0.381% |
| 15–30° | 116,955,633 | 2.56010 m | 3.17422 m | 76.812% | 10.874% |
| >=30° | 21,381,921 | 4.53289 m | 5.55127 m | 87.377% | 39.369% |

## 7.1. Achado

Quanto maior a declividade, maior a diferença SR × B-spline.

A associação é forte, monotônica e de grande magnitude.

Em áreas praticamente planas, as duas superfícies são quase iguais.

Em áreas muito íngremes, a diferença é substancial.

---

# 8. Associação com rugosidade

Classes relativas de rugosidade:

| Rugosidade | MAE | RMSE | % \|delta\| > 1 m | % \|delta\| > 5 m |
|---|---:|---:|---:|---:|
| baixa | 0.07991 m | 0.20198 m | 0.666% | ~0.000002% |
| intermediária | 0.79996 m | 1.07436 m | 29.748% | 0.0630% |
| alta | 2.29947 m | 3.06982 m | 69.525% | 9.835% |

## 8.1. Achado

A magnitude da diferença cresce fortemente com a rugosidade local do MDT original.

A rugosidade, assim como a declividade, é um forte discriminante espacial das diferenças SR × baseline.

---

# 9. Associação com curvatura

Classes:

| Curvatura | MAE | RMSE | % \|delta\| > 1 m | % \|delta\| > 5 m |
|---|---:|---:|---:|---:|
| convexa | 1.50085 m | 2.27061 m | 47.321% | 4.892% |
| aproximadamente planar | 0.23612 m | 0.74805 m | 7.189% | 0.411% |
| côncava | 1.44419 m | 2.21704 m | 45.478% | 4.609% |

## 9.1. Achado

As diferenças são muito menores nas regiões aproximadamente planas.

Formas convexas e côncavas apresentam magnitudes semelhantes e muito superiores às regiões planas.

Portanto, nesta classificação, o principal contraste não é:

```text
convexo versus côncavo
```

e sim:

```text
relevo com forma/curvatura versus relevo aproximadamente planar
```

---

# 10. Posição topográfica relativa

## 10.1. Escala intermediária

MAE:

```text
relative_low  = 1.01009 m
neutral       = 1.02291 m
relative_high = 1.25595 m
```

Percentual com `|delta| > 1 m`:

```text
relative_low  = 32.319%
neutral       = 31.836%
relative_high = 39.862%
```

## 10.2. Achado

A diferença não se concentra preferencialmente nas posições topograficamente baixas.

Na escala intermediária, `relative_high` apresenta magnitude de diferença maior que `relative_low`.

A posição topográfica, isoladamente, discrimina menos a magnitude do delta do que declividade e rugosidade.

---

# 11. Posição topográfica combinada com declividade

Resultados:

| Classe | MAE | RMSE | % \|delta\| > 1 m | % \|delta\| > 5 m |
|---|---:|---:|---:|---:|
| relative_low + slope <5° | 0.30219 m | 0.46473 m | 4.806% | 0.00523% |
| relative_low + slope >=5° | 1.58827 m | 2.23942 m | 54.790% | 4.206% |
| neutral | 1.02291 m | 1.91770 m | 31.836% | 3.589% |
| relative_high | 1.25595 m | 1.98250 m | 39.862% | 3.531% |

## 11.1. Achado

Dentro de posições topograficamente baixas, a declividade altera drasticamente a magnitude do delta.

Isso reforça que a inclinação/complexidade local do terreno explica mais da diferença observada que o simples fato de a região estar em posição baixa.

---

# 12. Contexto exploratório semelhante a vale

A classe `valley_like_context` foi construída como uma classificação exploratória de terreno e não como rede hidrográfica.

Resultados:

| Classe | MAE | RMSE | % \|delta\| > 1 m | % \|delta\| > 5 m |
|---|---:|---:|---:|---:|
| other_terrain | 1.10084 m | 1.96282 m | 34.206% | 3.718% |
| valley_like_context | 0.77183 m | 1.12389 m | 27.255% | 0.222% |

## 12.1. Achado

As diferenças SR × baseline são menores, em média, na classe `valley_like_context` do que no restante do terreno.

Logo, nesta análise, a diferença não está especialmente concentrada em contextos exploratórios de fundo de vale.

Isso é coerente com o resultado combinado de posição topográfica e declividade.

---

# 13. Estrutura direcional do delta

Após excluir borda de 2 pixels:

```text
média |dx| = 0.168531 m por pixel adjacente
média |dy| = 0.195670 m por pixel adjacente
```

A diferença vertical é aproximadamente 16% superior à horizontal em média.

Percentis e magnitudes também mostram diferença direcional.

## 13.1. Achado

Existe anisotropia descritiva na textura espacial do delta.

Essa anisotropia não foi atribuída a seams ou tiles, porque a geometria verificável da execução não foi fornecida ao diagnóstico.

Ela também pode refletir orientação do relevo ou outros efeitos espaciais.

---

# 14. Periodicidade exploratória

Foram analisados perfis 1-D em linhas e colunas com:

```text
detrend linear
janela Hann
rFFT 1-D
```

Foram encontrados diversos picos, por exemplo em períodos da ordem de:

```text
~24 px
~45–100 px
~128 px
~167–241 px
~372–585 px
~819–1365 px
~1638 px
```

Os picos variam entre os perfis.

## 14.1. Achado

Existe estrutura espectral nos perfis do delta, mas não foi demonstrada periodicidade única e consistente que possa ser atribuída a tile, chunk ou overlap.

Sem a geometria correspondente da execução, a atribuição a artefatos de processamento permanece inconclusiva.

---

# 15. Drenagem externa

A análise de distância a drenagem independente não foi executada porque nenhum vetor externo de drenagem foi fornecido nesta etapa.

Nenhuma drenagem derivada do próprio SR ou do baseline foi utilizada como referência independente.

---

# 16. Síntese dos achados acumulados

## 16.1. O SR é diferente da interpolação B-spline

Mesmo removendo o artefato extremo de borda:

```text
MAE interior ≈ 1.062 m
RMSE interior ≈ 1.884 m
```

e aproximadamente:

```text
33.38% dos pixels diferem >1 m
17.37% diferem >2 m
3.31% diferem >5 m
```

Portanto, a diferença entre as superfícies é material.

## 16.2. O grande RMSE global era contaminado pela borda

A cauda extrema negativa estava confinada às duas últimas linhas.

Ao remover 2 pixels de borda:

```text
RMSE: 5.1403 m -> 1.8838 m
```

e os valores `delta < -50 m` desaparecem.

## 16.3. O padrão de delta zero está fortemente associado às áreas oceânicas codificadas como zero

A quase totalidade da grande população de `delta == 0` está associada aos pixels onde o MDT original é exatamente zero.

Dentro da classe `source_dem == 0`:

```text
99.547% dos pixels possuem delta == 0
```

A inspeção espacial sobre Bing Satellite confirma que, neste mosaico específico, essa classe corresponde predominantemente ao Oceano Atlântico. Assim, `source_dem == 0` é usado aqui como proxy de água/oceano, sem generalização para outros MDTs.

## 16.4. A magnitude da diferença está fortemente associada à complexidade do relevo

Os discriminantes mais fortes observados foram:

```text
declividade
rugosidade
presença de curvatura/formas de relevo
```

Áreas planas e pouco rugosas apresentam diferenças muito pequenas.

Áreas íngremes e rugosas apresentam diferenças grandes.

## 16.5. O sinal não está especialmente concentrado em fundos de vale

A posição topográfica baixa não apresentou diferenças maiores que as demais classes.

A classe exploratória `valley_like_context` apresentou diferenças menores que `other_terrain`.

Dentro de `relative_low`, a declividade foi o fator que separou de forma marcante áreas de delta pequeno e grande.

## 16.6. A distribuição permanece aproximadamente centrada

Fora da cauda de borda, as diferenças positivas e negativas mantêm comportamento aproximadamente equilibrado.

As médias de delta por diversas classes permanecem próximas de zero em comparação com as respectivas magnitudes absolutas.

Isso indica principalmente aumento de dispersão/diferença local, e não um deslocamento vertical uniforme de toda a superfície.

## 16.7. Existe estrutura espacial, mas a causa não foi isolada

O raster delta apresenta:

- organização espacial visível;
- anisotropia direcional mensurável;
- picos espectrais em perfis;
- forte associação com propriedades geomorfológicas.

Entretanto, não foi estabelecida causalidade entre esses padrões e:

- tiles;
- chunks;
- overlap;
- feathering;
- Sentinel;
- residual da rede;
- método de interpolação.

---


# 17. S01-I04 — Decomposição bilinear × residual efetivo × B-spline

## 17.1. Definições

```text
C = SR final
Q = baseline externo B-spline
B = base bilinear reconstruída

T = C - Q
I = B - Q
R = C - B

T = I + R
```

- `T`: diferença total SR × B-spline;
- `I`: diferença entre a base bilinear reconstruída e o B-spline;
- `R`: residual efetivo relativo à base reconstruída.

## 17.2. Reconstrução da base

A base `B` reutiliza diretamente `_read_preprocessed_fabdem_band`, chamado por `read_fabdem` em produção:

```text
fonte float32
× 0.01
arredondamento a duas casas antes do bilinear
validade transferida por nearest
```

A reconstrução foi classificada como:

```text
approximate
```

A equivalência histórica completa não foi demonstrada porque a grade fornecida difere da grade atual de produção e faltam geometria, máscaras, pesos e eventuais reparos/intermediários da execução original.

Portanto, `R` não é tratado como residual bruto comprovado da rede DeepDEM. A formulação correta é **residual efetivo relativo à base reconstruída aproximadamente**.

## 17.3. Métricas globais e interiores

Foram analisados:

```text
664,636,703 pixels globais
664,428,303 pixels em border=2
```

| Domínio | T: MAE / RMSE | I: MAE / RMSE | R: MAE / RMSE |
|---|---:|---:|---:|
| Global | 1.093361 / 5.140298 m | 0.214403 / 0.398497 m | 1.133872 / 5.171233 m |
| Border=2 | 1.061894 / 1.883848 m | 0.214404 / 0.398486 m | 1.102424 / 1.966667 m |

Sob a reconstrução atual, a diferença bilinear × B-spline é muito menor que o termo `R`.

## 17.4. Dominância

No interior:

```text
R dominante          = 67.6065%
I dominante          = 9.9820%
comparável            = 22.4114%
```

A dominância é numérica e condicionada à base aproximada.

## 17.5. Direção em relação ao baseline

```text
toward_baseline = 10.3749%
away_from_baseline = 67.1152%
unchanged = 22.5099%
```

A MAE muda de:

```text
|B-Q| = 0.214404 m
```

para:

```text
|C-Q| = 1.061894 m
```

Isso descreve afastamento do B-spline, não piora de acurácia.

## 17.6. Reforço e cancelamento

```text
reinforcing = 30.0813%
cancelling  = 43.1194%
```

Cancelamento de sinal não implica necessariamente aproximação ao baseline, pois `R` pode superar `I` e cruzar o B-spline.

## 17.7. Decomposição quadrática

```text
E[T²] = E[I²] + E[R²] + 2E[IR]
```

Resultado:

```text
3.548883 = 0.158791 + 3.867778 - 0.477687 m²
```

Razões diagnósticas:

```text
I²/T²    = 0.044744
R²/T²    = 1.089858
cross/T² = -0.134602
```

O termo cruzado negativo é compatível com cancelamento estatístico.

## 17.8. Correlações

```text
corr(I,T) = -0.106643
corr(R,T) = +0.979494
corr(I,R) = -0.304778

corr(|I|,|T|) = 0.394008
corr(|R|,|T|) = 0.973322
```

Sob a reconstrução adotada, `R` acompanha fortemente a estrutura de `T`.

## 17.9. Fechamento matemático

```text
max |T - (I + R)| = 4.44 × 10^-16 m
```

O fechamento é compatível com float64 e valida a decomposição algébrica, não a exatidão histórica de `B`.

## 17.10. Extremo negativo

```text
row = 22300
col = 15891
```

| Variável | Valor |
|---|---:|
| C | 304.502991 m |
| Q | 1557.439941 m |
| B | 1557.701416 m |
| I | +0.261475 m |
| R | -1253.198425 m |
| T | -1252.936951 m |

Sob `B` reconstruído, o extremo reside quase totalmente em `R`, sem provar que a saída bruta do DeepDEM seja sua causa.

## 17.11. Extremo positivo

```text
row = 19961
col = 24909
```

| Variável | Valor |
|---|---:|
| C | 74.985443 m |
| Q | 21.840000 m |
| B | 5.255181 m |
| I | -16.584819 m |
| R | +69.730262 m |
| T | +53.145443 m |

Nesse ponto, `I` e `R` têm sinais opostos; `R` supera `I` e cruza o baseline.

## 17.12. Duas últimas linhas

| Linha | Pixels | MAE T | MAE I | MAE R | abs T>50 | abs I>50 | abs R>50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 22299 | 29,803 | 128.851535 m | 0.129548 m | 128.851302 m | 22,346 | 0 | 22,345 |
| 22300 | 29,803 | 577.978766 m | 0.128669 m | 577.978892 m | 23,231 | 0 | 23,231 |

Os 45,577 pixels com `T < -50 m` são classificados como residual-dominant sob esta reconstrução.

O artefato não é explicado pela diferença bilinear × B-spline na base reconstruída, mas sua origem histórica exata permanece não atribuída.

## 17.13. Declividade

MAE de `R`:

```text
0–2°  = 0.050799 m
>=30° = 4.684070 m
```

MAE de `I`:

```text
0–2°  = 0.022683 m
>=30° = 0.578879 m
```

A forte associação com declividade permanece em `R`.

## 17.14. Rugosidade

```text
MAE R low          = 0.082699 m
MAE R intermediate = 0.829373 m
MAE R high         = 2.388571 m
```

## 17.15. Curvatura

```text
MAE R convex               = 1.559288 m
MAE R approximately_planar = 0.236807 m
MAE R concave              = 1.506421 m
```

Na classe planar:

```text
24.0614% possuem |R| > 0.1 m
```

## 17.16. Posição topográfica

```text
MAE R relative_low  = 1.053048 m
MAE R neutral       = 1.060263 m
MAE R relative_high = 1.304577 m
```

## 17.17. Classe combinada

```text
relative_low_slope_below_5    = 0.320189 m
relative_low_slope_at_least_5 = 1.651610 m
neutral                       = 1.060263 m
relative_high                 = 1.304577 m
```

A declividade continua sendo um discriminante forte dentro das posições baixas.

## 17.18. Valley-like

```text
MAE T = 0.771831 m
MAE I = 0.284576 m
MAE R = 0.811445 m

cancelling = 60.1986%
```

O comportamento é compatível com `R` menor e alto cancelamento. A maior modificação não está concentrada nessa classe.

## 17.19. Áreas oceânicas / source_dem == 0

Neste mosaico, `source_dem == 0` é interpretado como proxy de água/oceano.

No interior:

```text
R == 0 em 99.7184%
MAE R = 0.002028 m

|R| > 0.01 m = 0.246073%
|R| > 0.1 m  = 0.180987%
|R| > 1 m    = 0.048198%
```

Nas extensas áreas oceânicas, o produto final permanece praticamente igual à base reconstruída, compatível com preservação quase total do nível zero oceânico.

## 17.20. Achado central

Sob uma reconstrução aproximada da base bilinear:

- `R` domina numericamente a diferença total;
- `I` é muito menor que `T` e `R`;
- a associação com declividade, rugosidade e curvatura permanece em `R`;
- os extremos de borda aparecem em `R`, não em `I`;
- as áreas oceânicas codificadas como zero apresentam `R` praticamente nulo.

Entretanto:

```text
base_reconstruction = approximate
```

Logo, não há atribuição causal completa ao residual bruto do DeepDEM.

---


# 18. S01-I05 — Proveniência e sensibilidade da base bilinear B

## 18.1. Objetivo

A S01-I05 teve dois objetivos:

1. tentar recuperar ou comprovar a base bilinear histórica `B` efetivamente utilizada na execução que produziu o SR analisado;
2. caso a equivalência histórica não pudesse ser estabelecida, quantificar a robustez das conclusões da S01-I04 à incerteza em `B`.

A decomposição permanece:

```text
C = SR final
Q = baseline externo B-spline
B = base bilinear reconstruída

T = C - Q
I = B - Q
R = C - B

T = I + R
```

Para a análise de sensibilidade foi definido:

```text
B* = B + e
I* = I + e
R* = R - e
```

com:

```text
|e| <= epsilon
```

Os valores de `epsilon` representam **bounded base uncertainty**, isto é, envelopes adversariais limitados de incerteza métrica na base. Eles **não possuem interpretação probabilística** e não representam uma estimativa histórica do erro de `B`.

---

## 18.2. Busca forense da base histórica

Foram examinados:

```text
415 paths de raster
95 registros JSON/metadata
28 payloads TIFF com checksums confirmados
```

Foram encontrados tiles e caches históricos de saída, porém nenhuma base pré-inferência autenticada que pudesse ser vinculada inequivocamente à execução responsável pelo mosaico SR analisado.

A investigação não conseguiu provar simultaneamente:

- grid histórico exato;
- máscaras históricas;
- geometria de chunks;
- pesos/condições de feathering;
- transformação/montagem do mosaico;
- relação causal inequívoca entre artefatos intermediários e o produto final analisado.

Resultado final de proveniência:

```text
base_reconstruction = approximate
```

Consequentemente, `R = C - B` continua sendo descrito como **residual efetivo relativo à base reconstruída**, e não como contribuição isolada comprovada do DeepDEM.

---

## 18.3. Reprodução da S01-I04 no interior

No domínio `border=2`, a S01-I05 reproduziu os valores da S01-I04:

```text
MAE_R = 1.102424 m
MAE_I = 0.214404 m
```

O epsilon crítico conservador para garantir:

```text
MAE_R > MAE_I
```

é:

```text
interior:
epsilon < 0.444009902 m

global:
epsilon < 0.459734754 m
```

Entre os níveis discretos de epsilon testados, a garantia agregada alcança:

```text
epsilon = 0.25 m
```

e deixa de ser garantida em:

```text
epsilon = 0.50 m
```

---

## 18.4. Robustez da dominância por pixel

No interior:

| epsilon (m) | R garantido (count) | R garantido (%) | I garantido (%) | Não garantido (%) | MAE_R > MAE_I garantido |
|---:|---:|---:|---:|---:|:---:|
| 0.01 | 431,919,759 | 65.006225 | 8.595282 | 26.398493 | Sim |
| 0.05 | 390,624,885 | 58.791127 | 5.528451 | 35.680423 | Sim |
| 0.10 | 354,545,644 | 53.361009 | 3.531010 | 43.107982 | Sim |
| 0.25 | 275,335,449 | 41.439452 | 1.212946 | 57.347601 | Sim |
| 0.50 | 188,887,403 | 28.428561 | 0.285619 | 71.285820 | Não |
| 1.00 | 98,248,586 | 14.786936 | 0.023568 | 85.189496 | Não |
| 2.00 | 31,996,146 | 4.815590 | 0.000530 | 95.183880 | Não |
| 5.00 | 1,301,285 | 0.195850 | 0.000001054 | 99.804149 | Não |
| 10.00 | 15,158 | 0.002281 | 0 | 99.997719 | Não |
| 50.00 | 0 | 0 | 0 | 100 | Não |

`Não garantido` significa apenas que a classificação não pode ser provada para qualquer perturbação admissível dentro do envelope. Isso **não significa mudança observada**.

A conclusão agregada de que `R` é maior que `I` é, portanto, robusta a incerteza métrica adversarial de ordem decimétrica substancial, permanecendo matematicamente garantida até aproximadamente ±0.444 m no interior.

---

## 18.5. Robustez das associações geomorfológicas

Os limites estritos de epsilon obtidos para preservar relações em MAE de `R` foram:

| Associação | Limite estrito de epsilon | Maior epsilon testado garantido |
|---|---:|---:|
| Slope: ordenação das cinco classes | <0.223187313 m | 0.10 m |
| Slope: >=30° versus 0–2° | <2.316635454 m | 2.00 m |
| Roughness: high > intermediate > low | <0.373336914 m | 0.25 m |
| Convex > approximately_planar | <0.661240558 m | 0.50 m |
| Concave > approximately_planar | <0.634807012 m | 0.50 m |
| Convex > concave | <0.026433545 m | 0.01 m |
| Relative_high > neutral | <0.122157325 m | 0.10 m |
| Relative_high > relative_low | <0.125764632 m | 0.10 m |
| R menor em valley-like | <0.165050063 m | 0.10 m |

`neutral` versus `relative_low` não é garantido nem para:

```text
epsilon = 0.01 m
```

### Interpretação

A ordenação completa das cinco classes de declividade é sensível a envelopes maiores, porém o contraste entre terreno quase plano e terreno muito íngreme é extremamente robusto:

```text
MAE_R(>=30°) > MAE_R(0–2°)
```

permanece garantido para:

```text
epsilon < 2.316635454 m
```

Isso reforça que a forte associação entre magnitude de `R` e declividade não depende de pequenas discrepâncias métricas da reconstrução da base.

A ordenação `roughness high > intermediate > low` permanece robusta até:

```text
epsilon < 0.373336914 m
```

A diferença entre terreno curvo e aproximadamente planar também permanece robusta a envelopes superiores a meio metro.

---

## 18.6. Contexto valley-like

A conclusão de que `R` é menor em `valley_like_context` do que em `other_terrain` permanece garantida para:

```text
epsilon < 0.165050063 m
```

Entre os níveis testados, a garantia permanece em:

```text
epsilon = 0.10 m
```

A associação é real no diagnóstico atual, mas possui margem de robustez menor que o contraste de declividade extrema.

---

## 18.7. Áreas oceânicas / source_dem == 0

Neste mosaico específico, `source_dem == 0` continua sendo interpretado como proxy de água/oceano.

Resultados observados:

```text
R == 0 em 99.718413%
MAE_R = 0.002028408 m
```

Sob qualquer epsilon positivo, zero exato deixa de ser uma garantia matemática universal.

É necessário distinguir:

1. **incerteza métrica contínua**, representada por `B* = B + e`;
2. **incerteza estrutural**, como footprint, máscara, fill, repair ou montagem.

O envelope escalar da S01-I05 representa apenas o primeiro tipo.

Metadata de um tile histórico documenta a existência de mecanismos de máscara, feathering e repair, porém não estabelece vínculo causal suficiente para atribuir a esses mecanismos o artefato do mosaico analisado.

---

## 18.8. Extremo negativo principal

Na S01-I04:

```text
row = 22300
col = 15891

R = -1253.198425 m
```

Para tornar:

```text
R* = 0
```

seria necessário:

```text
e = -1253.198425 m
```

A correção mínima necessária em `B` para reduzir a magnitude foi:

| Objetivo | Correção mínima necessária |
|---|---:|
| `|R*| <= 50 m` | 1203.198425 m |
| `|R*| <= 10 m` | 1243.198425 m |
| `|R*| <= 1 m` | 1252.198425 m |
| `R* = 0` | 1253.198425 m |

### Achado

Uma pequena discrepância métrica contínua na reconstrução de `B` não pode explicar o extremo de aproximadamente -1253 m.

Para eliminá-lo seria necessária uma diferença local da ordem de quilômetros.

Isso não exclui um erro estrutural/categórico da execução histórica, pois esse tipo de falha não é representado por um envelope escalar pequeno.

---

## 18.9. Duas últimas linhas

Correção mínima necessária para reduzir:

```text
|R*| <= 50 m
```

| Linha | P50 | P95 | P99 | Máximo |
|---|---:|---:|---:|---:|
| 22299 | 103.469849 m | 196.783459 m | 216.498606 m | 229.571777 m |
| 22300 | 637.270081 m | 1057.706195 m | 1145.612407 m | 1203.198425 m |

Esses percentis foram calculados exatamente.

### Achado

A magnitude necessária para neutralizar o artefato em grande parte das duas últimas linhas é centenas de metros.

Assim, diferenças pequenas de escala, rounding, precisão numérica ou interpolação não explicam o fenômeno amplo.

Persistem como possibilidades não resolvidas apenas discrepâncias estruturais, por exemplo:

- footprint;
- máscara;
- fill;
- repair;
- geometria/montagem de chunks;
- condições históricas de feathering.

---

## 18.10. Variante historicamente plausível da base

Foi testada somente uma variante sustentada por evidência de código histórica:

```text
commit: 7d154d9
```

Variante:

```text
bilinear antes da escala
sem rounding
```

Diferença entre:

```text
B_variant - B_reference
```

no interior:

| Métrica | Valor |
|---|---:|
| MAE | 0.229215 m |
| RMSE | 0.468840 m |
| P95 abs | 0.967226 m |
| P99 abs | 1.927128 m |
| máximo abs | 22.973490 m |

A variante alterou materialmente o componente de interpolação:

```text
MAE_I: -44.35%
```

e também alterou `corr(I,T)`.

Entretanto:

```text
MAE_R: -2.84%
residual_dominant: 72.444371%
```

O extremo negativo permaneceu próximo de:

```text
-1253 m
```

### Achado

Uma diferença de reconstrução historicamente plausível consegue alterar de forma significativa `I`, mas não altera a conclusão agregada de que `R` domina numericamente a comparação.

As associações geomorfológicas completas dessa variante não foram recalculadas separadamente.

---

## 18.11. Validação de implementação

Validações concluídas:

```text
Ruff: passou
formatter: passou
mypy: passou
```

Testes:

```text
40 testes novos de base sensitivity
36 testes de decomposição
23 testes geomorfológicos
59 testes de diagnóstico SR
```

Suíte completa:

```text
462 passed
1 skipped
1 warning
```

O warning é uma depreciação preexistente.

A execução real utilizou OPENBLAS/OMP/MKL limitados a uma thread.

---

## 18.12. Achado central da S01-I05

A busca forense não recuperou uma base histórica exata:

```text
base_reconstruction = approximate
```

Portanto, `R` permanece um residual efetivo e não uma contribuição causal isolada comprovada do DeepDEM.

Entretanto, a S01-I05 demonstrou que:

- `MAE_R > MAE_I` permanece matematicamente garantido no interior para `epsilon < 0.444009902 m`;
- uma variante histórica plausível altera fortemente `I`, mas mantém `R` numericamente dominante;
- a forte associação entre `R` e declividade extrema é robusta a incertezas métricas superiores a 2 m;
- a ordenação por rugosidade também permanece robusta em escala decimétrica;
- pequenas discrepâncias métricas na base não conseguem explicar o artefato extremo das duas últimas linhas;
- apenas incertezas estruturais da execução histórica permanecem capazes de alterar qualitativamente essa interpretação da borda.

A S01-I05 não estabelece acurácia contra verdade de terreno e não remove a ressalva de proveniência da base.

---


# 19. S01-I06 — Replay controlado da inferência

## 19.1. Objetivo

A S01-I06 executou o checkpoint real e o pipeline atual em regiões de interesse pequenas e representativas, instrumentando de forma observacional os principais estágios internos da inferência.

O objetivo foi separar diretamente:

```text
o que a rede produz
        ↓
o que o pipeline aceita/aplica
        ↓
o que aparece no produto final
```

A execução foi classificada como:

```text
exact_current_pipeline_replay
```

Essa classificação significa que o experimento reutiliza o caminho real atual do pipeline.

Ela **não** significa:

```text
exact_historical_replay
```

A execução histórica responsável pelo mosaico anteriormente analisado continua sem reprodução autenticada.

---

## 19.2. Condições do replay

Foram executadas nove ROIs reais em CPU, usando:

```text
checkpoint real DeepDEM
device = CPU
seed = 42
MDT Fathom
source_dem_vertical_scale = 0.01
Sentinel-2 L2A real
Earth Search
período = 2026-08-01 a 2026-08-31
cloud <= 30%
```

O caminho atual utilizou:

```text
tiles de inferência = 128
overlap de inferência = 16
chunks produtivos = 10 arcmin
overlap de chunks = 45 arcsec
```

Máscaras, validação, feathering, rounding e exportação foram os do código atual.

O call graph real foi documentado antes da instrumentação em:

```text
docs/V1_1_S01_CONTROLLED_REPLAY.md
docs/V1_1_S01_HISTORICAL_DIVERGENCE.md
```

---

## 19.3. Integridade do checkpoint

Checkpoint:

```text
models/deepdem_model.ckpt
```

SHA-256:

```text
47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd
```

Foram confirmados:

```text
strict load
sem chaves ausentes
sem chaves inesperadas
arquitetura 7 → 1
```

A informação registrada no checkpoint permanece associada a:

```text
checkpoint reference = epoch=14-step=195.ckpt
training epochs = 15
step = 195
```

O checkpoint não foi alterado.

---

## 19.4. Ordem real dos sete canais

O tensor efetivamente entregue ao `forward` possui:

```text
shape = [1, 7, H, W]
dtype = float32
device = CPU
```

Ordem real:

```text
1. dem_base
2. red
3. green
4. blue
5. nir
6. ndvi
7. nodata_mask
```

O sétimo canal foi comprovado como máscara de validade do DEM.

Semântica:

```text
1 = DEM válido
0 = DEM inválido
```

Portanto, no pipeline atual, o canal 7 não é uma máscara específica de água e não é uma máscara de nuvem.

---

## 19.5. Saída bruta e correção efetivamente aplicada

A saída diretamente observada da rede é denominada:

```text
P_raw
```

A proveniência do treinamento não permite autenticar a unidade física intrínseca de `P_raw`.

O pipeline atual, entretanto, interpreta numericamente essa saída como uma correção altimétrica em metros.

A correção efetivamente propagada ao produto final é denominada:

```text
A_effective
```

As estatísticas de `P_raw` incluem observações repetidas provenientes dos halos/tiles de inferência.

As estatísticas de `A_effective` correspondem aos pixels finais válidos do produto.

---

## 19.6. Threshold de rejeição

A regra atual foi observada diretamente como:

```text
abs(P_candidate) > 50
```

Logo:

```text
+50 m = aceito
-50 m = aceito

abs(P_candidate) > 50 m = rejeitado
```

A rejeição ocorre após o merge dos tiles.

Quando uma candidata é rejeitada:

```text
correção aplicada = 0
```

Nenhum `P_raw` ou `P_candidate` válido das nove ROIs reais excedeu 50 m.

Portanto, não houve rejeição por threshold nessas execuções reais.

Uma saída bruta individual superior a 50 m poderia, em princípio, participar de uma média/merge que resultasse em `P_candidate <= 50 m`; essa condição não ocorreu nas ROIs analisadas.

---

## 19.7. ROIs executadas

Resumo das nove ROIs:

| ROI | MAE P_raw | MAE A_effective |
|---|---:|---:|
| ocean_core | 0.015602 m | 0.013083 m |
| flat_land | 0.015575 m | 0.013056 m |
| moderate_slope | 0.019408 m | 0.016847 m |
| steep_rough | 0.016456 m | 0.012908 m |
| valley_like | 0.015478 m | 0.012930 m |
| historical_positive_extreme | 0.015665 m | 0.013001 m |
| historical_south_edge_interior | 0.013756 m | 0.008813 m |
| historical_south_edge_boundary | 0.012957 m | 0.007586 m |
| multichunk_control | 0.018190 m | 0.015157 m |

Nas ROIs analisadas, tanto `P_raw` quanto `A_effective` apresentaram magnitude predominantemente **centimétrica**.

---

## 19.8. Oceano

A ROI `ocean_core` foi posicionada em região onde:

```text
source_dem == 0
```

e que, neste mosaico específico, corresponde ao Oceano Atlântico.

O replay atual entregou à rede:

```text
dem_base = 0
nodata_mask = 1
canais Sentinel com valores
```

Resultados:

```text
MAE P_raw       = 0.015602 m
MAE A_effective = 0.013083 m
MAE C_current   = 0.012613 m
```

Apenas:

```text
7.132985%
```

dos pixels de `C_current` ficaram exatamente em zero, por efeito do rounding.

### Achado

A rede produziu sinal pequeno, porém não zero, e esse sinal foi aplicado.

Não houve anulação oceânica por máscara nessa execução.

Esse comportamento é substancialmente diferente do resultado histórico:

```text
R == 0 em 99.718413%
```

na classe `source_dem == 0`.

Consequentemente, o mecanismo responsável pela preservação quase total do zero oceânico na execução histórica permanece desconhecido.

---

## 19.9. Relação com complexidade do terreno

Resultados principais:

```text
flat_land:
MAE P_raw       = 0.015575 m
MAE A_effective = 0.013056 m

moderate_slope:
MAE P_raw       = 0.019408 m
MAE A_effective = 0.016847 m

steep_rough:
MAE P_raw       = 0.016456 m
MAE A_effective = 0.012908 m
```

A rugosidade média das três ROIs cresceu aproximadamente:

```text
0.532579
→ 7.986692
→ 38.217780 m
```

Apesar disso, a amplitude do sinal da rede e da correção aplicada **não cresceu monotonicamente** entre `flat_land`, `moderate_slope` e `steep_rough`.

### Achado

Nas ROIs atuais, o comportamento é inconsistente com a forte relação monotônica histórica entre magnitude de `R` e slope/roughness.

Esse resultado é restrito às ROIs e não constitui estatística global do comportamento atual do modelo.

---

## 19.10. Contexto valley-like

Na ROI `valley_like`:

```text
MAE P_raw       = 0.015478 m
MAE A_effective = 0.012930 m
```

A magnitude permanece na mesma ordem centimétrica das demais ROIs atuais.

A ROI contém aproximadamente:

```text
22.768%
```

de pixels classificados como `valley_like_context` na grade atual.

Esse resultado não constitui conclusão sobre qualidade hidrológica.

---

## 19.11. Extremo positivo histórico

Âncora histórica:

```text
row = 19961
col = 24909
```

Na S01-I04:

```text
T ≈ +53.145443 m
R ≈ +69.730262 m
```

sob a base aproximada.

No replay atual:

```text
P_candidate na âncora = +0.005876308 m
base                  = 0 m
produto final         ≈ 0.01 m
```

O maior valor bruto positivo observado nessa ROI foi:

```text
+0.163418502 m
```

Nenhuma saída válida excedeu +50 m.

### Achado

O extremo positivo histórico não foi reproduzido.

O comportamento atual do checkpoint/pipeline nesse local apresenta magnitude várias ordens de grandeza inferior ao termo efetivo reconstruído historicamente.

A ausência de reprodução não identifica a causa do evento histórico.

---

## 19.12. Extremo histórico da borda sul

Âncora histórica:

```text
row = 22300
col = 15891
```

Na S01-I04:

```text
T ≈ -1252.936951 m
R ≈ -1253.198425 m
```

sob a base aproximada.

No replay atual do controle de borda:

```text
B_current    = 1557.780883789 m
P_candidate  = -0.046963586 m
U            = 1557.733920203 m
C_current    = 1557.729980469 m
```

Nenhum colapso de centenas ou milhares de metros foi reproduzido.

A âncora está aproximadamente:

```text
11.584261 unidades
```

acima do limite do source utilizado no replay.

O recorte da ROI solicitada como controle interior excluiu a própria âncora da saída final.

Assim, o experimento não conseguiu isolar completamente:

```text
mesma âncora como interior
versus
mesma âncora como borda
```

O controle de borda utilizado também diferiu aproximadamente:

```text
-7.628284 unidades
```

do limite solicitado.

Nos:

```text
33,282 pixels comuns
```

a base e as máscaras foram idênticas.

A primeira divergência observada ocorreu em:

```text
P_candidate / A_local
```

com diferença máxima de:

```text
0.129210405 m
```

e diferença final máxima de:

```text
0.130004883 m
```

### Achado

O pipeline atual não reproduziu o colapso histórico da borda sul.

Entretanto, o contraste interior-versus-borda exatamente na mesma âncora histórica permanece incompleto.

A ausência de reprodução não prova que o mecanismo histórico nunca tenha ocorrido.

---

## 19.13. Controle multichunk e feathering

A ROI `multichunk_control` preservou uma janela nativa de:

```text
624 × 80
```

e acionou:

```text
2 chunks produtivos
```

A grade final teve:

```text
2006 × 258
```

Foram observados:

```text
71,703 pixels com overlap
2,263 pixels sem contribuição/output-invalid
0 pixels reparados por DEM de referência
```

A soma dos pesos coincidiu com o comportamento produtivo.

A identidade correta separa:

```text
base ponderada
correção ponderada
quantização local
acumulação float32
```

O fechamento expandido foi exato em:

```text
515,285 pixels válidos
```

Diferença máxima:

```text
A_effective - blend_model_only
= 0.005080388 m
```

Erro máximo da acumulação float32 contra o blend equivalente em float64:

```text
0.000091553 m
```

### Achado

O feathering observado fecha matematicamente com o caminho produtivo.

A diferença entre `A_effective` e um blend exclusivamente model-only é milimétrica e explicada pela composição/quantização efetivamente implementada.

---

## 19.14. Fechamento da composição

Todos os fechamentos locais, finais e multichunk expandidos apresentaram:

```text
max closure error  = 0
mean closure error = 0
RMSE closure error = 0
```

em float64, segundo as identidades corretas do caminho real.

Isso demonstra consistência interna entre:

```text
base
saída/correção aceita
composição
feathering
produto final
```

para as execuções controladas.

---

## 19.15. Rounding e quantização

O maior efeito de quantização observado foi:

```text
max |Q_round| = 0.005058098 m
```

O resultado é compatível com arredondamento a duas casas seguido de exportação `float32`.

Portanto, o rounding final é da ordem de milímetros e não explica diferenças históricas de dezenas, centenas ou milhares de metros.

---

## 19.16. Determinismo do forward

Foram realizados:

```text
27 captured_tensor_replays
```

para as ROIs:

```text
ocean_core
flat_land
steep_rough
```

Todos reproduziram `P_raw` exatamente:

```text
max_abs_difference = 0
```

Nas condições testadas:

```text
checkpoint fixo
model.eval()
CPU
mesmo tensor
mesmo caminho do modelo
```

o forward foi determinístico.

---

## 19.17. Neutralidade da instrumentação

A instrumentação foi adicionada aos módulos produtivos apenas por observer opcional.

Os módulos instrumentados foram:

```text
src/dtm_sr/application/workers/real_pipeline_execution.py
src/dtm_sr/infrastructure/raster/chunked_executor.py
```

O observer possui comportamento inerte quando ausente.

Foi utilizada uma fixture congelada pré-instrumentação:

```text
tests/fixtures/controlled_replay_pre_observer.py
```

A inferência real executada:

```text
sem observer
versus
com observer
```

produziu pixels e bytes exportados idênticos.

### Achado

Não foi detectada alteração semântica do pipeline causada pela instrumentação da S01-I06.

---

## 19.18. Falha de serialização e recuperação dos relatórios

Após a conclusão das capturas, ocorreu uma falha de serialização NumPy somente na emissão do relatório raiz.

A finalização dos relatórios reutilizou os estágios já capturados e autenticados.

Não foram repetidos:

```text
aquisição Sentinel
forward do modelo
inferência
```

e não foram sobrescritos tensors ou TIFFs diagnósticos existentes.

A proveniência da execução e da finalização foi registrada separadamente.

---

## 19.19. Validação

Validações concluídas:

```text
Ruff: passou
formatter: passou
mypy: passou
```

Suites específicas:

```text
controlled replay diagnostics = 50 passed
base sensitivity             = 40 passed
decomposition                = 36 passed
geomorphic                   = 23 passed
SR diagnostics               = 59 passed
```

Suíte completa:

```text
512 passed
1 skipped
1 warning preexistente
```

O skip corresponde a smoke manual opt-in.

---

## 19.20. Comparação entre o regime histórico e o replay atual

Na análise histórica do interior:

```text
MAE R ≈ 1.102424 m
```

Nas nove ROIs do replay atual:

```text
MAE A_effective ≈ 0.007586–0.016847 m
```

Também foram observadas as seguintes divergências:

| Fenômeno | Histórico | Replay atual |
|---|---|---|
| magnitude típica de correção | ordem métrica no `R` reconstruído | ordem centimétrica nas ROIs |
| extremo positivo | `R ≈ +69.73 m` | candidata ≈ `+0.005876 m` na âncora |
| extremo sul | `R ≈ -1253.20 m` | candidata ≈ `-0.046964 m` |
| oceano | `R==0` em 99.718413% | sinal pequeno aplicado; 7.132985% do final exatamente zero |
| associação com relevo | forte crescimento com slope/roughness | não monotônica nas ROIs atuais |

Além disso, no pipeline atual:

```text
abs(P_candidate) > 50 m
→ rejeição
→ correção aplicada = 0
```

Portanto, correções candidatas como:

```text
+69.7 m
-1253 m
```

não atravessariam diretamente o caminho atual como correção aplicada.

### Interpretação

Os grandes termos históricos não são compatíveis com uma simples saída extrema do checkpoint passando intacta pela lógica atual.

Esse resultado não identifica qual componente histórico divergiu.

Permanecem como classes de diferença ainda não atribuídas:

```text
versão de código
preprocessing
escala dos canais
aquisição Sentinel
máscaras
near-zero handling
grid/extent
fill/repair
chunking
feathering
montagem/export
```

Nenhuma dessas classes é declarada causa comprovada na S01-I06.

---

## 19.21. Achado central

A S01-I06 comprovou, para o pipeline atual, que:

- a entrada real possui sete canais na ordem `dem_base, red, green, blue, nir, ndvi, nodata_mask`;
- o canal 7 representa validade do DEM, não água;
- a rede produz sinal bruto pequeno e não zero nas ROIs analisadas;
- a correção aplicada permanece predominantemente centimétrica;
- nenhum bruto/candidato válido excedeu 50 m nas ROIs;
- o oceano atual não é zerado por uma máscara de água;
- a forte tendência histórica com slope/roughness não foi reproduzida nas ROIs atuais;
- o extremo positivo histórico não foi reproduzido;
- o colapso da borda sul não foi reproduzido;
- o feathering multichunk fecha com a lógica produtiva;
- os fechamentos de composição são exatos nas identidades observadas;
- o rounding contribui no máximo com aproximadamente 5 mm;
- o forward é determinístico para os tensors capturados;
- a instrumentação não altera o produto final.

A principal conclusão científica é:

> O mosaico histórico e o replay atual exibem regimes de comportamento substancialmente diferentes. Os fenômenos históricos observados nas S01-I03/I04/I05 não podem ser atribuídos diretamente ao comportamento observado do DeepDEM no pipeline atual.

---

## 19.22. Limitações específicas

1. O replay atual não é reconstrução histórica da execução que gerou o mosaico analisado.
2. A base histórica continua classificada como `approximate`.
3. Sentinel, grids, chunks, máscaras, feathering e montagem históricos não foram autenticados integralmente.
4. Nove ROIs não constituem uma estatística global do comportamento atual do modelo.
5. A unidade física intrínseca do `P_raw` permanece não autenticada a partir do treinamento.
6. A ausência de reprodução dos extremos não prova que eles nunca tenham ocorrido.
7. O controle interior da âncora sul não conteve a própria âncora e não isolou completamente interior-versus-borda no mesmo pixel.
8. O B-spline externo não é verdade de terreno.
9. Não há conclusão de acurácia altimétrica contra uma referência independente.
10. Não há conclusão de qualidade hidrológica.
11. A origem da preservação histórica quase total dos zeros oceânicos permanece desconhecida.
12. A origem da divergência entre o regime histórico métrico e o regime atual centimétrico permanece não atribuída.

---


# 20. S01-I07 — Localização da divergência histórico × pipeline atual

## 20.1. Objetivo

A S01-I07 teve como objetivo localizar o primeiro ponto causal de divergência entre:

```text
pipeline histórico recuperável
versus
pipeline atual
```

A investigação partiu explicitamente do resultado da S01-I06:

```text
exact_current_pipeline_replay
```

Isto é, a S01-I06 comprovou o comportamento do pipeline atual, mas não autenticou a execução histórica responsável pelo mosaico anteriormente analisado.

A S01-I07, portanto, não teve como objetivo repetir o replay atual nem introduzir correções. O foco foi comparar as evidências históricas recuperáveis com o caminho atual e delimitar onde a equivalência deixa de ser demonstrável.

---

## 20.2. Primeira divergência comprovada

A comparação notebook × pipeline atual mostrou que a equivalência já se rompe na etapa de:

```text
aquisição / preparação do MDT
```

Portanto, a primeira divergência autenticada não ocorre somente no pós-processamento ou na composição final.

O notebook histórico recuperável e o pipeline atual não demonstram o mesmo contrato completo de preparação da entrada altimétrica.

### Achado

A cadeia histórica exata de preparação do MDT que alimentou o checkpoint e/ou a execução responsável pelo mosaico analisado permanece não autenticada.

Assim, não é válido assumir que a base/tensor histórico de entrada seja equivalente ao produzido atualmente.

---

## 20.3. Semântica do sétimo canal

Foi confirmada uma divergência de polaridade no canal 7.

No notebook histórico recuperável:

```text
canal 7:
1 = NoData
0 = dado válido
```

No pipeline atual:

```text
canal 7:
1 = DEM válido
0 = DEM inválido
```

Logo:

```text
notebook = NoData=1
atual    = válido=1
```

A semântica é invertida.

Essa diferença é factual e relevante para a reconstrução do contrato científico do modelo.

Entretanto, uma diferença documental/estrutural não foi tratada automaticamente como causa do gap histórico.

---

## 20.4. Teste causal da inversão da máscara

A hipótese de que a inversão do canal 7 seria suficiente para explicar a divergência entre o regime histórico e o replay atual foi testada nas nove ROIs da S01-I06.

O teste comparou o comportamento atual com a polaridade do canal 7 invertida segundo a convenção observada no notebook.

### Resultado

A inversão do canal 7:

```text
não recuperou o regime histórico
```

e foi insuficiente para explicar:

```text
- a diferença de ordem métrica observada historicamente;
- a preservação histórica quase total do zero oceânico;
- o extremo positivo histórico;
- o colapso da borda sul;
- a forte associação histórica entre magnitude de R e complexidade do relevo.
```

### Achado

A polaridade do sétimo canal é uma divergência real entre notebook e pipeline atual, mas não constitui explicação causal suficiente para o gap observado.

Portanto, não há base científica para promover isoladamente essa inversão a correção do pipeline.

---

## 20.5. Escala espectral

Também foram investigadas diferenças entre notebook e pipeline atual relacionadas à escala dos canais espectrais.

Os contrastes recuperáveis de escala foram submetidos a teste de sensibilidade/causalidade nas ROIs controladas.

### Resultado

As diferenças de escala espectral testadas não reproduziram o regime histórico.

### Achado

A escala espectral, dentro das variantes historicamente sustentadas e efetivamente testadas, é insuficiente para explicar o gap entre o comportamento histórico e o atual.

Isso não demonstra que toda e qualquer configuração histórica de canais espectrais seja irrelevante; demonstra apenas que as variantes autenticáveis testadas não explicam a diferença observada.

---

## 20.6. Interpolação e preparação espacial

Diferenças de interpolação e preparação espacial recuperáveis entre notebook e pipeline atual também foram avaliadas.

### Resultado

As variantes testadas alteram numericamente a entrada/base, mas não recuperam o regime histórico de correções métricas/extremas.

### Achado

Os contrastes de interpolação testados são insuficientes para explicar a divergência histórica.

Esse resultado é consistente com a S01-I05, que já havia demonstrado que pequenas diferenças métricas de reconstrução/interpolação não explicam o artefato extremo da borda.

---

## 20.7. Estado causal das hipóteses testadas

Ao final da S01-I07:

| Hipótese / diferença | Estado factual | Suficiente para explicar o gap histórico? |
|---|---|---|
| preparação/aquisição do MDT difere | comprovada | causa exata ainda não autenticada |
| polaridade do canal 7 difere | comprovada | não |
| escala espectral difere | comprovada/parcialmente recuperável | não nas variantes testadas |
| interpolação/preparação espacial difere | comprovada/parcialmente recuperável | não nas variantes testadas |
| checkpoint atual estruturalmente inválido | não suportada | não |
| forward atual não determinístico | refutada pela S01-I06 | não |
| rounding final | quantificado | não |
| feathering atual | fecha matematicamente | não demonstrado como causa |

---

## 20.8. Delimitação do intervalo de divergência

A S01-I07 conseguiu reduzir o espaço causal.

A divergência entre histórico e atual ocorre, no mínimo, em algum ponto da cadeia que inclui:

```text
aquisição/preparação histórica do MDT
        ↓
composição/semântica histórica dos canais
        ↓
pré-processamento histórico
        ↓
entrada efetivamente entregue ao checkpoint
```

As divergências autenticadas posteriormente testadas — isoladamente — não recuperam o regime histórico.

Portanto, a causa exata pode envolver:

```text
- fonte/versão específica do MDT histórico;
- transformação altimétrica anterior à inferência;
- fill ou tratamento de NoData/zero;
- composição conjunta dos canais;
- normalização não recuperada;
- artefato intermediário não preservado;
- combinação de múltiplas diferenças, e não uma única alteração isolada.
```

Não há evidência suficiente para selecionar uma dessas possibilidades como causa comprovada.

---

## 20.9. Evidências históricas faltantes

Para autenticar a causa histórica exata, permanecem necessárias evidências como:

```text
- raster MDT pré-inferência efetivamente utilizado;
- tensor ou canais intermediários persistidos;
- script/configuração exatos da execução histórica;
- versão completa do notebook/código associada ao checkpoint;
- normalizações e transforms efetivamente executados;
- versão das dependências relevantes;
- metadados que vinculem inequivocamente os intermediários ao mosaico SR analisado.
```

Sem essas evidências, a reconstrução histórica completa não pode ser promovida de hipótese para fato.

---

## 20.10. Conclusão da S01-I07

A S01-I07 demonstrou que:

- notebook e pipeline atual já divergem na aquisição/preparação do MDT;
- o canal 7 possui polaridade semântica invertida entre notebook e pipeline atual;
- a inversão do canal 7, testada nas nove ROIs, é insuficiente para explicar o gap;
- os contrastes testados de escala espectral também são insuficientes;
- os contrastes testados de interpolação também são insuficientes;
- nenhuma das divergências autenticadas e isoladamente testadas recupera o regime histórico;
- a causa histórica exata permanece não autenticada;
- o intervalo causal foi reduzido para a cadeia histórica de aquisição/preparação/pré-processamento anterior ou imediatamente adjacente à entrada efetiva do modelo.

A conclusão científica correta é:

> Existem divergências reais e comprovadas entre o material histórico recuperável e o pipeline atual, mas nenhuma das diferenças autenticadas e testadas isoladamente explica o gap histórico. A causa exata permanece não autenticada e deve ser tratada como limitação de proveniência, não como motivo para introduzir uma correção especulativa.

Durante a S01-I07 foram preservados:

```text
S01-I06
checkpoint
main
v1.0.0
```

Nenhuma correção funcional foi introduzida.

Não houve commit nem push durante a investigação.

---


# 21. S01-I08 — Autenticação da linhagem histórica do pré-processamento

## 21.1. Objetivo

A S01-I08 realizou a investigação final de proveniência sobre a linhagem histórica associada ao treinamento/checkpoint e à execução que produziu o mosaico histórico `C_hist`.

A investigação procurou determinar se o corpus disponível permitia autenticar, de forma defensável:

```text
dados históricos
    ↓
pré-processamento
    ↓
input / target / tensor X
    ↓
checkpoint / job
    ↓
inferência
    ↓
composição / tiles / chunks
    ↓
montagem
    ↓
C_hist
```

A etapa foi limitada à recuperação e autenticação de evidência existente. Não foram executados novos forwards, variantes especulativas, treinamento, fine-tuning ou alterações produtivas.

---

## 21.2. Classificação final

O resultado da investigação foi:

```text
historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE
```

Essa classificação significa que o corpus acessível não contém evidência suficiente para reconstruir e vincular, de ponta a ponta, a cadeia histórica efetivamente executada.

Ela não significa que os artefatos históricos nunca tenham existido. Significa apenas que eles não foram recuperados ou não puderam ser autenticados a partir das evidências disponíveis nesta investigação.

---

## 21.3. Gate da forense histórica

O gate final foi:

```text
HISTORICAL_FORENSICS_GATE = PASS
```

O `PASS` indica que:

- os riscos grosseiros de incompatibilidade de contrato foram investigados;
- as divergências recuperáveis foram documentadas nas S01-I06 e S01-I07;
- a proveniência restante foi delimitada;
- o corpus disponível foi esgotado para os objetivos definidos;
- não foi encontrada nova evidência histórica concreta que exija outro teste causal obrigatório.

Portanto, não há teste histórico adicional obrigatório derivado da evidência disponível.

---

## 21.4. Cópias locais e ZIPs

As cópias locais e arquivos compactados examinados repetem essencialmente:

```text
notebook
checkpoint / pesos
```

e não acrescentam os artefatos necessários para autenticar a linhagem de treinamento ou a execução histórica.

Não foram recuperados, de forma autenticável:

```text
dados de treinamento originais
targets originais
input.tif histórico autenticado
target.tif histórico autenticado
tensor X original
batches pós-DataLoader
logs completos de treinamento
artefatos intermediários suficientes da execução produtora de C_hist
```

Consequentemente, a existência de cópias repetidas do notebook e dos pesos não fecha a relação:

```text
notebook escrito
    ↓
dados realmente usados
    ↓
preprocessing realmente executado
    ↓
checkpoint produzido
```

---

## 21.5. Linhagem do treinamento

A S01-I08 não recuperou dados, targets, batches ou tensors históricos capazes de autenticar o contrato efetivamente utilizado no treinamento.

Permanece possível comprovar estruturalmente o checkpoint e compará-lo ao notebook preservado, conforme as etapas anteriores.

Entretanto, não foi possível autenticar uma cadeia contínua do tipo:

```text
dataset histórico
    ↓
input / target históricos
    ↓
DataLoader / transforms efetivos
    ↓
tensor entregue ao modelo
    ↓
checkpoint epoch=14-step=195
```

### Achado

A compatibilidade estrutural e documental existente não deve ser promovida a prova de identidade do pipeline de treinamento.

O notebook preservado continua sendo evidência documental relevante, mas não foi autenticado como registro completo da execução que gerou os pesos.

---

## 21.6. Linhagem do produto histórico C_hist

Foram examinados artefatos, caches, metadados e relações de jobs disponíveis.

Alguns vínculos locais:

```text
job → tile
```

puderam ser autenticados.

Esses vínculos comprovam relações parciais entre determinados jobs e tiles preservados, mas nenhum conjunto de evidências disponível fecha a cadeia:

```text
job
    ↓
tiles/chunks
    ↓
mosaico intermediário
    ↓
warp / reprojeção / recorte / fill
    ↓
C_hist
```

### Achado

Não foi autenticada a montagem que produziu o mosaico histórico utilizado nas análises S01-I03–I07.

Assim, os jobs/tiles preservados não podem ser declarados como a cadeia causal completa de `C_hist`.

---

## 21.7. Diferença de grid

Permanece comprovado que o produto histórico e o pipeline atual utilizam geometrias distintas.

O mosaico histórico analisado possui:

```text
width  = 29803
height = 22301
CRS    = EPSG:3857
pixel size ≈ 11.205882
```

enquanto a grade atual de produção utiliza passo nominal de:

```text
10 unidades
```

A S01-I08 não recuperou a etapa autenticada de montagem/reprojeção capaz de explicar exatamente essa transformação.

### Achado

A diferença de grid permanece uma propriedade factual dos produtos. Não há evidência suficiente para localizar sua origem exclusivamente na inferência, no mosaico, em um warp posterior, em um recorte ou em outra transformação externa.

---

## 21.8. Tensor histórico X

Nenhum tensor histórico autenticado foi recuperado.

Portanto, não foi possível definir:

```text
X_hist_authenticated
```

e, consequentemente, não foi realizada uma comparação direta:

```text
X_hist_authenticated
versus
X_current
```

canal a canal.

Os contrafactuais executados na S01-I07 permanecem corretamente classificados como testes causais sobre o pipeline atual e não como reconstruções do tensor histórico.

---

## 21.9. Forward histórico pareado

Como não foi recuperado um `X_hist_authenticated`, o forward pareado previsto condicionalmente para esta etapa não foi executado.

Não houve novo:

```text
forward
replay
variante de canal
variante de escala
variante de interpolação
treinamento
fine-tuning
```

### Achado

Essa ausência de execução é deliberada. Executar novos forwards sem input histórico autenticado produziria novos contrafactuais, não evidência adicional de proveniência.

---

## 21.10. Eventos diagnósticos históricos

Os eventos principais permaneceram:

```text
ocean_core
historical_positive_extreme
historical_south_edge_boundary
```

Sem intermediários históricos autenticados e vinculados a `C_hist`, não foi possível localizar de forma causal e definitiva:

- onde ocorreu a preservação histórica quase total do zero oceânico;
- se o extremo positivo nasceu em `P_raw`, na composição ou depois dela;
- em qual estágio surgiu o colapso da borda sul.

As conclusões anteriores permanecem válidas:

- o pipeline atual não reproduz esses fenômenos;
- as divergências testadas na S01-I07 são insuficientes;
- a origem histórica exata não pode ser reconstruída com o corpus disponível.

---

## 21.11. Menor intervalo causal remanescente

Ao final da S01-I08, o menor intervalo defensável permanece:

```text
inputs/configuração histórica efetiva
    ↓
preparação MDT/Sentinel
    ↓
tensor X histórico
    ↓
execução efetiva do checkpoint
    ↓
composição/validade/tiles/chunks/repair
    ↓
montagem/reprojeção externa
    ↓
C_hist persistido
```

A S01-I08 não encontrou evidência suficiente para subdividir esse intervalo de forma causal sem especulação.

---

## 21.12. Evidência ausente determinante

A classificação `NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE` decorre principalmente da ausência de peças capazes de fechar a cadeia histórica, incluindo:

```text
- dados de treinamento originais autenticados;
- targets originais autenticados;
- input/tensor X histórico autenticado;
- batches efetivamente entregues ao modelo;
- logs de treinamento vinculáveis ao checkpoint;
- lineage metadata suficiente para ligar notebook/dataset/run/checkpoint;
- input/base/Sentinel/forward do job produtor de C_hist;
- cadeia autenticada de tiles/chunks até C_hist;
- manifesto/comando de montagem, warp ou reprojeção final vinculado por hash.
```

Sem esses elementos, qualquer reconstrução adicional dependeria de hipótese não verificável.

---

## 21.13. Preservação e neutralidade

Durante a S01-I08 foram preservados:

```text
checkpoint
S01-I06
S01-I07
main
v1.0.0
```

Não houve alteração de código produtivo.

Não foram executadas novas variantes de inferência.

Não houve commit nem push durante a investigação.

Foi criado um script de inspeção dedicado:

```text
scripts/inspect_historical_lineage.py
```

e um manifesto diagnóstico:

```text
outputs/diagnostics/S01-I08-historical-lineage/evidence_manifest.json
```

O manifesto pertence aos outputs de diagnóstico e não constitui novo input histórico.

---

## 21.14. Achado central da S01-I08

A conclusão final é:

> A linhagem histórica completa não pode ser recuperada a partir da evidência atualmente disponível. As cópias locais preservam notebook e pesos, mas não os dados, targets, tensors, logs ou intermediários necessários para autenticar a execução histórica. Vínculos parciais entre jobs e tiles existem, porém não fecham a montagem de `C_hist`.

Consequentemente:

```text
historical_lineage = NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE
HISTORICAL_FORENSICS_GATE = PASS
```

A ausência de proveniência restante passa a ser uma limitação documentada do corpus, e não uma justificativa para continuar gerando hipóteses históricas.

---

## 21.15. Encerramento da S01

Com a S01-I08, a investigação forense do corpus histórico disponível é encerrada.

O conjunto S01 estabeleceu, em síntese:

- o contrato atual de inferência foi auditado;
- o checkpoint foi estruturalmente validado;
- a diferença SR × baseline externo foi caracterizada quantitativa e espacialmente;
- o artefato extremo de borda foi isolado;
- associações geomorfológicas foram quantificadas;
- a decomposição `T = I + R` foi analisada sob base aproximada;
- a sensibilidade à incerteza da base foi quantificada;
- o pipeline atual foi reproduzido de forma controlada;
- o regime atual mostrou correções predominantemente centimétricas;
- o regime histórico não foi reproduzido;
- divergências históricas recuperáveis foram testadas causalmente e se mostraram insuficientes;
- a linhagem histórica restante não pôde ser autenticada com o corpus disponível;
- não existe teste histórico adicional obrigatório sustentado por nova evidência concreta.

A S01 termina, portanto, com a forense histórica formalmente encerrada.

---

# 22. Limitações científicas atuais

Os resultados deste documento devem ser interpretados sob as seguintes limitações:

1. Não há referência altimétrica independente de alta resolução; portanto não há conclusão de acurácia contra o terreno real.
2. A comparação principal é SR final × interpolação externa B-spline.
3. As associações geomorfológicas são descritivas, não experimentos causais controlados.
4. O MDT original tem resolução mais grosseira que o SR; os atributos geomorfológicos refletem essa resolução de origem.
5. Neste mosaico Fathom específico, `source_dem == 0` é usado como proxy de água/oceano com base na coincidência espacial observada com o Oceano Atlântico; essa interpretação não é generalizada para outros MDTs.
6. A classe `valley_like_context` é exploratória e não equivale a rede de drenagem.
7. Não foi fornecida drenagem vetorial independente.
8. A geometria exata de processamento não foi vinculada ao diagnóstico; portanto os padrões não foram atribuídos a seams.
9. Os percentis são estimados por amostragem quando a população excede a capacidade configurada; contagens e momentos principais usam os pixels elegíveis completos em float64.
10. O raster espacial `sr_minus_baseline.tif` é float32 e serve para visualização; as métricas quantitativas foram calculadas diretamente de SR e baseline.
11. A reconstrução de `B` na S01-I04 é classificada como `approximate`.
12. `R = C - B` não deve ser interpretado como residual bruto comprovado do DeepDEM.
13. O fechamento algébrico não valida a proveniência histórica da base.
14. O B-spline externo não é verdade de terreno independente.
15. Os epsilons da S01-I05 são envelopes condicionais de `bounded base uncertainty`, não estimativas probabilísticas nem limites históricos medidos para o erro de `B`.
16. A análise escalar `B* = B + e` não representa adequadamente erros estruturais de footprint, máscara, fill, repair, chunking, feathering ou montagem.
17. A variante histórica `7d154d9` foi a única variante empiricamente testada nesta etapa; suas associações geomorfológicas completas não foram recalculadas separadamente.
18. Nenhuma base pré-inferência histórica foi autenticada e vinculada inequivocamente ao mosaico SR analisado.
19. O replay S01-I06 comprova o comportamento do pipeline atual, não o da execução histórica.
20. As nove ROIs da S01-I06 não constituem uma amostra estatística global.
21. A unidade física intrínseca de `P_raw` permanece não autenticada a partir da proveniência do treinamento, ainda que o pipeline atual a trate numericamente como metros.
22. O contraste interior-versus-borda na mesma âncora histórica sul não foi completamente realizado porque a âncora ficou fora do recorte interior.
23. A ausência de reprodução dos extremos históricos no replay atual não prova que esses artefatos nunca tenham ocorrido.
24. O mecanismo histórico responsável pela preservação quase total do zero oceânico permanece desconhecido.
25. A divergência entre o regime histórico de diferenças métricas e o regime atual de correções centimétricas ainda não foi atribuída a um componente específico.

26. A S01-I07 comprovou divergências entre notebook e pipeline atual, mas não autenticou a cadeia histórica completa que produziu o mosaico SR analisado.
27. A polaridade invertida do canal 7 é uma diferença factual, porém seu teste causal nas nove ROIs foi insuficiente para explicar o gap histórico.
28. As variantes de escala espectral e interpolação testadas não explicam o gap, mas isso não equivale a provar que toda configuração histórica não recuperada seja irrelevante.
29. A origem exata do MDT pré-inferência histórico e seus transforms permanecem não autenticados.
30. A ausência de artefatos intermediários historicamente vinculados impede autenticar o tensor exato que alimentou o checkpoint na execução histórica.

31. A S01-I08 não recuperou dados, targets, batches ou tensors históricos autenticados capazes de fechar a linhagem de treinamento.
32. As cópias locais/ZIP examinadas repetem notebook e pesos, mas não acrescentam os artefatos necessários para provar a execução histórica.
33. Alguns vínculos `job → tile` foram autenticados, porém nenhuma cadeia disponível fecha `job → montagem → C_hist`.
34. A origem exata da diferença de grid do `C_hist` permanece não autenticada.
35. Como não existe `X_hist_authenticated`, não foi executado forward histórico pareado na S01-I08.
36. A classificação final da linhagem histórica é `NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE`; essa limitação deve ser preservada em interpretações futuras dos resultados históricos.



---

# 23. Estado das etapas documentadas

| Etapa | Estado | Resultado principal |
|---|---|---|
| S01-I01 | concluída | contrato de produção DeepDEM auditado; saída tratada como residual sobre base bilinear |
| S01-I02 | concluída | checkpoint estruturalmente validado; proveniência semântica permanece parcial |
| S01-I03a | concluída | SR e B-spline comparados sem reamostragem; diferença global quantificada |
| S01-I03b | concluída | extremos espacializados; cauda negativa severa identificada como fenômeno de borda |
| S01-I03c | concluída | diferença interior caracterizada por borda, oceanos/zeros, slope, rugosidade, curvatura, posição topográfica e estrutura espacial |
| S01-I04 | concluída | decomposição T=I+R executada; R domina numericamente sob base B aproximada, sem atribuição causal comprovada ao DeepDEM |
| S01-I05 | concluída | proveniência permaneceu approximate; robustez de R>I quantificada e pequenas incertezas métricas descartadas como explicação do artefato extremo |
| S01-I06 | concluída | replay exato do pipeline atual mostra correções centimétricas, fechamento/determinismo validados e não reprodução dos regimes/extremos históricos |
| S01-I07 | concluída | primeira divergência localizada na aquisição/preparação do MDT; polaridade do canal 7, escala espectral e interpolação testadas e insuficientes para explicar o gap; causa histórica exata permanece não autenticada |
| S01-I08 | concluída | linhagem histórica classificada como `NOT_RECOVERABLE_FROM_AVAILABLE_EVIDENCE`; vínculos job→tile parciais não fecham `C_hist`; `HISTORICAL_FORENSICS_GATE = PASS` e forense do corpus encerrada |

---

# 24. Arquivos de evidência associados

Principais relatórios e produtos produzidos durante as análises:

```text
docs/V1_1_S01_DEEPDEM_AUDIT.md
docs/V1_1_S01_CHECKPOINT_PROVENANCE.md
docs/V1_1_S01_SPATIAL_DIAGNOSTICS.md
docs/V1_1_S01_GEOMORPHIC_DIAGNOSTICS.md
docs/V1_1_S01_DECOMPOSITION_DIAGNOSTICS.md
docs/V1_1_S01_BASE_SENSITIVITY.md
docs/V1_1_S01_CONTROLLED_REPLAY.md
docs/V1_1_S01_HISTORICAL_DIVERGENCE.md
docs/V1_1_S01_HISTORICAL_LINEAGE.md
scripts/inspect_historical_lineage.py

outputs/diagnostics/S01-I03b-fathom/diagnosis.json
outputs/diagnostics/S01-I03b-fathom/diagnosis.md
outputs/diagnostics/S01-I03b-fathom/extreme_points.geojson
outputs/diagnostics/S01-I03b-fathom/delta_blocks.geojson
outputs/diagnostics/S01-I03b-fathom/sr_minus_baseline.tif
outputs/diagnostics/S01-I03b-fathom/delta_outlier_classes.tif

outputs/diagnostics/S01-I03c-fathom-with-source/geomorphic_diagnosis.json
outputs/diagnostics/S01-I03c-fathom-with-source/geomorphic_diagnosis.md
outputs/diagnostics/S01-I03c-fathom-with-source/geomorphic_blocks.geojson

outputs/diagnostics/S01-I04-fathom/decomposition_diagnosis.json
outputs/diagnostics/S01-I04-fathom/decomposition_diagnosis.md
outputs/diagnostics/S01-I04-fathom/decomposition_blocks.geojson

outputs/diagnostics/S01-I05-fathom/base_provenance_and_sensitivity.json
outputs/diagnostics/S01-I05-fathom/base_provenance_and_sensitivity.md

outputs/diagnostics/S01-I06-controlled-replay/controlled_replay.json
outputs/diagnostics/S01-I06-controlled-replay/controlled_replay.md
outputs/diagnostics/S01-I06-controlled-replay/replay_manifest.json

outputs/diagnostics/S01-I08-historical-lineage/evidence_manifest.json
```

Os outputs reais de diagnóstico devem permanecer fora do versionamento Git.

---

_Documento consolidado até S01-I08. A forense histórica do corpus disponível foi encerrada com `HISTORICAL_FORENSICS_GATE = PASS`._
