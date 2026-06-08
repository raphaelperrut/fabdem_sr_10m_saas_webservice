# Pull Request

## Resumo

Descreva a mudança e a issue relacionada.

## Tipo de mudança

- [ ] feature
- [ ] fix
- [ ] docs
- [ ] test
- [ ] ci/devops
- [ ] science/model governance
- [ ] breaking change

## Checklist obrigatório

- [ ] Issue vinculada.
- [ ] Escopo limitado ao PR.
- [ ] Testes adicionados ou atualizados.
- [ ] README ou documentação relacionada atualizada.
- [ ] CHANGELOG.md atualizado ou justificativa `No changelog needed` abaixo.
- [ ] Sem secrets, tokens, checkpoints ou dados sensíveis.
- [ ] Erros novos possuem códigos estáveis e mensagens acionáveis.
- [ ] Domínio permanece isolado de frameworks e infraestrutura.

## Gates executados

- [ ] `python -m ruff format .`
- [ ] `make qa`
- [ ] `make security-python` quando aplicável
- [ ] `make compose-smoke` quando aplicável
- [ ] benchmark manual quando aplicável

## Versionamento afetado

- API: `api.v1` ou N/A
- Modelo: `deepdem-fabdem-s2-v0` ou N/A
- Pipeline: `pipeline.v1` ou N/A

## Breaking changes

Descreva impacto, migração e seção correspondente no CHANGELOG.md. Use `N/A` se não houver.

## No changelog needed

Justificativa quando CHANGELOG.md não foi atualizado.
