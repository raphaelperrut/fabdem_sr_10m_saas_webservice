# Premissas críticas, escopo e antissuposições

## Premissas aceitas com cautela

1. **FABDEM 30 m é a base altimétrica de entrada.**
   - Não assumir que todo arquivo enviado é FABDEM legítimo.
   - Validar resolução, CRS, nodata, área e estatísticas.
   - Armazenar metadados declarados pelo usuário e metadados detectados.

2. **Sentinel-2 10 m pode guiar a reconstrução.**
   - RGB/NIR/NDVI ajudam a identificar padrões de vegetação, água, bordas e textura.
   - Não medem elevação diretamente.
   - Devem ser tratados como sinais auxiliares, não como verdade topográfica.

3. **O modelo anexo é útil como ponto de partida.**
   - É um POC, não prova de produção.
   - O checkpoint precisa de smoke test, assinatura de entrada, validação numérica e benchmark.
   - Antes de produção científica, precisa de validação regional no Brasil.

4. **SaaS implica operação controlada.**
   - Jobs geoespaciais são caros em CPU, memória, rede e armazenamento.
   - Deve haver limites por área, resolução, usuário, número de jobs simultâneos e retenção de dados.

## Antissuposições obrigatórias

Estas afirmações **não** devem ser tratadas como verdade sem evidência:

- “O modelo treinado fora do Brasil generaliza para o Brasil.”
- “Sentinel-2 sempre estará livre de nuvens na janela desejada.”
- “Mais resolução nominal significa melhor hidrologia.”
- “O ganho em RMSE implica ganho na extração de drenagem.”
- “O checkpoint atual pode ser usado comercialmente sem validação de licenças e fontes.”
- “Um único threshold de drenagem vale para Amazônia, Pantanal, Cerrado, serras e áreas urbanizadas.”

## Escopo funcional do MVP

### Casos de uso

- Criar job de super-resolução.
- Validar raster FABDEM.
- Descobrir AOI pelo bounding box do raster.
- Buscar Sentinel-2 na mesma área e janela temporal.
- Compor imagem com máscara de nuvem.
- Gerar stack 10 m.
- Executar inferência.
- Exportar GeoTIFF/COG.
- Consultar status e logs amigáveis.
- Baixar resultados.

### Casos fora do MVP

- Treinamento do modelo via UI.
- Edição manual de drenagem.
- Análise hidrológica completa.
- Controle financeiro/billing.
- Suporte multi-tenant avançado.
- Kubernetes.

## Escopo não funcional

- Reprodutibilidade.
- Observabilidade mínima.
- Segurança de upload.
- Isolamento de jobs.
- Limites de uso.
- Testabilidade em CI sem depender de Earth Engine real.
- Caminho claro para Docker.

## Decisão de linguagem de produto

Usar sempre:

- “MDT-SR 10 m derivado”.
- “super-resolução orientada por dados auxiliares”.
- “produto condicionado e validado por domínio”.

Evitar:

- “MDT real de 10 m”.
- “aumenta a precisão para 10 m”.
- “equivalente a LiDAR”.
- “corrige automaticamente qualquer terreno”.

## Indicadores de go/no-go

### Go

- Saída geoespacial consistente.
- Ganho sobre bicubic/bilinear em pilotos.
- Ausência de artefatos grosseiros.
- Métricas hidrológicas ou downstream melhoram em pilotos.
- Usuário consegue processar sem conhecer detalhes internos de ML.

### No-go ou restrição

- Melhora apenas visual.
- Melhora apenas em RMSE sem melhorar produto downstream.
- Erros sistemáticos em áreas planas.
- Forte transferência de textura óptica para relevo.
- Custo computacional inviável por km².
- Licença incompatível com SaaS.
