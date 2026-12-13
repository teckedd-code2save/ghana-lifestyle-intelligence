from datetime import datetime, timezone

from sqlalchemy.orm import Session

from lifestyle_intelligence.models import (
    ExtractedClaim, GoalStatus, ResearchFinding, ResearchGoal, ResearchRun,
    ReviewStatus, RunStatus, SourceObservation,
)
from lifestyle_intelligence.researcher.tools import ResearchTool


class ResearchCoordinator:
    def __init__(self, tool: ResearchTool):
        self.tool = tool

    def execute(self, session: Session, run: ResearchRun, already_claimed: bool = False) -> ResearchRun:
        goal = session.get(ResearchGoal, run.goal_id)
        if goal is None:
            raise ValueError("Research goal no longer exists")
        run.status = RunStatus.running
        run.started_at = run.started_at or datetime.now(timezone.utc)
        goal.status = GoalStatus.running
        session.commit()
        try:
            findings = self.tool.research(goal.title, goal.description, goal.scope)
            for item in findings:
                finding = ResearchFinding(
                    run_id=run.id, subject=item.subject, finding_type=item.finding_type,
                    content=item.content, source_url=item.source_url, confidence=item.confidence,
                    review_status=ReviewStatus.needs_review.value,
                )
                session.add(finding)
                if item.source_url:
                    observation = SourceObservation(
                        source_url=item.source_url,
                        title=item.subject[:500],
                        source_type="webpage",
                        excerpt=item.content[:12000],
                        source_metadata={
                            "collector": self.tool.name,
                            "research_run_id": run.id,
                            "confidence": item.confidence,
                            "extracted_attributes": item.attributes,
                        },
                        observed_at=datetime.now(timezone.utc),
                    )
                    session.add(observation)
                    session.flush()
                    session.add(ExtractedClaim(
                        observation_id=observation.id,
                        subject=item.subject[:300],
                        claim_type=item.finding_type[:100],
                        value={
                            "text": item.content,
                            "extracted_attributes": item.attributes,
                            "source_url": item.source_url,
                            "research_run_id": run.id,
                        },
                        confidence=item.confidence,
                        review_status=ReviewStatus.needs_review,
                    ))
            run.progress = 100
            run.summary = f"Collected {len(findings)} source-backed result(s); claims require review. {len(getattr(self.tool, 'errors', []))} discovery or page requests failed."
            run.status = RunStatus.completed
            goal.status = GoalStatus.completed
        except Exception as exc:
            run.status = RunStatus.failed
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            goal.status = GoalStatus.failed
        finally:
            run.finished_at = datetime.now(timezone.utc)
            session.commit()
        return run
