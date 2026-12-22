
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobCreateRequest(BaseModel):
    """Request to submit a background processing job."""

    job_type: str = Field(min_length=3, max_length=100)
    parameters: dict[str, Any] = Field(default_factory=dict)


class JobResponse(BaseModel):
    """Public representation of a background job."""

    job_id: str
    job_type: str
    status: JobStatus

    parameters: dict[str, Any]

    progress: int = Field(ge=0, le=100)
    progress_message: str | None = None

    result: dict[str, Any] | None = None
    error: str | None = None

    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class JobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int = Field(ge=0)
