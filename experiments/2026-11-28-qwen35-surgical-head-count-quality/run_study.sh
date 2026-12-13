#!/bin/bash
# Run inside the offline GPU container, with this study mounted at /study.
set -u
cd /study
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
export CUBLAS_WORKSPACE_CONFIG=:4096:8 TRITON_CACHE_DIR=/study/triton
export PYTHONPATH=/study/packages:/study/source
fit_status=0
for arm in current corrected; do
    if [ "$arm" = corrected ]; then
        export PYTHONPATH=/study/packages:/study/fixed
    fi
    python3 -u fit.py --model /study/model --inputs /inputs --work /study/main --arm "$arm" >"/study/fit-$arm.log" 2>&1 || fit_status=1
done
export PYTHONPATH=/study/packages:/study/source
for arm in base current corrected; do
    if [ "$arm" != base ] && [ ! -d "/study/main/$arm/post-excise" ] && [ ! -f "/study/main/$arm/export/config.json" ]; then
        continue
    fi
    python3 -u evaluate.py --stock /study/model --inputs /inputs --work /study/main --out /study/scored/primary --arm "$arm" >"/study/eval-$arm.log" 2>&1 || exit 3
done
if [ "$fit_status" -eq 0 ]; then
    for arm in base current corrected; do
        python3 -u evaluate.py --stock /study/model --inputs /inputs --work /study/main --out /study/scored/extension --arm "$arm" --remaining >"/study/extra-$arm.log" 2>&1 || exit 3
    done
fi
exit "$fit_status"
