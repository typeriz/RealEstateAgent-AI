from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

BASE_DIR = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = BASE_DIR / "migrations"
ALEMBIC_INI_PATH = MIGRATIONS_DIR / "alembic.ini"
LEGACY_SCHEMA_BASELINE_REVISION = "4"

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


def _alembic_config() -> Config:
    config = Config(str(ALEMBIC_INI_PATH))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url
    return config


def _database_has_migration_version() -> bool:
    return "alembic_version" in inspect(engine).get_table_names()


def _database_has_existing_application_tables() -> bool:
    table_names = set(inspect(engine).get_table_names())
    return bool(table_names - {"alembic_version"})


def run_database_migrations() -> None:
    config = _alembic_config()
    if _database_has_existing_application_tables() and not _database_has_migration_version():
        command.stamp(config, LEGACY_SCHEMA_BASELINE_REVISION)
    command.upgrade(config, "head")


def initialize_database() -> None:
    ensure_postgres_extensions()
    run_database_migrations()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
