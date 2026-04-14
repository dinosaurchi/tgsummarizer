PYTHON ?= python3
APP_SERVICE ?= app
COMPOSE ?= docker compose

.PHONY: install lint format test build up down logs ps shell check-credentials db-upgrade clean

install:
	$(PYTHON) -m pip install -e .[dev]

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	$(PYTHON) -m mypy app tests

format:
	$(PYTHON) -m ruff format .
	$(PYTHON) -m ruff check --fix .

test:
	$(PYTHON) -m pytest -q

build:
	$(COMPOSE) build

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down --remove-orphans

logs:
	$(COMPOSE) logs -f $(APP_SERVICE)

ps:
	$(COMPOSE) ps

shell:
	$(COMPOSE) exec $(APP_SERVICE) bash

check-credentials:
	$(COMPOSE) run --rm --no-deps -e DATABASE_URL=postgresql://localhost/unused $(APP_SERVICE) python -m app.scripts.check_credentials

db-upgrade:
	$(COMPOSE) run --rm $(APP_SERVICE) alembic upgrade head

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov build dist *.egg-info
