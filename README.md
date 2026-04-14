# Telegram Topic Summary Bot

A Telegram bot that summarizes topics and group conversations using OpenCode for AI-powered summarization.

## Prerequisites

- Docker and Docker Compose
- A Telegram bot token (from [@BotFather](https://t.me/botfather))
- Python 3.12+ (for local development)
- [uv](https://docs.astral.sh/uv/) (for local development)

## Quick Start

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and fill in your Telegram bot token:
   ```
   TELEGRAM_BOT_TOKEN=your-bot-token-here
   ```

3. Start the services:
   ```bash
   make up
   ```

4. Verify the bot is running:
   ```bash
   curl http://localhost:8080/healthz
   ```

## Makefile Targets

| Target | Description |
|--------|-------------|
| `make lint` | Run ruff linter |
| `make build` | Build Docker images |
| `make test` | Run tests with pytest |
| `make up` | Start services in detached mode |
| `make down` | Stop services |
| `make logs` | Follow bot logs |
| `make shell` | Open shell in bot container |
| `make check-credentials` | Verify Telegram bot credentials |
| `make db-upgrade` | Run database migrations |

## Bot Commands

### Export (deterministic, no LLM)
```
@sumbot export today
@sumbot export 2h
@sumbot export 3 days
@sumbot export 45m
```

### Summarize (OpenCode-powered)
```
@sumbot summarize today
@sumbot summarize 2h
@sumbot summarize 3 days
```

## Debug API

After `make up`, these endpoints are available at http://localhost:8080:

| Endpoint | Description |
|----------|-------------|
| `GET /healthz` | Process liveness |
| `GET /readyz` | Dependency readiness |
| `GET /state` | Runtime state and counters |
| `GET /checks/telegram` | Telegram connectivity info |
| `GET /checks/opencode` | OpenCode availability info |

## Architecture

- Messages are continuously ingested into PostgreSQL
- Edited messages archive the previous version before updating
- Export is deterministic: queries DB → renders markdown → sends file
- Summarize uses OpenCode: count → chunk plan → export chunks → summarize → merge
- All artifacts are saved to `./runtime/artifacts/`

## Development

### Local Development with uv

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest tests/ -v

# Run linter
uv run ruff check .
```

### Running Tests

```bash
make test
```

### Running Linter

```bash
make lint
```

## Configuration

See `.env.example` for all available configuration options.

Key configuration variables:
- `TELEGRAM_BOT_TOKEN` - Required: Your Telegram bot token
- `DATABASE_URL` - Database connection string (default: PostgreSQL in Docker)
- `TZ` - Timezone (default: Asia/Ho_Chi_Minh)
- `LOG_LEVEL` - Logging level (default: INFO)
- `OPENCODE_DEFAULT_MODEL` - OpenCode model to use for summarization
