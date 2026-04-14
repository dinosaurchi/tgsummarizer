COMPOSE ?= docker compose

.PHONY: lint build test up down logs shell check-credentials db-upgrade

lint:
	uv run ruff check .

build:
	$(COMPOSE) build

test:
	uv run pytest tests/ -v

up:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f bot

shell:
	$(COMPOSE) exec bot bash

check-credentials:
	uv run python -m app.scripts.check_credentials

db-upgrade:
	$(COMPOSE) exec bot alembic upgrade head
