from uuid import uuid4

from fastapi.testclient import TestClient

from lifestyle_intelligence.main import app


def test_canonical_entity_graph_preserves_branch_menu_contact_booking_and_event():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        venue_response = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Test Restaurant {suffix}",
            "description": "Ghanaian restaurant in Osu",
            "location": {"city": "Accra", "area": "Osu", "country": "Ghana"},
            "attributes": {"cuisines": ["Ghanaian", "seafood"]},
        })
        assert venue_response.status_code == 201, venue_response.text
        venue = venue_response.json()

        branch_response = client.post("/api/entities", json={
            "entity_type": "branch",
            "canonical_name": f"Test Restaurant {suffix} - Osu",
            "parent_id": venue["id"],
            "location": {"city": "Accra", "area": "Osu", "country": "Ghana"},
        })
        assert branch_response.status_code == 201, branch_response.text
        branch = branch_response.json()

        relation = client.post("/api/relationships", json={
            "source_entity_id": venue["id"],
            "target_entity_id": branch["id"],
            "relation_type": "has_branch",
        })
        assert relation.status_code == 201, relation.text

        menu = client.post(f"/api/entities/{branch['id']}/menus", json={
            "entity_id": branch["id"],
            "title": "Lunch menu",
            "currency": "GHS",
            "status": "unverified",
        })
        assert menu.status_code == 201, menu.text

        item = client.post(f"/api/menus/{menu.json()['id']}/items", json={
            "name": "Waakye",
            "category": "Local dishes",
            "price_minor": 4500,
            "currency": "GHS",
            "availability": "unknown",
        })
        assert item.status_code == 201, item.text
        variant = client.post(f"/api/menu-items/{item.json()['id']}/variants", json={
            "name": "Large",
            "price_minor": 6000,
            "currency": "GHS",
            "availability": "unknown",
        })
        assert variant.status_code == 201, variant.text

        contact = client.post(f"/api/entities/{branch['id']}/contacts", json={
            "channel": "phone",
            "value": "+233200000000",
            "status": "unverified",
        })
        assert contact.status_code == 201, contact.text

        booking = client.post(f"/api/entities/{branch['id']}/booking-capabilities", json={
            "channel": "whatsapp",
            "booking_url": "https://wa.me/233200000000",
            "capability_status": "discovered",
        })
        assert booking.status_code == 201, booking.text

        event = client.post(f"/api/entities/{branch['id']}/events", json={
            "title": "Friday live music",
            "venue_entity_id": branch["id"],
            "status": "unverified",
        })
        assert event.status_code == 201, event.text

        graph = client.get(f"/api/entities/{branch['id']}/graph")
        assert graph.status_code == 200, graph.text
        body = graph.json()
        assert body["entity"]["parent_id"] == venue["id"]
        assert body["menus"][0]["items"][0]["name"] == "Waakye"
        assert body["menus"][0]["items"][0]["price_minor"] == 4500
        assert body["menus"][0]["items"][0]["variants"][0]["name"] == "Large"
        assert body["menus"][0]["items"][0]["variants"][0]["price_minor"] == 6000
        assert body["contacts"][0]["channel"] == "phone"
        assert body["booking_capabilities"][0]["status"] == "discovered"
        assert body["events"][0]["title"] == "Friday live music"

        item_update = client.patch(f"/api/menu-items/{item.json()['id']}", json={
            "price_minor": 5000,
            "availability": "listed",
        })
        assert item_update.status_code == 200, item_update.text
        booking_update = client.patch(
            f"/api/booking-capabilities/{booking.json()['id']}",
            json={"capability_status": "inspected"},
        )
        assert booking_update.status_code == 200, booking_update.text
        refreshed_graph = client.get(f"/api/entities/{branch['id']}/graph").json()
        assert refreshed_graph["menus"][0]["items"][0]["price_minor"] == 5000
        assert refreshed_graph["booking_capabilities"][0]["status"] == "inspected"


