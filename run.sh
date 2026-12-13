#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PIDS=()

cleanup() {
    echo "Stopping application services..."

    for pid in "${PIDS[@]}"; do
        kill "$pid" 2>/dev/null || true
    done

    wait 2>/dev/null || true
    echo "Shutdown completed."
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export AUTONOMOUS_SENDING_ENABLED=false

start_service() {
    local name="$1"
    local directory="$2"
    shift 2

    echo "[STARTING] $name"

    (
        cd "$directory"
        exec "$@"
    ) &

    PIDS+=("$!")
}

wait_for_service() {
    local name="$1"
    local url="$2"

    for ((i=1; i<=120; i++)); do
        if curl --fail --silent --max-time 2 "$url" > /dev/null; then
            echo "[READY] $name"
            return 0
        fi
        sleep 1
    done

    echo "[ERROR] $name failed readiness check."
    return 1
}

command -v node >/dev/null
command -v curl >/dev/null

KB_PYTHON="$ROOT/task1-knowledge-brain/venv/bin/python"
APP_PYTHON="$ROOT/venv/bin/python"

for executable in "$KB_PYTHON" "$APP_PYTHON"; do
    if [[ ! -x "$executable" ]]; then
        echo "Missing Python environment: $executable"
        exit 1
    fi
done

for port in 8081 3000 8083 5173; do
    "$APP_PYTHON" -c '
import socket
import sys

with socket.socket() as sock:
    sock.bind(("127.0.0.1", int(sys.argv[1])))
' "$port" || {
        echo "Port $port is unavailable."
        exit 1
    }
done

start_service "Knowledge Brain" \
    "$ROOT/task1-knowledge-brain" \
    "$KB_PYTHON" -m uvicorn app.main:app \
    --host 127.0.0.1 --port 8081

wait_for_service "Knowledge Brain" \
    "http://127.0.0.1:8081/docs"

start_service "Inbox Agent" \
    "$ROOT/task2-inbox-agent" \
    node dist/server.js

wait_for_service "Inbox Agent" \
    "http://127.0.0.1:3000/health"

start_service "Meeting-to-Scope" \
    "$ROOT/task3-meeting-to-scope" \
    "$APP_PYTHON" -m uvicorn app.main:app \
    --host 127.0.0.1 --port 8083

wait_for_service "Meeting-to-Scope" \
    "http://127.0.0.1:8083/health"

start_service "Frontend" \
    "$ROOT/frontend" \
    node node_modules/vite/bin/vite.js \
    --host 127.0.0.1 --port 5173 --strictPort

wait_for_service "Frontend" \
    "http://127.0.0.1:5173"

echo ""
echo "ALL SERVICES ARE RUNNING"
echo "Frontend: http://127.0.0.1:5173"
echo "Press Ctrl+C to stop all services."

while true; do
    for pid in "${PIDS[@]}"; do
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "A service stopped unexpectedly."
            exit 1
        fi
    done
    sleep 2
done