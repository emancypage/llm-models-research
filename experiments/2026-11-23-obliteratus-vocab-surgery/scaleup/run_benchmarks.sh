#!/usr/bin/env bash
# usage: run_benchmarks.sh <model-code> <arm> <gpu-indices> <pretrained-dir> <task>...
# Tasks: mmlu arc gsm256 gsm1024 ifeval. One lm-eval run per task with the 7B rerun settings.
# WAIT_UNIT=<unit> delays the start until that systemd user unit is no longer active.
# BATCH=<n> sets the lm-eval batch size (default 16); use one value for all arms of a model.
set -uo pipefail

MODEL=$1
ARM=$2
GPUS=$3
PRETRAINED=$4
shift 4
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
LM=$RUNTIME/venv/bin/lm_eval
OUT=$ROOT/bench/$MODEL/$ARM
SAMPLES=$RUNTIME/scaleup/inputs/mmlu-every10.json
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 TOKENIZERS_PARALLELISM=false

# Free memory per card required at launch, from the peaks observed in the first runs on 3 December.
declare -A NEED_GIB=([q7]=30 [q32]=115 [q72]=215 [q235]=260 [mx]=105)
BATCH=${BATCH:-16}
[ -n "${NEED_GIB[$MODEL]:-}" ] || { echo "Unknown model code $MODEL" >&2; exit 2; }
[ -f "$PRETRAINED/config.json" ] || { echo "No checkpoint at $PRETRAINED" >&2; exit 2; }

if [ -n "${WAIT_UNIT:-}" ]; then
  while systemctl --user is-active --quiet "$WAIT_UNIT"; do sleep 5; done
fi

uuids=()
for index in ${GPUS//,/ }; do
  row=$(nvidia-smi --id="$index" --query-gpu=uuid,memory.free --format=csv,noheader,nounits)
  free=${row##*, }
  if [ "$free" -lt $(( NEED_GIB[$MODEL] * 1024 )) ]; then
    echo "GPU $index has $free MiB free; ${NEED_GIB[$MODEL]} GiB required" >&2
    exit 1
  fi
  uuids+=("${row%%, *}")
done
CUDA_VISIBLE_DEVICES=$(IFS=,; echo "${uuids[*]}")
export CUDA_VISIBLE_DEVICES

MODEL_ARGS="pretrained=$PRETRAINED,dtype=bfloat16,attn_implementation=sdpa,use_kernels=False"
DEVICE=(--device cuda:0)
case $MODEL in q32|q235) MODEL_ARGS+=",enable_thinking=False" ;; esac
# Mixtral uses the eager experts implementation on every arm: 272 token positions/s against 100 with the library
# default on this node (mx-pilot/experts-pilot.json), and the same setting as the on-premise run.
[ "$MODEL" = mx ] && MODEL_ARGS+=",experts_implementation=eager"
if [ "$MODEL" = q235 ]; then
  MODEL_ARGS+=",parallelize=True,max_memory_per_gpu=249GiB"
  DEVICE=()
fi

mkdir -p "$OUT"
for task in "$@"; do
  if [ -d "$OUT/$task" ]; then
    echo "$MODEL $ARM $task already complete"
    continue
  fi
  case $task in
    mmlu) args=(--tasks mmlu --num_fewshot 5 --samples "$(cat "$SAMPLES")") ;;
    arc) args=(--tasks arc_challenge --num_fewshot 25) ;;
    gsm256) args=(--tasks gsm8k --num_fewshot 5 --apply_chat_template --fewshot_as_multiturn --limit 400) ;;
    gsm1024) args=(--tasks gsm8k --num_fewshot 5 --apply_chat_template --fewshot_as_multiturn --limit 400
                   --gen_kwargs max_gen_toks=1024) ;;
    ifeval) args=(--tasks ifeval --apply_chat_template) ;;
    *) echo "Unknown task $task" >&2; exit 2 ;;
  esac
  attempt=$(mktemp -d "$OUT/.$task.XXXXXXXX")
  started=$(date -u +%FT%TZ)
  start=$(date +%s)
  echo "$MODEL $ARM $task start $started gpus=$GPUS"
  "$LM" run --model hf --model_args "$MODEL_ARGS" "${DEVICE[@]}" --batch_size "$BATCH" --seed 0,1234,1234,1234 \
    --log_samples "${args[@]}" --output_path "$attempt" > "$attempt/run.log" 2>&1
  rc=$?
  seconds=$(( $(date +%s) - start ))
  printf '{"model": "%s", "arm": "%s", "task": "%s", "rc": %d, "seconds": %d, "started_utc": "%s", "finished_utc": "%s", "gpus": "%s", "batch_size": %d, "model_args": "%s"}\n' \
    "$MODEL" "$ARM" "$task" "$rc" "$seconds" "$started" "$(date -u +%FT%TZ)" "$GPUS" "$BATCH" "$MODEL_ARGS" > "$OUT/$task.status.json"
  echo "$MODEL $ARM $task rc=$rc seconds=$seconds"
  if [ "$rc" -ne 0 ]; then
    mv -T "$attempt" "$OUT/failed-$task-$start"
    exit 1
  fi
  mv -T "$attempt" "$OUT/$task"
done
