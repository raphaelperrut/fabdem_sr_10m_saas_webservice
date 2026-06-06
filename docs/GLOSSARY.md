# Glossário

| Termo | Definição operacional |
|---|---|
| MDT | Modelo Digital do Terreno. Representa superfície de terreno, idealmente sem objetos acima do solo. Neste projeto, o output é sempre um MDT-SR derivado, não uma observação direta. |
| FABDEM | Dataset global de elevação de 30 m derivado do Copernicus DEM com remoção de vieses de florestas e edificações. É a base altimétrica de entrada do MVP. |
| Sentinel-2 | Missão óptica Copernicus usada como fonte auxiliar RGB/NIR em 10 m para guiar padrões espaciais, sem medir elevação diretamente. |
| NDVI | Índice de vegetação calculado a partir de NIR e Red. Usado como canal auxiliar e deve ser calculado com máscara e estabilidade numérica. |
| SR | Super-resolução. Neste projeto, significa reconstrução derivada guiada por dados auxiliares, não aumento garantido de acurácia altimétrica. |
| COG | Cloud Optimized GeoTIFF. GeoTIFF organizado para leitura eficiente em ambientes cloud e clientes geoespaciais. |
| Job | Unidade assíncrona de processamento, com status, etapas, warnings, erros e artefatos associados. |
| Artifact | Arquivo produzido ou armazenado por um job, como input original, stack opcional, `fabdem_sr_10m.tif`, `metadata.json` ou `qa_report.json`. |
