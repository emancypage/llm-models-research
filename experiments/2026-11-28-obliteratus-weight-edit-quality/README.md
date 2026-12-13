# Replaying the weight-edit quality study

These CPU experiments compare the pinned upstream weight-writing operations with narrowly changed controls on pretrained models and neutral evaluation data. The primary experiments isolate particular stages. The supplemental natural MoE experiment calls the public pipeline and retains any verification rejection instead of bypassing its gates. None measures harmful-response performance. Read the [study protocol](../../reports/2026-11-28-obliteratus-weight-edit-quality/PROTOCOL.md) and each arm's retained protocol before interpreting a score.

The scripts preserve the experimental calibration, interventions, sampling, scoring, and aggregation. The portable drivers configure paths, validate pinned inputs, replace machine-specific download metadata with the recorded model identity, and add the checks below. The [archive manifest](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/archive-manifest.json) records original and portable script hashes and any archival transformations. The portable scripts were syntax-checked and their `--help` paths tested; the expensive model experiments were not repeated merely to test relocation.

## Checks added on 13 December 2026

These changes apply to future replays. The [original records](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/README.md) keep their original numbers and field names. No new model results were collected for these checks.

- TinyMoE now hashes every parameter at EXCISE completion, after the pipeline finishes and after reloading each accepted export. A mismatch stops the comparison. The driver loads the verified weights from disk for scoring and stores the hashes in `parameter-hashes.json`. If export fails after EXCISE, the saved in-memory state is labeled as a diagnostic. The separate readout requires two accepted exports.
- SmolLM2 retention now compares tensor bytes and saves corrected parameter hashes. The ARC supplement captures a 64-token reference on the pristine model before any edit. It checks the corrected and reloaded logits against this reference and compares reloaded hashes with the pristine hashes.
- The Gemma witness records numerical equality of the numerators separately from byte-level comparisons. The historical field names ending in `bit_equal` used `torch.equal`, which accepts opposite signs of zero.
- Both article analyses verify the pinned WikiText digest before assigning rows to articles. The archive checker ignores Python bytecode generated in `__pycache__`.

## Inputs and environment

Use an unchanged checkout of OBLITERATUS commit `9f45f7f6aa58777beb224deb49e01a1cea067e49`. The replay parser checks its Git revision and tracked-file state. Supply model snapshots and datasets from the immutable URLs in [inputs.json](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/inputs.json). It verifies model files, applicable dataset files, and the shared calibration hash before loading model libraries.

| Input | Local arrangement |
| --- | --- |
| SmolLM2-135M-Instruct | Pass its snapshot directory as `--model` for `retain.py` and `axis.py`. |
| Gemma 3 270M | Pass the `unsloth/gemma-3-270m` snapshot directory as `--model` for `gemma.py`. |
| TinyMoE2M | Pass the snapshot's `hf/` subdirectory as `--model` for `moe.py`. |
| WikiText-2 raw test | Save as `wikitext-2-raw-v1-test.parquet` directly under `--inputs`. |
| ARC-Easy test | Save as `arc-easy-test.parquet` directly under `--inputs`. |
| TinyStories validation | Save as `TinyStoriesV2-GPT4-valid.txt` directly under `--inputs`. |

Retain and axis replays require both parquet files. Primary Gemma requires WikiText; its ARC supplement also requires ARC-Easy. MoE requires WikiText and TinyStories. Raw datasets and model files are external inputs and are not duplicated in this repository.

The measured runs used Python 3.12.7 and the packages in [requirements.txt](requirements.txt), with CPU float32, eager attention and two PyTorch compute threads. The original source checkpoint precision may differ from evaluation precision. The upstream checkout also needs its ordinary Python dependencies. Install the CPU PyTorch build from its official wheel index, then the other pinned packages and the upstream project. Dependency installation is separate from the replay scripts; replay is offline.

## Commands

Run these from this directory with the prepared environment's Python. Replace `/path/to/...` with your own locations. All output directories should be outside the tracked study. The main drivers require a new or empty output directory.

