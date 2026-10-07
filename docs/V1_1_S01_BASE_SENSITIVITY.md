# V1.1 S01-I05 — Proveniência e sensibilidade da base B

## Motivação e escopo

A S01-I04 decompôs o SR final `C`, em relação ao baseline externo B-spline `Q`,
usando a base bilinear reconstruída `B`: `T=C-Q`, `I=B-Q`, `R=C-B` e `T=I+R`.
O fechamento algébrico não prova a identidade histórica de `B`. Esta etapa
investiga essa identidade antes de medir a sensibilidade das conclusões.

O diagnóstico preserva checkpoint, inferência, pipeline, API, worker e frontend.
Não executa DeepDEM, não altera máscaras de produção e não corrige o artefato.
`R` continua sendo residual efetivo relativo à base escolhida, sem atribuição
causal comprovada ao residual bruto do DeepDEM.

## Busca forense e gate de proveniência

A busca cobre `var/artifacts/`, `var/cache/` e `outputs/`, incluindo payloads sem
extensão identificados pelo `content_type` do metadata de armazenamento.
São inventariados JSONs de jobs/artefatos, hashes, IDs, nomes, paths, timestamps,
CRS, bounds, transform, dimensões, bandas, descrições, unidades, escalas,
offsets, nodata, flags de máscara e tags GeoTIFF. Os checksums de payloads TIFF
são confrontados com o metadata. Referências presentes em diagnósticos
derivados são separadas das evidências de execução histórica.

Similaridade de configuração, cobertura espacial ou posição de uma banda
não prova identidade. A seleção de uma base exata exige cadeia verificável
source–job–SR–base e significado físico do artefato. O adaptador explícito
`sr-historical-base-evidence.v1` verifica SHA-256 dos três rasters, links
corroborantes do mesmo job, revisão produtora, papel de base da composição
final, escala do source, pré-processamento, políticas de máscara/nodata,
canal `dem_base` identificado em metros sem escala/offset adicionais e grid
exatamente igual ao SR. O formato organiza evidência preservada; preencher
um campo não autentica uma execução histórica ausente.

As categorias aceitas são `exact_historical_artifact`,
`exact_historical_reconstruction`, `exact_equivalent_reconstruction`,
`approximate` e `blocked`. O módulo seleciona `exact_historical_artifact`
somente quando o gate passa; alegações inválidas são registradas como
`blocked`. Não promove reconstruções a uma categoria exata sem prova. Na
ausência de artefato aprovado, usa a reconstrução aproximada da S01-I04.
Se uma base histórica aprovada existir, a decomposição e as classes são
recalculadas com ela, em novos outputs.

A inspeção complementar de `D:\teste_fathom_SR` encontrou 11 rasters e dois
JSONs, sem erros de leitura. Os três inputs foram identificados por seus
hashes; os demais são SRs, produtos fill/noflow e tiles, não bases B.
`tiles/metadata(4).json` e `qa_report(4).json` identificam o job
`job_f5d4bdb2bf39489fa05cc828231cdf59`, de 2026-08-26, e o artefato
`art_7e1f61b545204b94b1f3de0ff275138e`, `s27w049_sr_10m.tif`.

O checksum declarado é
`364808449b3758777b20141065eadb418ed34f991c1cf74cdc4b50500b612f60`.
Ele coincide com o payload arquivado em `var/artifacts/`, verificado por
SHA-256. O TIFF atual da pasta `D:\teste_fathom_SR\tiles` tem outro hash,
`bcef0d2d6e37571b08defec2079e5d0671a3cb2e4c806287f16df49feb87eaa9`;
portanto não é uma cópia byte a byte do artefato documentado. A causa dessa
diferença não foi estabelecida.

O metadata registra `input_stack_artifact_id=null`, `export_input_stack=false`,
36 chunks, overlap de 45 segundos de arco, feather por distância,
tratamento de near-zero como ausente, 757872 pixels unfilled, 11080 pixels
protegidos pela máscara de origem e 1024 pixels reparados por DEM de
referência. Isso prova a existência desses mecanismos na execução de tile
preservada. Não prova que causaram as últimas linhas do mosaico EPSG:3857:
falta a cadeia de montagem/reamostragem que vincule esse job aos inputs
analisados. Não há stack/base física preservada desse job nos locais
inspecionados.

## Bounded base uncertainty

Define-se `B*=B+e`, com `|e|<=epsilon` em cada pixel elegível. Portanto:

