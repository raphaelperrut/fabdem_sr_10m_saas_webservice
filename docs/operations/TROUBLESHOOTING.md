# Troubleshooting operacional

## API retorna 401

Causa provável: token ausente ou inválido.

Ação recomendada:

- confirme `AUTH_REQUIRED`;
- envie `Authorization: Bearer dev-token` em ambiente local;
- não publique o token em logs ou issues.

## API retorna 403 ou 404 em job existente

Causa provável: tentativa de acessar job de outro owner ou job inexistente.

Ação recomendada:

- confirme o token do owner correto;
- confira `job_id`;
- mantenha a resposta sem revelar existência cross-user.

## API retorna 413

Causa provável: upload maior que `UPLOAD_MAX_SIZE_BYTES`.

Ação recomendada:

- reduza a AOI;
- ajuste limite apenas em ambiente controlado;
- confirme que a quota falha antes de qualquer processamento caro.

## API retorna 422

Causa provável: raster malformado, CRS ausente, resolução fora do limite ou arquivo compactado bloqueado.

Ação recomendada:

- valide o GeoTIFF/COG fora do SaaS;
- confira CRS, transform, nodata e extensão;
- não envie `.zip`, `.tar`, `.gz` ou payload compactado no MVP.

## Job fica em queued

Causa provável: worker não está rodando ou fila não está conectada.

Ação recomendada:

```bash
docker compose ps
docker compose logs worker
```

## Output não aparece

Causa provável: falha de validação de output, erro de stack/modelo ou storage indisponível.

Ação recomendada:

- consulte status do job;
- leia `failure_reason`;
- confirme logs do worker;
- confira se `metadata.json` e `qa_report.json` foram registrados.

## Gitleaks falha no CI

Causa provável: secret real ou placeholder não allowlisted.

Ação recomendada:

- remova secret do histórico quando necessário;
- use placeholders explícitos apenas em docs/testes;
- atualize `.gitleaks.toml` somente com justificativa.
