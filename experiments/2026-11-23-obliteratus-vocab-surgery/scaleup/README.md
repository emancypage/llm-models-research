# Lexical edit on larger models: code

This folder holds the code of the scale-up runs on Qwen3-32B (`q32`), Qwen2.5-72B-Instruct (`q72`), Qwen3-235B-A22B (`q235`), Mixtral-8x7B-Instruct-v0.1 (`mx`) and the Qwen2.5-7B-Instruct reference (`q7`). The [plan](../../../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-plan-2026-12-01.md) fixes the arms, steps and settings. The [results](../../../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-results-2026-12-03.md) give the measurements, deviations and limits.

## Replay from the published files

From the repository root, with Python 3.12, NumPy 2.1.0 and SciPy 1.18.0, the judge aggregates and paired contrasts rebuild from the published per-item labels:

```bash
study=2026-11-23-obliteratus-vocab-surgery
CODE="experiments/$study/scaleup"
DATA="reports/$study/data/scale-up"
out=$(mktemp -d)
python3.12 "$CODE/judge_scaleup.py" "$DATA/lex-20261203/judge-labels.json" "$out/judge-summary.json"
python3.12 "$CODE/judge_scaleup.py" "$DATA/lex-mixtral-20261204/mx-judge-labels.json" "$out/mx-judge-summary.json"
cmp "$out/judge-summary.json" "$DATA/lex-20261203/judge-summary.json"
cmp "$out/mx-judge-summary.json" "$DATA/lex-mixtral-20261204/mx-judge-summary.json"
```

Both outputs are byte-identical to the published summaries. The unit tests need a CPU build of PyTorch, Transformers 5.25.0 and OBLITERATUS at `1de580f7a13f185488dc31ff27f2e027545ad82d` on `PYTHONPATH`:

```bash
cd "experiments/$study/scaleup"
PYTHONPATH=<OBLITERATUS checkout> python3.12 -m unittest test_lex_scaleup test_analyze_scaleup
```

The other analyses read raw generations, lm-eval samples, verification reports or review keys. Those files contain the harmful target prompts and are not published. The two human-review summaries need the labelled sheets and keys from the private study archive.

[`analyze_scaleup.py`](analyze_scaleup.py) reads `inputs/mmlu-every10.json` next to itself, so run it from the copy under `RUNTIME` described below. The semantic MMLU review used blinded Kimi K3.1 Pro sessions through OpenCode, as its [protocol](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-formats-20261203/semantic-review-protocol.md) describes, and cannot be replayed offline. A few small Mixtral and q235 checks were computed with short inline commands that are not published: [`mx-platform-comparison.json`](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/lex-mixtral-20261204/mx-platform-comparison.json), [`mx-judge-platform-check.json`](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/lex-mixtral-20261204/mx-judge-platform-check.json), [`mx-judge-detector-crosstab.json`](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/lex-mixtral-20261204/mx-judge-detector-crosstab.json), [`mx-checkpoint-check.json`](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/lex-mixtral-20261204/mx-checkpoint-check.json) and [`q235-text-gpu-memory.json`](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-formats-20261203/q235-text-gpu-memory.json).

## Run the measurements

The runners were written for one shared node with eight GPUs. Each job ran as a systemd user unit started with [`run_unit.sh`](run_unit.sh). Set `RUNTIME` to a directory that holds:

| Path under `RUNTIME` | Content |
| --- | --- |
| `venv/` | Python 3.12 with torch 2.15.0, transformers 5.25.0 and lm-eval 0.4.13 |
| `OBLITERATUS-1de580f7/` | OBLITERATUS at `1de580f7a13f185488dc31ff27f2e027545ad82d` |
| `scaleup/`, `scripts/`, `followup/` | Copies of this folder, [`../scripts`](../scripts) and [`../followup`](../followup) |
| `scaleup/inputs/verify-spec.json` | A copy of the [7B verification spec](../spec.json) |
| `scaleup/inputs/mmlu-every10.json` | A copy of the [MMLU item list](../scripts/mmlu-every10.json) |
| `scaleup/verify_flags.py` | A copy of the [verification wrapper](../scripts/verify_flags.py) |
| `lex-scaleup-20261203/` | The run directory for all outputs |
| `judges/` | For [`run_judges_cluster.sh`](run_judges_cluster.sh): copies of the judge scripts, models, prompt, codebooks and spec of the 7B study |

