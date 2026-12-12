from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from lifestyle_intelligence.db import Base
from lifestyle_intelligence.ghana import identifier, load_inventory
from lifestyle_intelligence.models import KnowledgeEntity, KnowledgeIndexJob
from lifestyle_intelligence.workspace_import import transfer


def test_owner_decisions_do_not_resurrect_old_reviews():
    db = create_engine("sqlite://")
    Base.metadata.create_all(db)
    with Session(db, autoflush=False) as s:
        load_inventory(s)
        s.commit()
        entity = s.get(KnowledgeEntity, identifier("zen-labone"))
        seed = {
            k: getattr(entity, k)
            for k in [
                "id",
                "attributes",
                "canonical_name",
                "entity_type",
                "location",
                "description",
            ]
        }
        row = {
            "id": str(uuid4()),
            "canonical_name": "Temporary gallery",
            "description": "Test",
            "entity_type": "gallery",
            "location": {"city": "Tema", "country": "Ghana", "area": ""},
            "attributes": {
                "profile_claim_id": str(uuid4()),
                "sources": ["https://example.org/"],
                "source_date": "2025-01-01",
            },
        }

        def apply(target, status, day):
            attrs = target["attributes"]
            attrs["review"] = status
            return transfer(
                s,
                {
                    "places": [target],
                    "decisions": [
                        {
                            "id": attrs["profile_claim_id"],
                            "status": status,
                            "updated": f"2025-01-0{day}T12:00:00.000Z",
                        }
                    ],
                },
            )

        assert apply(seed, "rejected", 1)
        assert entity.status == "archived"
        s.rollback()
        assert entity.status == "active"
        assert apply(row, "approved", 1)
        s.commit()
        assert not apply(row, "approved", 1)
        assert len(s.scalars(select(KnowledgeIndexJob)).all()) == 26
        assert apply(row, "needs_review", 2)
        assert not apply(row, "approved", 1)
        assert s.get(KnowledgeEntity, row["id"]).status == "archived"
        assert apply(row, "approved", 3)
        assert s.get(KnowledgeEntity, row["id"]).status == "active"
        with pytest.raises(ValueError, match="mismatch"):
            apply({**row, "canonical_name": "Different name"}, "approved", 4)
