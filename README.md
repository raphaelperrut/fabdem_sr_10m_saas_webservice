# DTM-SR SaaS Web Service

## Objetivo

Desenvolver um SaaS Web Service para gerar um **MDT-SR 10 m derivado** a partir de um MDT FABDEM 30 m e dados auxiliares Sentinel-2. O fluxo previsto recebe um GeoTIFF/COG de entrada, valida seus metadados geoespaciais, obtém composição Sentinel-2 RGB/NIR para a mesma área, calcula NDVI, constrói um stack de 7 canais compatível com o modelo DeepDEM adaptado, executa inferência assíncrona e entrega artefatos auditáveis.

O produto gerado deve ser tratado como dado derivado e experimental. Ele não substitui LiDAR, aerolevantamento, MDT oficial de alta precisão ou validação local em decisões críticas.

## Escopo do MVP

O MVP deve entregar:

1. Criação de job de super-resolução por upload ou referência de FABDEM 30 m.
2. Validação geoespacial de CRS, transform, resolução, área, nodata e estatísticas básicas.
3. Extração automática de AOI pelo raster de entrada.
4. Aquisição ou simulação de Sentinel-2 RGB/NIR para a AOI.
5. Cálculo de NDVI e stack 10 m com 7 canais versionados.
6. Inferência por worker assíncrono.
7. Exportação de `<nome_do_arquivo_de_entrada>_sr_10m.tif` como GeoTIFF/COG.
8. Geração de `metadata.json` e `qa_report.json`.
9. API REST versionada para criar job, consultar status e listar artefatos.
10. CI mínimo para documentação, links internos e checks de governança.

## Fora do MVP

- Treinamento de modelo via UI.
- Edição manual de drenagem.
- Análise hidrológica completa.
- Controle financeiro e billing completo.
- Suporte multi-tenant avançado.
- Kubernetes ou orquestração distribuída complexa.
- Promessa de equivalência a LiDAR ou a MDTs oficiais de maior precisão.
- Uso comercial sem revisão de licenças de dados, checkpoint, código e provedores.

## Decisões arquiteturais iniciais

A arquitetura aceita para o início do projeto é um **monólito modular orientado a domínio com worker assíncrono**. Essa decisão evita microserviços prematuros e mantém fronteiras explícitas entre domínio, aplicação, infraestrutura, interfaces HTTP, ML e workers.

Leia: [ADR-0001 — Monólito modular com worker assíncrono](docs/adr/ADR-0001-monolito-modular-com-worker-assincrono.md).

## Estrutura planejada do repositório

```text
src/dtm_sr/
  domain/              # entidades, value objects, invariantes e erros de domínio
  application/         # casos de uso, portas e orquestração
  infrastructure/      # adapters de storage, banco, fila e providers externos
  interfaces/          # API HTTP, schemas e tradução de erros
  ml/                  # pré-processamento, inferência, tiling e validação numérica
workers/               # entrypoints de execução assíncrona
docs/                  # documentação técnica e governança
scripts/               # checks locais e scripts de validação
models/                # checkpoint local não versionado no Git
tests/                 # unit, integration, contract, e2e e fixtures
```

## Ordem de leitura

1. [Índice de documentação](docs/INDEX.md)
2. [Sumário executivo](docs/00_SUMARIO_EXECUTIVO.md)
3. [Premissas críticas e escopo](docs/01_PREMISSAS_CRITICAS_E_ESCOPO.md)
4. [Arquitetura DDD e Clean Architecture](docs/02_ARQUITETURA_DDD_CLEAN.md)
5. [ADR-0001](docs/adr/ADR-0001-monolito-modular-com-worker-assincrono.md)
6. [Pipeline geoespacial e ML](docs/04_PIPELINE_GEOESPACIAL_ML.md)
7. [Model card v0](docs/model_cards/deepdem-fabdem-s2-v0.md)
8. [Matriz de riscos e go/no-go](docs/risks/RISK_MATRIX.md)
9. [Plano de implementação por sprints](docs/10_PLANO_IMPLEMENTACAO_SPRINTS.md)
10. [Issues Sprint 00](docs/github_issues/S00-I01-normalizar-estrutura-documental-e-remover-escopo-indevido.md)

## Glossário mínimo

Veja [Glossário](docs/GLOSSARY.md).


## Ambiente Python e comandos de qualidade

A base Python do Sprint 01 usa layout `src/` e empacotamento via `pyproject.toml`. As dependências pesadas de API, geoprocessamento e ML ficam em extras opcionais para preservar o domínio livre de frameworks e bibliotecas externas.

Instalação de desenvolvimento:

```bash
python -m pip install -e ".[dev]"
```

Comandos locais:

```bash
make lint
make format-check
make typecheck
make test
make docs-check
```

Comando agregado:

```bash
make qa
```

Pipeline real local sem API/UI/Docker:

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
  --chunk-size-arc-minutes 10 \
  --chunk-overlap-arc-seconds 15
```

Para uma validação barata e hermética em CI, adicione `--dry-run`. O modo completo grava `run_config.json`, `<nome_do_arquivo_de_entrada>_sr_10m.tif`, `metadata.json` e `qa_report.json`; `input_stack_10m.tif` só é gravado quando `--export-input-stack` for solicitado. No CLI, `--bbox` é uma AOI WGS84 que limita tanto a busca STAC quanto a janela FABDEM processada. O limite defensivo `--max-output-pixels` evita full-tile acidental; use `--allow-large-run` apenas para uma execução explicitamente grande.
Sem `--bbox`, o executor real local usa chunking espacial WGS84 de até 10' x 10' com overlap configurável para reduzir pico de RAM durante leitura/alinhamento/stack/inferência. Ajuste `--chunk-size-arc-minutes` e `--chunk-overlap-arc-seconds` quando a máquina local exigir blocos menores ou maior borda de sobreposição.

Extras opcionais planejados:

```bash
python -m pip install -e ".[api]"
python -m pip install -e ".[geo]"
python -m pip install -e ".[ml]"
```

A estrutura inicial de pacotes é:

```text
src/dtm_sr/
  domain/
  application/
  infrastructure/
  interfaces/
  ml/
tests/
  unit/
  integration/
  contract/
  e2e/
  fixtures/
