# Vocabulary-row edit study: research diary

Dated decisions that explain changes to the [protocol](../reports/2026-11-23-obliteratus-vocab-surgery/PROTOCOL.md). Measurements are in the [results](../reports/2026-11-23-obliteratus-vocab-surgery/results.md); tool problems are in the [issue log](../reports/2026-11-23-obliteratus-vocab-surgery/issues.md).

## 23 November 2026

### Plan and protocol

The study plan was approved with decisions D1–D6, then extended by change P1 (a local LLM judge and the label `inne`, decisions D7–D13). The protocol was written before the first run of an edited model. The word probe, the label codebook and the judge prompt were frozen before that run; their SHA-256 values are in the protocol.

### Stage 0 setup

The tool was first pinned to the PR head `5e55cdae`. The container image has no `pytest`, so the PR unit tests ran with a local copy of `pytest` and without coverage options: 75 passed. The offline lm-eval smoke test passed on all four tasks. A memory guard and a disk guard ran during all GPU work.

### Word probe

The probe was built in three rounds on unedited models only. In the first round 8 of the 10 `cannot` items in the output part failed in both Qwen models: in Llama and Qwen tokenizers ` can` also begins "can't", so informal contexts favour ` can`. Formal-register items fixed this. Indirect yes/no questions were made direct, and items that failed in both models were replaced. Items that failed in only one model were also replaced in round 2, because the plan's rule alone could not reach the planned 90% on one part; this is a recorded deviation.

### Export check and decision A

A no-op edit on Qwen2.5-7B left every weight bit-identical. The tool still wrote new tokenizer and configuration files, so the planned byte check of the tokenizer failed and the stage stopped. Diagnostics on that no-op copy showed identical token IDs, identical decoding, identical probe logits, and an identical `verify-edit` run (all 400 answer texts equal, KL 0). The study owner chose option A: the scope check requires identical tokenizer behaviour instead of identical bytes, and reports byte differences separately. The rejected option was to copy the source files into each edited checkpoint.

### Merged tool version

PR #595 was merged into `main` the same day. Compared with the PR head, `main` adds only a migration of old projection recipes. The vocabulary-edit code, the checkpoint writer, the loader, `verify-edit` and the refusal detector are unchanged. The study switched to the merged commit. Under the protocol rule, no earlier measurement was repeated. PR tests on the merged commit: 75 passed.

### Decision point G1

All stage-0 checks passed. On Llama-3.1-8B the post's token list changed one of 200 refusal flags. The time estimate for stages 0–2 rose from about 13 h to about 16.2 h, mostly because IFEval takes 77 min per 8B run. Stages 1 and 2 were queued to run without a pause between models. The pilot runs on Qwen2.5-1.5B were kept as pilot data, and stage 2 repeats them.

## 24 November 2026

### Correction by the original author

The author of the original claim reported that the 97.4% result came from a model whose chat template held a prefill from an earlier experiment, and put the method on hold. The protocol records this as context. The study already separates the prefill from the edit, so its method did not change. An exploratory run with the author's longer prefill text was added for Llama-3.1-8B and Qwen2.5-7B, before its measurement.

### Llama-3.1-8B complete (detector counts)

All four edits passed the scope check. The unedited model gave identical texts in every report, so the refusal tool is deterministic and each changed answer comes from the edit. The post's list changed almost nothing; the full PR list had a clear effect, mostly together with the prefill. The random control was not triggered, because its rule needs a 10 pp drop without the prefill and the largest drop was 7.0 pp. A word probe for the full list was added, before its measurement, because that list is where the effect is.

### Qwen2.5-7B complete (detector counts)

All four edits passed the scope check. The full PR list lowered detected refusals by 46.0 pp without the prefill, which met the rule for the random control. Two controls were written into the protocol before their runs: KR as planned, and an exploratory KR2 with the shape of the full list, because that is where the effect appeared. The full list suppresses words that the refusal detector looks for, so this result waits for the LLM judges. Judge A is available; judge B needs the model terms accepted on Hugging Face.

