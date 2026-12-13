from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from lifestyle_intelligence.db import Base, get_session
from lifestyle_intelligence.ghana import PLACES, identifier, load_inventory
from lifestyle_intelligence.main import app
from lifestyle_intelligence.models import KnowledgeIndexJob


def test_ghana_import_review_and_withdrawal(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/ghana.db")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)

    def provide_session():
        with sessions() as session:
            yield session

    with sessions.begin() as s:
        assert load_inventory(s)["created"] == len(PLACES) == 24
    with sessions.begin() as s:
        assert load_inventory(s)["created"] == 0
        assert len(s.scalars(select(KnowledgeIndexJob)).all()) == 24
    app.dependency_overrides[get_session] = provide_session
    try:
        with TestClient(app) as client:
            snapshot = client.get("/api/knowledge/coverage").json()
            assert snapshot["totals"]["sources"] == 18
            assert snapshot["totals"]["approved_claims"] == 0
            assert snapshot["review_pipeline"]["needs_review"] == 24
            catalogue = client.get("/api/knowledge/catalogue").json()
            assert len(catalogue["groups"]["categories"]) == 24
            assert any(x["name"] == "Toolo Beefy Jollof" and x["price_minor"] == 15000 for x in catalogue["groups"]["foods"])
            assert catalogue["groups"]["menus"][0]["source_url"].endswith(".pdf#page=1")
            assert "booking" in catalogue["empty"]
            path = "/api/entities/" + identifier("buka-osu")
            graph = client.get(path + "/graph").json()
            assert graph["menus"][0]["source_url"].endswith(".pdf#page=1")
            assert len(graph["menus"][0]["items"]) == 8
            review = "/api/claims/" + identifier("buka-osu:profile") + "/review"
            assert client.patch(review, json={"status": "approved"}).is_success
            assert client.get(path).json()["attributes"]["review"] == "approved"
            assert client.patch(review, json={"status": "rejected"}).is_success
            assert client.get(path).json()["status"] == "archived"
            assert not client.get("/api/knowledge/search?q=jollof").json()["results"]
            with sessions.begin() as s:
                assert load_inventory(s)["created"] == 0
            assert len(client.get("/api/entities").json()) == 23
    finally:
        app.dependency_overrides.pop(get_session)
        engine.dispose()


def test_named_experiences_and_interests_are_grounded_in_seed_descriptions():
    from sqlalchemy.orm import Session

    from lifestyle_intelligence.catalogue import catalogue
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        load_inventory(session)
        coverage = catalogue(session)
        walk = next(x for x in coverage["groups"]["experiences"] if x["name"] == "Canopy walk")
        assert walk["place"] == "Kakum National Park"
        assert walk["review"] == "needs_review"
        assert walk["source_url"].startswith("https://visitghana.com/")
        assert any(x["name"] == "Seafood" for x in coverage["groups"]["interests"])
