#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

scripts/start-api.sh &
api_pid=$!
scripts/start-worker.sh &
worker_pid=$!
(cd frontend && npm run dev -- --host 127.0.0.1) &
web_pid=$!

cleanup() {
  kill "$api_pid" "$worker_pid" "$web_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
wait

