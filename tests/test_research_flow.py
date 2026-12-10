from uuid import uuid4

from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app


def test_goal_can_run_and_return_findings():
    with TestClient(app) as client:
        created = client.post(
            "/api/goals",
            json={
                "title": f"Test restaurants {uuid4().hex[:8]}",
                "description": "Exercise the demo researcher",
                "scope": {"area": "Greater Accra", "topic": "restaurants"},
                "target_schema": ["source", "finding", "confidence"],
            },
        )
        assert created.status_code == 201
        goal = created.json()

        started = client.post(f"/api/goals/{goal['id']}/start")
        assert started.status_code == 200
        run = started.json()
        assert run["status"] == "completed"
        assert run["progress"] == 100

        findings = client.get(f"/api/runs/{run['id']}/findings")
        assert findings.status_code == 200
        assert len(findings.json()) == 1
        assert findings.json()[0]["review_status"] == "needs_review"
        assert "workflow fixture" in findings.json()[0]["content"].lower()

        history = client.get(f"/api/goals/{goal['id']}/runs")
        assert history.status_code == 200
        assert len(history.json()) == 1
