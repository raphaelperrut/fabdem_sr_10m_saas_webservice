# S02-I18 — Condicionamento por grafo em Rio do Sul

**INFEASIBLE_HYDRAULIC_CONSTRAINTS**. Nenhum dos três trechos atendeu simultaneamente às restrições congeladas. A saída Float32 preserva o B0 em todas as 12 unidades (75,07 ha). A área condicionada é zero. Não houve ganho visual ou quantitativo.

## Método e limites

HEAD `430a6bf0a55367a99f9b83b7714e32d733c9f8d9`. R5, superfícies, máscaras, receptores, acumulações e resultados anteriores autenticados. Os eixos e saídas locais foram inferidos com a rede Fathom e polígonos © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. A faixa externa de 25–40 m não certifica o exutório regional. Não havia evidência de braços secundários independentes nos três trechos. As outras nove unidades permaneceram em B0 por ambiguidade hidráulica ou falta de suporte.

Construímos um grafo acíclico por trecho com custo de distância ao eixo e penalidade para avanço contrário ao escoamento. A programação linear esparsa minimiza a soma de desvios absolutos do B0. Cada aresta estrita deve superar todas as alternativas D8 por dois passos de precisão Float32 por célula, com comprimentos de 10 ou 10√2 m. As superfícies terminais sem queda usam a regra original de propagação em plano. As margens e a terra são fixas. A política exige preservar as recuperações verificadas e proíbe admitir novos contribuintes sem evidência. O arquivo de configuração e seus hashes foram congelados antes da comparação.

## Conflitos

| Trecho | Arestas estritas / células planas | Entrada protegida | E / N em EPSG 32722 (m) | Cota (m) | Vizinhas sem contribuição no B0 |
|---|---:|---:|---:|---:|---:|
| 660776423 | 3023 / 128 | 502886 | 640715 / 6992925 | 329,0 | 3 |
| 660776438 | 475 / 224 | 775561 | 636165 / 6991015 | 329,5 | 5 |
| 660945739 | 484 / 42 | 1357352 | 633975 / 6986945 | 331,0 | 2 |

Em cada linha, a entrada e as vizinhas pertencem ao mesmo componente plano terrestre fechado do B0, fora dos polígonos. No D8 congelado, uma saída descendente acessível propaga drenagem pelo plano inteiro. Em caso de empate fechado, o terminal da rota exigida tem índice menor que as células terrestres desse componente. Manter a recuperação até a saída e manter as vizinhas sem contato com água impõe decisões opostas ao mesmo componente. Esses dez pixels locais não medem toda a área de montante afetada.

O HiGHS também declarou inviáveis os três problemas de cotas. O diagnóstico de folgas localizou conflitos entre declividades concorrentes, limites de margem e planos terminais, inclusive na célula 407127 do primeiro trecho. As folgas são diagnósticas e não constituem uma lista mínima de causas. Nenhuma solução relaxada foi aplicada. O resultado vale para estes grafos, máscaras, referência de contribuição e regras de empate. Não demonstra inviabilidade de todo método por grafo.

## Comparação funcional

Triplas na ordem 1 / 5 / 10 ha. Células conectadas e área contribuinte independem do limiar de vetorização.

| Indicador | B0 | HF | R3 | R5 | I18 |
|---|---:|---:|---:|---:|---:|
| Contribuição (ha) | 431,35 | 278,35 | 270,13 | 428,36 | 431,35 |
| Células conectadas | 340 | 83 | 4054 | 4361 | 340 |
| Estações cruzadas | 132/84/57 | 89/39/23 | 198/155/128 | 230/208/195 | 132/84/57 |
| Mediana ao eixo (m) | 13,35/12,34/13,93 | 24,78/20,02/15,77 | 5,58/3,94/3,81 | 4,29/3,23/3,08 | 13,35/12,34/13,93 |
| Cruzamentos extras | 9/1/0 | 17/1/0 | 16/3/2 | 17/3/2 | 9/1/0 |
| Componentes | 46/20/16 | 81/25/17 | 67/21/14 | 30/11/9 | 46/20/16 |
| Rede em água (%) | 80,0/83,0/83,2 | 68,5/73,1/72,1 | 80,6/87,7/91,2 | 83,3/90,2/92,8 | 80,0/83,0/83,2 |

Nos 43,76 ha elegíveis, I18 reproduz as 326 células conectadas do B0 frente às 4.347 do R5. Não há subconjunto condicionado para pontuar. No domínio completo, 421,00 ha contribuem fora da água mapeada. O retorno ao B0 perdeu 6.834 de 6.907 rotas recuperadas no R4 segundo a definição anterior. A contagem de contatos iniciais não equivale à continuidade até a saída.

Em `montage.png`, a 1 ha, I18 repete as interrupções do B0 no trecho 660945739. O R5 mostra uma linha mais contínua. O recorte 660776423 inclui os cruzamentos duplos do R5 na estação 1120 m. A redução de ramificações no I18 acompanha a perda de continuidade. Os seis perfis e os painéis cartográficos de I18 coincidem com o B0. Ver `profiles.png`, `details.png` e `comparison_3.png` a `comparison_6.png` para os códigos 3, 5 e 6.

Sem alteração de cota, perda física, nova captura, troca de destino, novo fechamento, ciclo ou mudança de receptor após releitura DEFLATE. Isso comprova a integridade da saída de contingência. Não houve superfície otimizada viável para testar após quantização real. Os testes sintéticos cobrem essa etapa. Execução em 28,43 s, pico Python de 654 MB. OGR avisou sobre tms_NZTM2000.json ausente. O GeoPackage passou nas verificações de CRS e contagens.

## Próxima etapa

**TARGETED_HYDRAULIC_VALIDATION_OF_MIXED_FLATS**. Verificar as três entradas e suas áreas de montante com evidência hidráulica independente para decidir se as captações são legítimas. Não ajustar limiares usando essas janelas exploratórias. Sem afirmação de acurácia independente, resolução efetiva de 10 m ou aprovação operacional.

Artefatos em `D:/teste_fathom_SR/S02-I18-GRAPH-CONSTRAINED-HYDRO-ENFORCEMENT/`. Execução por `scripts/graph_fathom_hydro.py` com `--freeze`, `--run` e verificação offline `--verify`.

SHA256 do resultado `26c3981f760ffdf2ea791454bdbbbe163c1b0a82b85c3ad36cf967cb5bb020fa`.
