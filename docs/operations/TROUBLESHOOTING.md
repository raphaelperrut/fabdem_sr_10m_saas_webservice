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

## CLI real local falha antes de gerar artifacts

Causa provável: falha de STAC, checkpoint, CRS, alinhamento, inferência, validação de output ou memória durante o modo completo do `scripts/run_real_local_pipeline.py`.

Ação recomendada:

- consulte `failure_report.json` no `--output-dir`;
- use `step`, `code`, `message` e `retryable` para decidir correção ou nova tentativa;
- rode novamente com `--dry-run` para isolar erro de configuração;
- use `--bbox` em WGS84 para limitar a busca STAC e também a janela FABDEM processada pelo CLI;
- revise `--max-output-pixels` ou use `--allow-large-run` somente quando a execução grande for intencional;
- valide `metadata.json` e `qa_report.json` apenas quando `status=succeeded`.

## Pipeline real local falha por checkpoint incompatível

Causa provável: `models/deepdem_model.ckpt` não corresponde ao checkpoint aceito no model card, ou foi usado runner sem `architecture=deepdem-smp-unet-resnet34`.

Ação recomendada:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```

Confirme o SHA256 aceito `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`, o prefixo removido `model.`, `missing_keys=[]` e `unexpected_keys=[]`.

## Pipeline real local não encontra asset Sentinel-2

Causa provável: a cena STAC não possui assets `B02`, `B03`, `B04`, `B08` ou aliases `blue`, `green`, `red`, `nir`.

Ação recomendada:

- aumente ou desloque a janela temporal;
- reduza `STAC_MAX_CLOUD_COVER` apenas quando houver cenas suficientes;
- troque entre Planetary Computer e Earth Search;
- registre provider, collection, item e assets ausentes no `failure_reason`.

## COG remoto Sentinel-2 está inacessível

Causa provável: rede local, timeout, URL expirada, asset protegido ou provider indisponível.

Ação recomendada:

- abra o `href` em ferramenta externa ou Rasterio/GDAL;
- aumente `STAC_TIMEOUT_SECONDS` em ambiente controlado;
- tente provider alternativo;
- preserve `details.step` e `retryable` para decidir nova tentativa.

## CRS ou resolução incompatível

Causa provável: FABDEM sem CRS, transform inválido, raster sem georreferenciamento ou AOI fora da política de validação.

Ação recomendada:

- valide o GeoTIFF antes do upload;
- recorte uma AOI menor;
- reprojete para CRS adequado quando necessário;
- confirme bounds, resolução e nodata no `metadata.json`.

## Memória insuficiente no pipeline real local

Causa provável: AOI grande, muitos tiles, input stack exportado ou execução CPU sem memória disponível.

Ação recomendada:

- use um recorte FABDEM pequeno para o gate real local;
- reduza AOI via `--bbox`, que no CLI limita STAC e processamento raster;
- desative `--export-input-stack` se o artifact intermediário não for necessário;
- ajuste `--tile-size` e `--tile-overlap` para reduzir memória por inferência;
- mantenha `--max-output-pixels` ativo para evitar full-tile acidental;
- execute em máquina com mais RAM antes de considerar falha de produto.

## Limpeza de temporários pela UI não remove arquivos esperados

Causa provável: o diretório não está listado em `UPLOAD_TEMP_ROOT` ou `CLEANUP_TEMP_ROOTS`, ou o arquivo é um artifact final registrado e não deve ser removido pela rotina de limpeza.

Ação recomendada:

- configure apenas diretórios temporários em `CLEANUP_TEMP_ROOTS`;
- não inclua `var/artifacts` se quiser preservar downloads finais;
- use o botão "Limpar temporários" após baixar artifacts finais;
- confirme a resposta `temporary-cleanup.v1` para ver contagem de arquivos, diretórios, caminhos ignorados e erros.

### FABDEM CRS ausente ou inválido antes da busca STAC

Sintoma: job real falha em `acquiring_sentinel` com `REAL_RASTER_FABDEM_CRS_MISSING` ou `REAL_RASTER_AOI_TRANSFORM_FAILED`.

Causa provável: o GeoTIFF FABDEM não tem CRS gravado, usa CRS inválido ou não pode ter seus bounds transformados para `EPSG:4326` para a consulta STAC.

Ações:

- valide o CRS do FABDEM com `gdalinfo` ou Rasterio antes do upload;
- gere o recorte FABDEM com CRS explícito e projetado apropriado;
- confirme que o bounds do raster é coerente com a área de interesse;
- não reprojete manualmente o raster para WGS84 só para contornar STAC: o raster deve permanecer em CRS adequado ao grid de 10 m e somente a AOI de busca STAC é transformada pelo worker.

