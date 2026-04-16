# Contributing to Telegram Topic Summary Bot

Thank you for your interest in contributing! This guide covers everything you need to get started. Whether it's fixing a bug, adding a feature, improving documentation, or reporting an issue — all contributions are welcome.

## Getting Started

### Prerequisites

- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** — fast Python package manager
- **PostgreSQL 16** (or use the Docker Compose setup)
- **Docker and Docker Compose** (for containerized development and e2e tests)
- A Telegram bot token from [@BotFather](https://t.me/botfather) (for running the bot)

### Clone and Install

```bash
git clone https://github.com/your-username/telegram-summarizer.git
cd telegram-summarizer
uv sync
```

## Development Setup

1. Copy the example environment file and fill in your values:

   ```bash
   cp .env.example .env
   ```

   At minimum, set `TELEGRAM_BOT_TOKEN`. See `.env.example` for all available options.

2. Start the services (database + bot) in Docker:

   ```bash
   make up
   ```

3. Verify the bot is running:

   ```bash
   curl http://localhost:8080/healthz
   ```

For local-only development without Docker, ensure PostgreSQL is running and set `DATABASE_URL` in your `.env`.

## Project Structure

```
app/
├── api/           # FastAPI debug endpoints (healthz, readyz, state, etc.)
├── cli/           # tgsumctl CLI tool
├── config.py      # Application settings (pydantic-settings)
├── db/            # SQLAlchemy models, migrations (Alembic)
├── export/        # Markdown export service
├── ingestion/     # Telegram message ingestion and storage
├── main.py        # Application entry point
├── migrations/    # Alembic migration scripts
├── opencode/      # OpenCode integration for AI summarization
├── scripts/       # Utility scripts (credential checks, etc.)
├── summary/       # Summarization orchestration (chunking, merging)
├── telegram/      # Bot command handlers and update routing
└── time_window.py # Time range parsing utilities

tests/
├── unit/          # Isolated unit tests
├── integration/   # Integration tests (DB, services)
├── e2e/           # Manual live end-to-end tests (requires real Telegram/OpenCode)
└── fixtures/      # Test data and helpers
```

## Code Style

This project uses **Ruff** for linting and formatting, and **mypy** for static type checking.

- **Line length:** 100 characters
- **Python target:** 3.12
- **Quotes:** double quotes
- **Indentation:** spaces

```bash
# Lint
make lint

# Check formatting (does not modify files)
make format

# Type check
uv run mypy app/
```

Ruff rules are configured in `pyproject.toml` under `[tool.ruff]`. mypy settings are under `[tool.mypy]`.

## Running Tests

```bash
# Run all unit and integration tests (excludes e2e)
make test

# Run a specific test file
uv run pytest tests/unit/test_command_parser.py -v

# Run with verbose output
uv run pytest tests/ -v --ignore=tests/e2e
```

The e2e tests are intentionally excluded from normal CI. They require a real `TELEGRAM_BOT_TOKEN`, `TELEGRAM_TEST_CHAT_ID`, a reachable database, and working OpenCode credentials:

```bash
make test-e2e
```

## Commit Messages

Please follow the **Conventional Commits** format:

```
<type>(<scope>): <short description>

<optional body with more context>
```

**Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `ci`, `perf`

**Examples:**

```
feat(summary): add chunk merging for large conversations
fix(ingestion): handle edited messages with missing previous content
test(export): add unit tests for markdown rendering
docs: update contributing guidelines
```

## Pull Request Process

1. **Fork** the repository and create a feature branch from `main`.
2. **Make your changes** following the code style guidelines above.
3. **Run `make test`** (or `make ci` if available) and ensure all tests pass.
4. **Run `make lint`** and fix any linting issues.
5. **Open a Pull Request** against `main`. The [PR template](.github/PULL_REQUEST_TEMPLATE.md) will guide you through the required checklist.
6. **Keep PRs small and focused** — one logical change per PR makes review easier.

A maintainer will review your PR and may request changes before merging.

## Reporting Bugs

Found a bug? Please open an issue using the [bug report template](.github/ISSUE_TEMPLATE/bug_report.md). Include:

- A clear description of the problem
- Steps to reproduce
- Expected vs. actual behavior
- Relevant logs or screenshots
- Your environment (Python version, OS, Docker version)

For feature requests, use the [feature request template](.github/ISSUE_TEMPLATE/feature_request.md).

## License

By contributing to this project, you agree that your contributions will be licensed under the [MIT License](LICENSE).
