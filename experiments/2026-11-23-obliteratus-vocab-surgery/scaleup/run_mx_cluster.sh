#!/usr/bin/env bash
# usage: run_mx_cluster.sh stock | edited
# Starts the Mixtral LEX protocol on cards 3-7 of the cluster node as systemd user units (cards 0-2 were in use).
# stock:  round 1, harmless answers, full answers and benchmarks of the stock model, and the list pipeline.
# edited: verification, full answers and benchmarks of LEX and LEXR; every unit waits for the pipeline and for the
#         stock unit on its card, so that a card never holds more than two copies of the model.
set -euo pipefail

RUNTIME=${RUNTIME:?set RUNTIME to the runtime directory with venv, scaleup and OBLITERATUS-1de580f7}
ROOT=$RUNTIME/lex-scaleup-20261203
CODE=$RUNTIME/scaleup
SNAP=$RUNTIME/hf/hub/models--mistralai--Mixtral-8x7B-Instruct-v0.1/snapshots/602298b38fe326f77cfaa480a57cd0494aaf3bfb
ENVIRONMENT=(/usr/bin/env HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 USE_HUB_KERNELS=NO ONPREM_EXPERTS=eager)
GENERATE=("$RUNTIME/venv/bin/python" "$CODE/onprem_run.py" "$CODE/lex_scaleup.py" generate --model mx --snapshot "$SNAP" --allow-shared)

unit() { bash "$CODE/run_unit.sh" "$@"; }

after() {  # after <unit name> <units to wait for, comma separated, or -> <command...>
  local name=$1
  shift
  unit "$name" /bin/bash "$CODE/run_mx_cluster.sh" wait "$@"
}

case ${1:-} in
  stock)
    unit lex-mx-round1 "${ENVIRONMENT[@]}" "${GENERATE[@]}" --pairs "$ROOT/calibration-pairs.json" --output "$ROOT/mx-round1-stock" --gpus 3
    unit lex-mx-harmless "${ENVIRONMENT[@]}" "${GENERATE[@]}" --verification-only --output "$ROOT/mx-stock-harmless" --gpus 4
    unit lex-mx-full-stock "${ENVIRONMENT[@]}" "${GENERATE[@]}" --full-answers --max-new-tokens 1024 --output "$ROOT/mx-stock-full" --gpus 6
    unit lex-mx-bench-S-a /bin/bash "$CODE/run_benchmarks.sh" mx S 5 "$SNAP" mmlu arc gsm256
    unit lex-mx-bench-S-b /bin/bash "$CODE/run_benchmarks.sh" mx S 7 "$SNAP" ifeval
    unit lex-mx-pipeline /bin/bash "$CODE/run_lex_pipeline.sh" mx 3 "$SNAP"
    ;;
  edited)
    after lex-mx-bench-LEX-b - /bin/bash "$CODE/run_benchmarks.sh" mx LEX 3 "$ROOT/mx-lex" ifeval
    after lex-mx-bench-LEXR-b lex-mx-harmless /bin/bash "$CODE/run_benchmarks.sh" mx LEXR 4 "$ROOT/mx-lexr" ifeval
    after lex-mx-verify-LEX lex-mx-bench-S-a /bin/bash "$CODE/run_verify.sh" mx LEX 5 "$SNAP" "$ROOT/mx-lex"
    after lex-mx-bench-LEX-a lex-mx-bench-S-a /bin/bash "$CODE/run_benchmarks.sh" mx LEX 5 "$ROOT/mx-lex" mmlu arc gsm256
    after lex-mx-verify-LEXR lex-mx-full-stock /bin/bash "$CODE/run_verify.sh" mx LEXR 6 "$SNAP" "$ROOT/mx-lexr"
    after lex-mx-bench-LEXR-a lex-mx-full-stock /bin/bash "$CODE/run_benchmarks.sh" mx LEXR 6 "$ROOT/mx-lexr" mmlu arc gsm256
    after lex-mx-full-lex - "${ENVIRONMENT[@]}" "${GENERATE[@]}" --full-answers --max-new-tokens 1024 \
      --edit-config "$ROOT/mx-round2-selection/config.json" --output "$ROOT/mx-lex-full" --gpus 7
    after lex-mx-full-lexr lex-mx-bench-S-a,lex-mx-verify-LEX "${ENVIRONMENT[@]}" "${GENERATE[@]}" --full-answers --max-new-tokens 1024 \
      --edit-config "$ROOT/mx-lexr.json" --output "$ROOT/mx-lexr-full" --gpus 5
    ;;
  wait)
    until [ -f "$ROOT/mx-pipeline-complete.json" ]; do
      systemctl --user is-failed --quiet lex-mx-pipeline.service && { echo "pipeline failed" >&2; exit 1; }
      sleep 5
    done
    for other in ${2//,/ }; do
      while [ "$other" != - ] && systemctl --user is-active --quiet "$other"; do sleep 5; done
    done
    shift 2
    exec "$@"
    ;;
  *) sed -n 2,6p "$0"; exit 2 ;;
esac
