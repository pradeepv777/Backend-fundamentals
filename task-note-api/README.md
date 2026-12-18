# Task & Note API (Project 1)

Multi-User Task & Note API built with FastAPI, PostgreSQL 16, SQLAlchemy 2.0 (Async), Alembic, PyJWT, and Argon2 (`pwdlib`).

## Quick Start

```powershell
cd task-note-api
cp .env.example .env
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Or run both API + PostgreSQL in Docker:

```powershell
docker compose up --build
```

Swagger UI: `http://localhost:8000/docs`

## Run Checks & Tests

```powershell
uv run ruff check .
uv run pytest -v
```

## Inspect Query Plans (`EXPLAIN ANALYZE`)

```sql
EXPLAIN ANALYZE
SELECT * FROM tasks
WHERE user_id = '<uuid>' AND status = 'todo'
ORDER BY created_at DESC
LIMIT 20;
```
