from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from lifestyle_intelligence import semantic
from lifestyle_intelligence.main import app


@pytest.fixture
def sample(monkeypatch):
    with TestClient(app) as c:
        name = "Supper " + uuid4().hex[:10]

        def create(path, **values):
            response = c.post("/api/" + path, json=values)
            assert response.status_code == 201, response.text
            return response.json()["id"]

        e = create(
            "entities",
            canonical_name=name,
            entity_type="venue",
            location={"city": "Accra", "area": "Osu"},
        )
        obs = create("observations", source_url="https://example.org/food")
        cid = create(
            f"observations/{obs}/claims",
            subject=name,
            claim_type="description",
            value={"name": name},
        )
        assert c.patch(f"/api/claims/{cid}/review", json={"status": "approved"}).is_success
        menu = create(f"entities/{e}/menus", entity_id=e, title="Dinner")
        item = create(f"menus/{menu}/items", name=name, price_minor=9500)
        variant = create(f"menu-items/{item}/variants", name=name, price_minor=3500)
        event = create(
            f"entities/{e}/events", title=name, starts_at="2027-04-01T18:00:00Z", price_minor=12000
        )

        class Results:
            def search_ids(self, query, limit):
                return [cid, "entity:" + e, "entity:" + e]

        monkeypatch.setattr(semantic, "build_semantic_service", Results)

        def find(**params):
            response = c.get("/api/knowledge/search", params={"q": name, **params})
            assert response.status_code == 200, response.text
            return {x["id"]: x for x in response.json()["results"]}

        yield c, find, name, e, cid, item, variant, event


def test_exact_location_and_linked_claims(sample):
    c, find, name, e, cid, *_ = sample
    assert find(city="Osu") == {}
    assert find(area="Accra") == {}
    assert find(city="Acc") == {}
    assert cid not in find(city="Accra")
    assert c.post(f"/api/entities/{e}/claims", json={"claim_id": cid, "entity_id": e}).is_success
    matches = find(city="ACCRA", area="osu")
    assert matches[cid]["retrieval_sources"] == ["keyword", "semantic"]
    assert matches[e]["retrieval_score"] == round(1 / 61 + 1 / 62, 6)
    assert find(entity_type="museum") == {}


def test_budget_and_date_must_match_same_record(sample):
    _, find, _, e, cid, item, variant, event = sample
    assert set(find(currency="ghs", max_price_minor=3500)) == {e, variant}
    assert find(currency="USD") == {}
    assert find(max_price_minor=3000) == {}
    assert find(starts_after="2027-04-01", max_price_minor=3500) == {}
    assert set(find(starts_after="2027-04-01", starts_before="2027-04-01T18:00:00Z")) == {e, event}
    assert find(starts_after="2027-04-02") == {}


def test_rename_and_explicit_fallback(sample, monkeypatch):
    c, find, name, e, *_ = sample

    def fail():
        raise TimeoutError("index unavailable")

    monkeypatch.setattr(semantic, "build_semantic_service", fail)
    renamed = "Updated " + name
    assert (
        c.patch(f"/api/entities/{e}", json={"canonical_name": renamed}).json()["canonical_name"]
        == renamed
    )
    data = c.get("/api/knowledge/search", params={"q": renamed}).json()
    assert data["semantic_available"] is False
    assert data["results"][0]["id"] == e
    assert data["results"][0]["retrieval_sources"] == ["keyword"]
    for args in (
        {"q": "   "},
        {"q": "food", "min_price_minor": 2, "max_price_minor": 1},
        {"q": "food", "starts_after": "2028-01-01", "starts_before": "2026-01-01T00:00:00Z"},
    ):
        assert c.get("/api/knowledge/search", params=args).status_code == 422
