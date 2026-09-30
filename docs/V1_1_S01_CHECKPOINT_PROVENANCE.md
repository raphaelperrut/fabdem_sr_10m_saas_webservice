# V1.1 / S01-I02 — Proveniência e compatibilidade do checkpoint DeepDEM

Conclusão da etapa: 2026-09-30; investigação iniciada em 2026-09-18.
Branch verificada: `feature/hydrology-sr-v1.1`. `HEAD`, `main` e `v1.0.0^{}`:
`dd292f0060d234f19fc1a9ac9302231aac763d01`.

A [auditoria S01-I01](V1_1_S01_DEEPDEM_AUDIT.md) foi lida integralmente antes
das alterações. Seus arquivos ainda estavam sem commit e foram preservados,
assim como o arquivo local `.github.zip`. Não houve mudança funcional na
inferência, no checkpoint, no notebook ou no contrato dos sete canais.

## 1. Resultado e limites da conclusão

**Compatibilidade estrutural confirmada; proveniência efetiva ainda incompleta.**
O checkpoint carrega estritamente na arquitetura reconstruída pelo código atual,
sem chaves faltantes ou extras. Isso não comprova quais rasters, normalizações,
polaridade de máscara, unidade do target ou base de composição foram usados no
treinamento. Nenhum desses parâmetros foi atribuído aos pesos por inferência.

Foi recuperado um caminho de execução original nos callbacks: o diretório
`/content/drive/MyDrive/DEM_Project/DeepDEM/lightning_logs/version_5` e o arquivo
`checkpoints/epoch=14-step=195.ckpt`. Os contadores de treinamento do snapshot
registram 15 épocas concluídas e 195 passos. O notebook disponível especifica
cinco épocas; portanto, não é evidência de uma execução idêntica à salva.

Evidências reproduzíveis:

- [Inspeção do checkpoint e notebook](science/deepdem-provenance-evidence.json):
  hashes, metadados, contadores, formas/dtypes/finitude dos 278 tensores, fontes
  das células e resultado do carregamento estrito. Coleta iniciada em 2026-09-18.
- [Resultados sintéticos](science/deepdem-synthetic-contract-evidence.json):
  experimentos executados em 2026-09-30, sem carregar o checkpoint.
- [Inspecionador](../scripts/inspect_checkpoint_provenance.py): somente leitura,
  `weights_only=True`, sem fallback para pickle irrestrito ou execução do notebook.
- [Testes/experimentos](../tests/unit/test_checkpoint_contract_experiments.py):
  NumPy e GeoTIFFs em MemoryFile, sem importar módulos de produção ou usar GPU/STAC.

## 2. Integração da S01-I01 no CI

Foram inspecionados todos os workflows em `.github/workflows/`, o `Makefile`
e o `pyproject.toml`.

| Componente | Constatação | Ação desta etapa |
| --- | --- | --- |
| `pull-request.yml`, job quality, linhas 33–48 | Instalava somente `.[dev,api]` antes de `make typecheck` e `make test`; NumPy/Rasterio não eram garantidos | Instala agora `.[dev,api,geo]`, antes dos mesmos checks |
| `pyproject.toml`, extras | `geo` declara NumPy/Rasterio; `ml` declara Torch/SMP; `dev` declara ferramentas de qualidade | Preservado; não mover dependências para dev, nem instalar ml no quality |
| `Makefile` | `typecheck` executa `python -m mypy src tests`; `test` executa Pytest; `install-dev` instala apenas dev | Preservado; para testes geoespaciais locais usar explicitamente dev,api,geo |
| `model-smoke-manual.yml` | Instala dev,ml e executa inspeções manuais específicas, não a suíte geoespacial completa | Preservado |
| `scientific-benchmark.yml` | Executa fixture própria com dev; não chama os novos testes Rasterio | Preservado |
| `docs-ci.yml` | Usa verificadores de documentação da biblioteca padrão | Preservado |
| `sentinel-provider-smoke.yml` | Instala dev,api e executa consulta de metadados STAC | Preservado |
| Demais jobs de PR | Security não executa mypy/Pytest; Docker e frontend têm fluxos próprios | Preservados |

