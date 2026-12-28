# S03 — Condicionamento com Whitebox e régua única de drenagem

**Resultado:** o candidato `GAU_BREACH` (bicúbica, suavização gaussiana de 1,5 célula, breaching de menor custo e preenchimento Wang & Liu) supera com folga a bicúbica pura e por pouco a bicúbica com preenchimento comum. Não há homologação.

## Método

- Fathom 30 m bruto, máscara, divisão por 100 e arredondamento uma única vez. Saída Float32 sem arredondamento, EPSG:32722, 10 m. D8 sempre calculado sobre o arquivo gravado.
- Domínio contínuo de 71 × 86 km, para a área contribuinte não ser cortada pelo recorte. Planície em domínio próprio.
- Régua: BC25 do IBGE, 1:25.000, recorte fornecido pela frente de pesquisa. Avaliação em 59 × 69 km (11.554 km de drenagem). Distância ao traço mais próximo, que é otimista frente a pontos homólogos.
- Tolerância de 25 m em 1:50.000 e 12,5 m em 1:25.000 (0,5 mm, classe B do PEC-PCD).
- Regra fixada antes da medição, em 5 ha e 25 m: folga exige ganho de F1 ≥ 0,05 sem perda > 0,01 em acerto ou completude. Ganho ≥ 0,01 fora disso é "por pouco".
- Suavizações de 1,5, 2,5, 3,5 e 5,0 células comparadas na metade oeste. A de 1,5 foi a melhor entre as medidas ali e se confirmou na metade leste (F1 0,646 → 0,680).

## F1 a 25 m, limiar de 5 ha

| Área | Bicúbica pura | Bicúbica + preenchimento | I19 + preenchimento | Candidato | Contra bicúbica pura | Contra bicúbica + preenchimento |
|---|---:|---:|---:|---:|---|---|
| Rio do Sul | 0,309 | 0,511 | 0,516 | 0,543 | folga | por pouco |
| Sul | 0,310 | 0,578 | — | 0,605 | folga | por pouco |
| Oeste (parcial, 6 km de referência) | 0,295 | 0,580 | — | 0,597 | folga | por pouco |
| Vale (parcial) | 0,418 | 0,669 | — | 0,701 | folga | por pouco |
| Região | 0,404 | 0,637 | — | 0,662 | folga | por pouco |
| Planície | sem referência | sem referência | — | sem referência | — | — |

O candidato vence a bicúbica com preenchimento em 158 de 168 blocos de 5 km. Interrupções da rede na região a 5 ha: 25.871 na bicúbica pura, zero nas superfícies tratadas.

## Limiar de 10 ha, fração da rede extraída até a referência

| Superfície (região) | ≤ 14 m (A) | ≤ 25 m (B) | ≤ 40 m (C) | ≤ 50 m (D) | Completude a 25 m |
|---|---:|---:|---:|---:|---:|
| Bicúbica + preenchimento | 48,0% | 70,8% | 84,5% | 88,6% | 52,7% |
| Candidato | 51,6% | 75,3% | 88,7% | 92,3% | 52,7% |

O candidato passa de 90% dentro de 50 m na região, no Oeste (98,4%) e no Vale (93,0%). Não passa em Rio do Sul (80,7%) nem no Sul (86,5%). O erro padrão exigido pelo PEC-PCD não foi testado. Abaixo de 10 ha o acerto cai: 52% entre 5 e 10 ha e 32% entre 1 e 5 ha, a 25 m.

## Rede auxiliar

`BIC_BURN` rebaixa 10 m a rede do IBGE antes do breaching. Medido contra o próprio IBGE dá F1 0,844, valor **circular** que não prova acurácia. 1.371 dos 1.451 riachos OSM locais de Rio do Sul, Oeste e Sul têm `source=IBGE`, logo OSM também não é independente. Por isso a régua do produto final é o BDGEx.

## Produto final em 1:50.000: rede do IBGE no leito e linhas suavizadas

`GAU_LEITO` rebaixa 10 m a rede BC25 do IBGE no MDT suavizado, preenche o leito, aplica o breaching e o Wang & Liu. O vetor é suavizado ao longo de cada rio, com confluências presas ao rio receptor e cabeceiras sem afluente menores que 150 m removidas.

Régua independente da rede usada: BDGEx 1:50.000. Só a folha SG-22-Z-B-IV-4 (Blumenau) é atual; as outras oito são da década de 1960, segundo Raphael. As antigas estão deslocadas cerca de 40 a 60 m para norte em relação ao relevo. O deslocamento por folha é compensado apenas na medição (`ajuste_folhas.json`), sem alterar os arquivos recebidos.

