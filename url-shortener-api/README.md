# URL Shortener & Click Analytics API (Project 2)

FastAPI + PostgreSQL 16 + Redis 7 URL shortener with cache-aside redirects, cache invalidation, Redis fixed-window rate limiting, and buffered click flushing.

## Quick Start

```powershell
cd url-shortener-api
copy .env.example .env
docker compose up -d --wait
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8001 --reload
```

## Run Checks & Tests

```powershell
uv run ruff check .
uv run pytest -v
```
