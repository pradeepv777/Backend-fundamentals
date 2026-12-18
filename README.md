# Backend Fundamentals

A 3-project progression covering core backend engineering patterns with Python 3.12+, FastAPI, PostgreSQL 16, Redis 7, and Celery - built locally with Docker Compose, Alembic migrations, Ruff, and `pytest`.

## Projects Overview

| # | Project | Core Focus | API Port | Datastores & Workers |
| :---: | :--- | :--- | :---: | :--- |
| **1** | [`task-note-api/`](./task-note-api) | Auth (JWT + Argon2), RBAC, async REST CRUD & relational indexing | `:8000` | PostgreSQL 16 (`:5433`) |
| **2** | [`url-shortener-api/`](./url-shortener-api) | Cache-aside redirects, fixed-window rate limiting & buffered click writes | `:8001` | PostgreSQL 16 (`:5434`), Redis 7 (`:6379`) |
| **3** | [`job-webhook-service/`](./job-webhook-service) | Celery queues, exponential backoff + DLQ, HMAC webhooks & SSE streaming | `:8002` | PostgreSQL 16 (`:5435`), Redis 7 (`:6380`), Celery |

---

## 1. Task & Note API (`task-note-api/`)

![Project 1: Task & Note API Architecture](docs/arch-task-note-api.png)

Multi-user REST API demonstrating relational schema design, authentication, role-based authorization, and owner-scoped queries.

### Key Implementation Details
- **Authentication & Security:** Argon2 password hashing (`pwdlib[argon2]`), HS256 access tokens (15m) and refresh tokens (7d) via `PyJWT`, plus `ADMIN` / `USER` RBAC guards in [`app/api/deps.py`](./task-note-api/app/api/deps.py).
- **Relational Schema & Indexes:** `users`, `tasks` (indexed on `(user_id, status)` and `(user_id, created_at)`), and `notes` (indexed on `(user_id, is_pinned, created_at)`) with `ON DELETE CASCADE` foreign keys.
- **Endpoints:**
  - `GET /health`
  - `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`
  - `POST|GET /api/v1/tasks`, `GET|PATCH|DELETE /api/v1/tasks/{task_id}` (status, priority, title search, pagination)
  - `POST|GET /api/v1/notes`, `GET|PATCH|DELETE /api/v1/notes/{note_id}` (`is_pinned`, title search, pagination)
  - `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}/deactivate|activate`

### Quick Start & Tests
```powershell
cd task-note-api
copy .env.example .env
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000 --reload
```
```powershell
uv run ruff check .
uv run pytest -v
```

---

## 2. URL Shortener & Click Analytics API (`url-shortener-api/`)

![Project 2: URL Shortener & Analytics Architecture](docs/arch-url-shortener-api.png)

Read-heavy service pairing PostgreSQL persistence with Redis for low-latency redirects, rate limiting, and write-buffered click analytics.

### Key Implementation Details
- **Short-Code Generation:** 7-character Base62 random codes (up to 5 collision retries) or custom aliases (`409 Conflict` on duplicate).
- **Cache-Aside & Invalidation:** `GET /{short_code}` checks `url:{code}` in Redis first; misses fall back to PostgreSQL, validate expiration (`410 Gone`), and repopulate Redis with a bounded TTL. `DELETE /{short_code}` evicts both `url:{code}` and `clicks:{code}`.
- **Rate Limiting:** Fixed-window limiter on `POST /shorten` keyed by `X-API-Key` or client IP (`rl:shorten:{identity}`), returning `429 Too Many Requests` with `Retry-After`.
- **Buffered Click Aggregation:** Redirects increment `clicks:{code}` in Redis; `POST /stats/flush` atomically drains counters via `GETDEL` into PostgreSQL `short_urls.clicks`.
- **Endpoints:** `GET /health`, `POST /shorten`, `GET /{short_code}`, `GET /stats/{short_code}`, `POST /stats/flush`, `DELETE /{short_code}`.

### Quick Start & Tests
```powershell
cd url-shortener-api
copy .env.example .env
docker compose up -d --wait
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8001 --reload
```
```powershell
uv run ruff check .
uv run pytest -v
```

---

## 3. Background Job & Webhook Notification Service (`job-webhook-service/`)

![Project 3: Job & Webhook Service Architecture](docs/arch-job-webhook-service.png)

Asynchronous task processing pipeline combining Celery workers, exponential backoff retries, Dead-Letter Queue routing, HMAC webhook verification, and real-time Server-Sent Events (SSE).

### Key Implementation Details
- **Async Job Dispatch & Retries:** `POST /jobs` persists a `PENDING` job, enqueues `process_job` to Celery, and returns `202 Accepted`. Transient failures retry with exponential backoff (`countdown = 2 ** retries`, `max_retries=2`); exhausted jobs mark `FAILED` and route to `dead_letter` on queue `dlq`.
- **Live SSE Streaming:** `GET /jobs/{job_id}/stream` sends the current job state immediately and subscribes to Redis Pub/Sub channel `job:{job_id}` until a terminal status (`COMPLETED` or `FAILED`) is reached.
- **Webhook Security & Idempotency:** `POST /webhooks/callback` verifies `X-Webhook-Signature` (`sha256=<hex>`) against raw request bytes using `hmac.compare_digest` (`401` on mismatch) and deduplicates `event_id` via PostgreSQL unique constraints (`duplicate_ignored` on replay).
- **Endpoints:** `GET /health`, `POST /jobs`, `GET /jobs/{job_id}`, `GET /jobs/{job_id}/stream`, `POST /webhooks/callback`.

### Quick Start & Tests
```powershell
cd job-webhook-service
copy .env.example .env
docker compose up -d --wait
uv sync
uv run alembic upgrade head
uv run celery -A app.celery_app worker --loglevel=info -Q celery,dlq
uv run uvicorn app.main:app --port 8002 --reload
```
```powershell
uv run ruff check .
uv run pytest -v
```

---

## Repository Structure

```text
backend-fundamentals/
├── README.md
├── docs/
│   ├── arch-task-note-api.png
│   ├── arch-url-shortener-api.png
│   └── arch-job-webhook-service.png
├── task-note-api/          # Project 1: Auth, REST CRUD, RBAC (PostgreSQL)
├── url-shortener-api/      # Project 2: Caching, Rate Limiting, Analytics (PostgreSQL + Redis)
└── job-webhook-service/    # Project 3: Celery, DLQ, HMAC Webhooks, SSE (PostgreSQL + Redis)
```
