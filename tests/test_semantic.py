from lifestyle_intelligence.models import ReviewStatus
from lifestyle_intelligence.semantic import (
    SemanticKnowledgeService,
    claim_document,
)


class FakeEmbeddings:
    def __init__(self):
        self.seen = []

    def embed(self, texts):
        self.seen.extend(texts)
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeVectorIndex:
    def __init__(self):
        self.vectors = {}
        self.deleted = []

    def upsert(self, claim_id, vector):
        self.vectors[claim_id] = vector

    def delete(self, claim_id):
        self.deleted.append(claim_id)
        self.vectors.pop(claim_id, None)

    def search(self, vector, limit):
        return list(self.vectors)[:limit]


class FakeClaim:
    id = "claim-123"
    subject = "Accra seafood restaurant"
    claim_type = "venue_description"
    value = {"cuisine": "Ghanaian seafood", "area": "Osu"}
    review_status = ReviewStatus.approved


def test_claim_document_includes_subject_type_and_structured_value():
    document = claim_document(FakeClaim())
    assert "Accra seafood restaurant" in document
    assert "venue description" in document
    assert "Ghanaian seafood" in document
    assert "Osu" in document


def test_semantic_service_indexes_only_approved_claims_and_searches_ids():
    embeddings = FakeEmbeddings()
    index = FakeVectorIndex()
    service = SemanticKnowledgeService(embeddings, index)

    claim = FakeClaim()
    service.index_claim(claim)
    assert "claim-123" in index.vectors
    assert service.search_ids("places for seafood in Accra", 5) == ["claim-123"]

    claim.review_status = ReviewStatus.rejected
    service.index_claim(claim)
    assert "claim-123" not in index.vectors
    assert index.deleted == ["claim-123"]


def test_semantic_search_hydrates_only_currently_approved_claims(monkeypatch):
    from fastapi.testclient import TestClient

    import lifestyle_intelligence.semantic as semantic_module
    from lifestyle_intelligence.main import app

    created_ids = []
    with TestClient(app) as client:
        for label in ("Approved seafood venue", "Unreviewed seafood venue"):
            observation = client.post(
                "/api/observations",
                json={"source_url": f"https://example.org/{label.lower().replace(' ', '-')}",
                      "title": label, "excerpt": label},
            ).json()
            claim = client.post(
                f"/api/observations/{observation['id']}/claims",
                json={"subject": label, "claim_type": "venue",
                      "value": {"description": "seafood and local dishes"}},
            ).json()
            created_ids.append(claim["id"])
        approved = client.patch(
            f"/api/claims/{created_ids[0]}/review",
            json={"status": "approved"},
        )
        assert approved.status_code == 200

        from sqlalchemy import select
        from lifestyle_intelligence.db import SessionLocal
        from lifestyle_intelligence.models import KnowledgeIndexJob

        with SessionLocal() as db:
            queued_jobs = db.scalars(
                select(KnowledgeIndexJob).where(
                    KnowledgeIndexJob.claim_id == created_ids[0]
                )
            ).all()
            assert any(job.operation.value == "upsert" for job in queued_jobs)

        class FakeService:
            def search_ids(self, query, limit):
                return created_ids

        monkeypatch.setattr(semantic_module, "build_semantic_service", lambda: FakeService())
        response = client.get("/api/knowledge/search", params={"q": "oceanfront supper by the coast"})
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["results"] if item["kind"] == "claim"] == [created_ids[0]]



def test_entity_embedding_includes_canonical_fields_and_approved_linked_claims():
    embeddings = FakeEmbeddings()
    index = FakeVectorIndex()
    service = SemanticKnowledgeService(embeddings, index)

    class Entity:
        id = "entity-456"
        entity_type = "venue"
        canonical_name = "Coastal Kitchen"
        description = "Seafood restaurant"
        location = {"city": "Accra", "area": "Labadi"}
        attributes = {"cuisine": "Ghanaian"}
        status = "active"

    service.index_entity(Entity(), [FakeClaim()])
    assert "entity:entity-456" in index.vectors
    document = embeddings.seen[0]
    assert "Coastal Kitchen" in document
    assert "Labadi" in document
    assert "Ghanaian seafood" in document



