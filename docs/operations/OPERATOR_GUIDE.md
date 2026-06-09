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

## Pipeline real local sem API/UI

O script `scripts/run_real_local_pipeline.py` permite validar uma execução local do pipeline real sem FastAPI, worker, Docker, Postgres, Redis ou MinIO. Ele é o ponto de depuração antes da integração com o worker real.

Dry-run reprodutível para CI ou máquina local sem checkpoint grande:

```bash
python scripts/run_real_local_pipeline.py \
  --fabdem-path data/fabdem_recorte.tif \
  --checkpoint models/deepdem_model.ckpt \
  --output-dir var/real-local-run \
  --device cpu \
  --temporal-start 2024-08-01 \
  --temporal-end 2024-08-31 \
  --max-cloud-cover 30 \
  --stac-api-url https://planetarycomputer.microsoft.com/api/stac/v1 \
  --stac-collection-id sentinel-2-l2a \
  --bbox -46.80,-23.75,-46.70,-23.65 \
  --export-input-stack \
  --dry-run
```

O `--dry-run` valida parâmetros, cria o diretório de saída e grava `run_config.json`. Ele não abre o FABDEM, não consulta STAC, não exige checkpoint existente e não roda inferência.

Execução real local planejada:

```bash
python scripts/run_real_local_pipeline.py \
  --fabdem-path C:/dados/fabdem_recorte.tif \
  --checkpoint models/deepdem_model.ckpt \
  --output-dir var/real-local-run \
  --device cpu \
  --temporal-start 2024-08-01 \
  --temporal-end 2024-08-31 \
  --max-cloud-cover 30 \
  --stac-api-url https://planetarycomputer.microsoft.com/api/stac/v1 \
  --stac-collection-id sentinel-2-l2a \
  --export-input-stack
```

A leitura FABDEM, o alinhamento Sentinel-2 e a construção do input stack real agora ficam disponíveis no adapter `RasterioRealInputStackBuilder`, usado como boundary geoespacial para os próximos passos do pipeline. A execução completa do CLI sem `--dry-run` ainda pode falhar antes de gerar o COG final enquanto aquisição STAC, inferência e exportação forem conectadas ao worker/pipeline, mas as falhas devem manter `step`, `code`, `message` e `retryable` acionáveis.

Notas operacionais para alinhamento real:

- instale o extra `geo` para habilitar Rasterio/NumPy;
- FABDEM é reamostrado para uma grade determinística de 10 m baseada nos bounds do raster;
- bandas Sentinel-2 são abertas pelos `hrefs` recebidos do STAC e alinhadas ao mesmo CRS, transform, width e height;
- asset keys `B02/B03/B04/B08` e `blue/green/red/nir` são aceitas;
- a escala de reflectância `0.0001` é aplicada pelo `StackBuilder` conforme `input_schema.json`, evitando dupla escala.
