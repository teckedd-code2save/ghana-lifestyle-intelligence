from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app


def test_observation_claim_review_and_consumer_feed():
    with TestClient(app) as client:
        observation_response = client.post(
            "/api/observations",
            json={
                "source_url": "https://example.org/venue/menu",
                "title": "Example venue menu",
                "source_type": "webpage",
                "content_hash": "sha256:example",
                "excerpt": "Menu lists waakye at GH₵45.",
                "source_metadata": {"collector": "test-fixture"},
            },
        )
        assert observation_response.status_code == 201
        observation = observation_response.json()
        assert observation["source_url"] == "https://example.org/venue/menu"

        claim_response = client.post(
            f"/api/observations/{observation['id']}/claims",
            json={
                "subject": "Example venue",
                "claim_type": "menu_price",
                "value": {"item": "waakye", "amount": 45, "currency": "GHS"},
                "confidence": 0.82,
            },
        )
        assert claim_response.status_code == 201
        claim = claim_response.json()
        assert claim["review_status"] == "needs_review"
        assert claim["source_url"] == observation["source_url"]

        assert client.get("/api/knowledge/claims").json() == []
        reviewed = client.patch(
            f"/api/claims/{claim['id']}/review",
            json={"status": "approved", "note": "Checked against the supplied source."},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["review_status"] == "approved"

        published = client.get("/api/knowledge/claims")
        assert published.status_code == 200
        assert len(published.json()) == 1
        assert published.json()[0]["value"]["currency"] == "GHS"

        searched = client.get("/api/knowledge/search", params={"q": "waakye"})
        assert searched.status_code == 200
        assert any(item["kind"] == "claim" and item["record"]["subject"] == "Example venue" for item in searched.json()["results"])
