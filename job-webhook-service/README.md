# Background Job & Webhook Notification Service (Project 3)

FastAPI + PostgreSQL 16 + Redis 7 + Celery service with exponential backoff retries, Dead-Letter Queue routing, HMAC-SHA256 webhook verification with idempotency, and SSE live job streaming.

## Quick Start

```powershell
cd job-webhook-service
copy .env.example .env
docker compose up -d --wait
uv sync
uv run alembic upgrade head
uv run celery -A app.celery_app worker --loglevel=info -Q celery,dlq
uv run uvicorn app.main:app --port 8002 --reload
```

## Run Checks & Tests

```powershell
uv run ruff check .
uv run pytest -v
```