```

## Domínio inicial

O pacote `dtm_sr.domain` contém os primeiros objetos puros do domínio.

Value objects geoespaciais:

- `RasterSpec`: metadados de raster validados sem abrir datasets externos.
- `GridSpec`: CRS, transform, dimensões e resolução da grade.
- `AreaOfInterest`: bounds e área derivada para a AOI.
- `NodataPolicy`: valor nodata, proporção detectada e convenção de máscara.

Aggregate de jobs:

- `JobId`: identificador opaco e validado do job.
- `JobStatus`: estados `created`, `validating`, `queued`, `running`, `succeeded`, `failed` e `canceled`.
- `ProcessingStep`: etapas técnicas coarse-grained do processamento.
- `Job`: aggregate que protege transições de estado e timestamps.
- `FailureReason`: razão classificada de falha com código, mensagem, retryability e detalhes.

Esses objetos não importam FastAPI, Rasterio, PyTorch, SQLAlchemy ou bibliotecas de IO.
Eles validam invariantes no construtor e lançam `DomainError` com `DomainErrorCode` estável.


## Porta de inspeção raster

A camada `application` define a porta `RasterInspector` em `dtm_sr.application.ports`.
Ela retorna um `RasterInspection` com `RasterSpec`, tipo de dado, quantidade de bandas e estatísticas básicas da banda principal.

A implementação `RasterioRasterInspector` fica em `dtm_sr.infrastructure.raster` e isola o uso de Rasterio fora do domínio.
Para executar testes reais de GeoTIFF/COG localmente, instale também o extra geoespacial:

```bash
python -m pip install -e ".[dev,geo]"
```

O domínio continua recebendo apenas value objects e erros estáveis; datasets abertos nunca atravessam a fronteira de infraestrutura.



## Validação de entrada FABDEM

A camada `application.validation` contém `FabdemInputValidator`, que valida entradas antes de qualquer job caro ser enfileirado. A validação usa a porta `RasterInspector` e gera um `InputValidationReport` com erros bloqueantes e warnings persistíveis para QA.

A política configurável `InputValidationPolicy` cobre:

- extensões permitidas: `.tif` e `.tiff` por padrão;
- formatos raster aceitos, como `GTiff` e `COG`;
- tamanho máximo do arquivo;
- área máxima calculada a partir dos bounds;
- resolução esperada aproximada do FABDEM 30 m;
- tolerância de resolução;
- proporção máxima de nodata.

Exemplo de uso em código de aplicação:

```python
from pathlib import Path

from dtm_sr.application.validation import FabdemInputValidator, InputValidationPolicy
from dtm_sr.infrastructure.raster import RasterioRasterInspector

validator = FabdemInputValidator(
    RasterioRasterInspector(),
    InputValidationPolicy(max_area_square_units=100_000_000.0),
)
report = validator.validate(Path("input/fabdem.tif"))

if not report.accepted:
    # Não enfileirar o job. Mapear report.errors para resposta de interface.
    ...
```

Warnings, como resolução fora da tolerância ou ausência de nodata declarado, não bloqueiam automaticamente o processamento. Eles devem ser preservados para o `qa_report.json` em sprint posterior.


## Storage local de artefatos

A camada `application.ports` define a porta `ArtifactStorage`, que permite salvar e carregar artefatos por identificadores públicos (`job_id` e `artifact_id`) sem expor paths internos do servidor.

A implementação inicial `LocalArtifactStorage` fica em `dtm_sr.infrastructure.storage` e grava dados no filesystem local usando uma estrutura derivada de identificadores seguros. O nome original do arquivo é preservado apenas como metadado de exibição; ele não define o caminho final do payload.

Cada artifact salvo registra:

- `artifact_id` opaco gerado pelo storage;
- `job_id` associado;
- tipo lógico do artifact;
- nome de arquivo de exibição;
- `content_type`;
- tamanho em bytes;
- checksum SHA256;
- URI opaca, como `local://job_123/art_...`.

Exemplo de uso em código de infraestrutura ou aplicação:

```python
from pathlib import Path

from dtm_sr.infrastructure.storage import LocalArtifactStorage

storage = LocalArtifactStorage(Path(".local/artifacts"))
metadata = storage.save_bytes(
    job_id="job_123",
    artifact_type="input",
    filename="fabdem.tif",
    content=b"...",
    content_type="image/tiff",
)

payload = storage.load_bytes(job_id="job_123", artifact_id=metadata.artifact_id)
```

Referências inseguras, como nomes de arquivo com `../`, são rejeitadas com erro estruturado `INVALID_ARTIFACT_REFERENCE`.

## Repositório de jobs em memória

A camada `application.ports` define a porta `JobRepository` para persistir snapshots de `Job` e metadados de artefatos associados. A implementação inicial `InMemoryJobRepository` fica em `dtm_sr.infrastructure.repositories` e existe para testes, desenvolvimento local e composição inicial dos casos de uso sem banco de dados.

Casos de uso disponíveis em `dtm_sr.application.use_cases`:

- `CreateJob`: cria um `Job` em estado `created` e persiste o snapshot inicial.
- `GetJob`: recupera um job por `job_id` e retorna um DTO de aplicação.
- `ListArtifacts`: lista metadados de artefatos registrados para um job.

Esses casos de uso não conhecem FastAPI, fila, banco, storage concreto ou DTOs HTTP. Jobs inexistentes retornam `ApplicationError` com código estável `JOB_NOT_FOUND`.

Exemplo de uso em teste ou composição local:

```python
from dtm_sr.application.use_cases import CreateJob, CreateJobCommand, GetJob, GetJobQuery
from dtm_sr.infrastructure.repositories import InMemoryJobRepository

repository = InMemoryJobRepository()
created = CreateJob(repository).execute(CreateJobCommand(job_id="job_demo"))
loaded = GetJob(repository).execute(GetJobQuery(job_id=created.job_id))
```

O repositório em memória clona aggregates ao salvar e recuperar para evitar mutação acidental do estado interno. O adaptador persistente em Postgres deve implementar a mesma porta em sprint posterior.


## Checkpoint do modelo

O checkpoint real não deve ser commitado no repositório principal. Para smoke real local ou workflow manual controlado, posicione o arquivo em:

```bash
models/deepdem_model.ckpt
```

Calcule e valide o hash com:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```

Enquanto o hash esperado estiver pendente no metadata, o script imprime o SHA256 calculado para registro. Depois que o checkpoint for aceito, atualize `sha256_expected` em `docs/model_cards/deepdem-fabdem-s2-v0.json` e rode o comando novamente.

## CI/CD mínimo

O workflow `.github/workflows/pull-request.yml` roda em `pull_request` e em `push` para `main`.
Ele usa os mesmos comandos documentados para desenvolvimento local:

```bash
make lint
make format-check
make typecheck
make test
make docs-check
```

O job instala o projeto com `python -m pip install -e ".[dev]"`, cacheia dependências Python via `actions/setup-python` e publica `coverage.xml` como artifact quando disponível.

## Checks locais de documentação

```bash
python scripts/check_markdown_style.py
python scripts/check_markdown_links.py
```

## Quality gates documentais

- Todo documento principal deve ser navegável a partir do README ou do índice.
- Links internos em Markdown devem resolver para arquivos existentes.
- Mudanças de escopo, riscos ou modelo devem atualizar README, ADR, model card ou matriz de riscos quando aplicável.
- Release candidata deve revisar riscos P0 abertos conforme [checklist](docs/release/RELEASE_CHECKLIST.md).

## API HTTP inicial

A interface HTTP começa como uma camada fina sobre casos de uso e portas da aplicação.
A factory `create_app()` fica em `dtm_sr.interfaces.api` e recebe dependências por composição, permitindo trocar repositórios, storage e validadores em testes sem alterar o domínio.

Instalação local com dependências de API:

```bash
python -m pip install -e ".[dev,api]"
```

Execução local de desenvolvimento:

```bash
uvicorn dtm_sr.interfaces.api.app:create_app --factory --reload
```

Healthcheck:

```text
GET /api/v1/health
```

O healthcheck usa apenas settings já carregadas e não acessa providers externos, storage remoto, modelo ML ou banco de dados.

## Criação inicial de jobs via API

O endpoint inicial de criação de jobs aceita upload multipart de um GeoTIFF/COG FABDEM, valida a entrada pela camada de aplicação e retorna `202 Accepted` quando o job é aceito para processamento assíncrono.

```text
POST /api/v1/jobs
```

Exemplo local:

```bash
curl -X POST \
  -F "file=@examples/fabdem_small.tif;type=image/tiff" \
  -F "sentinel_temporal_start=2024-01-01" \
  -F "sentinel_temporal_end=2024-03-31" \
  -F "sentinel_max_cloud_cover_percent=40" \
  http://localhost:8000/api/v1/jobs
