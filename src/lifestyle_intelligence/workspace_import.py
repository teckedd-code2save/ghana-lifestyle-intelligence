"""Import trusted owner exports from the private workspace, dry-run by default."""

import argparse
import json
import sys
from datetime import UTC, date, datetime
from uuid import UUID

from pydantic import HttpUrl
from sqlalchemy import select, text

from lifestyle_intelligence.api import _normalize_entity_name, _queue_entity_index
from lifestyle_intelligence.db import SessionLocal
from lifestyle_intelligence.models import (
    EntityClaimLink,
    ExtractedClaim,
    KnowledgeEntity,
    KnowledgeIndexJob,
    KnowledgeIndexOperation,
    ReviewStatus,
    SourceObservation,
)


def utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def transfer(session, payload):
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(92714262)"))
    decisions = {str(UUID(d["id"])): d for d in payload["decisions"]}
    changes = []
    for row in payload["places"]:
        attrs = row["attributes"]
        eid, cid = str(UUID(row["id"])), str(UUID(attrs["profile_claim_id"]))
        if cid not in decisions:
            continue
        d = decisions[cid]
        status = ReviewStatus(d["status"])
        when = datetime.fromisoformat(d["updated"])
        if not when.tzinfo or status.value != attrs["review"] or when > datetime.now(UTC):
            raise ValueError(f"Inconsistent decision for {eid}")
        place = session.get(KnowledgeEntity, eid, with_for_update=True)
        claim = session.get(ExtractedClaim, cid, with_for_update=True)
        if not place and not claim:
            if status != ReviewStatus.approved:
                continue
            if attrs.get("inventory"):
                raise ValueError("Import the dated Ghana inventory first")
            name = row["canonical_name"].strip()
            normalized = _normalize_entity_name(name)
            if not normalized or session.scalar(
                select(KnowledgeEntity.id).where(KnowledgeEntity.normalized_name == normalized)
            ):
                raise ValueError(f"Resolve possible duplicate {eid} before importing")
            url = HttpUrl(attrs["sources"][0])
            if url.scheme != "https" or url.username or url.password:
                raise ValueError("Expected a public HTTPS source")
            observed = datetime.combine(
                date.fromisoformat(attrs["source_date"]), datetime.min.time(), UTC
            )
            observation = SourceObservation(
                source_url=str(url),
                observed_at=observed,
                source_metadata={"collector": "private_workspace"},
            )
            place = KnowledgeEntity(
                id=eid,
                canonical_name=name,
                normalized_name=normalized,
                description=row["description"],
                entity_type=row["entity_type"],
                location=row["location"],
                attributes={
                    "sources": [str(url)],
                    "source_date": attrs["source_date"],
                    "profile_claim_id": cid,
                    "workspace_submission": True,
                },
            )
            claim = ExtractedClaim(
                id=cid,
                observation=observation,
                claim_type="place_profile",
                subject=name,
                value={
                    "description": place.description,
                    "location": place.location,
                    "sources": [str(url)],
                },
            )
            session.add_all([place, claim])
            session.flush()
            session.add(EntityClaimLink(entity_id=eid, claim_id=cid))
        if (
            not place
            or not claim
            or place.attributes.get("profile_claim_id") != cid
            or place.merged_into_id
            or place.canonical_name != row["canonical_name"]
            or place.description != row["description"]
            or place.location != row["location"]
            or place.attributes.get("sources") != attrs["sources"]
            or place.entity_type != row["entity_type"]
        ):
            raise ValueError(f"Resolve profile mismatch {eid} before importing")
        if claim.reviewed_at and utc(claim.reviewed_at) >= when:
            continue
        if claim.reviewed_at and not place.attributes.get("workspace_decision"):
            raise ValueError(f"Local review exists for {eid}")
        if place.attributes.get("workspace_decision") and utc(
            claim.reviewed_at
        ) != datetime.fromisoformat(place.attributes["workspace_decision"]):
            raise ValueError(f"Local review changed for {eid}")
        if place.status != "active" and not place.attributes.get("workspace_archived"):
            raise ValueError(f"Local archive exists for {eid}")
        hidden = status == ReviewStatus.rejected or (
            status == ReviewStatus.needs_review
            and bool(place.attributes.get("workspace_submission"))
        )
        place.status = "archived" if hidden else "active"
        place.attributes = {
            **place.attributes,
            "review": status.value,
            "workspace_decision": when.isoformat(),
            "workspace_archived": hidden,
        }
        claim.review_status = status
        claim.reviewed_at = when
        claim.review_note = "Imported owner decision from the private workspace."
        operation = (
            KnowledgeIndexOperation.upsert
            if status == ReviewStatus.approved
            else KnowledgeIndexOperation.delete
        )
        session.add(KnowledgeIndexJob(record_type="claim", claim_id=cid, operation=operation))
        _queue_entity_index(session, eid)
        changes.append({"id": eid, "name": place.canonical_name, "review": status.value})
        session.flush()
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as session:
        changes = transfer(session, json.load(sys.stdin))
        if args.apply:
            session.commit()
        else:
            session.rollback()
        print(json.dumps({"applied": args.apply, "changes": changes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
