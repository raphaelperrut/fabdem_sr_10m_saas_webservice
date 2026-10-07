# DTM-SR V1.1 — Consolidação das análises científicas até S01-I03c

> Documento vivo de consolidação dos diagnósticos e achados científicos realizados até a etapa S01-I03c.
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

# 18. Limitações científicas atuais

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

---

# 19. Estado das etapas documentadas

| Etapa | Estado | Resultado principal |
|---|---|---|
| S01-I01 | concluída | contrato de produção DeepDEM auditado; saída tratada como residual sobre base bilinear |
| S01-I02 | concluída | checkpoint estruturalmente validado; proveniência semântica permanece parcial |
| S01-I03a | concluída | SR e B-spline comparados sem reamostragem; diferença global quantificada |
| S01-I03b | concluída | extremos espacializados; cauda negativa severa identificada como fenômeno de borda |
| S01-I03c | concluída | diferença interior caracterizada por borda, oceanos/zeros, slope, rugosidade, curvatura, posição topográfica e estrutura espacial |
| S01-I04 | concluída | decomposição T=I+R executada; R domina numericamente sob base B aproximada, sem atribuição causal comprovada ao DeepDEM |

---

# 20. Arquivos de evidência associados

Principais relatórios e produtos produzidos durante as análises:

```text
docs/V1_1_S01_DEEPDEM_AUDIT.md
docs/V1_1_S01_CHECKPOINT_PROVENANCE.md
docs/V1_1_S01_SPATIAL_DIAGNOSTICS.md
docs/V1_1_S01_GEOMORPHIC_DIAGNOSTICS.md
docs/V1_1_S01_DECOMPOSITION_DIAGNOSTICS.md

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
```

Os outputs reais de diagnóstico devem permanecer fora do versionamento Git.

---

_Documento consolidado até S01-I04._