```text
I* = I + e
R* = R - e
T  = I* + R* = C - Q
```

Os envelopes são **bounded base uncertainty**, sem distribuição
probabilística, Gaussianidade ou interpretação de probabilidade. `e` pode
variar espacialmente e ser adversarial. São avaliados epsilon de 0.01, 0.05,
0.10, 0.25, 0.50, 1, 2, 5, 10 e 50 metros.

Pela desigualdade triangular, para `X=R` ou `I`:

```text
max(MAE_X - epsilon, 0) <= MAE_X* <= MAE_X + epsilon
```

`R_MAE_guaranteed_greater_than_I` exige
`max(MAE_R-epsilon,0)>MAE_I+epsilon`. Quando `MAE_R>MAE_I`, o epsilon crítico
do critério conservador é `(MAE_R-MAE_I)/2`. A garantia é estrita:
`epsilon<epsilon_critical_mae`; a igualdade não garante `R>I`. Falhar esse
critério não prova inversão e não demonstra que exista uma perturbação única
que realize simultaneamente ambos os extremos dos envelopes.

A dominância por pixel usa tolerância de 0.01 m, igual à S01-I04:

```text
|R| - |I| > 2 epsilon + tolerance  => guaranteed_residual_dominant
|I| - |R| > 2 epsilon + tolerance  => guaranteed_interpolation_dominant
demais pixels                    => classification_not_guaranteed
```

`not_guaranteed` significa que a classe poderia mudar dentro do envelope;
não significa que mudou. Os critérios preservam as classes para qualquer
perturbação admissível.

Como `T` é invariável e
`max(|I|-epsilon,0)<=|I*|<=|I|+epsilon`, a direção relativa ao baseline usa:

```text
|T| > |I| + epsilon + tolerance
    => guaranteed_away_from_baseline
|T| < max(|I|-epsilon,0) - tolerance
    => guaranteed_toward_baseline
demais pixels => classificação não garantida
```

O segundo critério equivale a `|I|-|T|>epsilon+tolerance`. Não se atribui
acurácia ao termo toward: `Q` é interpolação externa, não terreno verdadeiro.

## Classes geomorfológicas e ordenação

São reutilizadas exatamente as classes e os thresholds da S01-I03c/I04:
slope `0–2°`, `2–5°`, `5–15°`, `15–30°`, `>=30°`; roughness `low`,
`intermediate`, `high`; curvature `convex`, `approximately_planar`,
`concave`; posição `relative_low`, `neutral`, `relative_high`; contexto
`other_terrain`, `valley_like_context`.

Cada classe recebe envelopes para MAE_R e MAE_I e epsilon crítico R>I.
A ordenação entre duas classes exige
`max(MAE_R(high)-epsilon,0)>MAE_R(low)+epsilon`. O crítico conservador é
`(MAE_R(high)-MAE_R(low))/2`, com desigualdade estrita. Slope e roughness
avaliam todas as classes adjacentes e também o contraste entre extremos.
Curvatura, posição e valley-like comparam os pares conforme a ordem
observada; nenhuma hierarquia é imposta a médias próximas.

Na execução aproximada, os momentos das classes são reutilizados do JSON
I04 somente após verificar paths e hashes de rasters/sidecars, escala,
seed, block size, tolerância, política de zero e helper de reconstrução.
Uma nova passagem em toda a população valida contagens e MAEs de T, I e R
globais/interiores contra I04 com tolerância numérica de `1e-12`. Essa
validação sustenta o reuso das classes fixas; não sustenta proveniência
histórica exata. Uma base histórica recuperada recebe novas estatísticas
de classe com `SourceTerrain`/`classify_terrain` existentes.

## Incerteza contínua e estrutural

O envelope mantém grid, footprint e domínio de pixels elegíveis fixos.
Erro de máscara, extensão, fill ou repair pode mudar suporte e operador.
Esse erro estrutural/categórico não é adequadamente representado por um
pequeno envelope métrico escalar em B.

Neste mosaico Fathom específico, `source_dem==0` é proxy de água/oceano,
conforme a interpretação espacial consolidada no analysis log. Isso não
é uma classificação geral de água para outros MDTs. A fração com `R==0`
é descritiva da base de referência; não é garantida para epsilon positivo.
Envelopes largos não provam preservação estrutural dos oceanos.

## Extremos e correção mínima

