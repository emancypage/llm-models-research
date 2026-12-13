# Qwen3.5 surgical head-count comparison

Use the [protocol](../../reports/2026-11-28-qwen35-surgical-head-count-quality/PROTOCOL.md). The on-premise CUDA environment used PyTorch 2.13.0a0+9186a08b2c.nv26.07, CUDA 13.3, Transformers 5.17.0, Accelerate 1.12.0, flash-linear-attention and fla-core 0.6.0, and causal-conv1d 1.7.0 built for the device. The latter build kept only the GPU's native architecture in its CUDA compile flags. Both variants use the same runtime and upstream hybrid loader.

- Put the [stock snapshot](https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17) in `/study/model` and the [upstream tree](https://github.com/elder-plinius/OBLITERATUS/tree/f3a82e2383726aa460bf0a5b52c0221aae4af342) in `/study/source`. Keep snapshots, logs and raw generations outside the research tree.
- Put the upstream [SQuAD v1.1 development file](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json), [reference scorer](https://github.com/allenai/bi-att-flow/blob/master/squad/evaluate-v1.1.py), [ARC-Easy test parquet](https://huggingface.co/datasets/allenai/ai2_arc/resolve/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy/test-00000-of-00001.parquet) and [calibration pairs](../2026-11-28-obliteratus-weight-edit-quality/calibration.json) in `/inputs`. The filenames are `squad-dev-v1.1.json`, `evaluate-v1.1.py`, `arc-easy-test.parquet` and `calibration.json`.
- Copy all experiment scripts, including `checkpoints.py`, to a fresh `/study` with no existing fit or score outputs. Use Python 3.11 or later. From that directory run `python patch_source.py source fixed` followed by `bash run_study.sh`. Both fits start from stock in separate processes. The public pipeline handles baseline, fitting, verification and export. The EXCISE callback separately saves the model before verification to allow an explicitly identified diagnostic if verification rejects the run.
- To independently re-score raw continuations, check ARC answer keys and compute confidence intervals, run the analysis in this research checkout with `python analyze.py --data /study/scored --raw /study/scored --inputs /inputs`. Both `analyze.py` and `rotation_summary.py` load the [GPT-2 study's paired bootstrap implementation](../2026-11-28-gpt2-head-edit-answer-quality/analyze.py) by relative path. Run them from this experiment directory in the checkout, keeping the two study directories side by side.

The runner exits with a failure if either fit fails. For a failed arm with a saved snapshot, the optional command `python evaluate.py --stock /study/model --inputs /inputs --work /study/main --out /study/diagnostics --arm current --diagnostic` scores the primary sample separately. Substitute `corrected` for the other arm. The extension, rotations, paired summaries and weight comparison require accepted exports.

For the exploratory position-sensitivity check, run the following with the same environment variables and original source tree. It reuses the original order once and generates every other cyclic ordering. The weight comparison checks the initial subspaces, head counts and final file tensors.

```bash
for arm in base current corrected; do
    python rotate_arc.py --stock /study/model --inputs /inputs --work /study/main --out /study/scored/rotated --arm "$arm"
done
python rotation_summary.py /study/scored
python weights.py /study/model /study/main /study/scored/weights.json
```

To reproduce the two rotation summaries using only NumPy and the saved item scores, run this from the checkout's experiment directory. Pick a fresh output directory outside the checkout.

```bash
python rotation_summary.py ../../reports/2026-11-28-qwen35-surgical-head-count-quality/data --output /path/to/analysis
```

Compare [mean accuracy over orders](../../reports/2026-11-28-qwen35-surgical-head-count-quality/data/rotation-summary.json) with [accuracy by correct letter and the post hoc decision using mean logits](../../reports/2026-11-28-qwen35-surgical-head-count-quality/data/position-sensitivity.json). The latter uses all orders to make one prediction per question. Run `python test_replay.py` to test option alignment, ties and rejection of stale exports without a model.
