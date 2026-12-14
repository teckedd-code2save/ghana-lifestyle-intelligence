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
            assert client.patch(f"/api/claims/{claim_id}/review",json={"status":"approved"}).is_success
            approved=client.get("/api/knowledge/search", params={"q":"menu venue","result_type":"claim"}).json()
            assert approved["results"][0]["id"]==claim_id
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


def test_bulk_review_transitions_and_refinement(tmp_path):
    engine=create_engine(f"sqlite:///{tmp_path}/bulk.db")
    Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
    with sessions.begin() as db:
        rows=[]
        for i in range(3):
            claim=ExtractedClaim(subject=f"Source {i}",claim_type="web_research",
                observation=SourceObservation(source_url=f"https://example.org/{i}"),
                value={"extracted_attributes":{"page_inspected":True}})
            db.add(claim)
            rows.append(claim)
        db.flush()
        ids=[row.id for row in rows]
    def provide():
        with sessions() as db:
            yield db
    app.dependency_overrides[get_session]=provide
    try:
        with TestClient(app) as client:
            result=client.post("/api/claims/bulk-review",json={"ids":ids[:2],"action":"approved"})
            assert result.status_code==200 and result.json()["updated"]==2
            result=client.post("/api/claims/bulk-review",json={"ids":[ids[2]],"action":"refine","note":"Need menu and location"})
            assert result.json()["updated"]==1
            assert client.get("/api/runs/"+result.json()["runs"][0]).json()["status"]=="queued"
            claim=next(x for x in client.get("/api/claims?review_status=needs_review").json() if x["id"]==ids[2])
            assert claim["value"]["refinement_note"]=="Need menu and location"
            assert client.post("/api/claims/bulk-review",json={"ids":[ids[2]],"action":"refine"}).status_code==422
    finally:
        app.dependency_overrides.pop(get_session)