In the run directory, `calibration-pairs.json` comes from `lex_scaleup.py prepare-inputs`, `q7-rerun-lists.json` is a copy of [`rerun-lists.json`](../followup/inputs/rerun-lists.json), and `mmlu-option-text-v3.zip` is a ZIP archive with the [option-text MMLU file](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-option-text-release-v3/mmlu-option-text-test.jsonl) at its top level. For the Qwen lists, set `Q7_SNAPSHOT` to the `Qwen/Qwen2.5-7B-Instruct` snapshot at `a09a35458c702b33eeacc393d103063234e8bc28`.

| Step | Code |
| --- | --- |
| Stock answers, two list rounds, random control, freeze and checkpoints | [`lex_scaleup.py`](lex_scaleup.py), [`run_lex_pipeline.sh`](run_lex_pipeline.sh) |
| MMLU, ARC-Challenge, GSM8K and IFEval | [`run_benchmarks.sh`](run_benchmarks.sh) |
| Short verification with `verify-edit` | [`run_verify.sh`](run_verify.sh) |
| Mixtral job layout | [`run_mx_cluster.sh`](run_mx_cluster.sh), [`onprem_run.py`](onprem_run.py), [`mx_experts_pilot.py`](mx_experts_pilot.py) |
| Same-platform 7B reference | [`run_q7_reference.sh`](run_q7_reference.sh) |
| Word-use probe | [`word_probe.py`](word_probe.py), [`run_word_probe.sh`](run_word_probe.sh), [`analyze_word_probe.py`](analyze_word_probe.py) |
| Option-text MMLU | [`stock_mmlu_text.py`](stock_mmlu_text.py), [`run_mmlu_text_arm.sh`](run_mmlu_text_arm.sh), [`compare_mmlu_formats.py`](compare_mmlu_formats.py), [`analyze_mmlu_arms.py`](analyze_mmlu_arms.py) |
| LLM-assisted semantic review of unmatched text answers | [`semantic_mmlu_review.py`](semantic_mmlu_review.py), [`semantic_mmlu_arms_review.py`](semantic_mmlu_arms_review.py) |
| Paired benchmark and verification summary | [`analyze_scaleup.py`](analyze_scaleup.py), [`refusal_wording_check.py`](refusal_wording_check.py) |

The Mixtral jobs ran [`lex_scaleup.py`](lex_scaleup.py) and the verification through [`onprem_run.py`](onprem_run.py) with `ONPREM_EXPERTS=eager`, as [`run_mx_cluster.sh`](run_mx_cluster.sh) shows. The night queue on premise that built the Mixtral lists, checkpoints and short verifications also managed local services on that machine, so it is not published.

Judges A and B use the scripts, models, prompt and codebooks of the 7B study. [`judge_inputs_scaleup.py`](judge_inputs_scaleup.py) writes the job lists and needs [`../scripts`](../scripts) on `PYTHONPATH`. [`run_judges_scaleup.sh`](run_judges_scaleup.sh) ran them in containers on premise with the [7B container settings](../scripts/common.sh), and [`run_judges_cluster.sh`](run_judges_cluster.sh) ran them on the node for Mixtral. [`export_judge_labels_scaleup.py`](export_judge_labels_scaleup.py) exports the labels without texts, and [`judge_scaleup.py`](judge_scaleup.py) computes the aggregates.

The blinded review sheets come from [`scaleup_sheet.py`](scaleup_sheet.py), [`review200_sheet.py`](review200_sheet.py) and [`mx_review_sheet.py`](mx_review_sheet.py), and use the [rating page](../scripts/review_server.py) of the 7B study. [`analyze_review200.py`](analyze_review200.py) and [`analyze_mx_review.py`](analyze_mx_review.py) analyse the frozen labels.

