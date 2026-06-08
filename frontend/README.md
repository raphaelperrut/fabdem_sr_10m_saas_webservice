# Frontend MVP

O frontend MVP é uma aplicação estática em HTML, CSS e JavaScript sem dependência de build. Ele consome apenas os contratos públicos da API REST versionada.

## Fluxo implementado

1. Enviar FABDEM/MDT 30 m por `POST /api/v1/jobs`.
2. Acompanhar status por polling em `GET /api/v1/jobs/{job_id}`.
3. Listar e baixar artifacts por `GET /api/v1/jobs/{job_id}/artifacts` e `GET /api/v1/jobs/{job_id}/artifacts/{artifact_id}/download`.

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
