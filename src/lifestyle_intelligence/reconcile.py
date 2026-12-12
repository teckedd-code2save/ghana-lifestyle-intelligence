"""Audit the configured collection against SQL. Optional repair uses the regular worker."""

import argparse
import json
from uuid import UUID

from sqlalchemy import select

from lifestyle_intelligence.db import SessionLocal
from lifestyle_intelligence.models import (
    ExtractedClaim,
    KnowledgeEntity,
    KnowledgeIndexJob,
    KnowledgeIndexJobStatus,
    KnowledgeIndexOperation,
    ReviewStatus,
)
from lifestyle_intelligence.semantic import MilvusVectorIndex


def audit(session, index, repair=False):
    expected = set(
        session.scalars(
            select(ExtractedClaim.id).where(ExtractedClaim.review_status == ReviewStatus.approved)
        )
    )
    expected.update(
        "entity:" + key
        for key in session.scalars(
            select(KnowledgeEntity.id).where(KnowledgeEntity.status == "active")
        )
    )
    actual = set(index.record_ids())
    missing, extra = expected - actual, actual - expected
    report = {
        "expected": len(expected),
        "actual": len(actual),
        "matched": len(expected & actual),
        "missing": len(missing),
        "extra": len(extra),
        "queued": 0,
        "unrecognized": 0,
    }
    if repair:
        pending = set(
            session.execute(
                select(KnowledgeIndexJob.record_type, KnowledgeIndexJob.claim_id).where(
                    KnowledgeIndexJob.status.in_(
                        [KnowledgeIndexJobStatus.queued, KnowledgeIndexJobStatus.running]
                    )
                )
            )
        )
        for key in sorted(missing | extra):
            kind = "entity" if key.startswith("entity:") else "claim"
            rid = key.removeprefix("entity:")
            try:
                if str(UUID(rid)) != rid:
                    raise ValueError
            except ValueError:
                report["unrecognized"] += 1
                continue
            if (kind, rid) in pending:
                continue
            operation = (
                KnowledgeIndexOperation.upsert if key in missing else KnowledgeIndexOperation.delete
            )
            session.add(KnowledgeIndexJob(record_type=kind, claim_id=rid, operation=operation))
            report["queued"] += 1
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repair",
        action="store_true",
        help="Enqueue differences for the configured dedicated collection",
    )
    args = parser.parse_args()
    with SessionLocal() as session:
        report = audit(session, MilvusVectorIndex(create=False), args.repair)
        if args.repair:
            session.commit()
        print(json.dumps(report, sort_keys=True))
        return int(bool(report["missing"] or report["extra"]))


if __name__ == "__main__":
    raise SystemExit(main())
