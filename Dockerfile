FROM ghcr.io/anomalyco/opencode:latest

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install Python runtime and tzdata for the Telegram bot on top of the OpenCode base image.
RUN apk add --no-cache python3 py3-pip tzdata

# Install tesseract-ocr for OCR functionality (including English language data)
RUN apk add --no-cache tesseract-ocr tesseract-ocr-data-eng

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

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

# Override the base image entrypoint (`opencode`) so the container starts the bot.
ENTRYPOINT []

# Default: run the bot via uvicorn (with Telegram polling via lifespan)
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

# Alternative for running CLI commands:
# docker compose exec bot uv run tgsumctl messages stats --json
