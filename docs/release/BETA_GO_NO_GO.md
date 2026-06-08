# Decisão go/no-go do beta fechado

## Status

Decisão atual: `NO-GO até assinatura operacional`.

Este documento é assinável no repositório. A decisão final deve ser alterada para `GO` somente após revisão dos gates abaixo por owner responsável.

## Owners

| Área | Owner | Status |
|---|---|---|
| Produto e UX | A definir | pendente |
| Operação Docker/API | A definir | pendente |
| Segurança | A definir | pendente |
| Ciência/benchmark | A definir | pendente |
| Modelo/checkpoint | A definir | pendente |

## Checklist P0

- [ ] CI completo verde.
- [ ] `make qa` executado.
- [ ] `make security-python` executado.
- [ ] `make compose-smoke` executado em ambiente com Docker.
- [ ] `full_e2e_fake_pipeline` validado.
- [ ] `docker_compose_smoke` validado.
- [ ] `security_scan_green_or_justified` validado.
- [ ] Model card atualizado.
- [ ] Data card atualizado.
- [ ] Benchmark científico publicado ou marcado como dry-run sem claim de performance.
- [ ] Riscos P0 possuem owner e decisão.
- [ ] Limitações aparecem antes dos comandos de produção.

## Security scans

Resultado esperado: verde. Caso exista achado aceito, ele deve estar documentado em [accepted-findings.md](../security/accepted-findings.md) com owner, severidade, justificativa e prazo de revisão.

## Benchmark

O beta não deve declarar ganho científico sem relatório em [SCIENTIFIC_BENCHMARK.md](../science/SCIENTIFIC_BENCHMARK.md), baseline comparável e referência adequada. Dry-run com fixture pequena valida reprodutibilidade, não desempenho científico.

## Decisão final

| Campo | Valor |
|---|---|
| Decisão | NO-GO |
| Data | Pendente |
| Assinatura | Pendente |
| Evidência principal | CI, security scan, compose smoke, benchmark, model card, data card |
| Riscos aceitos | Nenhum risco P0 sem owner é aceito |