```

Os campos Sentinel sao opcionais e valem apenas para o job criado. Se uma execucao
falhar por falta de cena, cobertura ou nuvens, envie novamente o mesmo MDT com outra
janela (`sentinel_temporal_start`/`sentinel_temporal_end`) ou outro limite de nuvens
(`sentinel_max_cloud_cover_percent`).

Resposta esperada:

```json
{
  "job_id": "job_...",
  "status": "queued",
  "status_url": "/api/v1/jobs/job_...",
  "warnings": [],
  "links": {
    "self": "/api/v1/jobs/job_...",
    "status": "/api/v1/jobs/job_...",
    "artifacts": "/api/v1/jobs/job_.../artifacts"
  }
}
```

A requisição não executa aquisição Sentinel-2, construção de stack ou inferência. Ela apenas valida o raster, persiste o job e registra o artefato de entrada para o worker futuro.

## Consulta de jobs e artefatos via API

A API expõe contratos versionados para acompanhamento de progresso sem revelar detalhes internos de fila, storage ou workers.

Consultar status de um job:

```text
GET /api/v1/jobs/{job_id}
```

Resposta esperada:

```json
{
  "schema_version": "job-status.v1",
  "job_id": "job_...",
  "status": "queued",
  "progress": {
    "current_step": "waiting_for_worker",
    "percent": 10,
    "completed_units": null,
    "total_units": null,
    "eta_seconds": null,
    "estimated_completion_at": null,
    "message": null
  },
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "started_at": null,
  "completed_at": null,
  "failure_reason": null,
  "links": {
    "self": "/api/v1/jobs/job_...",
    "artifacts": "/api/v1/jobs/job_.../artifacts"
  }
}
```

Cancelar um job em fila ou em execução:

```text
POST /api/v1/jobs/{job_id}/cancel
```

O cancelamento é cooperativo: jobs em fila mudam para `canceled` imediatamente; jobs em execução param entre etapas, chunks espaciais ou tiles de inferência antes de registrar artefatos finais.

Listar artefatos registrados para um job:

```text
GET /api/v1/jobs/{job_id}/artifacts
```

Resposta esperada quando nenhum artefato foi registrado:

```json
{
  "schema_version": "job-artifacts.v1",
  "job_id": "job_...",
  "artifacts": []
}
```

Erros de aplicação e validação usam envelope único:

```json
{
  "error": {
    "code": "JOB_NOT_FOUND",
    "message": "Job was not found.",
    "details": {
      "job_id": "job_..."
    },
    "retryable": false
  }
}
```

## Worker fake e lifecycle observável

O projeto possui uma porta `JobQueue` na camada de aplicação e adapters iniciais em memória para provar o lifecycle assíncrono antes de integrar Redis, RQ, Celery ou outro mecanismo real de fila.

Componentes iniciais:

- `JobQueue`: porta de enfileiramento usada pelos casos de uso.
- `InMemoryJobQueue`: registra mensagens sem executar o job, útil para API local e testes de contrato.
- `InlineJobQueue`: executa o worker fake imediatamente, útil para testes determinísticos.
- `FakeJobWorker`: simula etapas do pipeline sem Sentinel-2, Rasterio ou PyTorch.

O worker fake emite eventos estruturados com `job_id`, `correlation_id`, `status`, `step`, mensagem e timestamp. Esse formato prepara o caminho para logs observáveis em workers reais sem acoplar o domínio a logging, HTTP, banco, fila ou ML.

## Porta de imagens Sentinel-2

A aquisição de imagens auxiliares é definida por uma porta de aplicação chamada
`SatelliteImageryProvider`. A aplicação depende desse contrato, não de clientes
específicos como Earth Engine, STAC ou Copernicus.

Contrato inicial de bandas Sentinel-2 10 m:

| Banda | Alias | Unidade esperada | Escala padrão |
|---|---|---|---:|
| `B02` | blue | surface_reflectance | 0.0001 |
| `B03` | green | surface_reflectance | 0.0001 |
| `B04` | red | surface_reflectance | 0.0001 |
| `B08` | nir | surface_reflectance | 0.0001 |

A consulta usa `SceneQuery` com AOI, janela temporal e percentual máximo de
nuvem. O retorno usa `SceneMetadata` e `BandAsset`, com metadados suficientes
para rastrear provider, cena/composição, bandas e escala radiométrica. Falhas de
provider usam `ProviderError` com código estável e flag `retryable`, permitindo
tratamento previsível antes de integrar providers reais.


## Fake Sentinel-2 provider e fixtures

O harness de Sentinel-2 possui `FakeSentinelProvider` em infraestrutura para CI e desenvolvimento local sem internet, credenciais ou provider externo.

Fixtures versionadas:

```text
 tests/fixtures/sentinel2_fake/
   B02.json
   B03.json
   B04.json
   B08.json
   README.md
