# Política de releases

## Objetivo

Garantir que mudanças em API, modelo, pipeline e documentação sejam rastreáveis e que usuários não sejam quebrados silenciosamente.

## Versionamento

Toda release deve informar quatro versões:

| Componente | Exemplo | Regra |
|---|---|---|
| Produto | `0.1.0-beta.1` | SemVer para entrega operacional |
| API | `api.v1` | Breaking change exige nova versão ou seção explícita |
| Modelo | `deepdem-fabdem-s2-v0@0.1.0-experimental` | Mudança de checkpoint/schema exige model card atualizado |
| Pipeline | `pipeline.v1` | Mudança de canais, normalização, provider ou QA exige changelog |

## Changelog obrigatório

Todo PR com mudança de comportamento deve atualizar [CHANGELOG.md](../../CHANGELOG.md) em `Unreleased` ou justificar `No changelog needed` no template do PR.

## Breaking changes

Breaking changes devem ter seção explícita no changelog com:

- impacto;
- migração;
- versão afetada;
- decisão de compatibilidade;
- owner.

## Release beta

Uma release beta só pode ser criada quando:

- CI principal está verde;
- security scan está verde ou achados aceitos estão documentados;
- benchmark e limitações estão publicados;
- go/no-go está assinado no repositório;
- model card e data card estão atualizados.

## Política de rollback

Quando um bug P0 for encontrado:

1. suspender novos jobs reais;
2. preservar logs e artifacts de auditoria;
3. criar issue P0 com owner;
4. publicar nota no changelog;
5. restaurar versão anterior ou desativar feature flag afetada.
