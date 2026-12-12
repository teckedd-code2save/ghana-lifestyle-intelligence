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
        assert body["contacts"][0]["channel"] == "phone"
        assert body["booking_capabilities"][0]["status"] == "discovered"
        assert body["events"][0]["title"] == "Friday live music"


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
