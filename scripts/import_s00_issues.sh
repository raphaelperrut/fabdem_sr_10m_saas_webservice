#!/usr/bin/env bash
set -euo pipefail

# Execute na raiz do repositório GitHub, após:
# gh auth login

gh label create 'sprint:s00' --force || true
gh label create 'type:docs' --force || true
gh label create 'type:architecture' --force || true
gh label create 'type:ml' --force || true
gh label create 'type:governance' --force || true
gh label create 'area:governance' --force || true
gh label create 'area:ddd' --force || true
gh label create 'area:model-governance' --force || true
gh label create 'area:risk' --force || true
gh label create 'priority:p0' --force || true

gh api repos/:owner/:repo/milestones \
  -f title='Sprint 00 - Preparação e base documental' \
  -f description='Transformar o POC em projeto implementável, com escopo honesto, riscos claros e decisões arquiteturais explícitas.' \
  >/dev/null || true

gh issue create \
  --title '[S00] Normalizar estrutura documental e remover escopo indevido' \
  --milestone 'Sprint 00 - Preparação e base documental' \
  --label 'sprint:s00,type:docs,area:governance,priority:p0' \
  --body-file 'docs/github_issues/S00-I01-normalizar-estrutura-documental-e-remover-escopo-indevido.md'

gh issue create \
  --title '[S00] Registrar ADR do monólito modular com worker assíncrono' \
  --milestone 'Sprint 00 - Preparação e base documental' \
  --label 'sprint:s00,type:architecture,area:ddd,priority:p0' \
  --body-file 'docs/github_issues/S00-I02-registrar-adr-do-monolito-modular-com-worker-assincrono.md'

gh issue create \
  --title '[S00] Criar model card inicial e estratégia de versionamento do checkpoint' \
  --milestone 'Sprint 00 - Preparação e base documental' \
  --label 'sprint:s00,type:ml,area:model-governance,priority:p0' \
  --body-file 'docs/github_issues/S00-I03-criar-model-card-inicial-e-estrategia-de-versionamento-do-checkpoint.md'

gh issue create \
  --title '[S00] Criar matriz de riscos e gates go/no-go' \
  --milestone 'Sprint 00 - Preparação e base documental' \
  --label 'sprint:s00,type:governance,area:risk,priority:p0' \
  --body-file 'docs/github_issues/S00-I04-criar-matriz-de-riscos-e-gates-go-no-go.md'