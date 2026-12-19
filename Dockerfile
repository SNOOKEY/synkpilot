FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY fixtures ./fixtures

RUN pip install --upgrade pip && pip install .

EXPOSE 8000

# Render provides PORT env var; run migrations first, then bind to 0.0.0.0:$PORT
CMD ["sh", "-c", "synkpilot-migrate && uvicorn synkpilot.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
