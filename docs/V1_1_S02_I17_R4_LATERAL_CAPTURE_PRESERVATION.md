# S02-I17-R4 — Preservação da contribuição lateral

**PARTIAL_LATERAL_RECOVERY** · Rio do Sul · D8 convencional em grade de 10 m.

O R4 recuperou 43,8% do déficit líquido do R3. O alinhamento piorou em relação ao R3 nos três limiares e persistem fechamentos e ramificações paralelas. Sem aprovação operacional ou para mosaico completo.

## Origem do déficit

A reprodução dos indicadores anteriores usou grafos, acumulações, máscaras e saídas congelados. A contribuição conta pixels externos às máscaras autorizadas que alcançam água. A conectividade interna conta células fluviais com rota até a saída de referência. Um aumento da segunda pode coexistir com perda da primeira.

O R3 perdeu 16.154 contribuintes do B0 e ganhou 32, com déficit líquido de 161,22 ha. As 20 trocas de primeira unidade (0,20 ha) entram nos dois totais e persistem no R4. As 55 células terrestres fechadas estão na margem imediata. Entradas do B0 nesse subconjunto representam 4.505 contribuintes perdidos. O rastreamento encontrou 405 primeiras divergências e 67 terminais no R3.

Cada perda foi atribuída uma vez à última aresta seca do B0 antes da água. Das 219 entradas, 153 sofreram elevação do contato em trechos elegíveis (101,57 ha), 42 careciam de saída verificada (57,36 ha) e 24 não apresentavam elevação direta (2,61 ha). A falta de evidência de saída não demonstra drenagem espúria no B0. Há 986 pixels perdidos dentro de polígonos fluviais completos além dos recortes autorizados.

## Intervenção e balanço

Após o diagnóstico, congelamos uma passagem por ordem decrescente de área perdida, com desempate pela posição da célula. Nos quatro trechos elegíveis, buscamos o menor rebaixamento total em caminho aquático não ascendente, preservando a cota mínima do contato do B0 e o receptor externo. O passo vertical usa a precisão local Float32. Exigimos retorno à mesma unidade, passagem pela saída interna e faixa externa e preservação das conexões protegidas. Sem tentativa alternativa.

Foram aceitos 29 caminhos que também reconectaram 91 outras entradas. O rebaixamento atingiu 579 células de água (5,79 ha), com média de 0,4234 m e máximo de 0,8526 m. Nenhum contribuinte do R3 foi perdido. Dos 70,59 ha adicionais, 69,07 ha retornaram à unidade original com rota verificada, dos quais **66,50 ha** ficaram fora da água mapeada. Os 1,52 ha de captação nova têm origem hidráulica incerta e ficam fora da recuperação.

| Unidade OSM | Recuperado (ha) | Perda restante (ha) |
|---|---:|---:|
| 660776423 | 10,60 | 2,65 |
| 660776438 | 9,78 | 0 |
| 660945739 | 48,69 | 1,90 |
| 660993230 | 0 | 30,56 |
| 660776432 | 0 | 56,92 |
| 530348132 e 530348139 | 0 | 0,44 |

Restam 92,47 ha brutos. Faltou saída verificada para 57,36 ha, a rota proposta não comprovou continuidade para 33,62 ha, a entrada D8 falhou em 1,13 ha e não houve elevação direta em 0,36 ha. Os ganhos de 1,84 ha frente ao B0 reduzem o déficit líquido para 90,63 ha.

## Comparação nas mesmas janelas

Triplas em ordem de 1 / 5 / 10 ha. As estações são 301 em cada limiar.

| Indicador | B0 | HF integrado | R3 | R4 |
|---|---:|---:|---:|---:|
| Contribuição (ha) | 431,35 | 278,35 | 270,13 | 340,72 |
| Células fluviais D8 conectadas | 340 | 83 | 4054 | 4626 |
| Conexões laterais verificadas | 2/0/0 | 0/0/0 | 9/3/2 | 22/6/3 |
| Componentes | 46/20/16 | 81/25/17 | 67/21/14 | 49/14/11 |
| Segmentos terminais internos | 30/14/10 | 57/17/8 | 39/14/7 | 27/7/4 |
| Estações cruzadas | 132/84/57 | 89/39/23 | 198/155/128 | 217/189/169 |
| Cruzamentos paralelos extras | 9/1/0 | 17/1/0 | 16/3/2 | 34/8/2 |
| Distância mediana ao eixo (m) | 13,35/12,34/13,93 | 24,78/20,02/15,77 | 5,58/3,94/3,81 | 9,36/7,29/7,57 |
| Rede em água (%) | 79,96/82,98/83,22 | 68,51/73,05/72,13 | 80,58/87,69/91,21 | 82,90/89,66/92,18 |

Mantidas as conexões físicas internas e externas do R3 (6.495 e 5.372), sem ciclos, novas trocas de unidade ou fechamentos terrestres adicionais. Persistem 38 células fechadas frente ao B0, 30 delas em 660993230. A 1 ha, os cruzamentos extras em 660776423 passaram de 4 para 23. Falharam os limites congelados de distância frente ao R3 e de paralelismo frente ao B0 nos três limiares.

## Robustez e rastreabilidade

Float32 com DEFLATE preservou receptores, acumulações, destinos e conexões após releitura. Arredondar a água ao centímetro mudou 2.168 receptores e reduziu as células conectadas a 3.779. Evitar esse arredondamento. Repetição determinística, partições de 7 e 128 com contexto comum, NoData e exterior exato passaram. Erro máximo de translação nas rotas aceitas de 1,14 × 10⁻¹³ m para ±800 m, tolerância de 10⁻⁸ m. Execução de 44,53 s, incluindo 24,58 s de correção, com pico de 557 MB no processo Python.

Janelas exploratórias já consumidas. Eixos derivados do Fathom e polígonos © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL) servem como insumos, sem validação independente. Próxima etapa **REVIEW_UNRESOLVED_OUTLETS_AND_BRANCHING** para revisar a confluência sem tratamento, saídas de reservatórios sem mapeamento e ramificações.

Artefatos em `D:/teste_fathom_SR/S02-I17-R4-LATERAL-CAPTURE-PRESERVATION/`. Consultar `metrics.json` por feição e `attribution.json` por causa. Verificação offline com `.venv/Scripts/python.exe scripts/preserve_fathom_lateral_capture.py --verify`.

SHA256 do resultado `e63ed3430efce451c31d1780d3cb2aa67775bd30aed311637a54333233f7386c`.
