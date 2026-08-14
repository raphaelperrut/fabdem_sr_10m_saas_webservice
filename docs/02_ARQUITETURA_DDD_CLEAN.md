# Arquitetura DDD, Clean Architecture e desenho modular

## Estilo arquitetural

A recomendação é **monólito modular orientado a domínio**, com worker assíncrono. Não iniciar com microserviços.

Motivo: o domínio é geoespacial/ML e o risco está em validação científica, IO, alinhamento raster e inferência, não em escala organizacional. Microserviços no início criariam mais contratos, filas, observabilidade e falhas distribuídas sem necessidade.

## Camadas

```text
interfaces/
  api/                  # FastAPI, schemas HTTP, auth, tradução de erros
  web/                  # frontend se coexistir no repositório
application/
  jobs/                 # casos de uso: criar job, cancelar, baixar resultado
  processing/           # orquestração: baixar S2, preparar stack, inferir
  ports/                # contratos externos
domain/
  raster/               # RasterSpec, AOI, resolução, CRS, nodata
  jobs/                 # Job, JobStatus, JobPolicy
  model/                # ModelVersion, ModelInputSpec, QualityGate
  user/                 # plano, quotas, permissões simples
infrastructure/
  gee/                  # adaptador Google Earth Engine
  stac/                 # adaptador STAC/Copernicus/INPE
  storage/              # S3/MinIO/local filesystem
  database/             # Postgres/PostGIS
  queue/                # Redis/RQ ou Celery
  observability/        # logs, metrics, tracing
ml/
  preprocessing/        # normalização, resampling, tiling
  inference/            # checkpoint, runtime, merge
  validation/           # QA geoespacial e numérico
tests/
  unit/
  integration/
  contract/
  e2e/
  fixtures/
```

## Bounded contexts

### Job Management

Responsável por ciclo de vida de processamento.

Termos:

- Job
- JobStatus
- JobRequest
- JobArtifact
- ProcessingStep
- FailureReason

Invariantes:

- Um job não pode iniciar sem entrada validada.
- Um job finalizado deve possuir metadados e relatório QA.
- Um job falho deve possuir erro classificado, não traceback bruto para o usuário.

### Raster Domain

Responsável por semântica geoespacial.

Termos:

- RasterSpec
- AOI
- Grid
- Resolution
- CRS
- NodataMask
- ReprojectionPolicy

Invariantes:

- Raster sem CRS é inválido.
- Raster sem transform válido é inválido.
- Pixel size inconsistente com FABDEM 30 m deve gerar warning ou bloqueio configurável.
- Saída 10 m deve preservar AOI, CRS de saída definido e alinhamento documentado.

### Sentinel Acquisition

Responsável por buscar dados auxiliares.

Termos:

- SentinelScene
- CloudMask
- CompositeWindow
- SpectralBand
- NDVI
- Provider

Invariantes:

- Composição deve declarar janela temporal.
- Toda banda usada deve ter resolução e escala conhecidas.
- Falta de cenas válidas deve falhar de forma recuperável.

### Model Inference

Responsável por compatibilidade do modelo.

Termos:

- ModelVersion
- InputStack
- ChannelSpec
- Tile
- InferenceRun
- ResidualCorrection

Invariantes:

- O stack deve ter exatamente os canais esperados pela versão do modelo.
- A ordem dos canais deve ser validada por contrato.
- O modelo não pode inferir sobre NaN/Inf não mascarado.
- A saída deve passar por QA mínimo antes de ser entregue.

## Portas e adaptadores

### Portas de aplicação

```python
class RasterRepository(Protocol):
    def save_artifact(self, artifact: RasterArtifact) -> ArtifactUri: ...
    def load(self, uri: ArtifactUri) -> RasterHandle: ...


class SatelliteImageryProvider(Protocol):
    def fetch_sentinel2(self, query: SentinelQuery) -> SentinelComposite: ...


class ModelRunner(Protocol):
    def run(self, request: InferenceRequest) -> InferenceResult: ...


class JobQueue(Protocol):
    def enqueue(self, job_id: JobId) -> None: ...
```

## Regras de dependência

- `domain` não importa FastAPI, Rasterio, PyTorch, SQLAlchemy, boto3, Redis ou Earth Engine.
- `application` conhece portas, não implementações.
- `infrastructure` implementa portas.
- `ml` pode usar PyTorch/Rasterio, mas não deve conhecer HTTP ou UI.
- `interfaces` traduz HTTP para casos de uso.

## Onde aplicar SOLID

- SRP: separar validação raster, aquisição Sentinel, construção de stack, inferência e exportação.
- OCP: novos provedores de imagem entram por `SatelliteImageryProvider`, não por `if provider ==` espalhado.
- LSP: providers devem respeitar contrato de bandas, escala e máscara.
- ISP: não criar uma interface gigante `GeoService`; dividir por capacidades.
- DIP: casos de uso dependem de portas, não de Earth Engine/Rasterio/PyTorch concretos.

## Clean Code aplicado ao domínio

Nomes recomendados:

- `ValidateFabdemInput`
- `BuildSentinelComposite`
- `BuildModelInputStack`
- `RunSuperResolutionInference`
- `ExportCogArtifact`
- `ClassifyQualityWarnings`

Nomes a evitar:

- `Utils`
- `Processor`
- `Manager`
- `Service` genérico sem domínio
- `run_all`

## Decisões contra over-engineering

Não implementar inicialmente:

- Kubernetes.
- Event sourcing.
- CQRS completo.
- Microserviços.
- Multi-cloud abstrato.
- Treinamento distribuído.
- Sistema de plugins.
- Billing complexo.

Implementar desde o início:

- Contratos claros.
- Testes.
- Logs estruturados.
- Configuração por ambiente.
- Dockerfile reproduzível.
- Limites de job.
- Artefatos versionados.
