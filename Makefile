.PHONY: help up down logs reset seed backend-test backend-lint frontend-test frontend-lint test lint e2e migrate migration psql demo-psql

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

up: ## Start the full development stack
	docker compose up -d --build

down: ## Stop the stack
	docker compose down

logs: ## Follow backend and frontend logs
	docker compose logs -f backend frontend

reset: ## Stop the stack and delete all volumes (databases, models)
	docker compose down -v

seed: ## Seed development accounts and the demo tenant (idempotent)
	docker compose exec backend python -m app.seed

migrate: ## Apply database migrations
	docker compose exec backend alembic upgrade head

migration: ## Create a migration: make migration m="describe change"
	docker compose exec backend alembic revision --autogenerate -m "$(m)"

backend-test: ## Run backend tests (needs PostgreSQL; see docs/DEVELOPMENT.md)
	cd backend && uv run pytest

backend-lint: ## Lint, format-check and type-check the backend
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app

frontend-test: ## Run frontend unit tests
	cd frontend && npm test

frontend-lint: ## Lint, format-check and type-check the frontend
	cd frontend && npm run lint && npm run format:check && npm run typecheck

test: backend-test frontend-test ## Run all unit/integration tests

lint: backend-lint frontend-lint ## Run all linters

e2e: ## Run end-to-end tests against the running stack
	cd e2e && npx playwright test

psql: ## Open psql on AAP's metadata database
	docker compose exec postgres psql -U aap -d aap

demo-psql: ## Open psql on the demo customer database
	docker compose exec demo-db psql -U demo_admin -d demo
