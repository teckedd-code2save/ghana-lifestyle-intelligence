"""Milvus adapter boundary. PostgreSQL remains canonical; Milvus stores derived vectors."""
from pymilvus import MilvusClient
from lifestyle_intelligence.config import settings

class MilvusKnowledgeIndex:
    def __init__(self):
        self.client = MilvusClient(uri=settings.milvus_uri, token=settings.milvus_token)
        self.collection = settings.milvus_collection

    def ensure_collection(self, dimension: int) -> None:
        if not self.client.has_collection(self.collection):
            self.client.create_collection(
                collection_name=self.collection, dimension=dimension,
                primary_field_name="id", vector_field_name="embedding", auto_id=False,
            )

    def upsert(self, records: list[dict]) -> None:
        if records:
            self.client.upsert(collection_name=self.collection, data=records)

    def search(self, vector: list[float], limit: int = 10) -> list[dict]:
        if not self.client.has_collection(self.collection):
            return []
        return self.client.search(
            collection_name=self.collection, data=[vector], limit=limit,
            output_fields=["canonical_id", "content_type", "text"],
        )[0]
