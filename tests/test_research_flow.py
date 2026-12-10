from uuid import uuid4

from fastapi.testclient import TestClient

from lifestyle_intelligence.db import SessionLocal
from lifestyle_intelligence.main import app
from lifestyle_intelligence.models import ResearchRun
from lifestyle_intelligence.researcher.coordinator import ResearchCoordinator
from lifestyle_intelligence.researcher.tools import Finding
from lifestyle_intelligence.researcher.worker import process_one


class FakeResearchTool:
    name = "test-provider"

    def research(self, goal_title, description, scope):
        return [Finding(
            subject="Example Accra restaurant",
            finding_type="web_research",
            content="Source page describes an Accra restaurant.",
            source_url="https://example.org/restaurant",
            confidence=0.4,
        )]


def test_goal_is_queued_then_worker_persists_source_and_claim():
    with TestClient(app) as client:
        created = client.post(
            "/api/goals",
            json={
                "title": f"Test restaurants {uuid4().hex[:8]}",
                "description": "Exercise queued live research execution",
                "scope": {"area": "Greater Accra", "topic": "restaurants"},
                "target_schema": ["source", "finding", "confidence"],
            },
        )
        assert created.status_code == 201
        goal = created.json()

        started = client.post(f"/api/goals/{goal['id']}/start")
        assert started.status_code == 200
        run = started.json()
        assert run["status"] == "queued"

        assert process_one(ResearchCoordinator(tool=FakeResearchTool())) is True

        run_response = client.get(f"/api/runs/{run['id']}")
        assert run_response.status_code == 200
        assert run_response.json()["status"] == "completed"

        findings = client.get(f"/api/runs/{run['id']}/findings").json()
        assert len(findings) == 1
        assert findings[0]["source_url"] == "https://example.org/restaurant"

        claims = client.get("/api/claims", params={"review_status": "needs_review"})
        assert any(c["subject"] == "Example Accra restaurant" for c in claims.json())
        assert client.get("/api/knowledge/claims").json() == []
