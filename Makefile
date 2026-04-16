COMPOSE ?= docker compose

.PHONY: ci lint build test test-e2e up down logs shell check-credentials check-opencode db-upgrade format

lint:
	uv run ruff check .

format:
	uv run ruff format --check .

ci: lint format test

build:
	$(COMPOSE) build

test:
	uv run pytest tests/ -v --ignore=tests/e2e

test-e2e:
	$(COMPOSE) run --rm --build -e RUN_E2E_TELEGRAM=1 bot uv run pytest tests/e2e/ -v -s

up:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f bot

shell:
	$(COMPOSE) exec bot bash

check-credentials:
	set -a; . ./.env; set +a; uv run python -m app.scripts.check_credentials

check-opencode:
	$(COMPOSE) exec bot python -c "import asyncio; from app.opencode.preflight import opencode_preflight; from app.config import settings; result = asyncio.run(opencode_preflight(settings)); print(result); exit(0 if result.ok else 1)"

db-upgrade:
	$(COMPOSE) exec bot alembic upgrade head
