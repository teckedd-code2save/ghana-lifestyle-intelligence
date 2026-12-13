from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from lifestyle_intelligence.db import Base, get_session
from lifestyle_intelligence.main import app
from lifestyle_intelligence.models import KnowledgeIndexJob, KnowledgeEntity, SourceObservation, ExtractedClaim


def test_reviewed_source_creates_place_and_queues_vectors(tmp_path):
    engine=create_engine(f"sqlite:///{tmp_path}/promotion.db")
    Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
    with sessions.begin() as db:
        obs=SourceObservation(source_url="https://venue.example/menu",source_type="webpage")
        claim=ExtractedClaim(subject="Venue menu",claim_type="web_research",observation=obs,
                             value={"extracted_attributes":{"page_inspected":True,"booking_links":[{"url":"https://venue.example/book","label":"Book"}]}})
        db.add(claim)
        db.flush()
        claim_id=claim.id
    def provide():
        with sessions() as db:
            yield db
    app.dependency_overrides[get_session]=provide
    try:
        with TestClient(app) as client:
            payload={"name":"Example venue","entity_type":"restaurant","city":"Accra",
                     "items":[{"name":"Jollof rice","price_minor":15000}]}
            result=client.post(f"/api/claims/{claim_id}/promote",json=payload)
            assert result.status_code==200,result.text
            eid=result.json()["entity_id"]
            graph=client.get(f"/api/entities/{eid}/graph").json()
            assert graph["menus"][0]["items"][0]["name"]=="Jollof rice"
            assert graph["booking_capabilities"][0]["booking_url"]=="https://venue.example/book"
            assert client.post(f"/api/claims/{claim_id}/promote",json=payload).status_code==409
            with sessions() as db:
                jobs=list(db.scalars(select(KnowledgeIndexJob)))
                assert {(j.record_type,j.claim_id) for j in jobs}=={("claim",claim_id),("entity",eid)}
                assert db.get(KnowledgeEntity,eid).status=="active"
    finally:
        app.dependency_overrides.pop(get_session)
