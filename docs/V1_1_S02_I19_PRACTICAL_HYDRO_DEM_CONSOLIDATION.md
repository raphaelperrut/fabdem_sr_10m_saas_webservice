# S02-I19 — Consolidação experimental do DEM de Rio do Sul

**PARTIAL_EXPERIMENTAL_UTILITY**. Selecionado **A** para inspeção visual, vetorização assistida e avaliação de transferência geográfica e visual. A extração automática D8 é utilizável no piloto com revisão das conexões sinalizadas. Sem aprovação para operação autônoma, mosaico ou SaaS.

## Intervenção congelada

Partida no HEAD limpo `04f4bf012c994c007bd7d57dfbd0b09eae52db37`, filho do HEAD do ensaio I18. Verificação de hashes da cadeia anterior e dos grafos em cache. O verificador R5 recebeu o HEAD atual em memória após conferência de linhagem. O manifesto I18 e sua configuração histórica foram conferidos separadamente. O ensaio consumiu o recorte existente, sem conversão ou treinamento. Os exutórios, o D8 e os denominadores do R2 foram mantidos. B0 e R5 reproduziram as métricas congeladas nos dois domínios.

A usou quatro pixels de água para dar queda às entradas bloqueadas e três para antecipar confluências onde havia rota conectada mais baixa. O custo penaliza corte, distância e extensão do caminho. O D8 escolhe o receptor. Os conflitos do I18 dispensaram impor um destino por pixel nos planos mistos. As nove unidades sem suporte suficiente permaneceram em B0. B só poderia elevar os dois pontos terrestres diagnosticados até a cota de extravasamento adjacente mais um passo Float32, sem transferir o bloqueio. A resolveu ambos. B se absteve e reproduziu A exatamente.

A regra exigiu ganhos de estações e conectividade sobre B0, preservação das contagens R5, mediana melhor que B0 e até uma célula acima de R5, sem aumento de componentes ou extras e redução estrita de extras a 1 ha em ambos os domínios. Também vetou perdas de contribuintes R5, perdas físicas, entradas certificadas perdidas, capturas contraditas, novos sumidouros, fechamentos terrestres e ciclos. Empate decidido por A. Regras em `configuration.json`. Uma falha de integração no balanço exigiu incluir R3 na lista de referências. A execução incompleta ficou em `D:/teste_fathom_SR/I19-incomplete-1/`. Política e hash das intervenções idênticos nas duas execuções.

## D8 convencional

Triplas em ordem de 1 / 5 / 10 ha. A contribuição usa o primeiro contato com a máscara, excluindo as células da própria máscara. Terra mapeada exclui também outras águas OSM. O último par de colunas restringe o domínio às três unidades tratadas, com B0 avaliado nos mesmos limites.

| Medida | B0 | R5 | A = B | R5 tratado | A = B tratado |
|---|---:|---:|---:|---:|---:|
| Contribuição por destino (ha) | 431,35 | 428,36 | 432,79 | 238,70 | 243,13 |
| Terra mapeada por destino (ha) | 421,00 | 418,00 | 422,43 | 236,09 | 240,52 |
| Terra mapeada até saída interna (ha) | 9,63 | 235,80 | 240,58 | 235,20 | 239,98 |
| Células conectadas | 340 | 4361 | 4369 | 4347 | 4355 |
| Estações cruzadas | 132/84/57 | 230/208/195 | 230/208/195 | 164/160/155 | 164/160/155 |
| Mediana ao eixo (m) | 13,35/12,34/13,93 | 4,29/3,23/3,08 | 4,31/3,22/3,08 | 2,96/2,47/2,38 | 2,98/2,46/2,38 |
| P95 ao eixo (m) | 47,61/38,48/37,30 | 46,63/33,61/28,97 | 46,61/33,64/28,97 | 45,41/24,86/12,57 | 45,19/24,88/11,85 |
| Rede na água (%) | 79,96/82,98/83,22 | 83,25/90,18/92,77 | 83,19/90,17/92,76 | 85,64/93,35/95,67 | 85,52/93,34/95,67 |
| Componentes | 46/20/16 | 30/11/9 | 28/11/9 | 7/3/3 | 5/3/3 |
| Cruzamentos extras | 9/1/0 | 17/3/2 | 15/2/1 | 11/2/2 | 9/1/1 |
| Novos fechamentos terrestres | 0 | 2 | 0 | 2 | 0 |

