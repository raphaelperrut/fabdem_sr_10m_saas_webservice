# S00-I03 — Criar model card inicial e estratégia de versionamento do checkpoint

**Milestone:** Sprint 00 - Preparação e base documental
**Labels:** `sprint:s00`, `type:ml`, `area:model-governance`, `priority:p0`

## Contexto

O checkpoint anexo é um ativo experimental. Sem model card, hash e contrato de canais, o Web Service pode produzir saídas não auditáveis.

## Escopo

- [ ] Registrar origem, tamanho, hash SHA256 e limitações do checkpoint.
- [ ] Documentar ordem esperada dos 7 canais.
- [ ] Definir política para não commitar pesos grandes no repositório principal.
- [ ] Definir fallback de fake model para CI.

## Aceite

- [ ] Model card existe e diferencia POC de modelo validado.
- [ ] Hash do checkpoint e versão semântica do modelo estão documentados.
- [ ] README explica onde posicionar o checkpoint localmente.

## Testes

- [ ] `python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json`

## Arquivos relacionados

- `docs/model_cards/deepdem-fabdem-s2-v0.md`
- `docs/model_cards/deepdem-fabdem-s2-v0.json`
- `docs/model_cards/deepdem-fabdem-s2-v0.input_schema.json`
- `scripts/check_model_checkpoint.py`
- `.github/workflows/model-smoke-manual.yml`
