# Checklist de release

## Antes de qualquer release candidata

- [ ] README atualizado com escopo, limitações e links principais.
- [ ] Índice de documentação atualizado.
- [ ] ADRs relevantes revisados.
- [ ] Model card e metadata do modelo revisados.
- [ ] Matriz de riscos revisada.
- [ ] Links internos em Markdown validados.
- [ ] Estilo básico de Markdown validado.

## Revisão obrigatória de riscos P0

Para cada risco P0 em [RISK_MATRIX.md](../risks/RISK_MATRIX.md):

- [ ] Owner técnico definido.
- [ ] Mitigação implementada, planejada ou decisão de aceite registrada.
- [ ] Impacto sobre beta ou produção explicitado.
- [ ] Evidência associada referenciada quando houver benchmark, teste ou QA.

A release não deve avançar se houver risco P0 sem owner e sem decisão explícita.

## Gate de modelo real

- [ ] Checkpoint posicionado fora do repositório principal.
- [ ] SHA256 calculado e registrado no metadata do model card.
- [ ] Smoke manual executado em ambiente controlado.
- [ ] Ordem dos 7 canais validada contra o schema.
- [ ] Output smoke sem NaN/Inf fora da máscara.

## Gate documental

- [ ] Todos os documentos principais estão linkados pelo README ou pelo índice.
- [ ] Issues abertas apontam para documentos atualizados.
- [ ] Limitações e uso não pretendido estão visíveis antes de instruções de operação real.

## Gate do pipeline real local

- [ ] Limitações operacionais aparecem antes dos comandos reais.
- [ ] Checkpoint aceito e SHA256 registrados no go/no-go.
- [ ] Provider STAC, collection, janela temporal e max cloud cover registrados.
- [ ] FABDEM GeoTIFF de entrada identificado sem expor dado sensível.
- [ ] `fabdem_sr_10m.tif`, `metadata.json` e `qa_report.json` anexados ou referenciados.
- [ ] Checklist assinável do Real Local Pipeline preenchido.
- [ ] Claims científicos permanecem experimentais quando não houver benchmark publicado.
