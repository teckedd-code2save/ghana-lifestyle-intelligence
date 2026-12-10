from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from lifestyle_intelligence.db import get_session
from lifestyle_intelligence.models import GoalStatus, ResearchGoal, ResearchRun, ResearchFinding
from lifestyle_intelligence.schemas import GoalCreate, GoalRead, RunRead, FindingRead
from lifestyle_intelligence.researcher.coordinator import ResearchCoordinator

router = APIRouter(prefix="/api")
coordinator = ResearchCoordinator()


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


@router.post("/goals/{goal_id}/start", response_model=RunRead, status_code=202)
def start_goal(goal_id: str, session: Session = Depends(get_session)):
    goal = session.get(ResearchGoal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status == GoalStatus.running:
        raise HTTPException(status_code=409, detail="Goal is already running")
    run = ResearchRun(goal_id=goal.id)
    session.add(run)
    session.commit()
    session.refresh(run)
    # Synchronous demo execution keeps this first vertical slice simple.
    # Move long-running provider calls to a durable worker queue in the next milestone.
    coordinator.execute(session, run)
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
