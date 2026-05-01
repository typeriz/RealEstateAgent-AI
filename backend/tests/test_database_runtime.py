from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core import database
from app.core.database import engine


def test_postgres_runtime_enables_vector_extension():
    if engine.dialect.name != "postgresql":
        pytest.skip("vector extension check only applies to Postgres-backed runs")

    with engine.connect() as connection:
        extension_name = connection.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()

    assert extension_name == "vector"


def test_initialize_database_runs_alembic_instead_of_metadata_create_all(monkeypatch):
    calls: list[tuple[str, str | None]] = []

    def fail_create_all(*_args, **_kwargs):
        raise AssertionError("initialize_database should use Alembic, not metadata.create_all")

    def fake_upgrade(_config, revision):
        calls.append(("upgrade", revision))

    monkeypatch.setattr(database, "ensure_postgres_extensions", lambda: calls.append(("extensions", None)))
    monkeypatch.setattr(database.Base.metadata, "create_all", fail_create_all)
    monkeypatch.setattr(database, "_database_has_existing_application_tables", lambda: False)
    monkeypatch.setattr(database, "_database_has_migration_version", lambda: False)
    monkeypatch.setattr(database.command, "upgrade", fake_upgrade)

    database.initialize_database()

    assert calls == [("extensions", None), ("upgrade", "head")]


def test_initialize_database_stamps_legacy_schema_before_upgrade(monkeypatch):
    calls: list[tuple[str, str]] = []

    monkeypatch.setattr(database, "ensure_postgres_extensions", lambda: None)
    monkeypatch.setattr(database, "_database_has_existing_application_tables", lambda: True)
    monkeypatch.setattr(database, "_database_has_migration_version", lambda: False)
    monkeypatch.setattr(database.command, "stamp", lambda _config, revision: calls.append(("stamp", revision)))
    monkeypatch.setattr(database.command, "upgrade", lambda _config, revision: calls.append(("upgrade", revision)))

    database.initialize_database()

    assert calls == [("stamp", "4"), ("upgrade", "head")]
