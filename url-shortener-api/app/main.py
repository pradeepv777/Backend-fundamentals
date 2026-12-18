import secrets
import string
from datetime import UTC, datetime, timedelta

import redis.asyncio as redis
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db, get_redis
from app.models import ShortURL
from app.rate_limit import rate_limit_shorten
from app.schemas import ShortenRequest, ShortenResponse, StatsResponse

BASE62 = string.digits + string.ascii_letters

app = FastAPI(title="URL Shortener & Click Analytics API", version="0.1.0")


def _generate_code(length: int = 7) -> str:
    return "".join(secrets.choice(BASE62) for _ in range(length))


def _cache_ttl(expires_at: datetime | None) -> int | None:
    if expires_at is None:
        return settings.CACHE_TTL_SECONDS
    remaining = int((expires_at - datetime.now(UTC)).total_seconds())
    return remaining if remaining > 0 else None


@app.get("/health", tags=["health"])
async def health(
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    await r.ping()
    return {"status": "ok"}


@app.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_shorten)],
)
async def shorten_url(
    payload: ShortenRequest,
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> ShortenResponse:
    expires_at = (
        datetime.now(UTC) + timedelta(seconds=payload.ttl_seconds)
        if payload.ttl_seconds
        else None
    )
    target = str(payload.target_url)

    # Retry on random Base62 collision; fail fast on duplicate custom alias
    attempts = 1 if payload.custom_alias else 5
    for _ in range(attempts):
        code = payload.custom_alias or _generate_code()
        record = ShortURL(short_code=code, target_url=target, expires_at=expires_at)
        db.add(record)
        try:
            await db.commit()
            ttl = _cache_ttl(expires_at)
            if ttl:
                await r.setex(f"url:{code}", ttl, target)
            return ShortenResponse(short_code=code, target_url=target, expires_at=expires_at)
        except IntegrityError as exc:
            await db.rollback()
            if payload.custom_alias:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Custom alias already in use",
                ) from exc

    raise HTTPException(status_code=500, detail="Could not generate unique short code")


@app.post("/stats/flush")
async def flush_clicks(
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> dict[str, int]:
    """Flush buffered Redis click counters to PostgreSQL."""
    flushed = 0
    async for key in r.scan_iter(match="clicks:*"):
        code = key.removeprefix("clicks:")
        # GETDEL atomically reads and clears so concurrent INCRs are not lost
        raw = await r.getdel(key)
        count = int(raw or 0)
        if count > 0:
            await db.execute(
                update(ShortURL)
                .where(ShortURL.short_code == code)
                .values(clicks=ShortURL.clicks + count)
            )
            flushed += count
    await db.commit()
    return {"flushed_clicks": flushed}


@app.get("/stats/{short_code}", response_model=StatsResponse)
async def get_stats(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> StatsResponse:
    record = await db.scalar(select(ShortURL).where(ShortURL.short_code == short_code))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")
    buffered = int(await r.get(f"clicks:{short_code}") or 0)
    return StatsResponse(
        short_code=record.short_code,
        target_url=record.target_url,
        total_clicks=record.clicks + buffered,
        db_clicks=record.clicks,
        buffered_clicks=buffered,
        expires_at=record.expires_at,
        created_at=record.created_at,
    )


@app.get("/{short_code}")
async def redirect_url(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> RedirectResponse:
    cached = await r.get(f"url:{short_code}")
    if cached is not None:
        await r.incr(f"clicks:{short_code}")
        return RedirectResponse(url=cached, status_code=status.HTTP_302_FOUND)

    record = await db.scalar(select(ShortURL).where(ShortURL.short_code == short_code))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")

    if record.expires_at is not None and record.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Short URL expired")

    ttl = _cache_ttl(record.expires_at)
    if ttl:
        await r.setex(f"url:{short_code}", ttl, record.target_url)
    await r.incr(f"clicks:{short_code}")
    return RedirectResponse(url=record.target_url, status_code=status.HTTP_302_FOUND)


@app.delete("/{short_code}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_short_url(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    r: redis.Redis = Depends(get_redis),
) -> Response:
    record = await db.scalar(select(ShortURL).where(ShortURL.short_code == short_code))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")
    await db.delete(record)
    await db.commit()
    await r.delete(f"url:{short_code}", f"clicks:{short_code}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
