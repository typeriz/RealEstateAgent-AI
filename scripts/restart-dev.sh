#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/logs"
RUN_DIR="$ROOT_DIR/tmp/dev"
BACKEND_LOG="$LOG_DIR/backend-dev.log"
FRONTEND_LOG="$LOG_DIR/frontend-dev.log"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"
CLEAN_FRONTEND=0
WAIT_TIMEOUT="${WAIT_TIMEOUT:-90}"

usage() {
  cat <<'EOF'
Usage: ./scripts/restart-dev.sh [--clean-frontend]

Fast local restart for the WSL dev servers.
- Kills any listener on ports 8000 and 3000
- Restarts backend/run-dev.sh and frontend/run-dev.sh in the background
- Waits for both servers to answer HTTP before exiting

Options:
  --clean-frontend   Clear Next.js dev artifacts before restarting the frontend
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --clean-frontend)
      CLEAN_FRONTEND=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

mkdir -p "$LOG_DIR" "$RUN_DIR"

port_pids() {
  local port="$1"
  ss -ltnp "( sport = :$port )" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u
}

stop_port() {
  local port="$1"
  mapfile -t pids < <(port_pids "$port" || true)
  if [[ "${#pids[@]}" -eq 0 ]]; then
    return 0
  fi

  echo "Stopping processes on port $port: ${pids[*]}"
  kill -TERM "${pids[@]}" 2>/dev/null || true

  local waited=0
  while [[ $waited -lt 10 ]]; do
    mapfile -t pids < <(port_pids "$port" || true)
    if [[ "${#pids[@]}" -eq 0 ]]; then
      return 0
    fi
    sleep 1
    waited=$((waited + 1))
  done

  echo "Force killing processes on port $port: ${pids[*]}"
  kill -KILL "${pids[@]}" 2>/dev/null || true
}

wait_for_http() {
  local url="$1"
  local label="$2"
  local waited=0
  until curl -fsS "$url" >/dev/null 2>&1; do
    if [[ $waited -ge $WAIT_TIMEOUT ]]; then
      echo "$label did not become healthy within ${WAIT_TIMEOUT}s." >&2
      return 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
}

start_backend() {
  echo "Starting backend on port $BACKEND_PORT"
  setsid bash -lc "cd '$ROOT_DIR/backend' && exec ./run-dev.sh" </dev/null >"$BACKEND_LOG" 2>&1 &
  echo $! >"$RUN_DIR/backend.pid"
}

start_frontend() {
  if [[ "$CLEAN_FRONTEND" -eq 1 ]]; then
    echo "Cleaning frontend dev artifacts"
    (cd "$ROOT_DIR/frontend" && node ./scripts/clean-next-dev.mjs)
  fi

  echo "Starting frontend on port $FRONTEND_PORT"
  setsid bash -lc "cd '$ROOT_DIR/frontend' && exec ./run-dev.sh" </dev/null >"$FRONTEND_LOG" 2>&1 &
  echo $! >"$RUN_DIR/frontend.pid"
}

stop_port "$BACKEND_PORT"
stop_port "$FRONTEND_PORT"

start_backend
wait_for_http "http://127.0.0.1:${BACKEND_PORT}/api/health" "Backend"

start_frontend
wait_for_http "http://127.0.0.1:${FRONTEND_PORT}" "Frontend"

cat <<EOF
Backend ready:  http://127.0.0.1:${BACKEND_PORT}/api/health
Frontend ready: http://127.0.0.1:${FRONTEND_PORT}
Logs:
  $BACKEND_LOG
  $FRONTEND_LOG
EOF
