# Decisão go/no-go do beta fechado

## Status

Decisão atual: `NO-GO até assinatura operacional e evidência real local`.

Este documento é assinável no repositório. A decisão final deve ser alterada para `GO` somente após revisão dos gates abaixo por owner responsável e após anexar evidência rastreável do pipeline real local. O pipeline real local valida integração operacional; ele não prova ganho científico, equivalência a LiDAR ou adequação para decisões críticas.

## Owners

| Área | Owner | Status |
|---|---|---|
| Produto e UX | A definir | pendente |
| Operação Docker/API | A definir | pendente |
| Segurança | A definir | pendente |
| Ciência/benchmark | A definir | pendente |
| Modelo/checkpoint | A definir | pendente |
| Pipeline real local | A definir | pendente |

## Checklist P0

- [ ] CI completo verde.
- [ ] `make qa` executado.
- [ ] `make security-python` executado.
- [ ] `make compose-smoke` executado em ambiente com Docker.
- [ ] `full_e2e_fake_pipeline` validado.
- [ ] `docker_compose_smoke` validado.
- [ ] `security_scan_green_or_justified` validado.
- [ ] Model card atualizado.
- [ ] Data card atualizado.
- [ ] Benchmark científico publicado ou marcado como dry-run sem claim de performance.
- [ ] Riscos P0 possuem owner e decisão.
- [ ] Limitações aparecem antes dos comandos de produção.
- [ ] Real Local Pipeline validado com artifacts rastreáveis e assinatura operacional.

## Security scans

Resultado esperado: verde. Caso exista achado aceito, ele deve estar documentado em [accepted-findings.md](../security/accepted-findings.md) com owner, severidade, justificativa e prazo de revisão.

## Benchmark

O beta não deve declarar ganho científico sem relatório em [SCIENTIFIC_BENCHMARK.md](../science/SCIENTIFIC_BENCHMARK.md), baseline comparável e referência adequada. Dry-run com fixture pequena valida reprodutibilidade, não desempenho científico.

## Real Local Pipeline

### Escopo validado

O Real Local Pipeline é o fluxo operacional local que conecta FABDEM GeoTIFF, Sentinel-2 via STAC, stack de 7 canais, checkpoint DeepDEM aceito, worker real local, exportação COG e artifacts de QA. Ele serve para provar que a integração local executa de ponta a ponta em ambiente controlado.

Este gate não valida qualidade científica final, acurácia altimétrica, equivalência a LiDAR, melhoria hidrológica ou adequação a uso regulatório. Essas conclusões exigem benchmark científico separado, dados de referência e assinatura da área de ciência.

### Limitações antes dos comandos

- A execução em CPU pode ser lenta e consumir memória proporcional à área, ao número de tiles e ao tamanho do raster.
- Áreas grandes devem ser evitadas no teste real local; use um recorte pequeno de FABDEM para reduzir risco de memória insuficiente.
- O provider STAC pode falhar por indisponibilidade, assets ausentes, autenticação, redirects, throttling ou COG remoto inacessível.
- Sentinel-2 pode não ter cena adequada na janela temporal escolhida ou pode exceder o limite de nuvem.
- O output `fabdem_sr_10m.tif` é experimental e derivado; não é MDT oficial, não é LiDAR e não substitui validação local.
- O checkpoint deve ser validado por SHA256 antes da execução real.

### Pré-requisitos obrigatórios

| Item | Valor esperado |
|---|---|
| Checkpoint aceito | `models/deepdem_model.ckpt` |
| SHA256 aceito | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| Arquitetura | `deepdem-smp-unet-resnet34` |
| FABDEM | GeoTIFF/COG válido, CRS definido, recorte pequeno e nodata conhecido quando disponível |
| STAC Planetary Computer | `https://planetarycomputer.microsoft.com/api/stac/v1` com collection `sentinel-2-l2a` |
| STAC Earth Search | `https://earth-search.aws.element84.com/v1` com collection `sentinel-2-l2a` |
| Bandas Sentinel-2 | `B02`, `B03`, `B04`, `B08` ou `blue`, `green`, `red`, `nir` |
| Janela temporal | Data inicial e final explícitas, preferencialmente 30 a 365 dias conforme disponibilidade local |
| Nuvem máxima | Valor explícito, por exemplo `30` |
| Ambiente local | Python com extras `dev,api,geo,ml,persistence` quando usar API/worker real |

### Configuração STAC de referência

Planetary Computer:

```bash
STAC_API_URL=https://planetarycomputer.microsoft.com/api/stac/v1
STAC_COLLECTION_ID=sentinel-2-l2a
STAC_PROVIDER_NAME=planetary-computer
STAC_MAX_ITEMS=5
STAC_TIMEOUT_SECONDS=60
```

Earth Search:

```bash
STAC_API_URL=https://earth-search.aws.element84.com/v1
STAC_COLLECTION_ID=sentinel-2-l2a
STAC_PROVIDER_NAME=earth-search
STAC_MAX_ITEMS=5
STAC_TIMEOUT_SECONDS=60
```

### Comando local real validado

Registrar aqui o comando exato usado pelo operador. Exemplo de referência:

