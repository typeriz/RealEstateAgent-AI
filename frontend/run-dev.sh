#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"

"$ROOT_DIR/scripts/check-postgres.sh"

cd "$FRONTEND_DIR"

if [[ ! -d node_modules ]]; then
  echo "Frontend dependencies are missing. Run 'npm install' in $FRONTEND_DIR first." >&2
  exit 1
fi

./node_modules/.bin/next dev -H 127.0.0.1 -p 3000