Para reduzir `|R*|` a um limite `L>=0`, a menor magnitude admissível da
correção de B é `max(|R|-L,0)`; para zerar R é `|R|`. A correção deve ter
o sinal de R. Para a exigência estrita `|R*|<L`, o valor tabulado é o
ínfimo quando o residual está no limite ou acima dele. Não é probabilidade.

As linhas 22299 e 22300 são processadas dentro das mesmas janelas de 512
pixels da reconstrução. Não são usados recortes de um único pixel que
alterariam o comportamento de borda do helper. P50/P95/P99 das correções
usam o acumulador existente; com sample size 200000, todos os 29803 pixels
de cada linha cabem na amostra, tornando esses percentis exatos. Máximos
e contagens sempre usam todos os pixels elegíveis.

## Variante empírica sustentada pelo código

Foi inspecionado `read_fabdem` em `7d154d9`, pai de `83ee3e3`, de
2026-08-18. Esse caminho aplicava bilinear ao source float32, multiplicava
por vertical_scale posteriormente em Python float e não arredondava. O
caminho atual escala e arredonda a duas casas antes do bilinear e utiliza
validade separada. A variante reutiliza `_reproject_dataset_band` e
`_read_dataset_band_same_crs`, cuja lógica foi confrontada com a revisão
histórica. No caminho de mesmo CRS, a máscara histórica depende de
nodata/finitude, sem leitura separada de `read_masks`.

`historical_bilinear_then_scale_7d154d9` é operador historicamente plausível
aplicado ao grid observado, com a escala 0.01. Não é autenticação do
processamento do mosaico nem reconstrução dos seus chunks, feathering ou
repair. Diferenças de máscara são contadas separadamente; MAE/RMSE e
percentis de `B_variant-B_reference` usam a interseção válida. A decomposição
da variante é tabulada no seu próprio domínio válido global/interior.
Não foram inventadas variantes de transform, precisão ou máscara.

## Implementação e produtos

[Módulo](../src/dtm_sr/infrastructure/raster/sr_base_sensitivity_diagnostics.py),
[CLI](../scripts/diagnose_sr_base_sensitivity.py) e
[testes](../tests/unit/test_sr_base_sensitivity_diagnostics.py) reutilizam
acumuladores, validação de grid, janelas, reconstrução da base e classes.
Contagens de garantia usam toda a população; percentis gerais usam amostra
limitada. Memória depende de blocos/amostras/classes/epsilons, não do número
de pixels do mosaico. Nenhum novo TIFF ou raster de incerteza é gerado.

Os produtos são `base_provenance_and_sensitivity.json` e
`base_provenance_and_sensitivity.md` em
`outputs/diagnostics/S01-I05-fathom/`, fora do versionamento. A escrita
preserva outputs anteriores e rejeita sobrescrita. O JSON inclui inventário
forense, identidades, contagens, envelopes de todas as classes, variantes,
extremos e correções das últimas linhas.

## Resultados da proveniência e dos envelopes por classe

Não foi encontrada uma B histórica exata. O status final é `approximate`.
A busca nas três raízes do repositório inventariou 404 rasters e 93 registros
JSON/metadata, incluindo 28 TIFFs e 20 JSONs em payloads sem extensão.
Todos os 28 checksums de TIFFs armazenados foram confirmados. Não houve
skip ou erro de leitura. Os rasters têm uma banda; nenhum é stack/canal
de base preservado. Os únicos dois com grid igual ao SR nessa busca são
`sr_minus_baseline.tif` e `delta_outlier_classes.tif`, diagnósticos derivados
da I03b, sem significado de B.

Os caches `var/cache/real_pipeline_chunks/<job>/chunk_*.tif` trazem banda
`mdt_sr_10m` e tags de output. Em `chunked_executor.py`, são gravados com
`result.output_export.content` após o executor de chunk, cujo caminho
produtivo compõe a base e o residual antes da exportação. São saídas
absolutas de chunk, não o canal DEM pré-inferência. Nome de cache ou banda
única não autoriza reinterpretá-los como B. Não foi encontrado mosaico
histórico da base antes da soma residual.

Há artefatos de tiles `s27w049`, `s27w050`, `s27w051`, `s28w049`, `s28w050`
e `s28w051` e metadados de jobs. Não há referência histórica verificável
ao path/hash do source ou SR mosaicos. A busca adicional junto aos inputs
confirma os próprios inputs e produtos derivados, sem recuperar B. O
inventário combinado registra 415 paths de raster e 95 registros JSON;
inclui cópias/derivados, não 415 execuções independentes.