def test_worker_processes_entity_index_job_with_approved_claims_and_aliases(monkeypatch):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from lifestyle_intelligence.db import Base
    from lifestyle_intelligence.models import (
        EntityAlias, EntityClaimLink, ExtractedClaim, KnowledgeEntity,
        KnowledgeIndexJob, KnowledgeIndexJobStatus, KnowledgeIndexOperation,
        Menu, MenuItem, SourceObservation,
    )
    from lifestyle_intelligence.researcher import worker

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    observation_id = "observation-worker-test"
    entity_id = "entity-worker-test"
    claim_id = "claim-worker-test"
    job_id = "job-worker-test"
    with TestSession() as session:
        session.add(SourceObservation(
            id=observation_id,
            source_url="https://example.org/worker-test",
            title="Worker test",
        ))
        session.add(KnowledgeEntity(
            id=entity_id,
            entity_type="venue",
            canonical_name="Coastal Kitchen",
            normalized_name="coastal kitchen",
            description="Seafood restaurant",
            location={"city": "Accra"},
            attributes={},
            status="active",
        ))
        session.add(ExtractedClaim(
            id=claim_id,
            observation_id=observation_id,
            subject="Grilled lobster",
            claim_type="menu_item",
            value={"dish": "grilled lobster"},
            review_status=ReviewStatus.approved,
        ))
        session.add(EntityClaimLink(entity_id=entity_id, claim_id=claim_id))
        session.add(Menu(id="menu-worker-test", entity_id=entity_id, title="Lunch menu"))
        session.add(MenuItem(
            id="menu-item-worker-test",
            menu_id="menu-worker-test",
            name="Grilled lobster",
            price_minor=4500,
            currency="GHS",
        ))
        session.add(EntityAlias(
            entity_id=entity_id,
            alias="Coastal Kitchen Osu",
            normalized_alias="coastal kitchen osu",
        ))
        session.add(KnowledgeIndexJob(
            id=job_id,
            claim_id=entity_id,
            record_type="entity",
            operation=KnowledgeIndexOperation.upsert,
            status=KnowledgeIndexJobStatus.queued,
        ))
        session.commit()

    class RecordingService:
        def __init__(self):
            self.indexed = []

        def index_entity(self, entity, claims, aliases, related_texts):
            self.indexed.append((entity.id, [claim.id for claim in claims], aliases, related_texts))

        def remove_entity(self, entity_id):
            raise AssertionError("Entity should be indexed, not deleted")

    service = RecordingService()
    monkeypatch.setattr(worker, "SessionLocal", TestSession)
    assert worker.process_one_index_job(service=service) is True
    assert service.indexed[0][:3] == (entity_id, [claim_id], ["Coastal Kitchen Osu"])
    assert any("Grilled lobster" in text and "4500 GHS" in text for text in service.indexed[0][3])

    with TestSession() as session:
        job = session.scalar(select(KnowledgeIndexJob).where(KnowledgeIndexJob.id == job_id))
        assert job.status == KnowledgeIndexJobStatus.completed
        assert job.attempts == 1

    engine.dispose()


def test_standalone_and_lite_primary_keys():
    from lifestyle_intelligence.semantic import MilvusVectorIndex

    class Client:
        def has_collection(self, *args, **kwargs):
            return True

        def search(self, **kwargs):
            return [[{"claim_id": "entity:one", "distance": 0.85}, {"id": "two", "distance": 0.9}]]

    index = MilvusVectorIndex(Client())
    assert index.search([0.0] * index.dimension, 2) == ["entity:one", "two"]
