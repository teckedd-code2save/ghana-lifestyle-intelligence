"""Semantic indexing and retrieval over approved claims and active entities.

PostgreSQL remains authoritative. Milvus stores record IDs and vectors as a
rebuildable projection; search hits are hydrated and validated against current
canonical PostgreSQL state before they are returned.
"""

from __future__ import annotations

from functools import lru_cache
import os
from collections.abc import Sequence
from typing import Protocol

from pymilvus import MilvusClient

from lifestyle_intelligence.config import settings
from lifestyle_intelligence.models import ExtractedClaim


class EmbeddingProvider(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class VectorIndex(Protocol):
    def upsert(self, record_id: str, vector: list[float]) -> None: ...
    def delete(self, record_id: str) -> None: ...
    def search(self, vector: list[float], limit: int) -> list[str]: ...


class FastEmbedProvider:
    """CPU embedding provider; model is downloaded on first use and then cached."""

    def __init__(self, model_name: str | None = None):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(
            model_name=model_name or settings.embedding_model,
            providers=["CPUExecutionProvider"],
            threads=int(os.getenv("FASTEMBED_THREADS", "2")),
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(list(texts))]


class MilvusVectorIndex:
    def __init__(self, client: MilvusClient | None = None, *, create: bool = True):
        self.client = client or MilvusClient(
            uri=settings.milvus_uri,
            token=settings.milvus_token or "",
            timeout=3,
        )
        self.collection = settings.milvus_collection
        self.dimension = settings.embedding_dimension
        if not self.client.has_collection(self.collection, timeout=3):
            if not create:
                raise RuntimeError("The configured collection does not exist")
            self.client.create_collection(
                collection_name=self.collection,
                dimension=self.dimension,
                primary_field_name="claim_id",
                id_type="string",
                max_length=80,
                vector_field_name="embedding",
                metric_type="COSINE",
                consistency_level="Strong",
                timeout=15,
            )

    def record_ids(self):
        iterator = self.client.query_iterator(
            self.collection,
            output_fields=["claim_id"],
            batch_size=512,
            consistency_level="Strong",
            timeout=15,
        )
        try:
            while batch := iterator.next():
                for row in batch:
                    yield row["claim_id"]
        finally:
            iterator.close()

    def upsert(self, record_id: str, vector: list[float]) -> None:
        if len(vector) != self.dimension:
            raise ValueError(
                f"Embedding dimension {len(vector)} does not match configured "
                f"dimension {self.dimension}"
            )
        self.client.upsert(
            collection_name=self.collection,
            data=[{"claim_id": record_id, "embedding": vector}],
            timeout=10,
        )

    def delete(self, record_id: str) -> None:
        self.client.delete(
            collection_name=self.collection,
            ids=[record_id],
            timeout=10,
        )

    def search(self, vector: list[float], limit: int) -> list[str]:
        if len(vector) != self.dimension:
            raise ValueError(
                f"Embedding dimension {len(vector)} does not match configured "
                f"dimension {self.dimension}"
            )
        results = self.client.search(
            collection_name=self.collection,
            data=[vector],
            limit=limit,
            output_fields=[],
            timeout=3,
        )
        return [
            # Standalone returns the schema primary key. Lite can use the generic alias.
            str(hit["claim_id"] if "claim_id" in hit else hit["id"])
            for hit in results[0]
            if hit["distance"] >= settings.semantic_min_cosine
        ]


def claim_document(claim: ExtractedClaim) -> str:
    """Build a stable, searchable text representation without losing claim context."""
    import json

    value = json.dumps(claim.value, ensure_ascii=False, sort_keys=True, default=str)
    return "\n".join(
        part for part in (claim.subject, claim.claim_type.replace("_", " "), value) if part
    )


class SemanticKnowledgeService:
    def __init__(self, embeddings: EmbeddingProvider, index: VectorIndex):
        self.embeddings = embeddings
        self.index = index

    def index_claim(self, claim: ExtractedClaim) -> None:
        if claim.review_status.value != "approved":
            self.index.delete(claim.id)
            return
        vector = self.embeddings.embed([claim_document(claim)])[0]
        self.index.upsert(claim.id, vector)

    def index_entity(self, entity, claims=(), aliases=(), related_texts=()) -> None:
        if entity.status != "active":
            self.index.delete(f"entity:{entity.id}")
            return
        import json

        location = json.dumps(entity.location, ensure_ascii=False, sort_keys=True, default=str)
        attributes = json.dumps(
            {
                k: v
                for k, v in entity.attributes.items()
                if k not in {"inventory", "profile_claim_id", "sources", "source_date", "review"}
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        document = "\n".join(
            part
            for part in (
                entity.canonical_name,
                entity.entity_type.replace("_", " "),
                entity.description,
                location,
                attributes,
                *[str(alias) for alias in aliases],
                *[str(item) for item in related_texts],
                *[claim_document(claim) for claim in claims],
            )
            if part
        )
        vector = self.embeddings.embed([document])[0]
        self.index.upsert(f"entity:{entity.id}", vector)

    def remove_claim(self, claim_id: str) -> None:
        self.index.delete(claim_id)

    def remove_entity(self, entity_id: str) -> None:
        self.index.delete(f"entity:{entity_id}")

    def search_ids(self, query: str, limit: int = 20) -> list[str]:
        """Return mixed claim IDs and entity:<id> IDs in vector relevance order."""
        normalized = query.strip()
        if len(normalized) < 2:
            raise ValueError("Semantic query must contain at least 2 characters")
        vector = self.embeddings.embed([normalized])[0]
        return self.index.search(vector, limit)


@lru_cache(maxsize=1)
def build_semantic_service() -> SemanticKnowledgeService:
    index = MilvusVectorIndex()
    return SemanticKnowledgeService(FastEmbedProvider(), index)
