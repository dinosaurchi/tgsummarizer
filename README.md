# Telegram Topic Summary Bot

A Telegram bot that summarizes topics and group conversations using OpenCode for AI-powered summarization.

## Prerequisites

- Docker and Docker Compose
- A Telegram bot token (from [@BotFather](https://t.me/botfather))
- Python 3.12+ (for local development)
- [uv](https://docs.astral.sh/uv/) (for local development)
- [OpenCode](https://opencode.ai/) binary (optional, for summarize command)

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

   The bot image is built on top of the official OpenCode container image, and the default
   `docker-compose.yml` mounts your local OpenCode config/state directories from `$HOME`.
   If your local OpenCode setup uses different paths, update those volume mounts first.

4. Verify the bot is running:
   ```bash
   curl http://localhost:8080/healthz
   ```

## Makefile Targets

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

## Debug API

After `make up`, these endpoints are available at http://localhost:8080:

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

## Development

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

### CLI Tool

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

## Configuration

See `.env.example` for all available configuration options.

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
