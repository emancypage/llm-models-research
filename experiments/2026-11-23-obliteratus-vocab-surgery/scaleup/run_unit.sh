#!/usr/bin/env bash
# usage: run_unit.sh <unit-name> <command> [args...]
# Starts one study job as a transient systemd user unit on the cluster node.
set -euo pipefail

UNIT=$1
shift
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
mkdir -p "$ROOT/logs"
PATHS=(--setenv=RUNTIME="$RUNTIME")
[ -n "${Q7_SNAPSHOT:-}" ] && PATHS+=(--setenv=Q7_SNAPSHOT="$Q7_SNAPSHOT")
exec systemd-run --user --unit="$UNIT" \
  --property=WorkingDirectory="$RUNTIME" \
  --property=StandardOutput=append:"$ROOT/logs/$UNIT.log" \
  --property=StandardError=append:"$ROOT/logs/$UNIT.log" \
  --setenv=PYTHONPATH="$RUNTIME/OBLITERATUS-1de580f7" \
  --setenv=TOKENIZERS_PARALLELISM=false \
  "${PATHS[@]}" \
  "$@"
