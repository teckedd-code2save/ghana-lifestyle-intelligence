from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl

from lifestyle_intelligence.models import GoalStatus, ReviewStatus, RunStatus


class GoalCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    description: str = ""
    scope: dict = Field(default_factory=dict)
    target_schema: list[str] = Field(default_factory=list)


class GoalRead(BaseModel):
    id: str
    title: str
    description: str
    scope: dict
    target_schema: list
    status: GoalStatus
    created_at: datetime
    model_config = {"from_attributes": True}


class RunRead(BaseModel):
    id: str
    goal_id: str
    status: RunStatus
    progress: int
    summary: str
    error: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class FindingRead(BaseModel):
    id: str
    subject: str
    finding_type: str
    content: str
    source_url: str | None
    confidence: float
    review_status: str
    model_config = {"from_attributes": True}


class SourceObservationCreate(BaseModel):
    source_url: HttpUrl
    title: str | None = Field(default=None, max_length=500)
    source_type: str = Field(default="webpage", max_length=40)
    content_hash: str | None = Field(default=None, max_length=128)
    excerpt: str | None = None
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    observed_at: datetime | None = None


class SourceObservationRead(BaseModel):
    id: str
    source_url: str
    title: str | None
    source_type: str
    content_hash: str | None
    excerpt: str | None
    source_metadata: dict
    observed_at: datetime
    captured_at: datetime
    model_config = {"from_attributes": True}


class ExtractedClaimCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    claim_type: str = Field(min_length=1, max_length=100)
    value: dict[str, Any]
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class ClaimReview(BaseModel):
    status: Literal["approved", "rejected", "needs_review"]
    note: str | None = None


class ExtractedClaimRead(BaseModel):
    id: str
    observation_id: str
    subject: str
    claim_type: str
    value: dict
    confidence: float
    review_status: ReviewStatus
    review_note: str | None
    reviewed_at: datetime | None
    created_at: datetime
    source_url: str
    observed_at: datetime

