# S00-I01 — Normalizar estrutura documental e remover escopo indevido

**Milestone:** Sprint 00 - Preparação e base documental
**Labels:** `sprint:s00`, `type:docs`, `area:governance`, `priority:p0`

## Contexto

A documentação inicial precisa ser coerente antes do primeiro commit funcional. O escopo deve deixar claro que o produto é um Web Service SaaS, com processamento assíncrono, API e artefatos auditáveis.

## Escopo

- [ ] Revisar README, sumário executivo e premissas críticas.
- [ ] Remover referências operacionais a escopo indevido.
- [ ] Criar índice de documentação com ordem de leitura.
- [ ] Definir glossário mínimo: MDT, FABDEM, Sentinel-2, NDVI, SR, COG, job, artifact.

## Aceite

- [ ] README descreve SaaS Web Service.
- [ ] Escopo excluído está explícito.
- [ ] Todos os documentos principais são navegáveis a partir do README.

## Testes

- [ ] `python scripts/check_markdown_style.py`
- [ ] `python scripts/check_markdown_links.py`

## Arquivos relacionados

- `README.md`
- `docs/INDEX.md`
- `docs/GLOSSARY.md`
- `docs/00_SUMARIO_EXECUTIVO.md`
- `docs/01_PREMISSAS_CRITICAS_E_ESCOPO.md`
