#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
PYTHON_BIN="${BACKEND_PYTHON:-$BACKEND_DIR/.venv/bin/python}"

DATABASE_URL="${DATABASE_URL:-postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai}"

if [[ -f "$BACKEND_DIR/.env" ]]; then
  env_database_url="$(sed -n 's/^DATABASE_URL=//p' "$BACKEND_DIR/.env" | tail -n 1)"
  if [[ -n "${env_database_url:-}" ]]; then
    DATABASE_URL="$env_database_url"
  fi
fi

PSQL_DATABASE_URL="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"
export DATABASE_URL

if [[ -x "$PYTHON_BIN" ]]; then
  if "$PYTHON_BIN" - <<'PY' >/dev/null 2>&1
import os
import sys
from sqlalchemy import create_engine, text

database_url = os.environ["DATABASE_URL"]
engine = create_engine(database_url, pool_pre_ping=True)
try:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
except Exception:
    sys.exit(1)
PY
  then
    echo "PostgreSQL check passed: $DATABASE_URL"
    exit 0
  fi
fi

if command -v psql >/dev/null 2>&1 && psql "$PSQL_DATABASE_URL" -c '\q' >/dev/null 2>&1; then
  echo "PostgreSQL check passed: $DATABASE_URL"
  exit 0
fi

if [[ ! -x "$PYTHON_BIN" ]] && ! command -v psql >/dev/null 2>&1; then
  echo "Neither $PYTHON_BIN nor psql is available to verify PostgreSQL." >&2
  echo "Create backend/.venv, set BACKEND_PYTHON, or install PostgreSQL client tools, then retry." >&2
  exit 1
fi

if [[ ! -x "$PYTHON_BIN" ]] && command -v psql >/dev/null 2>&1; then
  cat >&2 <<EOF
PostgreSQL is not reachable at:
  $DATABASE_URL

Start PostgreSQL before launching the app.
Example on this workstation:
  wsl -d Ubuntu -u root service postgresql start
EOF
  exit 1
fi

cat >&2 <<EOF
PostgreSQL is not reachable at:
  $DATABASE_URL

The backend virtualenv exists, but the database connection still failed.
Start PostgreSQL before launching the app.
Example on this workstation:
  wsl -d Ubuntu -u root service postgresql start
EOF
exit 1
