"""Canonical filters shared across keyword, structured and semantic retrieval."""

from dataclasses import dataclass
from datetime import datetime
import logging

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import aliased, joinedload

from lifestyle_intelligence.models import (
    EntityAlias,
    EntityClaimLink,
    ExtractedClaim,
    KnowledgeEntity,
    LifestyleEvent,
    Menu,
    MenuItem,
    MenuItemVariant,
    ReviewStatus,
)
from lifestyle_intelligence.schemas import EntityRead

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Filters:
    city: str | None
    area: str | None
    entity_type: str | None
    low: int | None
    high: int | None
    currency: str | None
    after: datetime | None
    before: datetime | None

    @property
    def dated(self):
        return self.after is not None or self.before is not None

    @property
    def priced(self):
        return self.low is not None or self.high is not None or bool(self.currency)

    def prices(self, model):
        if self.low is not None:
            yield model.price_minor >= self.low
        if self.high is not None:
            yield model.price_minor <= self.high
        if self.currency:
            yield func.upper(model.currency) == self.currency.upper()

    def places(self, model):
        for field, value in (("city", self.city), ("area", self.area)):
            if value:
                yield (
                    func.lower(func.trim(model.location[field].as_string()))
                    == value.strip().lower()
                )

    def candidates(self):
        entity = KnowledgeEntity
        base = [entity.status == "active"]
        if self.entity_type:
            base.append(entity.entity_type == self.entity_type)
        local = [*base, *self.places(entity)]
        items = (
            select(MenuItem, Menu, entity)
            .join(Menu, MenuItem.menu_id == Menu.id)
            .join(entity, Menu.entity_id == entity.id)
            .where(*local, *self.prices(MenuItem))
        )
        variants = (
            select(MenuItemVariant, MenuItem, Menu, entity)
            .join(MenuItem, MenuItemVariant.menu_item_id == MenuItem.id)
            .join(Menu, MenuItem.menu_id == Menu.id)
            .join(entity, Menu.entity_id == entity.id)
            .where(*local, *self.prices(MenuItemVariant))
        )
        venue = aliased(entity)
        event = LifestyleEvent
        events = (
            select(event, entity, venue)
            .join(entity, event.entity_id == entity.id)
            .outerjoin(venue, event.venue_entity_id == venue.id)
            .where(
                *base,
                *self.prices(event),
                or_(
                    and_(event.venue_entity_id.is_(None), *self.places(entity)),
                    and_(venue.status == "active", *self.places(venue)),
                ),
            )
        )
        if self.after:
            events = events.where(event.starts_at >= self.after)
        if self.before:
            events = events.where(event.starts_at <= self.before)
        entities = select(entity).where(*local)
        if self.dated or self.priced:
            matches = events.with_only_columns(event.entity_id)
            if not self.dated:
                matches = matches.union(
                    items.with_only_columns(Menu.entity_id),
                    variants.with_only_columns(Menu.entity_id),
                )
            entities = entities.where(entity.id.in_(matches))
        claims = (
            select(ExtractedClaim)
            .options(joinedload(ExtractedClaim.observation))
            .where(ExtractedClaim.review_status == ReviewStatus.approved)
        )
        if self.dated or self.priced:
            # A claim does not establish a structured ticket or menu price.
            claims = claims.where(False)
        elif self.city or self.area or self.entity_type:
            claims = claims.where(
                ExtractedClaim.id.in_(
                    select(EntityClaimLink.claim_id).where(
                        EntityClaimLink.entity_id.in_(entities.with_only_columns(entity.id))
                    )
                )
            )
        return claims, entities, items, variants, events