A reconstrução de referência aplica o helper atual ao grid observado:
EPSG:3857, 29803×22301, pixels de aproximadamente 11.205882 m. O grid
atual de produção calculado a partir do source teria 33398×24991 e 10 m.
Não foram provados grid original, chunks, overlap efetivo, feathering,
mask/fill/repair nem transformação de montagem do mosaico. Aplicar o mesmo
bilinear não estabelece equivalência histórica. O histórico de código
também contém política diferente de escala/rounding.

No interior border=2, os momentos de referência são MAE_R=1.102423917 m e
MAE_I=0.214404113 m. O epsilon crítico conservador R>I é
**0.444009902 m**, estrito. Entre os epsilons solicitados, a garantia de
MAE_R>MAE_I alcança 0.25 m; em 0.50 m deixa de ser garantida por esse
critério. No domínio global, MAE_R=1.133872078 m, MAE_I=0.214402570 m e
epsilon crítico=**0.459734754 m**. A diferença global/interior inclui o
artefato das últimas linhas, não uma mudança de T entre decomposições.

### Slope

| Classe | MAE R m | MAE I m | epsilon crítico R>I m |
| --- | --- | --- | --- |
| 0–2° | 0.050799460 | 0.022683125 | 0.014058168 |
| 2–5° | 0.497174087 | 0.154614103 | 0.171279992 |
| 5–15° | 1.192025886 | 0.265005838 | 0.463510024 |
| 15–30° | 2.640576443 | 0.440398060 | 1.100089191 |
| >=30° | 4.684070367 | 0.578879280 | 2.052595544 |

Os críticos de ordenação entre classes adjacentes são 0.223187313,
0.347425899, 0.724275279 e 1.021746962 m. A associação crescente completa
fica garantida para **epsilon<0.223187313 m**, incluindo 0.01, 0.05 e
0.10 m da grade avaliada. Com 0.25 m, o primeiro par já não é garantido;
isso não demonstra inversão. O contraste >=30° versus 0–2° é muito mais
separado: garantia para epsilon<2.316635454 m, incluindo epsilon=2 m.
Logo, perda da garantia da ordenação fina não equivale a perda de todo o
contraste entre declividades altas e baixas.

### Roughness

| Classe | MAE R m | MAE I m | epsilon crítico R>I m |
| --- | --- | --- | --- |
| low | 0.082699119 | 0.022496323 | 0.030101398 |
| intermediate | 0.829372948 | 0.183803433 | 0.322784757 |
| high | 2.388570764 | 0.435737420 | 0.976416672 |

`R_high>R_intermediate>R_low` em MAE é garantido para
**epsilon<0.373336914 m**; os críticos adjacentes são 0.373336914 e
0.779598908 m. Entre os níveis avaliados, a cadeia completa persiste até
0.25 m. O contraste high versus low persiste para epsilon<1.152935823 m,
incluindo 1 m.

### Curvature e posição topográfica

| Classe | MAE R m | MAE I m | epsilon crítico R>I m |
| --- | --- | --- | --- |
| convex | 1.559287931 | 0.315862227 | 0.621712852 |
| approximately_planar | 0.236806816 | 0.013375596 | 0.111715610 |
| concave | 1.506420841 | 0.312825416 | 0.596797712 |
| relative_low | 1.053047906 | 0.267135652 | 0.392956127 |
| neutral | 1.060262520 | 0.169348144 | 0.445457188 |
| relative_high | 1.304577169 | 0.305910346 | 0.499333412 |

Convex e concave superam approximately_planar até epsilon<0.661240558 e
<0.634807012 m, respectivamente: ambos são garantidos em 0.50 m. A
diferença convex versus concave é pequena, crítica=0.026433545 m; apenas
0.01 m entre os epsilons avaliados garante esse par.

Relative_high supera neutral e relative_low até epsilon<0.122157325 e
<0.125764632 m, respectivamente: garantia até 0.10 m na grade avaliada.
Neutral versus relative_low tem crítico=0.003607307 m, inferior ao menor
epsilon solicitado. Não se força uma ordenação robusta entre essas duas
classes próximas. Os envelopes de todas as classes e dos contextos
combinados estão no JSON/Markdown de diagnóstico.

### Valley-like

