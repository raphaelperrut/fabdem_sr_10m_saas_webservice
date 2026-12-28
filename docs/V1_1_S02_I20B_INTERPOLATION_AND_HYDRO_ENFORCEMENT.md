# S02-I20B — Interpolação e condicionamento hidrológico

**PARTIAL_DEVELOPMENT_UTILITY**. B-BR foi a única estratégia com uma unidade aceita. No Sul, rebaixar 100 m² de água em 0,01449585 m ligou dois segmentos a 1 ha. A rota termina em outra depressão preexistente. A conectividade ao exutório permaneceu igual. Não houve melhora de rede a 5 ou 10 ha. A preferência experimental justifica uma confirmação geográfica independente e limitada antes de qualquer decisão regional.

## Comparação congelada

HEAD inicial limpo `489ebd762a1ed0682a1673e55cb9f6636fa63a7d`. I20 `a3d054c5c4fb52814ba3e1d18726ddd7961c77f561feb49b2ca4dbd4da7109ba` e I19 `4d1d136209c8a5c4cb4052ecc1b4cc813e56241fbc42cc91d799b246fbf54889` autenticados. Mesmas quatro áreas de desenvolvimento, polígonos, exutórios, contextos e D8 do I20. Dados © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, e rede Fathom já armazenados. Sem evidência hidráulica independente. A limitação inicial de borda da planície foi mantida no registro B-H19. A auditoria ampliada do I20 não encontrou mudança de receptor ou acumulação no corredor.

Configuração SHA256 `536c6475090daa4703ee09932caddf8ed9f92f61f5543a2dbba0f2f8163c6e5f`. B-H19 reutilizou as abstenções e os resultados seguros. Apenas o candidato bruto ausente no Sul exigiu reconstrução, com reprodução exata das métricas anteriores. C-H19 repetiu os diagnósticos locais de orientação, amostras de margem, continuidade e entradas sobre C10. Nenhum braço combinou H19 e abertura de brechas.

A busca de menor custo partiu de terminais fechados com pelo menos 1 ha em corredor aquático. Exigiu concordância da rede local com o eixo, receptor mais baixo e continuidade observada por uma estação de 40 m ou saída existente. O limite de 80 m restringe a busca a duas estações e o corte máximo de 1 m reutiliza a tolerância de desnível de junções R1. Custo proporcional ao volume removido com penalidade de comprimento. Passos ortogonais e diagonais de 10 e 10√2 m, queda de um ou dois incrementos Float32. Percursos disjuntos, sem alteração terrestre, escavação de divisores ou intervenção em águas paradas. Não há certificação de ausência de obstáculos não mapeados.

A segurança foi avaliada contra a superfície de origem, com balanço adicional contra B0. Vetos incluem novos fechamentos terrestres, sumidouros, capturas contraditas, perda de caminhos físicos, tributários certificados ou área terrestre líquida. A 1 ha exigiu ganho de estações ou alinhamento e mais células conectadas ou menos componentes. Também se testou o ganho retirando da acumulação as novas captações e trocas. Nos três limiares exigiu manutenção de estações e conectividade, sem aumento de componentes ou cruzamentos extras. Utilidade parcial exige pelo menos uma unidade aceita, 1% da água e origem reproduzível. Aprovação integral exige duas áreas, 25% e ausência de regressão agregada frente a B0.

## Resultados agregados a 1 ha

Cada par apresenta bruto → seguro. Cobertura conta a área das unidades com intervenção, não o número de pixels editados. As referências não contam como intervenções.

| Braço | Mediana ao eixo (m) | Estações | Conectadas | Componentes | Extras | Água por unidade (ha) |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 36,04 | 233 | 23 | 55 | 113 | — |
| C10 | 23,79 | 210 | 42 | 92 | 94 | — |
| B-H19 | 35,66 → 36,04 | 243 → 233 | 26 → 23 | 51 → 55 | 113 → 113 | 3,91 → 0 |
| C-H19 | 23,79 → 23,79 | 210 → 210 | 42 → 42 | 92 → 92 | 94 → 94 | 0 → 0 |
| B-BR | 35,94 → 35,94 | 235 → 235 | 23 → 23 | 54 → 54 | 113 → 113 | 3,91 → 3,91 |
| C-BR | 23,37 → 23,79 | 217 → 210 | 42 → 42 | 87 → 92 | 96 → 94 | 104,21 → 0 |
| SR10 histórico | 31,53 | 65 | 14 | 200 | 7 | — |