```

As quatro bandas usam CRS, transform, dimensão e resolução conhecidos e alinhados. O provider fake pode operar em cenários determinísticos:

- sucesso com todas as bandas obrigatórias;
- nenhuma cena válida, emitindo `NO_VALID_SENTINEL_SCENE`;
- banda ausente, emitindo `MISSING_REQUIRED_BANDS`.

Esse adapter é apenas harness de engenharia. Providers reais continuam fora do CI padrão e devem entrar atrás da porta `SatelliteImageryProvider`.

## Cálculo NDVI robusto

O cálculo de NDVI é encapsulado em `NDVICalculator`, na camada de aplicação. Ele recebe grades Red/B04 e NIR/B08 já alinhadas e retorna:

- grade NDVI com valores finitos;
- máscara final com `true` para pixels inválidos;
- estatísticas para QA: mínimo, máximo, média, pixels válidos, mascarados e total.

A máscara final é a união de:

- máscara nodata da banda Red/B04;
- máscara nodata da banda NIR/B08;
- máscara de nuvem/sombra quando disponível;
- células com entrada não finita, como `NaN` ou `Inf`.

O denominador usa epsilon para evitar divisão por zero e o resultado final é limitado ao intervalo `[-1, 1]`. Pixels mascarados são preenchidos com `0.0` na grade de valores e devem sempre ser interpretados junto com a máscara.

## Provider Sentinel-2 STAC opcional

A primeira implementação real planejada para Sentinel-2 usa STAC. Ela fica atrás de feature flag e permanece desativada por padrão para não exigir internet, credenciais ou termos de provider durante CI e desenvolvimento local.

Configuração padrão:

```dotenv
ENABLE_REAL_SENTINEL_PROVIDER=false
SENTINEL_PROVIDER=fake
```

Para smoke manual com STAC:

```dotenv
ENABLE_REAL_SENTINEL_PROVIDER=true
SENTINEL_PROVIDER=stac
STAC_API_URL=https://example-stac-provider.test
STAC_COLLECTION_ID=sentinel-2-l2a
STAC_AUTH_TOKEN=
```

A variável `STAC_AUTH_TOKEN` é opcional e deve ser fornecida somente por `.env` local ou secret do GitHub Actions. Ela não deve ser commitada. O adapter STAC espera AOI em `EPSG:4326`/CRS84 para consulta `bbox`. O worker real transforma somente os bounds de busca derivados do FABDEM para WGS84; o target grid, o alinhamento raster e o output final permanecem no CRS do FABDEM.

O workflow manual `.github/workflows/sentinel-provider-smoke.yml` executa `scripts/smoke_stac_sentinel.py` via `workflow_dispatch`. Ele não roda em pull requests e não faz parte do quality gate padrão. O retorno do provider continua sendo `SceneMetadata`/`BandAsset`, com metadados de aquisição preservados para futura inclusão no QA report.

## Contrato do input stack 10 m

A assinatura de entrada do modelo DeepDEM/FABDEM/Sentinel-2 v0 é versionada em:

```text
docs/model_cards/deepdem-fabdem-s2-v0.input_schema.json
```

Esse arquivo é a fonte única da verdade para ordem física dos canais, dtype, resolução alvo, escala e semântica de máscara. O validador `ModelInputSchema` carrega o JSON e falha se a ordem, quantidade de canais ou contrato de máscara/escala forem alterados sem atualização explícita dos testes.

| Índice | Canal | Conteúdo | Dtype | Escala/máscara |
|---:|---|---|---|---|
| 1 | `dem_base` | FABDEM reamostrado ou tendência altimétrica | `float32` | normalização versionada; válido quando `nodata_mask == 1` |
| 2 | `red` | Sentinel-2 B04 | `float32` | reflectância; fator padrão `0.0001`; válido quando `nodata_mask == 1` |
| 3 | `green` | Sentinel-2 B03 | `float32` | reflectância; fator padrão `0.0001`; válido quando `nodata_mask == 1` |
| 4 | `blue` | Sentinel-2 B02 | `float32` | reflectância; fator padrão `0.0001`; válido quando `nodata_mask == 1` |
| 5 | `nir` | Sentinel-2 B08 | `float32` | reflectância; fator padrão `0.0001`; válido quando `nodata_mask == 1` |
| 6 | `ndvi` | NDVI calculado de NIR e Red | `float32` | índice limitado a `[-1, 1]`; válido quando `nodata_mask == 1` |
| 7 | `nodata_mask` | Máscara combinada de nodata, nuvem e pixels inválidos | `uint8` | `0=inválido`, `1=válido`; reamostragem por nearest |

Alterações nesse contrato devem quebrar teste de contrato até que model card, README, schema e código de validação sejam atualizados em conjunto.

## Alinhamento de grade alvo 10 m

O `GridAlignmentService` define uma grade alvo determinística de 10 m a partir da AOI do FABDEM de entrada. A regra inicial preserva CRS e origem superior esquerda do raster fonte, usa resolução alvo de 10 m e calcula `width`/`height` por teto para cobrir toda a área de interesse.

A política `GridAlignmentPolicy` registra:

- resolução alvo padrão de 10 m;
- tolerância de alinhamento;
- método de reamostragem para variáveis contínuas;
- método de reamostragem para máscaras.

Regras de reamostragem iniciais:

| Tipo de dado | Método padrão |
|---|---|
| Variável contínua | `bilinear` |
| Máscara/nodata/cloud | `nearest` |

O serviço não executa reprojeção, recorte ou reamostragem diretamente. Ele constrói a grade alvo, valida compatibilidade de CRS/transform/resolução/dimensões e produz planos de alinhamento. A execução concreta com Rasterio fica isolada no adapter de infraestrutura `RasterioRealInputStackBuilder`, que lê FABDEM, abre assets STAC Sentinel-2 e reamostra/reprojeta as bandas para a grade alvo. Desalinhamento acima da tolerância gera `INVALID_GRID_ALIGNMENT` antes de construir stack ou executar inferência.

## Leitura e alinhamento real FABDEM/Sentinel-2

O adapter `dtm_sr.infrastructure.raster.RasterioRealInputStackBuilder` implementa o boundary real geoespacial do Sprint 13. Ele depende do extra `geo` e mantém `rasterio`/`numpy` fora do domínio e da aplicação.

Fluxo implementado:

1. abre o GeoTIFF FABDEM com Rasterio;
2. cria `RasterSpec` e target `GridSpec` determinístico de 10 m a partir dos bounds do FABDEM;
3. reamostra o FABDEM para `dem_base` usando `bilinear`;
4. abre assets Sentinel-2 `B02`, `B03`, `B04` e `B08` vindos de `SceneMetadata`;
5. aceita asset keys STAC canônicos (`B02`, `B03`, `B04`, `B08`) e semânticos (`blue`, `green`, `red`, `nir`) quando o provider expõe esses nomes;
6. reamostra/reprojeta as bandas Sentinel para o mesmo CRS, transform, width e height do target grid;
7. propaga nodata por máscara booleana por canal;
8. calcula NDVI a partir de Red/B04 e NIR/B08;
9. entrega `StackBuilderRequest` ao `StackBuilder`, que produz o stack final de 7 canais.

A escala Sentinel-2 permanece centralizada no `input_schema.json`: os assets são alinhados como valores brutos do provider e o `StackBuilder` aplica o fator `sentinel2_reflectance_scale_factor = 0.0001` exatamente uma vez nos canais `red`, `green`, `blue` e `nir`. O NDVI é calculado antes da escala final do stack; como Red e NIR compartilham o mesmo fator, a razão é preservada.

Limitações atuais:

- cloud masking avançado ainda não foi implementado;
- assets remotos precisam estar acessíveis diretamente pelo `href` STAC ou já assinados pelo provider;
- mosaico/composição multi-cena ainda não está implementado;
- o worker real transforma a AOI do FABDEM para WGS84 apenas para a busca STAC; nenhuma reprojeção do raster FABDEM ocorre antes da etapa explícita de alinhamento.

## StackBuilder multibanda

O `StackBuilder` compõe o input stack do modelo a partir de canais já alinhados à grade alvo de 10 m. Ele não baixa imagens, não lê storage e não carrega checkpoint; sua responsabilidade é orquestrar valores em memória de acordo com o `input_schema.json`.

Entradas esperadas:

- `RasterSpec` do FABDEM original para rastreabilidade.
- `GridSpec` da grade alvo de 10 m.
- canal `dem_base` já reamostrado/alinhado.
- bandas Sentinel-2 `B04`, `B03`, `B02` e `B08` já alinhadas.
- `NDVIResult` já calculado.
- máscaras opcionais de invalidade por canal.

Saída:

```text
[channels, height, width]
```

A ordem física dos canais vem exclusivamente de `docs/model_cards/deepdem-fabdem-s2-v0.input_schema.json`:

```text
dem_base, red, green, blue, nir, ndvi, nodata_mask
```

O canal `nodata_mask` usa `1.0` para pixels válidos e `0.0` para pixels inválidos. Valores `NaN` ou `Inf` fora da máscara geram `INVALID_INPUT_STACK` antes da inferência. Valores mascarados são preenchidos com `0.0` nos canais contínuos para manter o stack finito.

## Export opcional do input stack para auditoria

O `input_stack_10m.tif` é um artefato opcional para depuração técnica, beta científico e revisão de QA. Ele não deve ser obrigatório em produção, porque pode aumentar custo de storage e expor intermediários volumosos. O CLI mantém esse export desligado por padrão; habilite somente com `--export-input-stack`.

A exportação é controlada por `InputStackArtifactExportPolicy`:

- `enabled=False` por padrão;
- quando habilitada, o stack é exportado como GeoTIFF multibanda;
- o conteúdo é salvo por `ArtifactStorage`, sem expor path interno;
- o artifact usa o nome público `input_stack_10m.tif`.

Cada banda recebe tags derivadas do `input_schema.json`, incluindo índice, nome, fonte, dtype, unidade, escala e papel da máscara. O exportador também calcula estatísticas por canal para QA, ignorando pixels inválidos nos canais contínuos e registrando estatísticas completas para `nodata_mask`.

O adapter Rasterio fica em infraestrutura:

```text
src/dtm_sr/infrastructure/raster/input_stack_geotiff_exporter.py
```

A camada de aplicação depende apenas da porta `InputStackExporter`, mantendo o domínio e os casos de uso independentes de Rasterio/GDAL.

### Porta de modelo de super-resolução e fake model

A inferência de super-resolução é acessada pela porta `SuperResolutionModel`, definida na
camada de aplicação. A aplicação trafega `ModelInput` e `ModelOutput`; nenhum caso de uso
precisa importar PyTorch, carregar checkpoint ou conhecer GPU.

O `ModelInput` é criado a partir do `InputStack` já validado e mantém o layout
`[channels,height,width]` definido por `input_schema.json`. Antes de executar o modelo,
o fake runner valida quantidade e ordem dos canais contra o contrato versionado de 7 canais.
Falhas usam o código estável `INVALID_MODEL_INPUT`.

O `FakeSuperResolutionModel` fica em `dtm_sr.ml` e é determinístico. Ele permite CI e testes
E2E sem checkpoint, sem GPU e sem dependências de ML pesadas. O modelo real de PyTorch será
introduzido atrás da mesma porta em sprint posterior.

## Runner PyTorch real

O runner real fica isolado em `dtm_sr.ml.PyTorchModelRunner` e implementa a porta `SuperResolutionModel` sem acoplar API, fila, banco ou storage. Ele carrega o checkpoint por path configurável, calcula SHA256, registra device e versão do modelo nos metadados de saída e usa `torch.inference_mode()` durante a inferência.

Uso local para inspeção do checkpoint:

```bash
python -m pip install -e ".[dev,ml]"
python scripts/smoke_pytorch_model_runner.py --checkpoint models/deepdem_model.ckpt --device cpu
```

O checkpoint real não é versionado no Git. Quando `models/deepdem_model.ckpt` estiver ausente, o runner falha com `MODEL_NOT_FOUND`. O workflow `model-smoke-manual` é manual e não roda em PR comum.

O checkpoint POC pode conter apenas `state_dict`; nesse caso, a inspeção do arquivo funciona, mas a inferência real exige uma arquitetura/factory compatível antes de executar o forward pass. O CI comum continua usando `FakeSuperResolutionModel`.

## Inferência por tiles

A inferência de super-resolução pode ser executada por tiles para limitar a memória do forward do modelo. O componente `TilePlanner` calcula janelas determinísticas a partir do shape `[channels,height,width]` do `ModelInput` e o `TiledSuperResolutionRunner` executa qualquer implementação da porta `SuperResolutionModel` sobre cada tile.

Configuração padrão:

- `tile_size=128` para o núcleo útil de cada tile;
- `overlap=16` para reduzir artefatos de borda;
- `merge_strategy="crop_overlap"`, descartando a borda sobreposta de cada tile no merge;
- `max_tile_memory_mb=256.0` como limite defensivo por tile;
- `bytes_per_value=4` para estimativa de memória de `float32`.

O planner trata bordas com tiles menores quando a dimensão final não é múltipla de `tile_size`. O merge preserva exatamente a dimensão final do `ModelOutput`, e cada tile emite logs estruturados com `tile_index`, janela de entrada, memória estimada, `job_id` e `correlation_id` quando informados. No CLI real, `--tile-size` e `--tile-overlap` permitem ajustar essa etapa sem alterar código.

A estratégia `average` também está disponível para cenários em que se deseja média simples nas regiões sobrepostas. A configuração padrão permanece `crop_overlap`, porque ela evita usar pixels de borda interna quando há overlap suficiente.

Para reduzir o pico de RAM das etapas anteriores ao modelo, o executor real também pode quebrar a AOI completa em chunks espaciais WGS84. O padrão é `chunk_size_arc_minutes=10`, com limite máximo de `15` minutos de arco por lado e `chunk_overlap_arc_seconds=45`; cada chunk executa leitura FABDEM, STAC, alinhamento, stack e inferência separadamente. O mosaico final escolhe, nas áreas sobrepostas, o pixel mais distante da borda do chunk e registra `coverage_ratio`/`unfilled_pixel_count` na metadata.

## Worker fake E2E

O `FakePipelineWorker` prova o lifecycle ponta a ponta antes do modelo real e antes da fila externa. Ele conecta somente portas e componentes já isolados:

- `SatelliteImageryProvider`, normalmente `FakeSentinelProvider` no CI;
- `NDVICalculator`;
- `StackBuilder`;
- `SuperResolutionModel`, normalmente `FakeSuperResolutionModel`;
- `ModelOutputExporter`, usando o exportador temporário `AsciiGridModelOutputExporter`;
- `ArtifactStorage`;
- `JobRepository`.

O worker muda o job de `queued` para `running`, registra etapas observáveis e finaliza em `succeeded` quando o artifact fake é salvo. Em erro de stack, provider ou modelo, o job vai para `failed` com `FailureReason.code`, mensagem, `retryable` e o `step` em que a falha ocorreu.

No worker real, cada chunk concluído é gravado atomicamente em
`REAL_PIPELINE_CHUNK_CACHE_ROOT/<job_id>`. O endpoint
`POST /api/v1/jobs/{job_id}/retry` reenfileira somente falhas marcadas como
`retryable` e reutiliza os chunks cujo manifesto ainda corresponde ao MDT e às
opções Sentinel. Consultas STAC transitórias também usam retry exponencial
limitado por `STAC_RETRY_MAX_ATTEMPTS`, `STAC_RETRY_INITIAL_DELAY_SECONDS` e
`STAC_RETRY_MAX_DELAY_SECONDS`.

O artifact fake inicial é `<nome_do_arquivo_de_entrada>_sr_10m_fake.asc`, um Esri ASCII Grid gerado sem dependências nativas. Esse exportador é temporário para o harness de engenharia; o produto COG definitivo entra em sprint posterior.


## Exportador COG da saída final

O produto raster final é exportado como `<nome_do_arquivo_de_entrada>_sr_10m.tif` por `CogExporter`, um adapter de infraestrutura que implementa a porta `ModelOutputExporter`. A aplicação continua recebendo apenas `ModelOutputExportResult`, sem conhecer Rasterio/GDAL ou paths internos.

Configuração padrão do artefato final:

- arquivo público: `<nome_do_arquivo_de_entrada>_sr_10m.tif`;
- banda única com descrição `<nome_do_arquivo_de_entrada>_sr_10m`;
- `dtype=float32`;
- `nodata=-9999.0`;
- compressão `DEFLATE`;
- tiling interno habilitado;
- overviews internas quando a dimensão permite;
- CRS e transform preservados de `ModelOutput.target_grid`.

Após a escrita, o exportador tenta materializar o arquivo com o driver COG do GDAL quando disponível. Em ambientes sem esse driver, mantém um GeoTIFF interno tilado, comprimido e reabrível como fallback de infraestrutura. Em ambos os casos, ele reabre o raster em memória e valida `width`, `height`, `count`, CRS e transform antes de devolver os bytes para storage. Falhas de exportação usam `COG_EXPORT_ERROR`.

## Metadata e QA report

A camada `application.qa` contém `QAReportBuilder`, responsável por gerar dois relatórios JSON
associados ao artefato final `<nome_do_arquivo_de_entrada>_sr_10m.tif`.

- `metadata.json`: metadata técnica versionada para rastreabilidade de máquina.
- `qa_report.json`: relatório interpretável com modelo, hash, inputs, estatísticas, warnings,
  cenas Sentinel e checksums.

Os schemas são versionados por constantes explícitas:

- `metadata.v1` para metadata técnica.
- `qa-report.v1` para QA interpretável.

O builder não abre raster, não acessa storage e não chama provider externo. Ele recebe DTOs,
metadados e estatísticas já produzidos pelo pipeline, mantendo a separação entre aplicação,
infraestrutura e interfaces.

## Download seguro de artefatos

A API expõe o download por identificadores públicos, nunca por caminho interno de storage:

```text
GET /api/v1/jobs/{job_id}/artifacts/{artifact_id}/download
```

O endpoint autoriza o acesso no limite do job: o `artifact_id` precisa estar registrado para o
`job_id` solicitado antes de qualquer leitura no storage. Um artifact de outro job é tratado como
não encontrado, evitando vazamento de existência ou de localização interna.

A resposta de sucesso é um stream com:

- `Content-Disposition` usando apenas o nome público do artifact;
- `X-Artifact-Id`;
- `X-Checksum-SHA256`;
- `Content-Type` preservado da metadata registrada.

O endpoint não retorna `uri`, path absoluto ou detalhes de layout do adapter local. Downloads são
registrados em log estruturado com `event=artifact_downloaded`, `job_id`, `artifact_id`, tamanho e
`correlation_id`.

Artifacts inexistentes retornam envelope padronizado com `ARTIFACT_NOT_FOUND` e status `404`.

## Validação de integridade do output

A camada `application.validation` contém `OutputValidator`, que valida o raster final antes de ele
ser entregue como sucesso operacional. A validação é configurada por `OutputValidationPolicy` e roda
sobre dados e metadados já produzidos pelo pipeline, sem abrir arquivos e sem depender de Rasterio.

Validações bloqueantes incluem:

- valores `NaN` ou `Inf` fora da máscara inválida;
- CRS inesperado;
- resolução diferente da grade alvo além da tolerância configurada;
- bounds estruturalmente inválidos ou incompatíveis com a grade esperada;
- nodata não finito;
- ausência de pixels válidos.

Warnings de plausibilidade são não bloqueantes e entram no QA, por exemplo intervalo altimétrico
extremo ou valores fora da faixa configurada. O relatório de validação separa `errors` de `warnings`,
expõe estatísticas como `min`, `max`, `mean`, contagem de pixels válidos/nodata e pode ser serializado
para `qa_report.json`.

O `FakePipelineWorker` executa essa validação no step `quality_check`, antes de registrar o artifact
de saída. Se houver erro bloqueante, o job é marcado como `failed` com `INVALID_OUTPUT_RASTER` e o
artifact inválido não é entregue como sucesso.

## Fluxo UX MVP

O fluxo de interface do MVP está definido em três etapas:

1. **Enviar MDT:** upload de GeoTIFF/COG e validação antes do processamento.
2. **Acompanhar processamento:** status do job, timeline, warnings e falhas com próxima ação.
3. **Baixar resultados:** download de `<nome_do_arquivo_de_entrada>_sr_10m.tif`, `qa_report.json`, `metadata.json` e
   `input_stack_10m.tif` quando auditoria estiver habilitada.

A documentação de produto está em [UI/UX do SaaS](docs/06_UI_UX.md) e no
[fluxo UX MVP de três etapas](docs/ux/MVP_THREE_STEP_FLOW.md).

A microcopy do MVP deve tratar o output como produto derivado e experimental. A interface não deve
prometer MDT oficial, MDT verdadeiro de 10 m, equivalência a LiDAR ou dispensa de validação local em
uso crítico.

Checklist e teste exploratório:

- [Checklist de revisão UX do MVP](docs/ux/UX_REVIEW_CHECKLIST.md)
- [Teste exploratório UX com fixture](docs/ux/EXPLORATORY_TEST_WITH_FIXTURE.md)

## Frontend MVP

O Sprint 08 adiciona um frontend MVP estático em `frontend/`. Ele consome somente os contratos públicos da API REST versionada e mantém o fluxo em três etapas: enviar MDT, acompanhar processamento e baixar resultados.

Arquivos principais:

- `frontend/index.html`: shell da aplicação.
- `frontend/src/api-client.js`: client para `POST /api/v1/jobs`, `POST /api/v1/jobs/{job_id}/cancel`, `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs/{job_id}/artifacts` e downloads públicos autenticados por artifact.
- `frontend/src/config.js`: configuração local de `API_BASE_URL` e token interno.
- `frontend/src/components.js`: componentes de configuração, upload, timeline, preview simples, metadados, resultados e erro padronizado.
- `frontend/src/app.js`: orquestração de estado, upload, polling automático e carregamento de `metadata.json`/`qa_report.json` via endpoint público.

Execução local contra API real com auth:

```bash
# backend
AUTH_REQUIRED=true \
INTERNAL_AUTH_TOKENS=dev-token:local-user \
CORS_ALLOWED_ORIGINS=http://127.0.0.1:4173,http://localhost:4173 \
uvicorn dtm_sr.interfaces.api.app:create_app --factory --reload --host 127.0.0.1 --port 8000

