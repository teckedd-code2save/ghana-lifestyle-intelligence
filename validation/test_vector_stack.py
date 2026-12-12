"""Opt-in integration test. Requires a local test database, Milvus and real model weights."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from fastapi.testclient import TestClient


def test_vector_stack(monkeypatch):
    # Isolate all SQL writes and collection mutations, including worker and API setup.
    from lifestyle_intelligence import db, semantic
    from lifestyle_intelligence.main import app
    from lifestyle_intelligence.researcher import worker
    from lifestyle_intelligence.reconcile import audit

    if not os.environ.get("VALIDATION_DATABASE_URL") or not os.environ.get("VALIDATION_MILVUS_URI"):
        pytest.fail("Set VALIDATION_DATABASE_URL and VALIDATION_MILVUS_URI for local test services")
    url = make_url(os.environ["VALIDATION_DATABASE_URL"])
    assert url.get_backend_name() == "postgresql" and url.host in (
        "127.0.0.1",
        "localhost",
        "postgres",
    )
    uri = os.environ["VALIDATION_MILVUS_URI"]
    from urllib.parse import urlparse

    assert urlparse(uri).hostname in ("localhost", "127.0.0.1", "milvus")
    key = "validation_" + uuid4().hex
    base = create_engine(url)
    with base.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {key}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={key}"})
    sessions = db.sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "SessionLocal", sessions)
    monkeypatch.setattr(worker, "SessionLocal", sessions)
    monkeypatch.setattr(semantic.settings, "milvus_uri", uri)
    monkeypatch.setattr(semantic.settings, "milvus_collection", key)
    monkeypatch.setattr(semantic.settings, "milvus_token", None)
    semantic.build_semantic_service.cache_clear()
    index = None
    try:
        with TestClient(app) as client:
            index = semantic.MilvusVectorIndex()

            def post(path, **data):
                response = client.post("/api/" + path, json=data)
                assert response.status_code == 201, response.text
                return response.json()["id"]

            def drain():
                for _ in range(15):
                    if not worker.process_one_index_job():
                        break
                else:
                    pytest.fail("Index queue did not drain")
                status = client.get("/api/knowledge/index-status").json()
                assert status["failed"] == status["queued"] == 0

            def search():
                response = client.get(
                    "/api/knowledge/search", params={"q": "somewhere to eat fish by the ocean"}
                )
                assert response.status_code == 200, response.text
                payload = response.json()
                assert payload["semantic_available"]
                return payload["results"]

            obs = post(
                "observations",
                source_url="https://example.org/ghana",
                excerpt="Grilled seafood on the beach",
            )
            cid = post(
                f"observations/{obs}/claims",
                subject="Coastal dining",
                claim_type="venue",
                value={"text": "Grilled seafood on the beach"},
            )
            assert not worker.process_one_index_job()
            assert not search()
            eid = post(
                "entities",
                entity_type="venue",
                canonical_name="Harbour Kitchen",
                description="Seaside restaurant serving fresh grilled seafood beside the beach",
            )
            other = post(
                "entities",
                entity_type="venue",
                canonical_name="Studio",
                description="Indoor contemporary painting exhibition and sculpture gallery",
            )
            path = f"/api/claims/{cid}/review"
            assert client.patch(path, json={"status": "approved"}).is_success
            drain()
            with sessions() as session:
                assert audit(session, index)["matched"] == 3
            hits = search()
            assert hits[0]["id"] in (cid, eid)
            assert {x["id"] for x in hits if x["retrieval_sources"] == ["semantic"]} >= {cid, eid}
            assert other not in {x["id"] for x in hits}
            index.delete("entity:" + eid)
            index.upsert("entity:" + str(uuid4()), [0.1] * semantic.settings.embedding_dimension)
            with sessions.begin() as session:
                report = audit(session, index, repair=True)
                assert report["extra"] == report["missing"] == 1 and report["queued"] == 2
            drain()
            assert set(index.record_ids()) == {cid, "entity:" + eid, "entity:" + other}
            assert client.patch(path, json={"status": "rejected"}).is_success
            assert client.patch("/api/entities/" + eid, json={"status": "archived"}).is_success
            # SQL must hide stale hits before deletion reaches Milvus.
            assert search() == []
            drain()
            assert set(index.record_ids()) == {"entity:" + other}
            with sessions() as session:
                assert audit(session, index)["matched"] == 1
    finally:
        semantic.build_semantic_service.cache_clear()
        engine.dispose()
        with base.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {key} CASCADE"))
        base.dispose()
        if index is not None:
            index.client.drop_collection(key)
