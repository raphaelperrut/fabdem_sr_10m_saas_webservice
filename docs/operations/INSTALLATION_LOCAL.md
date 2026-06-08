# Guia de instalação local

## Limitações antes de instalar

O ambiente local do beta fechado executa o fluxo fake reprodutível por padrão. Ele valida API, UI, Docker, jobs, artifacts, segurança e QA, mas não promete equivalência a LiDAR, MDT oficial ou benchmark regional completo. O provider Sentinel-2 real e o checkpoint DeepDEM real exigem configuração manual e devem ser tratados como smoke controlado.

## Pré-requisitos

- Docker com Docker Compose v2.
- Git.
- Python 3.11 ou superior para comandos sem container.
- Node.js 20 para desenvolvimento do frontend fora do Compose.

## Bootstrap recomendado

Copie o arquivo de ambiente local:

```bash
cp .env.example .env
```

Suba a stack fake local:

```bash
docker compose up --build
```

Ou use o helper versionado:

```bash
scripts/bootstrap_local.sh --check
scripts/bootstrap_local.sh
```

A API fica disponível em:

```text
http://127.0.0.1:8000/api/v1/health
```

A UI estática pode ser servida separadamente durante desenvolvimento:

```bash
cd frontend
npm install
npm run serve
```

## Smoke fake via Docker

O smoke principal para operador local é:

```bash
make compose-smoke
```

Esse comando valida o arquivo Compose, sobe a stack e executa o healthcheck básico. Ele não baixa Sentinel-2 real e não roda checkpoint real.

## Checkpoint real opcional

Para smoke manual do runner PyTorch, posicione o checkpoint fora do Git em:

```text
models/deepdem_model.ckpt
```

Calcule e confira o hash antes de qualquer inferência real:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```

O checkpoint não deve ser commitado.

## Problemas comuns de instalação

- Porta `8000` ocupada: pare outro serviço ou altere a porta publicada no Compose.
- Docker sem permissões: valide o Docker Desktop ou permissões do daemon.
- `AUTH_REQUIRED=true`: use token local documentado no `.env.example` ou desative auth apenas para smoke local controlado.
- Falha de GDAL/Rasterio fora do Docker: instale o extra `geo` ou use a imagem Docker.
