# Docker e reprodutibilidade

## Estratégia

Docker deve entrar progressivamente, mas a arquitetura já deve nascer compatível. O objetivo é permitir que outro usuário rode o serviço com stack local sem instalar manualmente GDAL, Postgres, Redis, MinIO e dependências de ML.

## Fases

### Fase 1: Dockerfile de desenvolvimento

- API e worker podem compartilhar imagem base.
- Instalar GDAL e dependências geoespaciais.
- Rodar testes dentro do container.

### Fase 2: Docker Compose local

Serviços:

- `api`
- `worker`
- `postgres`
- `redis`
- `minio`
- `frontend`

### Fase 3: imagens separadas

- `api.Dockerfile`: leve, sem dependências GPU.
- `worker.Dockerfile`: com PyTorch, Rasterio, GDAL, modelo e libs ML.
- `frontend.Dockerfile`: build estático.

### Fase 4: produção

- Imagens versionadas.
- Usuário não root.
- Healthchecks.
- Readiness checks.
- Secrets fora da imagem.
- Storage persistente.

## Estrutura sugerida

```text
docker/
  api.Dockerfile
  worker.Dockerfile
  frontend.Dockerfile
  docker-compose.yml
  docker-compose.gpu.yml
  .env.example
```

## Compose sugerido

```yaml
services:
  api:
    build:
      context: ..
      dockerfile: docker/api.Dockerfile
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      - postgres
      - redis
      - minio

  worker:
    build:
      context: ..
      dockerfile: docker/worker.Dockerfile
    env_file: .env
    depends_on:
      - postgres
      - redis
      - minio
    volumes:
      - model-cache:/models

  postgres:
    image: postgis/postgis:16-3.4
    environment:
      POSTGRES_DB: fabdem_sr
      POSTGRES_USER: fabdem
      POSTGRES_PASSWORD: fabdem_dev
    volumes:
      - postgres-data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine

  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    volumes:
      - minio-data:/data

volumes:
  postgres-data:
  minio-data:
  model-cache:
```

## Variáveis de ambiente

```dotenv
APP_ENV=development
DATABASE_URL=postgresql+psycopg://fabdem:fabdem_dev@postgres:5432/fabdem_sr
REDIS_URL=redis://redis:6379/0
S3_ENDPOINT_URL=http://minio:9000
S3_BUCKET=fabdem-sr
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
GEE_PROJECT_ID=
MODEL_PATH=/models/deepdem_model.ckpt
MAX_JOB_AREA_KM2=100
DEFAULT_SENTINEL_WINDOW_DAYS=365
```

## Reprodutibilidade ML

- Registrar versão do modelo.
- Registrar hash do checkpoint.
- Registrar versão do código.
- Registrar ordem dos canais.
- Registrar normalização.
- Fixar versões de PyTorch/Rasterio/GDAL.
- Testar inferência com fixture pequena.

## Comandos-alvo

```bash
# subir ambiente
docker compose -f docker/docker-compose.yml up --build

# rodar testes dentro da imagem
docker compose exec api pytest

# processar fixture de exemplo
curl -F "file=@examples/fabdem_small.tif" http://localhost:8000/api/v1/jobs
```

## Pontos críticos

- Imagem com GDAL/PyTorch tende a ficar grande; separar API e worker reduz custo.
- GPU em Docker deve ser opcional, não requisito do MVP.
- Não copiar credenciais para imagem.
- Não embutir dados grandes no repositório.
- Modelos grandes devem ser baixados por script ou montados via volume, salvo releases controlados.

## Sprint 10: Dockerfile API e worker

O Sprint 10 materializa uma primeira imagem multi-stage única com targets separados para API e worker. A separação é operacional: API e worker usam o mesmo pacote Python e o mesmo domínio modular, mas têm comandos de entrada diferentes.

### Targets

| Target | Comando | Responsabilidade |
|---|---|---|
| `api` | `python -m uvicorn dtm_sr.interfaces.api.app:create_app --factory --host 0.0.0.0 --port 8000` | Servir a API REST pública. |
| `worker` | `python -m dtm_sr.interfaces.worker` | Manter o processo de worker pronto para consumir jobs quando a fila persistente for introduzida. |

A imagem instala dependências geoespaciais de sistema em Debian slim: GDAL, PROJ e GEOS. O pacote Python é instalado com os extras `api` e `geo`, sem copiar checkpoint, notebooks, `.env`, artifacts locais ou `node_modules` para o contexto da imagem.

### Segurança do runtime

Os targets `api` e `worker` rodam com usuário não-root `dtmsr`, UID `10001`. Diretórios de escrita controlados pela aplicação ficam em:

- `/var/lib/dtm_sr/artifacts`
- `/tmp/dtm_sr-uploads`

Esses diretórios são criados durante o build e recebem ownership do usuário `dtmsr`.

### Comandos locais

```bash
make docker-build-api
make docker-build-worker
make docker-healthcheck-api
```

Também é possível executar diretamente:

```bash
docker build --target api -t dtm-sr-api:local .
docker build --target worker -t dtm-sr-worker:local .
docker run --rm -p 8000:8000 -e AUTH_REQUIRED=false dtm-sr-api:local
```

Healthcheck da API:

```bash
curl http://127.0.0.1:8000/api/v1/health
```

### CI

O workflow de pull request possui job `docker` com três gates:

1. `docker_build_api`: build do target `api`.
2. `docker_build_worker`: build do target `worker`.
3. `container_healthcheck_api`: sobe o container da API e consulta `/api/v1/health`.

O job também verifica que os containers não executam como root.