A correção é exclusivamente de instalação do job quality. Os imports diretos
de NumPy/Rasterio em `sr_diagnostics.py` e seus testes não devem depender de
pacotes incidentais no runner. `ignore_missing_imports` de Rasterio no Mypy não
instala a biblioteca nem resolve sua necessidade em runtime.

Os comandos locais passaram no ambiente existente. Não foi executado um novo
job GitHub Actions nem uma instalação limpa em Ubuntu/Python 3.11; os resultados
locais em Windows/Python 3.12.4 não devem ser apresentados como execução do CI
remoto. A instalação corrigida poderá ser validada no próximo PR, após revisão.

## 3. Evidências confirmadas do checkpoint

Fonte: `checkpoint` e `architecture_compatibility` no JSON de inspeção.

| Item | Evidência observada |
| --- | --- |
| Checkpoint SHA256 | `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd` |
| Tamanho | 293676105 bytes |
| Notebook SHA256 | `5a3ca66059f73d889fab050abc3b56a4ad021f74016d0449281463796fe31d1c` |
| Notebook tamanho | 26724 bytes |
| Metadados de topo | epoch, global_step, pytorch-lightning_version, state_dict, loops, callbacks, optimizer_states, lr_schedulers |
| `hyper_parameters` | Não existe |
| Lightning registrado | 2.5.5; não é a versão de todas as dependências do treinamento |
| `epoch` / `global_step` | 15 / 195 |
| `loops.fit_loop.epoch_progress.total.completed` | 15 |
| Batch progress / optimizer steps completos | 195 totais, 13 no contador da época atual |
| Estados do otimizador | 140 entradas com step=195; um grupo de 140 parâmetros |
| Grupo salvo | lr=0.0001; betas=[0.9,0.999]; eps=1e-8; weight_decay=0; demais flags no JSON |
| Scheduler | Lista vazia; contadores de scheduler zero |
| Loops de validação/teste/predict | Contadores zero no snapshot; não provam ausência de avaliações externas |
| Callback | monitor=None, best_model_score=None, caminho `epoch=14-step=195.ckpt` |
| Tensores | 278 entradas: 232 float32 e 46 int64; todas finitas |
| Primeiro peso | `model.encoder.conv1.weight`: [64,7,7,7] |
| Último peso | `model.segmentation_head.0.weight`: [1,16,3,3] |
| Modelo candidato reconstruído | SMP U-Net ResNet34, decoder [256,128,64,32,16], 7→1, 24448913 parâmetros |
| Carregamento testado | `load_state_dict(..., strict=True)`, zero missing/unexpected keys |
| Forward/inferência | Não executado nesta investigação |

A arquitetura candidata foi obtida de
`src/dtm_sr/ml/deepdem_smp_unet.py:75-92`; não é um hiperparâmetro descoberto no
checkpoint. A inspeção reutiliza sua fábrica e a remoção do prefixo `model.`.
`encoder_weights=None` é a opção da fábrica atual para evitar baixar pesos;
não prova a inicialização usada no treino original. O estado completo foi
carregado numa instância nova, em CPU; nada foi salvo no checkpoint.

Ambiente da inspeção: Torch 2.13.0, SMP 0.5.0, NumPy 2.4.6 e Rasterio 1.5.1.
Essas são versões da auditoria, não versões inferidas do treinamento. As formas
e o carregamento estrito descartam uma incompatibilidade de chaves/dimensões
nesse ambiente; não demonstram equivalência numérica com a implementação
original, nem adequação científica da inferência atual.

O grupo do otimizador tem estrutura compatível com Adam, que o notebook nomeia,
mas o checkpoint não registra explicitamente a classe do otimizador. Não se
deduziu uma série histórica de loss a partir dos momentos do otimizador.
O valor infinito do callback `kth_value` foi serializado como
`{"nonfinite_float":"inf"}`, não confundido com peso não finito.

### 3.1 Histórico recuperável e evidência ausente

Os contadores registram 15 épocas completas; não se deve interpretar isoladamente
`epoch=15` como 16 épocas. O caminho automático com epoch=14 e os contadores são
compatíveis com uma gravação após 15 épocas. Não há série de losses por época
ou hashes de dados vinculados à execução.

