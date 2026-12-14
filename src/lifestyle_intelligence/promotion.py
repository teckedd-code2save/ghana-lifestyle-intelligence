"""Turn a reviewed observation into canonical, source-linked knowledge."""
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import HTTPException
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from lifestyle_intelligence.models import (
    BookingCapability, EntityClaimLink, ExtractedClaim, KnowledgeEntity,
    KnowledgeIndexJob, KnowledgeIndexOperation, Menu, MenuItem, ReviewStatus,
)


class ReviewedItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=240)
    price_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="GHS", min_length=3, max_length=3)


class Promotion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    entity_id: str | None = None
    name: str = Field(min_length=2, max_length=300)
    entity_type: str = Field(min_length=2, max_length=40)
    city: str = Field(min_length=2, max_length=100)
    area: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2000)
    items: list[ReviewedItem] = Field(default_factory=list, max_length=50)


def promote(session: Session, claim_id: str, data: Promotion):
    from lifestyle_intelligence.api import _normalize_entity_name, _queue_entity_index
    claim = session.get(ExtractedClaim, claim_id, with_for_update=True)
    if not claim:
        raise HTTPException(404, "Evidence not found")
    observation = claim.observation
    attrs = claim.value.get("extracted_attributes", {})
    if not attrs.get("page_inspected") or not observation.source_url:
        raise HTTPException(422, "Inspect the original source before creating a listing")
    if session.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text
        session.execute(text("SELECT pg_advisory_xact_lock(92714262)"))
    normalized = _normalize_entity_name(data.name)
    entity = session.get(KnowledgeEntity, data.entity_id, with_for_update=True) if data.entity_id else None
    if data.entity_id and (not entity or entity.status != "active"):
        raise HTTPException(404, "Active place not found")
    if not entity:
        possible = session.scalars(select(KnowledgeEntity).where(
            KnowledgeEntity.normalized_name == normalized, KnowledgeEntity.status == "active"
        )).all()
        if possible:
            raise HTTPException(409, detail={"message": "Possible duplicate. Link to the existing place.",
                                             "entity_ids": [x.id for x in possible]})
        root = urlparse(observation.source_url)
        entity = KnowledgeEntity(canonical_name=data.name.strip(), normalized_name=normalized,
            entity_type=data.entity_type, description=data.description,
            location={"country":"Ghana", "city":data.city, "area":data.area},
            attributes={"sources":[observation.source_url], "source_date":observation.observed_at.date().isoformat(),
                        "review":"approved", "profile_claim_id":claim.id,
                        "site_root":f"{root.scheme}://{root.netloc}/"})
        session.add(entity)
        session.flush()
    if not session.scalar(select(EntityClaimLink).where(
        EntityClaimLink.entity_id == entity.id, EntityClaimLink.claim_id == claim.id
    )):
        session.add(EntityClaimLink(entity_id=entity.id, claim_id=claim.id))
    claim.review_status = ReviewStatus.approved
    claim.review_note = "Source reviewed and promoted to a place."
    claim.reviewed_at = datetime.now(timezone.utc)
    claim.value = {**claim.value, "research_excluded":False}
    session.add(KnowledgeIndexJob(claim_id=claim.id, record_type="claim",
                                  operation=KnowledgeIndexOperation.upsert))
    # Keep discovered links unverified. A URL is not proof that a reservation works.
    for link in attrs.get("booking_links", []):
        url=link.get("url","")
        parsed=urlparse(url)
        if parsed.scheme not in {"http","https"} or not parsed.hostname:
            continue
        exists=session.scalar(select(BookingCapability.id).where(
            BookingCapability.entity_id==entity.id, BookingCapability.booking_url==url))
        if not exists:
            session.add(BookingCapability(entity_id=entity.id,channel="website",
                booking_url=url,instructions=link.get("label","")[:500],
                capability_status="discovered",source_observation_id=observation.id))
    if data.items:
        menu=session.scalar(select(Menu).where(Menu.entity_id==entity.id,
                                               Menu.source_observation_id==observation.id))
        if not menu:
            menu=Menu(entity_id=entity.id,title="Reviewed menu",source_observation_id=observation.id,
                      status="unverified")
            session.add(menu)
            session.flush()
        saved = set()
        for item in data.items:
            key = item.name.casefold()
            if key in saved:
                continue
            saved.add(key)
            exists=session.scalar(select(MenuItem.id).where(MenuItem.menu_id==menu.id,
                                                            MenuItem.name==item.name))
            if exists:
                recorded = session.get(MenuItem, exists)
                recorded.price_minor = item.price_minor
                recorded.currency = item.currency.upper()
            else:
                session.add(MenuItem(menu_id=menu.id,name=item.name,price_minor=item.price_minor,
                    currency=item.currency.upper(),source_observation_id=observation.id,
                    observed_at=observation.observed_at, availability="unknown"))
    _queue_entity_index(session,entity.id)
    session.commit()
    return {"entity_id":entity.id,"claim_id":claim.id,"index":"queued"}
