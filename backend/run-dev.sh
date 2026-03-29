#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

"$ROOT_DIR/scripts/check-postgres.sh"

if [[ ! -x "$BACKEND_DIR/.venv/bin/uvicorn" ]]; then
  echo "Backend virtualenv is missing. Create it and install requirements first." >&2
  exit 1
fi

cd "$BACKEND_DIR"
PYTHONPATH="$BACKEND_DIR" "$BACKEND_DIR/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000