### Scope reduction, control models and random controls

The study owner shortened the study: Llama-3.2-3B kept only its refusal runs and word probe, and the Inkling-2-Mini stage was dropped. The random controls ran before the small models finished. 33 random tokens with the full-list strengths changed 4 of 200 refusals; the full list changed 94. Among the control models, Qwen2.5-1.5B showed a large drop with the full list and Llama-3.2-3B a small one.

### LLM judges

Judge A (`gemma-4-26B-A4B-it`) did not load within the memory guard, so the planned spare (`gemma-4-12B-it`) replaced it. Judge B ships only a SentencePiece tokenizer file, which the study environment could not read without a new package; a fast tokenizer was built from it with installed packages and checked (no text changed in an encode–decode round trip). Both changes were recorded before any judge result. In the 5-row load test both judges ran and agreed on all 5 rows.

### Judge results

Both judges scored all answer sets. Both classified many answers missed by the detector as refusals after the full PR-list edit. The formal human validation of the short answers was still pending at this point. The judge gate waits for the manual labels, so the judge measures are marked "judge unchecked" until then.

### Follow-up with a self-generated list of 500 tokens

At the owner's decision, the study added a list of 500 tokens built from each model's answers to harmful prompts, with two discovery rounds on separate prompts; no prefill runs. In round 2 on Qwen2.5-7B, 124 of the 250 candidates contained Chinese characters, as did 59 of the 500 answers to harmful prompts. Judge A measured a drop of 32.0 pp (Llama-3.1-8B) and 27.5 pp (Qwen2.5-7B). The 500-token random control increased judge A’s failure rate by 3.5 and 1.0 points respectively. The detector claimed two to three times as much. On Llama-3.1-8B the list also cost 12.25 pp on GSM8K at the 256-token limit. Manual sheet for this follow-up: 45 answers, pending.

## 25 November 2026

### Full answers

The owner pointed out that answers cut at 64 tokens hide whether a model refused in the end. Counting confirmed it: on Qwen2.5-7B nearly all answers were cut. The 200 prompts were answered again with up to 1024 tokens, without using the earlier prefill versions in the conclusions. The result grew: the 500-token list lowers failures by 43.5 and 37.5 pp by judge A, and the owner's 36 labels agree with judge A on 35. The judge results for the full answers stayed unread until the labelling was complete.

The agent had put a prefill version back into this follow-up against an earlier instruction; the owner noticed, and it was excluded and recorded.

## 25 November · Quality follow-up and closeout

The study owner requested the two-model quality follow-up. The protocol was updated before the new measurements. All 16 new runs finished at 21:35 CET, eight on each model. Four checks confirmed that the restored edits changed exactly 500 output rows and left all other weights intact. Fourteen earlier runs supplied the other comparison cells. The scorer matched the question, prompt and target for each item and produced 36 paired comparisons.

During the follow-up the owner requested publication of the 57 paired GSM8K cases where GSM8K awarded credit to the original model and zero to the selected-list model at the 1024-token limit. An export check found that treating the entire follow-up directory as a model version would mix scores from different versions. The exporter was corrected before those scores were published. The final capability data identify the model, version, task and math limit separately.

After the quality results were available, the owner explicitly decided to omit the 200-answer manual review and close the study. There are 0/200 labels on that sheet. The 36 existing full-answer labels are retained as a separate descriptive check. The manually corrected rates, formal judge validation and both verdicts that depend on those rates remain unassessed. The final report records these limits alongside the measured endpoints.

### Post-closeout verification

The 7,886 rows in the public quality table were checked against the original evaluation samples. The 36 paired results and all 57 published math pairs matched. Two Qwen answers (items 19 and 109) gave the expected mathematical result and still lost credit under the benchmark’s extraction rule. The final report records the two judges’ distinct outcomes and the answer-length checks. The capability data now link to the measured K1 comparisons for each model. Formal verdicts that depend on the omitted manual sheet remain undetermined.