F1 a 25 m, bicúbica com preenchimento (linha bruta) contra produto final:

| Área | 5 ha | 10 ha | Regra fixada (5 ha) |
|---|---:|---:|---|
| Rio do Sul | 0,394 → 0,445 | 0,417 → 0,485 | folga |
| Sul | 0,442 → 0,488 | 0,491 → 0,536 | por pouco |
| Oeste | 0,483 → 0,629 | 0,453 → 0,622 | folga |
| Vale completo | 0,566 → 0,645 | 0,547 → 0,627 | folga |
| Planície completa | 0,377 → 0,424 | 0,374 → 0,424 | por pouco |
| Folha Blumenau (atual) | 0,455 → 0,600 | 0,482 → 0,650 | folga |

- Em 10 ha, a fração da rede a até 50 m do BDGEx vai de 55,7% (Planície) a 86,9% (Vale). Parte do resto é drenagem que a carta não representa, parte é erro.
- Boa parte do ganho vem da rede do IBGE, não do relevo. Sem ela, usar `GAU_BREACH`.
- A primeira versão (`GAU_BURN`) cortava meandros: em Rio do Sul, 9,2 de 36,2 km do eixo do IBGE nos rios largos ficavam a mais de 30 m do rio extraído. Com o leito preenchido antes do breaching são 1,4 km. No Vale ainda são 4,4 de 34,6 km.
- Os vetores finais não têm geometria inválida, autointerseção, cruzamento fora de confluência nem ponta solta a jusante dentro da área.
- O MDT `GAU_LEITO` tem canais artificiais de 10 m e corte máximo de 145,5 m no domínio regional. Serve para extrair drenagem, não para altimetria.

## Área nova: seis cartas de Campo Grande (MS)

Configuração congelada, Fathom nativo em EPSG:4326 e saída em EPSG:32721. O IBGE não publica BC25 nem BC100 para MS. A rede de apoio possível é o OpenStreetMap (1.144 km nas seis cartas, esparso).

Contra o OSM a 25 m, limiar de 10 ha, a completude da bicúbica com preenchimento é 0,671 e a do `GAU_BREACH` bruto é 0,670; suavizado, 0,654. **Só com o relevo, o candidato empata com a bicúbica preenchida: o ganho de SC não se repetiu.** A 50 m são 0,876 e 0,865.

Em 10 ha a rede sai densa demais para este relevo suave (7.121 km), com linhas paralelas falsas nas encostas. Em 100 ha são 2.396 km e o F1 a 50 m contra o OSM passa de 0,265 para 0,516, com completude de 0,805. Esse limiar foi escolhido olhando a própria área, e o OSM é incompleto: acerto baixo não significa necessariamente erro.

`GAU_LEITO` com OSM tem completude de 0,932 a 25 m em 100 ha, valor circular. Não há régua independente para medir a versão com rede.

## Drenagem sem rede de apoio: canais aprendidos no relevo

Objetivo: melhorar onde não há rede vetorial. Uma U-Net pequena (`scripts/channel_net.py`) vê só derivadas do Fathom e estima a probabilidade de canal. Treino com BC25 em SC e RJ e BC100 em GO; aplicação sem nenhuma linha vetorial.

Produto congelado (`FINAL` e `CANAL` em `scripts/condition_fathom_breach.py`): braço `ROTM2`. `scripts/route_channels.py` escoa cada célula por inundação a partir das saídas, sobre o relevo suavizado menos 20 m vezes a probabilidade de canal; a probabilidade é a média de dois modelos (`canal_v2` e `canal_v4`). Poda com `tau` 0,45 e área mínima de 2 ha. Tudo foi escolhido em SC leste e Goiás sul.

### Confirmação em folhas reservadas

Duas folhas fora do treino foram medidas uma única vez, depois de congelar o método. F1 a 25 m / 50 m:

| Folha | Régua | Bicúbica, corte fixo | Bicúbica, melhor de cinco cortes | Produto |
|---|---|---:|---:|---:|
| Resende (RJ) | BC25 | 0,658 / 0,793 (5 ha) | 0,658 / 0,793 (5 ha) | 0,737 / 0,830 |
| Rubiataba (GO) | BC100 | 0,631 / 0,772 (10 ha) | 0,661 / 0,808 (25 ha) | 0,727 / 0,849 |

Cortes testados: 2, 5, 10, 25 e 50 ha.

