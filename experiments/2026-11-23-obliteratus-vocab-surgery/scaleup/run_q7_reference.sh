#!/usr/bin/env bash
# usage: run_q7_reference.sh <gpu-index>
# Same-platform 7B reference (plan row "extended 4"): full answers for S and LEX, then the short verification of LEX.
set -euo pipefail

GPU=$1
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
PY=$RUNTIME/venv/bin/python
PIPE=$RUNTIME/scaleup/lex_scaleup.py
SNAPSHOT=${Q7_SNAPSHOT:?set Q7_SNAPSHOT to the Qwen/Qwen2.5-7B-Instruct snapshot at a09a35458c702b33eeacc393d103063234e8bc28}
export PYTHONPATH=$RUNTIME/OBLITERATUS-1de580f7 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false

full() {  # full <output-name> [--edit-config <path>]
  local name=$1
  shift
  [ -e "$ROOT/$name/generation.json" ] && return
  "$PY" "$PIPE" generate --model q7 --snapshot "$SNAPSHOT" --full-answers --max-new-tokens 1024 \
    --output "$ROOT/$name" --gpus "$GPU" --allow-shared "$@"
}

full q7-stock-full
full q7-lex-full --edit-config "$ROOT/q7-lex.json"
[ -e "$ROOT/q7-lex/lex-scaleup-edit.json" ] || "$PY" "$PIPE" build --model q7 --snapshot "$SNAPSHOT" \
  --lists "$ROOT/q7-lists.json" --arm LEX --output "$ROOT/q7-lex"
# verify-edit hashes every file under the stock directory, and one cache file of the shared snapshot is unreadable.
STOCK=$ROOT/q7-stock
if [ ! -d "$STOCK" ]; then
  mkdir "$STOCK"
  find "$SNAPSHOT" -maxdepth 1 -type f -exec ln -s -t "$STOCK" {} +
fi
[ -e "$ROOT/verify/q7/LEX/report.json" ] || bash "$RUNTIME/scaleup/run_verify.sh" q7 LEX "$GPU" "$STOCK" "$ROOT/q7-lex"
echo "q7 reference complete $(date -u +%FT%TZ)"
