# S02-I17-R5 — Saídas e ramificações em Rio do Sul

**PARTIAL_SELECTIVE_RECOVERY**. Recomendo substituir a estratégia atual de condicionamento. O alinhamento melhorou nos três limiares, mas a rede ainda se divide em excesso mesmo onde há evidência de saída. O piloto não autoriza produção ou aplicação ao mosaico.

## Evidência e intervenção

Reprodução das métricas congeladas com os grafos anteriores e o D8 do R2. As saídas são referências locais até a faixa externa de 25–40 m. Nenhuma é documentalmente confirmada. Os perfis, a topologia derivada do Fathom e a geometria OSM sustentam quatro inferências consistentes. O inventário R1 não encontrou Sentinel-2 sobreposto. Dados © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Janelas exploratórias já utilizadas, sem verdade de campo independente.

| Unidade | Evidência e decisão | Perda bruta R4 → R5 (ha) |
|---|---|---:|
| 660776423 | Saída inferida, condicionar | 2,65 → 2,65 |
| 660776438 | Saída inferida, condicionar | 0 → 0 |
| 660945739 | Saída inferida, condicionar | 1,90 → 1,90 |
| 660993230 | Saída inferida, entradas dominantes a 330 m sem queda até o receptor de 330 m, manter B0 | 30,56 → 0 |
| 660776432 | Ambígua, perfil plano a 329,5 m e D8 termina antes da faixa externa, manter B0 | 56,92 → 0 |
| Quatro águas paradas | Saídas indisponíveis, manter B0. Perdas em 530348132 e 530348139 | 0,44 → 0 |
| Três braços da confluência | Integração ambígua, manter B0 | 0 → 0 |

R4 perdeu 92,47 ha e ganhou 1,84 ha frente ao B0. O déficit líquido de 90,63 ha caiu para 2,99 ha. Dos 87,64 ha líquidos adicionais, 87,62 ha correspondem ao retorno ao B0 por primeira unidade de destino. A recuperação das entradas nesses trechos não comprova sua continuidade hidráulica.

A reprodução sequencial de 29 correções identificou os doadores 552895 e 471327 em 660776423. Recuperaram 1,46 e 1,05 ha com acréscimos marginais de 14 e 5 cruzamentos extras a 1 ha. Os caminhos longitudinais rebaixados competiam com a convergência transversal. Nesse trecho, arestas internas a mais de 10 m do eixo com avanço longitudinal sem aproximação ao eixo passaram de 0 no R3 para 69 no R4 e 0 no R5 a 1 ha. A dependência da intervenção indica ramificação artificial. Cruzamentos isolados não provam canais múltiplos naturais. Nenhuma intervenção do R4 adicionou fechamento terrestre ao R3.

Uma árvore por trecho favorece o eixo pelo custo quadrático da distância em pixels. A partir do R3, propagamos uma vez as restrições das entradas conectadas do R4 da mesma unidade do B0, respeitando o piso da saída e a precisão Float32. O D8 escolhe livremente os receptores. As seções registram as declividades concorrentes. Regras congeladas antes do ensaio em `configuration.json`, sem ajuste posterior.

## Resultados

Triplas em ordem de 1 / 5 / 10 ha. Indicadores por feição em `metrics.json`, `conditioned_metrics.json` e `balance.json`.

| Indicador | B0 | R3 | R4 | R5 |
|---|---:|---:|---:|---:|
| Contribuição (ha) | 431,35 | 270,13 | 340,72 | 428,36 |
| Fora da água mapeada (ha) | 421,00 | 269,62 | 337,64 | 418,00 |
| Células fluviais conectadas | 340 | 4054 | 4626 | 4361 |
| Fechamentos novos na margem | 0 | 55 | 38 | 2 |
| Estações cruzadas | 132/84/57 | 198/155/128 | 217/189/169 | 230/208/195 |
| Cruzamentos extras | 9/1/0 | 16/3/2 | 34/8/2 | 17/3/2 |
| Mediana ao eixo (m) | 13,35/12,34/13,93 | 5,58/3,94/3,81 | 9,36/7,29/7,57 | 4,29/3,23/3,08 |
| Componentes | 46/20/16 | 67/21/14 | 49/14/11 | 30/11/9 |
| Terminais internos | 30/14/10 | 39/14/7 | 27/7/4 | 18/5/3 |
| Entradas conectadas | 2/0/0 | 9/3/2 | 22/6/3 | 21/6/3 |
| Rede em água (%) | 80,0/83,0/83,2 | 80,6/87,7/91,2 | 82,9/89,7/92,2 | 83,3/90,2/92,8 |

**Somente os três trechos condicionados** abrangem 43,76 de 75,07 ha de água (58,3%). As nove unidades restantes preservam 31,31 ha de B0.

| Indicador nesses trechos | B0 | R3 | R4 | R5 |
|---|---:|---:|---:|---:|
| Primeira unidade de destino (ha) | 241,51 | 168,09 | 238,68 | 238,70 |
| Células conectadas | 326 | 3773 | 4345 | 4347 |
| Estações | 66/36/17 | 143/123/109 | 162/157/150 | 164/160/155 |
| Cruzamentos extras | 3/0/0 | 12/2/2 | 30/7/2 | 11/2/2 |
| Mediana ao eixo (m) | 13,97/12,76/14,37 | 4,00/3,35/3,16 | 8,03/7,10/7,03 | 2,96/2,47/2,38 |

A perda agregada de 265 células conectadas frente ao R4 combina −267 nas unidades preservadas em B0 e +2 nas condicionadas. O doador 507172 ainda alcança a saída, mas acumula 0,41 ha e sai da contagem a 1 ha. Nenhum tributário certificado do B0 ou conexão física interna ou externa foi perdido. Sem ciclos ou novos terminais fechados em água frente ao B0.

As 6.650 células terrestres recuperadas com rota verificada no R4 foram preservadas. Restam 455 perdas, dois fechamentos de margem em 660776423 e 660945739 e 18 trocas de 660776432 para 660776438. Por origem B0, a contribuição nos três trechos soma 238,52 ha. As 18 trocas explicam a diferença para a contagem por destino. Persistem 156 captações sem confirmação, incluindo as 152 atribuídas no R4 aos doadores 1388821, 775561 e 502886 (47, 69 e 36 células). A evidência insuficiente limita a cobertura. Os excessos de ramificação nos três limiares e os problemas de margem dentro da área tratada também indicam limitação algorítmica.

## Integridade

Mudança frente ao B0 em 41,95 ha, módulo médio de 0,824 m e máximo de 9,488 m. Exterior e NoData exatos. Repetição determinística e montagem em faixas de 7 e 128 linhas com contexto compartilhado passaram. Erro máximo antes da exportação de 1,14 × 10⁻¹³ m em ±800 m, tolerância de 10⁻⁸ m. Releitura Float32 DEFLATE sem arredondamento centimétrico preservou o grafo D8. Execução comparativa de 17,41 s, construção de 0,13 s e pico Python de 579 MB. OGR alertou sobre a ausência de tms_NZTM2000.json. O GeoPackage passou na verificação de EPSG 32722 e contagens.

Artefatos em `D:/teste_fathom_SR/S02-I17-R5-OUTLET-AND-BRANCHING-RESOLUTION/`. Verificação offline com `.venv/Scripts/python.exe -B scripts/resolve_fathom_outlets.py --verify`.

SHA256 `e8c8522233d49aed0cc033fd7832ab31c027a1a44f6769537e8a1a09c6cf8bce`. Próxima etapa **REPLACE_CURRENT_CONDITIONING_STRATEGY**.
