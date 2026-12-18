from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import JobStatus


class JobCreate(BaseModel):
    task_name: str = Field(min_length=1, max_length=120)
    simulate_failures: int = Field(default=0, ge=0, le=5)


class JobAccepted(BaseModel):
    job_id: UUID
    status: JobStatus


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_name: str
    status: JobStatus
    result: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class WebhookPayload(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=1, max_length=64)
    data: dict[str, Any] = Field(default_factory=dict)
