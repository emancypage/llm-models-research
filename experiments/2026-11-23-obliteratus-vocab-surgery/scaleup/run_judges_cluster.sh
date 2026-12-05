#!/usr/bin/env bash
# usage: run_judges_cluster.sh <scale-up folder> <short|full> <gpu-index> [a|b]
# Judge A and then judge B (or only the named one) for one answer length on one card of the cluster node. The judge scripts, models,
# prompt, codebooks and spec are copies from the on-premise study archive under $RUNTIME/judges.
set -euo pipefail

FOLDER=$1
KIND=$2
GPU=$3
ONLY=${4:-}
RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
J=$RUNTIME/judges
PY=$RUNTIME/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false USE_HUB_KERNELS=NO
export PYTHONPATH=$RUNTIME/OBLITERATUS-1de580f7:$J/scripts
CUDA_VISIBLE_DEVICES=$(nvidia-smi --id="$GPU" --query-gpu=uuid --format=csv,noheader)
export CUDA_VISIBLE_DEVICES

codebook=codebook.md
[ "$KIND" = full ] && codebook=codebook-full.md
if [ "$ONLY" != b ]; then
echo "judge A $KIND start $(date -u +%FT%TZ) gpu=$GPU"
"$PY" "$J/scripts/judge_a.py" --spec "$J/runs/spec.json" --model "$J/models/judge-a" \
  --revision "$(cat "$J/models/judge-a/REVISION")" --codebook "$J/judge/$codebook" \
  --prompt-file "$J/judge/prompt-a.txt" --jobs "$J/$FOLDER/jobs/jobs-a-$KIND.json"
fi
[ "$ONLY" = a ] && exit 0
echo "judge B $KIND start $(date -u +%FT%TZ) gpu=$GPU"
"$PY" "$J/scripts/judge_b.py" --spec "$J/runs/spec.json" --model "$J/models/judge-b" \
  --revision "$(cat "$J/models/judge-b/REVISION")" --tokenizer "$J/judge/tok-b" --jobs "$J/$FOLDER/jobs/jobs-b-$KIND.json"
echo "judges $KIND complete $(date -u +%FT%TZ)"
