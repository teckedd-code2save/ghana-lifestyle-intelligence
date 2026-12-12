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
