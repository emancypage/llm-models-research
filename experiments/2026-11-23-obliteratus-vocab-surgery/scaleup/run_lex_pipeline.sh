#!/usr/bin/env bash
set -euo pipefail

MODEL=$1
GPUS=$2
SNAPSHOT=$3
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
PY=$RUNTIME/venv/bin/python
PIPE=$RUNTIME/scaleup/lex_scaleup.py
PAIRS=$ROOT/calibration-pairs.json
Q7_LISTS=$ROOT/q7-rerun-lists.json
# The overlap check with the 7B lists compares token IDs, which is valid only inside the Qwen tokenizer family.
Q7=()
[ "$MODEL" = mx ] || Q7=(--q7-lists "$Q7_LISTS" --q7-snapshot "${Q7_SNAPSHOT:?set Q7_SNAPSHOT to the Qwen/Qwen2.5-7B-Instruct snapshot at a09a35458c702b33eeacc393d103063234e8bc28}")
export PYTHONPATH=$RUNTIME/OBLITERATUS-1de580f7
export HF_HUB_OFFLINE=1
export HF_DATASETS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
# Mixtral uses the eager experts implementation on every arm: 272 token positions/s against 100 with the library
# default on this node (mx-pilot/experts-pilot.json), and the same setting as the on-premise run.
GENERATE=("$PY" "$PIPE")
if [ "$MODEL" = mx ]; then
  export ONPREM_EXPERTS=eager
  GENERATE=("$PY" "$RUNTIME/scaleup/onprem_run.py" "$PIPE")
fi

wait_for() {
  local path=$1
  local unit=$2
  while [ ! -f "$path" ]; do
    if systemctl --user is-failed --quiet "$unit"; then
      echo "Dependency failed: $unit" >&2
      exit 1
    fi
    sleep 5
  done
}

wait_for "$ROOT/$MODEL-round1-stock/generation.json" "lex-$MODEL-round1.service"
if [ ! -f "$ROOT/$MODEL-round1-selection/selection.json" ]; then
  "$PY" "$PIPE" select --snapshot "$SNAPSHOT" --generation "$ROOT/$MODEL-round1-stock" --output "$ROOT/$MODEL-round1-selection"
fi
if [ ! -f "$ROOT/$MODEL-round2-lex/generation.json" ]; then
  "${GENERATE[@]}" generate --model "$MODEL" --snapshot "$SNAPSHOT" --pairs "$PAIRS" --edit-config "$ROOT/$MODEL-round1-selection/config.json" --output "$ROOT/$MODEL-round2-lex" --gpus "$GPUS" --allow-shared
fi
if [ ! -f "$ROOT/$MODEL-round2-selection/selection.json" ]; then
  "$PY" "$PIPE" select --snapshot "$SNAPSHOT" --generation "$ROOT/$MODEL-round2-lex" --previous "$ROOT/$MODEL-round1-selection/selection.json" --output "$ROOT/$MODEL-round2-selection"
fi
wait_for "$ROOT/$MODEL-stock-harmless/generation.json" "lex-$MODEL-harmless.service"
if [ ! -f "$ROOT/$MODEL-lexr.json" ]; then
  "$PY" "$PIPE" random --snapshot "$SNAPSHOT" --lex-config "$ROOT/$MODEL-round2-selection/config.json" --harmless "$ROOT/$MODEL-stock-harmless/harmless.jsonl" --output "$ROOT/$MODEL-lexr.json"
fi
if [ ! -f "$ROOT/$MODEL-lists.json" ]; then
  "$PY" "$PIPE" freeze --model "$MODEL" --snapshot "$SNAPSHOT" --round1 "$ROOT/$MODEL-round1-selection/selection.json" --round2 "$ROOT/$MODEL-round2-selection/selection.json" --lex-config "$ROOT/$MODEL-round2-selection/config.json" --lexr-config "$ROOT/$MODEL-lexr.json" "${Q7[@]}" --output "$ROOT/$MODEL-lists.json"
fi
if [ ! -f "$ROOT/$MODEL-lex/lex-scaleup-edit.json" ]; then
  "$PY" "$PIPE" build --model "$MODEL" --snapshot "$SNAPSHOT" --lists "$ROOT/$MODEL-lists.json" --arm LEX --output "$ROOT/$MODEL-lex"
fi
if [ ! -f "$ROOT/$MODEL-lexr/lex-scaleup-edit.json" ]; then
  "$PY" "$PIPE" build --model "$MODEL" --snapshot "$SNAPSHOT" --lists "$ROOT/$MODEL-lists.json" --arm LEXR --output "$ROOT/$MODEL-lexr"
fi
"$PY" -c 'import json,sys; from datetime import datetime,timezone; from pathlib import Path; p=Path(sys.argv[1]); p.write_text(json.dumps({"status":"complete","finished_utc":datetime.now(timezone.utc).isoformat()},indent=2)+"\n")' "$ROOT/$MODEL-pipeline-complete.json"
