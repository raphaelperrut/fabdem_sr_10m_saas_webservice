# Model Card: deepdem-fabdem-s2-v0

## Status

Experimental. Não aprovado para produção plena sem benchmark regional.

## Uso pretendido

Gerar um MDT-SR 10 m derivado de FABDEM 30 m e Sentinel-2 RGB/NIR/NDVI para apoio exploratório a análises geoespaciais e, após validação, extração de drenagens.

## Uso não pretendido

- Substituição de LiDAR, aerolevantamento ou MDT oficial de alta precisão.
- Curvas de nível oficiais.
- Obras de engenharia sem validação local.
- Áreas fora dos domínios testados.
- Decisões críticas sem QA e validação independente.

## Arquitetura esperada

- U-Net com encoder ResNet34.
- 7 canais de entrada.
- 1 canal de saída residual.
- Saída combinada com tendência/DEM base conforme implementação versionada.

## Assinatura de entrada

1. DEM/FABDEM base reamostrado ou tendência.
2. Sentinel-2 Red/B04.
3. Sentinel-2 Green/B03.
4. Sentinel-2 Blue/B02.
5. Sentinel-2 NIR/B08.
6. NDVI.
7. Nodata mask.

## Riscos conhecidos

- Generalização não comprovada para o Brasil.
- Transferência espúria de textura óptica.
- Falha em áreas planas e úmidas.
- Dependência da composição Sentinel-2.
- Sensibilidade a normalização e ordem de canais.

## Avaliação mínima exigida

- Comparação com bilinear/bicubic.
- Métricas altimétricas onde houver referência.
- Métricas de slope/curvatura.
- Métricas hidrológicas/downstream quando aplicável.
- Ablation com/sem Sentinel.
- Estratificação por domínio geomorfológico.

## Metadata obrigatório por execução

- `model_id`.
- `model_version`.
- Hash do checkpoint.
- Versão da arquitetura.
- Ordem dos canais.
- Estatísticas do input stack.
- CRS/resolução/transform do output.
- Data e provider das imagens Sentinel-2.

## Evidência, benchmark e limitações S12

O benchmark científico de referência fica em [SCIENTIFIC_BENCHMARK.md](science/SCIENTIFIC_BENCHMARK.md). O model card operacional completo fica em [deepdem-fabdem-s2-v0.md](model_cards/deepdem-fabdem-s2-v0.md), e o data card fica em [DATA_CARD.md](data/DATA_CARD.md).

Nenhum claim de ganho deve ser publicado sem baseline comparável, métrica, domínio geomorfológico e referência adequada. Domínios sem evidência suficiente estão listados em [DOMAIN_LIMITATIONS.md](science/DOMAIN_LIMITATIONS.md).

