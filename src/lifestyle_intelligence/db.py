from collections.abc import Generator
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from lifestyle_intelligence.config import settings


class Base(DeclarativeBase):
    pass


engine_kwargs = {"pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(settings.database_url, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    from lifestyle_intelligence import models  # noqa: F401

    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(675823490)")
        _ensure_schema(connection)


def _ensure_schema(connection):
    Base.metadata.create_all(bind=connection)
    # create_all creates new tables but does not add columns to existing installations.
    inspector = inspect(connection)
    if "knowledge_index_jobs" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("knowledge_index_jobs")}
        if "record_type" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE knowledge_index_jobs "
                "ADD COLUMN record_type VARCHAR(20) NOT NULL DEFAULT 'claim'"
            )
        if engine.dialect.name == "postgresql" and any(
            col["name"] == "claim_id" and getattr(col["type"], "length", None) != 80
            for col in inspector.get_columns("knowledge_index_jobs")
        ):
            connection.exec_driver_sql(
                "ALTER TABLE knowledge_index_jobs ALTER COLUMN claim_id TYPE VARCHAR(80)"
            )
    if "knowledge_entities" in inspector.get_table_names():
        entity_columns = {column["name"] for column in inspector.get_columns("knowledge_entities")}
        if "merged_into_id" not in entity_columns:
            connection.exec_driver_sql(
                "ALTER TABLE knowledge_entities ADD COLUMN merged_into_id VARCHAR(36)"
            )
        if "merged_at" not in entity_columns:
            connection.exec_driver_sql(
                "ALTER TABLE knowledge_entities ADD COLUMN merged_at TIMESTAMP"
            )
