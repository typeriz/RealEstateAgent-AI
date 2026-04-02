from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

BASE_DIR = Path(__file__).resolve().parents[2]

database_url = settings.database_url

engine_kwargs: dict[str, object] = {"future": True, "pool_pre_ping": True}
if database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {
        "check_same_thread": False,
        "timeout": 30,
    }

engine = create_engine(database_url, **engine_kwargs)

if database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=30000;")
        cursor.close()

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
