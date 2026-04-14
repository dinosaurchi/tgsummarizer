FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1         PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update         && apt-get install -y --no-install-recommends bash curl build-essential         && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY app ./app
COPY alembic.ini ./

RUN python -m pip install --upgrade pip         && python -m pip install -e .[dev]

RUN mkdir -p /app/runtime/artifacts /app/runtime/opencode-workspace

CMD ["bash", "-lc", "alembic upgrade head && uvicorn app.main:app --host ${API_HOST:-0.0.0.0} --port ${API_PORT:-8080}"]
