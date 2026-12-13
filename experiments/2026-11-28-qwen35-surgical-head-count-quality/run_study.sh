#!/bin/bash
# Run inside the offline GPU container, with this study mounted at /study.
set -eu
cd /study
for path in main/current main/corrected scored/primary scored/extension scored/rotated; do
    if [ -e "$path" ]; then
        echo "Existing study output at $path. Use a fresh run directory." >&2
        exit 1
    fi
done
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
export CUBLAS_WORKSPACE_CONFIG=:4096:8 TRITON_CACHE_DIR=/study/triton
export PYTHONPATH=/study/packages:/study/source
for arm in current corrected; do
    if [ "$arm" = corrected ]; then
        export PYTHONPATH=/study/packages:/study/fixed
    fi
    python3 -u fit.py --model /study/model --inputs /inputs --work /study/main --arm "$arm" >"/study/fit-$arm.log" 2>&1
done
export PYTHONPATH=/study/packages:/study/source
for arm in base current corrected; do
    python3 -u evaluate.py --stock /study/model --inputs /inputs --work /study/main --out /study/scored/primary --arm "$arm" >"/study/eval-$arm.log" 2>&1 || exit 3
done
for arm in base current corrected; do
    python3 -u evaluate.py --stock /study/model --inputs /inputs --work /study/main --out /study/scored/extension --arm "$arm" --remaining >"/study/extra-$arm.log" 2>&1 || exit 3
done