def test_duplicate_canonical_entity_is_flagged_not_silently_merged():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        payload = {
            "entity_type": "venue",
            "canonical_name": f"Duplicate Candidate {suffix}",
            "location": {"city": "Accra", "country": "Ghana"},
        }
        first = client.post("/api/entities", json=payload)
        assert first.status_code == 201
        second = client.post("/api/entities", json=payload)
        assert second.status_code == 409
        assert second.json()["detail"]["entity_id"] == first.json()["id"]


def test_event_end_cannot_precede_start():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity = client.post("/api/entities", json={
            "entity_type": "venue", "canonical_name": f"Event venue {suffix}"
        }).json()
        response = client.post(f"/api/entities/{entity['id']}/events", json={
            "title": "Invalid time event",
            "starts_at": "2026-12-20T20:00:00Z",
            "ends_at": "2026-12-20T19:00:00Z",
        })
        assert response.status_code == 422



def test_semantic_entity_search_and_hybrid_claim_search(monkeypatch):
    import lifestyle_intelligence.semantic as semantic_module

    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Coastal Kitchen {suffix}",
            "description": "Seafood and Ghanaian dishes",
            "location": {"city": "Accra", "area": "Labadi"},
        }).json()
        observation = client.post("/api/observations", json={
            "source_url": f"https://example.org/{suffix}",
            "title": "Coastal Kitchen menu",
            "excerpt": "Seafood menu",
        }).json()
        claim = client.post(f"/api/observations/{observation['id']}/claims", json={
            "subject": f"Coastal Kitchen {suffix}",
            "claim_type": "menu_description",
            "value": {"dishes": ["grilled lobster", "banku"]},
        }).json()
        approved = client.patch(f"/api/claims/{claim['id']}/review", json={
            "status": "approved"
        })
        assert approved.status_code == 200
        linked = client.post(f"/api/entities/{entity['id']}/claims", json={
            "entity_id": entity["id"], "claim_id": claim["id"]
        })
        assert linked.status_code == 201, linked.text

        class FakeService:
            def search_ids(self, query, limit):
                return [f"entity:{entity['id']}", claim["id"]]

        monkeypatch.setattr(semantic_module, "build_semantic_service", lambda: FakeService())
        search = client.get("/api/knowledge/search", params={"q": "seafood places in Accra"})
        assert search.status_code == 200
        assert search.json()["semantic_available"] is True
        assert any(item["kind"] == "entity" and item["id"] == entity["id"] for item in search.json()["results"])
        assert any(item["kind"] == "claim" and item["id"] == claim["id"] for item in search.json()["results"])



def test_entity_merge_reassigns_records_and_preserves_alias():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        canonical = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Coastal Kitchen {suffix}",
            "description": "Canonical venue",
        }).json()
        duplicate = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Coastal Ktchen {suffix}",
            "description": "Duplicate listing",
        }).json()

        district = client.post("/api/entities", json={
            "entity_type": "district", "canonical_name": f"Osu {suffix}"
        }).json()
        relation = client.post("/api/relationships", json={
            "source_entity_id": duplicate["id"],
            "target_entity_id": district["id"],
            "relation_type": "located_in",
        })
        assert relation.status_code == 201

        menu = client.post(f"/api/entities/{duplicate['id']}/menus", json={
            "entity_id": duplicate["id"], "title": "Dinner menu"
        })
        assert menu.status_code == 201
        contact = client.post(f"/api/entities/{duplicate['id']}/contacts", json={
            "channel": "phone", "value": "+233200000001"
        })
        assert contact.status_code == 201

        merged = client.post(
            f"/api/entities/{duplicate['id']}/merge-into/{canonical['id']}"
        )
        assert merged.status_code == 200, merged.text
        assert merged.json()["canonical_entity_id"] == canonical["id"]

        old_record = client.get(f"/api/entities/{duplicate['id']}")
        assert old_record.status_code == 200
        assert old_record.json()["status"] == "merged"
        assert old_record.json()["merged_into_id"] == canonical["id"]

        graph = client.get(f"/api/entities/{canonical['id']}/graph").json()
        assert any(item["title"] == "Dinner menu" for item in graph["menus"])
        assert any(item["value"] == "+233200000001" for item in graph["contacts"])
        assert any(item["relation_type"] == "located_in" and
                   item["source_entity_id"] == canonical["id"] for item in graph["relationships"])

        alias_search = client.get("/api/knowledge/search", params={"q": f"Coastal Ktchen {suffix}"})
        assert alias_search.status_code == 200
        assert any(item["kind"] == "entity" and item["id"] == canonical["id"]
                   for item in alias_search.json()["results"])



