from celery import Celery

from app.config import settings

celery_app = Celery(
    "job_webhook_service",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_routes={"app.tasks.dead_letter": {"queue": "dlq"}},
)