O notebook tem `len(dataset)=50` para um par input/target e batch_size=4, logo
13 batches por época; 15×13=195 coincide com os contadores. Isso é uma
**compatibilidade aritmética**, não prova de autoria. A execução literal de
cinco épocas, sem retomada ou alteração, produziria 65 passos nessas condições.
Não há `ckpt_path` explícito na chamada `trainer.fit(model, datamodule)` disponível.

O Git local registra a inclusão dos dois artefatos no commit `83ee3e3`, de
2026-08-21. Nenhuma versão anterior desses arquivos foi encontrada no histórico
local consultado com `git log --all -- ...`. O model card confirma o hash
aceito, mas não contém um manifesto de treinamento nem evidencia qual versão
do notebook produziu os pesos. Todas as 13 células de código do notebook têm
`execution_count=null` e nenhuma saída salva.

Também foram inventariados arquivos ignorados em `models/` e `var/`: um
checkpoint, um notebook e artefatos/caches de inferência. Os nomes de entradas
registrados em `var/artifacts/*/metadata.json` correspondem a tiles como
`s27w049.tif` e produtos SR. Não foram encontrados `target.tif`, dados McKinley,
`hparams.yaml`, `metrics.csv` ou eventos de treinamento nesse escopo. O ZIP
local foi apenas listado: 1083 entradas, sem candidatos por extensão/nome de
checkpoint, notebook, TIFF ou logs de treino. Não se presume que arquivos
ausentes do repositório estejam ausentes do Google Drive original.

## 4. Notebook, produção e incompatibilidades comprovadas

As linhas do notebook abaixo referem-se ao JSON original, sem alterá-lo.

| Aspecto | Código do notebook | Produção atual | O que se pode concluir |
| --- | --- | --- | --- |
| Definição do target | Célula 7, linhas 292–301: `HR - gaussian_filter(HR,sigma=5)` | Interpreta saída como correção a somar ao canal MDT bilinear | Bases/residuais não são a mesma definição matemática |
| Unidade/escala do target | Herda unidade do HR; não divide por constante nem padroniza; célula 8 converte o valor lido para float32 | Trata residual como metros, sem denormalização (`pytorch_model_runner.py:193-221`, finalizador 474–478) | Ausência de inversa explícita confirmada; unidade efetiva dos dados de treino ainda desconhecida |
| Dtype em disco | Célula 7, 298–301: `target_profile=s2_src.profile`, altera apenas count | Não participa do treinamento | Dtype/nodata vêm do Sentinel; valor concreto requer o arquivo original |
| Stack persistido | Célula 7, 303–312: sete bandas no profile S2, sem fixar float | Tensor preparado em float32 | Um profile inteiro pode quantizar também MDT/NDVI antes do `.astype(float32)` |
| RGB/NIR | Células 5/7: bandas brutas gravadas sem fator radiométrico | `stack_builder.py:331-335`: fator 0.0001 do schema | Transformações de entrada diferentes; não se pode escolher a correta para o checkpoint por arquitetura |
| NDVI | `(nir-r)/(nir+r+1e-10)` sem cast float prévio nem clip (287) | `ndvi.py`: valores float, denominador protegido, clip [-1,1] | Fórmulas/proteções diferentes; risco unsigned depende do dtype original |
| Polaridade | `mask=np.where(srtm==nodata,1,0)` (289); avaliação posterior seleciona mask<0.5 | `stack_builder.py:283-284`: 1 válido, 0 inválido | Polaridade oposta entre códigos, não identificável pelos pesos |
| Validade do treino | L1Loss direta sobre todos os targets (393–407); sem máscara de loss nessa função | Máscara do MDT reaplicada no produto final | Avaliação mascarada do notebook não significa treinamento mascarado |
| Base na inferência | Célula 10, 441–449: Gaussian do canal MDT + predição | Bilinear do MDT escalado/arredondado + residual (`real_pipeline_execution.py:442-509`) | Composição diferente, mesmo que o residual fosse idêntico |
| Geometria | `read(out_shape=...)` cubic; ajusta shape, sem verificar afim/CRS entre HR e S2 | Grade comum/alinhamento Rasterio e máscaras | Não há prova de alinhamento geográfico dos rótulos originais |
| Épocas | Cinco, linha 421 | Checkpoint registra contadores de 15 | Incompatibilidade de configuração/histórico com uma execução literal do notebook disponível |

