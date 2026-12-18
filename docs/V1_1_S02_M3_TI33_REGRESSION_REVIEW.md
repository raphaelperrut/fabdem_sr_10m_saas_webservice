# TI33 — revisão das regressões

**Recomendação B.** Retreinar o TI33 com perda geomorfológica e hidrológica em etapa posterior. Manter o DEM relativo e o contexto atuais. A revisão não treinou modelos nem alterou produção. Os domínios estão consumidos. As cotas PEC são condicionais à hipótese de metros, com datum, realização e códigos de vazios não autenticados.

## Geometria e controle

Os hashes dos arrays DEV, as janelas e as máscaras coincidiram. G01 usa linhas [0,128) e G02 colunas [0,128), cada uma com 81.920 pares válidos. Os RMSEs B0 são 3,944038 e 5,320182 m. A média dos dois RMSEs é 4,632110 m. O RMSE conjunto é √[(1.274.301,12 + 2.318.690,90) / 163.840] = 4,682935 m. Apenas a posição da raiz quadrada mudou.

A CNN tem 42 convoluções 3×3 no caminho mais longo (1 + 2×20 + 1), raio máximo 42. A média mascarada 33×33 acrescenta 16, totalizando 58 pixels de suporte físico, ou 117×117. É um limite de dependência, não uma estimativa de importância dos pixels. A média usa somente células válidas do próprio split. Os seis pares TRAIN continuam isolados das faixas, com guardas de 16 pixels e contexto cortado no limite do domínio. O preenchimento externo é zero no espaço normalizado.

Comparamos os núcleos 128×128 com halo CNN 42 a uma passagem única pelo domínio inteiro, com 58 pixels externos de zeros normalizados. Ambas usam o mesmo pré-processamento compartilhado. **Zero diferenças em 1.146.880 pixels**, inclusive nas duas faixas DEV. MAE, RMSE e todos os critérios comparáveis permaneceram idênticos. A fase deslocada original também tinha erro médio e p95 zero. A invariância vertical anterior foi preservada sem mudança do modelo.

| Domínio | MAE / RMSE TI33 em m, ambos os contextos | Estrutura | Emendas | Periodicidade | Hidrologia / LOW |
|---|---:|---|---|---|---|
| CONFIRM G01 | 1,882 / 2,472 | falha | falha | falha | falha / falha |
| CONFIRM G02 | 4,485 / 5,537 | passa | passa | passa | falha / falha |
| AP | 2,774 / 3,915 | falha | falha | passa | falha / falha |
| RS | 2,944 / 3,916 | falha | falha | falha | falha / falha |

Os testes de emendas medem também diferenças de gradiente em faixas fixas. Em G01 e RS houve piora inclusive além de 32 pixels. No AP, a faixa de 1–2 pixels do eixo X falhou no teste conjunto. Os aumentos espectrais acima de 0,01 m permaneceram na passagem contínua. Em G01, o residual domina o acréscimo de potência em X/128 (+0,0110 m de amplitude), enquanto a interação com o erro B0 domina X/32 (+0,0186 m). Em RS, Y/160 (+0,01032 m) aumentou apesar de interação negativa. Coincidência de frequência com a grade não prova artefato de montagem.

## Depressões e conectividade

Cada centro robusto tem pelo menos uma saída descendente na referência e oito diferenças absolutas superiores a 0,02 m. As transições comparam centros estritamente mais baixos que todos os vizinhos. Os mínimos robustos da referência ficam fora dessas contagens. Podem representar feições reais, mas a origem natural não é verificável só pelo DTM.

| Domínio | Mínimos da referência | B0 → TI33 | Adicionados / persistentes / removidos | Profundidade mediana dos adicionados (m) | Área associada (km²) | Taxa de adição emenda / interior |
|---|---:|---:|---:|---:|---:|---:|
| G01 | 1.147 | 213 → 2.511 | 2.473 / 38 / 175 | 0,360 | 1,5101 | 5,013% / 5,201% |
| G02 | 734 | 255 → 722 | 625 / 97 / 158 | 0,579 | 0,6826 | 0,797% / 0,711% |
| AP | 927 | 825 → 2.738 | 2.415 / 323 / 502 | 0,198 | 5,7211 | 0,695% / 0,690% |
| RS | 334 | 501 → 1.369 | 1.195 / 174 / 327 | 0,355 | 1,0133 | 0,306% / 0,317% |

A área soma componentes inundados contíguos que contêm centros adicionados, uma vez por componente. Pode incluir bacias preexistentes. Profundidades até o extravasamento usam inundação de oito vizinhos com borda aberta, apenas para diagnóstico. Taxas usam células robustas por zona, separando a borda externa das emendas internas pelo critério original de 32 pixels.

| Domínio | Perda local de descida B0 → TI33 | Perdas D8 adicionais / recuperadas | Violações de ordem B0 → TI33 | Amplitude local média 3×3 de P (m) | LOW média / p95 de abs(P) (m) |
|---|---:|---:|---:|---:|---:|
| G01 | 3.466 → 6.793 | 1.715 / 95 | 37,26% → 42,68% | 1,326 | 0,804 / 2,254 |
| G02 | 1.442 → 1.848 | 1.391 / 122 | 16,83% → 16,28% | 0,717 | 0,528 / 1,306 |
| AP | 6.800 → 10.547 | 3.267 / 473 | 16,06% → 18,13% | 0,333 | 0,330 / 0,736 |
| RS | 3.090 → 5.494 | 12.224 / 332 | 12,26% → 13,89% | 0,994 | 0,809 / 2,051 |

D8 suplementar segue a maior declividade estritamente descendente até a borda ou parada interna. Avalia somente origens com saída na referência. Planos podem interromper caminhos. A borda do recorte não é um exutório regional. Nos centros adicionados a correção média ficou 0,655 / 0,272 / 0,152 / 0,321 m abaixo dos vizinhos em G01 / G02 / AP / RS. Pequenas inversões podem eliminar a última saída mesmo onde o erro médio de gradiente melhora, como em G02.

## Revisão da perda

L0 pondera erro absoluto pontual, com pesos LOW 27,337 e HIGH 0,509. Não restringe diretamente derivadas ou ordenação. LOW excedeu os limites de média 0,05 m e p95 0,10 m em todos os domínios. A L1 existente soma identidade LOW (0,25), diferenças cardinais (0,25), ordem robusta com margem 0,02 m (0,125) e consistência de fase (0,25). Os três primeiros termos atacam os mecanismos observados. Fase já concorda e não oferece sinal relevante neste teste. A ordem por pares não garante conectividade D8, nem a L1 garante aprovação espectral. A eficácia do retreino continua não testada.

Resultados em `D:/teste_fathom_SR/S02-I16A-M3-TI33-REGRESSION-REVIEW/`. Verificação offline com `.venv/Scripts/python.exe scripts/review_sr_m3_ti33.py --verify`.

SHA256 `2f7c5cdd7ef54acb845c99656fef8af71e787be924f1f2b0cb717a918818227f`.