| Contexto | MAE R m | MAE I m | epsilon crítico R>I m |
| --- | --- | --- | --- |
| other_terrain | 1.141545477 | 0.205466032 | 0.468039722 |
| valley_like_context | 0.811445351 | 0.284576001 | 0.263434675 |

R menor em valley-like é garantido para **epsilon<0.165050063 m**,
incluindo 0.01, 0.05 e 0.10 m. Em 0.25 m, a comparação deixa de ser
garantida. Isso é uma associação do residual efetivo ao contexto
exploratório de vale; não é comprovação de qualidade hidrológica.

## Oceanos, extremo e últimas linhas

No suporte interior com `source_dem==0`, há 131941168 pixels;
MAE_R=0.002028408 m, MAE_I=0.001130962 m e R exatamente zero em
99.718413% na base de referência. Sob epsilon=0.01 m, o envelope de MAE_R
é [0, 0.012028408] m; sob 0.10 m é [0, 0.102028408] m. Esses limites
quantificam perturbação contínua condicionada à mesma máscara. Nem os
envelopes nem o zero observado provam robustez a mudanças de máscara,
extent ou fill. R exatamente zero deixa de ser garantido para qualquer
epsilon positivo.

No ponto (22300,15891), I=+0.261474609 m e R=−1253.198425293 m. A base
teria de ser corrigida em **e=−1253.198425293 m** para zerar R; uma base
maior tornaria o residual ainda mais negativo. As menores magnitudes
para atingir |R*|<=50, <=10 e <=1 m são, respectivamente,
**1203.198425293**, **1243.198425293** e **1252.198425293 m**.
Nenhum dos epsilons até 50 m permite remover esse grande residual por
uma pequena discrepância contínua em B. Não é uma estimativa de
probabilidade nem uma atribuição causal ao modelo.

Cada última linha tem 29803 pixels elegíveis. As correções mínimas
necessárias para atingir os limites de residual são:

| Linha | L m | P50 correção m | P95 m | P99 m | Max m |
| --- | --- | --- | --- | --- | --- |
| 22299 | 50 | 103.469849 | 196.783459 | 216.498606 | 229.571777 |
| 22299 | 20 | 133.469849 | 226.783459 | 246.498606 | 259.571777 |
| 22299 | 10 | 143.469849 | 236.783459 | 256.498606 | 269.571777 |
| 22299 | 5 | 148.469849 | 241.783459 | 261.498606 | 274.571777 |
| 22300 | 50 | 637.270081 | 1057.706195 | 1145.612407 | 1203.198425 |
| 22300 | 20 | 667.270081 | 1087.706195 | 1175.612407 | 1233.198425 |
| 22300 | 10 | 677.270081 | 1097.706195 | 1185.612407 | 1243.198425 |
| 22300 | 5 | 682.270081 | 1102.706195 | 1190.612407 | 1248.198425 |

Os percentis são exatos para essas populações. Para estritamente abaixo
de L, os valores positivos são ínfimos, exigindo correção estritamente
maior no pixel correspondente. Mesmo a mediana da correção para chegar
a 50 m supera epsilon=50 m em ambas as linhas. Pequenas incertezas
métricas contínuas não explicam o artefato amplo; seria necessária uma
discrepância de centenas de metros em grande parte dos pixels afetados.
Essa conclusão não descarta erro estrutural/categórico de footprint,
mask, fill ou repair, que não é adequadamente representado por um
envelope escalar pequeno.

Há evidência de operadores estruturais em metadata de um tile arquivado
com checksum confirmado e há divergência entre o grid observado e o
grid atual. Não há prova de qual operação histórica de máscara/extent
produziu as linhas do mosaico. Um mecanismo possível e uma identidade
de execução comprovada são exigências distintas.

## Validação executada

```powershell
& .\.venv\Scripts\python.exe -m ruff check .
& .\.venv\Scripts\python.exe -m ruff format --check .
& .\.venv\Scripts\python.exe -m mypy src tests
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_sr_base_sensitivity_diagnostics.py -q
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_sr_decomposition_diagnostics.py -q
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_sr_geomorphic_diagnostics.py -q
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_sr_diagnostics.py -q
& .\.venv\Scripts\python.exe -m pytest -q
```

Ruff e formatter passaram; mypy não encontrou problemas nos 155 arquivos
de src/tests. Os testes específicos passaram: 40 novos, 36 de decomposição,
23 geomorfológicos e 59 de diagnóstico SR. A suíte completa passou com
462 testes, um skip e um warning de depreciação preexistente de
Starlette/TestClient/httpx. Nenhuma instalação/alteração de dependência
foi feita para suprimir esse aviso. Os testes são sintéticos e locais,
sem internet, GPU ou checkpoint real.