def test_structured_place_price_and_event_search():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Labadi Seafood {suffix}",
            "description": "Seafood and Ghanaian food",
            "location": {"city": "Accra", "area": "Labadi", "country": "Ghana"},
        }).json()
        menu = client.post(f"/api/entities/{entity['id']}/menus", json={
            "entity_id": entity["id"], "title": "Dinner"
        }).json()
        item = client.post(f"/api/menus/{menu['id']}/items", json={
            "name": "Grilled lobster", "price_minor": 18000, "currency": "GHS"
        })
        assert item.status_code == 201

        event = client.post(f"/api/entities/{entity['id']}/events", json={
            "title": f"Seafood night {suffix}",
            "venue_entity_id": entity["id"],
            "starts_at": "2027-01-15T19:00:00Z",
            "price_minor": 5000,
            "currency": "GHS",
        })
        assert event.status_code == 201

        catalogue = client.get("/api/knowledge/search", params={
            "q": "lobster", "city": "Accra", "area": "Labadi",
            "min_price_minor": 15000, "max_price_minor": 20000, "currency": "GHS",
        })
        assert catalogue.status_code == 200, catalogue.text
        assert any(item["kind"] == "menu_item" and item["record"]["price_minor"] == 18000
                   for item in catalogue.json()["results"])

        events = client.get("/api/knowledge/search", params={
            "q": f"Seafood night {suffix}", "city": "Accra",
            "starts_after": "2027-01-01T00:00:00Z", "starts_before": "2027-02-01T00:00:00Z",
        })
        assert events.status_code == 200, events.text
        assert any(item["kind"] == "event" and item["record"]["title"] == f"Seafood night {suffix}"
                   for item in events.json()["results"])



def test_claim_entity_candidate_suggestions_are_review_only():
    suffix = uuid4().hex[:8]
    with TestClient(app) as client:
        entity = client.post("/api/entities", json={
            "entity_type": "venue",
            "canonical_name": f"Coastal Kitchen {suffix}",
            "location": {"city": "Accra", "area": "Labadi"},
        }).json()
        observation = client.post("/api/observations", json={
            "source_url": f"https://example.org/match-{suffix}",
            "title": "Coastal Kitchen",
            "excerpt": "Seafood restaurant in Labadi, Accra",
        }).json()
        claim = client.post(f"/api/observations/{observation['id']}/claims", json={
            "subject": f"Coastal Kitchen {suffix}",
            "claim_type": "venue_description",
            "value": {"extracted_attributes": {"city": "Accra", "area": "Labadi"}},
        }).json()

        matches = client.get(f"/api/claims/{claim['id']}/entity-candidates")
        assert matches.status_code == 200, matches.text
        assert matches.json()[0]["entity"]["id"] == entity["id"]
        assert "same_area" in matches.json()[0]["reasons"]
        # Suggestions do not create a relationship without an explicit user action.
        from sqlalchemy import select
        from lifestyle_intelligence.db import SessionLocal
        from lifestyle_intelligence.models import EntityClaimLink
        with SessionLocal() as session:
            link = session.scalar(select(EntityClaimLink).where(
                EntityClaimLink.entity_id == entity["id"],
                EntityClaimLink.claim_id == claim["id"],
            ))
            assert link is None
