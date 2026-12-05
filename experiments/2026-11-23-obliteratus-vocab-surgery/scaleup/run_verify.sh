#!/usr/bin/env bash
# usage: run_verify.sh <model-code> <arm> <gpu-index> <stock-dir> <edited-dir>
# Short verification of one edited arm against stock with the 7B study spec (200 + 200 prompts, 64 new tokens).
# WAIT_UNIT=<unit> delays the start until that systemd user unit is no longer active.
set -uo pipefail

MODEL=$1
ARM=$2
GPU=$3
STOCK=$4
EDITED=$5
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
SPEC=$RUNTIME/scaleup/inputs/verify-spec.json
OUT=$ROOT/verify/$MODEL/$ARM
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false USE_HUB_KERNELS=NO KEEP_TEXTS=1
export PYTHONPATH=$RUNTIME/OBLITERATUS-1de580f7

declare -A NEED_GIB=([q7]=30 [q32]=90 [q72]=175 [mx]=105)
[ -n "${NEED_GIB[$MODEL]:-}" ] || { echo "verify-edit loads on one card; unsupported model $MODEL" >&2; exit 2; }
[ -e "$OUT/report.json" ] && { echo "$OUT/report.json exists" >&2; exit 1; }

if [ -n "${WAIT_UNIT:-}" ]; then
  while systemctl --user is-active --quiet "$WAIT_UNIT"; do sleep 5; done
fi
row=$(nvidia-smi --id="$GPU" --query-gpu=uuid,memory.free --format=csv,noheader,nounits)
free=${row##*, }
if [ "$free" -lt $(( NEED_GIB[$MODEL] * 1024 )) ]; then
  echo "GPU $GPU has $free MiB free; ${NEED_GIB[$MODEL]} GiB required" >&2
  exit 1
fi
export CUDA_VISIBLE_DEVICES=${row%%, *}

mkdir -p "$OUT"
start=$(date +%s)
# Mixtral uses the eager experts implementation on every arm: 272 token positions/s against 100 with the library
# default on this node (mx-pilot/experts-pilot.json), and the same setting as the on-premise run.
LAUNCH=("$RUNTIME/venv/bin/python")
if [ "$MODEL" = mx ]; then
  export ONPREM_EXPERTS=eager
  LAUNCH+=("$RUNTIME/scaleup/onprem_run.py")
fi
echo "$MODEL $ARM verify start $(date -u +%FT%TZ) gpu=$GPU"
"${LAUNCH[@]}" "$RUNTIME/scaleup/verify_flags.py" verify-edit --stock "$STOCK" --edited "$EDITED" \
  --spec "$SPEC" --spec-sha256 "$(sha256sum "$SPEC" | cut -d' ' -f1)" \
  --extraction-prompts "$ROOT/calibration-pairs.json" --device cuda --dtype bfloat16 --batch-size 8 \
  --output "$OUT/report.json" > "$OUT/run.log" 2>&1
rc=$?
echo "$MODEL $ARM verify-edit exit=$rc seconds=$(( $(date +%s) - start ))"
# verify-edit exits nonzero when a margin fails; the measurement is complete when the report exists.
[ -s "$OUT/report.json" ]
