# Checklist de revisão UX do MVP

## Como usar

Este checklist deve ser revisado antes de mergear mudanças de interface, microcopy ou contrato visual.
Cada item deve ser marcado por revisão humana ou por teste automatizado quando aplicável.

## Fluxo

- [ ] O usuário cria um job em até três etapas visíveis.
- [ ] A etapa 1 tem uma ação primária clara para upload e validação.
- [ ] A etapa 2 mostra status e timeline sem exigir conhecimento de fila, worker ou storage.
- [ ] A etapa 3 mostra raster, QA report e metadata como resultados principais.

## Honestidade técnica

- [ ] A interface afirma que o resultado é derivado e experimental.
- [ ] A interface não promete MDT oficial de 10 m.
- [ ] A interface não promete equivalência a LiDAR.
- [ ] A interface orienta validação local para decisão crítica.

## Estados e erros

- [ ] Existem estados `empty`, `validating`, `queued`, `processing`, `completed`,
  `recoverable_failure` e `blocking_failure`.
- [ ] Cada erro mostra código técnico, causa provável e próxima ação.
- [ ] Warnings não bloqueantes são visíveis antes do download.
- [ ] Falhas bloqueantes impedem download de output inválido.

## Escopo MVP

- [ ] A UI não exibe tile size, overlap, GPU, checkpoint ou provider interno.
- [ ] A UI não oferece treinamento, fine-tuning ou seleção avançada de modelo.
- [ ] Configurações avançadas ficam fora do MVP e não aparecem como etapa do fluxo principal.

## Acessibilidade

- [ ] Estados não dependem apenas de cor.
- [ ] Mensagens de erro estão associadas ao campo ou artifact relevante.
- [ ] Componentes essenciais são navegáveis por teclado.
- [ ] Previews e ícones possuem rótulo textual.