def search(session, query, normalized, filters, limit, claim_response):
    claims, entities, items, variants, events = filters.candidates()

    def pattern(value):
        return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"

    def contains(column, value=query):
        return column.ilike(pattern(value), escape="!")

    scores, sources, records = {}, {}, {}

    def add(kind, record_id, source, rank, record):
        key = (kind, record_id)
        if source in sources.setdefault(key, []):
            return
        scores[key] = scores.get(key, 0.0) + 1.0 / (60 + rank)
        sources[key].append(source)
        records[key] = record

    matching_claims = claims.where(
        or_(contains(ExtractedClaim.subject), contains(cast(ExtractedClaim.value, String)))
    ).order_by(ExtractedClaim.created_at.desc(), ExtractedClaim.id)
    for rank, claim in enumerate(session.scalars(matching_claims.limit(limit * 3)), 1):
        add("claim", claim.id, "keyword", rank, claim_response(claim))
    fields = [
        contains(KnowledgeEntity.canonical_name),
        contains(KnowledgeEntity.location["city"].as_string()),
        contains(KnowledgeEntity.location["area"].as_string()),
        contains(KnowledgeEntity.entity_type),
        contains(KnowledgeEntity.description),
        contains(cast(KnowledgeEntity.attributes, String)),
    ]
    if normalized:
        aliases = select(EntityAlias.entity_id).where(
            contains(EntityAlias.normalized_alias, normalized)
        )
        fields.extend(
            [contains(KnowledgeEntity.normalized_name, normalized), KnowledgeEntity.id.in_(aliases)]
        )
    matching_entities = entities.where(or_(*fields)).order_by(
        KnowledgeEntity.canonical_name, KnowledgeEntity.id
    )
    for rank, entity in enumerate(session.scalars(matching_entities.limit(limit * 3)), 1):
        add(
            "entity",
            entity.id,
            "keyword",
            rank,
            EntityRead.model_validate(entity).model_dump(mode="json"),
        )
    if not filters.dated:
        item_stmt = items.where(
            or_(
                contains(MenuItem.name), contains(MenuItem.description), contains(MenuItem.category)
            )
        ).order_by(MenuItem.name, MenuItem.id)
        for rank, (item, menu, entity) in enumerate(
            session.execute(item_stmt.limit(limit * 2)).all(), 1
        ):
            add(
                "menu_item",
                item.id,
                "structured",
                rank,
                {
                    "id": item.id,
                    "name": item.name,
                    "description": item.description,
                    "category": item.category,
                    "price_minor": item.price_minor,
                    "currency": item.currency,
                    "availability": item.availability,
                    "menu": {"id": menu.id, "title": menu.title, "status": menu.status},
                    "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
                    "observed_at": item.observed_at.isoformat(),
                },
            )
        variant_stmt = variants.where(
            or_(
                contains(MenuItemVariant.name),
                contains(MenuItem.name),
                contains(cast(MenuItemVariant.attributes, String)),
            )
        ).order_by(MenuItemVariant.name, MenuItemVariant.id)
        for rank, (variant, item, menu, entity) in enumerate(
            session.execute(variant_stmt.limit(limit * 2)).all(), 1
        ):
            add(
                "menu_variant",
                variant.id,
                "structured",
                rank,
                {
                    "id": variant.id,
                    "name": variant.name,
                    "price_minor": variant.price_minor,
                    "currency": variant.currency,
                    "availability": variant.availability,
                    "attributes": variant.attributes,
                    "menu_item": {"id": item.id, "name": item.name},
                    "menu": {"id": menu.id, "title": menu.title},
                    "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
                    "observed_at": variant.observed_at.isoformat(),
                },
            )
    event_stmt = events.where(
        or_(contains(LifestyleEvent.title), contains(LifestyleEvent.description))
    ).order_by(LifestyleEvent.starts_at, LifestyleEvent.id)
    for rank, (event, entity, venue) in enumerate(
        session.execute(event_stmt.limit(limit * 2)).all(), 1
    ):
        add(
            "event",
            event.id,
            "structured",
            rank,
            {
                "id": event.id,
                "title": event.title,
                "description": event.description,
                "starts_at": event.starts_at.isoformat() if event.starts_at else None,
                "ends_at": event.ends_at.isoformat() if event.ends_at else None,
                "price_minor": event.price_minor,
                "currency": event.currency,
                "status": event.status,
                "entity": EntityRead.model_validate(entity).model_dump(mode="json"),
                "venue": EntityRead.model_validate(venue).model_dump(mode="json")
                if venue
                else None,
                "venue_entity_id": event.venue_entity_id,
                "source_observation_id": event.source_observation_id,
            },
        )
    semantic_available = True
    try:
        from lifestyle_intelligence.semantic import build_semantic_service

        vector_ids = build_semantic_service().search_ids(query, limit * 5)
    except Exception:
        semantic_available = False
        vector_ids = []
        logger.exception("Semantic retrieval unavailable; using keyword and structured search")
    # Preserve the original mixed rank and let SQL errors surface independently.
    claim_ids = [x for x in vector_ids if not x.startswith("entity:")]
    entity_ids = [x.removeprefix("entity:") for x in vector_ids if x.startswith("entity:")]
    by_claim = (
        {x.id: x for x in session.scalars(claims.where(ExtractedClaim.id.in_(claim_ids)))}
        if claim_ids
        else {}
    )
    by_entity = (
        {x.id: x for x in session.scalars(entities.where(KnowledgeEntity.id.in_(entity_ids)))}
        if entity_ids
        else {}
    )
    for rank, rid in enumerate(vector_ids, 1):
        if rid.startswith("entity:"):
            entity = by_entity.get(rid.removeprefix("entity:"))
            if entity is not None:
                add(
                    "entity",
                    entity.id,
                    "semantic",
                    rank,
                    EntityRead.model_validate(entity).model_dump(mode="json"),
                )
        elif rid in by_claim:
            add("claim", rid, "semantic", rank, claim_response(by_claim[rid]))
    ordered = sorted(scores, key=lambda key: scores[key], reverse=True)[:limit]
    return {
        "query": query,
        "semantic_available": semantic_available,
        "results": [
            {
                "kind": kind,
                "id": rid,
                "retrieval_score": round(scores[(kind, rid)], 6),
                "retrieval_sources": sources[(kind, rid)],
                "record": records[(kind, rid)],
            }
            for kind, rid in ordered
        ],
    }
