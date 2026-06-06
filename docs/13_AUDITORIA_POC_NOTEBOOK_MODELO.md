# Auditoria crítica do POC atual: README, notebook e checkpoint

## Fontes analisadas

- `README.md` anexo.
- `DEM_SuperRes.ipynb` anexo.
- `deepdem_model.ckpt` anexo.
- `plano_projeto_MDT_SR_10m_Brasil.docx` anexo.

## Leitura técnica do POC

O POC demonstra uma direção útil: usar um modelo DeepDEM adaptado com arquitetura U-Net/ResNet34, 7 canais de entrada e saída residual para produzir DEM/MDT sintético em 10 m. Porém, a implementação está no formato de notebook exploratório e não pode ser transposta diretamente para um SaaS.

## Metadata detectado do checkpoint

Inspeção local do arquivo `deepdem_model.ckpt`:

```text
Tamanho aproximado: 281 MB
Formato: PyTorch Lightning checkpoint
epoch: 15
global_step: 195
pytorch-lightning_version: 2.5.5
state_dict keys: 278
primeiras chaves: model.encoder.conv1.weight, model.encoder.bn1.weight, ...
```

Interpretação:

- O checkpoint é carregável como dicionário PyTorch.
- Não foi encontrado `hyper_parameters` explícito no checkpoint.
- A aplicação deve reconstruir a classe/arquitetura exatamente antes de carregar pesos.
- A ausência de hiperparâmetros no checkpoint reforça a necessidade de `model_card.md` e `input_schema.json` externos.

## Problemas que impedem uso direto em produção

### 1. Notebook como runtime

O notebook contém instalação de dependências, montagem de Google Drive, autenticação Earth Engine e caminhos absolutos. Isso é aceitável para exploração, mas inadequado para SaaS.

Ação:

- Extrair código para módulos Python.
- Criar testes.
- Fixar dependências.
- Criar Dockerfile.

### 2. Caminhos e ambiente acoplados

Exemplos de dependência contextual:

- `/content/drive/MyDrive/DEM_Project`
- projeto Earth Engine fixo
- diretórios específicos de treinamento/inferência

Ação:

- Configuração por variáveis de ambiente.
- Storage adapter.
- Sem caminhos hardcoded.

### 3. Treino e inferência misturados

O notebook mistura aquisição de dados, treino, inferência e validação. Para serviço, treino e inferência devem ser separados.

Ação:

- `training/` fora do caminho crítico do SaaS.
- `ml/inference/` com runtime mínimo.
- `benchmarks/` separado.

### 4. Generalização não comprovada

O README descreve treino em McKinley e aplicação em Marrakech. Isso não é evidência suficiente para operar no Brasil com FABDEM.

Ação:

- Benchmark por domínio brasileiro.
- Ablation com/sem Sentinel.
- Comparação contra bilinear/bicubic.
- Validação com MDT local quando disponível.

### 5. Contrato de canais frágil

A ordem dos canais aparece em comentários/código, mas precisa virar contrato versionado.

Ação:

- Criar `model_input_schema.json`.
- Teste que falha se a ordem mudar.
- Registrar ordem no metadata de cada job.

### 6. Normalização pouco auditável

Sem documentação forte sobre escala dos canais, normalização e tratamento de nodata, um resultado pode ser numericamente plausível e cientificamente errado.

Ação:

- Documentar normalização por canal.
- Testar ranges esperados.
- Registrar estatísticas do stack.

### 7. Ausência de limites operacionais

O POC não trata quotas, área máxima, timeout, memória, concorrência, retries ou cancelamento.

Ação:

- Job assíncrono.
- Limites por área e usuário.
- Timeout por etapa.
- Backpressure na fila.

### 8. Ausência de model card e data card

Sem model card, o uso científico e operacional fica frágil.

Ação:

- Criar model card inicial.
- Criar data card para fontes.
- Registrar limitações e domínios não validados.

## Decisão recomendada

Usar o POC como **referência de arquitetura de modelo e prova inicial**, mas não como implementação de produção. O SaaS deve reimplementar o pipeline com contratos, testes, versionamento e QA.

## Checklist antes de aceitar o modelo v0 no serviço

- [ ] Checkpoint carregado por `ModelRunner` isolado.
- [ ] Hash SHA256 registrado.
- [ ] Classe de arquitetura versionada.
- [ ] Input schema documentado.
- [ ] Smoke test em fixture pequena.
- [ ] Output sem NaN/Inf.
- [ ] QA geoespacial do output.
- [ ] Aviso `experimental` visível na API/UI.
- [ ] Benchmark mínimo contra bicubic.
