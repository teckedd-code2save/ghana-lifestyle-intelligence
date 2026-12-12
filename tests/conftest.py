"""Keep regular unit tests offline and independent of developer vector collections."""
import pytest


@pytest.fixture(autouse=True)
def offline_index(monkeypatch):
    from lifestyle_intelligence import semantic

    class Empty:
        def search_ids(self, query, limit):
            return []

    monkeypatch.setattr(semantic, "build_semantic_service", Empty)
