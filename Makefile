.PHONY: help up down logs build migrate revision test unit-test int-test lint format cfn-validate

COMPOSE := docker compose

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

up: ## Start local dev stack (Postgres, LocalStack, API)
	$(COMPOSE) up -d --build

down: ## Stop local dev stack
	$(COMPOSE) down

logs: ## Tail local dev logs
	$(COMPOSE) logs -f api localstack postgres

build: ## Build backend container image
	$(COMPOSE) build api

migrate: ## Run Alembic database migrations
	$(COMPOSE) exec api alembic upgrade head

revision: ## Create a new Alembic migration (usage: make revision MSG="description")
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(MSG)"

test: ## Run full backend test suite
	cd backend && pytest

unit-test: ## Run unit tests only
	cd backend && pytest tests/unit

int-test: ## Run integration tests only
	cd backend && pytest tests/integration

lint: ## Run ruff linter and formatter check
	cd backend && ruff check app tests && ruff format --check app tests

format: ## Auto-format backend code with ruff
	cd backend && ruff check --fix app tests && ruff format app tests

cfn-validate: ## Validate CloudFormation onboarding template via LocalStack/AWS
	aws --endpoint-url=http://localhost:4566 cloudformation validate-template --template-body file://infra/cloudformation/costguard-onboarding.yaml
