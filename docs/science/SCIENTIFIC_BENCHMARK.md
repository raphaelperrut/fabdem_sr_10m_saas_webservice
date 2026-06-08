# Scientific benchmark

## Objetivo

O benchmark científico existe para comparar o MDT-SR derivado contra baselines explícitos e referências adequadas. O relatório não deve atribuir ganho ao modelo sem confrontar pelo menos uma interpolação clássica no mesmo grid e na mesma AOI.

## Baselines

Os baselines implementados são:

- `bilinear`: interpolação determinística do FABDEM 30 m para o grid alvo 10 m.
- `bicubic`: interpolação bicúbica determinística para a mesma grade.
- `simple_depression_fill`: condicionamento hidrológico clássico opcional, aplicado separadamente do método de interpolação.

O método comparado é gravado nos metadados de cada output. Condicionamento hidrológico não é confundido com super-resolução neural.

## Métricas altimétricas

O grupo altimétrico inclui:

- MAE.
- RMSE.
- mediana do erro.
- MAD.

Todas as métricas ignoram nodata e máscara inválida quando fornecidos.

## Métricas geomorfológicas

O grupo geomorfológico inclui:

- erro de declividade.
- erro de curvatura por aproximação discreta.
- erro de roughness/TRI simplificado.

Essas métricas não substituem validação local, mas ajudam a detectar suavização ou microrelevo espúrio.

## Avaliação hidrológica

Métricas hidrológicas só são calculadas quando há referência raster ou vetorial adequada. Sem referência, o relatório deve registrar warning e não deve declarar melhoria downstream.

Quando a referência existe, o MVP calcula:

- precision, recall e F1 da rede.
- desconexões relativas.
- distância lateral média em células.
- recall de cabeceiras.

O relatório registra domínio geomorfológico e incertezas da referência.

## Workflow manual

O workflow `scientific-benchmark` roda somente por `workflow_dispatch`. Ele aceita `benchmark_config`, `dry_run` e `seed`, publica os artifacts de relatório e não roda em PR comum.

Dry-run local:

```bash
python scripts/run_scientific_benchmark.py --config fixture-small --dry-run --seed 0 --output-dir benchmark-artifacts
```

Artifacts esperados:

```text
benchmark-artifacts/
  benchmark_config.json
  metrics.json
  metrics.csv
  hydrology.json
```
