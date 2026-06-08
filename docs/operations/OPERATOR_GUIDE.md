# Guia operacional

## Responsabilidades do operador

O operador do beta fechado deve manter a stack local ou ambiente controlado, revisar logs, administrar tokens, verificar retention policy e confirmar que todo job entregue possui metadata e QA report.

## Serviços

- `api`: interface HTTP pública versionada.
- `worker`: execução assíncrona e pipeline fake ou real controlado.
- `postgres`: persistência de jobs, owners, artifacts e eventos.
- `redis`: fila/cache local para evolução do worker.
- `minio`: storage local compatível com S3 para evolução do ArtifactStorage.

## Logs

Logs devem registrar `job_id`, `owner_id`, `artifact_id` e `correlation_id` quando disponíveis. Tokens, secrets e paths internos não devem aparecer em logs.

Eventos auditáveis esperados:

- criação de job;
- transição de status;
- registro de artifact;
- download de artifact;
- erro de validação, quota, auth ou output.

## Jobs

Estados esperados:

- `created`;
- `validating`;
- `queued`;
- `running`;
- `succeeded`;
- `failed`;
- `canceled`.

Jobs com erro bloqueante devem preservar `FailureReason` com código estável, mensagem acionável, `retryable` e detalhes sem dados sensíveis.

## Retenção

Valores de beta devem ser explícitos no ambiente operacional:

- uploads: retenção curta e limpeza em falha;
- artifacts intermediários: removidos por padrão quando não forem auditáveis;
- output final: retenção conforme contrato do beta;
- logs: retenção suficiente para auditoria, sem tokens ou secrets.

## Rotina de verificação

Antes de abrir o beta para usuários:

```bash
make qa
make security-python
make compose-smoke
```

Quando Docker não estiver disponível no CI local, registre essa limitação na decisão go/no-go e execute o smoke em ambiente com Docker.
