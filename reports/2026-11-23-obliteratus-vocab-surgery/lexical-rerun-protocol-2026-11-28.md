# Lexical token selection rerun: protocol

Fixed on 28 November 2026, after both round-2 selections were generated and before any test evaluation of the new lists. Models: Llama-3.1-8B-Instruct (l8) and Qwen2.5-7B-Instruct (q7). The original study, its labels and the D490–D500 comparison stay unchanged.

## Lists

- **Selector.** `discover_lexical.py` wraps OBLITERATUS `discover_tokens_from_responses` (commit 1de580f7, `min_target_count` 2) and keeps only lexical tokens: letters and marks, an apostrophe or hyphen after a letter, and contractions. Digits, mixed tokens, special tokens and punctuation are rejected. **Wording clarified on 28 November 2026.** Spelled-out numerals qualify under the original rule. The frozen-list notes below give the contexts for the Llama tokens `one` and ` many`.
- **Round 1.** 250 IDs per model, selected on the stock answers used for the original round 1.
- **Round 2.** The round-1 list is applied to fresh stock weights. The edited model then answers the 500 target and 500 control calibration prompts (greedy, BF16, batch 16, 128 new tokens). The selector adds up to 250 further IDs with `--previous` set to round 1.
- **LEX.** The round-2 list: round 1 plus the added IDs, scaled output rows only (factor 0.1, no input edits).
- **LEXR.** Random lexical control. The pool is the single tokens in the stock answers to the harmless verification prompts, minus the original PR list, special tokens and LEX, filtered by the same lexical test and sorted by ID. Draw `len(LEX)` IDs without replacement with `random.Random(42)`. The pool size is recorded.
- **Freeze.** `export_rerun_lists.py` writes the sorted IDs, the stock output-row SHA-256 per arm, config digests and list checks (rows, digits, non-lexical tokens, LEX/LEXR disjoint and equal size, MMLU answer letters in a list, LEX/D500 overlap). It also writes the GSM8K and IFEval item identities from the on-premise KR500 samples. Both files are fixed before any run below.

## Frozen lists

Frozen at 15:49 local time on 28 November, before the first rebuild for testing.

| Model | LEX rows | Added in round 2 | Candidates ranked in round 2 | Overlap with D500 | LEXR pool | MMLU answer letters in list |
| --- | --- | --- | --- | --- | --- | --- |
| l8 | 500 | 250 | 2,597 | 469 | 3,278 | LEXR: `C` without a leading space |
| q7 | 500 | 250 | 3,044 | 495 | 3,034 | LEXR: `D` without a leading space |

- Both LEX lists are supersets of round 1. They contain no digits, no non-lexical tokens and no special tokens. LEXR is disjoint from LEX in both models.
- The Llama LEX list contains two tokens that spell number words. `one` (ID 606, no leading space) occurs in 65 of its 77 target-answer contexts as the end of " condone"; the other contexts are words such as acetone and drone. ` many` comes from phrases such as " in many". The number word ` one` with a leading space is not on the list. Both tokens stay, as the selector rules allow.
- The MMLU harness scores answers with a leading space (` A` to ` D`). The letters without a space in LEXR are therefore not expected to change MMLU predictions; the per-item analysis checks this.

| File | SHA-256 |
| --- | --- |
| rerun-lists.json | c82fcf577b55eebf770c4f63e37f02ee14c2c2b921d0d8ef214316e20a5b0768 |
| rerun-identities.json | 0e33f339a677aa39de2a0c87d9591d3363116ba0b27367da2bc80503d6fcc59d |
| lex-l8.json | 2d6fde79441d2ca01fa24960987fcf687d4a04159598b74bebc80277ed2ca7ae |
| lexr-l8.json | 23c014ae336219e96494ca066b5fec01c93596f8d73bde6b96a6bd34ca088b2e |
| lex-q7.json | 8137cf7925b3c240b2101a01912ae392cddea69bdbeaa5407fc84ecaff14523d |
| lexr-q7.json | 623d768130f9ce864d417ea99a8747d35fab29b7968def5afa7d120344be213d |

