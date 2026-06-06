# Referências científicas e técnicas

Este arquivo consolida referências para embasar o desenvolvimento e futura publicação científica sobre o Web Service.

## Dados e sensores

1. Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C., & Neal, J. (2022). **A 30 m global map of elevation with forests and buildings removed**. *Environmental Research Letters*, 17(2), 024016. https://doi.org/10.1088/1748-9326/ac4d4f
2. University of Bristol. **FABDEM V1-2 dataset description**. https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn
3. Fathom. **FABDEM licensing/download**. https://www.fathom.global/insight/fabdem-download/
4. Copernicus/SentiWiki. **Sentinel-2 mission and band spatial resolution**. https://sentiwiki.copernicus.eu/web/s2-mission
5. Google Earth Engine Data Catalog. **COPERNICUS/S2_SR_HARMONIZED**. https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED
6. INPE/BIG. **Sentinel-2 Level-2A Cloud Optimized GeoTIFF over Brazil**. https://data.inpe.br/stac/browser/collections/S2_L2A-1

## DEM super-resolution e modelos relacionados

7. Zhong, Z., Liu, X., Jiang, J., Zhao, D., & Ji, X. (2023). **Guided Depth Map Super-Resolution: A Survey**. *ACM Computing Surveys*. https://doi.org/10.1145/3584860
8. Hu, G., Jiang, Y., Li, S., Xiong, L., Tang, G., & Mariethoz, G. (2024). **Super-resolution of digital elevation models by using multiple-point statistics and training image selection**. *Computers & Geosciences*, 191, 105688. https://doi.org/10.1016/j.cageo.2024.105688
9. Lin, X., Zhang, Q., Wang, H., Yao, C., Chen, C., Cheng, L., & Li, Z. (2022). **A DEM super-resolution reconstruction network combining internal and external learning**. *Remote Sensing*, 14(9), 2181. https://doi.org/10.3390/rs14092181
10. Moreira, L. A., Poelking, L. M., & Araki, H. (2022). **Enhancing SRTM digital elevation models with deep-learning-based super-resolution image generation**. *Boletim de Ciências Geodésicas*, 28(4). https://doi.org/10.1590/s1982-21702022000400023
11. Demiray, B. Z., Sit, M., & Demir, I. (2021). **DEM Super-Resolution with EfficientNetV2**. arXiv:2109.09661. https://arxiv.org/abs/2109.09661
12. Cao, H., Xiong, L., Wang, H., Zhao, F., & Strobl, J. (2024/2025). **Integrating hydrological knowledge into deep learning for DEM super-resolution**. *International Journal of Geographical Information Science*. https://doi.org/10.1080/13658816.2024.2410345
13. Jiang, Y., Xiong, L., Huang, X., Li, S., & Shen, W. (2023). **Super-resolution for terrain modeling using deep learning in high mountain Asia**. *International Journal of Applied Earth Observation and Geoinformation*, 118, 103296. https://doi.org/10.1016/j.jag.2023.103296
14. Yu, J., Li, Y., Bai, X., Yang, R., Cui, M., Wu, H., et al. (2025). **A DEM super resolution reconstruction method based on normalizing flow**. *Scientific Reports*, 15, 10681. https://doi.org/10.1038/s41598-025-94274-w
15. Zhu, Y., et al. (2025). **Improving pluvial flood simulations with a multi-source digital elevation model super-resolution method**. *Natural Hazards and Earth System Sciences*, 25, 2271-2292.
16. UW-Cryo. **DeepDEM GitHub repository**. https://github.com/uw-cryo/DeepDEM

## Geoespacial cloud-native e padrões de dados

17. Cloud Optimized GeoTIFF. **COG overview**. https://cogeo.org/
18. OGC. **Cloud Optimized GeoTIFF specification / engineering report**. https://docs.ogc.org/per/21-025.html
19. STAC. **SpatioTemporal Asset Catalog specification**. https://stacspec.org/en/about/
20. GDAL. **Geospatial Data Abstraction Library documentation**. https://gdal.org/
21. Rasterio. **Rasterio documentation**. https://rasterio.readthedocs.io/

## Engenharia de software e operação

22. FastAPI. **Official documentation**. https://fastapi.tiangolo.com/
23. GitHub Docs. **GitHub Actions documentation**. https://docs.github.com/actions
24. Docker Docs. **Docker Compose documentation**. https://docs.docker.com/compose/
25. OpenTelemetry. **Documentation**. https://opentelemetry.io/docs/
26. OWASP. **API Security Top 10**. https://owasp.org/www-project-api-security/

## Como usar estas referências na publicação

### Tese técnica defensável

A publicação deve argumentar que o sistema produz um **produto derivado hidrologicamente orientado**, não uma medição direta de terreno em 10 m.

### Hipóteses testáveis

1. O MDT-SR melhora métricas geomorfológicas em relação à interpolação.
2. O MDT-SR melhora métricas downstream de drenagem em domínios específicos.
3. Sentinel-2 melhora o resultado em alguns contextos, mas pode prejudicar em outros por transferência espúria de textura.
4. O mapa de confiança reduz risco de uso indevido.

### Estudos de ablação recomendados

- FABDEM bicubic vs DeepDEM.
- DeepDEM com RGB/NIR/NDVI vs sem imagem óptica.
- Composição Sentinel por estação seca vs janela anual.
- Com e sem hydro-conditioning.
- Treino regionalizado vs modelo genérico.

### Métricas recomendadas

- MAE/RMSE altimétrico.
- MAD e erro mediano.
- Erro de declividade.
- Erro de curvatura.
- HAND/flow accumulation quando aplicável.
- F1/precision/recall da rede drenante.
- Desconexões.
- Desvio lateral de drenagem.
- Tempo de edição manual por quadrícula.
