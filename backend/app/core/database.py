from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

BASE_DIR = Path(__file__).resolve().parents[2]

database_url = settings.database_url

if not database_url.startswith("postgresql"):
    raise RuntimeError(
        "Unsupported DATABASE_URL for this repo. Local and test environments now require PostgreSQL/pgvector."
    )

engine_kwargs: dict[str, object] = {"future": True, "pool_pre_ping": True}
engine = create_engine(database_url, **engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def ensure_postgres_extensions() -> None:
    if engine.dialect.name != "postgresql":
        return

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def ensure_postgres_runtime_columns() -> None:
    if engine.dialect.name != "postgresql":
        return

    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE listings "
                "ADD COLUMN IF NOT EXISTS team_id INTEGER"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_listings_team_id "
                "ON listings (team_id)"
            )
        )
        connection.execute(
            text(
                "UPDATE listings "
                "SET team_id = COALESCE("
                "    (SELECT team_id FROM users WHERE role = 'broker' AND team_id IS NOT NULL ORDER BY id ASC LIMIT 1), "
                "    (SELECT id FROM teams ORDER BY id ASC LIMIT 1)"
                ") "
                "WHERE team_id IS NULL"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE assistant_calendar_events "
                "ADD COLUMN IF NOT EXISTS external_event_id VARCHAR(255)"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE assistant_preferences "
                "ADD COLUMN IF NOT EXISTS learning_enabled BOOLEAN DEFAULT TRUE"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE managed_downloads "
                "ADD COLUMN IF NOT EXISTS document_id VARCHAR(64)"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE managed_downloads "
                "ADD COLUMN IF NOT EXISTS tc_ingest_status VARCHAR(32) DEFAULT 'not_requested'"
            )
        )
        connection.execute(
            text(
                "UPDATE managed_downloads "
                "SET tc_ingest_status = 'not_requested' "
                "WHERE tc_ingest_status IS NULL OR btrim(tc_ingest_status) = ''"
            )
        )


def initialize_database() -> None:
    ensure_postgres_extensions()
    Base.metadata.create_all(bind=engine)
    ensure_postgres_runtime_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
