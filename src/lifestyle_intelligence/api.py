from datetime import datetime, timezone
import logging
import re
from difflib import SequenceMatcher
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload, aliased

from lifestyle_intelligence.db import get_session
from lifestyle_intelligence.models import (
    ExtractedClaim,
    KnowledgeIndexJob,
    KnowledgeIndexOperation, KnowledgeIndexJobStatus,
    GoalStatus,
    ResearchFinding,
    ResearchGoal,
    ResearchRun,
    ReviewStatus,
    RunStatus,
    SourceObservation,
    KnowledgeEntity, KnowledgeRelationship, EntityClaimLink, EntityAlias,
    Menu, MenuItem, MenuItemVariant, ContactPoint, BookingCapability, LifestyleEvent,
)
from lifestyle_intelligence.schemas import (
    ClaimReview,
    ExtractedClaimCreate,
    ExtractedClaimRead,
    FindingRead,
    GoalCreate,
    GoalRead,
    RunRead,
    SourceObservationCreate,
    SourceObservationRead,
    EntityCreate, EntityRead, EntityUpdate, RelationshipCreate, RelationshipRead,
    EntityClaimLinkCreate, MenuCreate, MenuItemCreate, ContactPointCreate,
    BookingCapabilityCreate, EventCreate, MenuItemVariantCreate,
    MenuUpdate, MenuItemUpdate, MenuItemVariantUpdate, ContactPointUpdate,
    BookingCapabilityUpdate, EventUpdate,
)

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.get("/goals", response_model=list[GoalRead])
def list_goals(session: Session = Depends(get_session)):
    return list(session.scalars(select(ResearchGoal).order_by(ResearchGoal.created_at.desc())))


@router.post("/goals", response_model=GoalRead, status_code=201)
def create_goal(payload: GoalCreate, session: Session = Depends(get_session)):
    goal = ResearchGoal(**payload.model_dump())
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


