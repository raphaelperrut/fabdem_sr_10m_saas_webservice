# Testes, qualidade e CI/CD

## Estratégia

Testar primeiro o domínio e contratos, depois adaptadores. Earth Engine, STAC, storage e PyTorch não devem ser pré-requisitos para todos os testes de CI. O CI padrão deve rodar rápido com fixtures pequenas e fakes.

## Pirâmide de testes

```text
E2E poucos: API + worker + storage local + fixture pequena
Integração: adaptadores, model runner smoke, COG export
Contrato: OpenAPI, schemas, erros, estados
Unitários muitos: domínio, casos de uso, validação raster, QA
Estáticos: ruff, mypy, bandit, pip-audit, gitleaks
```

## Testes unitários obrigatórios

### Domínio raster

- Raster sem CRS é inválido.
- Raster com transform inválido é inválido.
- Área acima do limite é rejeitada.
- Nodata ratio acima do limite gera warning/falha.
- Resolução inesperada gera warning classificado.

### Jobs

- Transições válidas de estado.
- Transições inválidas bloqueadas.
- Job falho sempre tem `FailureReason`.
- Job concluído exige artefatos mínimos.

### Modelo

- Ordem de canais validada.
- Stack com NaN/Inf fora da máscara falha.
- Normalização gera valores finitos.
- Checkpoint inexistente gera erro operacional claro.

## Testes de integração

- Rasterio lê fixture e gera `RasterSpec`.
- Fake Sentinel provider retorna bandas alinhadas.
- Stack builder gera GeoTIFF multibanda 7 canais.
- Model runner carrega checkpoint em CPU e processa tile pequeno.
- Exportador gera COG válido.
- Banco registra job e artefatos.

## Testes de contrato API

- OpenAPI gerado sem schemas anônimos críticos.
- `POST /jobs` retorna 202.
- Erro de raster retorna 422.
- `GET /jobs/{id}` retorna DTO estável.
- `GET /artifacts` não lista artefatos antes de conclusão.

## Testes científicos/benchmark

Rodam em workflow manual ou nightly:

- Comparação contra bilinear/bicubic.
- Métricas MAE/RMSE em área com referência.
- Métricas de slope/curvatura.
- Teste de sensibilidade com Sentinel nublado/sem nuvem.
- Teste por domínios geomorfológicos.

## Quality gates

Pull Request só deve passar se:

- `ruff check` OK.
- `ruff format --check` OK.
- `mypy` OK no core.
- `pytest` OK.
- Cobertura mínima inicial: 70%, subindo até 85% em domínio/aplicação.
- `bandit` sem alta severidade.
- `pip-audit` sem vulnerabilidade crítica não justificada.
- `gitleaks` sem segredos.
- Docker build OK após sprint de containerização.

## Template GitHub Actions

Arquivo sugerido: `.github/workflows/ci.yml`

```yaml
name: ci

on:
  pull_request:
  push:
    branches: [main]

jobs:
  quality:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      - name: Install system dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y gdal-bin libgdal-dev
      - name: Install project
        run: |
          python -m pip install -U pip
          pip install -e '.[dev]'
      - name: Lint
        run: ruff check .
      - name: Format check
        run: ruff format --check .
      - name: Type check
        run: mypy src
      - name: Unit and integration tests
        run: pytest tests/unit tests/integration --cov=src --cov-report=xml
      - name: Security scan
        run: |
          bandit -r src -x tests
          pip-audit

  docker-build:
    runs-on: ubuntu-latest
    needs: quality
    if: github.event_name == 'pull_request'
    steps:
      - uses: actions/checkout@v4
      - name: Build API image
        run: docker build -f docker/api.Dockerfile -t fabdem-sr-api:test .
      - name: Build worker image
        run: docker build -f docker/worker.Dockerfile -t fabdem-sr-worker:test .
```

## Testes que não devem rodar em todo PR

- Treinamento completo.
- Inferência em área grande.
- Download real de Sentinel-2.
- Benchmarks extensos.
- Teste GPU obrigatório.

Esses devem ser `workflow_dispatch` ou nightly.

## Workflow científico manual

```yaml
name: scientific-benchmark

on:
  workflow_dispatch:

jobs:
  benchmark:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    steps:
      - uses: actions/checkout@v4
      - name: Run benchmark on fixtures
        run: |
          pip install -e '.[dev,ml]'
          python -m benchmarks.run --config benchmarks/configs/smoke.yaml
```
