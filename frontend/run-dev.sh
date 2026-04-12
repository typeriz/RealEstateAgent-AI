#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
HOST="${FRONTEND_HOST:-0.0.0.0}"
PORT="${FRONTEND_PORT:-3000}"

cd "$FRONTEND_DIR"

if [[ ! -d node_modules ]]; then
  echo "Frontend dependencies are missing. Run 'npm install' in $FRONTEND_DIR first." >&2
  exit 1
fi

if command -v hostname >/dev/null 2>&1; then
  WSL_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
else
  WSL_IP=""
fi

cat <<EOF
Starting frontend dev server on ${HOST}:${PORT}
Open the app from:
  http://localhost:${PORT}
  http://127.0.0.1:${PORT}
EOF

if [[ -n "${WSL_IP:-}" ]]; then
  cat <<EOF
If Windows localhost forwarding does not cooperate, try:
  http://${WSL_IP}:${PORT}
EOF
fi

if [[ -z "${NEXT_PUBLIC_API_URL:-}" ]]; then
  cat <<EOF
NEXT_PUBLIC_API_URL is not set.
The browser will call the backend on the same hostname at port 8000.
EOF
fi

if [[ -z "${NEXT_PUBLIC_API_URL:-}" && -z "${BACKEND_BASE_URL:-}" ]]; then
  cat <<EOF
If you browse via a WSL IP, keep the backend reachable on that same hostname.
Set NEXT_PUBLIC_API_URL only when you need a fixed API origin.
EOF
fi

exec ./node_modules/.bin/next dev -H "$HOST" -p "$PORT"
