# Sumário executivo

## Objetivo

Desenvolver um SaaS Web Service que recebe um MDT FABDEM 30 m, baixa imagens Sentinel-2 correspondentes à mesma área, calcula NDVI, executa inferência de super-resolução baseada em DeepDEM adaptado e entrega um produto `fabdem_sr_10m.tif` em 10 m.

## Decisão técnica central

A solução deve ser construída como **monólito modular com execução assíncrona por jobs**. Esse formato preserva simplicidade, evita over-engineering e ainda permite isolamento claro entre domínio, aplicação, infraestrutura, ML, geoprocessamento e UI.

## Crítica essencial

A proposta só é cientificamente defensável se o produto for tratado como **MDT-SR 10 m derivado**, e não como MDT observado. O modelo pode melhorar estrutura espacial e utilidade cartográfica, mas pode também alucinar microrelevo, transferir textura óptica para elevação e falhar em áreas planas, úmidas ou com baixa textura topográfica.

## MVP recomendado

O MVP deve entregar:

1. Upload ou referência de FABDEM 30 m.
2. Extração automática de AOI e validação geoespacial.
3. Download/composição Sentinel-2 RGB/NIR.
4. Cálculo de NDVI e stack de 7 canais compatível com o modelo atual.
5. Inferência por tiles com checkpoint versionado.
6. Exportação COG/GeoTIFF 10 m.
7. Relatório QA com avisos técnicos.
8. UI com três passos: entrada, processamento, resultado.
9. CI com lint, type-check, testes unitários, integração com fixtures e smoke test do modelo.

## Fora do MVP

- Treinamento nacional completo.
- Mapa de confiança probabilístico calibrado.
- Hydro-conditioning avançado.
- Multi-cloud/kubernetes.
- Billing completo.
- Promessa de equivalência a LiDAR/MDTs locais.

## Critérios de sucesso do MVP

- Processar uma AOI pequena com reprodutibilidade local.
- Garantir alinhamento espacial entre FABDEM, Sentinel-2 e saída.
- Bloquear entradas inválidas antes de consumir processamento caro.
- Produzir saída sem NaN/Inf, com transform/CRS corretos, pixel 10 m e metadados rastreáveis.
- Executar CI em Pull Request.
- Documentar limitações de forma visível para usuário e pesquisador.
