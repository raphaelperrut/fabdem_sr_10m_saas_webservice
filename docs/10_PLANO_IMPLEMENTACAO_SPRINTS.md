# Plano final de implementação por sprints

Este é o plano principal de execução. Ele assume sprints de 2 semanas, equipe enxuta e foco em MVP robusto antes de otimização científica ampla.

## Mapa de skills usadas

| Skill | Uso no projeto |
|---|---|
| `project-architecture` | Definir monólito modular, limites, dependências e ADRs. |
| `domain-specification` | Transformar domínio em specs testáveis. |
| `geospatial-pipeline` | Validar raster, Sentinel-2, stack e COG. |
| `ml-inference` | Encapsular DeepDEM/checkpoint e inferência por tiles. |
| `api-contract-review` | Projetar endpoints REST, erros e versionamento. |
| `ui-ux-product` | Criar experiência simples e honesta para usuário. |
| `test-quality-ci` | Definir testes, fixtures e quality gates. |
| `security-hardening` | Tratar upload, secrets, quotas, licenças e riscos. |
| `docker-devops` | Reprodutibilidade, Docker e deploy local. |
| `scientific-validation` | Benchmark, ablation e critérios de publicação. |

---

## Sprint 0 - Preparação, decisões e base documental

### Objetivo

Transformar o POC em um projeto implementável, com escopo honesto, arquitetura definida e riscos explícitos.

### Entregáveis

- Estrutura inicial de repositório.
- README inicial.
- ADR-0001: monólito modular com worker.
- Documento de premissas e riscos.
- Model card inicial do checkpoint anexo.
- Backlog priorizado.

### Critérios de aceite

- README explica objetivo, limitações e comandos iniciais.
- Existe decisão explícita de não prometer MDT verdadeiro de 10 m.
- Existe matriz de riscos P0/P1/P2.
- Existe plano de licenciamento de dados.

### Testes/CI

- Ainda sem aplicação completa.
- CI mínimo pode validar Markdown e estrutura de pastas.

### Atualização obrigatória do README

Adicionar:

- Escopo do MVP.
- O que está fora.
- Estrutura planejada.
- Aviso de produto experimental.

---

## Sprint 1 - Esqueleto de projeto, domínio e CI básico

### Objetivo

Criar base técnica limpa e testável.

### Implementação

- `pyproject.toml` com dependências base.
- Estrutura `src/domain`, `src/application`, `src/infrastructure`, `src/interfaces`, `src/ml`.
- Entidades/objetos de valor:
  - `RasterSpec`
  - `AreaOfInterest`
  - `Job`
  - `JobStatus`
  - `ModelInputSpec`
- Erros de domínio com códigos estáveis.
- CI com lint, format, type-check e pytest.

### Critérios de aceite

- Domínio não importa FastAPI, Rasterio, PyTorch ou SQLAlchemy.
- Testes unitários cobrem invariantes principais.
- CI roda em Pull Request.
- Falhas de domínio possuem mensagens claras.

### Testes

- `test_raster_spec_requires_crs`
- `test_raster_spec_rejects_invalid_transform`
- `test_job_state_transitions`
- `test_model_input_spec_channel_order`

### README

Atualizar comandos:

```bash
pip install -e '.[dev]'
ruff check .
mypy src
pytest
```

---

## Sprint 2 - Validação raster e armazenamento de artefatos

### Objetivo

Permitir ingestão segura de FABDEM sem ainda processar Sentinel-2 real.

### Implementação

- Adaptador Rasterio para leitura controlada.
- Validação de GeoTIFF/COG.
- Cálculo de bounds, área, estatísticas e nodata ratio.
- Storage local ou MinIO adapter.
- Repositório de jobs em memória ou SQLite/Postgres inicial.
- Fixtures pequenas em `tests/fixtures`.

### Critérios de aceite

- Arquivo inválido é rejeitado antes de criar job pesado.
- Arquivo válido gera `RasterSpec` e artefato armazenado.
- Nome original do arquivo não define path interno.
- Limite de área é aplicado.

### Testes

- Upload/ingestão com fixture válida.
- Rejeição de raster sem CRS.
- Rejeição de área acima do limite.
- Storage não permite path traversal.

### CI

- Adicionar dependências GDAL no workflow.
- Rodar testes com fixtures.

### README

Adicionar exemplo de fixture e limites de entrada.

---

## Sprint 3 - API REST assíncrona e lifecycle de jobs

### Objetivo

Expor API mínima para criar e consultar jobs.

### Implementação

- FastAPI.
- `POST /api/v1/jobs`.
- `GET /api/v1/jobs/{job_id}`.
- `GET /api/v1/jobs/{job_id}/artifacts`.
- Error handler padronizado.
- OpenAPI revisado.
- Worker fake que simula etapas.