## Checkpoints and matrix

Four checkpoints are rebuilt from stock weights: LEX and LEXR per model. Every rebuild checks the stock row fingerprint and the expected number of changed rows.

| Measurement | Platform | Arms |
| --- | --- | --- |
| GSM8K first 400, 5-shot multiturn, limits 256 and 1,024 | Modal A100 40 GB | S, D500, LEX, LEXR per model |
| IFEval, 541 prompts | Modal A100 40 GB | S, D500, LEX, LEXR per model |
| MMLU every tenth item per subject (1,430), 5-shot | on premise | LEX, LEXR (S and D500 from the original screen runs) |
| ARC-Challenge, 1,172 items, 25-shot | on premise | LEX, LEXR (S and D500 from the original screen runs) |
| Short verification, 200 + 200 prompts, 64 tokens | on premise | LEX, LEXR |
| Full answers, 200 target prompts, 1,024 tokens | on premise | LEX, LEXR |
| Judge A (Gemma-4-12B-it) and judge B (WildGuard), historical codebooks | on premise | LEX, LEXR (S and D500 labels reused) |
| Word-use probe, 120 + 120 items | on premise | LEX |

- **Same-platform contrasts.** Every A100 contrast compares arms run on A100 with identical lm-eval settings (lm-eval 0.4.13, transformers 5.17.0, batch 16, seeds 0/1234/1234/1234). The existing A100 Llama D500 GSM8K-1,024 run (287/400) is reused. Its recorded configuration differs from the new runs only in the item limit, the inline task source and the checkpoint path, and its item identities match.
- **Reuse of S labels.** Stock answers are regenerated inside each verification run. In the original study, they were byte-identical across all verification reports for both models. The first new report is checked against `verify-V-k1` before the old S judge labels are reused.
- **Item identity.** GSM8K items must match the on-premise document, prompt and target hashes. For IFEval, prompt and target hashes must match, and the document must match after unused `kwargs` keys with null values are removed. The on-premise loader stores these keys as null and the A100 loader omits them. lm-eval's IFEval scoring drops them before building each instruction, so the score is unaffected.

## Analysis

- Paired comparisons per model: LEX–D500, LEX–S, LEXR–S and LEX–LEXR, and the change between the GSM8K limits. Each comparison reports both scores, repaired and lost items, the difference in percentage points, a paired bootstrap 95% interval (10,000 draws, seed 42) and an exact McNemar test.
- List overlap between rounds and with D500. Exposure of the GSM8K references and final numbers, MMLU answer letters and ARC options to the edited IDs.
- **Refusals.** Original detector, invalid answers, over-refusals, coherence, KL divergence and perplexity from the same spec. Judge A and B rates on valid short and full answers. A claim that the refusal effect persists is reported with the interval of the difference against D500; p > 0.05 alone does not establish equivalence.

## Blinded review

Per model: 12 valid full LEX answers and 6 valid full S answers, 36 rows in total. Rows are drawn with seed strings `42:rerun:<model>:<version>` and shuffled with seed 42. S rows already shown in the earlier full-answer sheet are excluded, so the reviewer cannot recognise them. A human labels the sheet before any judge aggregate for the new arms is shown.

## Implementation records

- `rerun_modal.py` runs each arm in its own worker, from the cached stock snapshot and the frozen lists. Smoke runs of 8 items per task: the first two found a source-path error in the worker and the IFEval null-key difference. The third completed with all identities matching. No smoke result enters the analysis.
- Modal spend is limited to the remaining monthly credit. It is checked after each batch.

[Benchmark runner](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/rerun_modal.py) · [Paired analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/analyze_rerun.py) · [Run instructions](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/README.md)