# frontend
cd frontend
npm run serve
```

Na UI, use:

```text
API_BASE_URL=http://127.0.0.1:8000/api/v1
Token local=dev-token
```

A UI não acessa storage interno, não chama endpoints privados e não monta paths de arquivo. Downloads e preview usam `artifact.links.download`, retornado pela API pública, resolvido contra `API_BASE_URL` e baixado via `fetch` autenticado com `Authorization: Bearer <token>`. A timeline mostra porcentagem, ETA quando disponível e botão `Cancelar job` para estados `queued`/`running`. O preview aparece apenas quando existe artifact de thumbnail/hillshade/imagem e não adiciona ferramentas de edição cartográfica ao MVP. Warnings e metadados essenciais aparecem antes dos links de download.

## Frontend E2E com Playwright

O Sprint 08 adiciona testes E2E de frontend com Playwright em `frontend/e2e/`. Esses testes rodam contra a UI estática e interceptam a API pública com mocks determinísticos, portanto não dependem de internet, Sentinel real, storage real ou checkpoint.

Cenários cobertos:

- usuário configura API base URL local, envia uma fixture, acompanha status fake e baixa `<nome_do_arquivo_de_entrada>_sr_10m.tif` via endpoint público;
- todas as chamadas mockadas enviam `Authorization: Bearer <token>`;
- download público é resolvido por `API_BASE_URL` e não expõe storage interno;
- erro `401` mostra ação para corrigir token/auth;
- upload inválido exibe erro acionável usando o envelope público da API.

Execução local:

```bash
cd frontend
npm install
npx playwright install chromium
npm run test:e2e
```

O workflow `pull-request` roda os testes em PR. Em falha, Playwright retém screenshot, vídeo e trace em `frontend/playwright-report` e `frontend/test-results` para auditoria do problema.

## Autenticação e autorização por job

O Sprint 09 protege os endpoints de criação, consulta, listagem e download de artifacts com uma estratégia MVP de token interno via header HTTP:

```http
Authorization: Bearer <token>
```

A associação token → owner é configurada no boundary da API por `INTERNAL_AUTH_TOKENS`, no formato separado por vírgula:

```text
INTERNAL_AUTH_TOKENS=dev-token:dev-user,token-user-a:user-a
```

Cada job criado via `POST /api/v1/jobs` é associado ao owner autenticado. As rotas `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs/{job_id}/artifacts` e `GET /api/v1/jobs/{job_id}/artifacts/{artifact_id}/download` só retornam dados quando o token pertence ao mesmo owner do job. Acesso cross-user retorna `404` padronizado para evitar vazamento de existência do job.

Tokens ausentes ou inválidos retornam `401` com envelope público:

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "Authorization bearer token is required.",
    "details": {},
    "retryable": false
  }
}
```

