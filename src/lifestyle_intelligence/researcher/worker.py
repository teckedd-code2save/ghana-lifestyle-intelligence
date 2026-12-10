"""Durable PostgreSQL-backed worker for queued research runs."""
from __future__ import annotations

import logging
import os
import time

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from lifestyle_intelligence.db import SessionLocal, init_db
from lifestyle_intelligence.models import ResearchRun, RunStatus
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
            if not process_one():
                time.sleep(poll_seconds)
        except Exception:
            logger.exception("Research worker iteration failed")
            time.sleep(poll_seconds)


if __name__ == "__main__":
    main()
