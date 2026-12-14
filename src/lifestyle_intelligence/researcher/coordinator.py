from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from lifestyle_intelligence.models import (
    ExtractedClaim,
    GoalStatus,
    ResearchFinding,
    ResearchGoal,
    ResearchRun,
    ReviewStatus,
    RunStatus,
    SourceObservation,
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
        run.started_at = run.started_at or datetime.now(UTC)
        goal.status = GoalStatus.running
        session.commit()
        try:
            scope = dict(goal.scope)
            scope.pop("_provider", None)
            scope["_multi_provider"] = True
            if not scope.get("source_urls"):
                from lifestyle_intelligence.models import KnowledgeEntity
                area = str(scope.get("area") or "Ghana").casefold()
                seeds = []
                for entity in session.scalars(select(KnowledgeEntity).where(KnowledgeEntity.status == "active").order_by(KnowledgeEntity.entity_type, KnowledgeEntity.canonical_name)):
                    location = " ".join(str(v) for v in entity.location.values()).casefold()
                    if area not in location and area != "ghana":
                        continue
                    seeds.extend(entity.attributes.get("sources", []))
                scope["source_urls"] = list(dict.fromkeys(seeds))[:12]
            findings = self.tool.research(goal.title, goal.description, scope)
            created = 0
            seen = set()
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
                        observed_at=datetime.now(UTC),
                    )
                    session.add(observation)
                    session.flush()
                    # Keep every observation, but identical pages do not undo a decision.
                    def signature(text, attributes):
                        return (text.split("Extracted text: ")[-1].strip(),
                                {k:v for k,v in attributes.items() if k not in {"research_query","provider","language","map_url"}})
                    key = (item.source_url.rstrip("/"), item.content)
                    prior = session.scalars(select(ExtractedClaim).join(ExtractedClaim.observation)
                        .where(SourceObservation.source_url == item.source_url,
                               ExtractedClaim.claim_type == item.finding_type)
                        .order_by(ExtractedClaim.created_at.desc()).limit(1)).first()
                    if key in seen or (prior and signature(prior.value.get("text",""),prior.value.get("extracted_attributes",{})) == signature(item.content,item.attributes)):
                        continue
                    seen.add(key)
                    created += 1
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
            errors = getattr(self.tool, "errors", [])
            if errors:
                session.add(ResearchFinding(run_id=run.id, subject="Research request failures",
                            finding_type="research_warning", content="\n".join(errors[:20]),
                            confidence=0.0, review_status=ReviewStatus.needs_review.value))
            providers = sorted({item.attributes.get("provider") for item in findings if item.attributes.get("provider")})
            run.progress = 100
            run.summary = f"Checked {len(findings)} pages. {created} new or changed findings for review. {len(getattr(self.tool, 'errors', []))} requests or discovery candidates need attention."
            if providers:
                run.summary += " Sources from " + ", ".join(providers) + "."
            run.status = RunStatus.completed
            goal.status = GoalStatus.completed
        except Exception as exc:
            run.status = RunStatus.failed
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            goal.status = GoalStatus.failed
        finally:
            run.finished_at = datetime.now(UTC)
            session.commit()
        return run
