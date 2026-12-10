from datetime import datetime
from pydantic import BaseModel, Field
from lifestyle_intelligence.models import GoalStatus, RunStatus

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
