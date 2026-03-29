#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

DATABASE_URL="${DATABASE_URL:-postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai}"

if [[ -f "$BACKEND_DIR/.env" ]]; then
  env_database_url="$(sed -n 's/^DATABASE_URL=//p' "$BACKEND_DIR/.env" | tail -n 1)"
  if [[ -n "${env_database_url:-}" ]]; then
    DATABASE_URL="$env_database_url"
  fi
fi

PSQL_DATABASE_URL="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"

if ! command -v psql >/dev/null 2>&1; then
  echo "psql is not installed. Install PostgreSQL client tools before starting the app." >&2
  exit 1
fi

if ! psql "$PSQL_DATABASE_URL" -c '\q' >/dev/null 2>&1; then
  cat >&2 <<EOF
PostgreSQL is not reachable at:
  $DATABASE_URL

Start PostgreSQL before launching the app.
Example on this workstation:
  wsl -d Ubuntu -u root service postgresql start
EOF
  exit 1
fi

echo "PostgreSQL check passed: $DATABASE_URL"
