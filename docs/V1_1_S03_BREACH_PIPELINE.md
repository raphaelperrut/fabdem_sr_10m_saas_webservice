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

`BIC_BURN` rebaixa 10 m a rede do IBGE antes do breaching. Medido contra o próprio IBGE dá F1 0,844, valor **circular** que não prova acurácia. 1.371 dos 1.451 riachos OSM locais de Rio do Sul, Oeste e Sul têm `source=IBGE`, logo OSM também não é independente. É preciso outra régua, como o BDGEx.

## Falhas e limites

- Whitebox 2.0.6: preditor de ponto flutuante lido incorretamente; NoData NaN ergue bordas no breaching; `fill_depressions` deixou 39.217 fossos na Planície. Contornados com GeoTIFF sem preditor, NoData -32768 e Wang & Liu. As saídas tratadas têm zero célula interna sem escoamento.
- O candidato difere da bicúbica em 0,57 m na média absoluta e 2,79 m no P99, por causa da suavização. Serve à drenagem, não substitui o MDT altimétrico.
- 5.508 células do domínio foram cortadas mais de 5 m, com máximo de 122,7 m fora da área avaliada e 57,6 m dentro dela. Sem `max_cost`. Conferir barragens e cortes profundos.
- I19 cobre só Rio do Sul e o ganho sobre a bilinear preenchida foi de 0,001 em F1.
- A referência também tem erro próprio.

## Reprodução

`scripts/condition_fathom_breach.py` com as etapas `dems`, `metrics`, `report`, `vectors` e `crops`. Saídas em `D:/teste_fathom_SR/S03-BREACH-PIPELINE/`: `recortes/`, `drenagem/`, `tabela_bc25.txt`, `metricas_regiao_bc25.json`.
