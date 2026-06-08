# Fluxo UX MVP de três etapas

## Objetivo

Definir o fluxo mínimo de produto para que um usuário crie um job, acompanhe o processamento e baixe
resultados auditáveis sem acessar parâmetros internos de geoprocessamento, ML ou infraestrutura.

## Etapa 1: enviar MDT

Entrada esperada:

- GeoTIFF/COG `.tif` ou `.tiff`.
- MDT/FABDEM 30 m ou raster compatível com as políticas de validação do backend.

Conteúdo da tela:

- Título: `Enviar MDT`.
- Descrição: `Envie um raster de entrada. A validação ocorre antes do processamento.`
- Upload único.
- Botão primário: `Validar e criar job`.
- Texto de limitação: `Produto derivado e experimental; não substitui LiDAR ou MDT oficial.`

Saídas possíveis:

- Job aceito com `202 Accepted`.
- Erro bloqueante com próxima ação.
- Warning não bloqueante persistido para QA.

## Etapa 2: acompanhar processamento

Conteúdo da tela:

- Status geral do job.
- Timeline com etapas legíveis.
- Warnings acumulados.
- Código técnico apenas em detalhe expansível.

Estados obrigatórios:

| Estado | Quando aparece | Próxima ação |
|---|---|---|
| `empty` | Antes de upload válido. | Enviar GeoTIFF/COG. |
| `validating` | Upload recebido e validação em execução. | Aguardar. |
| `queued` | Job aceito e aguardando worker. | Acompanhar status. |
| `processing` | Worker em execução. | Aguardar conclusão. |
| `recoverable_failure` | Erro temporário ou retryable. | Tentar novamente ou mudar janela temporal. |
| `blocking_failure` | Input/output inválido. | Corrigir entrada antes de reenviar. |
| `completed` | Artefatos prontos. | Revisar QA e baixar resultados. |

## Etapa 3: baixar resultados

Conteúdo da tela:

- Card do raster `fabdem_sr_10m.tif`.
- Card de `qa_report.json`.
- Card de `metadata.json`.
- Card opcional de `input_stack_10m.tif` quando auditoria estiver habilitada.
- Lista de warnings visível acima dos botões de download.

Texto obrigatório:

> O raster entregue é uma estimativa derivada por super-resolução. Avalie o QA report e valide o uso
> conforme domínio geomorfológico, precisão necessária e criticidade da decisão.

## Regras do MVP

- O job deve ser criado em até três etapas visíveis.
- Não há tela de configuração avançada no MVP.
- Tile size, overlap, device, checkpoint, provider e threshold interno não são controles do usuário.
- Todo erro deve conter próxima ação.
- Nenhum download deve mostrar path interno, URI local ou estrutura do storage.