Por feição e agregado em `metrics.json`, `conditioned_metrics.json` e `balance.json`. Neste último, a atribuição histórica de trocas segue a origem B0. Os campos por destino contam as entradas na unidade receptora. Os 43,76 ha condicionados representam 58,3% de 75,07 ha. Os outros 31,31 ha ficaram em B0. Mudança efetiva frente a B0 em 41,95 ha de água, módulo médio 0,824 m e máximo 9,488 m. Frente a R5, 0,07 ha de água, média 0,112 m e máximo 0,208 m. Zero alteração terrestre.

## Evidências e ressalvas

- As entradas 550027 e 1444615 atingem a saída interna e a faixa externa. Recuperadas 265 e 178 células respectivamente. As 12 perdas restantes divergem em 1454631, pulam o contato 1454630 e mantêm o terminal fechado 1451770 de B0. A célula aquática 1260109 ainda contorna o exutório interno de 660945739 como em R5, mas reencontra a rota até a mesma faixa externa e terminal. Nenhuma nova barreira detectada pelos testes de continuidade física e fechamento. Sem novos sumidouros ou ciclos.
- As 156 captações e 18 trocas continuam incertas, zero apoiadas e zero contraditas pelos critérios locais. Os três planos do I18 em 502886, 775561 e 1357352 permanecem sob revisão. As trocas de 660776432 para 660776438 mantêm o terminal 655556 e alcançam a faixa externa, três pelo ponto interno. Em `paths.json` constam contribuintes agrupados por divergência, rotas e junções. Nas máscaras de confiança, 0 indica ausência de evento, 1 apoio inferido, 2 incerteza e 3 contradição.
- A 1 ha desapareceram duplicações em 660776423 nas estações 2280 e 3000 m e em 660945739 a 600 m. Em 660776423 a 1120 m a recuperação lateral elevou os cruzamentos de dois para três. Cruzamentos extras são indicadores de ramificação, sem comprovação de artificialidade individual. Na confluência preservada, nenhuma das seis entradas diretas de pelo menos 1 ha atinge o ponto interno. Ver `details.png`. A mediana global piorou 0,02 m a 1 ha frente ao R5.
- Imagens locais de relevo e drenagem, rede derivada do Fathom e polígonos © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, fornecem evidência inferida. O inventário R1 não encontrou Sentinel-2 sobreposto. Rio do Sul é exploratório. Não há validação independente de posições, cotas, divisores ou estruturas hidráulicas, nem demonstração de resolução efetiva de 10 m.

## Entrega

`D:/teste_fathom_SR/S02-I19-PRACTICAL-HYDRO-DEM-CONSOLIDATION/` contém `I19.tif`, `drainage.gpkg` (filtrar surface = 'A'), máscaras, diferenças, grafos D8, `montage.png`, `comparison_10000.png`, `comparison_50000.png`, `comparison_100000.png`, `details.png`, `profiles.png`, `difference.png` e manifestos.

Float32 DEFLATE, EPSG 32722. Releitura preservou receptores, valores e validade. Não há pixels NoData no recorte. Equivariância dos ajustes em ±800 m antes do cast, repetição determinística e montagem com plano compartilhado em faixas de 7 e 128 linhas passaram. OGR avisou sobre tms_NZTM2000.json ausente. CRS e contagens vetoriais passaram. Execução final em 21,38 s e pico Python de 645 MB. Medição conjunta das feições B0/R5/A/B em 1,43/1,47/1,57/1,53 s e picos acumulados de 523/545/556/569 MB. Construção com verificações de A/B em 0,94/0,73 s. Grafos compartilhados impedem atribuir memória isolada por feição.

Verificação offline somente leitura com `.venv/Scripts/python.exe -B scripts/consolidate_fathom_hydro.py --verify`. Em diretório inédito, usar `--freeze` antes de `--run`.

RESULT_SHA256 `4d1d136209c8a5c4cb4052ecc1b4cc813e56241fbc42cc91d799b246fbf54889`

NEXT_STAGE `GEOGRAPHIC_AND_VISUAL_TRANSFER_EVALUATION`
