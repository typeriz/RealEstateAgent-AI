from __future__ import annotations

import importlib

from fastapi.testclient import TestClient


def test_importing_main_does_not_initialize_database(monkeypatch):
    import app.core.database as database
    import app.main as app_main

    original_initialize_database = database.initialize_database
    calls: list[str] = []

    try:
        monkeypatch.setattr(database, "initialize_database", lambda: calls.append("called"))
        importlib.reload(app_main)
        assert calls == []
    finally:
        database.initialize_database = original_initialize_database
        importlib.reload(app_main)


def test_app_startup_initializes_schema_once(monkeypatch):
    import app.main as app_main

    calls: list[str] = []
    monkeypatch.setattr(app_main, "initialize_schema", lambda: calls.append("called"))
    monkeypatch.setattr(app_main, "seed_demo_data", lambda db: None)
    monkeypatch.setattr(app_main, "seed_core_data", lambda db: None)
    monkeypatch.setattr(app_main, "start_automation_worker", lambda: None)
    monkeypatch.setattr(app_main, "stop_automation_worker", lambda: None)

    with TestClient(app_main.app):
        pass

    assert calls == ["called"]
