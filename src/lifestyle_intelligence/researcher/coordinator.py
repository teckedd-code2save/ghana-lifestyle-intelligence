from datetime import datetime, timezone
from sqlalchemy.orm import Session
from lifestyle_intelligence.models import GoalStatus, ResearchFinding, ResearchGoal, ResearchRun, RunStatus
from lifestyle_intelligence.researcher.demo_tool import DemoResearchTool

class ResearchCoordinator:
    def __init__(self, tool=None):
        self.tool = tool or DemoResearchTool()

    def execute(self, session: Session, run: ResearchRun) -> ResearchRun:
        goal = session.get(ResearchGoal, run.goal_id)
        if goal is None:
            raise ValueError("Research goal no longer exists")
        run.status = RunStatus.running
        run.started_at = datetime.now(timezone.utc)
        goal.status = GoalStatus.running
        session.commit()
        try:
            findings = self.tool.research(goal.title, goal.description, goal.scope)
            for item in findings:
                session.add(ResearchFinding(
                    run_id=run.id, subject=item.subject, finding_type=item.finding_type,
                    content=item.content, source_url=item.source_url, confidence=item.confidence,
                    review_status="needs_review",
                ))
            run.progress = 100
            run.summary = f"Workflow completed; {len(findings)} finding(s) recorded."
            run.status = RunStatus.completed
            goal.status = GoalStatus.completed
        except Exception as exc:
            run.status = RunStatus.failed
            run.error = str(exc)
            goal.status = GoalStatus.failed
        finally:
            run.finished_at = datetime.now(timezone.utc)
            session.commit()
        return run
