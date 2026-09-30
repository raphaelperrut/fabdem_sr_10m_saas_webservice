# Diagnóstico SR × interpolação externa

Delta = MDT-SR − baseline externo, em metros.
MAE e RMSE são diferenças entre superfícies; não medem acurácia contra o terreno real.

SR: `D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif`
Baseline: `D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif`

- grid_alignment_tolerance_pixels = 0.0001
- maximum_grid_corner_offset_pixels = 2.4123547441089716e-05
- resampling = none

Rejeição espacial somente quando o deslocamento máximo nos quatro cantos é > tolerância; igualdade é aceita, sem arredondamento na decisão.

| Métrica | Valor |
| --- | ---: |
| valid_pixel_count | 664636703 |
| min | -1252.9369506835938 |
| max | 53.145442962646484 |
| mean | -0.015520521108877142 |
| median | 0.0 |
| std_population | 5.140274475805102 |
| mae_surface_difference | 1.0933612782006028 |
| rmse_surface_difference | 5.1402979070467225 |
| percentiles.P01 | -5.924560546875 |
| percentiles.P05 | -2.9605117797851563 |
| percentiles.P50 | 0.0 |
| percentiles.P95 | 2.9701004028320295 |
| percentiles.P99 | 5.95523162841797 |
| absolute_difference_gt_percent.0.1 | 69.06789256867145 |
| absolute_difference_gt_percent.0.5 | 48.62262203416112 |
| absolute_difference_gt_percent.1.0 | 33.377358637986625 |
| coverage.total_grid_pixels | 664636703 |
| coverage.sr_valid_pixels | 664636703 |
| coverage.baseline_valid_pixels | 664636703 |
| coverage.union_valid_pixels | 664636703 |
| coverage.common_valid_pixels | 664636703 |
| coverage.common_percent_of_grid | 100.0 |
| coverage.common_percent_of_valid_union | 100.0 |
| coverage.common_percent_of_sr_valid | 100.0 |
| coverage.common_percent_of_baseline_valid | 100.0 |

Mediana e percentis: **estimados**
(amostra 200000/664636703; semente 42; prioridades uniformes PCG64, sem reposição).
Demais métricas usam todos os pixels válidos em comum; desvio-padrão populacional.
Limiares são estritamente superiores (>) e expressos em metros.
Cobertura principal: interseção / união válida; também há frações da grade e de cada raster.

## Limitações

- No independent terrain reference: no accuracy or hydrological gain is established.
- Elevations must already use meters and a common vertical datum; untagged units and vertical datum equivalence cannot be verified automatically.
- Coverage is a pixel-count fraction (constant affine map-area), not geodesic area weighting for geographic grids.
- Median/percentiles are estimates when population exceeds sample capacity; all other statistics use every common valid pixel, with float64 arithmetic.
- Reproduce sampling with the same seed, block size, inputs and NumPy version.
- RAM arrays are bounded by block and sample sizes; GDAL may decode full native TIFF strips/blocks and uses its own cache. SHA256 adds sequential input reads.
- Inputs must remain unchanged during the diagnostic run.
- Corresponding pixels are compared by index without resampling; negligible affine differences are accepted only within the reported corner pixel tolerance.

Consulte diagnosis.json para grades, hashes, versões e parâmetros completos.
