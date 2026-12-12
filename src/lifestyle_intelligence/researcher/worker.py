"""Durable PostgreSQL-backed worker for queued research runs."""
from __future__ import annotations

import logging
import os
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from datetime import datetime, timezone

from lifestyle_intelligence.db import SessionLocal, init_db

from lifestyle_intelligence.models import (
    ExtractedClaim, EntityAlias, EntityClaimLink, KnowledgeEntity, KnowledgeIndexJob, KnowledgeIndexJobStatus,
    Menu, MenuItem, MenuItemVariant, ContactPoint, BookingCapability, LifestyleEvent, KnowledgeRelationship,
    ResearchRun, RunStatus, ReviewStatus,
)
from lifestyle_intelligence.researcher.coordinator import ResearchCoordinator
from lifestyle_intelligence.researcher.live_web import LiveWebResearchTool

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)


def claim_next_run(session: Session) -> ResearchRun | None:
    """Atomically claim one queued run; PostgreSQL workers use SKIP LOCKED."""
    statement = (
        select(ResearchRun)
        .where(ResearchRun.status == RunStatus.queued)
        .order_by(ResearchRun.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    run = session.scalar(statement)
    if run is None:
        return None
    run.status = RunStatus.running
    session.commit()
    session.refresh(run)
    return run



def process_one_index_job(service=None) -> bool:
    """Process one durable vector-index job without making Milvus a startup dependency."""
    with SessionLocal() as session:
        statement = (
            select(KnowledgeIndexJob)
            .where(KnowledgeIndexJob.status == KnowledgeIndexJobStatus.queued)
            .order_by(KnowledgeIndexJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        job = session.scalar(statement)
        if job is None:
            return False
        job.status = KnowledgeIndexJobStatus.running
        job.attempts += 1
        try:
            if service is None:
                from lifestyle_intelligence.semantic import build_semantic_service
                active_service = build_semantic_service()
            else:
                active_service = service
            # Serialize changes per record. A retry must project current state,
            # even if a later review has superseded the original operation.
            if session.get_bind().dialect.name == "postgresql":
                from sqlalchemy import text
                session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                    {"key": f"{job.record_type}:{job.claim_id}"},
                )
            if job.record_type == "entity":
                entity = session.get(KnowledgeEntity, job.claim_id)
                if entity is not None and entity.status == "active":
                    linked_claim_ids = session.scalars(
                        select(EntityClaimLink.claim_id).where(EntityClaimLink.entity_id == entity.id)
                    ).all()
                    linked_claims = session.scalars(
                        select(ExtractedClaim).where(
                            ExtractedClaim.id.in_(linked_claim_ids),
                            ExtractedClaim.review_status == ReviewStatus.approved,
                        )
                    ).all() if linked_claim_ids else []
                    aliases = session.scalars(
                        select(EntityAlias.alias).where(EntityAlias.entity_id == entity.id)
                    ).all()
                    menus = session.scalars(select(Menu).where(Menu.entity_id == entity.id)).all()
                    menu_ids = [menu.id for menu in menus]
                    menu_items = session.scalars(
                        select(MenuItem).where(MenuItem.menu_id.in_(menu_ids))
                    ).all() if menu_ids else []
                    menu_item_ids = [item.id for item in menu_items]
                    variants = session.scalars(
                        select(MenuItemVariant).where(MenuItemVariant.menu_item_id.in_(menu_item_ids))
                    ).all() if menu_item_ids else []
                    contacts = session.scalars(
                        select(ContactPoint).where(ContactPoint.entity_id == entity.id)
                    ).all()
                    bookings = session.scalars(
                        select(BookingCapability).where(BookingCapability.entity_id == entity.id)
                    ).all()
                    events = session.scalars(
                        select(LifestyleEvent).where(
                            (LifestyleEvent.entity_id == entity.id)
                            | (LifestyleEvent.venue_entity_id == entity.id)
                        )
                    ).all()
                    relationships = session.scalars(
                        select(KnowledgeRelationship).where(
                            (KnowledgeRelationship.source_entity_id == entity.id)
                            | (KnowledgeRelationship.target_entity_id == entity.id)
                        )
                    ).all()
                    related_texts = [
                        f"menu {menu.title} {menu.status}" for menu in menus
                    ] + [
                        " ".join(part for part in (
                            item.name, item.description, item.category or "", item.availability,
                            f"{item.price_minor} {item.currency}" if item.price_minor is not None else "",
                        ) if part)
                        for item in menu_items
                    ] + [
                        " ".join(part for part in (
                            variant.name,
                            f"{variant.price_minor} {variant.currency}" if variant.price_minor is not None else "",
                            variant.availability, str(variant.attributes),
                        ) if part)
                        for variant in variants
                    ] + [
                        f"contact {contact.channel} {contact.value} {contact.label} {contact.status}"
                        for contact in contacts
                    ] + [
                        f"booking {booking.channel} {booking.instructions} {booking.capability_status}"
                        for booking in bookings
                    ] + [
                        f"event {event.title} {event.description} {event.starts_at} {event.status}"
                        for event in events
                    ] + [
                        f"relationship {relation.relation_type} {relation.attributes}"
                        for relation in relationships
                    ]
                    active_service.index_entity(entity, linked_claims, aliases, related_texts)
                else:
                    active_service.remove_entity(job.claim_id)
            else:
                claim = session.get(ExtractedClaim, job.claim_id)
                if (
                    claim is not None
                    and claim.review_status == ReviewStatus.approved
                ):
                    active_service.index_claim(claim)
                else:
                    active_service.remove_claim(job.claim_id)
            job.status = KnowledgeIndexJobStatus.completed
            job.error = None
        except Exception as exc:
            job.error = f"{type(exc).__name__}: {exc}"[:2000]
            job.status = (
                KnowledgeIndexJobStatus.queued
                if job.attempts < 5
                else KnowledgeIndexJobStatus.failed
            )
            logger.exception("Semantic index job %s failed (attempt %s)", job.id, job.attempts)
        finally:
            job.finished_at = (
                datetime.now(timezone.utc)
                if job.status != KnowledgeIndexJobStatus.queued
                else None
            )
            session.commit()
        if job.status == KnowledgeIndexJobStatus.queued:
            time.sleep(min(2 ** job.attempts, 30))
        return True


def process_one(coordinator: ResearchCoordinator | None = None) -> bool:
    coordinator = coordinator or ResearchCoordinator(tool=LiveWebResearchTool())
    with SessionLocal() as session:
        run = claim_next_run(session)
        if run is None:
            return False
        logger.info("Starting research run %s", run.id)
        coordinator.execute(session, run, already_claimed=True)
        logger.info("Finished research run %s with status %s", run.id, run.status.value)
        return True


def main() -> None:
    init_db()
    poll_seconds = max(1, int(os.getenv("RESEARCH_POLL_SECONDS", "3")))
    while True:
        try:
            indexed = process_one_index_job()
            researched = process_one()
            if not indexed and not researched:
                time.sleep(poll_seconds)
        except Exception:
            logger.exception("Research worker iteration failed")
            time.sleep(poll_seconds)


if __name__ == "__main__":
    main()
