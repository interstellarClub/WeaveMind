#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
exec python3 -m pineacam_demo \
  --host "${PINEACAM_DEMO_HOST:-0.0.0.0}" \
  --port "${PINEACAM_DEMO_PORT:-8000}" \
  --data-dir "${PINEACAM_DEMO_DATA:-data/pineacam_demo}"
