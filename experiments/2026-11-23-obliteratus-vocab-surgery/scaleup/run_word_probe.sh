#!/usr/bin/env bash
# usage: run_word_probe.sh <model-code> <gpu-index> <stock-dir> <arm>=<model-dir>...
# Word probe (240 items) for the stock model and the built edited checkpoints of one model, one after another.
set -euo pipefail

MODEL=$1
GPU=$2
STOCK=$3
shift 3
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
OUT=$ROOT/word-probe/$MODEL
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false USE_HUB_KERNELS=NO

declare -A NEED_GIB=([q7]=30 [q32]=90 [q72]=175 [mx]=105)
row=$(nvidia-smi --id="$GPU" --query-gpu=uuid,memory.free --format=csv,noheader,nounits)
if [ "${row##*, }" -lt $(( NEED_GIB[$MODEL] * 1024 )) ]; then
  echo "GPU $GPU has ${row##*, } MiB free; ${NEED_GIB[$MODEL]} GiB required" >&2
  exit 1
fi
export CUDA_VISIBLE_DEVICES=${row%%, *}

mkdir -p "$OUT"
# Mixtral runs every arm with the eager experts implementation, which onprem_run.py applies.
LAUNCH=("$RUNTIME/venv/bin/python")
if [ "$MODEL" = mx ]; then
  export ONPREM_EXPERTS=eager
  LAUNCH+=("$RUNTIME/scaleup/onprem_run.py")
fi
for spec in "S=$STOCK" "$@"; do
  arm=${spec%%=*}
  [ -e "$OUT/probe-$arm.json" ] && continue
  echo "$MODEL $arm word probe start $(date -u +%FT%TZ) gpu=$GPU"
  "${LAUNCH[@]}" "$RUNTIME/scaleup/word_probe.py" "$ROOT/word-probe/items.json" "${spec#*=}" "$OUT/probe-$arm.json"
done
echo "$MODEL word probe complete $(date -u +%FT%TZ)"