O notebook ainda adiciona `GaussNoise` ao stack e aplica transformações aleatórias;
não há `Normalize` explícito na composição. A versão de Albumentations e a ordem
efetivamente executada não estão registradas no checkpoint. Não se transforma
o comentário sobre sete canais em prova de seu pré-processamento efetivo.

**Incompatibilidades comprovadas com o checkpoint:** nenhuma de chaves ou
dimensões na arquitetura atual; há a divergência objetiva de contadores em relação
ao treino literal de cinco épocas. **Não foi comprovada incompatibilidade
semântica específica dos pesos** com escala, máscara ou base atuais. O estado
salvo não contém essas informações e os dados originais não foram recuperados.

### 4.1 Dtype, unidade e perda irreversível

Converter `target_data` para float32 depois da leitura não recupera frações ou
sinais perdidos ao gravar um target inteiro. Se o HR já for inteiro, a aritmética
e a saída da filtragem também precisam ser auditadas na versão SciPy original.
Nem o nome Sentinel nem o nome HR permitem afirmar o dtype desses arquivos.
Os pesos float32 tampouco provam que os rótulos foram persistidos em float32.

O código não revela um divisor que justifique multiplicar o residual por 10,
100 ou 10000. Uma possível corrupção de target inteiro não se corrige mediante
denormalização arbitrária da saída. Unidade vertical, datum, profile em disco
e stack efetivamente entregue ao DataLoader permanecem não verificados.

## 5. Experimentos sintéticos executados

Nove testes passaram. Resultados abaixo usam NumPy 2.4.6, Rasterio 1.5.1 e
GDAL 3.12.4. **Nenhum valor nesta seção é predição do checkpoint real.**

### 5.1 Polaridade e escala espectral

Máscara de validade sintética `[[1,0],[1,1]]`; máscara de nodata correspondente
`[[0,1],[0,0]]`: todos os quatro pixels mudam de valor. Para a grade ilustrativa
de correções `[[1,100],[-2,3]]`, selecionar válidos dá média 0,6666667 em três
pixels; interpretar a polaridade ao contrário seleciona somente 100. O teste
demonstra o erro de seleção e a mudança da entrada, sem estimar a resposta da rede.

RGB/NIR `[2000,1500,1000,6000]` vira `[0.2,0.15,0.1,0.6]` com fator 0,0001.
As entradas diferem por fator 10000. NDVI em float fica 0,5 em ambas, pois a
escala comum cancela na razão sem offset. Isso não implica invariância da rede
a escala. Para NIR=1000 e R=2000 em uint16, a expressão do notebook produz
21,512 neste ambiente; convertendo antes para float, produz -0,3333333.
O resultado demonstra um risco de aritmética unsigned, não seu uso no treino real.

### 5.2 Base bilinear versus tendência gaussiana

Fixture 5×5 de 100 m com centro 110 m, reamostrada por bilinear para 15×15,
exclusivamente no experimento. Tendência gaussiana discreta separável com sigma=5,
raio=20, kernel normalizado e bordas simétricas de meio pixel. Não foi acrescentado
um interpolador ou filtro ao sistema de produção.

Somando o **mesmo residual sintético constante de 1,25 m**:

| Métrica | Resultado |
| --- | ---: |
| Base bilinear no centro | 110,0 m |
| Tendência no centro | 100,57443362317625 m |
| Composição com bilinear no centro | 111,25 m |
| Composição com tendência no centro | 101,82443362317625 m |
| MAE entre as duas superfícies sintéticas | 0,6793197079177025 m |
| Máxima diferença absoluta | 9,425566376823753 m |
| Resíduo numérico de `(B+r)-(G+r) = B-G` | 0 |

