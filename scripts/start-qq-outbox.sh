#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=backend UV_CACHE_DIR="${UV_CACHE_DIR:-/private/tmp/weavemind-uv-cache}" \
  uv run python scripts/qq_outbox_worker.py
