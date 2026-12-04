#!/usr/bin/env bash
set -euo pipefail

host="${1:-192.168.117.88}"
remote_dir="${2:-/maixapp/apps/weavemind-demo}"
archive="${3:-/tmp/weavemind-pineacam-demo.tar.gz}"

scripts/package_pineacam_demo.sh "$archive" >/dev/null
ssh "root@${host}" "mkdir -p '${remote_dir}'"
scp "$archive" "root@${host}:/tmp/weavemind-pineacam-demo.tar.gz"
ssh "root@${host}" "
  set -e
  mkdir -p '${remote_dir}'
  tar -xzf /tmp/weavemind-pineacam-demo.tar.gz -C '${remote_dir}'
  if [ -f /root/weavemind-demo.pid ]; then
    kill \$(cat /root/weavemind-demo.pid) 2>/dev/null || true
    rm -f /root/weavemind-demo.pid
  fi
  python3 -m pip install --disable-pip-version-check --no-cache-dir 'ladybug==0.23.0'
  install -m 0644 '${remote_dir}/weavemind-demo.service' /etc/systemd/system/weavemind-demo.service
  systemctl daemon-reload
  systemctl enable weavemind-demo.service
  systemctl restart weavemind-demo.service
  sleep 2
  curl -fsS http://127.0.0.1:8000/api/health
"
