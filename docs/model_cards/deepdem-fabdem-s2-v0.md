# Model Card: deepdem-fabdem-s2-v0

## Status

Experimental. Não aprovado para produção plena sem benchmark regional, validação de licenças, smoke test reproduzível e QA geoespacial mínimo.

## Versão

- `model_id`: `deepdem-fabdem-s2-v0`
- `model_version`: `0.1.0-experimental`
- `pipeline_compatibility`: Sprint 00 define governança; execução real entra em sprints posteriores.

## Uso pretendido

Gerar um **MDT-SR 10 m derivado** de FABDEM 30 m e Sentinel-2 RGB/NIR/NDVI para apoio exploratório a análises geoespaciais e, após validação, extração de drenagens.

## Uso não pretendido

- Substituir LiDAR, aerolevantamento ou MDT oficial de alta precisão.
- Produzir curvas de nível oficiais.
- Apoiar obras de engenharia sem validação local.
- Fazer alegações comerciais ou científicas sem benchmark contra baselines.
- Operar em domínios geomorfológicos sem evidência mínima.
- Apoiar decisões críticas sem QA e validação independente.

## Arquitetura esperada

- `segmentation_models_pytorch.Unet`.
- `encoder_name="resnet34"`.
- `encoder_weights=None`.
- `in_channels=7`.
- `classes=1`.
- `decoder_channels=(256, 128, 64, 32, 16)`.
- Arquitetura operacional: `deepdem-smp-unet-resnet34`.
- Saída combinada com tendência/DEM base conforme implementação versionada.

## Checkpoint

| Campo | Valor |
|---|---|
| Nome esperado | `deepdem_model.ckpt` |
| Caminho local esperado | `models/deepdem_model.ckpt` |
| Formato esperado | PyTorch Lightning checkpoint |
| Tamanho aproximado observado na auditoria do POC | 281 MB |
| SHA256 esperado | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| Política de versionamento | Peso grande não deve ser commitado no repositório principal |

O hash real deve ser calculado localmente com:

```bash
python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
```

O hash aceito para `deepdem_model.ckpt` está registrado em `docs/model_cards/deepdem-fabdem-s2-v0.json` no campo `checkpoint.sha256_expected`.

## Assinatura de entrada

A fonte única da verdade para ordem, dtype, escala e máscara é [`deepdem-fabdem-s2-v0.input_schema.json`](deepdem-fabdem-s2-v0.input_schema.json).

| Índice | Canal | Fonte | Resolução alvo | Observação |
|---:|---|---|---:|---|
| 1 | `dem_base` | FABDEM reamostrado ou tendência | 10 m | Declarar se é valor reamostrado ou tendência suavizada. |
| 2 | `red` | Sentinel-2 B04 | 10 m | Ordem deve permanecer explícita. |
| 3 | `green` | Sentinel-2 B03 | 10 m | Ordem deve permanecer explícita. |
| 4 | `blue` | Sentinel-2 B02 | 10 m | Evitar troca RGB/BGR. |
| 5 | `nir` | Sentinel-2 B08 | 10 m | Usado também no NDVI. |
| 6 | `ndvi` | Calculado de NIR e Red | 10 m | Calcular com epsilon e máscara. |
| 7 | `nodata_mask` | Máscaras combinadas | 10 m | Semântica: `0=inválido`, `1=válido`; reamostragem por nearest. |

O schema é validado por `ModelInputSchema` na camada de aplicação. Qualquer troca de ordem ou alteração da quantidade de canais deve quebrar teste de contrato até que a mudança seja aceita explicitamente.

## Fallback para CI

O CI padrão deve usar `FakeSuperResolutionModel` determinístico, sem checkpoint real e sem GPU. O smoke real do checkpoint deve rodar apenas por workflow manual, com arquivo disponível no ambiente controlado.

## Runner PyTorch real

O adapter `PyTorchModelRunner` é o boundary real de inferência para este model card. Ele deve registrar por execução:

- `model_id` e `model_version`;
- `architecture` e `architecture_version`;
- `encoder`;
- `decoder_channels`;
- `checkpoint_sha256` e `checkpoint_hash`;
- `checkpoint_size_bytes`;
- `device`;
- `input_channels`;
- `output_channels`;
- `input_schema_version`;
- `channel_order`.

O runner carrega o checkpoint via path configurável, usa modo de avaliação e executa inferência sem gradientes. Para `architecture="deepdem-smp-unet-resnet34"`, o adapter reconstrói a arquitetura SMP U-Net ResNet34 e carrega o `state_dict` Lightning removendo o prefixo `model.` com validação estrita de chaves faltantes e inesperadas. Checkpoints executáveis legados continuam no fallback quando essa arquitetura não é selecionada.

## Riscos conhecidos

- Generalização não comprovada para o Brasil.
- Transferência espúria de textura óptica para relevo.
- Falha em áreas planas, úmidas ou com baixa textura topográfica.
- Sensibilidade à normalização e ordem de canais.
- Resultado visualmente plausível, mas cientificamente incorreto.
- Licença ou proveniência do checkpoint incompatível com uso pretendido.

## Avaliação mínima exigida

- Comparação contra bilinear e bicubic.
- Métricas altimétricas onde houver referência.
- Métricas de declividade, curvatura e rugosidade.
- Métricas hidrológicas ou downstream quando houver referência adequada.
- Ablation com e sem Sentinel-2.
- Segmentação por domínio geomorfológico.

## Metadata obrigatório por execução

- `model_id`
- `model_version`
- `checkpoint_sha256`
- `architecture_version`
- `input_schema_version`
- `channel_order`
- `normalization_version`
- `input_stack_stats`
- `output_crs`, `output_transform`, `output_resolution`
- `sentinel_provider`, `scene_dates`, `cloud_policy`
- `warnings` e `quality_gate_status`

## Benchmark e evidência atual

O estado atual do modelo é experimental. O benchmark científico versionado em [SCIENTIFIC_BENCHMARK.md](../science/SCIENTIFIC_BENCHMARK.md) define os baselines bilinear e bicubic, métricas altimétricas, métricas geomorfológicas e avaliação hidrológica opcional quando houver referência adequada.

Claims permitidos no beta:

- o pipeline gera um raster derivado compatível com o grid alvo;
- o fluxo fake é reprodutível em CI e Docker;
- métricas só podem ser declaradas quando o relatório de benchmark correspondente estiver publicado.

Claims não permitidos:

- equivalência a LiDAR;
- MDT verdadeiro de 10 m;
- melhoria hidrológica sem referência;
- generalização para domínios não testados.

## Domínios avaliados e lacunas

A lista de domínios testados, domínios sem evidência suficiente e regras de claim fica em [DOMAIN_LIMITATIONS.md](../science/DOMAIN_LIMITATIONS.md). No beta fechado, fixtures pequenas validam reprodutibilidade de software, não desempenho científico regional.

## Dados e licenças

A rastreabilidade de FABDEM, Sentinel-2, fixtures e referências opcionais fica no [Data Card](../data/DATA_CARD.md). Cada execução real deve registrar fonte, versão, provider, scene ids, cloud cover, checksum quando aplicável e status de revisão de licença.

