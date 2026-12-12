"""Queue all currently approved claims for idempotent semantic backfill.

Run with: python -m lifestyle_intelligence.semantic_reindex
"""
from sqlalchemy import select

from lifestyle_intelligence.db import SessionLocal, init_db
from lifestyle_intelligence.models import (
    ExtractedClaim,
    KnowledgeEntity,
    KnowledgeIndexJob,
    KnowledgeIndexJobStatus,
    KnowledgeIndexOperation,
    ReviewStatus,
)


def main() -> None:
    init_db()
    queued = 0
    with SessionLocal() as session:
        claims = session.scalars(
            select(ExtractedClaim).where(
                ExtractedClaim.review_status == ReviewStatus.approved
            )
        ).all()
        for claim in claims:
            session.add(
                KnowledgeIndexJob(
                    claim_id=claim.id,
                    record_type="claim",
                    operation=KnowledgeIndexOperation.upsert,
                    status=KnowledgeIndexJobStatus.queued,
                )
            )
            queued += 1
        entities = session.scalars(
            select(KnowledgeEntity).where(KnowledgeEntity.status == "active")
        ).all()
        for entity in entities:
            session.add(KnowledgeIndexJob(
                claim_id=entity.id,
                record_type="entity",
                operation=KnowledgeIndexOperation.upsert,
                status=KnowledgeIndexJobStatus.queued,
            ))
            queued += 1
        session.commit()
    print(f"Queued {queued} approved claims and active entities for semantic indexing.")


if __name__ == "__main__":
    main()
