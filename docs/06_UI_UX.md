# UI/UX do SaaS

## Princípio de produto

A interface do MVP deve transformar um fluxo geoespacial complexo em três etapas guiadas:
enviar MDT, acompanhar processamento e baixar resultados. Ela deve reduzir decisões operacionais,
explicar limitações técnicas e nunca sugerir que o produto derivado substitui levantamento de campo,
LiDAR ou MDT oficial de maior precisão.

## Fluxo MVP de três etapas

O fluxo completo do MVP está detalhado em
[Fluxo UX MVP de três etapas](ux/MVP_THREE_STEP_FLOW.md).

### Etapa 1: enviar MDT

Objetivo: o usuário envia um GeoTIFF/COG FABDEM ou compatível e entende, antes de processar,
quais limites serão aplicados.

Elementos visíveis:

- Área de upload drag-and-drop para `.tif` e `.tiff`.
- Texto curto sobre limites de área, CRS e nodata.
- Botão primário: `Validar e criar job`.
- Link secundário para documentação de formato aceito.

Microcopy principal:

> Envie um MDT em GeoTIFF/COG. O serviço validará CRS, resolução, área, nodata e consistência
> básica antes de iniciar processamento.

Microcopy de limitação:

> O resultado é um produto altimétrico derivado e experimental. Ele não deve ser interpretado como
> MDT oficial de 10 m nem como substituto de LiDAR, aerolevantamento ou validação local.

Não incluir no MVP:

- Escolha manual de tile size ou overlap.
- Escolha de GPU ou device.
- Escolha de arquitetura interna de modelo.
- Treinamento ou fine-tuning.
- Configuração manual de provider Sentinel.
- Parâmetros hidrológicos avançados.

### Etapa 2: acompanhar processamento

Objetivo: o usuário acompanha o job sem conhecer detalhes internos de fila, worker, storage ou ML.

Estados da timeline:

| Estado | Texto curto | Próxima ação |
|---|---|---|
| `empty` | Nenhum arquivo enviado. | Envie um GeoTIFF/COG para iniciar. |
| `validating` | Validando arquivo de entrada. | Aguarde a validação automática. |
| `queued` | Job aceito e aguardando execução. | Acompanhe o status nesta página. |
| `processing` | Processando stack e inferência. | Aguarde; não feche se quiser acompanhar em tempo real. |
| `recoverable_failure` | O processamento falhou por condição possivelmente temporária. | Tente novamente ou ajuste o arquivo conforme a mensagem. |
| `blocking_failure` | O arquivo ou saída falhou em validação crítica. | Corrija a entrada antes de reenviar. |
| `completed` | Processamento concluído com artefatos disponíveis. | Revise warnings e baixe os resultados. |

Etapas técnicas exibidas como linguagem de usuário:

1. Validando MDT.
2. Preparando dados auxiliares.
3. Montando stack de entrada.
4. Executando super-resolução.
5. Verificando qualidade.
6. Gerando artefatos.

Microcopy de warning:

> O processamento pode concluir com avisos. Warnings não bloqueiam o job, mas devem ser revisados
> no relatório QA antes de uso científico ou operacional.

### Etapa 3: baixar resultados

Objetivo: o usuário baixa artefatos e entende o que cada arquivo representa.

Artefatos exibidos:

- `<nome_do_arquivo_de_entrada>_sr_10m.tif`: raster derivado em GeoTIFF/COG.
- `qa_report.json`: relatório interpretável de qualidade, warnings e checks.
- `metadata.json`: rastreabilidade técnica, modelo, inputs, cenas e checksums.
- `input_stack_10m.tif`: stack intermediário opcional quando habilitado para auditoria.

Microcopy de resultado:

> Baixe o raster derivado e revise o QA report. O arquivo `<nome_do_arquivo_de_entrada>_sr_10m.tif` representa uma
> estimativa super-resolvida a partir de FABDEM e Sentinel-2, sujeita a limitações do modelo,
> da cobertura de nuvens, do domínio geomorfológico e da qualidade do input.

## Estados de erro e próximas ações

Cada erro deve ser exibido com quatro campos: título, causa provável, próxima ação e código técnico.
O código técnico deve vir do envelope de erro da API para facilitar suporte e auditoria.

| Tipo | Exemplo de código | Mensagem para usuário | Próxima ação |
|---|---|---|---|
| Input inválido | `INVALID_RASTER` | O arquivo não pôde ser lido como raster válido. | Reexporte como GeoTIFF/COG e reenvie. |
| CRS ausente | `INVALID_CRS` | O arquivo não informa sistema de coordenadas. | Defina CRS antes de reenviar. |
| Área excessiva | `INPUT_AREA_TOO_LARGE` | A área excede o limite configurado. | Recorte a área ou use plano apropriado. |
| Provider sem cena | `NO_VALID_SENTINEL_SCENE` | Não há cena Sentinel adequada no período. | Tente nova janela temporal. |
| Stack inválido | `INVALID_INPUT_STACK` | O stack de entrada falhou em validação. | Revise warnings e contate suporte se persistir. |
| Modelo ausente | `MODEL_NOT_FOUND` | O checkpoint do modelo não está disponível. | Tente novamente após correção operacional. |
| Output inválido | `INVALID_OUTPUT_RASTER` | A saída falhou em validação de integridade. | Não use o resultado; aguarde reprocessamento. |

## Checklist de revisão UX

O checklist formal de revisão está em
[Checklist de revisão UX do MVP](ux/UX_REVIEW_CHECKLIST.md).

Critérios mínimos:

- O fluxo cria um job em até três etapas visíveis.
- A interface não exibe controles avançados no MVP.
- A cópia não promete MDT oficial, verdadeiro ou equivalente a LiDAR.
- Todo erro mostra uma próxima ação recomendada.
- Warnings são visíveis antes do download final.
- Relatórios QA e metadata são apresentados como parte do resultado, não como detalhe escondido.

## Teste exploratório com fixture

O roteiro de teste exploratório está em
[Teste exploratório UX com fixture](ux/EXPLORATORY_TEST_WITH_FIXTURE.md).

O cenário base usa fixture pequena para confirmar que o usuário consegue:

1. enviar um arquivo aceito;
2. acompanhar validação e processamento fake/assíncrono;
3. baixar artifacts sem visualizar path interno de storage;
4. entender warnings e limitações antes de usar o raster.

## Design system mínimo

- Uma ação primária por etapa.
- Estados não dependem somente de cor.
- Cards com título, status e próxima ação.
- Linguagem técnica explicada por tooltip ou texto curto.
- Contraste WCAG AA.
- Componentes navegáveis por teclado.
- Erros associados ao campo ou artifact correspondente.

## Métricas de UX

- Tempo até criar primeiro job.
- Taxa de rejeição por input inválido.
- Taxa de jobs concluídos com warning.
- Taxa de jobs falhos por provider Sentinel.
- Downloads por job concluído.
- Abertura do QA report por job.
