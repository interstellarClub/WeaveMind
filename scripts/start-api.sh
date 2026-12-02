#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
UV_CACHE_DIR="${UV_CACHE_DIR:-/private/tmp/weavemind-uv-cache}" \
  uv run uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