O filtro de referência é testado com uma superfície constante e um impulso
simétrico, preservando massa e valor central analítico. A tentativa adicional de
compará-lo diretamente com `scipy.ndimage.gaussian_filter` não pôde executar:
`ModuleNotFoundError: No module named 'scipy'`. Não foi instalado SciPy nem
declarada equivalência executada com o notebook. Trata-se de demonstração
matemática controlada em float64; a reprodução exata da biblioteca/versão e dos
dtypes do notebook é etapa distinta.

### 5.3 Persistência de resíduos em GeoTIFF

Entrada em todos os casos: `[-2.75,-0.25,0,0.25,2.75]`. Gravação real via
Rasterio em GeoTIFF MemoryFile, mudando somente count no profile simulado.
Em todos os profiles foi escolhido nodata=0 para demonstrar separadamente a
herança de nodata; isso não afirma que o Sentinel original tivesse esse valor.

| Dtype em disco | Valores relidos | Maior diferença absoluta após leitura→float32 |
| --- | --- | ---: |
| float32 | [-2.75,-0.25,0,0.25,2.75] | 0 |
| float64 | [-2.75,-0.25,0,0.25,2.75] | 0 |
| int16 | [-2,0,0,0,2] | 0,75 |
| uint16 | [65534,0,0,0,2] | 65536,75 |

As frações escolhidas são exatamente representáveis em float32; o resultado não
promete preservação exata de qualquer número real. O wrap observado no unsigned
vale para as versões registradas; o teste não exige wrap em toda plataforma,
apenas a impossibilidade de preservar negativos nesse encoding. O cast posterior
para float32 não recupera os valores. Nodata=0 mascara o zero original e, em
inteiros, também os resíduos pequenos que se tornaram zero. A loss do notebook
lê a banda sem máscara, portanto essa classificação não remove automaticamente
tais zeros de seu treinamento.

## 6. Hipóteses ainda não verificadas

- O checkpoint pode vir de versão editada ou execução retomada do notebook;
  o caminho de logs e a compatibilidade aritmética não comprovam essa origem.
- O target pode ter sido float, inteiro com perda de frações ou unsigned com
  perda de sinal; o arquivo original é indispensável para distinguir os casos.
- Unidade do HR/target, datum vertical e transformações efetivamente aplicadas
  não estão documentados nos pesos.
- Podem existir normalizações em código não preservado. Não foi encontrada
  evidência delas nos artefatos inspecionados.
- Ganho/atenuação de residual, uso efetivo dos canais e generalização para
  FABDEM/Brasil não foram medidos nesta tarefa.
- A reconstituição estrita em SMP 0.5.0 não comprova igualdade funcional com a
  versão usada no treino. É necessário recuperar o ambiente e saídas de referência.

## 7. Arquivos necessários para encerrar a investigação

Prioridade de recuperação, a partir do Google Drive/ambiente original:

1. Diretório completo
   `/content/drive/MyDrive/DEM_Project/DeepDEM/lightning_logs/version_5/`,
   especialmente `hparams.yaml` se existir, `events.out.tfevents.*`, eventual
   `metrics.csv` e `checkpoints/epoch=14-step=195.ckpt`. Comparar hashes com o
   checkpoint aceito; não presumir que os dois arquivos são idênticos pelo nome.
2. Código/notebook **executado**, com saídas, versão/commit do clone DeepDEM,
   células editadas, argumentos do Trainer, eventuais retomadas e logs do Colab.
   O notebook disponível não chama `save_hyperparameters`; um hparams ausente
   ou vazio não encerraria a investigação.
3. `Training_Data/McKinley/input.tif` e `target.tif` originais, com sidecars,
   máscaras, nodata, scale/offset e hashes. Não gerar substitutos e tratá-los
   como artefatos históricos.
4. `mckinley_hr_dem.tif`, `mckinley_srtm.tif`, `mckinley_sentinel.tif` usados
   naquela execução, export task IDs/manifestos e metadados de unidades/datums.
5. Ambiente preservado (`pip freeze`, versões Torch/Lightning/SMP/Albumentations/
   NumPy/SciPy/Rasterio/GDAL, CUDA), seeds e transformações de augmentation.