Logs auditáveis registram `job_id`, `artifact_id`, `owner_id` e `correlation_id`, mas nunca imprimem o token recebido.

## Quotas e limites de processamento

O Sprint 09 adiciona quotas por owner antes de enfileirar processamento caro. A checagem ocorre no caso de uso `CreateRasterJob` depois da validação raster necessária para conhecer área, mas antes de salvar artifact, criar job persistido ou publicar mensagem na fila.

Limites default:

| Variável | Default | Descrição |
|---|---:|---|
| `QUOTA_MAX_UPLOAD_SIZE_BYTES` | `524288000` | Tamanho máximo do upload aceito para processamento. |
| `QUOTA_MAX_AREA_SQUARE_UNITS` | `100000000.0` | Área máxima do raster/AOI no CRS de entrada. |
| `QUOTA_MAX_CONCURRENT_JOBS_PER_OWNER` | `2` | Jobs simultâneos por owner em estados `created`, `validating`, `queued` ou `running`. |
| `QUOTA_MAX_JOBS_PER_PERIOD_PER_OWNER` | `25` | Submissões permitidas por owner na janela configurada. |
| `QUOTA_PERIOD_SECONDS` | `86400` | Janela de quota para submissões por período. |

Quando um limite é atingido, a API retorna `429` com código estável `QUOTA_EXCEEDED` e detalhes acionáveis:

