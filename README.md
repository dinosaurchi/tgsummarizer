# Telegram Topic Summary Bot

A Telegram bot that summarizes group conversations and topics using AI-powered summarization.

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg) ![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg) ![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)

---

## Overview

Telegram groups are where ideas happen — but long conversations quickly become impossible to follow. **Telegram Topic Summary Bot** solves this by continuously ingesting every message into a local database and letting you request concise, AI-generated summaries on demand.

Built on [OpenCode](https://opencode.ai/) for summarization and backed by PostgreSQL for reliable message storage, the bot supports both **topic-aware** and **group-wide** summaries. Whether you want a quick export of today's discussion or an intelligent summary of the past week, it's a single command away.

The bot runs entirely in Docker alongside its own database, so setup is minimal and your data stays under your control. A built-in debug API, a CLI tool, and a modular architecture make it straightforward to extend and operate in production.

## Features

- **Topic-aware summaries** — summarizes individual topics or entire groups
- **AI-powered summarization** — uses OpenCode for intelligent, context-aware summaries
- **Deterministic export** — query-based message export as Markdown files, no LLM required
- **Full message history** — every message (including edits) is stored in PostgreSQL
- **Attachment support** — photos, documents, stickers, and other media are tracked
- **Flexible time ranges** — use natural durations like `today`, `2h`, `3 days`, `45m`
- **Slash and mention commands** — works with both `/summarize` and `@bot summarize`
- **Built-in CLI tool** — `tgsumctl` for message statistics, chunk planning, and exports
- **Debug API** — health checks, readiness probes, and runtime state endpoints
- **Docker-first** — single `make up` to get everything running
- **Configurable** — timezone, models, database, and more via environment variables

## Quick Start

1. **Copy the example environment file:**
   ```bash
   cp .env.example .env
   ```

2. **Edit `.env` and fill in your Telegram bot token:**
   ```
   TELEGRAM_BOT_TOKEN=your-bot-token-here
   ```

3. **Start the services:**
   ```bash
   make up
   ```

   The bot image is built on top of the official OpenCode container image, and the default
   `docker-compose.yml` mounts your local OpenCode config/state directories from `$HOME`.
   If your local OpenCode setup uses different paths, update those volume mounts first.

4. **Verify the bot is running:**
   ```bash
   curl http://localhost:8080/healthz
   ```

## Configuration

See [`.env.example`](.env.example) for all available configuration options.

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | — | Telegram bot token from @BotFather |
| `TELEGRAM_BOT_USERNAME` | No | (auto-detected) | Bot username (resolved via getMe) |
| `TELEGRAM_TEST_CHAT_ID` | No | — | Chat ID for testing credential access |
| `TELEGRAM_API_BASE` | No | `https://api.telegram.org` | Telegram API base URL |
| `DATABASE_URL` | No | `postgresql+asyncpg://postgres:postgres@db:5432/tgsumbot` | Database connection URL |
| `TZ` | No | `Asia/Ho_Chi_Minh` | Timezone for "today" calculations |
| `API_HOST` | No | `0.0.0.0` | API listen host |
| `API_PORT` | No | `8080` | API listen port |
| `OPENCODE_BIN` | No | `opencode` | OpenCode binary path |
| `OPENCODE_CONFIG_DIR` | No | `/app/.opencode` | OpenCode config directory |
| `OPENCODE_DEFAULT_MODEL` | No | `opencode/big-pickle` | OpenCode model for summarization |
| `OPENCODE_DEFAULT_AGENT` | No | (none) | OpenCode agent name |
| `OPENCODE_WORKSPACE_DIR` | No | `/app/runtime/opencode-workspace` | OpenCode workspace directory |
| `ARTIFACTS_DIR` | No | `/app/runtime/artifacts` | Artifacts output directory |
| `LOG_LEVEL` | No | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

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

### Slash Commands (alternative format)

```
/export today
/summarize 2h
```

## Architecture

```
┌─────────────┐    ┌──────────────────┐    ┌──────────────┐
│  Telegram   │───▶│  Bot Runner      │───▶│  PostgreSQL  │
│  (polling)  │    │  (update_router) │    │  (messages)  │
└─────────────┘    └──────────────────┘    └──────────────┘
                          │                        │
                    ┌─────┴─────┐           ┌─────┴─────┐
                    │  Export    │           │  Summary   │
                    │  Service   │           │  Orch.     │
                    └─────┬─────┘           └─────┬─────┘
                          │                        │
                    ┌─────┴─────┐           ┌─────┴─────┐
                    │  Markdown │           │  OpenCode  │
                    │  File     │           │  Runner    │
                    └───────────┘           └───────────┘
```

- Messages are continuously ingested into PostgreSQL via long polling
- Edited messages archive the previous version before updating
- Export is deterministic: query DB → render markdown → send file
- Summarize uses OpenCode: count → chunk plan → export chunks → summarize → merge
- All artifacts are saved to `./runtime/artifacts/`
- Debug API runs alongside the bot on port 8080

## CLI Tool

The `tgsumctl` CLI can be used inside the container:

```bash
# Enter the container
make shell

# Show message statistics
uv run tgsumctl messages stats --json

# Count messages in a range
uv run tgsumctl messages count \
  --chat-id -1001 \
  --from 2026-04-14T00:00:00+07:00 \
  --to 2026-04-14T23:59:59+07:00

# Compute chunk plan
uv run tgsumctl messages chunks \
  --chat-id -1001 \
  --from 2026-04-14T00:00:00+07:00 \
  --to 2026-04-14T23:59:59+07:00 \
  --batch-size 100

# Export messages to stdout
uv run tgsumctl messages export \
  --chat-id -1001 \
  --from 2026-04-14T00:00:00+07:00 \
  --to 2026-04-14T23:59:59+07:00 \
  --stdout
```

## Debug API

After `make up`, these endpoints are available at `http://localhost:8080`:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/healthz` | GET | Process liveness — returns service name, version, start time |
| `/readyz` | GET | Dependency readiness — checks database, telegram, polling, opencode |
| `/state` | GET | Runtime state — uptime, timestamps, message/run counters |
| `/checks/telegram` | GET | Telegram connectivity — bot info, webhook status, test chat |
| `/checks/opencode` | GET | OpenCode availability — binary, model, config dir, workspace |

### Example API calls

```bash
# Health check
curl http://localhost:8080/healthz

# Readiness check (returns 200 or 503)
curl http://localhost:8080/readyz

# Runtime state
curl http://localhost:8080/state

# Telegram bot info
curl http://localhost:8080/checks/telegram

# OpenCode status
curl http://localhost:8080/checks/opencode
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

### Local Development with uv

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest tests/ -v

# Run linter
uv run ruff check .

# Run a single test file
uv run pytest tests/unit/test_command_parser.py -v
```

### Running Tests

```bash
make test
```

### Running Manual E2E Tests

`tests/e2e` is intentionally excluded from normal CI and `make test`.

```bash
make test-e2e
```

This live test requires:
- `.env` with a real `TELEGRAM_BOT_TOKEN` and `TELEGRAM_TEST_CHAT_ID`
- a reachable database configured for the app
- working OpenCode credentials/runtime

`make test-e2e` runs inside a one-off `bot` container on the compose network so it can reach the
same `db` and OpenCode configuration as the app.

The current e2e flow is a hybrid:
- it posts visible seed messages to the Telegram test chat as the bot
- it seeds matching recent messages through the app ingestion layer
- it triggers `@bot summarize 1m` through the real update router and real Telegram bot client

This is intentional because a bot token alone cannot impersonate a normal Telegram user to send a
fully live incoming command update.

### Running Linter

```bash
make lint
```

### Makefile Targets

| Target | Description |
|--------|-------------|
| `make lint` | Run ruff linter |
| `make format` | Check code formatting |
| `make build` | Build Docker images |
| `make test` | Run tests with pytest |
| `make test-e2e` | Run manual live Telegram/OpenCode e2e tests |
| `make up` | Start services in detached mode |
| `make down` | Stop services |
| `make logs` | Follow bot logs |
| `make shell` | Open shell in bot container |
| `make check-credentials` | Verify Telegram bot credentials |
| `make check-opencode` | Verify OpenCode availability in container |
| `make db-upgrade` | Run database migrations |

## Deployment

A few tips for running this bot in production:

- **Use Docker Compose** — the provided `docker-compose.yml` is designed for production use. Run `docker compose build bot && docker compose up -d bot` after any code change (a plain `restart` reuses the old image).
- **Set up an HTTPS reverse proxy** — place Nginx or Caddy in front of the debug API if you need external access to health endpoints.
- **Don't expose the debug API publicly** — the debug endpoints (`/state`, `/checks/*`) expose internal runtime details. Bind the API port to `127.0.0.1` or use a firewall rule.
- **Keep `.env` secure** — never commit your `.env` file. Use Docker secrets or a secrets manager in production environments.
- **Set `LOG_LEVEL`** — use `INFO` or `WARNING` in production; switch to `DEBUG` only when troubleshooting.

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on how to submit pull requests, report bugs, and suggest features.

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## License

This project is licensed under the [MIT License](LICENSE).

## Acknowledgments

- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) — the async Telegram bot framework powering the bot
- [FastAPI](https://fastapi.tiangolo.com/) — the framework behind the debug API
- [OpenCode](https://opencode.ai/) — AI-powered summarization engine
- [PostgreSQL](https://www.postgresql.org/) — reliable message storage
- [uv](https://docs.astral.sh/uv/) — fast Python package manager used in development
