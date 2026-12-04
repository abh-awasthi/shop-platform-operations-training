#!/usr/bin/env bash
set -euo pipefail

base_url="${1:-http://127.0.0.1:8080}"
for endpoint in healthz readyz; do
  printf '%s: ' "$endpoint"
  curl --fail --silent --show-error --max-time 3 "${base_url}/${endpoint}"
  printf '\n'
done
if curl --fail --silent --show-error --max-time 3 "${base_url}/metrics" >/dev/null; then
  printf 'metrics: OK\n'
else
  printf 'metrics: FAIL\n'
fi
