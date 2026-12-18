import asyncio
import hashlib
import hmac
import json
from unittest.mock import patch

import redis.asyncio as aioredis
from httpx import AsyncClient

from app.config import settings
from app.tasks import process_job


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(settings.WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


async def test_enqueue_job_returns_202(client: AsyncClient) -> None:
    with patch("app.main.process_job.delay") as mock_delay:
        res = await client.post("/jobs", json={"task_name": "generate_report"})
        assert res.status_code == 202
        body = res.json()
        assert body["status"] == "PENDING"
        mock_delay.assert_called_once_with(body["job_id"], 0)

        fetched = await client.get(f"/jobs/{body['job_id']}")
        assert fetched.status_code == 200
        assert fetched.json()["task_name"] == "generate_report"


async def test_celery_task_retries_and_routes_permanent_failure_to_dlq(
    client: AsyncClient,
) -> None:

    with patch("app.main.process_job.delay"):
        res = await client.post(
            "/jobs", json={"task_name": "failing_job", "simulate_failures": 5}
        )
    job_id = res.json()["job_id"]

    with patch("app.tasks.dead_letter.apply_async") as mock_dlq:
        # Run synchronously via Celery eager mode (runs retries 0 -> 1 -> 2 -> DLQ)
        await asyncio.to_thread(
            process_job.apply,
            args=(job_id, 5, settings.TEST_DATABASE_URL),
        )
        mock_dlq.assert_called_once()
        assert mock_dlq.call_args.kwargs["queue"] == "dlq"

    job = (await client.get(f"/jobs/{job_id}")).json()
    assert job["status"] == "FAILED"
    assert "Transient failure" in job["error"]


async def test_webhook_hmac_verification_and_idempotency(client: AsyncClient) -> None:
    payload = json.dumps(
        {"event_id": "evt_123", "event_type": "payment.succeeded", "data": {"amount": 500}}
    ).encode()

    # Missing or invalid signature -> 401
    assert (await client.post("/webhooks/callback", content=payload)).status_code == 401
    assert (
        await client.post(
            "/webhooks/callback",
            content=payload,
            headers={"X-Webhook-Signature": "sha256=bad"},
        )
    ).status_code == 401

    # Valid signature -> processed
    sig = _sign(payload)
    r1 = await client.post(
        "/webhooks/callback", content=payload, headers={"X-Webhook-Signature": sig}
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "processed"

    # Duplicate event_id -> safely ignored
    r2 = await client.post(
        "/webhooks/callback", content=payload, headers={"X-Webhook-Signature": sig}
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "duplicate_ignored"


async def test_sse_stream_delivers_live_pubsub_updates(
    client: AsyncClient, redis_client: aioredis.Redis
) -> None:
    with patch("app.main.process_job.delay"):
        res = await client.post("/jobs", json={"task_name": "stream_job"})
    job_id = res.json()["job_id"]

    async def publish_updates() -> None:
        await asyncio.sleep(0.1)
        await redis_client.publish(
            f"job:{job_id}",
            json.dumps({"job_id": job_id, "status": "PROCESSING", "detail": "working"}),
        )
        await redis_client.publish(
            f"job:{job_id}",
            json.dumps({"job_id": job_id, "status": "COMPLETED", "detail": "done"}),
        )

    publisher = asyncio.create_task(publish_updates())
    events: list[dict[str, str]] = []
    async with client.stream("GET", f"/jobs/{job_id}/stream") as stream:
        assert stream.status_code == 200
        async for line in stream.aiter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line.removeprefix("data: ")))
    await publisher

    assert [e["status"] for e in events] == ["PENDING", "PROCESSING", "COMPLETED"]
