# Data Card: FABDEM, Sentinel-2 e fixtures

## Status

Data card operacional para beta fechado. Ele documenta fontes, fixtures, licenças a revisar e limitações de uso. Nenhuma fonte registrada aqui autoriza, sozinha, uso comercial sem revisão jurídica e operacional.

## Fontes de dados

| Fonte | Papel no pipeline | Uso no beta | Rastreabilidade exigida |
|---|---|---|---|
| FABDEM | MDT base 30 m de entrada | Upload do usuário ou fixture pequena | versão, URL de origem, licença, CRS, resolução, checksum |
| Sentinel-2 L2A | RGB, NIR e NDVI auxiliar | fake provider no CI; STAC opcional em smoke | provider, collection, scene id, datas, cloud cover, bandas |
| Fixtures locais | CI determinístico | testes e dry-run | path no repositório, geração documentada, checksum quando aplicável |
| Referência altimétrica | Benchmark científico | opcional | fonte, resolução, acurácia declarada, licença |
| Referência hidrológica | Avaliação downstream | opcional | origem vetorial/raster, incerteza, escala cartográfica |

## Licenças e termos

### FABDEM

O operador deve registrar a versão do FABDEM usada, a fonte de download e os termos aplicáveis. Algumas distribuições podem ter restrições específicas de redistribuição ou uso comercial. A saída do SaaS deve preservar metadados mínimos de proveniência.

### Sentinel-2

Sentinel-2 é dado aberto do programa Copernicus, mas provedores STAC, clouds ou APIs podem impor autenticação, quotas e termos próprios. O metadata de execução deve separar licença do dado e termo do provider.

### Fixtures

Fixtures pequenas versionadas existem para CI e documentação. Elas não representam benchmark científico regional e não devem sustentar claims de desempenho.

## Campos obrigatórios por dataset

- `dataset_id`.
- `dataset_version`.
- `source_url` ou path controlado.
- `license_name`.
- `license_review_status`.
- `spatial_resolution`.
- `crs`.
- `checksum_sha256` quando o arquivo for versionado ou congelado.
- `known_limitations`.

## Limitações de dados

- O produto depende da qualidade do FABDEM de entrada.
- Sentinel-2 pode introduzir textura óptica não relacionada ao relevo.
- Nuvem, sombra, sazonalidade e uso do solo afetam NDVI e RGB/NIR.
- Referências hidrológicas podem ter escala incompatível com 10 m.
- Referências altimétricas podem ter datum vertical diferente.

## Uso responsável

O relatório deve declarar explicitamente quando uma métrica não foi calculada por ausência de referência adequada. Claims de melhoria só são aceitáveis quando apontam para benchmark, baseline e domínio geomorfológico testado.
## Checkpoint e dados de treinamento

O checkpoint `deepdem_model.ckpt` não é dataset de entrada do usuário, mas é artifact de modelo e deve ter proveniência, licença, versão, hash SHA256 e política de redistribuição registradas antes de qualquer beta real. Dados de treinamento associados ao checkpoint devem ser rastreados separadamente quando estiverem disponíveis.

