# Spec-domain development

Este arquivo define especificações comportamentais antes da implementação. Ele deve guiar testes unitários, integração, contratos de API e aceitação de sprint.

## Linguagem ubíqua

| Termo | Significado |
|---|---|
| FABDEM input | GeoTIFF/COG 30 m enviado ou referenciado pelo usuário. |
| AOI | Área de interesse derivada do bounds do raster de entrada. |
| Sentinel composite | Composição temporal de Sentinel-2 RGB/NIR validada para a AOI. |
| Input stack | Raster multibanda 10 m com DEM reamostrado/tendência, RGB, NIR, NDVI e máscara. |
| Inference run | Execução versionada do modelo em uma área. |
| FABDEM-SR | Produto super-resolvido 10 m derivado do FABDEM. |
| QA report | Relatório técnico com checagens, estatísticas, avisos e falhas. |
| Confidence map | Raster de confiança/incerteza, previsto para fase posterior. |

## Especificações Gherkin

### Criar job válido

```gherkin
Feature: Criar job de super-resolução

Scenario: Usuário envia FABDEM válido
  Given um arquivo GeoTIFF com CRS, transform válido e resolução aproximada de 30 m
  And a área está abaixo do limite configurado
  When o usuário cria um job de super-resolução
  Then o sistema registra o job com status "queued"
  And armazena o artefato de entrada
  And retorna um identificador de job
```

### Bloquear raster sem CRS

```gherkin
Scenario: Raster sem CRS
  Given um arquivo GeoTIFF sem CRS definido
  When o usuário tenta criar um job
  Then o sistema rejeita a entrada com erro "INVALID_CRS"
  And nenhum processamento Sentinel-2 é iniciado
```

### Baixar Sentinel-2

```gherkin
Scenario: Composição Sentinel-2 suficiente
  Given um job validado
  And existem cenas Sentinel-2 com cobertura suficiente e baixa nebulosidade na janela configurada
  When o worker executa a etapa de aquisição
  Then o sistema produz bandas B02, B03, B04 e B08 em 10 m
  And calcula NDVI
  And registra fonte, datas e parâmetros no metadata.json
```

### Falta de cena Sentinel-2 válida

```gherkin
Scenario: Nenhuma cena aceitável
  Given um job validado
  And nenhuma cena Sentinel-2 satisfaz critérios de nuvem/cobertura
  When o worker executa a aquisição
  Then o job falha com erro recuperável "NO_VALID_SENTINEL_SCENE"
  And o usuário recebe sugestão de ampliar janela temporal
```

### Construir stack do modelo

```gherkin
Scenario: Stack compatível com modelo DeepDEM adaptado
  Given FABDEM reamostrado para grid 10 m
  And Sentinel RGB/NIR alinhado ao mesmo grid
  And NDVI calculado
  And máscara de nodata válida
  When o sistema constrói o input stack
  Then o stack possui exatamente 7 canais
  And a ordem dos canais corresponde ao contrato do modelo
  And o stack não contém NaN/Inf fora da máscara
```

### Executar inferência

```gherkin
Scenario: Inferência por tiles com merge
  Given um input stack válido
  And um checkpoint carregável
  When o worker executa a inferência
  Then o sistema processa tiles com overlap configurado
  And combina as predições sem costuras visíveis acima do limiar de QA
  And exporta um raster 10 m com CRS e transform corretos
```

### QA mínimo

```gherkin
Scenario: Saída com valores inválidos
  Given um resultado de inferência
  When o QA detecta NaN, Inf ou valores extremos incompatíveis com a entrada
  Then o job é marcado como "failed_quality_gate"
  And o artefato não é entregue como produto aprovado
```

## Critérios de aceite globais

- Toda especificação crítica deve ter pelo menos um teste automatizado.
- Todo erro de domínio deve possuir código estável.
- Todo job deve ser reprodutível por `metadata.json`.
- Toda mudança de ordem de canais deve quebrar teste de contrato.
- Todo output deve ter validação geoespacial antes de download.

## Matriz spec -> teste

| Spec | Tipo de teste | Arquivo sugerido |
|---|---|---|
| Criar job válido | aplicação | `tests/unit/application/test_create_job.py` |
| Raster sem CRS | domínio | `tests/unit/domain/test_raster_spec.py` |
| Baixar Sentinel-2 | integração com fake provider | `tests/integration/test_sentinel_provider_contract.py` |
| Stack compatível | unit + golden fixture | `tests/unit/ml/test_input_stack_builder.py` |
| Inferência por tiles | smoke/integration | `tests/integration/test_model_runner_smoke.py` |
| QA mínimo | domínio + integração | `tests/unit/ml/test_quality_gate.py` |