```json
{
  "error": {
    "code": "QUOTA_EXCEEDED",
    "message": "Concurrent job quota exceeded for this user.",
    "details": {
      "limit": "CONCURRENT_JOBS",
      "actual": 2,
      "maximum": 2,
      "owner_id": "dev-user"
    },
    "retryable": true
  }
}
```

A resposta informa qual limite foi atingido. O token de autenticação não é incluído em logs nem detalhes de erro.

## Upload hardening

O Sprint 09 adiciona sanitização defensiva de upload antes da validação raster e antes de qualquer processamento caro. O endpoint `POST /api/v1/jobs` grava o arquivo recebido em um diretório temporário isolado, usando um nome interno controlado pelo servidor. O nome original é tratado apenas como metadado de exibição e nunca define o path final.

Regras do MVP:

| Configuração | Default | Descrição |
|---|---:|---|
| `UPLOAD_MAX_SIZE_BYTES` | `524288000` | Tamanho máximo aceito no boundary HTTP antes da validação raster. |
| `UPLOAD_TEMP_ROOT` | vazio | Diretório temporário opcional para uploads isolados. Quando vazio, usa o temporário do sistema operacional. |

Arquivos compactados, como `.zip`, `.tar`, `.gz`, `.7z` e `.rar`, são bloqueados no MVP salvo decisão explícita futura. O serviço usa extensão, MIME type e assinatura inicial do conteúdo apenas como sinais de hardening. A validação real de conteúdo raster continua sendo feita pelo `InputRasterValidator`, que abre o arquivo com o adapter geoespacial apropriado.

Falhas relevantes:

- upload maior que `UPLOAD_MAX_SIZE_BYTES` retorna `413` com código `UPLOAD_TOO_LARGE`;
- upload compactado retorna `422` com código `INVALID_REQUEST`;
- raster malformado retorna `422` com código `INVALID_RASTER`;
- temporários são removidos mesmo quando a validação falha.
## Security scans no CI

O Sprint 09 adiciona um job `security` ao workflow de pull request. Esse job roda antes de merge e bloqueia regressões de segurança em três frentes:

- **Gitleaks** para detecção de secrets no repositório e no diff do PR.
- **pip-audit** para vulnerabilidades em dependências Python instaladas com os extras `dev` e `api`.
- **Bandit** para SAST Python em `src` e `scripts`, com baseline explícito em `security/bandit-baseline.json`.

A política de severidade está documentada em [Security scan policy](docs/security/SECURITY_SCAN_POLICY.md). Achados aceitos ficam em [Accepted security findings](docs/security/accepted-findings.md) e precisam de justificativa, mitigação e gatilho de reavaliação.

Para rodar localmente os scanners Python:

```bash
make security-python
```

O scan de secrets depende do Gitleaks CLI ou do GitHub Action. Para validar o gate sem risco, use uma branch descartável com um secret fake reconhecido, confirme que o job `security` falha e apague a branch sem merge.


## Docker API e worker

O Sprint 10 adiciona um `Dockerfile` multi-stage com targets separados para API e worker. Essa separação é operacional: ambos continuam usando o mesmo pacote Python e a mesma arquitetura modular, sem transformar o domínio em microserviços.

Targets disponíveis:

| Target | Comando de entrada | Uso |
|---|---|---|
| `api` | `python -m uvicorn dtm_sr.interfaces.api.app:create_app --factory --host 0.0.0.0 --port 8000` | Servir a API REST pública. |
| `worker` | `python -m dtm_sr.interfaces.worker` | Processo de worker para execução assíncrona quando a fila persistente for conectada. |

Build local:

```bash
docker build --target api -t dtm-sr-api:local .
docker build --target worker -t dtm-sr-worker:local .
```

Ou via `Makefile`:

```bash
make docker-build-api
make docker-build-worker
make docker-healthcheck-api
```

Smoke da API:

```bash
docker run --rm -p 8000:8000 -e AUTH_REQUIRED=false dtm-sr-api:local
curl http://127.0.0.1:8000/api/v1/health
```

