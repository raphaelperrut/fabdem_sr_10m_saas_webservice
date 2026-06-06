# S00-I02 — Registrar ADR do monólito modular com worker assíncrono

**Milestone:** Sprint 00 - Preparação e base documental
**Labels:** `sprint:s00`, `type:architecture`, `area:ddd`, `priority:p0`

## Contexto

A arquitetura precisa evitar microserviços prematuros, mas impedir acoplamento entre API, domínio, geoprocessamento e ML.

## Escopo

- [ ] Revisar ADR-0001.
- [ ] Definir fronteiras: domain, application, infrastructure, interfaces, ml, workers.
- [ ] Definir regra de dependência: camadas internas não importam externas.
- [ ] Registrar alternativas rejeitadas: notebook operacional, microserviços desde o início, inferência síncrona em request HTTP.

## Aceite

- [ ] ADR descreve decisão, contexto, consequências e alternativas.
- [ ] Existe diagrama textual de dependências permitidas.
- [ ] A regra de dependência vira gate de arquitetura em sprint posterior.

## Testes

- [ ] Teste estático inicial pode validar ausência de imports proibidos via script simples em sprint posterior.

## Arquivos relacionados

- `docs/adr/ADR-0001-monolito-modular-com-worker-assincrono.md`
- `docs/02_ARQUITETURA_DDD_CLEAN.md`
