.DEFAULT_GOAL := help
PYTHON ?= python

.PHONY: help install-dev lint format format-check typecheck test coverage qa docs-check security security-python docker-build-api docker-build-worker docker-healthcheck-api compose-config compose-up compose-down compose-smoke bootstrap-local clean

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


docker-build-api: ## Build the API container image.
	docker build --target api -t dtm-sr-api:local .

docker-build-worker: ## Build the worker container image.
	docker build --target worker -t dtm-sr-worker:local .

docker-healthcheck-api: docker-build-api ## Build and smoke the API container healthcheck.
	docker rm -f dtm-sr-api-healthcheck >/dev/null 2>&1 || true
	docker run -d --name dtm-sr-api-healthcheck -e AUTH_REQUIRED=false -p 8000:8000 dtm-sr-api:local
	ok=0; for i in 1 2 3 4 5 6 7 8 9 10; do \
		if curl -fsS http://127.0.0.1:8000/api/v1/health; then ok=1; break; fi; \
		sleep 2; \
	done; docker rm -f dtm-sr-api-healthcheck; test "$$ok" = "1"

compose-config: ## Validate Docker Compose configuration.
	docker compose -f docker-compose.yml config

compose-up: ## Build and start the local compose stack.
	docker compose -f docker-compose.yml up --build

compose-down: ## Stop and remove the local compose stack.
	docker compose -f docker-compose.yml down --remove-orphans

compose-smoke: ## Start compose and verify the API health endpoint.
	docker compose -f docker-compose.yml up --build -d
	ok=0; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do \
		if curl -fsS http://127.0.0.1:8000/api/v1/health; then ok=1; break; fi; \
		sleep 4; \
	done; docker compose -f docker-compose.yml logs api worker; docker compose -f docker-compose.yml down --remove-orphans; test "$$ok" = "1"

bootstrap-local: ## Run local bootstrap checks and instructions.
	bash scripts/bootstrap_local.sh --check

security: security-python ## Run local security gates that do not require external CLIs.

qa: lint format-check typecheck test docs-check ## Run all local quality gates.

clean: ## Remove local Python tool caches.
	rm -rf .coverage coverage.xml .mypy_cache .pytest_cache .ruff_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