@router.get("/goals/{goal_id}/runs", response_model=list[RunRead])
def list_goal_runs(goal_id: str, session: Session = Depends(get_session)):
    if session.get(ResearchGoal, goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return list(session.scalars(
        select(ResearchRun)
        .where(ResearchRun.goal_id == goal_id)
        .order_by(ResearchRun.created_at.desc())
    ))


@router.post("/goals/{goal_id}/start", response_model=RunRead)
def start_goal(goal_id: str, session: Session = Depends(get_session)):
    goal = session.get(ResearchGoal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status in {GoalStatus.queued, GoalStatus.running}:
        raise HTTPException(status_code=409, detail="Goal already has active research")
    run = ResearchRun(goal_id=goal.id, status=RunStatus.queued)
    goal.status = GoalStatus.queued
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


@router.get("/runs/{run_id}", response_model=RunRead)
def get_run(run_id: str, session: Session = Depends(get_session)):
    run = session.get(ResearchRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/runs/{run_id}/findings", response_model=list[FindingRead])
def get_findings(run_id: str, session: Session = Depends(get_session)):
    if session.get(ResearchRun, run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return list(session.scalars(select(ResearchFinding).where(ResearchFinding.run_id == run_id)))


@router.post("/observations", response_model=SourceObservationRead, status_code=201)
def create_observation(payload: SourceObservationCreate, session: Session = Depends(get_session)):
    observation_data = payload.model_dump(exclude={"observed_at"})
    observation_data["source_url"] = str(payload.source_url)
    observation = SourceObservation(
        **observation_data,
        observed_at=payload.observed_at or datetime.now(timezone.utc),
    )
    session.add(observation)
    session.commit()
    session.refresh(observation)
    return observation


@router.post(
    "/observations/{observation_id}/claims",
    response_model=ExtractedClaimRead,
    status_code=201,
)
def create_claim(
    observation_id: str,
    payload: ExtractedClaimCreate,
    session: Session = Depends(get_session),
):
    observation = session.get(SourceObservation, observation_id)
    if observation is None:
        raise HTTPException(status_code=404, detail="Source observation not found")
    claim = ExtractedClaim(observation_id=observation_id, **payload.model_dump())
    session.add(claim)
    session.commit()
    session.refresh(claim)
    return {
        **{column.name: getattr(claim, column.name) for column in ExtractedClaim.__table__.columns},
        "source_url": observation.source_url,
        "observed_at": observation.observed_at,
    }


def _claim_response(claim: ExtractedClaim) -> dict:
    return {
        **{column.name: getattr(claim, column.name) for column in ExtractedClaim.__table__.columns},
        "source_url": claim.observation.source_url,
        "observed_at": claim.observation.observed_at,
    }


@router.get("/claims", response_model=list[ExtractedClaimRead])
def list_claims(
    review_status: ReviewStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    statement = select(ExtractedClaim).options(joinedload(ExtractedClaim.observation))
    if review_status is not None:
        statement = statement.where(ExtractedClaim.review_status == review_status)
    claims = session.scalars(
        statement.order_by(ExtractedClaim.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return [_claim_response(claim) for claim in claims]



@router.get("/claims/{claim_id}/entity-candidates")
def claim_entity_candidates(
    claim_id: str,
    limit: int = Query(default=5, ge=1, le=20),
    session: Session = Depends(get_session),
):
    """Suggest possible canonical entities for a claim; never link or merge automatically."""
    claim = session.get(ExtractedClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    linked_ids = session.scalars(select(EntityClaimLink.entity_id).where(
        EntityClaimLink.claim_id == claim_id
    )).all()
    candidates = session.scalars(select(KnowledgeEntity).where(
        KnowledgeEntity.status == "active",
        KnowledgeEntity.id.not_in(linked_ids) if linked_ids else True,
        KnowledgeEntity.entity_type.in_(["venue", "branch", "attraction", "organizer"]),
    )).all()
    aliases = session.scalars(select(EntityAlias).where(
        EntityAlias.entity_id.in_([item.id for item in candidates])
    )).all() if candidates else []
    aliases_by_entity: dict[str, list[str]] = {}
    for alias in aliases:
        aliases_by_entity.setdefault(alias.entity_id, []).append(alias.normalized_alias)
    extracted = claim.value.get("extracted_attributes", {}) if isinstance(claim.value, dict) else {}
    extracted = extracted if isinstance(extracted, dict) else {}
    extracted_location = extracted.get("location", {})
    extracted_location = extracted_location if isinstance(extracted_location, dict) else {}
    extracted_area = str(extracted.get("area") or extracted_location.get("area") or "").casefold()
    extracted_city = str(extracted.get("city") or extracted_location.get("city") or "").casefold()
    ranked = []
    for entity in candidates:
        name_score = SequenceMatcher(None, _normalize_entity_name(claim.subject), entity.normalized_name).ratio()
        alias_score = max(
            (SequenceMatcher(None, _normalize_entity_name(claim.subject), alias).ratio()
             for alias in aliases_by_entity.get(entity.id, [])),
            default=0.0,
        )
        name_score = max(name_score, alias_score)
        area_match = bool(extracted_area and extracted_area == str(entity.location.get("area", "")).casefold())
        city_match = bool(extracted_city and extracted_city == str(entity.location.get("city", "")).casefold())
        score = min(1.0, name_score * 0.8 + (0.12 if area_match else 0) + (0.08 if city_match else 0))
        if score >= 0.30:
            ranked.append({
                "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
                "match_score": round(score, 3),
                "reasons": [
                    reason for matched, reason in (
                        (name_score >= 0.55, "similar_name"),
                        (area_match, "same_area"),
                        (city_match, "same_city"),
                    ) if matched
                ],
            })
    ranked.sort(key=lambda item: item["match_score"], reverse=True)
    return ranked[:limit]


@router.patch("/claims/{claim_id}/review", response_model=ExtractedClaimRead)
def review_claim(
    claim_id: str,
    payload: ClaimReview,
    session: Session = Depends(get_session),
):
    claim = session.scalar(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(ExtractedClaim.id == claim_id)
    )
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    claim.review_status = ReviewStatus(payload.status)
    claim.review_note = payload.note
    claim.reviewed_at = datetime.now(timezone.utc)
    operation = (
        KnowledgeIndexOperation.upsert
        if claim.review_status == ReviewStatus.approved
        else KnowledgeIndexOperation.delete
    )
    session.add(KnowledgeIndexJob(claim_id=claim.id, operation=operation, record_type="claim"))
    linked_entity_ids = session.scalars(
        select(EntityClaimLink.entity_id).where(EntityClaimLink.claim_id == claim.id)
    ).all()
    for entity_id in linked_entity_ids:
        session.add(KnowledgeIndexJob(
            claim_id=entity_id,
            record_type="entity",
            operation=KnowledgeIndexOperation.upsert,
        ))
    session.commit()
    session.refresh(claim)
    return _claim_response(claim)



@router.get("/knowledge/search", response_model=list[ExtractedClaimRead])
def search_approved_knowledge(
    q: str = Query(min_length=2, max_length=160),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    term = f"%{q.strip()}%"
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.review_status == ReviewStatus.approved,
            or_(
                ExtractedClaim.subject.ilike(term),
                cast(ExtractedClaim.value, String).ilike(term),
            ),
        )
        .order_by(ExtractedClaim.created_at.desc())
        .limit(limit)
    ).all()
    return [_claim_response(claim) for claim in claims]

@router.get("/knowledge/claims", response_model=list[ExtractedClaimRead])
def list_approved_knowledge(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(ExtractedClaim.review_status == ReviewStatus.approved)
        .order_by(ExtractedClaim.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_claim_response(claim) for claim in claims]


@router.get("/knowledge/semantic-search", response_model=list[ExtractedClaimRead])
def semantic_search_approved_knowledge(
    q: str = Query(min_length=2, max_length=500),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Search approved claims by meaning; PostgreSQL supplies the returned records."""
    from lifestyle_intelligence.semantic import build_semantic_service

    normalized_query = q.strip()
    if len(normalized_query) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 non-space characters")
    try:
        claim_ids = [
            item for item in build_semantic_service().search_ids(normalized_query, limit * 3)
            if not item.startswith("entity:")
        ][:limit]
    except Exception as exc:
        logger.exception("Semantic knowledge search is unavailable")
        raise HTTPException(
            status_code=503,
            detail="Semantic search is unavailable. Check the embedding model and Milvus service.",
        ) from exc
    if not claim_ids:
        return []
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.id.in_(claim_ids),
            ExtractedClaim.review_status == ReviewStatus.approved,
        )
    ).all()
    by_id = {claim.id: claim for claim in claims}
    return [_claim_response(by_id[claim_id]) for claim_id in claim_ids if claim_id in by_id]



def _normalize_entity_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", normalized.casefold()).strip()


def _require_entity(session: Session, entity_id: str) -> KnowledgeEntity:
    entity = session.get(KnowledgeEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Knowledge entity not found")
    return entity


def _require_observation(session: Session, observation_id: str | None) -> None:
    if observation_id and session.get(SourceObservation, observation_id) is None:
        raise HTTPException(status_code=404, detail="Source observation not found")


def _queue_entity_index(session: Session, entity_id: str) -> None:
    session.add(KnowledgeIndexJob(
        claim_id=entity_id,
        record_type="entity",
        operation=KnowledgeIndexOperation.upsert,
    ))


@router.post("/entities", response_model=EntityRead, status_code=201)
def create_entity(payload: EntityCreate, session: Session = Depends(get_session)):
    if payload.parent_id:
        _require_entity(session, payload.parent_id)
    normalized = _normalize_entity_name(payload.canonical_name)
    if not normalized:
        raise HTTPException(status_code=422, detail="Entity name has no searchable characters")
    existing = session.scalar(
        select(KnowledgeEntity).where(
            KnowledgeEntity.entity_type == payload.entity_type,
            KnowledgeEntity.normalized_name == normalized,
            KnowledgeEntity.parent_id == payload.parent_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail={"message": "Possible duplicate entity", "entity_id": existing.id})
    entity = KnowledgeEntity(**payload.model_dump(), normalized_name=normalized)
    session.add(entity)
    session.flush()
    _queue_entity_index(session, entity.id)
    session.commit()
    session.refresh(entity)
    return entity


@router.get("/entities", response_model=list[EntityRead])
def list_entities(
    entity_type: str | None = None,
    q: str | None = Query(default=None, max_length=160),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    statement = select(KnowledgeEntity).where(KnowledgeEntity.status == "active")
    if entity_type:
        statement = statement.where(KnowledgeEntity.entity_type == entity_type)
    if q and q.strip():
        normalized = _normalize_entity_name(q)
        alias_entity_ids = select(EntityAlias.entity_id).where(
            EntityAlias.normalized_alias.ilike(f"%{normalized}%")
        )
        statement = statement.where(or_(
            KnowledgeEntity.normalized_name.ilike(f"%{normalized}%"),
            KnowledgeEntity.id.in_(alias_entity_ids),
        ))
    return list(session.scalars(statement.order_by(KnowledgeEntity.canonical_name).limit(limit).offset(offset)))


@router.get("/entities/{entity_id}", response_model=EntityRead)
def get_entity(entity_id: str, session: Session = Depends(get_session)):
    return _require_entity(session, entity_id)

@router.patch("/entities/{entity_id}", response_model=EntityRead)
def update_entity(entity_id: str, payload: EntityUpdate, session: Session = Depends(get_session)):
    entity = _require_entity(session, entity_id)
    changes = payload.model_dump(exclude_unset=True)
    if "canonical_name" in changes and changes["canonical_name"] is not None:
        normalized = _normalize_entity_name(changes["canonical_name"])
        if not normalized:
            raise HTTPException(status_code=422, detail="Entity name has no searchable characters")
        duplicate = session.scalar(select(KnowledgeEntity).where(
            KnowledgeEntity.id != entity_id,
            KnowledgeEntity.entity_type == entity.entity_type,
            KnowledgeEntity.normalized_name == normalized,
            KnowledgeEntity.parent_id == entity.parent_id,
        ))
        if duplicate:
            raise HTTPException(status_code=409, detail={
                "message": "Possible duplicate entity", "entity_id": duplicate.id
            })
        entity.normalized_name = normalized
    for key, value in changes.items():
        if key != "canonical_name" and value is not None:
            setattr(entity, key, value)
    entity.updated_at = datetime.now(timezone.utc)
    _queue_entity_index(session, entity.id)
    session.commit()
    session.refresh(entity)
    return entity


@router.get("/entities/{entity_id}/duplicate-candidates")
def entity_duplicate_candidates(
    entity_id: str,
    limit: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_session),
):
    entity = _require_entity(session, entity_id)
    candidates = session.scalars(select(KnowledgeEntity).where(
        KnowledgeEntity.id != entity_id,
        KnowledgeEntity.entity_type == entity.entity_type,
        KnowledgeEntity.status == "active",
    )).all()
    ranked = []
    for candidate in candidates:
        name_score = SequenceMatcher(
            None, entity.normalized_name, candidate.normalized_name
        ).ratio()
        if name_score < 0.55:
            continue
        same_area = bool(
            entity.location.get("area")
            and entity.location.get("area") == candidate.location.get("area")
        )
        same_city = bool(
            entity.location.get("city")
            and entity.location.get("city") == candidate.location.get("city")
        )
        ranked.append({
            "entity": EntityRead.model_validate(candidate).model_dump(mode="json"),
            "name_similarity": round(name_score, 3),
            "same_area": same_area,
            "same_city": same_city,
        })
    ranked.sort(
        key=lambda item: (
            item["same_area"], item["same_city"], item["name_similarity"]
        ),
        reverse=True,
    )
    return ranked[:limit]




@router.get("/entities/{entity_id}/graph")
def get_entity_graph(entity_id: str, session: Session = Depends(get_session)):
    entity = _require_entity(session, entity_id)
    relationships = session.scalars(
        select(KnowledgeRelationship).where(
            or_(
                KnowledgeRelationship.source_entity_id == entity_id,
                KnowledgeRelationship.target_entity_id == entity_id,
            )
        )
    ).all()
    menus = session.scalars(select(Menu).where(Menu.entity_id == entity_id)).all()
    contacts = session.scalars(select(ContactPoint).where(ContactPoint.entity_id == entity_id)).all()
    bookings = session.scalars(select(BookingCapability).where(BookingCapability.entity_id == entity_id)).all()
    events = session.scalars(select(LifestyleEvent).where(
        or_(LifestyleEvent.entity_id == entity_id, LifestyleEvent.venue_entity_id == entity_id)
    )).all()
    menu_ids = [menu.id for menu in menus]
    items = session.scalars(select(MenuItem).where(MenuItem.menu_id.in_(menu_ids))).all() if menu_ids else []
    item_ids = [item.id for item in items]
    variants = session.scalars(
        select(MenuItemVariant).where(MenuItemVariant.menu_item_id.in_(item_ids))
    ).all() if item_ids else []
    return {
        "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
        "relationships": [RelationshipRead.model_validate(item).model_dump(mode="json") for item in relationships],
        "menus": [
            {"id": menu.id, "title": menu.title, "currency": menu.currency, "status": menu.status,
             "items": [{"id": item.id, "name": item.name, "description": item.description,
                        "category": item.category, "price_minor": item.price_minor,
                        "currency": item.currency, "availability": item.availability,
                        "attributes": item.attributes, "observed_at": item.observed_at.isoformat(),
                        "variants": [{"id": variant.id, "name": variant.name,
                                      "price_minor": variant.price_minor, "currency": variant.currency,
                                      "availability": variant.availability,
                                      "attributes": variant.attributes,
                                      "observed_at": variant.observed_at.isoformat()}
                                     for variant in variants if variant.menu_item_id == item.id]}
                       for item in items if item.menu_id == menu.id]}
            for menu in menus
        ],
        "contacts": [{"id": item.id, "channel": item.channel, "value": item.value,
                      "label": item.label, "is_primary": item.is_primary,
                      "status": item.status, "observed_at": item.observed_at.isoformat()}
                     for item in contacts],
        "booking_capabilities": [{"id": item.id, "channel": item.channel,
                                  "booking_url": item.booking_url, "instructions": item.instructions,
                                  "status": item.capability_status, "observed_at": item.observed_at.isoformat()}
                                 for item in bookings],
        "events": [{"id": item.id, "title": item.title, "description": item.description,
                    "starts_at": item.starts_at.isoformat() if item.starts_at else None,
                    "ends_at": item.ends_at.isoformat() if item.ends_at else None,
                    "price_minor": item.price_minor, "currency": item.currency,
                    "status": item.status}
                   for item in events],
    }


@router.post("/relationships", response_model=RelationshipRead, status_code=201)
def create_relationship(payload: RelationshipCreate, session: Session = Depends(get_session)):
    _require_entity(session, payload.source_entity_id)
    _require_entity(session, payload.target_entity_id)
    if payload.source_entity_id == payload.target_entity_id:
        raise HTTPException(status_code=422, detail="An entity cannot relate to itself")
    _require_observation(session, payload.source_observation_id)
    relation = KnowledgeRelationship(**payload.model_dump())
    session.add(relation)
    _queue_entity_index(session, payload.source_entity_id)
    _queue_entity_index(session, payload.target_entity_id)
    try:
        session.commit()
    except Exception:
        session.rollback()
        existing = session.scalar(select(KnowledgeRelationship).where(
            KnowledgeRelationship.source_entity_id == payload.source_entity_id,
            KnowledgeRelationship.target_entity_id == payload.target_entity_id,
            KnowledgeRelationship.relation_type == payload.relation_type,
        ))
        if existing:
            return existing
        raise
    session.refresh(relation)
    return relation


@router.post("/entities/{entity_id}/claims", status_code=201)
def link_claim_to_entity(entity_id: str, payload: EntityClaimLinkCreate, session: Session = Depends(get_session)):
    _require_entity(session, entity_id)
    if entity_id != payload.entity_id:
        raise HTTPException(status_code=422, detail="Entity ID in path and body must match")
    claim = session.get(ExtractedClaim, payload.claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    link = EntityClaimLink(entity_id=entity_id, claim_id=payload.claim_id)
    session.add(link)
    _queue_entity_index(session, entity_id)
    try:
        session.commit()
    except Exception:
        session.rollback()
        existing = session.scalar(select(EntityClaimLink).where(
            EntityClaimLink.entity_id == entity_id, EntityClaimLink.claim_id == payload.claim_id
        ))
        if existing:
            return {"id": existing.id, "entity_id": entity_id, "claim_id": payload.claim_id}
        raise
    session.refresh(link)
    return {"id": link.id, "entity_id": link.entity_id, "claim_id": link.claim_id}


@router.post("/entities/{entity_id}/menus", status_code=201)
def create_menu(entity_id: str, payload: MenuCreate, session: Session = Depends(get_session)):
    _require_entity(session, entity_id)
    if entity_id != payload.entity_id:
        raise HTTPException(status_code=422, detail="Entity ID in path and body must match")
    _require_observation(session, payload.source_observation_id)
    menu = Menu(**payload.model_dump())
    session.add(menu)
    _queue_entity_index(session, entity_id)
    session.commit()
    session.refresh(menu)
    return {"id": menu.id, "entity_id": menu.entity_id, "title": menu.title, "currency": menu.currency,
            "status": menu.status, "source_observation_id": menu.source_observation_id}


@router.post("/menus/{menu_id}/items", status_code=201)
def create_menu_item(menu_id: str, payload: MenuItemCreate, session: Session = Depends(get_session)):
    menu = session.get(Menu, menu_id)
    if menu is None:
        raise HTTPException(status_code=404, detail="Menu not found")
    _require_observation(session, payload.source_observation_id)
    item = MenuItem(menu_id=menu_id, **payload.model_dump())
    session.add(item)
    _queue_entity_index(session, menu.entity_id)
    session.commit()
    session.refresh(item)
    return {"id": item.id, "menu_id": item.menu_id, "name": item.name, "description": item.description,
            "category": item.category, "price_minor": item.price_minor, "currency": item.currency,
            "availability": item.availability, "attributes": item.attributes,
            "source_observation_id": item.source_observation_id, "observed_at": item.observed_at}



@router.post("/menu-items/{item_id}/variants", status_code=201)
def create_menu_item_variant(
    item_id: str,
    payload: MenuItemVariantCreate,
    session: Session = Depends(get_session),
):
    item = session.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Menu item not found")
    _require_observation(session, payload.source_observation_id)
    menu = session.get(Menu, item.menu_id)
    variant = MenuItemVariant(menu_item_id=item_id, **payload.model_dump())
    session.add(variant)
    if menu is not None:
        _queue_entity_index(session, menu.entity_id)
    session.commit()
    session.refresh(variant)
    return {
        "id": variant.id,
        "menu_item_id": variant.menu_item_id,
        "name": variant.name,
        "price_minor": variant.price_minor,
        "currency": variant.currency,
        "availability": variant.availability,
        "attributes": variant.attributes,
        "source_observation_id": variant.source_observation_id,
        "observed_at": variant.observed_at,
    }


@router.post("/entities/{entity_id}/contacts", status_code=201)
def create_contact(entity_id: str, payload: ContactPointCreate, session: Session = Depends(get_session)):
    _require_entity(session, entity_id)
    _require_observation(session, payload.source_observation_id)
    contact = ContactPoint(entity_id=entity_id, **payload.model_dump())
    session.add(contact)
    _queue_entity_index(session, entity_id)
    session.commit()
    session.refresh(contact)
    return {"id": contact.id, "entity_id": contact.entity_id, "channel": contact.channel,
            "value": contact.value, "label": contact.label, "is_primary": contact.is_primary,
            "status": contact.status, "observed_at": contact.observed_at}


@router.post("/entities/{entity_id}/booking-capabilities", status_code=201)
def create_booking_capability(entity_id: str, payload: BookingCapabilityCreate, session: Session = Depends(get_session)):
    _require_entity(session, entity_id)
    _require_observation(session, payload.source_observation_id)
    data = payload.model_dump()
    if data["booking_url"] is not None:
        data["booking_url"] = str(data["booking_url"])
    capability = BookingCapability(entity_id=entity_id, **data)
    session.add(capability)
    _queue_entity_index(session, entity_id)
    session.commit()
    session.refresh(capability)
    return {"id": capability.id, "entity_id": capability.entity_id, "channel": capability.channel,
            "booking_url": capability.booking_url, "instructions": capability.instructions,
            "capability_status": capability.capability_status, "observed_at": capability.observed_at}


@router.post("/entities/{entity_id}/events", status_code=201)
def create_event(entity_id: str, payload: EventCreate, session: Session = Depends(get_session)):
    _require_entity(session, entity_id)
    if payload.venue_entity_id:
        _require_entity(session, payload.venue_entity_id)
    if payload.starts_at and payload.ends_at and payload.ends_at <= payload.starts_at:
        raise HTTPException(status_code=422, detail="Event end must be after event start")
    _require_observation(session, payload.source_observation_id)
    event = LifestyleEvent(entity_id=entity_id, **payload.model_dump())
    session.add(event)
    _queue_entity_index(session, entity_id)
    if payload.venue_entity_id and payload.venue_entity_id != entity_id:
        _queue_entity_index(session, payload.venue_entity_id)
    session.commit()
    session.refresh(event)
    return {"id": event.id, "entity_id": event.entity_id, "title": event.title,
            "venue_entity_id": event.venue_entity_id, "starts_at": event.starts_at,
            "ends_at": event.ends_at, "price_minor": event.price_minor,
            "currency": event.currency, "status": event.status}



@router.get("/knowledge/semantic-entities", response_model=list[EntityRead])
def semantic_entity_search(
    q: str = Query(min_length=2, max_length=500),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Retrieve canonical venues, branches, events and other entities by meaning."""
    from lifestyle_intelligence.semantic import build_semantic_service

    normalized_query = q.strip()
    if len(normalized_query) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 non-space characters")
    try:
        vector_ids = build_semantic_service().search_ids(normalized_query, limit * 3)
    except Exception as exc:
        logger.exception("Semantic entity search is unavailable")
        raise HTTPException(status_code=503, detail="Semantic search is unavailable") from exc
    entity_ids = [item.removeprefix("entity:") for item in vector_ids if item.startswith("entity:")]
    if not entity_ids:
        return []
    entities = session.scalars(
        select(KnowledgeEntity).where(
            KnowledgeEntity.id.in_(entity_ids),
            KnowledgeEntity.status == "active",
        )
    ).all()
    by_id = {entity.id: entity for entity in entities}
    return [by_id[item] for item in entity_ids if item in by_id][:limit]


@router.get("/knowledge/hybrid-search")
def hybrid_knowledge_search(
    q: str = Query(min_length=2, max_length=500),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Combine lexical and semantic rankings using reciprocal-rank fusion."""
    normalized_query = q.strip()
    if len(normalized_query) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 non-space characters")
    term = f"%{normalized_query}%"
    lexical = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.review_status == ReviewStatus.approved,
            or_(
                ExtractedClaim.subject.ilike(term),
                cast(ExtractedClaim.value, String).ilike(term),
            ),
        )
        .order_by(ExtractedClaim.created_at.desc())
        .limit(limit * 3)
    ).all()
    lexical_ids = [claim.id for claim in lexical]
    semantic_ids: list[str] = []
    semantic_available = True
    try:
        from lifestyle_intelligence.semantic import build_semantic_service
        semantic_ids = [
            item for item in build_semantic_service().search_ids(normalized_query, limit * 3)
            if not item.startswith("entity:")
        ]
    except Exception:
        semantic_available = False
        logger.exception("Semantic leg of hybrid search is unavailable; using keyword results")
    all_ids = list(dict.fromkeys(lexical_ids + semantic_ids))
    if not all_ids:
        return {"query": normalized_query, "semantic_available": semantic_available, "results": []}
    current_claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.id.in_(all_ids),
            ExtractedClaim.review_status == ReviewStatus.approved,
        )
    ).all()
    by_id = {claim.id: claim for claim in current_claims}
    scores: dict[str, float] = {}
    sources: dict[str, list[str]] = {}
    for rank, claim_id in enumerate(lexical_ids, start=1):
        scores[claim_id] = scores.get(claim_id, 0.0) + 1.0 / (60 + rank)
        sources.setdefault(claim_id, []).append("keyword")
    for rank, claim_id in enumerate(semantic_ids, start=1):
        scores[claim_id] = scores.get(claim_id, 0.0) + 1.0 / (60 + rank)
        sources.setdefault(claim_id, []).append("semantic")
    ordered = sorted(
        (claim_id for claim_id in scores if claim_id in by_id),
        key=lambda claim_id: scores[claim_id],
        reverse=True,
    )[:limit]
    return {
        "query": normalized_query,
        "semantic_available": semantic_available,
        "results": [
            {
                **_claim_response(by_id[claim_id]),
                "retrieval_score": scores[claim_id],
                "retrieval_sources": sources[claim_id],
            }
            for claim_id in ordered
        ],
    }

@router.get("/knowledge/index-status")
def semantic_index_status(session: Session = Depends(get_session)):
    counts = session.execute(
        select(KnowledgeIndexJob.status, func.count(KnowledgeIndexJob.id))
        .group_by(KnowledgeIndexJob.status)
    ).all()
    return {
        "jobs": {status.value: count for status, count in counts},
        "queued": sum(count for status, count in counts if status == KnowledgeIndexJobStatus.queued),
        "failed": sum(count for status, count in counts if status == KnowledgeIndexJobStatus.failed),
    }



@router.get("/knowledge/index-jobs")
def list_semantic_index_jobs(
    status: KnowledgeIndexJobStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
):
    statement = select(KnowledgeIndexJob)
    if status is not None:
        statement = statement.where(KnowledgeIndexJob.status == status)
    jobs = session.scalars(
        statement.order_by(KnowledgeIndexJob.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": job.id,
            "record_id": job.claim_id,
            "record_type": job.record_type,
            "operation": job.operation.value,
            "status": job.status.value,
            "attempts": job.attempts,
            "error": job.error,
            "created_at": job.created_at,
            "finished_at": job.finished_at,
        }
        for job in jobs
    ]


@router.post("/knowledge/index-jobs/{job_id}/retry")
def retry_semantic_index_job(job_id: str, session: Session = Depends(get_session)):
    job = session.get(KnowledgeIndexJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Index job not found")
    if job.status != KnowledgeIndexJobStatus.failed:
        raise HTTPException(status_code=409, detail="Only failed index jobs can be retried")
    job.status = KnowledgeIndexJobStatus.queued
    job.attempts = 0
    job.error = None
    job.finished_at = None
    session.commit()
    return {"id": job.id, "status": job.status.value}



@router.post("/entities/{source_id}/merge-into/{target_id}")
def merge_entities(source_id: str, target_id: str, session: Session = Depends(get_session)):
    """Merge a duplicate into a canonical entity while retaining the old identity as an alias."""
    source = _require_entity(session, source_id)
    target = _require_entity(session, target_id)
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="An entity cannot be merged into itself")
    if source.entity_type != target.entity_type:
        raise HTTPException(status_code=422, detail="Only entities of the same type can be merged")
    if source.status != "active" or target.status != "active":
        raise HTTPException(status_code=409, detail="Both entities must be active")
    ancestor = target
    while ancestor.parent_id:
        if ancestor.parent_id == source.id:
            raise HTTPException(status_code=409, detail="Merge would create a parent cycle")
        ancestor = session.get(KnowledgeEntity, ancestor.parent_id)
        if ancestor is None:
            break

    now = datetime.now(timezone.utc)
    alias_values = [source.canonical_name]
    aliases = session.scalars(select(EntityAlias).where(EntityAlias.entity_id == source.id)).all()
    alias_values.extend(alias.alias for alias in aliases)
    seen_normalized_aliases = set()
    for alias_value in dict.fromkeys(alias_values):
        normalized_alias = _normalize_entity_name(alias_value)
        if not normalized_alias or normalized_alias in seen_normalized_aliases:
            continue
        seen_normalized_aliases.add(normalized_alias)
        existing_alias = session.scalar(select(EntityAlias).where(
            EntityAlias.entity_id == target.id,
            EntityAlias.normalized_alias == normalized_alias,
        ))
        if not existing_alias and normalized_alias != target.normalized_name:
            session.add(EntityAlias(
                entity_id=target.id,
                alias=alias_value,
                normalized_alias=normalized_alias,
                source_entity_id=source.id,
            ))

    for alias in aliases:
        session.delete(alias)
    for child in session.scalars(select(KnowledgeEntity).where(KnowledgeEntity.parent_id == source.id)).all():
        child.parent_id = target.id
    for record in session.scalars(select(Menu).where(Menu.entity_id == source.id)).all():
        record.entity_id = target.id
    for record in session.scalars(select(ContactPoint).where(ContactPoint.entity_id == source.id)).all():
        record.entity_id = target.id
    for record in session.scalars(select(BookingCapability).where(BookingCapability.entity_id == source.id)).all():
        record.entity_id = target.id
    for record in session.scalars(select(LifestyleEvent).where(LifestyleEvent.entity_id == source.id)).all():
        record.entity_id = target.id
    for record in session.scalars(select(LifestyleEvent).where(LifestyleEvent.venue_entity_id == source.id)).all():
        record.venue_entity_id = target.id

    links = session.scalars(select(EntityClaimLink).where(EntityClaimLink.entity_id == source.id)).all()
    for link in links:
        existing = session.scalar(select(EntityClaimLink).where(
            EntityClaimLink.entity_id == target.id,
            EntityClaimLink.claim_id == link.claim_id,
        ))
        if existing:
            session.delete(link)
        else:
            link.entity_id = target.id

    relationships = session.scalars(select(KnowledgeRelationship).where(
        or_(
            KnowledgeRelationship.source_entity_id == source.id,
            KnowledgeRelationship.target_entity_id == source.id,
        )
    )).all()
    moved_relations = []
    for relation in relationships:
        new_source = target.id if relation.source_entity_id == source.id else relation.source_entity_id
        new_target = target.id if relation.target_entity_id == source.id else relation.target_entity_id
        if new_source != new_target:
            moved_relations.append((new_source, new_target, relation.relation_type, relation.attributes,
                                    relation.source_observation_id))
        session.delete(relation)
    session.flush()
    for new_source, new_target, relation_type, attributes, observation_id in moved_relations:
        existing = session.scalar(select(KnowledgeRelationship).where(
            KnowledgeRelationship.source_entity_id == new_source,
            KnowledgeRelationship.target_entity_id == new_target,
            KnowledgeRelationship.relation_type == relation_type,
        ))
        if existing is None:
            session.add(KnowledgeRelationship(
                source_entity_id=new_source,
                target_entity_id=new_target,
                relation_type=relation_type,
                attributes=attributes,
                source_observation_id=observation_id,
            ))

    source.status = "merged"
    source.merged_into_id = target.id
    source.merged_at = now
    target.updated_at = now
    session.add(KnowledgeIndexJob(
        claim_id=source.id, record_type="entity", operation=KnowledgeIndexOperation.delete
    ))
    _queue_entity_index(session, target.id)
    session.commit()
    return {
        "merged_entity_id": source.id,
        "canonical_entity_id": target.id,
        "canonical_name": target.canonical_name,
        "preserved_aliases": alias_values,
        "status": "merged",
    }





@router.get("/knowledge/places")
def search_places(
    q: str | None = Query(default=None, max_length=160),
    entity_type: str | None = None,
    city: str | None = Query(default=None, max_length=100),
    area: str | None = Query(default=None, max_length=100),
    min_price_minor: int | None = Query(default=None, ge=0),
    max_price_minor: int | None = Query(default=None, ge=0),
    currency: str = Query(default="GHS", min_length=3, max_length=3),
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Structured venue discovery with location and listed-menu-price filters."""
    if min_price_minor is not None and max_price_minor is not None and min_price_minor > max_price_minor:
        raise HTTPException(status_code=422, detail="Minimum price cannot exceed maximum price")
    statement = select(KnowledgeEntity).where(
        KnowledgeEntity.status == "active",
        KnowledgeEntity.entity_type.in_([entity_type] if entity_type else ["venue", "branch"]),
    )
    if q and q.strip():
        term = f"%{_normalize_entity_name(q)}%"
        alias_ids = select(EntityAlias.entity_id).where(
            EntityAlias.normalized_alias.ilike(term)
        )
        statement = statement.where(or_(
            KnowledgeEntity.normalized_name.ilike(term),
            KnowledgeEntity.id.in_(alias_ids),
            KnowledgeEntity.description.ilike(f"%{q.strip()}%"),
            cast(KnowledgeEntity.attributes, String).ilike(f"%{q.strip()}%"),
        ))
    if city:
        statement = statement.where(cast(KnowledgeEntity.location, String).ilike(f"%{city}%"))
    if area:
        statement = statement.where(cast(KnowledgeEntity.location, String).ilike(f"%{area}%"))
    entities = session.scalars(statement.order_by(KnowledgeEntity.canonical_name).limit(limit * 3)).all()
    if min_price_minor is None and max_price_minor is None:
        return [
            {"entity": EntityRead.model_validate(entity).model_dump(mode="json"),
             "listed_menu_items": []}
            for entity in entities[:limit]
        ]
    entity_ids = [entity.id for entity in entities]
    if not entity_ids:
        return []
    rows = session.execute(
        select(Menu.entity_id, Menu.title, Menu.status, MenuItem)
        .join(MenuItem, MenuItem.menu_id == Menu.id)
        .where(
            Menu.entity_id.in_(entity_ids),
            MenuItem.currency == currency,
            MenuItem.price_minor.is_not(None),
            MenuItem.price_minor >= (min_price_minor if min_price_minor is not None else 0),
            MenuItem.price_minor <= (max_price_minor if max_price_minor is not None else 2_147_483_647),
        )
    ).all()
    by_entity: dict[str, list[dict]] = {}
    for entity_id, menu_title, menu_status, item in rows:
        by_entity.setdefault(entity_id, []).append({
            "menu_title": menu_title,
            "menu_status": menu_status,
            "name": item.name,
            "price_minor": item.price_minor,
            "currency": item.currency,
            "availability": item.availability,
            "observed_at": item.observed_at.isoformat(),
            "source_observation_id": item.source_observation_id,
        })
    return [
        {"entity": EntityRead.model_validate(entity).model_dump(mode="json"),
         "listed_menu_items": by_entity[entity.id]}
        for entity in entities if entity.id in by_entity
    ][:limit]


@router.get("/knowledge/events")
def search_events(
    city: str | None = Query(default=None, max_length=100),
    area: str | None = Query(default=None, max_length=100),
    starts_after: datetime | None = None,
    starts_before: datetime | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_session),
):
    venue_entity = aliased(KnowledgeEntity)
    statement = (
        select(LifestyleEvent, KnowledgeEntity, venue_entity)
        .join(KnowledgeEntity, LifestyleEvent.entity_id == KnowledgeEntity.id)
        .outerjoin(venue_entity, LifestyleEvent.venue_entity_id == venue_entity.id)
        .where(KnowledgeEntity.status == "active")
    )
    if starts_after:
        statement = statement.where(LifestyleEvent.starts_at >= starts_after)
    if starts_before:
        statement = statement.where(LifestyleEvent.starts_at <= starts_before)
    if city:
        statement = statement.where(func.coalesce(cast(venue_entity.location, String), cast(KnowledgeEntity.location, String)).ilike(f"%{city}%"))
    if area:
        statement = statement.where(func.coalesce(cast(venue_entity.location, String), cast(KnowledgeEntity.location, String)).ilike(f"%{area}%"))
    rows = session.execute(statement.order_by(LifestyleEvent.starts_at).limit(limit)).all()
    return [
        {
            "id": event.id,
            "title": event.title,
            "description": event.description,
            "starts_at": event.starts_at,
            "ends_at": event.ends_at,
            "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
            "venue": EntityRead.model_validate(venue).model_dump(mode="json") if venue else None,
            "venue_entity_id": event.venue_entity_id,
            "price_minor": event.price_minor,
            "currency": event.currency,
            "status": event.status,
            "observed_at": event.observed_at,
            "source_observation_id": event.source_observation_id,
        }
        for event, entity, venue in rows
    ]


@router.get("/sources/{observation_id}/freshness")
def source_freshness(observation_id: str, session: Session = Depends(get_session)):
    observation = session.get(SourceObservation, observation_id)
    if observation is None:
        raise HTTPException(status_code=404, detail="Source observation not found")
    claims = session.scalars(select(ExtractedClaim).where(
        ExtractedClaim.observation_id == observation_id
    )).all()
    menus = session.scalars(select(Menu).where(Menu.source_observation_id == observation_id)).all()
    items = session.scalars(select(MenuItem).where(
        MenuItem.source_observation_id == observation_id
    )).all()
    variants = session.scalars(select(MenuItemVariant).where(
        MenuItemVariant.source_observation_id == observation_id
    )).all()
    contacts = session.scalars(select(ContactPoint).where(
        ContactPoint.source_observation_id == observation_id
    )).all()
    bookings = session.scalars(select(BookingCapability).where(
        BookingCapability.source_observation_id == observation_id
    )).all()
    return {
        "source_url": observation.source_url,
        "observed_at": observation.observed_at,
        "captured_at": observation.captured_at,
        "content_hash": observation.content_hash,
        "claims": [{"id": item.id, "type": item.claim_type, "review_status": item.review_status.value}
                   for item in claims],
        "menus": [{"id": item.id, "title": item.title, "status": item.status} for item in menus],
        "menu_items": [{"id": item.id, "name": item.name, "observed_at": item.observed_at}
                       for item in items],
        "menu_item_variants": [{"id": item.id, "name": item.name, "price_minor": item.price_minor,
                                "currency": item.currency, "observed_at": item.observed_at}
                               for item in variants],
        "contacts": [{"id": item.id, "channel": item.channel, "status": item.status}
                     for item in contacts],
        "booking_capabilities": [{"id": item.id, "channel": item.channel,
                                  "status": item.capability_status} for item in bookings],
    }





@router.patch("/menus/{menu_id}")
def update_menu(menu_id: str, payload: MenuUpdate, session: Session = Depends(get_session)):
    menu = session.get(Menu, menu_id)
    if menu is None:
        raise HTTPException(status_code=404, detail="Menu not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    if changes.get("valid_from") and changes.get("valid_until") and changes["valid_until"] <= changes["valid_from"]:
        raise HTTPException(status_code=422, detail="Menu validity end must follow its start")
    for key, value in changes.items():
        setattr(menu, key, value)
    _queue_entity_index(session, menu.entity_id)
    session.commit()
    session.refresh(menu)
    return {"id": menu.id, "entity_id": menu.entity_id, "title": menu.title,
            "currency": menu.currency, "status": menu.status,
            "valid_from": menu.valid_from, "valid_until": menu.valid_until}


@router.patch("/menu-items/{item_id}")
def update_menu_item(item_id: str, payload: MenuItemUpdate, session: Session = Depends(get_session)):
    item = session.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Menu item not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    menu = session.get(Menu, item.menu_id)
    for key, value in changes.items():
        setattr(item, key, value)
    if menu:
        _queue_entity_index(session, menu.entity_id)
    session.commit()
    session.refresh(item)
    return {"id": item.id, "menu_id": item.menu_id, "name": item.name,
            "description": item.description, "category": item.category,
            "price_minor": item.price_minor, "currency": item.currency,
            "availability": item.availability, "attributes": item.attributes,
            "source_observation_id": item.source_observation_id, "observed_at": item.observed_at}


@router.patch("/menu-item-variants/{variant_id}")
def update_menu_item_variant(
    variant_id: str,
    payload: MenuItemVariantUpdate,
    session: Session = Depends(get_session),
):
    variant = session.get(MenuItemVariant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Menu item variant not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    item = session.get(MenuItem, variant.menu_item_id)
    menu = session.get(Menu, item.menu_id) if item else None
    for key, value in changes.items():
        setattr(variant, key, value)
    if menu:
        _queue_entity_index(session, menu.entity_id)
    session.commit()
    session.refresh(variant)
    return {"id": variant.id, "menu_item_id": variant.menu_item_id, "name": variant.name,
            "price_minor": variant.price_minor, "currency": variant.currency,
            "availability": variant.availability, "attributes": variant.attributes,
            "source_observation_id": variant.source_observation_id, "observed_at": variant.observed_at}


@router.patch("/contacts/{contact_id}")
def update_contact(contact_id: str, payload: ContactPointUpdate, session: Session = Depends(get_session)):
    contact = session.get(ContactPoint, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact point not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    for key, value in changes.items():
        setattr(contact, key, value)
    _queue_entity_index(session, contact.entity_id)
    session.commit()
    session.refresh(contact)
    return {"id": contact.id, "entity_id": contact.entity_id, "channel": contact.channel,
            "value": contact.value, "label": contact.label, "is_primary": contact.is_primary,
            "status": contact.status, "observed_at": contact.observed_at}


@router.patch("/booking-capabilities/{capability_id}")
def update_booking_capability(
    capability_id: str,
    payload: BookingCapabilityUpdate,
    session: Session = Depends(get_session),
):
    capability = session.get(BookingCapability, capability_id)
    if capability is None:
        raise HTTPException(status_code=404, detail="Booking capability not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    if "booking_url" in changes and changes["booking_url"] is not None:
        changes["booking_url"] = str(changes["booking_url"])
    for key, value in changes.items():
        setattr(capability, key, value)
    _queue_entity_index(session, capability.entity_id)
    session.commit()
    session.refresh(capability)
    return {"id": capability.id, "entity_id": capability.entity_id,
            "channel": capability.channel, "booking_url": capability.booking_url,
            "instructions": capability.instructions,
            "capability_status": capability.capability_status,
            "observed_at": capability.observed_at}


@router.patch("/events/{event_id}")
def update_event(event_id: str, payload: EventUpdate, session: Session = Depends(get_session)):
    event = session.get(LifestyleEvent, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    changes = payload.model_dump(exclude_unset=True)
    _require_observation(session, changes.get("source_observation_id"))
    if changes.get("venue_entity_id"):
        _require_entity(session, changes["venue_entity_id"])
    starts_at = changes.get("starts_at", event.starts_at)
    ends_at = changes.get("ends_at", event.ends_at)
    if starts_at and ends_at and ends_at <= starts_at:
        raise HTTPException(status_code=422, detail="Event end must be after event start")
    old_venue_id = event.venue_entity_id
    for key, value in changes.items():
        setattr(event, key, value)
    _queue_entity_index(session, event.entity_id)
    if event.venue_entity_id and event.venue_entity_id != event.entity_id:
        _queue_entity_index(session, event.venue_entity_id)
    if old_venue_id and old_venue_id != event.venue_entity_id:
        _queue_entity_index(session, old_venue_id)
    session.commit()
    session.refresh(event)
    return {"id": event.id, "entity_id": event.entity_id, "title": event.title,
            "venue_entity_id": event.venue_entity_id, "starts_at": event.starts_at,
            "ends_at": event.ends_at, "price_minor": event.price_minor,
            "currency": event.currency, "status": event.status}


