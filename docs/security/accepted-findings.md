# Accepted security findings

## Estado atual

O projeto possui dois achados Bandit médios aceitos temporariamente no baseline. Não há achados aceitos de Gitleaks nem de pip-audit nesta versão.

## Bandit B310 - uso controlado de urlopen no provider STAC

- Arquivo: `src/dtm_sr/infrastructure/providers/stac_sentinel_provider.py`
- Risco: `urlopen` pode aceitar esquemas inesperados quando a URL é controlada por entrada externa.
- Justificativa: o adapter STAC real é opcional, desativado por padrão e configurado por variável de ambiente administrativa, não por input de usuário final.
- Mitigação atual: provider real fica atrás de feature flag, CI usa fake provider e o smoke real é manual.
- Gatilho de reavaliação: antes de beta com provider real habilitado, validar explicitamente `https://` e host permitido.

## Bandit B614 - torch.load em checkpoint configurado

- Arquivo: `src/dtm_sr/ml/pytorch_model_runner.py`
- Risco: `torch.load` pode desserializar conteúdo inseguro quando o checkpoint não é confiável.
- Justificativa: o runner real é manual/opcional e o checkpoint é um ativo controlado por operador, fora de upload de usuário.
- Mitigação atual: checkpoint é carregado por path configurável, smoke real é manual e hash SHA256 é registrado no metadata/model card.
- Gatilho de reavaliação: antes de produção, migrar para formato mais restrito quando possível, validar hash obrigatório e restringir diretório permitido.
