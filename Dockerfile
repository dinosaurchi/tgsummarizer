# ──────────────────────────────────────────────────────────────────────
# Base image: OpenCode runtime — the bot NEEDS this to run OpenCode for
# AI summarization.  Do NOT change the base image.
#
# NOTE: Consider pinning to a specific version tag instead of :latest
#       for reproducible builds, e.g.:
#       FROM ghcr.io/anomalyco/opencode:v0.x.y
# ──────────────────────────────────────────────────────────────────────
FROM ghcr.io/anomalyco/opencode:latest AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install Python runtime and tzdata (needed by uv sync)
RUN apk add --no-cache python3 py3-pip tzdata

# Install tesseract-ocr for OCR functionality (including English language data)
RUN apk add --no-cache tesseract-ocr tesseract-ocr-data-eng

# Install uv for dependency management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy dependency manifests
COPY pyproject.toml uv.lock README.md ./

# Install Python dependencies into .venv
RUN uv sync --frozen --no-dev

# ──────────────────────────────────────────────────────────────────────
# Runtime stage — copies only the artifacts needed to run the bot.
# tests/ and docs/ are intentionally excluded from the final image.
# ──────────────────────────────────────────────────────────────────────
FROM ghcr.io/anomalyco/opencode:latest AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/botuser

WORKDIR /app

# Install runtime system dependencies (Python, tzdata, tesseract-ocr)
# and curl for the container HEALTHCHECK.
RUN apk add --no-cache python3 py3-pip tzdata tesseract-ocr tesseract-ocr-data-eng curl

# Install uv (needed for `uv run` in CMD)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy the virtual environment from the builder stage
COPY --from=builder /app/.venv /app/.venv

# Copy dependency manifests (required by uv run at startup)
COPY pyproject.toml uv.lock README.md ./

# Copy application code — tests/ and docs/ are intentionally excluded.
COPY app ./app
COPY alembic.ini ./alembic.ini

# Create runtime directories and non-root user
RUN mkdir -p /app/runtime/artifacts /app/runtime/opencode-workspace \
    && adduser -D -h /home/botuser botuser \
    && chown -R botuser:botuser /app

USER botuser

EXPOSE 8080

# Override the base image entrypoint (`opencode`) so the container starts the bot.
ENTRYPOINT []

# Default: run the bot via uvicorn (with Telegram polling via lifespan)
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

# Alternative for running CLI commands:
# docker compose exec bot uv run tgsumctl messages stats --json

# Healthcheck: verify the FastAPI server is responding
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8080/healthz || exit 1
