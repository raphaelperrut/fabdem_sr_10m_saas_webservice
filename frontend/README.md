# Frontend MVP

O frontend MVP é uma aplicação estática em HTML, CSS e JavaScript sem dependência de build. Ele consome apenas os contratos públicos da API REST versionada.

## Fluxo implementado

1. Enviar FABDEM/MDT 30 m por `POST /api/v1/jobs`.
2. Acompanhar status por polling em `GET /api/v1/jobs/{job_id}`.
3. Listar, pré-visualizar e baixar artifacts por `GET /api/v1/jobs/{job_id}/artifacts` e `GET /api/v1/jobs/{job_id}/artifacts/{artifact_id}/download`.

## Preview simples

A tela de resultado exibe um preview leve quando a API registra um artifact de thumbnail, hillshade, preview ou imagem. O preview usa somente o endpoint público de download e serve para triagem visual rápida; ele não oferece edição cartográfica, medição avançada, reprojeção interativa ou ferramentas GIS completas.

O painel de metadados mostra área aproximada, resolução, CRS e warnings antes dos botões de download. Quando `metadata.json` e `qa_report.json` estão disponíveis, a UI baixa esses JSONs pelo endpoint público de artifact e preenche o painel sem acessar storage interno.

## Execução local

Com a API rodando em `http://localhost:8000`, sirva os arquivos estáticos em outro terminal:

```bash
cd frontend
python -m http.server 5173
```

Abra `http://localhost:5173` no navegador. Para usar outra base de API, defina `window.DTM_SR_API_BASE_URL` antes de carregar `src/app.js`.

## Regras de fronteira

- A UI não acessa storage interno.
- A UI não monta paths de arquivo.
- Downloads usam apenas o link público `artifact.links.download` retornado pela API.
- Erros usam o envelope público `{ "error": { ... } }`.
- A interface descreve o resultado como MDT-SR 10 m derivado e experimental, nunca como MDT oficial ou equivalente a LiDAR.

## Testes E2E

Os testes E2E usam Playwright e ficam em `frontend/e2e/`. Eles sobem um servidor estático local e interceptam as chamadas para `/api/v1`, simulando o pipeline fake sem Sentinel real, sem checkpoint e sem internet durante a execução do teste.

Instalação e execução local:

```bash
npm install
npx playwright install chromium
npm run test:e2e
```

Cenários obrigatórios:

- `e2e_user_submits_job_and_downloads_fake_result`: upload de fixture em memória, status fake, artifacts e download do raster fake;
- `e2e_invalid_upload_shows_actionable_error`: erro `INVALID_RASTER` com próxima ação recomendada.

Em CI, falhas retêm screenshot, vídeo, trace e HTML report como artifacts de diagnóstico.
