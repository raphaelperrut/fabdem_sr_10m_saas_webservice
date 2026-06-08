# Security scan policy

## Objetivo

O CI executa gates automáticos para reduzir risco de vazamento de secrets, dependências vulneráveis e padrões inseguros antes de mergear código em `main`.

## Gates obrigatórios

| Gate | Ferramenta | Escopo | Política de bloqueio |
|---|---|---|---|
| Secrets | Gitleaks | Histórico e diff do repositório no PR | Qualquer secret real detectado bloqueia merge. |
| Dependências Python | pip-audit | Ambiente instalado com extras `dev` e `api` | Vulnerabilidade reportada bloqueia merge, salvo justificativa explícita. |
| SAST Python | Bandit | `src` e `scripts` | Achado médio ou alto bloqueia merge, exceto baseline justificado. |

## Política de severidade

- `Critical` ou `High`: bloqueia merge sempre, exceto se houver mitigação operacional documentada, owner técnico e prazo de remoção.
- `Medium`: bloqueia merge por padrão; pode entrar em baseline apenas com justificativa técnica, arquivo afetado, mitigação e revisão.
- `Low`: deve ser corrigido quando barato; pode ser aceito temporariamente quando não representar risco prático ao MVP.

## Achados aceitos

Achados aceitos ficam em [accepted-findings.md](accepted-findings.md). O baseline não é um bypass silencioso: cada entrada precisa explicar o risco, a razão da aceitação e o gatilho de reavaliação.

## Teste controlado de secret fake

Para validar o gate sem comprometer o repositório, crie uma branch descartável e adicione um arquivo temporário com um padrão reconhecido por Gitleaks, por exemplo uma chave AWS fake. O PR deve falhar no job `security`. A branch não deve ser mergeada e deve ser apagada após a validação.

## Regras operacionais

- Nunca commit ar `.env` real, tokens, service accounts ou credenciais de provider externo.
- Secrets usados em smoke manual devem entrar apenas por GitHub Secrets.
- O CI comum não deve exigir credenciais locais.
- Logs de segurança não devem imprimir token completo.
