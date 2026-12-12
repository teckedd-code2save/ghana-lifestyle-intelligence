from datetime import datetime, timezone
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session, joinedload

from lifestyle_intelligence.db import get_session
from lifestyle_intelligence.models import (
    ExtractedClaim,
    KnowledgeIndexJob,
    KnowledgeIndexOperation,
    GoalStatus,
    ResearchFinding,
    ResearchGoal,
    ResearchRun,
    ReviewStatus,
    RunStatus,
    SourceObservation,
)
from lifestyle_intelligence.schemas import (
    ClaimReview,
    ExtractedClaimCreate,
    ExtractedClaimRead,
    FindingRead,
    GoalCreate,
    GoalRead,
    RunRead,
    SourceObservationCreate,
    SourceObservationRead,
)

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.get("/goals", response_model=list[GoalRead])
def list_goals(session: Session = Depends(get_session)):
    return list(session.scalars(select(ResearchGoal).order_by(ResearchGoal.created_at.desc())))


@router.post("/goals", response_model=GoalRead, status_code=201)
def create_goal(payload: GoalCreate, session: Session = Depends(get_session)):
    goal = ResearchGoal(**payload.model_dump())
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal


@router.get("/goals/{goal_id}/runs", response_model=list[RunRead])
def list_goal_runs(goal_id: str, session: Session = Depends(get_session)):
    if session.get(ResearchGoal, goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return list(session.scalars(
        select(ResearchRun)
        .where(ResearchRun.goal_id == goal_id)
        .order_by(ResearchRun.created_at.desc())
    ))


@router.post("/goals/{goal_id}/start", response_model=RunRead)
def start_goal(goal_id: str, session: Session = Depends(get_session)):
    goal = session.get(ResearchGoal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status in {GoalStatus.queued, GoalStatus.running}:
        raise HTTPException(status_code=409, detail="Goal already has active research")
    run = ResearchRun(goal_id=goal.id, status=RunStatus.queued)
    goal.status = GoalStatus.queued
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


@router.get("/runs/{run_id}", response_model=RunRead)
def get_run(run_id: str, session: Session = Depends(get_session)):
    run = session.get(ResearchRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/runs/{run_id}/findings", response_model=list[FindingRead])
def get_findings(run_id: str, session: Session = Depends(get_session)):
    if session.get(ResearchRun, run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return list(session.scalars(select(ResearchFinding).where(ResearchFinding.run_id == run_id)))


@router.post("/observations", response_model=SourceObservationRead, status_code=201)
def create_observation(payload: SourceObservationCreate, session: Session = Depends(get_session)):
    observation_data = payload.model_dump(exclude={"observed_at"})
    observation_data["source_url"] = str(payload.source_url)
    observation = SourceObservation(
        **observation_data,
        observed_at=payload.observed_at or datetime.now(timezone.utc),
    )
    session.add(observation)
    session.commit()
    session.refresh(observation)
    return observation


@router.post(
    "/observations/{observation_id}/claims",
    response_model=ExtractedClaimRead,
    status_code=201,
)
def create_claim(
    observation_id: str,
    payload: ExtractedClaimCreate,
    session: Session = Depends(get_session),
):
    observation = session.get(SourceObservation, observation_id)
    if observation is None:
        raise HTTPException(status_code=404, detail="Source observation not found")
    claim = ExtractedClaim(observation_id=observation_id, **payload.model_dump())
    session.add(claim)
    session.commit()
    session.refresh(claim)
    return {
        **{column.name: getattr(claim, column.name) for column in ExtractedClaim.__table__.columns},
        "source_url": observation.source_url,
        "observed_at": observation.observed_at,
    }


def _claim_response(claim: ExtractedClaim) -> dict:
    return {
        **{column.name: getattr(claim, column.name) for column in ExtractedClaim.__table__.columns},
        "source_url": claim.observation.source_url,
        "observed_at": claim.observation.observed_at,
    }


@router.get("/claims", response_model=list[ExtractedClaimRead])
def list_claims(
    review_status: ReviewStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    statement = select(ExtractedClaim).options(joinedload(ExtractedClaim.observation))
    if review_status is not None:
        statement = statement.where(ExtractedClaim.review_status == review_status)
    claims = session.scalars(
        statement.order_by(ExtractedClaim.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return [_claim_response(claim) for claim in claims]


@router.patch("/claims/{claim_id}/review", response_model=ExtractedClaimRead)
def review_claim(
    claim_id: str,
    payload: ClaimReview,
    session: Session = Depends(get_session),
):
    claim = session.scalar(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(ExtractedClaim.id == claim_id)
    )
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    claim.review_status = ReviewStatus(payload.status)
    claim.review_note = payload.note
    claim.reviewed_at = datetime.now(timezone.utc)
    operation = (
        KnowledgeIndexOperation.upsert
        if claim.review_status == ReviewStatus.approved
        else KnowledgeIndexOperation.delete
    )
    session.add(KnowledgeIndexJob(claim_id=claim.id, operation=operation))
    session.commit()
    session.refresh(claim)
    return _claim_response(claim)



@router.get("/knowledge/search", response_model=list[ExtractedClaimRead])
def search_approved_knowledge(
    q: str = Query(min_length=2, max_length=160),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    term = f"%{q.strip()}%"
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.review_status == ReviewStatus.approved,
            or_(
                ExtractedClaim.subject.ilike(term),
                cast(ExtractedClaim.value, String).ilike(term),
            ),
        )
        .order_by(ExtractedClaim.created_at.desc())
        .limit(limit)
    ).all()
    return [_claim_response(claim) for claim in claims]

@router.get("/knowledge/claims", response_model=list[ExtractedClaimRead])
def list_approved_knowledge(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(ExtractedClaim.review_status == ReviewStatus.approved)
        .order_by(ExtractedClaim.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_claim_response(claim) for claim in claims]


@router.get("/knowledge/semantic-search", response_model=list[ExtractedClaimRead])
def semantic_search_approved_knowledge(
    q: str = Query(min_length=2, max_length=500),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Search approved claims by meaning; PostgreSQL supplies the returned records."""
    from lifestyle_intelligence.semantic import build_semantic_service

    normalized_query = q.strip()
    if len(normalized_query) < 2:
        raise HTTPException(status_code=422, detail="Query must contain at least 2 non-space characters")
    try:
        claim_ids = build_semantic_service().search_ids(normalized_query, limit)
    except Exception as exc:
        logger.exception("Semantic knowledge search is unavailable")
        raise HTTPException(
            status_code=503,
            detail="Semantic search is unavailable. Check the embedding model and Milvus service.",
        ) from exc
    if not claim_ids:
        return []
    claims = session.scalars(
        select(ExtractedClaim)
        .options(joinedload(ExtractedClaim.observation))
        .where(
            ExtractedClaim.id.in_(claim_ids),
            ExtractedClaim.review_status == ReviewStatus.approved,
        )
    ).all()
    by_id = {claim.id: claim for claim in claims}
    return [_claim_response(by_id[claim_id]) for claim_id in claim_ids if claim_id in by_id]