```bash
AUTH_REQUIRED=true \
INTERNAL_AUTH_TOKENS=dev-token:local-user \
JOB_REPOSITORY_BACKEND=memory \
LOCAL_STORAGE_ROOT=var/artifacts \
CORS_ALLOWED_ORIGINS=http://127.0.0.1:4173,http://localhost:4173 \
uvicorn dtm_sr.interfaces.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Em outro terminal:

```bash
WORKER_MODE=real \
WORKER_RUN_ONCE=true \
MODEL_CHECKPOINT_PATH=models/deepdem_model.ckpt \
MODEL_DEVICE=cpu \
ENABLE_REAL_SENTINEL_PROVIDER=true \
SENTINEL_PROVIDER=stac \
STAC_API_URL=https://planetarycomputer.microsoft.com/api/stac/v1 \
STAC_COLLECTION_ID=sentinel-2-l2a \
STAC_PROVIDER_NAME=planetary-computer \
STAC_MAX_ITEMS=5 \
STAC_TIMEOUT_SECONDS=60 \
STAC_MAX_CLOUD_COVER=30 \
EXPORT_INPUT_STACK=true \
python -m dtm_sr.interfaces.worker
```

Frontend local:

```bash
cd frontend
npm run serve
```

Na UI, configurar:

```text
API_BASE_URL=http://127.0.0.1:8000/api/v1
Token local=dev-token
```

### Outputs esperados

| Artifact | Obrigatório | Evidência esperada |
|---|---|---|
| `fabdem_sr_10m.tif` | sim | Download público pelo endpoint `/api/v1/jobs/{job_id}/artifacts/{artifact_id}/download` |
| `metadata.json` | sim | Contém modelo, arquitetura, hash do checkpoint, CRS, shape e parâmetros efetivos |
| `qa_report.json` | sim | Contém validações de output, estatísticas e flags de QA |
| `input_stack_10m.tif` | condicional | Presente quando `EXPORT_INPUT_STACK=true` |
| `run_config.json` | recomendado | Presente em execução CLI ou anexado como evidência operacional |
| Logs sem secrets | sim | Logs não expõem token, path interno sensível ou secret |

### Evidências obrigatórias para GO

A decisão `GO` só pode ser assinada quando todas as evidências abaixo forem anexadas ou referenciadas por path, URL interno controlado, artifact de CI ou release note:

- [ ] Comando exato executado.
- [ ] `job_id` validado.
- [ ] Hash do checkpoint observado no output: `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.
- [ ] Provider STAC usado e janela temporal registrados.
- [ ] FABDEM de entrada identificado sem publicar dado sensível quando aplicável.
- [ ] `fabdem_sr_10m.tif` baixado pelo endpoint público.
- [ ] `metadata.json` anexado ou arquivado.
- [ ] `qa_report.json` anexado ou arquivado.
- [ ] `input_stack_10m.tif` anexado quando `EXPORT_INPUT_STACK=true`.
- [ ] Screenshots ou logs da UI demonstrando criação, polling e artifacts sem path interno.
- [ ] `make qa` verde no mesmo commit.
- [ ] Decisão científica mantida como experimental quando não houver benchmark real publicado.

### Checklist assinável do teste real local

| Campo | Valor |
|---|---|
| Data e hora | Pendente |
| Operador | Pendente |
| Revisão técnica | Pendente |
| Commit SHA | Pendente |
| Ambiente | Pendente |
| Sistema operacional | Pendente |
| Python | Pendente |
| Extras instalados | Pendente |
| Checkpoint SHA256 | Pendente |
| STAC provider | Pendente |
| Collection | Pendente |
| Janela temporal | Pendente |
| Max cloud cover | Pendente |
| FABDEM input | Pendente |
| AOI/bbox | Pendente |
| Job ID | Pendente |
| Artifact `fabdem_sr_10m.tif` | Pendente |
| Artifact `metadata.json` | Pendente |
| Artifact `qa_report.json` | Pendente |
| Artifact `input_stack_10m.tif` | Pendente ou N/A |
| Resultado | Pendente |
| Assinatura do operador | Pendente |
| Assinatura do owner | Pendente |

### Troubleshooting real local

| Sintoma | Causa provável | Ação |
|---|---|---|
| Checkpoint incompatível | Arquitetura ou SHA diferente do model card | Rode `scripts/check_model_checkpoint.py`, compare o hash aceito e use `architecture=deepdem-smp-unet-resnet34` |
| Asset Sentinel ausente | Cena STAC não possui `B02/B03/B04/B08` ou alias semântico | Troque janela temporal, provider ou valide assets retornados pelo STAC |
| COG remoto inacessível | URL expirada, provider indisponível, permissão ou rede | Teste o `href` fora do SaaS e ajuste timeout/provider |
| CRS/resolução incompatível | FABDEM sem CRS, transform inválido ou raster fora da política | Reprojete/recorte o FABDEM antes de submeter |
| Memória insuficiente | AOI grande, tiles demais ou CPU sem memória disponível | Reduza AOI, use `bbox`, aumente memória ou rode em ambiente controlado |
| UI mostra 401 | Token ausente ou diferente de `INTERNAL_AUTH_TOKENS` | Configure `Token local=dev-token` e reinicie API com auth correta |
| Artifacts não aparecem | Worker falhou ou storage não registrou artifact | Consulte `failure_reason`, logs do worker e endpoint de artifacts |

## Decisão final

| Campo | Valor |
|---|---|
| Decisão | NO-GO |
| Data | Pendente |
| Assinatura | Pendente |
| Evidência principal | CI, security scan, compose smoke, benchmark, model card, data card, artifacts do Real Local Pipeline |
| Artifacts exigidos | `fabdem_sr_10m.tif`, `metadata.json`, `qa_report.json`, `run_config.json` quando aplicável |
| Riscos aceitos | Nenhum risco P0 sem owner é aceito |
| Claim científico | Nenhum claim de qualidade científica sem benchmark correspondente |
