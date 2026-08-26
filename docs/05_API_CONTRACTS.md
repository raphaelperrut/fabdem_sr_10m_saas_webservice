# Contratos de API REST

## Princípios

- Versionar API desde o início: `/api/v1`.
- Não retornar erro de domínio com HTTP 200.
- Não expor traceback ao usuário.
- Não expor entidade de banco como DTO.
- Usar estados de job explícitos.
- Operações longas devem ser assíncronas.

## Recursos

### `POST /api/v1/jobs`

Cria job de super-resolução.

Opções de entrada:

1. Upload multipart do raster.
2. URI já existente em storage autorizado.

Request multipart:

```http
POST /api/v1/jobs
Content-Type: multipart/form-data

file=@fabdem_tile.tif
sentinel_temporal_start=2024-01-01
sentinel_temporal_end=2025-12-31
sentinel_max_cloud_cover_percent=20
```

Os campos Sentinel sao opcionais. Quando omitidos, o worker usa a janela padrao
configurada no ambiente. Quando fornecidos, valem apenas para aquele job, permitindo
reenviar o mesmo MDT com outra janela temporal ou tolerancia de nuvens.

Response `202 Accepted`:

```json
{
  "job_id": "job_01H...",
  "status": "queued",
  "links": {
    "self": "/api/v1/jobs/job_01H...",
    "events": "/api/v1/jobs/job_01H.../events"
  }
}
```

Erros:

- `400 INVALID_REQUEST`
- `415 UNSUPPORTED_MEDIA_TYPE`
- `422 INVALID_RASTER`
- `413 AOI_TOO_LARGE`
- `429 QUOTA_EXCEEDED`

### `GET /api/v1/jobs/{job_id}`

Consulta status.

Response:

```json
{
  "job_id": "job_01H...",
  "status": "running",
  "progress": {
    "current_step": "building_input_stack",
    "percent": 45,
    "completed_units": 3,
    "total_units": 12,
    "eta_seconds": 540,
    "estimated_completion_at": "2026-06-04T12:19:00Z",
    "message": "Inferência tile 3/12"
  },
  "created_at": "2026-06-04T12:00:00Z",
  "updated_at": "2026-06-04T12:10:00Z",
  "warnings": []
}
```

### `GET /api/v1/jobs/{job_id}/artifacts`

Lista artefatos disponíveis.

Response:

```json
{
  "job_id": "job_01H...",
  "artifacts": [
    {"type": "mdt_sr_10m", "filename": "<nome_do_arquivo_de_entrada>_sr_10m.tif.tif", "download_url": "/api/v1/jobs/job_01H.../artifacts/fabdem_sr_10m.tif"},
    {"type": "metadata", "filename": "metadata.json", "download_url": "/api/v1/jobs/job_01H.../artifacts/metadata.json"},
    {"type": "qa_report", "filename": "qa_report.json", "download_url": "/api/v1/jobs/job_01H.../artifacts/qa_report.json"}
  ]
}
```

### `POST /api/v1/jobs/{job_id}/cancel`

Cancela job pendente/em execução quando possível. A interrupção é cooperativa:
o worker para entre etapas, chunks espaciais ou tiles de inferência.

Response:

```json
{"job_id": "job_01H...", "status": "canceled"}
```

### `GET /api/v1/models`

Lista modelos disponíveis.

Response:

```json
{
  "models": [
    {
      "model_id": "deepdem-fabdem-s2-v0",
      "status": "experimental",
      "input_channels": ["dem", "red", "green", "blue", "nir", "ndvi", "nodata_mask"],
      "output": "residual_dem_10m",
      "limitations": ["not_validated_nationally", "requires_benchmark"]
    }
  ]
}
```

## Estados de job

```text
created -> validating_input -> queued -> acquiring_sentinel -> preprocessing -> inferencing -> quality_check -> completed
                                                     \-> failed
                                                     \-> cancelled
                                                     \-> failed_quality_gate
```

## Formato de erro

```json
{
  "error": {
    "code": "INVALID_CRS",
    "message": "O raster de entrada não possui CRS definido.",
    "details": {
      "field": "input_raster.crs"
    },
    "retryable": false
  }
}
```

## Contratos que devem virar testes

- `POST /jobs` retorna 202 e nunca bloqueia esperando inferência.
- `GET /jobs/{id}` retorna 404 para job inexistente.
- Job concluído possui artefatos mínimos.
- Erros possuem `code`, `message`, `retryable`.
- API nunca vaza path interno do servidor.
- API nunca vaza segredo de provider.
- Contrato OpenAPI é gerado e versionado.
