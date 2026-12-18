import redis.asyncio as redis
from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.db import get_redis


async def rate_limit_shorten(
    request: Request,
    r: redis.Redis = Depends(get_redis),
) -> None:
    identity = request.headers.get("X-API-Key") or (
        request.client.host if request.client else "unknown"
    )
    key = f"rl:shorten:{identity}"
    count = await r.incr(key)
    if count == 1:
        await r.expire(key, settings.RATE_LIMIT_WINDOW_SECONDS)
    if count > settings.RATE_LIMIT_REQUESTS:
        ttl = await r.ttl(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(max(ttl, 1))},
        )
