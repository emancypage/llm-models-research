#!/usr/bin/env bash
# usage: run_mmlu_text_arm.sh <model-code> <arm> <gpu-index> <snapshot> [<edit-config>]
# Option-text MMLU (1,418 items) for one arm, with the stock split: text and letter format, two parts each.
# Arm S takes no edit config.
# LIMIT_FORMATS="text" runs one format only.
set -euo pipefail

MODEL=$1
ARM=$2
GPU=$3
SNAPSHOT=$4
CONFIG=${5:-}
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
EDIT=()
[ -n "$CONFIG" ] && EDIT=(--edit-config "$CONFIG")
# Mixtral runs every arm with the eager experts implementation, which onprem_run.py applies.
LAUNCH=("$RUNTIME/venv/bin/python")
if [ "$MODEL" = mx ]; then
  export ONPREM_EXPERTS=eager
  LAUNCH+=("$RUNTIME/scaleup/onprem_run.py")
fi

for format in ${LIMIT_FORMATS:-text letter}; do
  out=$ROOT/mmlu-text/$MODEL/$ARM/$format
  mkdir -p "$out"
  for part in 0 1; do
    [ -e "$out/$MODEL-$part.json" ] && continue
    rm -f "$out/$MODEL-$part.raw.jsonl"
    echo "$MODEL $ARM $format part $part start $(date -u +%FT%TZ) gpu=$GPU"
    "${LAUNCH[@]}" "$RUNTIME/scaleup/stock_mmlu_text.py" --model "$MODEL" --arm "$ARM" --format "$format" \
      --snapshot "$SNAPSHOT" "${EDIT[@]}" --dataset "$ROOT/mmlu-option-text-v3.zip" --run "$out" \
      --gpus "$GPU" --part "$part" --parts 2 --allow-shared
  done
done
echo "$MODEL $ARM mmlu-text complete $(date -u +%FT%TZ)"