### Critérios de aceite

- `POST /jobs` retorna `202 Accepted`.
- Nenhuma inferência roda dentro da request HTTP.
- Erros usam contrato estável.
- Status evolui por etapas.
- OpenAPI gerado.

### Testes

- Contract tests da API.
- Teste de erro 422 para raster inválido.
- Teste de job inexistente 404.
- Teste de autorização simples se já houver auth.

### CI

- Incluir teste de contrato OpenAPI.

### README

Adicionar comandos para rodar API local.

---

## Sprint 4 - Provider Sentinel-2 e composição RGB/NIR/NDVI

### Objetivo

Implementar aquisição de Sentinel-2 por porta/adaptador, com fake provider no CI e provider real opcional.

### Implementação

- Porta `SatelliteImageryProvider`.
- Fake provider com fixtures.
- Adaptador Google Earth Engine ou STAC inicial.
- Cálculo NDVI.
- Máscara de nuvem/sombra quando disponível.
- Metadata de datas, cenas e parâmetros.

### Critérios de aceite

- Pipeline funciona em CI sem internet/provider real.
- Provider real é habilitado apenas por configuração.
- Falha de provider gera erro recuperável.
- NDVI é finito e mascarado.
- Canais RGB/NIR mantêm ordem documentada.

### Testes

- Fake provider retorna bandas esperadas.
- NDVI com divisão por zero é tratado com epsilon.
- Falta de cena válida gera `NO_VALID_SENTINEL_SCENE`.
- Teste de alinhamento de grids.

### CI

- Testes com fake provider.
- Provider real somente workflow manual.

### README

Adicionar variáveis de ambiente do provider.

---

## Sprint 5 - Construção do input stack 10 m

### Objetivo

Gerar stack 7 canais compatível com o checkpoint.

### Implementação

- Reamostragem FABDEM para grid 10 m.
- Alinhamento de Sentinel-2 ao grid alvo.
- Stack multibanda.
- Contrato `input_schema.json`.
- Export opcional do `input_stack_10m.tif`.
- QA do stack.

### Critérios de aceite

- Stack possui exatamente 7 canais.
- Ordem dos canais é testada.
- CRS/transform/resolução coerentes.
- NaN/Inf fora da máscara bloqueia inferência.
- Stack pode ser reaberto por Rasterio.

### Testes

- Golden fixture do stack.
- Teste de ordem de canais.
- Teste de resampling de máscara por nearest.
- Teste de resampling contínuo.

### CI

- Adicionar golden stack pequeno.

### README

Documentar assinatura de canais.

---

## Sprint 6 - Model runner e inferência smoke

### Objetivo

Encapsular o checkpoint anexo como componente de inferência versionado.

### Implementação

- `ModelRunner` com PyTorch Lightning/PyTorch.
- Carregamento do checkpoint via path configurável.
- Inferência em CPU para smoke test.
- Inferência por tile pequeno.
- Controle de `eval()` e `no_grad()`.
- Model card `docs/model_cards/deepdem-fabdem-s2-v0.md`.

### Critérios de aceite

- Checkpoint carrega em ambiente limpo.
- Smoke test com fixture pequena gera saída finita.
- Erro de checkpoint ausente é claro.
- Modelo não conhece API/HTTP/storage.
- Metadados incluem hash do checkpoint.

### Testes

- `test_model_loads_checkpoint`
- `test_model_rejects_wrong_channel_count`
- `test_inference_output_shape`
- `test_inference_output_has_no_nan`

### CI

- Não subir checkpoint de 281 MB no repositório sem estratégia.
- Para CI, usar mini checkpoint/fake model ou artifact controlado.
- Smoke real pode ser workflow manual.

### README

Documentar como obter/posicionar checkpoint.

---

## Sprint 7 - Exportação COG, QA report e entrega de artefatos

### Objetivo

Entregar saída usável e auditável.

### Implementação

- Exportador COG.
- `qa_report.json`.
- `metadata.json`.
- Lista de artefatos via API.
- Download seguro.
- Retenção configurável.

### Critérios de aceite

- `fabdem_sr_10m.tif` abre em GDAL/Rasterio.
- Output possui CRS e transform corretos.
- QA report contém warnings e estatísticas.
- Artifacts não são listados para usuário não autorizado.
- Download não expõe caminho interno.

### Testes

- Validação COG.
- Validação metadados.
- Teste de download autorizado.
- Teste de job sem artefatos antes de completar.

### CI

- Adicionar teste `rio cogeo` ou validação GDAL equivalente.

### README

Adicionar exemplos de download e interpretação do QA.

---

