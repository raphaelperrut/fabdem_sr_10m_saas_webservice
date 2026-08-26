# Guia de uso da API e UI

## Escopo de uso do beta

O beta fechado permite criar jobs com upload de FABDEM/MDT, acompanhar status e baixar artifacts. A saída é um MDT-SR 10 m derivado e experimental. Ela deve ser avaliada com `qa_report.json` antes de qualquer uso técnico.

## Autenticação local

Quando `AUTH_REQUIRED=true`, envie token interno MVP:

```http
Authorization: Bearer dev-token
```

Tokens reais de beta devem ser provisionados pelo operador e nunca registrados em logs, screenshots ou issues públicas.

## Fluxo pela UI

1. Abra a UI local.
2. Selecione um GeoTIFF/COG de entrada.
3. Clique em `Criar job`.
4. Acompanhe a timeline até `Concluído` ou `Falha`.
5. Leia warnings e metadados antes de baixar artifacts.
6. Baixe `<nome_do_arquivo_de_entrada>_sr_10m.tif`, `metadata.json` e `qa_report.json` quando disponíveis.

A UI consome somente endpoints públicos da API e nunca acessa paths internos de storage.

## Fluxo pela API

Healthcheck:

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Criar job:

```bash
curl -fsS -X POST \
  -H "Authorization: Bearer dev-token" \
  -F "file=@tests/fixtures/fabdem/fabdem_fixture.tif" \
  http://127.0.0.1:8000/api/v1/jobs
```

Consultar status:

```bash
curl -fsS \
  -H "Authorization: Bearer dev-token" \
  http://127.0.0.1:8000/api/v1/jobs/job_example
```

Listar artifacts:

```bash
curl -fsS \
  -H "Authorization: Bearer dev-token" \
  http://127.0.0.1:8000/api/v1/jobs/job_example/artifacts
```

Baixar artifact por endpoint público:

```bash
curl -fsS -L \
  -H "Authorization: Bearer dev-token" \
  -o <nome_do_arquivo_de_entrada>_sr_10m.tif \
  http://127.0.0.1:8000/api/v1/jobs/job_example/artifacts/artifact_output/download
```

## Interpretação de resultados

- `metadata.json`: rastreabilidade técnica, hashes, grid, provider e metadados de execução.
- `qa_report.json`: visão interpretável, warnings e checks de qualidade.
- `<nome_do_arquivo_de_entrada>_sr_10m.tif`: raster final derivado, não oficial.

Warnings não bloqueantes devem aparecer antes do download. Erros bloqueantes impedem a entrega do output como sucesso.
