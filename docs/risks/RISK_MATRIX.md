# Matriz de riscos e gates go/no-go

## Objetivo

Definir riscos técnicos, científicos, operacionais e legais que bloqueiam ou restringem avanço do POC para beta. O avanço não pode depender apenas de RMSE/MAE ou inspeção visual.

## Severidade

| Severidade | Significado |
|---|---|
| P0 | Bloqueia demo pública, beta ou claim científico até mitigação ou aceite formal. |
| P1 | Bloqueia beta privado ou uso operacional mais amplo se não houver mitigação planejada. |
| P2 | Deve ser monitorado, mas não bloqueia avanço inicial se documentado. |

## Matriz

| ID | Severidade | Risco | Sinal de alerta | Mitigação | Owner técnico | Gate |
|---|---|---|---|---|---|---|
| R-001 | P0 | Produto ser interpretado como MDT observado de 10 m | Linguagem de produto promete acurácia nominal ou equivalência a dado medido | Usar sempre “MDT-SR 10 m derivado”, explicitar limitações no README, API, UI e QA | Produto + Ciência | No-go se README/UI/API fizerem claim indevido |
| R-002 | P0 | Alucinação de microrelevo | Saída adiciona estruturas sem suporte no FABDEM, referência ou domínio | Comparar contra bilinear/bicubic, revisar hillshade, usar QA de plausibilidade e benchmark por domínio | Ciência + ML | No-go se artefatos grosseiros forem recorrentes |
| R-003 | P0 | Transferência de textura óptica para elevação | Padrões de vegetação, água ou borda urbana aparecem como relevo | Ablation com/sem Sentinel-2, métricas geomorfológicas e warnings por domínio | Ciência + ML | No-go se ablation indicar viés forte não mitigado |
| R-004 | P0 | Entrada raster inválida ou desalinhada | CRS ausente, transform inválido, resolução incompatível, nodata excessivo | Validação antes da fila, políticas configuráveis e falhas com código de domínio | Geo + Application | No-go se input inválido consumir processamento caro |
| R-005 | P0 | Contrato de canais incorreto | Ordem RGB/NIR/NDVI/máscara muda sem falha explícita | `input_schema.json`, teste de contrato e metadata por job | ML + QA | No-go se canal puder trocar silenciosamente |
| R-006 | P0 | Checkpoint sem rastreabilidade | Peso usado sem hash, versão ou origem documentada | Model card, hash SHA256, versão semântica e smoke manual | ML Governance | No-go se checkpoint real não tiver hash registrado |
| R-007 | P0 | Licença incompatível com SaaS | Dados, modelo, checkpoint ou provider têm termos incompatíveis | Revisão de licenças antes de beta comercial e registro em metadata | Legal + Produto | No-go comercial até revisão formal |
| R-008 | P1 | Falta de cena Sentinel-2 válida | Nebulosidade persistente ou cobertura insuficiente | Erro recuperável, sugestão de ampliar janela e provider alternativo planejado | Geo | Restrição por AOI/janela |
| R-009 | P1 | Custo computacional imprevisível | Jobs grandes saturam CPU, memória, storage ou quota externa | Limites de área, timeout, quotas, fila e medição de custo por km² | Platform | Beta privado somente com limites ativos |
| R-010 | P1 | Provider externo instável | Rate limit, autenticação, mudança de dataset ou indisponibilidade | Porta `SatelliteImageryProvider`, fake provider no CI, retry controlado | Infrastructure | Beta com fallback operacional documentado |
| R-011 | P1 | QA insuficiente | Output tem NaN/Inf, CRS incorreto ou estatística absurda | Quality gates de raster, `qa_report.json` e falha `failed_quality_gate` | QA + Geo | Output inválido não pode ser entregue como sucesso |
| R-012 | P2 | UX induzir uso acrítico | Usuário baixa raster sem abrir QA ou ler warnings | Warnings visíveis antes do download, selo experimental e microcopy claro | Produto | Monitorar em beta |
| R-013 | P2 | Retenção inadequada de dados | Inputs e outputs ficam retidos sem política clara | Política de retenção e exclusão por job | Security + Ops | Exigir antes de produção |

## Gates go/no-go

### Gate POC -> MVP técnico

Go somente se:

- README, índice, ADR, model card e matriz de riscos existirem.
- Produto estiver descrito como derivado e experimental.
- Escopo excluído estiver claro.
- Checkpoint tiver estratégia de hash, versionamento e armazenamento fora do repositório principal.
- CI documental validar estilo Markdown e links internos.

### Gate MVP técnico -> beta privado

Go somente se:

- Nenhum risco P0 estiver sem owner ou decisão explícita.
- Entrada raster inválida falhar antes de processamento caro.
- Stack tiver exatamente 7 canais conforme contrato.
- Fake provider e fake model permitirem CI determinístico.
- Output final tiver QA mínimo, sem NaN/Inf fora de máscara, CRS e transform corretos.
- Baseline bilinear/bicubic existir para comparação inicial.
- Licenças de dados, providers e checkpoint estiverem revisadas para o tipo de uso planejado.

### No-go ou restrição

Restringir ou bloquear avanço se ocorrer qualquer caso abaixo:

- Melhora apenas visual sem ganho mensurável contra baseline.
- Melhora em RMSE/MAE sem melhoria downstream relevante quando o uso declarado depender de drenagem.
- Erros sistemáticos em áreas planas, úmidas ou urbanizadas.
- Forte transferência de textura óptica para relevo.
- Custo computacional inviável por km².
- Ausência de hash ou origem verificável do checkpoint real.
- Licença incompatível com o modo de distribuição ou operação.

## Métricas mínimas

| Categoria | Métricas mínimas |
|---|---|
| Validade raster | CRS presente, transform válido, resolução esperada, bounds finitos, nodata controlado |
| QA numérico | NaN/Inf, min/max plausível, histograma, variação local, estatísticas por canal |
| Comparação contra baseline | FABDEM bilinear 10 m, FABDEM bicubic 10 m, modelo v0, modelo v0 com QA mínimo |
| Geomorfologia | slope, curvatura, roughness/TRI, estabilidade por domínio |
| Hidrologia quando aplicável | continuidade de drenagem, deslocamento lateral, desconexões, precision/recall com referência adequada |
| Operação | tempo por km², memória, tamanho de artefatos, taxa de falha recuperável |

## Domínios geomorfológicos com cautela inicial

- Áreas planas com baixa amplitude altimétrica.
- Áreas úmidas e sazonalmente inundáveis.
- Florestas densas com forte sinal óptico e baixa visibilidade do terreno.
- Áreas urbanizadas com textura óptica dominante.
- Encostas íngremes com sombra, nuvem ou geometrias complexas.
- Regiões onde FABDEM de entrada tenha artefatos ou correções insuficientes.

## Referências internas

- [Premissas críticas e escopo](../01_PREMISSAS_CRITICAS_E_ESCOPO.md)
- [Pipeline geoespacial e ML](../04_PIPELINE_GEOESPACIAL_ML.md)
- [Model card v0](../model_cards/deepdem-fabdem-s2-v0.md)
- [Checklist de release](../release/RELEASE_CHECKLIST.md)
