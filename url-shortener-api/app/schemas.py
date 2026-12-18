from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, Field


class ShortenRequest(BaseModel):
    target_url: AnyHttpUrl
    custom_alias: str | None = Field(
        default=None, min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$"
    )
    ttl_seconds: int | None = Field(default=None, ge=10, le=31_536_000)


class ShortenResponse(BaseModel):
    short_code: str
    target_url: str
    expires_at: datetime | None


class StatsResponse(BaseModel):
    short_code: str
    target_url: str
    total_clicks: int
    db_clicks: int
    buffered_clicks: int
    expires_at: datetime | None
    created_at: datetime
