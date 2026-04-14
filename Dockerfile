FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Install Node.js/npm and OpenCode CLI inside the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm ca-certificates \
    && npm install -g opencode-ai \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency files
COPY pyproject.toml uv.lock README.md ./

# Install dependencies
RUN uv sync --frozen --no-dev

# Copy application code
COPY app ./app
COPY tests ./tests
COPY alembic.ini ./alembic.ini

# Create runtime directories
RUN mkdir -p /app/runtime/artifacts /app/runtime/opencode-workspace

EXPOSE 8080

# Default: run the bot via uvicorn (with Telegram polling via lifespan)
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

# Alternative for running CLI commands:
# docker compose exec bot uv run tgsumctl messages stats --json
