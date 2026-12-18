import hashlib
import hmac
import json
from collections.abc import AsyncGenerator
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db, get_redis
from app.models import Job, JobStatus, WebhookEvent
from app.schemas import JobAccepted, JobCreate, JobRead, WebhookPayload
from app.tasks import process_job

app = FastAPI(title="Background Job & Webhook Notification Service", version="0.1.0")
TERMINAL_STATUSES = {JobStatus.COMPLETED, JobStatus.FAILED}


@app.get("/health", tags=["health"])
async def health(
    db: AsyncSession = Depends(get_db),
    r: aioredis.Redis = Depends(get_redis),
) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    await r.ping()
    return {"status": "ok"}


@app.post("/jobs", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
async def enqueue_job(
    payload: JobCreate,
    db: AsyncSession = Depends(get_db),
) -> JobAccepted:
    job = Job(task_name=payload.task_name, status=JobStatus.PENDING)
    db.add(job)
    await db.commit()
    await db.refresh(job)
    process_job.delay(str(job.id), payload.simulate_failures)
    return JobAccepted(job_id=job.id, status=job.status)


@app.get("/jobs/{job_id}", response_model=JobRead)
async def get_job(job_id: UUID, db: AsyncSession = Depends(get_db)) -> Job:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


@app.get("/jobs/{job_id}/stream")
async def stream_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
    r: aioredis.Redis = Depends(get_redis),
) -> StreamingResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    async def event_generator() -> AsyncGenerator[str]:
        initial = {
            "job_id": str(job.id),
            "status": job.status.value,
            "detail": job.result or job.error,
        }
        yield f"data: {json.dumps(initial)}\n\n"
        if job.status in TERMINAL_STATUSES:
            return

        pubsub = r.pubsub()
        await pubsub.subscribe(f"job:{job_id}")
        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                data = message["data"]
                yield f"data: {data}\n\n"
                parsed = json.loads(data)
                if parsed.get("status") in {s.value for s in TERMINAL_STATUSES}:
                    break
        finally:
            await pubsub.unsubscribe(f"job:{job_id}")
            await pubsub.aclose()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/webhooks/callback")
async def webhook_callback(
    request: Request,
    x_webhook_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    raw_body = await request.body()
    expected = "sha256=" + hmac.new(
        settings.WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    if not x_webhook_signature or not hmac.compare_digest(x_webhook_signature, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    payload = WebhookPayload.model_validate_json(raw_body)
    db.add(
        WebhookEvent(
            event_id=payload.event_id,
            event_type=payload.event_type,
            payload=json.dumps(payload.data),
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"status": "duplicate_ignored", "event_id": payload.event_id}

    return {"status": "processed", "event_id": payload.event_id}
