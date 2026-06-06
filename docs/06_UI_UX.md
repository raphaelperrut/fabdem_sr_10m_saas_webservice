# UI/UX do SaaS

## Princípio de produto

A interface deve ajudar o usuário a executar um processamento complexo com o menor número possível de decisões, sem esconder limitações técnicas importantes.

## Estrutura recomendada

### Tela 1: Novo processamento

Elementos:

- Upload drag-and-drop de GeoTIFF/COG.
- Campo opcional de nome do job.
- Janela temporal Sentinel-2 com padrão recomendado.
- Indicador de limite de área.
- Botão primário: `Processar MDT-SR`.
- Link discreto: `Configurações avançadas`.

Não incluir no MVP:

- Botões de treinamento.
- Escolha de dezenas de modelos.
- Parâmetros internos de tile/overlap.
- Configurações de GPU.
- Hydro-conditioning manual.

### Tela 2: Validação da entrada

Mostrar:

- CRS.
- Resolução detectada.
- Área.
- Nodata.
- Bounds.
- Avisos claros.

Exemplos de mensagens:

- “O arquivo foi aceito, mas a resolução detectada não é exatamente 30 m. O resultado será marcado com aviso.”
- “O raster não possui CRS. Corrija o arquivo antes de processar.”
- “A área excede o limite do plano atual.”

### Tela 3: Acompanhamento do job

Mostrar timeline:

1. Validando entrada.
2. Buscando Sentinel-2.
3. Preparando stack.
4. Executando super-resolução.
5. Verificando qualidade.
6. Gerando arquivos.

Cada etapa deve ter status: pendente, em execução, concluída, aviso, falha.

### Tela 4: Resultado

Downloads:

- `fabdem_sr_10m.tif`
- `qa_report.json`
- `metadata.json`
- `input_stack_10m.tif` opcional

Preview:

- Miniatura/hillshade do resultado.
- Comparação antes/depois com slider.
- Lista de avisos.
- Selo: `Experimental`, `Validado em QA mínimo`, ou `Falhou no QA`.

## Informação crítica ao usuário

O texto de resultado deve ser claro:

> Este produto é um MDT super-resolvido derivado de FABDEM e Sentinel-2. Ele não substitui levantamentos topográficos locais, LiDAR ou MDTs oficiais de maior precisão. Use o relatório QA e valide em campo/domínio antes de decisões críticas.

## Design system mínimo

- Uma ação primária por tela.
- Cards com hierarquia clara.
- Cores semânticas: sucesso, aviso, erro, informação.
- Tabelas apenas para metadados.
- Linguagem técnica, porém explicada.
- Layout responsivo para desktop e tablet.

## Fluxo de configuração avançada

Abrir em accordion, não visível por padrão:

- Janela temporal Sentinel-2.
- Threshold de nuvem.
- Provider preferencial.
- Modelo experimental.
- Manter stack intermediário.

## Acessibilidade

- Contraste WCAG AA.
- Estados não devem depender só de cor.
- Componentes navegáveis por teclado.
- Textos alternativos em previews.
- Erros associados aos campos.

## Métricas de UX

- Tempo até criar primeiro job.
- Taxa de rejeição por input inválido.
- Taxa de jobs falhos por falta de Sentinel.
- Número médio de dúvidas por job.
- Downloads por job concluído.
- Usuários que acessam QA report.
