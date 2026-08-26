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
  --tile-size 128 \
  --tile-overlap 16 \
  --dry-run
```

O `--dry-run` valida parâmetros, cria o diretório de saída e grava `run_config.json`. Ele não abre o FABDEM, não consulta STAC, não exige checkpoint existente e não roda inferência.

Execução real local completa:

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
  --bbox -46.80,-23.75,-46.70,-23.65 \
  --tile-size 128 \
  --tile-overlap 16
```

Sem `--dry-run`, o CLI executa o mesmo núcleo real usado pelo `RealPipelineWorker`: leitura FABDEM, transformação da AOI de busca STAC para WGS84, busca Sentinel-2, alinhamento raster, NDVI, `StackBuilder`, DeepDEM, tiled inference, validação, export COG e relatórios. O diretório de saída deve conter `run_config.json`, `<nome_do_arquivo_de_entrada>_sr_10m.tif`, `metadata.json`, `qa_report.json` e, quando `--export-input-stack` for usado, `input_stack_10m.tif`.

O `--bbox` do CLI é uma AOI em WGS84 (`min_lon,min_lat,max_lon,max_lat`) e limita tanto a busca STAC quanto a janela FABDEM processada. Para evitar execuções acidentais de tiles FABDEM inteiros em 10 m, o CLI estima o número de pixels do target grid e aplica `--max-output-pixels` por padrão. Use `--allow-large-run` apenas quando houver disco/RAM suficiente e a execução full-tile for intencional.

Notas operacionais para alinhamento real:

- instale o extra `geo` para habilitar Rasterio/NumPy;
- FABDEM é reamostrado para uma grade determinística de 10 m baseada nos bounds do raster;
- bandas Sentinel-2 são abertas pelos `hrefs` recebidos do STAC e alinhadas ao mesmo CRS, transform, width e height;
- asset keys `B02/B03/B04/B08` e `blue/green/red/nir` são aceitas;
- a escala de reflectância `0.0001` é aplicada pelo `StackBuilder` conforme `input_schema.json`, evitando dupla escala;
- o STAC recebe somente bbox em `EPSG:4326`/CRS84 (`min_lon, min_lat, max_lon, max_lat`); quando o FABDEM está em CRS projetado, o worker transforma apenas a AOI de busca, preservando o target grid e todo alinhamento raster no CRS do FABDEM.

## Worker real local consumindo jobs

O `RealPipelineWorker` consome jobs `queued` do `JobRepository`, carrega o artifact `input_raster` pelo `ArtifactStorage`, executa o pipeline real local e registra artifacts públicos no próprio job. O fake worker permanece disponível para CI e smoke barato com `WORKER_MODE=fake`.

Configuração mínima para execução real local sem Docker, usando Postgres/local storage configurados no `.env`:

```bash
WORKER_MODE=real
MODEL_CHECKPOINT_PATH=models/deepdem_model.ckpt
MODEL_DEVICE=cpu
ENABLE_REAL_SENTINEL_PROVIDER=true
SENTINEL_PROVIDER=stac
STAC_API_URL=https://planetarycomputer.microsoft.com/api/stac/v1
STAC_COLLECTION_ID=sentinel-2-l2a
STAC_PROVIDER_NAME=planetary-computer
DEFAULT_SENTINEL_WINDOW_DAYS=365
STAC_MAX_CLOUD_COVER=30
EXPORT_INPUT_STACK=true
python -m dtm_sr.interfaces.worker
```

Para uma execução única durante depuração:

```bash
WORKER_MODE=real WORKER_RUN_ONCE=true python -m dtm_sr.interfaces.worker
```

Etapas registradas pelo worker real:

- `acquiring_sentinel`;
- `aligning_inputs`;
- `building_input_stack`;
- `inferencing`;
- `quality_check`;
- `exporting_artifacts`;
- `completed` ou `failed`.

Artifacts esperados em sucesso:

- `<nome_do_arquivo_de_entrada>_sr_10m.tif` com artifact type `<nome_do_arquivo_de_entrada>_sr_10m`;
- `metadata.json` com artifact type `metadata`;
- `qa_report.json` com artifact type `qa_report`;
- `input_stack_10m.tif` com artifact type `input_stack_10m`, quando `EXPORT_INPUT_STACK=true`.

Falhas de STAC, abertura de asset, alinhamento, checkpoint, inferência, validação ou exportação preservam `FailureReason` com `code`, `message`, `retryable` e `details.step`. O download dos artifacts continua passando pelo endpoint público `/api/v1/jobs/{job_id}/artifacts/{artifact_id}/download`.

## UI local contra API real

Para operar a UI estática contra a API local real com autenticação ligada, use dois terminais.

Backend:

```bash
AUTH_REQUIRED=true \
INTERNAL_AUTH_TOKENS=dev-token:local-user \
CORS_ALLOWED_ORIGINS=http://127.0.0.1:4173,http://localhost:4173 \
uvicorn dtm_sr.interfaces.api.app:create_app --factory --reload --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd frontend
npm run serve
```

Abra `http://127.0.0.1:4173` e configure:

```text
API_BASE_URL=http://127.0.0.1:8000/api/v1
Token local=dev-token
```

A UI envia `Authorization: Bearer <token>` em criação de job, polling, listagem de artifacts, preview, metadata, QA report, download do COG e limpeza explícita de temporários. Links de download continuam apontando apenas para o endpoint público `/api/v1/jobs/{job_id}/artifacts/{artifact_id}/download`; nenhum path interno de storage deve aparecer na interface. O botão "Limpar temporários" chama `/api/v1/maintenance/temporary-files/cleanup` e remove apenas filhos dos diretórios temporários configurados por `UPLOAD_TEMP_ROOT` e `CLEANUP_TEMP_ROOTS`; artifacts finais não são apagados.

Erros esperados:

- `401`: revise o token local e `INTERNAL_AUTH_TOKENS`;
- `404`: confirme API base URL e se o job/artifact pertence ao mesmo owner;
- `422`: corrija o raster ou parâmetros enviados;
- `500`: consulte logs da API/worker local.

## Evidência para go/no-go real local

Ao concluir um teste real local, registre a evidência em [BETA_GO_NO_GO.md](../release/BETA_GO_NO_GO.md#real-local-pipeline) antes de solicitar `GO` operacional. O registro mínimo deve conter commit SHA, comando exato, `job_id`, provider STAC, janela temporal, hash do checkpoint, artifacts baixados e assinaturas.

Artifacts mínimos para anexar ou referenciar:

- `<nome_do_arquivo_de_entrada>_sr_10m.tif`;
- `metadata.json`;
- `qa_report.json`;
- `input_stack_10m.tif`, quando `EXPORT_INPUT_STACK=true`;
- `run_config.json`, quando o teste envolver o CLI local.

Não registre `GO` científico apenas porque o pipeline local gerou artifacts. Sem benchmark real publicado, a decisão científica permanece experimental.
