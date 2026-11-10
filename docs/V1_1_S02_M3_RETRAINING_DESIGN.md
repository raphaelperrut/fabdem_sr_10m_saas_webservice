# S02-I16A-M3-R0 · Pré-registro de retreinamento real 30 → 10 m

## 1. Objetivo

Isolar os efeitos da família de arquitetura e da função objetivo sob supervisão real comum. Definir os requisitos de aquisição, a seleção em DEV e uma confirmação independente antes de materializar o corpus.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`. O HEAD e a referência local `origin/feature/hydrology-sr-v1.1` foram autenticados em `7bba8c0bdad57401da649dfad7a64d5a0a21fc89`.

## 3. Evidência final de M2

I15 passou com `ACCEPT_PROXY` no holdout independente. I16A retornou `FAIL` e `REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID`. I16A-DIAG passou como diagnóstico. R1 e R2 retornaram `NO_ACCEPTABLE_CANDIDATE`. O manifesto científico é o de **R2 run02**, SHA-256 `c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7`.

O checkpoint congelado é `D:/teste_fathom_SR/S02-I14B/run01/selected_checkpoint.pt`, época 49 e passo 3724, SHA-256 `1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f`. A autenticação confere os bytes e os metadados selados, sem desserializar o modelo.

| Disposição final | Estado |
| --- | --- |
| `M2_PROXY_STATUS` | `ACCEPT_PROXY` |
| `M2_REAL_30_TO_10_STATUS` | `REJECT_REAL_TRANSFER` |
| `M2_INFERENCE_REMEDIATION_STATUS` | `EXHAUSTED_WITHOUT_ACCEPTABLE_CANDIDATE` |
| `M2_PRODUCTION_STATUS` | `NOT_ACCEPTED` |

## 4. Por que M3 é necessário

As intervenções de geometria e fusão esgotaram suas alternativas elegíveis. P4, a média de quatro fases, falhou no Gate F nas nove ROIs. A periodicidade persistiu nos dois oráculos sem tiling interno, e os erros geomorfológicos interiores continuaram presentes. A evidência motiva intervenção em treinamento e arquitetura.

## 5. Limite da recursão de escala

O sinal útil que M2 aprendeu em 90 → 30 m e o resultado positivo em I15 sustentam a conclusão proxy. A falha técnica observada na transferência real impede usar essa recursão como única supervisão científica de M3.

## 6. Reserva PEC

Os valores de elevação de `D:/teste_fathom_SR/referencias/amapa/` e `D:/teste_fathom_SR/referencias/rio_grande_do_sul/` ficam cegos e reservados. As fontes e suas áreas são excluídas de TRAIN, DEV, CONFIRM, calibração, normalização e seleção. A exclusão espacial usa somente metadados.

## 7. Supervisão primária real

Cada par combina Fathom real de aproximadamente 30 m com uma fonte independente de terreno a 10 m ou mais fina. A tarefa é `REAL_FATHOM_30_TO_REFERENCE_10_RESIDUAL`. A inexistência de fonte elegível bloqueia a supervisão primária.

## 8. Qualificação de fonte

Autenticar linhagem, resolução nativa, CRS, unidades horizontal e vertical, precisão, NoData, licença e sobreposição com Fathom e Sentinel-2. Exigir datum vertical compatível com Fathom ou conversão determinística autenticada, com parâmetros, grades e versões congelados. Datum incompatível ou desconhecido produz `SOURCE_BLOCKED_VERTICAL_DATUM`. A conversão para metros e para o datum de Fathom precede a agregação. Ajustes de offset por tile ficam fora deste contrato.

## 9. Construção de T10

Usar uma grade métrica norte-acima de 10 m por grupo, ancorada na origem do CRS e congelada antes dos resíduos. Copiar células válidas coincidentes ou calcular média ponderada pelas áreas de interseção, exigindo cobertura válida completa da célula destino. Para razão inteira alinhada, usar a média de todas as células nativas. Sharpening e interpolação cúbica são proibidos.

## 10. Entrada Fathom real

`F30` são os bytes da fonte de implantação, com versão e janelas autenticadas. `B10` é F30 interpolado bilinearmente diretamente nos centros de T10, com todo o suporte de peso não nulo válido. A validade do DEM de saída vem de B10. A avaliação usa a interseção válida de B10 e T10.

## 11. Resíduo

`R_target = T10 - B10`, `B0 = B10` e `SR_pred = B10 + P_m`, onde `P_m = TARGET_SCALE × saída_normalizada`.

## 12. Papel auxiliar do proxy

Apenas as partes TRAIN/DEV usadas antes de I15 podem servir a um protocolo auxiliar separado e sujeito ao contrato histórico. A matriz R0 usa exclusivamente supervisão real. I15 está consumido e fechado.

## 13. Divisão e vazamento

Atribuir grupos geográficos a TRAIN, DEV e CONFIRM antes de extrair patches. Agrupar aquisições sobrepostas, excluir as nove ROIs históricas e auditar interseções das referências e das janelas no espaço fonte de Fathom, incluindo halos e stencil bilinear. O buffer recomendado é 2,24 km. Congelar polígonos, grades, inventário e partição com hashes. Tentar cobrir relevo plano, moderado, íngreme, vales e áreas costeiras/aquáticas, registrando as lacunas.

## 14. M3_CONFIRM

Reservar ao menos dois grupos geográficos inéditos, com pelo menos oito blocos contíguos de 640 × 640 px no total e suporte a todos os endpoints. Para DEV, exigir ao menos seis grupos e oito blocos. O inventário e os alvos de CONFIRM ficam sob selo até o congelamento da seleção.

## 15. Canais

Ordem B10, Red, Green, Blue, NIR, NDVI, validade DEM. A política Sentinel reaproveita a busca paginada e o desempate determinístico de I09, com janela de agosto de 2026 e um item por bloco. Exigir 95% de cobertura conjunta das bandas sobre B10 válido. Aplicar refletância ×0,0001 uma vez e calcular `(NIR - Red) / (NIR + Red + 1e-6)` sem clipping. O canal 7 é binário, com 1 para DEM válido.

## 16. Normalização

Ajustar médias e desvios populacionais por canal válido nos cores canônicos únicos de TRAIN. Preencher canais inválidos com zero no espaço normalizado e preservar a máscara binária. Usar RMS do resíduo físico válido em TRAIN para TARGET_SCALE. Persistir os três artefatos com hashes. Reportar quantis, frações válidas, caudas, desvios normalizados e distribuição estratificada dos resíduos. As estatísticas de CONFIRM só são emitidas após sua abertura autorizada.

## 17. A0

SMP 0.5.0, U-Net ResNet34, entrada 7 e saída residual 1, `encoder_weights=None`, BatchNorm e decoder nearest. O encoder desce 160 → 80 → 40 → 20 → 10 → 5 por convolução inicial, max pool e blocos com stride 2 e atalhos projetados. O decoder interpola para 10, 20, 40, 80 e 160, com convoluções stride 1. O JSON especifica kernels, strides, skips e padding. Total de 24.448.913 parâmetros treináveis.

## 18. A1

CNN de resolução plena com stem e head 3 × 3, 20 blocos residuais de duas convoluções e largura 264. Todas as convoluções têm stride, padding e dilatação iguais a 1. A largura minimiza a distância absoluta a A0 entre múltiplos de oito de 8 a 512, com desempate pela menor largura. Total de 25.120.393 parâmetros, dentro de 0,5–1,5 × A0. Se o ensaio de memória do batch pareado falhar, emitir `A1_TECHNICALLY_INFEASIBLE` e parar a finalização da arquitetura para redesenho explícito.

## 19. Pergunta causal da arquitetura

A0 versus A1 testa a troca de família, incluindo a remoção da hierarquia de resoluções. A resposta permite associar a família à sensibilidade a fase e à periodicidade do erro sob supervisão comum. A arquitetura nova fica sujeita aos mesmos gates.

## 20. L0

Reutilizar a equação e a redução de M2. O peso é `0.5/P_LOW` ou `0.5/P_HIGH`, ajustado em TRAIN e persistido com as frequências. A fronteira física inclusiva de LOW é 0,10 m. A perda é a soma dos desvios absolutos normalizados ponderados, dividida pela soma dos pesos dos pixels válidos.

## 21. L1

A combinação fixa usa L0, identidade, gradiente, ordem e fase com coeficientes 1, 0,25, 0,25, 0,125 e 0,25. As escalas auxiliares são ajustadas somente em TRAIN. A identidade penaliza o resíduo predito absoluto em LOW. Os contratos proíbem termos adversariais, perceptuais, suavização genérica e supressão cega de frequências.

## 22. Geomorfologia na perda

O gradiente mede erro de diferenças finitas nos pares válidos à direita e abaixo. A ordem usa pares válidos nos oito vizinhos com `abs(dT) > 0.02 m`. O hinge `relu(0.02 m - sign(dT) * dSR)` preserva a direção com margem robusta e penaliza inversões.

## 23. Consistência de fase

O deslocamento fixo é (64, 64) px sobre a mesma meta-região. Com suportes de 160 px e cores de 128 px, o quadrado comum de 64 px é `[80:144, 80:144]` na vista canônica e `[16:80, 16:80]` na deslocada. Medir diferença absoluta de resíduos preditos sobre os mesmos pixels físicos válidos e dividir pela escala de TRAIN.

Os 64 px são múltiplos do stride total 32 de A0. O ensaio mede a mudança de contexto do tile na mesma fase da malha do encoder. O Gate F avalia os modos de 16 e 32 px separadamente no erro.

## 24. Matriz causal 2 × 2

| Candidato | Arquitetura | Objetivo |
| --- | --- | --- |
| M3_C0 | A0 | L0 |
| M3_C1_OBJECTIVE | A0 | L1 |
| M3_C2_ARCH | A1 | L0 |
| M3_C3_ARCH_OBJECTIVE | A1 | L1 |

C1 − C0 mede o efeito da função objetivo em A0. C2 − C0 mede a troca de arquitetura sob L0. A diferença entre os efeitos de L1 nas duas arquiteturas mede a interação. M2 continua como referência histórica congelada e sua supervisão difere da matriz.

## 25. Política comum de treinamento

Os quatro candidatos começam do zero com semente 42 e usam os mesmos tensores, normalização, meta-regiões de 224 px, batch de duas vistas ordenadas e ausência de augmentação. Adam com LR 10⁻⁴, no máximo 50 épocas e paciência 7 por melhora estrita de MAE macro DEV. Empates de checkpoint ficam com a época mais antiga. Os gates são aplicados ao checkpoint de menor MAE macro de cada candidato, sem substituição por outra época.

## 26. Gates em DEV

Exigir MAE e RMSE macro menores que B0, mediana de melhora relativa de pelo menos 5%, melhora estrita em pelo menos 70% dos blocos e IC95 superior ≤ 0 no bootstrap pareado por grupo, com 10.000 réplicas. Cada bloco tem peso igual. Para inclinação, rugosidade, curvatura e relevo local, permitir até 2% de regressão de MAE contra T10 por bloco. Se o zero exato for fisicamente aplicável, preservar MAE zero onde B0 já for exato. Aplicar também os gates técnicos de finitude, grade, NoData, cobertura, determinismo, otimização e autenticação.

## 27. Periodicidade e fase

Gate F compara os erros do candidato e de B0 contra T10. Nos eixos x e y, o aumento de amplitude em 16, 32, 128 e 160 px deve ser ≤ 0,01 m. Os testes de costura usam os operadores históricos no erro, com limites de 0,02 m/px para costura e bins de primeira diferença e 0,04 m/px para salto derivativo. Exigir suporte nos limites individuais e agregados. Na comparação de fases, exigir média ≤ 0,02 m e p95 ≤ 0,10 m por bloco. Na identidade em LOW, exigir média ≤ 0,05 m e p95 ≤ 0,10 m.

## 28. Hidrologia

Gate E usa stencil válido 3 × 3 e domínio de referência com oito diferenças absolutas > 0,02 m e ao menos um vizinho mais baixo em T10. Contar pits falsos e perdas de ordem de descida de cada produto no mesmo suporte. Exigir contagens ≤ B0 por bloco, inclusive no subconjunto interior. Reportar separadamente interior, proximidade de costura e borda.

## 29. Elegibilidade

Todos os gates são eliminatórios. Suporte obrigatório ausente impede aprovação. Se nenhum candidato for elegível, registrar `NO_ACCEPTABLE_CANDIDATE`, manter CONFIRM selado e seguir para `M3_FAILURE_DIAGNOSIS`.

## 30. Ordem de seleção

Entre elegíveis, comparar MAE macro, RMSE macro, quantidade de falhas periódicas, inversões hidrológicas, discordância de fase, custo em MACs e simplicidade da intervenção, nessa ordem. Fixar um único vencedor.

## 31. Confirmação única

Congelar checkpoint, arquitetura, loss, normalização, escala, horizonte, geometria de inferência e hashes do inventário e do avaliador. Abrir CONFIRM uma vez e aplicar os mesmos gates sem reajuste. Uma falha encerra a progressão a partir desse conjunto de confirmação.

## 32. Regressão histórica

Somente após CONFIRM passar, executar as nove ROIs históricas com o candidato congelado como `HISTORICAL_REGRESSION_SUITE`. As ROIs já foram observadas no desenvolvimento.

## 33. Abertura PEC

A abertura dos MDTs reservados exige CONFIRM aprovado, regressão histórica executada e modelo congelado. Qualquer ajuste posterior ao acesso PEC exigirá outra referência PEC independente.

## 34. Isolamento de condicionamento

A inferência científica compõe B10 com o resíduo bruto de core único. Nivelamento de corpos d’água, burn, breach e fill pertencem a ablações separadas.

## 35. Artefatos

O [script](../scripts/design_sr_m3_retraining.py) serializa quatro contratos, o manifesto de design e a decisão em `outputs/diagnostics/S02-I16A-M3-R0-retraining-design/run01/`. O manifesto fixa SHA-256 dos quatro contratos. A decisão e este relatório fixam o digest do manifesto.

| Artefato | SHA-256 |
| --- | --- |
| `m3_retraining_design.json` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| `m3_loss_contract.json` | `8ab8bbc5d2b3e20fc57aab1e2dd2d5093ebf7cea8d6c30f6557631b086f250a8` |

## 36. Validação

Executar `.venv/Scripts/python.exe scripts/design_sr_m3_retraining.py --verify` para autenticar HEAD, referência local de origin, recibos históricos, checkpoint congelado e bytes dos contratos em modo somente leitura. Os [testes](../tests/unit/test_sr_m3_retraining_design.py) cobrem contagem e forma das arquiteturas, casos sintéticos de perda, correspondência entre fases, adulteração de artefatos e preservação de mtimes. Os padrões estáticos incluem constante, plano, impulso, checker e senoides de 16, 32, 128 e 160 px.

Resultado de R0. Os 14 testes novos e 39 testes históricos selecionados passaram. Ruff, a checagem de formato dos arquivos Python novos, `git diff --check` e `--verify` passaram.

## 37. Limitações

R0 estabelece a metodologia. A fonte elegível, a disponibilidade espacial e temporal, a qualificação vertical e a viabilidade de memória de A1 ficam pendentes. O teste completo de integridade sintética das arquiteturas no perfil escolhido é pré-requisito do treino. O desempenho de M3 em acurácia, periodicidade e produção ainda é desconhecido.

## 38. Decisão

`M3_R0_STATUS=PASS_DESIGN_ONLY`. Supervisão primária `REAL_FATHOM_30_TO_INDEPENDENT_10`. Quatro candidatos, confirmação independente obrigatória e PEC cego. Zero forwards reais, passos de treino, passos de otimizador ou downloads em R0. `PRODUCTION_CHANGE=false`.

## 39. Próxima etapa

`S02_I16A_M3_SOURCE_ACQUISITION_AND_QUALIFICATION`. Identificar e qualificar novas fontes, autenticar cobertura de Fathom e Sentinel e montar o inventário elegível. Na ausência de fonte qualificada, registrar `M3_REAL_SUPERVISION=BLOCKED`.
