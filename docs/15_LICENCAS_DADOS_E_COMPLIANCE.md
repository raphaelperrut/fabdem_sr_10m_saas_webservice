# Licenças, dados e compliance

## Objetivo

Evitar que o SaaS seja tecnicamente implementado, mas juridicamente inviável. Antes de qualquer beta comercial, as licenças de dados, modelos e provedores devem ser revisadas.

## Pontos críticos

### FABDEM

FABDEM é derivado do Copernicus GLO-30 com remoção de viés de florestas e edificações. Há versões e termos específicos, incluindo restrições para uso comercial em algumas distribuições/licenças. O projeto deve verificar a licença aplicável à versão usada e ao modelo de negócio do SaaS.

Ação:

- Registrar versão do FABDEM.
- Registrar fonte de download.
- Revisar uso comercial/SaaS.
- Incluir licença no metadata do produto.

### Sentinel-2

Sentinel-2 é fonte aberta do programa Copernicus, mas o provedor usado para acesso pode impor termos, quotas e políticas operacionais.

Ação:

- Separar licença do dado e termos do provider.
- Registrar provider e dataset.
- Permitir provider alternativo quando possível.

### Google Earth Engine

Earth Engine facilita o POC, mas não deve ser a única rota operacional sem revisar quotas, termos e autenticação por service account.

Ação:

- Service account com menor privilégio.
- Quotas monitoradas.
- Provider interface para substituição.

### Checkpoint/modelo

O checkpoint deriva de código/modelo DeepDEM adaptado. Deve-se revisar licença do repositório original e dos dados de treino.

Ação:

- Registrar licença de código.
- Registrar licença dos dados usados para treino.
- Verificar redistribuição do checkpoint.

## Política de retenção

- Entrada do usuário: retenção curta configurável.
- Artefatos intermediários: apagados por padrão após conclusão, salvo pedido do usuário.
- Saída final: retenção conforme plano/contrato.
- Logs: sem dados sensíveis e sem tokens.

## Dados do usuário

- Não publicar inputs sem consentimento.
- Não usar inputs para treino sem permissão explícita.
- Permitir exclusão de jobs/artefatos.
- Documentar uso de dados em termos de serviço.
