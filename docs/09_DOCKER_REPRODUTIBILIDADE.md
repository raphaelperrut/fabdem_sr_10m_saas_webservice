# Docker e reprodutibilidade local

## Objetivo

O ambiente local deve permitir que um desenvolvedor externo suba API, worker e dependências mínimas sem depender de serviços cloud. O compose local usa credenciais fracas e explícitas apenas para desenvolvimento.

## Serviços do compose

`docker-compose.yml` define:

- `api`: container FastAPI construído pelo target `api` do Dockerfile.
- `worker`: container de worker construído pelo target `worker` do Dockerfile.
- `postgres`: persistência local de jobs, artifacts, events e owner.
- `redis`: dependência local de fila para evolução do worker assíncrono.
- `minio`: dependência local S3-compatible para evolução do storage de artifacts.
- `minio-init`: criação idempotente do bucket local `dtm-sr-artifacts`.

Volumes nomeados:

- `api-artifacts`
- `postgres-data`
- `redis-data`
- `minio-data`

## Bootstrap local

Verifique arquivos necessários:

```bash
bash scripts/bootstrap_local.sh --check
```

Suba a stack:

```bash
docker compose up --build
```

Verifique a API:

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Encerrar:

```bash
docker compose down --remove-orphans
```

Atalhos equivalentes:

```bash
make compose-config
make compose-smoke
make compose-down
```

## fake provider e fake model

O compose local inicia com `SENTINEL_PROVIDER=fake` e `ENABLE_REAL_SENTINEL_PROVIDER=false`. Esse modo não baixa Sentinel-2 real e não exige credenciais externas.

O fake model permite smoke tests de fluxo sem GPU e sem checkpoint. Ele não substitui o runner real, nem valida qualidade científica.

## Checkpoint real

O checkpoint real não é versionado no Git. Posicione manualmente em:

```text
models/deepdem_model.ckpt
```

Valide o hash/metadata com:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```

## Persistência Postgres

A API usa o adapter persistente quando as variáveis abaixo estão configuradas:

```bash
JOB_REPOSITORY_BACKEND=postgres
DATABASE_URL=postgresql://dtmsr:dtmsr-local-password@postgres:5432/dtmsr
```

O adapter executa migrações bootstrap idempotentes no startup da composição. O domínio e os casos de uso continuam dependendo apenas da porta `JobRepository`.

## Limitações locais

- Credenciais default são apenas locais.
- MinIO e Redis são provisionados para reprodutibilidade, mas o storage e queue distribuídos ainda evoluem em issues posteriores.
- O compose local não executa Sentinel-2 real nem checkpoint real por padrão.
