from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest


TESTS_DIR = Path(__file__).resolve().parent
TMP_DIR = TESTS_DIR / ".tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)

TEST_DB_PATH = TMP_DIR / f"realestate_ai_app_test_{os.getpid()}.db"
TEST_DOWNLOADS_DIR = TMP_DIR / f"downloads_{os.getpid()}"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["DOWNLOADS_DIR"] = TEST_DOWNLOADS_DIR.as_posix()


def _remove_sqlite_artifacts(path: Path) -> None:
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        if candidate.exists():
            try:
                candidate.unlink()
            except PermissionError:
                pass


@pytest.fixture(scope="session", autouse=True)
def isolated_test_environment():
    if TEST_DOWNLOADS_DIR.exists():
        shutil.rmtree(TEST_DOWNLOADS_DIR, ignore_errors=True)
    TEST_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    import app.main as app_main

    app_main.start_automation_worker = lambda: None
    app_main.stop_automation_worker = lambda: None

    yield

    _remove_sqlite_artifacts(TEST_DB_PATH)
    if TEST_DOWNLOADS_DIR.exists():
        shutil.rmtree(TEST_DOWNLOADS_DIR, ignore_errors=True)
