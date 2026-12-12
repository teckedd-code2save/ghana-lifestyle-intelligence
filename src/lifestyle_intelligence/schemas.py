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




class EntityCreate(BaseModel):
    entity_type: str = Field(min_length=2, max_length=40)
    canonical_name: str = Field(min_length=2, max_length=300)
    parent_id: str | None = None
    description: str = ""
    location: dict[str, Any] = Field(default_factory=dict)
    attributes: dict[str, Any] = Field(default_factory=dict)


class EntityRead(BaseModel):
    id: str
    entity_type: str
    canonical_name: str
    normalized_name: str
    parent_id: str | None
    merged_into_id: str | None
    merged_at: datetime | None
    description: str
    location: dict
    attributes: dict
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class RelationshipCreate(BaseModel):
    source_entity_id: str
    target_entity_id: str
    relation_type: str = Field(min_length=2, max_length=60)
    attributes: dict[str, Any] = Field(default_factory=dict)
    source_observation_id: str | None = None


class RelationshipRead(BaseModel):
    id: str
    source_entity_id: str
    target_entity_id: str
    relation_type: str
    attributes: dict
    source_observation_id: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class EntityClaimLinkCreate(BaseModel):
    entity_id: str
    claim_id: str


class MenuCreate(BaseModel):
    entity_id: str
    title: str = Field(min_length=1, max_length=240)
    currency: str = Field(default="GHS", min_length=3, max_length=3)
    source_observation_id: str | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    status: str = "unverified"


class MenuItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=240)
    description: str = ""
    category: str | None = None
    price_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="GHS", min_length=3, max_length=3)
    availability: str = "unknown"
    attributes: dict[str, Any] = Field(default_factory=dict)
    source_observation_id: str | None = None


class ContactPointCreate(BaseModel):
    channel: str = Field(min_length=2, max_length=30)
    value: str = Field(min_length=1, max_length=500)
    label: str = ""
    is_primary: bool = False
    source_observation_id: str | None = None
    status: str = "unverified"


class BookingCapabilityCreate(BaseModel):
    channel: str = Field(min_length=2, max_length=30)
    booking_url: HttpUrl | None = None
    instructions: str = ""
    capability_status: Literal[
        "discovered", "inspected", "preparable", "submitted", "confirmed"
    ] = "discovered"
    source_observation_id: str | None = None


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue_entity_id: str | None = None
    price_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="GHS", min_length=3, max_length=3)
    source_observation_id: str | None = None
    status: str = "unverified"



class EntityUpdate(BaseModel):
    canonical_name: str | None = Field(default=None, min_length=2, max_length=300)
    description: str | None = None
    location: dict[str, Any] | None = None
    attributes: dict[str, Any] | None = None
    status: Literal["active", "archived"] | None = None



class MenuItemVariantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    price_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="GHS", min_length=3, max_length=3)
    availability: str = "unknown"
    attributes: dict[str, Any] = Field(default_factory=dict)
    source_observation_id: str | None = None



class MenuUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    status: str | None = None
    source_observation_id: str | None = None


class MenuItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = None
    category: str | None = None
    price_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    availability: str | None = None
    attributes: dict[str, Any] | None = None
    source_observation_id: str | None = None


class MenuItemVariantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    price_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    availability: str | None = None
    attributes: dict[str, Any] | None = None
    source_observation_id: str | None = None


class ContactPointUpdate(BaseModel):
    channel: str | None = Field(default=None, min_length=2, max_length=30)
    value: str | None = Field(default=None, min_length=1, max_length=500)
    label: str | None = None
    is_primary: bool | None = None
    source_observation_id: str | None = None
    status: str | None = None


class BookingCapabilityUpdate(BaseModel):
    channel: str | None = Field(default=None, min_length=2, max_length=30)
    booking_url: HttpUrl | None = None
    instructions: str | None = None
    capability_status: Literal[
        "discovered", "inspected", "preparable", "submitted", "confirmed"
    ] | None = None
    source_observation_id: str | None = None


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue_entity_id: str | None = None
    price_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    source_observation_id: str | None = None
    status: str | None = None
