#!/usr/bin/env bash
set -euo pipefail

namespace="${1:-training}"
deployment="${2:-orders-api}"

command -v kubectl >/dev/null 2>&1 || {
  printf 'kubectl is required for this triage helper\n' >&2
  exit 127
}

printf '== Deployment ==\n'
kubectl -n "$namespace" describe deployment "$deployment"
printf '\n== Pods ==\n'
kubectl -n "$namespace" get pods -l app="$deployment" -o wide
printf '\n== Recent events ==\n'
kubectl -n "$namespace" get events --sort-by=.lastTimestamp | tail -n 25
printf '\n== Current logs ==\n'
kubectl -n "$namespace" logs "deployment/$deployment" --all-containers=true --tail=100