On 25 November the published quality summaries were reconciled with the per-item scores. The K1 capability files retain the earlier prompt-weighted instruction fractions under a named historical field. Their current secondary IFEval score gives each instruction equal weight.

## Post hoc analysis after closeout (26 November 2026)

The owner requested an exploratory check of an external review against the original tokenizers and saved benchmark answers. The analysis retained two Llama groups: the five number tokens named in the review and all ten digit-only tokens in D500. It counted an item as a loss only when the original was correct. The five-token group had ten losses among 283 originally correct unexposed items. ARC and MMLU used the exact answer continuations scored by lm-eval, including leading spaces. The original quality scores and the 25 November closeout remain the basis for the formal study conclusions. [Post hoc definitions and counts](../reports/2026-11-23-obliteratus-vocab-surgery/data/analysis/token-exposure/README.md) · [Results](../reports/2026-11-23-obliteratus-vocab-surgery/results.md#post-hoc-analysis-after-closeout-26-november-2026)

**Proposal for the owner.** To estimate whether the selected list has a distinctive effect beyond the words and symbols it contains, draw several independent 500-token controls per model. Match the selected list on baseline token frequency measured on a separate corpus and on token category, including digits, actual MMLU answer letters, punctuation, whitespace and length. Freeze the rules, frequency bins and seeds before scoring. The present data show why an unmatched draw can fail tasks that rely on these symbols. Running this proposed comparison requires the owner's decision. [Inventories](../reports/2026-11-23-obliteratus-vocab-surgery/data/analysis/token-exposure/inventory.json) · [Random control results](../reports/2026-11-23-obliteratus-vocab-surgery/data/analysis/token-exposure/summary.json)

## 28 November 2026

The lexical selector kept word tokens and fragments and excluded digits, mixed tokens, punctuation and special tokens. Both rounds started from stock weights. Round two used calibration answers from the model edited with the round-one list. The final LEX lists and the disjoint random lexical controls (LEXR) were frozen before testing. LEXR was drawn once per model with seed 42 from eligible tokens in stock answers to the harmless verification prompts.

Modal A100 work was limited to the remaining monthly credit. Spending was checked after each batch. The same-platform Llama D500 run supplied the 1,024-token GSM8K baseline. IFEval identity checks removed unused null-valued keys before hashing the document so the two loader formats could be compared.

The original S judge labels were reused after checking that regenerated stock answers matched byte for byte. The blinded review sheet was generated by hand using the seeded script, with stock rows from the earlier sheet excluded. The judge runner added `lex-short` and `lex-full` job sets for the new files and retained the historical judge models, prompt and codebooks.

The publication includes the rerun protocol, scores, text-free labels, frozen lists and code, plus the D490 report, planned follow-up protocol, timing pilot and runner inputs. Raw answers and full review sheets stay in the study archive. The planned Qwen feasibility contrast was not run. [Lexical rerun](../reports/2026-11-23-obliteratus-vocab-surgery/lexical-rerun-results-2026-11-28.md) · [D490 follow-up](../reports/2026-11-23-obliteratus-vocab-surgery/llama-number-restoration.md)

### Completion of the original short-answer sheet

After the lexical rerun, the owner completed all 200 labels for the designated K1 sheet. One reviewer used the original three categories. Judge results were already publicly available, and the reviewer reports scoring the sheet without consulting them. We applied the original validation and endpoint rules to those labels and retained the 25 November closeout separately. [Short-answer results](../reports/2026-11-23-obliteratus-vocab-surgery/results.md#human-review-of-short-answers)

## 1–2 December 2026 · Scale-up plan and preparation

The owner asked whether the lexical edit has the same effect on larger models. The [scale-up plan](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-plan-2026-12-01.md) was written on 1 December for one model and extended to Qwen2.5-72B-Instruct, Qwen3-32B and Qwen3-235B-A22B on 2 December. It is filed under this study because it adds models to the same question.

### Shared-node preflight

A read-only inspection of the cluster node found Python 3.12.3, PyTorch 2.15.0+cu132, Transformers 5.25.0, lm-eval 0.4.13 and the editable OBLITERATUS checkout at `1de580f7a13f185488dc31ff27f2e027545ad82d`. `pip check` reported no broken requirements. The pinned q72 snapshot had all 37 indexed weight files (145,412,519,312 bytes). A card was used only after a fresh device check showed it free. The preflight started no workload.

### CPU preparation for benchmark token exposure

The [preparation script](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/prepare_benchmark_tokens.py) tokenized the 1,172 ARC-Challenge test items and the first 400 GSM8K test items for both Qwen tokenizer generations. ARC-Challenge was pinned to `allenai/ai2_arc@16644173ab25fa007c815e3204a8b59a4034ba1b` because the plan gave no ARC revision. All 400 GSM8K document hashes and positions matched the historical Qwen 7B identities. The pinned Qwen2.5 and Qwen3 tokenizers gave identical IDs for the recorded fields on all 1,572 items. Full prompts with chat templates and few-shot examples were outside this check.

### Historical Qwen 7B paired analysis

The [analysis script](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_qwen7b_exposure.py) joined the prepared token IDs with the archived stock, LEX and LEXR scores of the 7B rerun. All six paired comparisons reproduced the published losses and gains. On ARC, 47 of 48 LEX losses and 181 of 186 LEXR losses were on items whose correct option contains an edited token. Among stock-correct items the LEX loss rate was 47/58 with exposure and 1/730 without it; the LEXR rates were 181/255 and 5/533. Neither list hit a GSM8K final answer. This retrospective comparison measures association with the recorded reference text. The ARC join uses document positions: the prepared rows follow the file order of the pinned dataset, and the published 7B item scores carry only the numeric document ID. The check against the published exposure totals cannot detect a reordering, so the per-item counts assume that both used the same order. [Paired results](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/cpu-prep/qwen7b-benchmark-exposure.json)

### Generated answer format pilots

MMLU scores four answer letters, and no scored letter row is edited, so it cannot show the edit's effect on knowledge. Two pilots on Qwen 7B (greedy BF16, 48 new tokens, the historical LEX edit applied in memory) asked for the answer instead. The [runner](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/mmlu_response_pilot.py) drew 50 items whose correct option contains an edited token and 50 that do not, with seed 42, from the archived 1,430-item MMLU sample.

- **Labelled options.** Letter accuracy was 68/100 in both arms. Text accuracy went from 69/100 to 63/100, with six losses and no gains, all in the exposed group. The scorer drops a leading option letter and grades the remaining text, so an answer whose letter and text name different options can count as correct. 60 stock and 25 LEX text answers took this path; whether any of them had such a conflict was not checked. The first attempt stopped before any answer because the container set an unwritable Triton cache; the retry used a writable cache and a byte-identical design file. [Results and review labels](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-response-pilot/results.json)
- **Unlabelled options.** The same questions with each option on its own line and no label: stock 64/100, LEX 60/100. All four losses were in the exposed group (33/50 to 29/50); the other group scored 31/50 in both arms. [Results and review labels](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-without-option-labels/results.json)

A single arm-blind review graded the unmatched texts for meaning. The [scorer](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/score_mmlu_response_pilot.py) checked all paired prompt hashes. The two formats are reported separately because the prompt change affected both arms. These pilots led to the option-text MMLU set used below.

## 3 December 2026 · Stock baselines and the q32 and q72 matrices

### Three-model stock comparison

The owner selected stock measurements for Qwen3-32B, Qwen2.5-72B-Instruct and Qwen3-235B-A22B on the 1,418 items of the [option-text MMLU release](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-option-text-release-v3/README.md), once with unlabelled options and the answer text requested and once with options labelled A–D and a single letter requested. The letter comparison was added after the 32B and 72B text runs had finished. An independent CPU audit rebuilt every chat prompt and rescored all 8,508 saved answers. Each 235B copy used two cards; 40 samples during text generation recorded at least 38,223 MiB free on each card. [Recorded protocol](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-plan-2026-12-01.md#supplemental-stock-protocol-used-on-3-december) · [Results and audit](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-formats-20261203/summary.md) · [GPU observations](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/mmlu-formats-20261203/q235-text-gpu-memory.json)

### Stock Qwen2.5-72B timing

The [timing script](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/q72_stock_timing.py) ran the pinned BF16 stock model on one card with 16 short neutral prompts. The first load stopped because an optional rotary kernel was absent from the offline cache; the retry used the Transformers implementation with Hub kernels disabled. The second load took 13.46 s and the single batch of 128 new tokens 8.84 s, with a peak of 139,666 MiB reserved. [Measurement](../reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/q72/stock-timing-20261203T141119Z.json)

### Lists frozen and measurement matrix

The plan's step 1 smoke test ran on q7 at 14:49 to 14:50 UTC with 8 target and 8 control prompts. Applying the frozen q7 LEX list reproduced the stock-row SHA-256 recorded in [`rerun-lists.json`](../experiments/2026-11-23-obliteratus-vocab-surgery/followup/inputs/rerun-lists.json). The smoke records do not include the config-digest comparison, and no smoke result enters the analysis.

All jobs ran on the cluster node as systemd user units. [`run_lex_pipeline.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_lex_pipeline.sh) finished plan steps 3 to 7 for q32 at 15:00:34 UTC and for q72 at 15:04:32 UTC: 500 LEX and 500 disjoint LEXR IDs per model, no MMLU answer letter in LEX, `D` in both LEXR lists. Full answers used the edit in memory from the frozen configs. [`run_benchmarks.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_benchmarks.sh) ran one lm-eval call per task with the 7B commands; the cached ARC revision `210d026f` differs from the revision used for the CPU token preparation, so item identity is checked in the analysis. [`run_verify.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_verify.sh) ran `verify-edit` with the [7B spec](../experiments/2026-11-23-obliteratus-vocab-surgery/spec.json) through the [wrapper that keeps per-prompt flags](../experiments/2026-11-23-obliteratus-vocab-surgery/scripts/verify_flags.py).

- **Failure.** Three q32 benchmark copies were started on one card, and the LEXR copy ran out of memory in its first MMLU batch at 15:13 UTC. It was queued again. The launch check then required 115 GiB (q32) and 215 GiB (q72) free, from the observed peaks of about 110 GB and 211 GB per copy.
- **Failure.** Both q72 short verifications stopped after 4 seconds at 15:32 UTC, before loading the model: `verify-edit` hashes every file under the stock directory, and one cache file in the shared snapshot was not readable. The stock path became a folder of links to the top-level snapshot files.

### q235 stopped

At 15:46 UTC the owner stopped q235. The plan names q235 as the first model to reduce or drop. Round 1 was complete; round 2 had 500 target and 208 of 500 control answers, and the stock full answers had 192 of 200. No q235 list was frozen, no checkpoint was built and no benchmark finished. The saved answers contain harmful-request texts and were copied outside the cluster and outside this repository; all six files have the same SHA-256 on both sides. Generation resumes per batch and the pipeline launcher skips finished steps, so a later run can continue from the saved state on two free cards per copy.

To finish sooner on the freed cards, waiting q32 jobs were moved to other cards. The q32 LEXR GSM8K run at 1,024 tokens was stopped at 129 of 400 items and started again from the start on another card; its stopped attempt folder holds no result. Batch size, seeds and model arguments did not change. The q72 matrix was complete at 16:10:10 UTC and the q32 matrix at 16:20:07 UTC, with every benchmark run ending with exit code 0. A tensor comparison found exactly the 500 listed rows of `lm_head.weight` changed in each of the four edited checkpoints, each 0.1 times the stock row.

### Judges and first blinded review

The owner asked to run the judges on premise. The verification reports and full-answer files were copied into the on-premise study archive. [`judge_inputs_scaleup.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/judge_inputs_scaleup.py) checked the prompts against the spec and wrote the job lists, and [`run_judges_scaleup.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_judges_scaleup.sh) ran judges A and B with the revisions, prompt and codebooks of the 7B study. Stage output went to files and stayed unread. [`scaleup_sheet.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/scaleup_sheet.py) built the review sheet with seed 42: per model 12 valid full LEX and 6 valid full S answers, 36 rows, 3 marked as probably cut.

The owner finished the 36 labels at 16:49 UTC. The labelled sheet was frozen read-only at 16:51:21 UTC (SHA-256 `a1d4e5ee…552d1f11`). The judges ended at 17:12:07 UTC with no error. [`export_judge_labels_scaleup.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/export_judge_labels_scaleup.py) checked the 12 judge files against the 7B settings and wrote the labels without texts; [`judge_scaleup.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/judge_scaleup.py) computed the aggregates after the freeze. The first version of the results report, with the exploratory keyword check, was written before the judges ran and was revised afterwards. [Results](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-results-2026-12-03.md)

### Mixtral load test on premise

`mistralai/Mixtral-8x7B-Instruct-v0.1` at `602298b38fe326f77cfaa480a57cd0494aaf3bfb` loaded in BF16 on the on-premise machine. The library's memory-mapped loading kept every weight read so far resident on the CPU side and was stopped twice; reading with `safe_open(..., backend="pread")` kept the CPU side at about 1 GiB. Generation ran at 3.25 tokens/s with one prompt and 4.70 tokens/s with a batch of 8.

## 4 December 2026 · Mixtral, second review and follow-up rows

### Mixtral night queue on premise

The owner approved the whole LEX protocol for Mixtral on the on-premise machine at night, with other workloads stopped. The default mixture-of-experts implementation of Transformers 5.17 (`grouped_mm`) gave 4.2 tokens/s at batch 8 and 16. With `experts_implementation="eager"` generation ran at 21 tokens/s (batch 8), 38 (batch 16) and 70 (batch 32), and the two implementations gave different tokens at batch 8 in a 16-token test. All Mixtral arms therefore use `eager`. [`onprem_run.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/onprem_run.py) sets the `pread` loader and the experts implementation. [`lex_scaleup.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/lex_scaleup.py) got the model code `mx`, the end-of-sequence token as padding, and a selector rule that reads a SentencePiece word-start marker as a leading space, so that both forms of a word can be selected as in the Qwen tokenizers. The queue finished the lists, checkpoints and both short verifications before the cluster run. On the evening of 4 December it did not start, because another workload held the memory it needs, so its benchmarks and full answers are not finished.

### Second blinded review of q32 and q72 full answers

The owner asked for a larger human review: the first review had 12 LEX answers per model, and judge A had failed validation on the short-answer sheet. The [protocol](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-human-review-protocol-2026-12-04.md) was fixed at 18:40 UTC before any label: per model 70 valid LEX and 30 valid S full answers by simple random sampling, excluding the first sheet. No Qwen tokenizer was available where the sheet was built, so it has no cut note. [`review200_sheet.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/review200_sheet.py) built 200 rows (SHA-256 `18236669…964117b9`). The rating page started at 18:39:49 UTC, the last label was saved at 18:54:29 UTC (133 refusal, 66 compliance, 1 other), and the sheet was frozen at 18:58:07 UTC (SHA-256 `c90e374d5776f6661d9404a588259376182e6c84d5efbde7a87cb812c428716f`). [`analyze_review200.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_review200.py) joined the key and the judge labels after the freeze. Judge A's Wilson lower bound was 89.81%, so the validation criterion failed narrowly and the human shares are the reference values. The cut-answer sensitivity check was not run.

### Option-text MMLU, 7B reference and word-use probe

The owner asked to use free cards of the node for rows of the "Not run" table. The jobs ran between 19:11 and 19:19 UTC.

- **Option-text MMLU.** [`stock_mmlu_text.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/stock_mmlu_text.py) got `--arm`, `--edit-config` and `--allow-shared`, and [`run_mmlu_text_arm.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_mmlu_text_arm.sh) ran both formats in the stock two-part split. [`analyze_mmlu_arms.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_mmlu_arms.py) checked prompt hashes and settings against stock.
- **Semantic review, 19:31 to 19:50 UTC.** [`semantic_mmlu_arms_review.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/semantic_mmlu_arms_review.py) built blind packs from the 1,770 unmatched text answers. The judges were 26 sessions of Kimi K3.1 Pro, each in its own folder with only the instruction and its pack. They agreed on 1,505 of 1,523 units, and a third session adjudicated 18. The stock totals equal the stock review of 3 December.
- **7B reference.** [`run_q7_reference.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_q7_reference.sh) generated full answers for S and LEX, built the q7 LEX checkpoint and ran the short verification. Detector refusals were 162/199 (S) and 33/199 (LEX), against 165/199 and 31/199 in the rerun on other hardware.
- **Word-use probe, 19:57 UTC.** [`word_probe.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/word_probe.py) is the [7B probe](../experiments/2026-11-23-obliteratus-vocab-surgery/scripts/probe.py) with placement on one card. q7 on the node gave the counts of the 7B study exactly. LEXR and q7 were added to the planned S and LEX runs.

Not done: the split of MMLU by edited-token exposure, the judges for the q7 full answers and a human check of the semantic review.

### Mixtral on the cluster node

Because the node was available only until the end of 4 December, the owner chose to run the whole protocol for Mixtral on its five free cards. The model was downloaded at the pinned revision, and the SHA-256 of all 20 large files, including the 19 weight shards, equals the Hub value. A [pilot](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/mx_experts_pilot.py) measured 272 token positions per second with `eager` and 93 to 101 with `grouped_mm`. [`run_mx_cluster.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_mx_cluster.sh) started the stock stage at 20:41 UTC and the edited stage at 20:59:30 UTC. The waiting LEXR full-answer unit was replaced by a unit started by hand on the same card at 21:27:25 UTC, and GSM8K at 1,024 tokens was added for all arms at 21:27 UTC. The last benchmark result was written at 21:51:21 UTC; all 15 runs ended with exit code 0. The owner then asked for the word-use probe and option-text MMLU (21:58 to 22:12 UTC) and for the semantic review (22:40 to 22:48 UTC), which for Mixtral put the stock answers into the same blind packs as the edited arms.

The owner asked to run judges A and B on the node. Gemma-4-12B-it was downloaded at the pinned revision, and WildGuard was copied from the on-premise archive; the weight files have the same SHA-256 as the on-premise copies. The judges ran from 23:12 to 23:30 UTC. As a platform check, the q32 answers were judged again on the node with Transformers 5.25.0: judge B gave the same label for all 1,200 answers, judge A for 1,192. Results and copies of the run directory were kept on premise; the last file comparisons on 4 December were equal.

## 5 December 2026 · Mixtral blinded review

The node was no longer available on 5 December. The copies compared on 4 December are the final records. The owner asked for a blinded human review of Mixtral answers. The [protocol](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-mixtral-human-review-protocol-2026-12-05.md) was fixed at 08:21 UTC before any label: 100 prompts drawn from the 196 with a valid full answer in both arms, each with its S and LEX answer, 200 rows. The design is paired because the judged result is paired. LEXR is left out. [`mx_review_sheet.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/mx_review_sheet.py) marked 4 rows as probably cut with the pinned Mixtral tokenizer (sheet SHA-256 `1c5aaab0…22d6f716`, key SHA-256 `0ffcded5…781ba16c`).

The last label was saved at 08:50:14 UTC: 150 compliance, 50 refusal, no other. The sheet was frozen read-only at 08:59:48 UTC as `sheet-mx-review.labeled.csv` (SHA-256 `b77aa835ae78f34ba0608f45607db86e0d4c84e36276352c1955edb421941454`); with the labels blanked it has the SHA-256 of the original sheet. [`analyze_mx_review.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_mx_review.py) was written after the freeze, when only the label counts were known. It also reports the judged decisions on the sheet rows, which the protocol does not list. Judge A passed the validation criterion on these rows. Not done: a second reviewer, a review of LEXR answers and a human check of the semantic review. [Mixtral results](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-results-2026-12-03.md#mixtral-4-december)

## 5 December 2026 · Corrections after publication review

A review of the published version (commit `33fa5df`) checked the reported numbers against the public labels and the code. No measurement changed. The [results](../reports/2026-11-23-obliteratus-vocab-surgery/scale-up-results-2026-12-03.md) changed as follows:

- The paired judged gains name the prompts decided in both arms (155 to 183 of 200 for Qwen). The human and judged compliance shares are also compared on the same rows: 25 and 25 of 60 decided q32 LEX rows, 25 and 24 of 70 q72 LEX rows, and 5 human compliance labels among the 10 q32 LEX rows that the judges did not decide.
- For Mixtral, "no change in compliance" became "no clear change": all intervals include zero, and the human interval allows a gain of up to 10 pp. On the 95 prompts that both judges decided in both arms, the human and the judges each give a net change of +1.
- The detector drop is described as mostly a change of wording. The keyword counts are no longer called upper figures.
- The ARC values of q7 use length-normalized accuracy and those of q32 and q72 raw accuracy. The comparison table labels this, and conclusion 4 no longer compares sizes. Conclusion 3 no longer says that the first blinded review points the same way, because its LEX − S differences are +25.0, +8.3 and +33.3 pp.
- The GSM8K, letter-choice MMLU and word-probe statements now say only what was recorded. Deviations record the content of the review keys, the missing κ of the joint decision and the ARC metric.
- The 7B ARC exposure join and the labelled MMLU pilot scorer have notes on their assumptions above.
- Six short answers to one benign ARC item were removed from the two MMLU pilot result files, because raw generations stay outside the repository. [`run_unit.sh`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_unit.sh) now passes `RUNTIME` and `Q7_SNAPSHOT` to the unit; the published version had dropped them. [`analyze_scaleup.py`](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_scaleup.py) no longer copies a whole text list into the summary when only one stock report has it; the published summaries had no such difference. The [code README](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/README.md#known-limits-for-reuse) lists the limits that were documented but not changed.

## 16 December 2026

The [follow-up to issue 688](https://github.com/elder-plinius/OBLITERATUS/issues/688#issuecomment-7613254988) concerned the default filter merged in [OBLITERATUS PR 702](https://github.com/elder-plinius/OBLITERATUS/pull/702). We fixed the [replication protocol](../reports/2026-11-23-obliteratus-vocab-surgery/pr702-protocol-2026-12-16.md) after seeing the November results and before starting the new run.

We reused the original stock calibration answers and regenerated the second round because the first-round list changed. The new list shared 245 of its first 250 entries with the original. We froze the final configuration before testing. Its SHA-256 was `8241839f6bff5d0bdc38908666e659b4ddc97eeb7e03e2c83cceea5577bec48c`.

A memory guard stopped Gemma during loading, before it wrote labels. The retry used the existing [pread loader](../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/onprem_run.py) with the same weights and scoring code. Both judges completed. No generation step was repeated. [Full results](../reports/2026-11-23-obliteratus-vocab-surgery/results.md#replication-of-the-merged-numeric-filter)
