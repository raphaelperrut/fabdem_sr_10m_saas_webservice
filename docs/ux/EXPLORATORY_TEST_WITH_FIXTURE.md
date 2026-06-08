# Teste exploratório UX com fixture

## Objetivo

Validar, de forma exploratória, se uma pessoa consegue executar o fluxo MVP com fixture pequena,
entender warnings e baixar artifacts sem exposição de detalhes internos.

## Pré-condições

- API local em execução.
- Worker fake ou modo inline disponível.
- Storage local limpo.
- Fixture raster válida disponível no ambiente de teste.
- Provider Sentinel fake configurado.

## Roteiro

1. Abrir a tela inicial em estado vazio.
2. Confirmar que a tela orienta envio de GeoTIFF/COG e não mostra opções avançadas.
3. Enviar fixture válida.
4. Confirmar que a UI entra em estado `validating`.
5. Confirmar que job aceito mostra status `queued` ou `processing`.
6. Aguardar conclusão fake.
7. Confirmar estado `completed`.
8. Confirmar que `fabdem_sr_10m.tif`, `qa_report.json` e `metadata.json` aparecem.
9. Baixar artifacts por botões de download.
10. Confirmar que nenhum path interno ou URI local aparece na interface.
11. Abrir warnings e confirmar que a mensagem não promete MDT verdadeiro de 10 m.
12. Repetir com fixture inválida e confirmar erro com próxima ação.

## Critérios de aprovação

- Job válido chega a resultado em até três etapas visíveis.
- Usuário consegue identificar warnings antes de baixar o raster.
- Erro de fixture inválida sugere ação concreta.
- Interface apresenta o raster como produto derivado experimental.
- Nenhum detalhe interno de storage, fila ou path local é exibido.

## Registro mínimo

Registrar no PR ou checklist:

- Data do teste.
- Fixture usada.
- Resultado esperado e observado.
- Warnings exibidos.
- Prints ou logs relevantes, quando houver.
- Ajustes de UX necessários.
