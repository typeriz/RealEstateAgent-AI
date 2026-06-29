from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Final

import psycopg2
import pytest
from psycopg2 import sql
from sqlalchemy.engine import make_url


TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
TMP_DIR = TESTS_DIR / ".tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)

TEST_DOWNLOADS_DIR = TMP_DIR / f"downloads_{os.getpid()}"
TEST_DB_NAME = f"realestate_ai_test_{os.getpid()}"


def _read_env_value(key: str) -> str | None:
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        return None

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        current_key, value = line.split("=", 1)
        if current_key.strip() == key:
            return value.strip().strip('"').strip("'")
    return None


def _resolve_base_database_url() -> str | None:
    return (
        os.getenv("TEST_DATABASE_URL")
        or os.getenv("DATABASE_URL")
        or _read_env_value("DATABASE_URL")
    )


BASE_DATABASE_URL = _resolve_base_database_url()
if not BASE_DATABASE_URL or not BASE_DATABASE_URL.startswith("postgresql"):
    raise RuntimeError("Tests now require a PostgreSQL DATABASE_URL/TEST_DATABASE_URL.")

USE_POSTGRES_TEST_DB: Final[bool] = True
_base_url = make_url(BASE_DATABASE_URL)
TEST_DATABASE_URL = _base_url.set(database=TEST_DB_NAME).render_as_string(hide_password=False)
TEST_ADMIN_DATABASE_URL = _base_url.set(database="postgres").render_as_string(hide_password=False)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["DOWNLOADS_DIR"] = TEST_DOWNLOADS_DIR.as_posix()


def _connect_postgres(url: str):
    parsed = make_url(url)
    return psycopg2.connect(
        dbname=parsed.database,
        user=parsed.username,
        password=parsed.password,
        host=parsed.host or "127.0.0.1",
        port=parsed.port or 5432,
    )


def _prepare_postgres_test_db() -> None:
    assert TEST_ADMIN_DATABASE_URL is not None
    owner = make_url(BASE_DATABASE_URL).username or "postgres"

    connection = _connect_postgres(TEST_ADMIN_DATABASE_URL)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (TEST_DB_NAME,),
            )
            cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEST_DB_NAME)))
            cursor.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(TEST_DB_NAME),
                    sql.Identifier(owner),
                )
            )
    finally:
        connection.close()

def _teardown_postgres_test_db() -> None:
    if not USE_POSTGRES_TEST_DB or TEST_ADMIN_DATABASE_URL is None:
        return

    connection = _connect_postgres(TEST_ADMIN_DATABASE_URL)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (TEST_DB_NAME,),
            )
            cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEST_DB_NAME)))
    finally:
        connection.close()


if USE_POSTGRES_TEST_DB:
    _prepare_postgres_test_db()

import app.main as app_main
from app.middleware.security import rate_limits


def _bootstrap_test_app_state() -> None:
    app_main.start_automation_worker = lambda: None
    app_main.stop_automation_worker = lambda: None
    app_main.settings.single_user_mode = False
    app_main.settings.seed_demo_data = True
    app_main.settings.ai_provider = "fallback"
    app_main.settings.ai_fallback_provider = "fallback"
    app_main.settings.simplyrets_user = "simplyrets"
    app_main.settings.simplyrets_password = "simplyrets"
    app_main.initialize_schema()
    with app_main.SessionLocal() as db:
        if app_main.settings.seed_demo_data:
            app_main.seed_demo_data(db)
        else:
            app_main.seed_core_data(db)


_bootstrap_test_app_state()


@pytest.fixture(scope="session", autouse=True)
def isolated_test_environment():
    if TEST_DOWNLOADS_DIR.exists():
        shutil.rmtree(TEST_DOWNLOADS_DIR, ignore_errors=True)
    TEST_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    yield

    _teardown_postgres_test_db()
    if TEST_DOWNLOADS_DIR.exists():
        shutil.rmtree(TEST_DOWNLOADS_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    rate_limits.clear()
    yield
    rate_limits.clear()
