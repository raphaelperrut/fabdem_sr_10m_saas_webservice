# Pipeline geoespacial e ML

## Visão geral

```text
FABDEM 30 m upload/reference
  -> validação raster
  -> extração da AOI
  -> consulta Sentinel-2
  -> composição RGB/NIR 10 m
  -> cálculo NDVI
  -> alinhamento e reamostragem
  -> stack 7 canais
  -> inferência DeepDEM adaptado
  -> QA geoespacial/numerico
  -> export COG + metadata + relatório
```

## Contrato de canais do modelo v0

Baseado no README/notebook anexo, o modelo DeepDEM adaptado usa 7 canais e prevê correção residual. Para o SaaS, a assinatura deve ser congelada e testada.

| Índice | Canal | Resolução alvo | Observação |
|---:|---|---:|---|
| 1 | FABDEM/SRTM reamostrado ou tendência | 10 m | No POC aparece como `dsm`; para produção declarar se é valor reamostrado ou tendência suavizada. |
| 2 | Sentinel-2 Red/B04 | 10 m | RGB deve manter escala documentada. |
| 3 | Sentinel-2 Green/B03 | 10 m | Ordem precisa ser explícita. |
| 4 | Sentinel-2 Blue/B02 | 10 m | Evitar confusão RGB vs BGR. |
| 5 | Sentinel-2 NIR/B08 | 10 m | Usado também no NDVI. |
| 6 | NDVI | 10 m | Calcular com epsilon e máscara. |
| 7 | Nodata mask | 10 m | 1 para válido ou inválido deve ser padronizado e testado. |

## Etapa 1: validação da entrada

Checagens obrigatórias:

- Arquivo legível por Rasterio/GDAL.
- Driver permitido: GeoTIFF/COG.
- CRS presente.
- Transform afim válido.
- Bounds finitos.
- Pixel size próximo ao esperado para 30 m ou 1 arc-second, dependendo do CRS.
- Área máxima dentro da quota.
- Nodata definido ou máscara detectável.
- Ausência de NaN/Inf em proporção crítica.
- Estatísticas plausíveis de elevação.

Decisão crítica: não aceitar raster em qualquer projeção sem política. A implementação deve escolher uma política:

1. Manter CRS de entrada e buscar/reprojetar Sentinel para ele.
2. Reprojetar tudo para UTM local ou EPSG apropriado por AOI.
3. Usar grid geográfico apenas quando tecnicamente justificado.

Para produto 10 m, a opção 2 tende a ser mais consistente para métricas e pixel size em metros.

## Etapa 2: aquisição Sentinel-2

Parâmetros mínimos configuráveis:

- Janela temporal padrão: exemplo, últimos 12 ou 24 meses em relação à data do job, ou intervalo informado pelo usuário.
- Limite de nebulosidade.
- Provider: Google Earth Engine no MVP; STAC/Copernicus/INPE como alternativa planejada.
- Estratégia de composição: median/percentile/least-cloud.
- Máscara de nuvem/sombra: provider-specific.

Erros recuperáveis:

- `NO_VALID_SENTINEL_SCENE`
- `PROVIDER_RATE_LIMITED`
- `PROVIDER_AUTH_FAILED`
- `AOI_TOO_LARGE_FOR_PROVIDER`
- `EXPORT_TIMEOUT`

## Etapa 3: pré-processamento

Regras:

- Todos os canais devem ser alinhados ao mesmo grid 10 m.
- Reamostragem de dados contínuos: bilinear/cubic conforme especificação.
- Reamostragem de máscaras: nearest.
- Escalas radiométricas devem ser normalizadas de forma idêntica ao treino.
- Estatísticas de normalização devem ser versionadas.
- A ordem dos canais deve ser serializada em `metadata.json`.

## Etapa 4: inferência

Estratégia recomendada:

- Inferência por tiles de 256x256 ou 512x512.
- Overlap configurável para reduzir bordas.
- Chunking espacial WGS84 de até 10' x 10' antes do alinhamento/stack para limitar pico de RAM em áreas grandes.
- Janela de blend no merge.
- `torch.no_grad()` e modo `eval()`.
- CPU smoke test obrigatório; GPU opcional por ambiente.
- Limite de memória por job.
- Timeout por etapa.

## Etapa 5: pós-processamento mínimo

No MVP:

- Remover valores NaN/Inf.
- Aplicar máscara de nodata.
- Exportar COG.
- Gerar estatísticas.
- Checar alinhamento com input.

Não aplicar hydro-conditioning automático no MVP sem benchmark, porque ele pode gerar ganho artificial ou deformar terreno sem transparência. Planejar como sprint separado com ablation.

## Etapa 6: QA report

Campos mínimos:

```json
{
  "job_id": "...",
  "pipeline_version": "...",
  "model_version": "...",
  "input": {
    "crs": "...",
    "resolution": [30, 30],
    "bounds": [0, 0, 0, 0],
    "nodata_ratio": 0.0
  },
  "sentinel": {
    "provider": "gee",
    "date_range": ["YYYY-MM-DD", "YYYY-MM-DD"],
    "scene_count": 0,
    "cloud_policy": "..."
  },
  "output": {
    "crs": "...",
    "resolution": [10, 10],
    "nan_count": 0,
    "min": 0.0,
    "max": 0.0,
    "mean": 0.0
  },
  "warnings": []
}
```

## Melhorias necessárias no POC atual antes de virar serviço

1. Remover dependência de Google Colab/Drive.
2. Remover comandos `!pip install` de notebook como mecanismo de produção.
3. Fixar dependências com lockfile.
4. Parametrizar projeto Earth Engine por variável segura.
5. Encapsular DeepDEM/Unet em `ModelRunner` testável.
6. Versionar assinatura dos canais.
7. Criar fixtures pequenas para CI.
8. Validar checkpoint no boot do worker.
9. Separar treino de inferência.
10. Criar benchmark contra bilinear/bicubic antes de alegar ganho.
11. Documentar escala/normalização dos canais Sentinel.
12. Medir desempenho e custo por km².

## Benchmark mínimo

Comparar:

1. FABDEM 30 m bruto.
2. FABDEM bilinear para 10 m.
3. FABDEM bicubic para 10 m.
4. Modelo DeepDEM v0.
5. Modelo DeepDEM v0 + QA/pós-processamento mínimo.
6. Futuro modelo calibrado Brasil.
7. Futuro modelo com perdas hidrológicas.
8. Futuro modelo + hydro-conditioning.

Métricas:

- MAE/RMSE onde houver MDT local.
- Erro de slope/curvatura.
- Continuidade de drenagem derivada.
- Desvio lateral de rede.
- Percentual de trechos aceitos sem edição.
- Tempo de processamento por km².