6. Um batch pós-DataLoader e targets correspondentes, acompanhado de previsões
   brutas de referência e loss. Idealmente inclui pixels válidos, nodata e NDVI
   negativo. Para composição: input de Marrakech, trend e resultado original.

Não basta obter apenas o GeoTIFF final de SR. Os artefatos locais de inferência
podem apoiar ensaios futuros, mas não substituem dados e logs do treinamento.

## 8. Plano controlado de validação com o checkpoint

Sem dados originais, é possível testar sensibilidade em rasters locais, mas não
escolher cientificamente o contrato correto nem validar a proveniência. Nesta
etapa foi executado apenas o carregamento estrutural, sem forward real.

Protocolo proposto, inteiramente fora dos workers e sem alterar defaults:

1. Congelar SHA256 dos pesos, fontes, profiles, máscaras, versões, seeds,
   configuração de tiles e device. Instanciar uma única arquitetura; strict load,
   CPU/eval/inference_mode para o ensaio inicial. Nunca salvar pesos modificados.
2. Auditar grades e unidade/datum das fontes. Se incompatíveis, registrar e
   interromper a comparação física; não igualar somente shapes ou reamostrar
   silenciosamente para encobrir um problema histórico.
3. Criar ramo A que reproduza literalmente o notebook recuperado, inclusive
   persistência→leitura e dtypes reais; ramo B com o pré-processamento atual.
   Separar reprodução histórica de um eventual ramo A corrigido em float.
4. Comparar tensores antes da rede: ordem, dtype, mínimos/máximos, máscara,
   DN/refletância e NDVI. Escolher inicialmente recortes 256×256 idênticos,
   sem overlap, para não confundir pré-processamento com merge/bordas.
5. Executar controle repetido e depois variações isoladas de máscara, escala
   espectral e definição de NDVI, além da comparação conjunta. Usar todos os
   pixels válidos da mesma seleção; manter DEM e geometria fixos no ensaio
   espectral. Reportar saídas em unidade bruta enquanto a unidade não for provada.
6. Testar composição separadamente: usar a **mesma predição bruta** com as duas
   bases para atribuir diferenças à base. Separar saída bruta, eventual inversa
   confirmada, rejeição de extremos, arredondamento, tiles e mosaico/cache.
7. Guardar hashes/arrays intermediários e estatísticas com máscara/estágio
   explícitos. O observer da S01-I01 presume canal 7=1 válido; não reutilizá-lo
   diretamente para ramo A de polaridade oposta. Usar máscara canônica externa
   ao ramo observado. Halos repetidos não contam como pixels únicos.
8. Somente com target histórico confiável comparar loss/residual supervisionado;
   medir acurácia/hidrologia com referência independente. Um ramo com menor
   residual ou mais parecido com interpolação não é automaticamente melhor.

## 9. Propostas de correções isoladas e regressões necessárias

Nenhuma das alterações funcionais abaixo foi aplicada ou considerada aprovada.

| Ordem / proposta | Evidência prévia obrigatória | Testes de regressão antes da aprovação |
| --- | --- | --- |
| 1. Manifesto de proveniência vinculado ao SHA256 | Artefatos/logs recuperados; desconhecidos explicitamente nulos | Detectar hash incorreto; manter separação entre metadados observados e parâmetros declarados; strict load e comparação com batch de referência |
| 2. Adaptador versionado de escala e polaridade | Contrato efetivo confirmado por batch de treinamento | Assertivas por canal com DN conhecidos e máscaras mistas; não duplicar fator; comparar tensores e forward com referência; preservar caminho/default V1.0 |
| 3. Persistência float para futuros artefatos de treinamento | Dtype histórico estabelecido; diagnóstico da extensão da perda | Round-trip de resíduos negativos/positivos/frações; zero válido independente de nodata; NDVI negativo preservado; provar que cast tardio não repara targets perdidos |
| 4. Definição versionada de target/base/inversa | Fórmula e unidade verificadas; saída de referência recuperada | Identidade `target + trend = HR` nos dados corretos; residual conhecido na soma; testar limites ±50, arredondamento e datum; fixtures da V1.0 congeladas |
| 5. Validade radiométrica/geoespacial | Assets com scale/offset, máscaras e CRS conhecidos | Mesmo shape deslocado deve falhar; máscaras internas e não finitos; float antes do NDVI; fatores/offsets aplicados uma única vez |
| 6. Política futura de cobertura/água | Especificação revisada de zero/nodata e heurística near-zero | Zero válido versus nodata declarado; máscara após mosaico; terreno baixo; não apagar pixels autorizados pela futura política |

