"""Named knowledge coverage and source-backed operational findings."""
from urllib.parse import urlparse

from sqlalchemy import select

from lifestyle_intelligence.models import (
    BookingCapability,
    EntityClaimLink,
    ExtractedClaim,
    KnowledgeEntity,
    LifestyleEvent,
    Menu,
    MenuItem,
    SourceObservation,
)


def evidence(session, entity):
    linked = select(EntityClaimLink.claim_id).where(EntityClaimLink.entity_id == entity.id)
    domains = {urlparse(u).hostname for u in entity.attributes.get("sources", [])}
    rows = session.execute(
        select(ExtractedClaim, SourceObservation)
        .join(SourceObservation, ExtractedClaim.observation_id == SourceObservation.id)
        .order_by(SourceObservation.observed_at.desc())
    ).all()
    linked_ids = set(session.scalars(linked))
    results = []
    for claim, source in rows:
        if claim.review_status.value == "rejected":
            continue
        # A shared host alone cannot identify a venue on a multi-venue directory.
        same_site = urlparse(source.source_url).hostname in domains
        name_match = entity.canonical_name.casefold() in (claim.subject + " " + str(claim.value)).casefold()
        if claim.id not in linked_ids and not (same_site and name_match):
            continue
        attrs = claim.value.get("extracted_attributes", {})
        if not attrs:
            continue
        results.append({"claim_id": claim.id, "source_url": source.source_url,
                        "observed_at": source.observed_at.isoformat(),
                        "review": claim.review_status.value, "attributes": attrs,
                        "excerpt": source.excerpt or "", "linked": claim.id in linked_ids})
    return results


def catalogue(session):
    entities = list(session.scalars(select(KnowledgeEntity).where(KnowledgeEntity.status == "active")))
    by_id = {e.id: e for e in entities}
    groups = {}
    def add(kind, name, entity, **extra):
        groups.setdefault(kind, []).append({"name": name, "entity_id": entity.id,
                                           "place": entity.canonical_name, "location": entity.location,
                                           **extra})
    for entity in entities:
        add("categories", entity.entity_type, entity)
        if entity.entity_type != "restaurant":
            add("experiences", entity.canonical_name, entity, description=entity.description)
        for tag in entity.attributes.get("interests", []):
            if isinstance(tag, str):
                add("interests", tag, entity)
    menus = {m.id: m for m in session.scalars(select(Menu).where(Menu.entity_id.in_(by_id)))}
    sources = {s.id: s for s in session.scalars(select(SourceObservation))}
    for menu in menus.values():
        source = sources.get(menu.source_observation_id)
        add("menus", menu.title, by_id[menu.entity_id], status=menu.status,
            source_url=source.source_url if source else None)
    for item in session.scalars(select(MenuItem).where(MenuItem.menu_id.in_(menus))):
        menu = menus[item.menu_id]
        add("foods", item.name, by_id[menu.entity_id], price_minor=item.price_minor,
            currency=item.currency, category=item.category, availability=item.availability,
            menu_id=menu.id, observed_at=item.observed_at.isoformat())
    for event in session.scalars(select(LifestyleEvent).where(LifestyleEvent.entity_id.in_(by_id))):
        add("events", event.title, by_id[event.entity_id], status=event.status)
    for booking in session.scalars(select(BookingCapability).where(BookingCapability.entity_id.in_(by_id))):
        add("booking", booking.channel, by_id[booking.entity_id], url=booking.booking_url, status=booking.capability_status)
    # Keep extracted candidates separate from structured and reviewed catalogue rows.
    pending = []
    for claim, source in session.execute(select(ExtractedClaim, SourceObservation).join(
            SourceObservation, ExtractedClaim.observation_id == SourceObservation.id)):
        if claim.review_status.value == "rejected":
            continue
        attrs = claim.value.get("extracted_attributes", {})
        for key in ("menu_links", "booking_links", "experience_links", "listed_prices"):
            for value in attrs.get(key, []):
                pending.append({"kind": key, "subject": claim.subject, "review": claim.review_status.value,
                                "source_url": source.source_url, "observed_at": source.observed_at.isoformat(),
                                "claim_id": claim.id, "value": value})
    return {"groups": groups, "findings": pending, "empty": [x for x in
            ["categories","menus","foods","experiences","interests","events","booking"] if not groups.get(x)]}