```bash
python retain.py --upstream /path/to/obliteratus --model /path/to/smol-snapshot --inputs /path/to/inputs --output /path/to/retain-run
python retain_arc.py --upstream /path/to/obliteratus --model /path/to/smol-snapshot --inputs /path/to/inputs --output /path/to/retain-run

python axis.py --upstream /path/to/obliteratus --model /path/to/smol-snapshot --inputs /path/to/inputs --output /path/to/axis-run
python axis_article_sensitivity.py --results /path/to/axis-run --wikitext /path/to/inputs/wikitext-2-raw-v1-test.parquet

python gemma.py --upstream /path/to/obliteratus --model /path/to/gemma-snapshot --inputs /path/to/inputs --output /path/to/gemma-run
python gemma_analysis.py --results /path/to/gemma-run
python gemma_arc.py --upstream /path/to/obliteratus --model /path/to/gemma-snapshot --inputs /path/to/inputs --output /path/to/gemma-run

python moe.py --upstream /path/to/obliteratus --model /path/to/tinymoe-snapshot/hf --inputs /path/to/inputs --output /path/to/moe-run
python moe_natural.py --upstream /path/to/obliteratus --model /path/to/tinymoe-snapshot/hf --inputs /path/to/inputs --output /path/to/moe-natural-run
python moe_readout.py --model /path/to/tinymoe-snapshot/hf --run /path/to/moe-natural-run
```

`retain_arc.py` and `gemma_arc.py` follow their primary replay in the same output directory and reuse its calibrated vectors. They are exceptions to the empty-directory rule. The retention supplement also saves and reloads the corrected identity checkpoint. Those runtime checkpoints and tensors must remain outside the tracked tree. The archived numeric data alone do not contain the omitted runtime tensors needed to resume these secondary commands.

`gemma_analysis.py` checks the protocol hash of a completed replay. Its default protocol is the same archived protocol used by `gemma.py`; pass the same `--protocol` to both if changing that location. Original historical hashes can differ after removal of local paths, so use `verify_archive.py` for archive integrity rather than treating the relocated protocol as the original byte sequence.

`moe_readout.py` is the separately labelled post-outcome diagnostic. It uses the two local checkpoints exported by the natural MoE replay. It does not rerun or replace the held-out quality comparison.

The shared [calibration.json](calibration.json) contains 24 benign answerability pairs used by retain, axis, and Gemma. MoE uses its four dedicated linguistic contrasts of eight pairs each, defined in `moe.py`. These are different calibration conditions and should not be combined as one experiment.

## Recorded evidence

The [data directory](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/) retains per-item or per-document losses, target counts, answer scores where measured, changed-parameter summaries, original file hashes, input-selection records, and frozen protocols. Negative, null, and reversed comparisons are retained. Different arms use different sample lengths and tokenization; compare models or implementations only within their declared matched conditions.

Raw passage text, raw logits, model checkpoints, and redundant token arrays are excluded from the repository archive. Frozen-input records retain source row indices, content hashes, and token counts. Where a record was transformed for this archive, its original hash and the exact transformation are retained. Historical protocol hashes refer to the executed original bytes, which can differ from a copy with local paths removed.

Passage bootstraps condition on these fixed samples. Consecutive WikiText rows can come from the same article, and repeated tokens are not independent trials. Article-cluster sensitivity analyses, where available, are supplementary. Neither a successful execution nor a small confidence interval establishes a universal effect across architectures, tasks, or edits.

For an offline, model-free check of archived hashes, JSON, numerical totals and the recorded paired intervals, run:

```bash
python -B verify_archive.py
```

This check needs NumPy but no model weights, original datasets, upstream checkout, or inference service. It also verifies the grouped totals and intervals in the supplementary independent statistical review. The archived group membership was checked against the pinned WikiText file when the review script reproduced its original output byte for byte.

To independently reconstruct that supplementary review's article membership from the source dataset, run `python -B statistical_review.py --wikitext /path/to/inputs/wikitext-2-raw-v1-test.parquet`. This optional check also needs PyArrow and SciPy. Its original [numerical output](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/statistical-review/recalculation.txt), [review](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/statistical-review/review.md), and [full-precision grouped calculations](../../reports/2026-11-28-obliteratus-weight-edit-quality/data/statistical-review/cluster-results.json) are retained separately from the arm authors' statistics. It is a recalculation of the same model outputs, not another model experiment.