Se os rótulos usados no treino estiverem corrompidos, mudar apenas sua persistência
ou a normalização de inferência não conserta o checkpoint existente. Sua adequação
precisará ser reavaliada em decisão separada; nenhum retreinamento foi feito.
As regressões propostas são critérios para uma próxima mudança funcional, não
uma alegação de testes já implementados nesta etapa.

## 10. Riscos para a V1.0 e para o módulo hidrológico

A V1.0 foi preservada: nenhum módulo existente de produção foi editado nesta
S01-I02. O ajuste de CI pode expor falhas geoespaciais antes ignoradas por falta
de dependências; isso é diferente de mudar resultados da inferência. A resolução
de dependências continua sem lockfile Python, portanto versões de uma execução
futura de CI podem diferir das versões auditadas.

Alterar polaridade, DN/refletância ou base sem contrato confirmado pode mudar
fortemente a distribuição da entrada e a saída da rede. A compatibilidade de
state_dict não protege contra esse risco. Targets quantizados, nodata herdado
e georreferenciamento incorreto podem invalidar uma avaliação aparentemente boa.

Para hidrologia, valores zero/near-zero não distinguem leito, terreno baixo e
falta de cobertura. A máscara atual e os reparos do mosaico podem apagar ou
substituir informações relevantes. A S01-I01 já documenta esse caminho; a
S01-I02 não adiciona máscara de água, reconstrução, interpolação de produção ou
condicionamento. A proveniência deve ser resolvida antes de interpretar a SR
como terreno adequado a reconstrução hidrológica.

## 11. Reprodução e qualidade

Na raiz do repositório, PowerShell, usando o ambiente existente:

```powershell
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"

python tests/unit/test_checkpoint_contract_experiments.py `
  --output-path .\diagnosticos\S01-I02\synthetic-evidence.json

python scripts/inspect_checkpoint_provenance.py `
  --check-architecture `
  --output-path .\diagnosticos\S01-I02\checkpoint-evidence.json

python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
python -m pytest -q
```

Os relatórios recusam sobrescrever arquivos existentes. Os experimentos requerem
dev,geo; a inspeção estrutural requer também ml. Para preparar outro ambiente,
usar os extras explicitamente: `python -m pip install -e '.[dev,api,geo,ml]'`
para a inspeção completa, ou `.[dev,api,geo]` para o job quality/testes sintéticos.
Não se instalou SciPy nem se ampliou o extra dev nesta tarefa.

Verificações executadas no ambiente local:

| Comando | Resultado |
| --- | --- |
| `python -m ruff check .` | Aprovado |
| `python -m ruff format --check .` | Aprovado |
| `python -m mypy src tests` | Sem problemas em 145 arquivos |
| `python -m pytest -q` | 327 passaram, 1 ignorado; um aviso de depreciação Starlette/httpx |
| Pytest dos experimentos isolados | 9 passaram, sem checkpoint ou dependências ML |

O teste ignorado é o smoke manual de checkpoint, condicionado a
`RUN_MANUAL_MODEL_SMOKE`; o carregamento estrito relatado nesta etapa foi
executado separadamente pelo inspecionador. A conferência opcional com SciPy
falhou exclusivamente por ausência desse pacote, conforme a seção 5.2.

O bloqueio anterior da revisão automática por limite de uso foi resolvido na
retomada; os testes sintéticos foram efetivamente executados, não apenas escritos.

Arquivos desta etapa: workflow quality, este relatório e link no índice,
inspecionador, testes sintéticos e os dois JSONs de evidência. As alterações
anteriores da S01-I01 permanecem separadas conceitualmente e sem commit.
Não houve commit, push, merge ou alteração das referências Git.