B-BR cobriu 3,91 de 153,07 ha (2,55%), com 149,16 ha em B0 e apenas 0,01 ha efetivamente alterado. A 1 ha, P95 de 85,76 para 85,69 m e fração em água de 76,57% para 76,67%. A 5/10 ha permaneceram 218/212 estações, 9/4 componentes e 30/20 extras. A área terrestre contribuinte permaneceu em 759,87 ha e 0,15 ha chegaram ao ponto interno. Zero perdas, recuperações adicionais, captações, trocas, novos fechamentos, sumidouros, ciclos ou perdas físicas em B-BR.

| Área | H19 | Brechas |
|---|---|---|
| Oeste | Nenhuma saída elegível em B0 ou C10 | B-BR sem destino sustentado. C-BR cortou duas células e ganhou duas estações, mas os componentes a 5 ha passaram de 7 a 8. |
| Sul | B-H19 cruzou 21 estações, com 64 perdas, 8 captações incertas, dois fechamentos terrestres e dois sumidouros. C-H19 perdeu a elegibilidade da saída. | B-BR aceito. C-BR sem caminho sustentado. |
| Vale | Só uma margem com suporte em seção exigida nas duas superfícies | B-BR sem terminal elegível. C-BR cortou 12 células e aumentou os extras de 45 para 47 a 1 ha e os componentes de 11 para 12 a 10 ha. |
| Planície | Direção incerta nas duas superfícies | Nenhum terminal elegível nas duas superfícies. |

No Sul, OSM 1213476491, B-BR rebaixou a célula 60379 (E 637715, N 6969625, EPSG 32722). O D8 passou de 11 para 13 estações, de 5 para 4 componentes e de 8,31 para 7,71 m de mediana. A rota 60726 → 60379 → 60378 continua até 58641, terminal fechado. Apenas uma célula aquática atinge o exutório interno antes e depois. O benefício é local.

## Linhagem e limites

B0, C10 e SR10 harmonizados, em metros operacionais, foram usados sem nova conversão. A harmonização bilinear do C10 histórico de EPSG 3857 para a grade UTM reproduziu exatamente os quatro recortes. A receita original QGIS não foi recuperada integralmente. Em 4.742.304 pixels internos de teste, a B-spline GDAL sobre F30 com máscara, divisão por 100 e arredondamento inicial únicos diferiu em até 0,005066 m do C10. Comparar também a interpolação em armazenamento inteiro revelou 2.029 divergências de um centímetro. C10 permanece um comparador histórico sem cadeia operacional demonstrada.

C10 alinhou melhor que B0, mas fragmentou a rede. Em toda a extensão de processamento, 7.091 células terrestres passaram a fechadas frente a B0. Houve 35.050 perdas de contato e 13.656 captações, das quais 7.605 contraditas pela regra local e 6.051 incertas. Esses são efeitos da troca de interpolação. C-BR bruto não acrescentou perdas ou captações frente a C10. Sem comprovação de datum vertical comum, precisão absoluta, resolução efetiva de 10 m ou transferência geográfica.

## Entrega

Em `D:/teste_fathom_SR/S02-I20B-INTERPOLATION-AND-HYDRO-ENFORCEMENT/`, consultar `strategy_comparison_overview.png`, `pooled.json`, `inputs.json`, `decision.json` e as pastas oeste, sul, vale e planicie. Cada pasta contém os DEMs Float32 DEFLATE brutos e seguros, máscaras, `results.json` por feição e fase, oito figuras e `drainage.gpkg`. As geometrias idênticas compartilham a mesma origem. O par `vector_sources` informa os filtros de superfície bruto e seguro. No Sul, filtrar `"surface" = 'B-BR_raw' AND "area_m2" = 10000` para a saída aceita. Classes de confiança 0 sem evento, 1 apoiada por inferência, 2 incerta, 3 contradita.

Tempo de 63,36 s e pico Python de 615 MB. OGR avisou sobre tms_NZTM2000.json ausente. CRS e contagens passaram. Sessenta testes Fathom e Ruff aprovados. Releitura D8, controle exterior, validade, repetição, translação dos ajustes em ±800 m antes da quantização e montagem compartilhada em 7/128 linhas verificadas. Verificação offline somente leitura com `.venv/Scripts/python.exe -B scripts/compare_fathom_strategies.py --verify`.

RESULT_SHA256 `d3f89edc50a56e42baa1fe274106fb495d52f39c190679da87da4128eda56776`

NEXT_STAGE `ONE_BOUNDED_INDEPENDENT_GEOGRAPHIC_CONFIRMATION`. Testar somente B-BR contra B0 em novas áreas, sem reajuste, antes de considerar processamento regional.
