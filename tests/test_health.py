from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_researcher_workspace_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "Agent Researcher" in response.text
    assert "Start selected research" in response.text