São cobertas identidades B*/I*/R*/T, limites e igualdade estrita, crítico
MAE, garantias adversariais de dominância/direção, classes/ordenação,
valley-like, ocean metadata, extremos e correções de linhas, alertas
estruturais, gate de proveniência exato/aproximado/bloqueado, significado
da banda independente de posição, re-decomposição com artefato exato,
variante empírica, nodata, identidades alteradas, recusa de sobrescrita,
blocos parciais e leituras/amostras limitadas.

## Comando real utilizado

```powershell
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
& .\.venv\Scripts\python.exe .\scripts\diagnose_sr_base_sensitivity.py `
  --sr-path "D:\teste_fathom_SR\insumos\mosaico_fathom_sr_10m_3857.tif" `
  --baseline-path "D:\teste_fathom_SR\insumos\mosaico_fathom_interpol_cubic_b-spline_10m_3857_cut.tif" `
  --source-dem-path "D:\teste_fathom_SR\insumos\mosaico_fathom_30m_3857.tif" `
  --source-dem-vertical-scale 0.01 `
  --reference-diagnosis-path ".\outputs\diagnostics\S01-I04-fathom\decomposition_diagnosis.json" `
  --output-dir ".\outputs\diagnostics\S01-I05-fathom" `
  --block-size 512 `
  --sample-size 200000 `
  --seed 42 `
  --test-legacy-base
```

O argumento adicional `--reference-diagnosis-path` é obrigatório para
validar/reutilizar o diagnóstico I04. `--test-legacy-base` ativa somente
o operador com evidência no Git. A busca complementar dos arquivos junto
aos inputs reutilizou `forensic_inventory` com raiz `D:\teste_fathom_SR`,
e confrontou o hash do tile atual e do payload arquivado com o checksum
de `metadata(4).json`. Nenhuma inferência foi executada.

## Passagem real e robustez por epsilon

Foram processados 2596 blocos, 664636703 pixels globais e 664428303 no interior. Não houve exclusão adicional pela máscara de B. As contagens, MAEs e RMSEs de T/I/R coincidiram exatamente com I04 em ambos os domínios (deltas zero). Os hashes de inputs e sidecars foram conferidos novamente após a execução, sem alterações.

Os envelopes de MAE no interior são:

| epsilon m | Intervalo MAE R m | Intervalo MAE I m | R>I garantido |
| --- | --- | --- | --- |
| 0.01 | [1.092423917, 1.112423917] | [0.204404113, 0.224404113] | True |
| 0.05 | [1.052423917, 1.152423917] | [0.164404113, 0.264404113] | True |
| 0.1 | [1.002423917, 1.202423917] | [0.114404113, 0.314404113] | True |
| 0.25 | [0.852423917, 1.352423917] | [0.000000000, 0.464404113] | True |
| 0.5 | [0.602423917, 1.602423917] | [0.000000000, 0.714404113] | False |
| 1 | [0.102423917, 2.102423917] | [0.000000000, 1.214404113] | False |
| 2 | [0.000000000, 3.102423917] | [0.000000000, 2.214404113] | False |
| 5 | [0.000000000, 6.102423917] | [0.000000000, 5.214404113] | False |
| 10 | [0.000000000, 11.102423917] | [0.000000000, 10.214404113] | False |
| 50 | [0.000000000, 51.102423917] | [0.000000000, 50.214404113] | False |

Contagens de dominância/direção usam todos os pixels do interior, com tolerância de 0.01 m:

| epsilon m | Count R garantido | % R garantido | % I garantido | % não garantido | % away garantido | % toward garantido | % direção não garantida |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.01 | 431919759 | 65.0062252 | 8.59528165 | 26.3984931 | 65.6683933 | 9.55169921 | 24.7799075 |
| 0.05 | 390624885 | 58.7911266 | 5.52845083 | 35.6804225 | 61.667136 | 7.44676059 | 30.8861034 |
| 0.1 | 354545644 | 53.3610086 | 3.53100988 | 43.1079815 | 58.141822 | 5.76616511 | 36.0920129 |
| 0.25 | 275335449 | 41.4394522 | 1.21294637 | 57.3476014 | 50.2356296 | 3.07981507 | 46.6845554 |
| 0.5 | 188887403 | 28.4285606 | 0.28561923 | 71.2858201 | 40.5059038 | 1.34638846 | 58.1477078 |
| 1 | 98248586 | 14.7869357 | 0.0235682314 | 85.1894961 | 27.4515883 | 0.351618676 | 72.1967931 |
| 2 | 31996146 | 4.81559046 | 0.000529929262 | 95.1838796 | 14.0175629 | 0.0384903832 | 85.9439468 |
| 5 | 1301285 | 0.195850326 | 1.0535373e-06 | 99.8041486 | 2.55257398 | 0.00027738132 | 97.4471486 |
| 10 | 15158 | 0.00228135977 | 0 | 99.9977186 | 0.165535393 | 7.52526642e-07 | 99.8344639 |
| 50 | 0 | 0 | 0 | 100 | 0 | 0 | 100 |

Todas as demais contagens e envelopes globais constam no JSON. `not_guaranteed` não significa mudança observada. Os epsilons são hipóteses condicionais, não estimativas do erro histórico.

## Efeito real da variante empírica

| Domínio | MAE Bv-B m | RMSE m | P95 abs m | P99 abs m | Max abs m |
| --- | --- | --- | --- | --- | --- |
| global | 0.229171423 | 0.468785289 | 0.98593457 | 1.94738507 | 22.9734897 |
| interior_border_2 | 0.229214834 | 0.468839648 | 0.967225952 | 1.9271277 | 22.9734897 |

P95/P99 gerais são estimados em amostra de 200000 pixels observados; não descrevem uma distribuição probabilística de e. Máximos, MAE e RMSE usam toda a interseção válida. A variante e a referência têm exatamente o mesmo suporte global/interior nesta execução (nenhum pixel adicional ou excluído).

| Métrica interior | B referência | B variante |
| --- | --- | --- |
| mean_abs_T | 1.06189432 | 1.06189432 |
| mean_abs_I | 0.214404113 | 0.119319407 |
| mean_abs_R | 1.10242392 | 1.07108552 |
| rmse_T | 1.88384781 | 1.88384781 |
| rmse_I | 0.398486163 | 0.246448103 |
| rmse_R | 1.96666674 | 1.89928268 |
| pct_residual_dominant | 67.6065145 | 72.4443706 |
| pct_interpolation_dominant | 9.98204542 | 5.21378015 |
| pct_comparable | 22.4114401 | 22.3418493 |
| corr(I_T) | -0.106642531 | 0.00252908245 |
| corr(R_T) | 0.97949439 | 0.991545056 |
| corr(I_R) | -0.304778294 | -0.127254754 |

A variante reduz MAE_I em 0.095084705 m (44.348359%) e MAE_R em 0.031338400 m (2.842681%). R dominante aumenta 4.837856 pontos percentuais, de 67.606514% para 72.444371%. O crítico conservador R>I da variante é 0.475883055 m. O mínimo residual global continua −1253.004324 m; o extremo negativo severo persiste.

Portanto, há sensibilidade material na magnitude de I e na sua correlação com T (de −0.106643 para +0.002529). A conclusão agregada de R dominante permanece. A variante combina o caminho histórico de leitura/reamostragem, escala posterior e ausência de rounding; seus efeitos não são atribuídos apenas ao rounding. Não foram recalculadas as associações por classe para a variante. Os envelopes por classe respondem à robustez condicional da base de referência; não se declara invariância empírica de todas as classes sob esse outro operador.

## Limitações finais

- Nenhuma B histórica exata foi autenticada, e R não é contribuição isolada comprovada do DeepDEM.
- Os níveis de epsilon não estimam nem demonstram um limite real do erro histórico.
- Falha de um critério conservador não prova inversão da classe ou ordenação.
- Perturbações contínuas preservam grid e máscara; mudanças estruturais exigem outra representação.
- Metadata do tile arquivado documenta operadores estruturais, mas falta vínculo de montagem com o mosaico.
- Não há terreno de alta resolução independente nem conclusão de acurácia altimétrica/hidrológica.
- Percentis gerais e thresholds geomorfológicos são amostrados; percentis das duas linhas são exatos.
- Memória das arrays Python é limitada por bloco/amostra; cache GDAL e decodificação nativa não estão incluídos nesse limite.
- Nenhuma correção do artefato, inferência, alteração de produção, commit ou push foi executada.
