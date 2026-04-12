#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
HOST="${BACKEND_HOST:-0.0.0.0}"
PORT="${BACKEND_PORT:-8000}"
PYTHON_BIN="${BACKEND_PYTHON:-$BACKEND_DIR/.venv/bin/python}"

"$ROOT_DIR/scripts/check-postgres.sh"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Backend Python runtime is missing at $PYTHON_BIN." >&2
  echo "Create backend/.venv and install requirements first, or override BACKEND_PYTHON." >&2
  exit 1
fi

if ! PYTHONPATH="$BACKEND_DIR" "$PYTHON_BIN" -c 'import uvicorn' >/dev/null 2>&1; then
  echo "uvicorn is not installed in $PYTHON_BIN." >&2
  echo "Install backend requirements before starting the API." >&2
  exit 1
fi

if command -v hostname >/dev/null 2>&1; then
  WSL_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
else
  WSL_IP=""
fi

cat <<EOF
Starting backend dev server on ${HOST}:${PORT}
Reach it from this machine at:
  http://localhost:${PORT}
  http://127.0.0.1:${PORT}
EOF

if [[ -n "${WSL_IP:-}" ]]; then
  cat <<EOF
From Windows or another device on the same network, you may also be able to use:
  http://${WSL_IP}:${PORT}
EOF
fi

if [[ -z "${FRONTEND_BASE_URL:-}" || -z "${BACKEND_BASE_URL:-}" ]]; then
  cat <<EOF
Generated invite/OAuth/webhook links still follow backend/.env defaults.
If you access the app from Windows via a WSL IP, set:
  FRONTEND_BASE_URL=http://<wsl-ip>:3000
  BACKEND_BASE_URL=http://<wsl-ip>:${PORT}
EOF
fi

cd "$BACKEND_DIR"
exec env PYTHONPATH="$BACKEND_DIR" "$PYTHON_BIN" -m uvicorn app.main:app --host "$HOST" --port "$PORT"