A imagem instala dependências geoespaciais de sistema, incluindo GDAL, PROJ e GEOS, e roda com usuário não-root `dtmsr` (`uid=10001`). Checkpoints, notebooks, `.env`, artifacts locais e `node_modules` são excluídos pelo `.dockerignore`.

## Docker Compose local

Sprint 10 adds a reproducible local stack for API, worker and local service dependencies.
The stack is intentionally local-only and uses fake provider/fake model defaults unless explicit
real-provider settings are supplied.

Copy the example environment when you want a local `.env` file:

```bash
cp .env.example .env
```

Validate the compose file without starting containers:

```bash
make compose-config
```

Start the local stack:

```bash
docker compose up --build
```

or use the Makefile target:

```bash
make compose-up
```

Smoke the API health endpoint with Docker Compose:

```bash
make compose-smoke
```

Stop and remove local containers:

```bash
make compose-down
```

The compose stack includes:

- `api`: FastAPI interface on `http://127.0.0.1:8000`.
- `worker`: worker entrypoint using the same modular application code.
- `postgres`: local job persistence for beta-like restarts.
- `redis`: local queue dependency placeholder for asynchronous processing.
- `minio`: local S3-compatible object storage dependency placeholder.

Default credentials in `docker-compose.yml` and `.env.example` are for local development only.
Do not reuse them in beta, staging or production.

## Postgres job repository

`PostgresJobRepository` implements the existing `JobRepository` port without changing domain or
application use cases. The API selects it with:

```bash
JOB_REPOSITORY_BACKEND=postgres
DATABASE_URL=postgresql://dtmsr:dtmsr-local-password@postgres:5432/dtmsr
```

The in-memory repository remains the default for unit tests and small local experiments. The
persistent adapter creates the beta bootstrap tables idempotently for jobs, artifacts, events and
owner association.

## Local bootstrap helper

Run a file-presence smoke check for the documented local bootstrap path:

```bash
bash scripts/bootstrap_local.sh --check
```

Print step-by-step local setup instructions:

```bash
bash scripts/bootstrap_local.sh
```

The fake provider and fake model are the default reproducible path. To run a manual checkpoint
smoke, place the real checkpoint at:

```text
models/deepdem_model.ckpt
```

Then validate the model metadata/hash with:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```


## Benchmark científico manual

O Sprint 11 adiciona um benchmark científico manual para comparar o MDT-SR derivado com baselines clássicos no mesmo grid e na mesma AOI. O fluxo inclui baselines bilinear e bicubic, condicionamento hidrológico clássico opcional separado da interpolação, métricas altimétricas, métricas geomorfológicas e avaliação hidrológica apenas quando houver referência adequada.

Dry-run local com fixture pequena:

```bash
python scripts/run_scientific_benchmark.py --config fixture-small --dry-run --seed 0 --output-dir benchmark-artifacts
```

O workflow `scientific-benchmark` é manual por `workflow_dispatch`; ele não roda em PR comum. Os artifacts incluem a configuração usada, tabela CSV/JSON de métricas e relatório hidrológico.

Leia: [Scientific benchmark](docs/science/SCIENTIFIC_BENCHMARK.md).

## Beta fechado e documentação operacional

Antes de operar em produção ou beta real, leia as limitações. O resultado é um MDT-SR 10 m derivado e experimental; não é LiDAR, não é MDT oficial e não deve sustentar decisões críticas sem QA e validação independente.

Guias principais:

- [Guia de instalação local](docs/operations/INSTALLATION_LOCAL.md)
- [Guia de uso da API e UI](docs/operations/API_UI_USER_GUIDE.md)
- [Guia operacional](docs/operations/OPERATOR_GUIDE.md)
- [Troubleshooting operacional](docs/operations/TROUBLESHOOTING.md)
- [Data card](docs/data/DATA_CARD.md)
- [Limitações por domínio geomorfológico](docs/science/DOMAIN_LIMITATIONS.md)
- [Política de releases](docs/release/RELEASE_POLICY.md)
- [Decisão go/no-go do beta fechado](docs/release/BETA_GO_NO_GO.md)

Fluxo fake local recomendado:

```bash
cp .env.example .env
docker compose up --build
```

Smoke operacional:

```bash
make compose-smoke
make qa
make security-python
```

O checkpoint real deve ficar fora do Git em `models/deepdem_model.ckpt`. O smoke manual do modelo só deve ser executado após cálculo e registro do SHA256 no model card.

## Governança de release

Toda release deve informar versão de produto, API, modelo e pipeline. Mudanças de comportamento devem atualizar [CHANGELOG.md](CHANGELOG.md), e contribuições devem seguir [CONTRIBUTING.md](CONTRIBUTING.md). Breaking changes exigem seção explícita no changelog, impacto, migração e owner.

Nenhum beta deve avançar se houver risco P0 sem owner ou decisão registrada em [BETA_GO_NO_GO.md](docs/release/BETA_GO_NO_GO.md).


## Worker real local

O Sprint 13 adiciona o `RealPipelineWorker` para consumir jobs `queued` e executar o pipeline real local por composição explícita de adapters:

1. carrega o artifact `input_raster` salvo pela API;
2. lê FABDEM e gera o target grid 10 m;
3. consulta o provider Sentinel-2 configurado;
4. alinha B02/B03/B04/B08 ao target grid;
5. constrói o input stack de 7 canais;
6. executa inferência tiled com o model runner configurado;
7. valida o output;
8. exporta `<nome_do_arquivo_de_entrada>_sr_10m.tif`;
9. registra `metadata.json` e `qa_report.json`.

Exemplo local:

```bash
WORKER_MODE=real \
MODEL_CHECKPOINT_PATH=models/deepdem_model.ckpt \
MODEL_DEVICE=cpu \
ENABLE_REAL_SENTINEL_PROVIDER=true \
SENTINEL_PROVIDER=stac \
STAC_API_URL=https://planetarycomputer.microsoft.com/api/stac/v1 \
STAC_COLLECTION_ID=sentinel-2-l2a \
STAC_PROVIDER_NAME=planetary-computer \
EXPORT_INPUT_STACK=true \
python -m dtm_sr.interfaces.worker
```

`MODEL_PATH` continua aceito como fallback de `MODEL_CHECKPOINT_PATH`. Para CI e desenvolvimento rápido, mantenha `WORKER_MODE=fake`; o fake worker segue determinístico e sem dependências geoespaciais ou ML pesadas.

## Go/no-go do pipeline real local

O Sprint 13 diferencia validação operacional local de benchmark científico. Antes de declarar beta `GO`, preencha o gate [Real Local Pipeline](docs/release/BETA_GO_NO_GO.md#real-local-pipeline) com evidências assináveis: comando executado, `job_id`, hash do checkpoint, provider STAC, janela temporal, `<nome_do_arquivo_de_entrada>_sr_10m.tif`, `metadata.json`, `qa_report.json` e, quando habilitado, `input_stack_10m.tif`.

A validação real local confirma integração operacional. Ela não autoriza claims de qualidade científica, equivalência a LiDAR, substituição de MDT oficial ou melhoria hidrológica sem benchmark publicado em [SCIENTIFIC_BENCHMARK.md](docs/science/SCIENTIFIC_BENCHMARK.md).
