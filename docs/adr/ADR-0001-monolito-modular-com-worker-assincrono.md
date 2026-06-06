# ADR-0001 — Monólito modular com worker assíncrono

## Status

Aceito para o MVP.

## Contexto

O produto processa dados geoespaciais e ML com alto custo de CPU, memória, IO, rede e armazenamento. O risco principal no início está em validação científica, alinhamento raster, contrato de canais, QA, rastreabilidade e reprodutibilidade, não em escala organizacional.

Iniciar com microserviços aumentaria a quantidade de contratos distribuídos, filas, deploys, observabilidade e modos de falha antes de o domínio estar estabilizado. Executar inferência dentro de request HTTP também é inadequado, pois o processamento pode ser longo, cancelável, caro e sujeito a falhas recuperáveis.

## Decisão

Construir o MVP como **monólito modular orientado a domínio com worker assíncrono**.

A API recebe e valida comandos do usuário, cria jobs e retorna status. O worker executa etapas longas fora do ciclo da request HTTP. O domínio permanece isolado de frameworks, banco, fila, storage, Rasterio, PyTorch e providers externos.

## Fronteiras modulares

```text
interfaces/
  api/          -> HTTP, schemas, autenticação futura, tradução de erros
application/
  jobs/         -> casos de uso de job
  processing/   -> orquestração do pipeline
  ports/        -> contratos de storage, provider, fila, modelo e repositórios
domain/
  raster/       -> RasterSpec, AOI, Grid, Resolution, NodataPolicy
  jobs/         -> Job, JobStatus, ProcessingStep, FailureReason
  model/        -> ModelVersion, ChannelSpec, ModelInputSpec, QualityGate
infrastructure/
  storage/      -> filesystem, S3/MinIO
  database/     -> Postgres/PostGIS futuro
  queue/        -> Redis/RQ ou Celery futuro
  providers/    -> Earth Engine, STAC ou equivalentes
ml/
  preprocessing/ -> normalização, resampling, stack, tiling
  inference/     -> runtime PyTorch, fake model, checkpoint real
  validation/    -> QA geoespacial e numérico
workers/
  entrypoints/   -> execução assíncrona e integração com fila
```

## Diagrama textual de dependências permitidas

```text
domain
  ^
  |
application ---> application.ports
  ^                 ^
  |                 |
interfaces      infrastructure
  |
workers ----> application

ml pode ser chamado por application via porta de modelo ou por worker como adapter técnico.
ml não conhece HTTP, UI, banco ou storage de aplicação.
```

## Regras de dependência

- `domain` não importa FastAPI, Rasterio, PyTorch, SQLAlchemy, boto3, Redis, Earth Engine ou SDKs externos.
- `application` conhece portas e modelos de domínio, mas não implementações concretas de infraestrutura.
- `interfaces` traduz HTTP para casos de uso e DTOs, sem regra de negócio pesada.
- `infrastructure` implementa portas definidas pela aplicação.
- `ml` encapsula pré-processamento e inferência, mas não acessa API HTTP, UI ou banco diretamente.
- `workers` orquestram execução assíncrona e chamam casos de uso ou adapters por composição explícita.

## Consequências positivas

- Menos over-engineering no MVP.
- Testes unitários de domínio e aplicação sem dependências pesadas.
- CI viável com fake provider e fake model.
- Evolução futura para serviços separados sem reescrever o domínio.
- Risco científico e geoespacial tratado antes da escala operacional.

## Consequências negativas

- O monólito exige disciplina de fronteiras internas.
- Sem gate estático, imports indevidos podem aparecer gradualmente.
- Workers compartilham código com API e precisam de configuração cuidadosa.
- O deploy inicial pode carregar dependências heterogêneas até haver separação de imagens.

## Alternativas rejeitadas

### Notebook operacional

Rejeitado porque mistura exploração, autenticação, caminhos locais, treino, inferência e ambiente interativo. Não fornece contrato de API, versionamento, CI, QA ou rastreabilidade suficientes.

### Microserviços desde o início

Rejeitado por adicionar complexidade distribuída antes de estabilizar domínio, contrato de canais, validação raster, benchmark e governança do modelo.

### Inferência síncrona em request HTTP

Rejeitada porque jobs podem ser demorados, caros, sujeitos a timeout e dependentes de provider externo. O padrão correto é criar job, enfileirar, acompanhar status e baixar artefatos ao final.

## Gate arquitetural futuro

Em sprint posterior, adicionar um teste estático que bloqueie imports proibidos. A primeira versão pode verificar que `src/dtm_sr/domain` não importa frameworks, SDKs externos, bibliotecas geoespaciais pesadas ou runtime ML.
