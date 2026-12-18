from datetime import UTC, datetime, timedelta

import redis.asyncio as redis
from httpx import AsyncClient

from app.config import settings
from app.models import ShortURL
from tests.conftest import TestSessionFactory


async def test_shorten_custom_alias_and_duplicate_conflict(client: AsyncClient) -> None:
    res = await client.post(
        "/shorten",
        json={"target_url": "https://example.com/docs", "custom_alias": "my-docs"},
    )
    assert res.status_code == 201
    assert res.json()["short_code"] == "my-docs"

    dup = await client.post(
        "/shorten",
        json={"target_url": "https://example.com/other", "custom_alias": "my-docs"},
    )
    assert dup.status_code == 409


async def test_cache_aside_redirect_invalidation_and_click_flush(
    client: AsyncClient, redis_client: redis.Redis
) -> None:
    created = await client.post("/shorten", json={"target_url": "https://example.com/page"})
    assert created.status_code == 201
    code = created.json()["short_code"]

    # Evict cache to test cache-miss fallback to Postgres -> repopulates Redis
    await redis_client.delete(f"url:{code}")
    r1 = await client.get(f"/{code}")
    assert r1.status_code == 302
    assert r1.headers["location"] == "https://example.com/page"
    assert await redis_client.get(f"url:{code}") == "https://example.com/page"

    # Second hit increments buffered Redis clicks
    r2 = await client.get(f"/{code}")
    assert r2.status_code == 302

    stats_before = (await client.get(f"/stats/{code}")).json()
    assert stats_before["total_clicks"] == 2
    assert stats_before["buffered_clicks"] == 2
    assert stats_before["db_clicks"] == 0

    flushed = await client.post("/stats/flush")
    assert flushed.status_code == 200
    assert flushed.json()["flushed_clicks"] == 2

    stats_after = (await client.get(f"/stats/{code}")).json()
    assert stats_after["db_clicks"] == 2
    assert stats_after["buffered_clicks"] == 0

    # Delete invalidates Redis cache
    deleted = await client.delete(f"/{code}")
    assert deleted.status_code == 204
    assert await redis_client.get(f"url:{code}") is None
    assert (await client.get(f"/{code}")).status_code == 404


async def test_expired_url_returns_410(client: AsyncClient) -> None:
    async with TestSessionFactory() as session:
        session.add(
            ShortURL(
                short_code="expired1",
                target_url="https://example.com/old",
                expires_at=datetime.now(UTC) - timedelta(seconds=5),
            )
        )
        await session.commit()

    res = await client.get("/expired1")
    assert res.status_code == 410


async def test_rate_limiter_returns_429_with_retry_after(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_REQUESTS", 2)
    headers = {"X-API-Key": "client-1"}

    assert (
        await client.post("/shorten", json={"target_url": "https://example.com/1"}, headers=headers)
    ).status_code == 201
    assert (
        await client.post("/shorten", json={"target_url": "https://example.com/2"}, headers=headers)
    ).status_code == 201

    limited = await client.post(
        "/shorten", json={"target_url": "https://example.com/3"}, headers=headers
    )
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
