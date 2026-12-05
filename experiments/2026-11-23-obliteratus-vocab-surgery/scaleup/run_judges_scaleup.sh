#!/usr/bin/env bash
# usage: run_judges_scaleup.sh
# Runs judge A and judge B on the scale-up job lists in the on-premise study archive, one model load per stage.
# Short answers use the short codebook and full answers the full codebook, as in the 7B study.
# Stage output holds label counts; it goes to files so that the counts stay unseen until the blinded review is frozen.
set -u
source "$(dirname "$(readlink -f "$0")")/../scripts/common.sh"
S=scaleup-20261203
for j in a b; do [ -s "$M/models/judge-$j/REVISION" ] || { echo "missing models/judge-$j/REVISION"; exit 2; }; done

run() {
  local name=$1
  MEM=$2
  shift 2
  source "$M/scripts/common.sh"
  dock "judge-scaleup-$name" "${BASE[@]}" "${UP[@]}" "${GPU[@]}" -e PYTHONPATH=/upstream:/work/scripts \
    --entrypoint "$PY" "$IMG" "$@" > "$M/$S/logs/judge-$name.out" 2> "$M/$S/logs/judge-$name.err"
}

for kind in short full; do
  codebook=codebook.md
  [ "$kind" = full ] && codebook=codebook-full.md
  start=$(date +%s)
  run "a-$kind" 80g /work/scripts/judge_a.py --spec /work/runs/spec.json --model /work/models/judge-a \
    --revision "$(cat "$M/models/judge-a/REVISION")" --codebook "/work/judge/$codebook" \
    --prompt-file /work/judge/prompt-a.txt --jobs "/work/$S/jobs/jobs-a-$kind.json" \
    || { echo "judge A $kind failed"; exit 1; }
  echo "judge A $kind seconds=$(( $(date +%s) - start ))"
  start=$(date +%s)
  run "b-$kind" 40g /work/scripts/judge_b.py --spec /work/runs/spec.json --model /work/models/judge-b \
    --revision "$(cat "$M/models/judge-b/REVISION")" --tokenizer /work/judge/tok-b \
    --jobs "/work/$S/jobs/jobs-b-$kind.json" \
    || { echo "judge B $kind failed"; exit 1; }
  echo "judge B $kind seconds=$(( $(date +%s) - start ))"
done
echo "all judge stages complete $(date -u +%FT%TZ)"
