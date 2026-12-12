from uuid import uuid4

from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app


def test_unified_search_returns_canonical_entities_and_approved_claims():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity_response = client.post("/api/entities", json={
            "entity_type": "venue", "canonical_name": f"Seafood House {suffix}",
            "description": "Affordable seafood restaurant in Osu, Accra",
            "location": {"city": "Accra", "area": "Osu", "country": "Ghana"},
            "attributes": {"cuisines": ["seafood"]},
        })
        assert entity_response.status_code == 201, entity_response.text
        entity = entity_response.json()
        observation = client.post("/api/observations", json={
            "source_url": f"https://example.org/{suffix}", "title": "Seafood House",
            "excerpt": "Affordable seafood restaurant in Osu",
        }).json()
        claim = client.post(f"/api/observations/{observation['id']}/claims", json={
            "subject": f"Seafood House {suffix}", "claim_type": "venue_description",
            "value": {"description": "Affordable seafood restaurant in Osu, Accra"}, "confidence": 0.8,
        }).json()
        assert client.patch(f"/api/claims/{claim['id']}/review", json={"status": "approved"}).status_code == 200
        response = client.get("/api/knowledge/search", params={"q": f"Seafood House {suffix}"})
        assert response.status_code == 200, response.text
        payload = response.json()
        assert any(x["kind"] == "entity" and x["id"] == entity["id"] for x in payload["results"])
        assert any(x["kind"] == "claim" and x["id"] == claim["id"] for x in payload["results"])


def test_coverage_reports_live_inventory_and_location_coverage():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        created = client.post("/api/entities", json={
            "entity_type": "venue", "canonical_name": f"Coverage Venue {suffix}",
            "description": "A test venue", "location": {"city": "Accra", "area": "Osu", "country": "Ghana"},
        })
        assert created.status_code == 201, created.text
        response = client.get("/api/knowledge/coverage")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["totals"]["active_entities"] >= 1
        assert any(x["type"] == "venue" for x in payload["entity_types"])
        assert any(x["name"] == "Accra" for x in payload["geography"]["top_cities"])
        assert {x["label"] for x in payload["entity_coverage"]} >= {"Has location", "Has description", "Has menu"}
        assert "indexing" in payload and "review_pipeline" in payload


def test_legacy_split_search_routes_are_removed():
    with TestClient(app) as client:
        for path in ("/api/knowledge/hybrid-search?q=seafood", "/api/knowledge/semantic-search?q=seafood",
                     "/api/knowledge/semantic-entities?q=seafood", "/api/knowledge/places", "/api/knowledge/events"):
            assert client.get(path).status_code == 404


def test_unified_search_finds_priced_menu_variants():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity = client.post("/api/entities", json={
            "entity_type": "venue", "canonical_name": f"Variant Kitchen {suffix}",
            "location": {"city": "Accra", "area": "Osu"},
        }).json()
        menu = client.post(f"/api/entities/{entity['id']}/menus", json={
            "entity_id": entity["id"], "title": "Dinner menu",
        }).json()
        item = client.post(f"/api/menus/{menu['id']}/items", json={
            "name": "Jollof platter", "price_minor": 9000, "currency": "GHS",
        }).json()
        variant = client.post(f"/api/menu-items/{item['id']}/variants", json={
            "name": "Family size", "price_minor": 15000, "currency": "GHS",
        }).json()
        response = client.get("/api/knowledge/search", params={
            "q": "Family size", "city": "Accra", "min_price_minor": 14000,
            "max_price_minor": 16000, "currency": "GHS",
        })
        assert response.status_code == 200, response.text
        assert any(x["kind"] == "menu_variant" and x["id"] == variant["id"]
                   for x in response.json()["results"])
