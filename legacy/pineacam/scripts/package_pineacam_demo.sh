#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
output="${1:-/tmp/weavemind-pineacam-demo.tar.gz}"

COPYFILE_DISABLE=1 tar -czf "$output" \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  -C "$repo_dir/device_app" main.py app.yaml README.txt weavemind-demo.service \
  -C "$repo_dir" pineacam_demo

printf '%s\n' "$output"