### Áreas já conhecidas

Medidas antes com versões anteriores, por isso não são confirmação independente:

| Área | Régua | Bicúbica, corte fixo | `GAU_CALHA20` (anterior) | Produto |
|---|---|---:|---:|---:|
| Pirenópolis | BC100 | 0,583 / 0,774 (10 ha) | 0,613 / 0,803 | 0,647 / 0,833 |
| Jataí | BC100 | 0,469 / 0,645 (10 ha) | 0,551 / 0,758 | 0,589 / 0,777 |
| Planície completa | BC25 | 0,418 / 0,607 (5 ha) | 0,508 / 0,686 | 0,544 / 0,706 |
| Folha Blumenau | BC25 | 0,539 / 0,727 (5 ha) | 0,603 / 0,767 | 0,635 / 0,780 |
| Folha Gaspar | BC25 | 0,441 / 0,628 (5 ha) | 0,527 / 0,694 | 0,555 / 0,713 |
| Folha Timbó | BC25 | 0,517 / 0,696 (5 ha) | 0,600 / 0,757 | 0,620 / 0,765 |

- Com o corte da bicúbica escolhido na própria régua: Pirenópolis 0,612 / 0,810 (25 ha) e Jataí 0,544 / 0,742 (50 ha), abaixo do produto.
- Campo Grande, contra o OSM incompleto, a 50 m: 0,523, praticamente igual ao corte de 100 ha (0,516).
- Chapada dos Guimarães só tem 49 km de OSM; não há medida de acerto.
- Planície contra o BDGEx: 0,456 a 25 m, contra 0,377 da bicúbica.
- Topologia nas sete áreas: nenhuma linha inválida, cruzamento ou ponta solta.
- Na validação, o segundo modelo trouxe pouco (F1 a 25 m: 0,748 para 0,751 em SC, 0,569 para 0,579 em GO). A força do canal entre 5 e 80 m quase não altera a nota.

Percurso: a primeira versão (`GAU_CANAL20`) rebaixava o relevo antes do breaching e fez um rio da Chapada atravessar uma crista, com corte de 57 m. A segunda (`GAU_CALHA20`) só preenchia, e deixava rios retos e duplicados em terreno plano. O roteamento pelo fundo do vale elimina os dois problemas.

O MDT ajustado entregue é o Fathom suavizado com o leito rebaixado só para descer sempre. Maior corte por área: 7 a 16,5 m.

Alternativas testadas: início de canal por curvatura com limiar único (350) melhora sobre 10 ha em Jataí, Campo Grande e Planície, mas fica abaixo do produto novo nas réguas do IBGE. Reposicionar rios por NDVI do Sentinel-2 piorou a posição em três janelas e foi descartado. O Sentinel-2 como entrada extra da rede foi preparado, mas não testado.

## Próximo passo possível: nivelamento de massas d'água

Nivelar rios de margem dupla e lagos de montante para jusante, abaixo da menor cota das margens. Os polígonos do BDGEx e da BC25 suprem a falta que limitou o I17. O I17 mostrou que o achatamento simples piora o D8, então é preciso impor convergência ao eixo e medir na mesma régua.

## Falhas e limites

- Whitebox 2.0.6: preditor de ponto flutuante lido incorretamente; NoData NaN ergue bordas no breaching; `fill_depressions` deixou 39.217 fossos na Planície. Contornados com GeoTIFF sem preditor, NoData -32768 e Wang & Liu. As saídas tratadas têm zero célula interna sem escoamento.
- O candidato difere da bicúbica em 0,57 m na média absoluta e 2,79 m no P99, por causa da suavização. Serve à drenagem, não substitui o MDT altimétrico.
- 5.508 células do domínio foram cortadas mais de 5 m, com máximo de 122,7 m fora da área avaliada e 57,6 m dentro dela. Sem `max_cost`. Conferir barragens e cortes profundos.
- I19 cobre só Rio do Sul e o ganho sobre a bilinear preenchida foi de 0,001 em F1.
- A referência também tem erro próprio.

## Reprodução

`scripts/condition_fathom_breach.py` com as etapas `dems`, `metrics`, `report`, `vectors` e `crops`. Saídas em `D:/teste_fathom_SR/S03-BREACH-PIPELINE/`: `recortes/`, `drenagem/`, `drenagem_final/` (produto), `tabela_bc25.txt`, `metricas_regiao_bc25.json`, `final_*.txt`. Vetores finais: `scripts/smooth_fathom_drainage.py export --arm GAU_LEITO`.
