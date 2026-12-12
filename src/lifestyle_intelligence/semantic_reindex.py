"""Queue all currently approved claims for idempotent semantic backfill.

Run with: python -m lifestyle_intelligence.semantic_reindex
"""
from sqlalchemy import select

from lifestyle_intelligence.db import SessionLocal, init_db
from lifestyle_intelligence.models import (
    ExtractedClaim,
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
                    operation=KnowledgeIndexOperation.upsert,
                    status=KnowledgeIndexJobStatus.queued,
                )
            )
            queued += 1
        session.commit()
    print(f"Queued {queued} approved claim(s) for semantic indexing.")


if __name__ == "__main__":
    main()
