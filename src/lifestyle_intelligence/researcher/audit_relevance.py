"""Exclude unrelated, unreviewed machine findings without deleting source history."""
import json
from sqlalchemy import select
from lifestyle_intelligence.db import SessionLocal
from lifestyle_intelligence.models import ExtractedClaim, KnowledgeEntity, ResearchRun, ResearchGoal, SourceObservation
from lifestyle_intelligence.researcher.live_web import relevant_source

def main():
    changed=[]
    with SessionLocal.begin() as session:
        known=[u for e in session.scalars(select(KnowledgeEntity).where(KnowledgeEntity.status=="active"))
               for u in e.attributes.get("sources",[])]
        for claim,source in session.execute(select(ExtractedClaim,SourceObservation).join(SourceObservation,ExtractedClaim.observation_id==SourceObservation.id)):
            if claim.review_status.value!="needs_review" or claim.reviewed_at or claim.value.get("research_excluded"):
                continue
            run_id=source.source_metadata.get("research_run_id")
            run=session.get(ResearchRun,run_id) if run_id else None
            goal=session.get(ResearchGoal,run.goal_id) if run else None
            if not goal or source.source_metadata.get("collector") not in {"duckduckgo_live","ghana_web"}:
                continue
            scope={**goal.scope,"source_urls":known}
            if not relevant_source(claim.subject, source.excerpt or "",source.source_url,goal.title,scope):
                claim.value={**claim.value,"research_excluded":True,"exclusion_reason":"Missing geographic and topical support"}
                source.source_metadata={**source.source_metadata,"research_excluded":True}
                changed.append(source.source_url)
    print(json.dumps({"excluded_unreviewed_candidates":len(changed),"urls":changed}))

if __name__=="__main__":
    main()