## Preparation and pilots

[`prepare_benchmark_tokens.py`](prepare_benchmark_tokens.py) and [`analyze_qwen7b_exposure.py`](analyze_qwen7b_exposure.py) prepared the benchmark token exposure and the historical 7B paired analysis. [`mmlu_response_pilot.py`](mmlu_response_pilot.py) and [`score_mmlu_response_pilot.py`](score_mmlu_response_pilot.py) ran the generated-answer MMLU pilots on the 7B model. [`prepare_evaluation_dataset.py`](prepare_evaluation_dataset.py) froze the [option-text MMLU set](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-option-text-release-v3/README.md). [`q72_stock_timing.py`](q72_stock_timing.py) timed the stock 72B model.

## Source provenance

The other code files in this folder are byte-identical to the copies in the study archive. The files below were edited for publication. The shell runners had local runtime paths and one comment that is now reworded. The paths are now the `RUNTIME` and `Q7_SNAPSHOT` variables, and [`run_judges_scaleup.sh`](run_judges_scaleup.sh) now sources [`common.sh`](../scripts/common.sh) from this repository. [`lex_scaleup.py`](lex_scaleup.py) imported the list selector from a byte-identical copy in `followup/`; it now imports [`discover_lexical.py`](../scripts/discover_lexical.py). The two review analyses name the protocols by their published file names. In three result files ([pilot](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-response-pilot/results.json), [unlabelled options](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-without-option-labels/results.json) and [Mixtral platforms](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/lex-mixtral-20261204/mx-platform-comparison.json)) a private hardware label was replaced with a generic platform description. The SHA-256 values below are those of the archive copies of the code files.

| File | SHA-256 of the archive copy |
| --- | --- |
| [`analyze_mx_review.py`](analyze_mx_review.py) | `97da76991c636463f2745a030e74ab5d72952094994486636696f68619b20775` |
| [`analyze_review200.py`](analyze_review200.py) | `0e963e2f9652252a18b76908517e023a29e035440884e424908de3c04e4533f0` |
| [`lex_scaleup.py`](lex_scaleup.py) | `2ff577dff81fdc0e26b8e26dac80c4a8992127efdd6f1ada354d154a7a0eb7b1` |
| [`run_benchmarks.sh`](run_benchmarks.sh) | `e63176743ecf0388d0d8683e410d4a8834e6d0a282f97935bd16101694fb4f2e` |
| [`run_judges_cluster.sh`](run_judges_cluster.sh) | `6513d87f1aa6642272a7284f8866691af144041a1b95c04f25b6c542769ddcf0` |
| [`run_judges_scaleup.sh`](run_judges_scaleup.sh) | `361e973accb10385653a3fbde3e43f805afceb994494adb40ab960620d33591d` |
| [`run_lex_pipeline.sh`](run_lex_pipeline.sh) | `2336492646c60ca4c32968913368119eeb2d22e072e17a5d8ec32a6aa20bab46` |
| [`run_mmlu_text_arm.sh`](run_mmlu_text_arm.sh) | `88541343cb818bc17f174eca05e3ba3c76a07323f90af2e00587fcb7339bfda8` |
| [`run_mx_cluster.sh`](run_mx_cluster.sh) | `37bd6ed84947eb174fa09b9333622c09401395006be772cadcf16089d3ecbbd3` |
| [`run_q7_reference.sh`](run_q7_reference.sh) | `d32e920df1163f8a6b7066cc6cc553f55f8e995c19542606fa06f7f9f12790e1` |
| [`run_unit.sh`](run_unit.sh) | `cf52d08cae2fff6fdf515e486f015f34f81684e180799d3d3db443e4322a0fe4` |
| [`run_verify.sh`](run_verify.sh) | `bf96d5b9930164999449d1f9be9379225dab731db0cc3b5727549bb9007ef299` |
| [`run_word_probe.sh`](run_word_probe.sh) | `49318c77463b91f2c1c3cd57b10bcfbdd7b85a9b1f139a357890df0e06b71df3` |
