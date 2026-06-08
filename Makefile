.DEFAULT_GOAL := help
PYTHON ?= python

.PHONY: help install-dev lint format format-check typecheck test coverage qa docs-check security security-python clean

help: ## Show available commands.
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "%-18s %s\n", $$1, $$2}'

install-dev: ## Install the package with development tooling.
	$(PYTHON) -m pip install -e ".[dev]"

lint: ## Run Ruff lint checks.
	$(PYTHON) -m ruff check .

format: ## Format Python code with Ruff.
	$(PYTHON) -m ruff format .

format-check: ## Check Python formatting without changing files.
	$(PYTHON) -m ruff format --check .

typecheck: ## Run mypy over src and tests.
	$(PYTHON) -m mypy src tests

test: ## Run pytest.
	$(PYTHON) -m pytest

coverage: ## Run pytest with coverage report.
	$(PYTHON) -m pytest --cov=dtm_sr --cov-report=term-missing --cov-report=xml

docs-check: ## Run Markdown style and internal link checks.
	$(PYTHON) scripts/check_markdown_style.py
	$(PYTHON) scripts/check_markdown_links.py

security-python: ## Run Python security scans locally.
	$(PYTHON) -m bandit -r src scripts -c pyproject.toml --severity-level medium --confidence-level medium --baseline security/bandit-baseline.json
	$(PYTHON) -m pip freeze --exclude-editable > .pip-audit-requirements.txt
	$(PYTHON) -m pip_audit -r .pip-audit-requirements.txt --strict --progress-spinner off

security: security-python ## Run local security gates that do not require external CLIs.

qa: lint format-check typecheck test docs-check ## Run all local quality gates.

clean: ## Remove local Python tool caches.
	rm -rf .coverage coverage.xml .mypy_cache .pytest_cache .ruff_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
