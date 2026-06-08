# Guia de contribuição

## Princípios

Contribuições devem preservar a separação entre domínio, aplicação, infraestrutura, interfaces e ML. O domínio não deve importar FastAPI, Rasterio, PyTorch, banco ou storage.

## Fluxo de trabalho

1. Abra ou selecione uma issue.
2. Crie uma branch curta e descritiva.
3. Implemente o menor escopo possível.
4. Atualize testes, README ou documentação relacionada.
5. Rode os gates locais.
6. Abra PR usando o template.

## Gates locais

```bash
python -m ruff format .
make qa
make security-python
```

Quando a mudança afetar Docker:

```bash
make compose-config
make docker-build-api
make docker-build-worker
```

Quando a mudança afetar benchmark:

```bash
python scripts/run_scientific_benchmark.py --config fixture-small --dry-run --seed 0 --output-dir benchmark-artifacts
```

## Changelog

Toda mudança de comportamento, API, modelo, pipeline, segurança ou operação deve atualizar [CHANGELOG.md](CHANGELOG.md). Mudanças estritamente internas podem marcar `No changelog needed` no PR com justificativa.

## Testes

- Use unit tests para regras puras.
- Use integration tests para adapters com Rasterio, Docker ou banco.
- Use fakes determinísticos no CI padrão.
- Não adicione dependência externa real em PR comum.

## Segurança

Nunca commite tokens, checkpoints reais, `.env` ou dados sensíveis de usuário. Use placeholders documentados e allowlist mínima quando necessário.
