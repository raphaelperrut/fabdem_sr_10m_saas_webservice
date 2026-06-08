# Segurança, vulnerabilidades do POC e hardening

## Escopo

## Problemas observados/esperados no POC atual

### 1. Ambiente não reprodutível

Sintoma: notebook instala dependências diretamente com comandos shell e usa Google Colab/Drive.

Risco:

- Quebra por versões novas.
- Dificuldade de CI.
- Diferença entre treino, inferência e produção.

Mitigação:

- `pyproject.toml` com extras.
- Lockfile.
- Docker.
- Separar notebook exploratório de código de produção.

### 2. Segredos e credenciais

Sintoma: autenticação Earth Engine dentro do notebook e project id fixo.

Risco:

- Vazamento de credenciais.
- Uso indevido de quota.
- Falha em multiusuário.

Mitigação:

- Variáveis de ambiente.
- Secret manager no deploy.
- Service account com menor privilégio.
- Nunca logar tokens.

### 3. Upload de arquivos geoespaciais

Risco:

- Arquivo enorme causar DoS.
- GeoTIFF malformado explorar parser nativo.
- Path traversal se nomes forem usados diretamente.
- Consumo excessivo de disco.

Mitigação:

- Limite de tamanho.
- Armazenar com nome gerado, não nome original.
- Scan MIME e extensão permitida.
- Abrir raster em processo isolado quando possível.
- Timeout e limite de memória.
- Quotas por usuário.

### 4. Jobs longos e concorrência

Risco:

- Requisição HTTP bloqueada.
- Worker saturado.
- Custos inesperados.
- Corrida entre cancelamento e escrita de artefatos.

Mitigação:

- Jobs assíncronos.
- Estados transacionais.
- Idempotência.
- Lock por job.
- Retenção configurada.
- Backpressure na fila.

### 5. Modelo ML sem contrato versionado

Risco:

- Troca de ordem de canais sem erro imediato.
- Normalização divergente.
- Checkpoint incompatível.
- Saída plausível, porém errada.

Mitigação:

- `model_card.md` por versão.
- `input_schema.json`.
- Teste de assinatura do checkpoint.
- Golden tile com hash/estatísticas esperadas.

### 6. Dependência de provider externo

Risco:

- Earth Engine indisponível.
- Rate limit.
- Mudança de dataset.
- Falha em regiões com nuvem persistente.

Mitigação:

- Abstração `SatelliteImageryProvider`.
- Retry com backoff.
- Cache de composições.
- Provider alternativo STAC/Copernicus/INPE.
- Mensagens recuperáveis ao usuário.

### 7. Licenciamento

Risco:

- FABDEM possui condições específicas; uso SaaS/comercial pode exigir licença.
- Sentinel-2 é aberto, mas metadados e provedores têm termos próprios.
- Checkpoint/modelo pode carregar licença/termos do repositório original.

Mitigação:

- Criar `LEGAL_DATA_LICENSES.md`.
- Bloquear produção comercial até revisão de licenças.
- Registrar fonte e licença em metadata.

### 8. Risco científico

Risco:

- Alucinação de microrelevo.
- Textura de vegetação virando relevo.
- Métrica visual enganosa.
- Falha em áreas planas.

Mitigação:

- Benchmark contra interpolação.
- Validação por domínio geomorfológico.
- Ablation com/sem Sentinel.
- QA com warnings.
- Mapa de confiança em sprint posterior.

## Plano de hardening por prioridade

### P0 - antes de qualquer demo pública

- Limite de upload.
- Validação raster robusta.
- Secrets fora do código.
- Jobs assíncronos.
- Erros sem traceback.
- CI básico.
- Teste de checkpoint.
- Aviso explícito de produto experimental.

### P1 - antes de beta privado

- Autenticação.
- Quotas.
- Logs estruturados.
- Auditoria de artefatos.
- Retenção e limpeza.
- Docker Compose.
- Security scan em CI.
- Documentação de licenças.

### P2 - antes de produção

- Observabilidade completa.
- Métricas de custo.
- Provider alternativo.
- Benchmarks científicos.
- Mapa de confiança.
- Backups.
- Política de privacidade.
- Termos de uso.

## Checklist OWASP/API mínimo

- Validar entrada na borda.
- Autorização por job/artifact.
- Rate limit.
- Não expor storage path.
- Não retornar erro interno bruto.
- Logar request id/job id.
- Não logar tokens.
- Dependências auditadas.
- CORS restrito.
- Headers de segurança.
## Security scans automáticos

O workflow `pull-request` possui um job `security` com Gitleaks, pip-audit e Bandit. A política operacional está em [security/SECURITY_SCAN_POLICY.md](security/SECURITY_SCAN_POLICY.md), e achados aceitos ficam em [security/accepted-findings.md](security/accepted-findings.md).

Regras de bloqueio:

- Secret real detectado bloqueia merge.
- Vulnerabilidade de dependência sem justificativa bloqueia merge.
- Achado Bandit médio/alto bloqueia merge quando não estiver no baseline justificado.

O baseline atual aceita temporariamente o uso controlado de `urlopen` no adapter STAC opcional e `torch.load` no runner manual de checkpoint. Ambos exigem reavaliação antes de beta com provider real ou produção com checkpoint obrigatório.

