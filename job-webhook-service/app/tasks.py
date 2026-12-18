import asyncio
import json
from uuid import UUID

import redis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.celery_app import celery_app
from app.config import settings
from app.models import Job, JobStatus


async def _set_job_status(
    job_id: str,
    status: JobStatus,
    result: str | None = None,
    error: str | None = None,
    db_url: str | None = None,
) -> None:
    # NullPool avoids reusing asyncpg connections across Celery asyncio.run() calls
    engine = create_async_engine(db_url or settings.DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                update(Job)
                .where(Job.id == UUID(job_id))
                .values(status=status, result=result, error=error)
            )
    finally:
        await engine.dispose()


def _publish(job_id: str, status: JobStatus, detail: str | None = None) -> None:
    client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        client.publish(
            f"job:{job_id}",
            json.dumps({"job_id": job_id, "status": status.value, "detail": detail}),
        )
    finally:
        client.close()


@celery_app.task(name="app.tasks.dead_letter")
def dead_letter(job_id: str, error: str) -> dict[str, str]:
    return {"job_id": job_id, "error": error, "queue": "dlq"}


@celery_app.task(bind=True, max_retries=2, name="app.tasks.process_job")
def process_job(
    self,
    job_id: str,
    simulate_failures: int = 0,
    db_url: str | None = None,
) -> dict[str, str]:
    asyncio.run(_set_job_status(job_id, JobStatus.PROCESSING, db_url=db_url))
    _publish(job_id, JobStatus.PROCESSING, f"attempt {self.request.retries + 1}")

    if self.request.retries < simulate_failures:
        exc = RuntimeError(f"Transient failure on attempt {self.request.retries + 1}")
        if self.request.retries >= self.max_retries:
            asyncio.run(_set_job_status(job_id, JobStatus.FAILED, error=str(exc), db_url=db_url))
            _publish(job_id, JobStatus.FAILED, str(exc))
            dead_letter.apply_async(args=[job_id, str(exc)], queue="dlq")
            return {"job_id": job_id, "status": JobStatus.FAILED.value}
        raise self.retry(exc=exc, countdown=2**self.request.retries)

    result = "Job completed successfully"
    asyncio.run(_set_job_status(job_id, JobStatus.COMPLETED, result=result, db_url=db_url))
    _publish(job_id, JobStatus.COMPLETED, result)
    return {"job_id": job_id, "status": JobStatus.COMPLETED.value}
