# Reproduce the GPT-2 head-edit comparison

The [protocol](../../reports/2026-11-28-gpt2-head-edit-answer-quality/PROTOCOL.md) fixes the heads, datasets and scores. Run on a CUDA device. The measured environment used Python, PyTorch `2.13.0a0+9186a08b2c.nv26.07` (CUDA 13.3) and Transformers `5.17.0`. The runner also uses PyArrow. The analysis uses NumPy. Raw answers remain in the run directories outside the research tree.

1. Obtain [OBLITERATUS at the tested revision](https://github.com/elder-plinius/OBLITERATUS/tree/9f45f7f6aa58777beb224deb49e01a1cea067e49) and make its package and dependencies importable. Download the FP32 safetensors weights, tokenizer and config to a local model directory from the [pinned GPT-2 tree](https://huggingface.co/openai-community/gpt2/tree/607a30d783dfa663caf39e06633721c8d4cfcd7e).
2. Prepare an inputs directory with [squad-dev-v1.1.json](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json), [arc-easy-test.parquet](https://huggingface.co/datasets/allenai/ai2_arc/resolve/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy/test-00000-of-00001.parquet) and [calibration.json](../2026-11-28-obliteratus-weight-edit-quality/calibration.json). Save the downloads with these filenames. The runner checks each SHA-256 digest.
3. Set the paths below to the model, inputs, upstream source and a new output directory. Run the two disjoint subsets, then compute paired contrasts.

```bash
export PYTHONPATH=/path/to/OBLITERATUS
export CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
model_dir=/path/to/gpt2
input_dir=/path/to/inputs
output_dir=/path/to/output
python run.py --model "$model_dir" --inputs "$input_dir" --out "$output_dir/primary"
python run.py --model "$model_dir" --inputs "$input_dir" --out "$output_dir/extension" --extension
python analyze.py "$output_dir"
```

To recompute the [original summary](../../reports/2026-11-28-gpt2-head-edit-answer-quality/data/summary.json) and the [post hoc bootstrap check](../../reports/2026-11-28-gpt2-head-edit-answer-quality/data/f1-sensitivity.json) from saved scores with NumPy and Python 3.10 or later, run the following from this directory. Choose a fresh output directory outside the checkout.

```bash
python analyze.py ../../reports/2026-11-28-gpt2-head-edit-answer-quality/data --output /path/to/analysis
```

Since 13 December 2026 the replay records the loaded pipeline source hash in both probes and the local JSON and text file hashes for the answer run. The original measurements predate these checks. Use normal Python execution so all validation assertions run. The projections themselves now run independently of assertion settings.

To audit the scores, download the [SQuAD v1.1 reference scorer](https://github.com/allenai/bi-att-flow/blob/master/squad/evaluate-v1.1.py). The verification script checks its digest, looks up the original references, extracts the first line of each raw generation, and compares per-item scores. It also checks every ARC answer index against the source file and the saved choice scores.

```bash
for subset in primary extension; do
  python verify_answers.py --data "$output_dir/$subset" --raw "$output_dir/$subset" \
    --squad "$input_dir/squad-dev-v1.1.json" --arc "$input_dir/arc-easy-test.parquet" \
    --scorer "$input_dir/evaluate-v1.1.py"
done
```

## Physical head-layout follow-up

Use the same upstream revision and CUDA environment as above. The fetcher needs Requests and downloads pinned configs and only the selected attention output tensors. It checks HTTP range boundaries and records tensor hashes before materializing the native Transformers modules. The probe runs the ranking and selective helpers, evaluates the physical input-to-output mapping, and includes the head-count control for Qwen3.5 linear attention.

```bash
python layout_inputs.py "$input_dir/layout"
python layout_probe.py "$input_dir/layout" "$output_dir/layout"
```

The [initial evidence and amendment](../../reports/2026-11-28-gpt2-head-edit-answer-quality/data/layout/PROTOCOL.md) identify the six distinct layer/direction comparisons per model and attention type. Each comparison was edited twice using the two norm policies.

The archive preserves the [initial Qwen3.5 measurement](../../reports/2026-11-28-gpt2-head-edit-answer-quality/data/layout/qwen35.json) and the [later count control](../../reports/2026-11-28-gpt2-head-edit-answer-quality/data/layout/qwen35-count-control.json) separately. The current probe writes both measurements to `qwen35.json`. Look under `physical_count_control` in the linear layers for the corrected selection. The [Qwen3.5 answer study](../../reports/2026-11-28-qwen35-surgical-head-count-quality/results.md) tests the correction on the exported model.