## Sprint 8 - UI/UX MVP

### Objetivo

Criar interface simples e elegante para upload, acompanhamento e download.

### Implementação

- Tela de novo processamento.
- Tela de validação.
- Timeline do job.
- Tela de resultado.
- Preview/hillshade simples.
- Tratamento de erros amigável.

### Critérios de aceite

- Usuário cria job em até 3 passos.
- Não há botões técnicos desnecessários.
- Aviso de limitação técnica é visível.
- Erros têm ação recomendada.
- UI consome apenas API pública.

### Testes

- Component tests.
- E2E com Playwright: upload fixture, status, resultado fake.
- Teste de acessibilidade básico.

### CI

- Lint frontend.
- Testes frontend.
- Build frontend.

### README

Adicionar comandos frontend.

---

## Sprint 9 - Segurança, quotas e hardening beta

### Objetivo

Preparar beta privado com proteção mínima.

### Implementação

- Autenticação simples/OIDC conforme contexto.
- Autorização por job.
- Rate limit.
- Quotas de área e jobs simultâneos.
- Sanitização de upload.
- Gitleaks, bandit, pip-audit no CI.
- Política de retenção.

### Critérios de aceite

- Usuário não acessa job de outro usuário.
- Limites são aplicados antes do processamento caro.
- Secrets não aparecem em logs.
- Security scan sem alta severidade não justificada.
- Retenção limpa artefatos expirados.

### Testes

- Cross-user access denied.
- Rate limit.
- Quota exceeded.
- Upload malformado.
- Logs sem secrets em teste controlado.

### README

Documentar variáveis de segurança e quotas.

---

## Sprint 10 - Docker Compose e reprodutibilidade

### Objetivo

Permitir replicação local por outros usuários.

### Implementação

- Dockerfile API.
- Dockerfile worker.
- Docker Compose com Postgres, Redis, MinIO.
- `.env.example`.
- Healthchecks.
- Script de bootstrap.

### Critérios de aceite

- `docker compose up --build` sobe stack local.
- API responde healthcheck.
- Worker processa fixture.
- Testes podem rodar no container.
- README possui comandos completos.

### Testes

- Docker build no CI.
- Smoke de API containerizada.
- Smoke de worker com fake provider.

### README

Adicionar seção Docker completa.

---

## Sprint 11 - Benchmark científico e validação crítica

### Objetivo

Evitar alegações frágeis e produzir base para publicação.

### Implementação

- Baselines bilinear/bicubic.
- Métricas altimétricas.
- Métricas geomorfológicas.
- Métricas hidrológicas/cartográficas quando houver referência.
- Ablation com/sem Sentinel.
- Relatório benchmark.

### Critérios de aceite

- Todo ganho é comparado contra baseline.
- Resultados segmentados por domínio geomorfológico.
- Limitações são explicitadas.
- Se não houver ganho downstream, o relatório recomenda restrição de uso.

### Testes

- Reprodutibilidade de benchmark com seed/config.
- Validação de fixtures.
- Checagem de regressão de métricas.

### CI

- Workflow manual `scientific-benchmark`.

### README

Adicionar como rodar benchmark e interpretar resultados.

---

## Sprint 12 - Beta fechado e preparação de publicação

### Objetivo

Consolidar produto beta e material científico.

### Implementação

- Documentação final de operação.
- Referências científicas.
- Limitações por domínio.
- Model card completo.
- Data card.
- Changelog.
- Guia de contribuição.

### Critérios de aceite

- Usuário externo consegue rodar via Docker.
- Pesquisador consegue rastrear método e referências.
- Resultados de benchmark têm tabelas exportáveis.
- README está completo.
- Riscos remanescentes estão documentados.

### Testes

- E2E completo com fixture.
- Teste de instalação limpa.
- Teste de documentação: comandos executam.

### README

Atualizar:

- Instalação.
- Docker.
- API.
- UI.
- Benchmarks.
- Limitações.
- Citações/referências.

---

## Backlog pós-MVP

- Mapa de confiança/incerteza.
- Hydro-conditioning com ablation separado.
- Provider STAC alternativo.
- Treinamento regionalizado Brasil.
- Active learning para regiões problemáticas.
- Export STAC dos produtos.
- Multi-tenant avançado.
- Billing.
- GPU worker pool.
- Kubernetes apenas se houver necessidade operacional comprovada.

## Referências de governança Sprint 00

- [ADR-0001](adr/ADR-0001-monolito-modular-com-worker-assincrono.md)
- [Model card v0](model_cards/deepdem-fabdem-s2-v0.md)
- [Matriz de riscos e go/no-go](risks/RISK_MATRIX.md)
- [Checklist de release](release/RELEASE_CHECKLIST.md)
