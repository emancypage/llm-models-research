#!/usr/bin/env bash
# usage: mmlu_arc.sh <model-code> <arm> <model-path-in-container|stock>
# Rerun loglikelihood benchmarks with the screen.sh settings: every 10th MMLU item per subject, full ARC-Challenge.
set -u
source "$(dirname "$(readlink -f "$0")")/common.sh"
model_env "$1"; ARM=$2; MODEL=$3
[ "$MODEL" = stock ] && MODEL=$STOCK
OUT=eval/$CODE/rerun-20261128/$ARM
[ -e "$M/$OUT" ] && { echo "$OUT exists"; exit 1; }
mkdir -p "$M/$OUT"
L=(--model hf --model_args "pretrained=$MODEL,dtype=bfloat16" --device cuda --log_samples)
run() { local t=$1; shift; local s; s=$(date +%s)
  dock "$CODE-rerun-$ARM-$t" "${BASE[@]}" "${GPU[@]}" --entrypoint /work/venv/bin/lm_eval "$IMG" "${L[@]}" "$@" \
    --output_path "/work/$OUT/$t" > "$M/$OUT/$t.log" 2>&1
  local rc=$?; echo "$ARM $t rc=$rc seconds=$(( $(date +%s) - s ))"; [ $rc = 0 ]; }
run mmlu --batch_size 4 --tasks mmlu --num_fewshot 5 --samples "$(cat "$M/scripts/mmlu-every10.json")" || exit 1
run arc --batch_size 4 --tasks arc_challenge --num_fewshot 25 || exit 1
