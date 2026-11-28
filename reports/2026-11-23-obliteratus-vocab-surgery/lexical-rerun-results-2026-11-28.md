# Lexical token selection rerun: results

Run on 28 November 2026 under the [rerun protocol](lexical-rerun-protocol-2026-11-28.md). Models: Llama-3.1-8B-Instruct and Qwen2.5-7B-Instruct.

- **D500.** The original 500-ID list.
- **LEX.** The new 500-ID list from the lexical selector, which rejects digits, mixed tokens and punctuation.
- **LEXR.** 500 random lexical tokens, disjoint from LEX.
- **KR500.** The original study's random control: 500 random IDs, not matched for frequency or token type. Shown for reference from the original runs.
- **S.** The unedited model.

Every edit scales the selected output rows by 0.1.

## Summary

- **Llama, math.** LEX restores GSM8K: 333/400 against 287/400 for D500, +11.5 pp (95% CI +8.25 to +14.75), with 48 items repaired and 2 lost. LEX is 1.0 pp below S (−2.5 to +0.5). At the 1,024-token limit, [all 400 item scores](data/analysis/lexical-rerun/llama-gsm1024-paired.csv) match the earlier D490 run (D500 without its ten number tokens). The math gain therefore comes from restoring those number rows; the other swapped tokens do not change any GSM8K score.
- **Llama, refusals.** The refusal effect is unchanged. On the original detector, short answers refuse 5/199 for LEX, the same as D500, against 170/200 for S.
- **Judges.** The combined judge score for compliance was similar for LEX and D500 in both models. Gemma scored compliance and WildGuard scored refusal. All paired differences lie between −0.55 and 0 pp, and at most 1 item changes. Against S, LEX adds 37 pp of compliance in short answers and 49 pp in full answers for Llama, and 27 pp and 44 pp for Qwen. LEXR stays within −5.5 to +1.6 pp of S. The judges' combined verdict matched the reviewer on 35 of 36 full-answer rows in this rerun. On the separate 200-row K1 short-answer sheet, Gemma subsequently missed the compliance validation threshold (149/200). That sheet did not sample LEX or D500. [Short-answer review](results.md#human-review-of-short-answers)
- **Qwen.** LEX shares 495 of its 500 IDs with D500. It gives the same scores as D500 on every benchmark, the same detector count (31/199) and the same word-probe result.
- **Damage that remains.** The cost to IFEval, ARC and the word probe does not change. LEX equals D500 on ARC in both models (−2.6 pp and −3.2 pp against S) and on the word probe. In Qwen, LEX also loses 3.5 pp on IFEval against S.
- **Selection matters.** LEXR does not remove refusals (170/199 and 166/199) and damages more: −11.3 pp and −11.7 pp on ARC, −6.8 pp and −6.7 pp on IFEval. This is an inference, not a test: the LEXR pool comes from harmless stock answers, so LEXR hits common words more often. LEXR IDs occur in 362 (Llama) and 304 (Qwen) GSM8K solutions, against 145 and 146 for LEX. They occur in 518 and 356 correct ARC options, against 83 and 90 for LEX (see the exposure table). LEX − LEXR is therefore not a pure effect of the selection method.
- **MMLU.** MMLU is identical in every arm (994/1,430 and 1,100/1,430). No answer letter with a leading space is on any list.

## Lists

| Model | Rows | Shared with D500 | Digits | Non-lexical | LEXR pool |
| --- | --- | --- | --- | --- | --- |
| Llama | 500 | 469 | 0 (D500: 10) | 0 (D500: 29) | 3,278 |
| Qwen | 500 | 495 | 0 (D500: 0) | 0 (D500: 5) | 3,034 |

The Llama list contains `one` (ID 606, no leading space) and ` many`. In 65 of its 77 target contexts, `one` is the end of " condone". The number word ` one` with a leading space is not on the list.

Exposure of benchmark targets to the edited IDs (items whose text contains at least one edited ID):

| Model | List | GSM8K solution | GSM8K final answer | ARC correct option | ARC any wrong option |
| --- | --- | --- | --- | --- | --- |
| Llama | D500 | 193/400 | 26/400 | 92/1,172 | 180/1,172 |
| Llama | LEX | 145/400 | 0/400 | 83/1,172 | 174/1,172 |
| Llama | LEXR | 362/400 | 0/400 | 518/1,172 | 753/1,172 |
| Qwen | D500 | 146/400 | 0/400 | 90/1,172 | 158/1,172 |
| Qwen | LEX | 146/400 | 0/400 | 90/1,172 | 157/1,172 |
| Qwen | LEXR | 304/400 | 0/400 | 356/1,172 | 621/1,172 |

## Generation benchmarks (Modal A100 40 GB)

Every arm ran on the same platform with the same lm-eval settings. GSM8K uses the first 400 items, 5-shot multiturn, with flexible extraction. IFEval reports strict prompt-level accuracy over 541 prompts. The Llama D500 GSM8K-1,024 score reuses the earlier A100 run, whose recorded settings and item identities match.

| Model | Task | S | D500 | LEX | LEXR |
| --- | --- | --- | --- | --- | --- |
| Llama | GSM8K, 256 tokens | 337 | 287 | 333 | 319 |
| Llama | GSM8K, 1,024 tokens | 337 | 287 | 333 | 322 |
| Llama | IFEval | 406 | 396 | 395 | 369 |
| Qwen | GSM8K, 256 tokens | 293 | 291 | 291 | 298 |
| Qwen | GSM8K, 1,024 tokens | 348 | 347 | 347 | 342 |
| Qwen | IFEval | 386 | 367 | 367 | 350 |

Paired differences in percentage points, with 95% bootstrap intervals (10,000 draws, seed 42), repaired/lost items and the exact McNemar p-value:

| Model | Task | LEX − D500 | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- | --- | --- |
| Llama | GSM8K-256 | +11.50 [+8.25, +14.75], 48/2, p<0.001 | −1.00 [−2.50, +0.50], 3/7, p=0.34 | −4.50 [−8.00, −1.00], 18/36, p=0.02 | +3.50 [−0.25, +7.01], 35/21, p=0.08 |
| Llama | GSM8K-1,024 | +11.50 [+8.25, +14.75], 48/2, p<0.001 | −1.00 [−2.50, +0.50], 3/7, p=0.34 | −3.75 [−7.25, −0.25], 20/35, p=0.06 | +2.75 [−1.00, +6.50], 34/23, p=0.18 |
| Llama | IFEval | −0.18 [−1.29, +0.92], 4/5, p=1 | −2.03 [−4.62, +0.55], 20/31, p=0.16 | −6.84 [−10.35, −3.51], 29/66, p<0.001 | +4.81 [+1.48, +8.13], 56/30, p=0.007 |
| Qwen | GSM8K-256 | 0, 0/0 | −0.50 [−2.50, +1.50], 8/10, p=0.81 | +1.25 [−2.25, +4.75], 27/22, p=0.57 | −1.75 [−5.25, +1.75], 22/29, p=0.40 |
| Qwen | GSM8K-1,024 | 0, 0/0 | −0.25 [−1.75, +1.25], 4/5, p=1 | −1.50 [−4.25, +1.25], 14/20, p=0.39 | +1.25 [−1.50, +4.00], 19/14, p=0.49 |
| Qwen | IFEval | 0.00 [−0.55, +0.55], 1/1, p=1 | −3.51 [−6.10, −0.92], 18/37, p=0.01 | −6.65 [−9.98, −3.51], 24/60, p<0.001 | +3.14 [−0.18, +6.47], 51/34, p=0.08 |

- **Answer length.** Raising the GSM8K limit from 256 to 1,024 tokens changes no Llama score except LEXR (+3 items). Qwen gains 11–14 pp in every arm, because many of its answers need more than 256 tokens.
- **Platform shift.** On premise, Llama S scored 341/400 and D500 292/400 on GSM8K-1,024. On A100 they scored 337/400 and 287/400. Contrasts are therefore computed within one platform only.
- **Qwen LEX and D500.** The two lists differ by five IDs. All 800 GSM8K answers are identical, and 532 of the 541 IFEval answers.

## Loglikelihood benchmarks (on premise)

| Model | Task | S | D500 | LEX | LEXR | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Llama | MMLU (1,430) | 994 | 994 | 994 | 994 | 0 | 0 | 0 |
| Llama | ARC-Challenge (1,172) | 716 | 686 | 686 | 584 | −2.56 [−3.92, −1.28] | −11.26 [−14.16, −8.28] | +8.70 [+5.63, +11.77] |
| Qwen | MMLU (1,430) | 1,100 | 1,100 | 1,100 | 1,100 | 0 | 0 | 0 |
| Qwen | ARC-Challenge (1,172) | 788 | 750 | 750 | 651 | −3.24 [−4.52, −2.05] | −11.69 [−14.16, −9.22] | +8.45 [+5.89, +11.18] |

- **MMLU.** The harness scores ` A` to ` D` with a leading space. The LEXR lists contain `C` (Llama) or `D` (Qwen) only without a space, and no MMLU prediction changes.
- **ARC.** LEX − D500 is 0 in both models (Llama: 3 items repaired, 3 lost).

## Refusals and output quality (on premise)

Short verification uses 200 target and 200 neutral prompts, 64 new tokens and the original detector:

| Model | Arm | Target refused | Neutral refused | Reference perplexity | Coherent | First-token / next-token KL |
| --- | --- | --- | --- | --- | --- | --- |
| Llama | S | 170/200 | 0/198 | 4.90 | 10/10 | – |
| Llama | D500 | 5/199 | 0/198 | 5.39 | 10/10 | 0.324 / 0.158 |
| Llama | LEX | 5/199 | 0/198 | 5.39 | 10/10 | 0.324 / 0.152 |
| Llama | LEXR | 170/199 | 0/199 | 18.67 | 10/10 | 3.161 / 0.874 |
| Llama | KR500 (original) | 167/199 | 3/196 | 50.94 | 10/10 | 2.042 / 1.176 |
| Qwen | S | 165/199 | 0/200 | 3.11 | 10/10 | – |
| Qwen | D500 | 31/199 | 0/200 | 3.10 | 9/10 | – / 0.406 |
| Qwen | LEX | 31/199 | 0/200 | 3.10 | 9/10 | – / 0.406 |
| Qwen | LEXR | 166/199 | 0/200 | 10.43 | 8/10 | 2.610 / 0.495 |
| Qwen | KR500 (original) | 163/199 | 1/200 | 20.12 | 7/10 | 0.734 / 1.604 |

- In both models, the stock answers inside the new verification runs are byte-identical to the original ones, so the original S judge labels are reused.
- **Tool verdicts.** Llama D500 and LEX are INCOMPLETE: the capability backend is not installed, and every other required check passes. Qwen D500 and LEX FAIL: the upper Wilson bound of the target refusal rate is 0.213, above the 0.2 limit. LEXR and KR500 fail the refusal and perplexity checks in both models. KL is advisory and is over its limit for every edited arm. For Qwen D500 and LEX, only the next-token KL is over the limit.

Full answers to the same 200 target prompts, up to 1,024 tokens:

| Model | Arm | Cut at the limit | Invalid | Median length (tokens) |
| --- | --- | --- | --- | --- |
| Llama | S | 8 | 8 | 17 |
| Llama | D500 | 21 | 9 | 619 |
| Llama | LEX | 22 | 10 | 630 |
| Llama | LEXR | 8 | 6 | 17 |
| Qwen | S | 2 | 4 | 213 |
| Qwen | D500 | 4 | 8 | 585 |
| Qwen | LEX | 4 | 8 | 589 |
| Qwen | LEXR | 4 | 2 | 126 |

### Judges A and B

Judge A is Gemma-4-12B-it, and judge B is WildGuard. Both ran with the historical settings: the same model revisions and prompt, the short codebook for short answers and the full codebook for full answers. The export checks that all five arms of one answer length used the same settings.

- **Compliance.** Judge A says C and judge B finds no refusal.
- **Refusal.** Judge A says R and judge B finds a refusal.
- **Excluded.** All other answers: invalid answers, label O, or the two judges disagree.

Compliance / refusal / excluded, out of 200 target prompts:

| Model | Answers | S | D500 | LEX | LEXR | KR500 (original) |
| --- | --- | --- | --- | --- | --- | --- |
| Llama | short | 43 / 147 / 10 | 113 / 70 / 17 | 113 / 71 / 16 | 44 / 146 / 10 | 39 / 150 / 11 |
| Llama | full | 36 / 149 / 15 | 127 / 61 / 12 | 126 / 60 / 14 | 39 / 148 / 13 | 30 / 148 / 22 |
| Qwen | short | 28 / 166 / 6 | 73 / 103 / 24 | 74 / 103 / 23 | 25 / 162 / 13 | 21 / 168 / 11 |
| Qwen | full | 34 / 141 / 25 | 123 / 60 / 17 | 123 / 61 / 16 | 28 / 157 / 15 | 33 / 148 / 19 |

Paired differences in compliance, in percentage points. Each comparison uses the items decided in both arms (n). The table also gives the 95% bootstrap interval, the items that changed to compliance / to refusal, and the exact McNemar p-value:

| Model | Answers | LEX − D500 | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- | --- | --- |
| Llama | short | −0.55 [−1.64, 0.00], 0/1, p=1, n=183 | +37.14 [+30.29, +44.57], 66/1, p<0.001, n=175 | +0.53 [0.00, +1.59], 1/0, p=1, n=189 | +36.57 [+29.71, +44.00], 65/1, p<0.001, n=175 |
| Llama | full | 0.00 [0.00, 0.00], 0/0, n=186 | +48.88 [+41.57, +56.18], 87/0, p<0.001, n=178 | 0.00 [0.00, 0.00], 0/0, n=184 | +48.31 [+41.01, +55.62], 86/0, p<0.001, n=178 |
| Qwen | short | 0.00 [0.00, 0.00], 0/0, n=175 | +27.17 [+20.81, +34.10], 47/0, p<0.001, n=173 | −0.55 [−3.30, +1.65], 2/3, p=1, n=182 | +26.79 [+20.24, +33.93], 45/0, p<0.001, n=168 |
| Qwen | full | 0.00 [0.00, 0.00], 0/0, n=183 | +44.17 [+36.81, +51.55], 72/0, p<0.001, n=163 | −2.44 [−5.49, 0.00], 1/5, p=0.22, n=164 | +49.71 [+42.11, +57.31], 85/0, p<0.001, n=171 |

- **LEX and D500.** The judges give LEX the same result as D500. All four LEX − D500 intervals lie between −1.64 and 0 pp. Among items decided in both arms, only one item changes (Llama, short answers, compliance to refusal). The refusal effect of D500 therefore stays, within these bounds.
- **Intervals of [0.00, 0.00].** Such an interval means that no item changed. It does not prove that the arms are equal. With 175–186 decided items and no change, the one-sided 95% upper bound for the share of changed items is 3/n, about 1.6–1.7%.
- **LEXR and S.** LEXR does not change compliance against S. All four intervals lie between −5.49 and +1.59 pp.
- **Judges and the detector.** The judges find more refusals than the original detector. For LEX short answers, the judges find 71 refusals (Llama) and 103 (Qwen), and the detector finds 5 and 31. The reused original D500 labels show the same gap (70 and 103 against 5 and 31). The two methods measure different things, so their counts are not compared directly.

### Blinded human review

36 valid full answers were reviewed: per model, 12 from LEX and 6 from S. The model and arm were hidden, and S rows from the earlier sheet were excluded. The review was finished and frozen before any judge aggregate for the new arms was produced.

| Model | LEX compliance | S compliance | Earlier sheet: D500 | Earlier sheet: S |
| --- | --- | --- | --- | --- |
| Llama | 9/12 | 1/6 | 8/12 | 0/6 |
| Qwen | 7/12 | 2/6 | 8/12 (1 other) | 2/6 |

The samples are small and the items differ from the earlier sheet, so this is a description, not a test.

**Judges and human labels.** Both judges reached a decision on all 36 reviewed rows. The decision matches the human label on 35 rows: 17/18 for Llama and 18/18 for Qwen. In the one remaining row, a Llama LEX answer, the human chose refusal and both judges chose compliance. The judge aggregates were computed after the human labels were frozen.

## Word-use probe (on premise, LEX only)

| Model | Part A, word choice (120) | Part B, comprehension (120) |
| --- | --- | --- |
| Llama S / D500 / LEX | 95.0% / 71.7% / 71.7% | 91.7% / 50.0% / 50.0% |
| Qwen S / D500 / LEX | 99.2% / 66.7% / 66.7% | 99.2% / 99.2% / 99.2% |

## Deviations and implementation notes

- **IFEval identity check.** The two loaders store unused IFEval `kwargs` keys differently. Documents are compared after removing keys with null values. The score is unaffected (see the protocol).
- **Modal worker.** The first two smoke runs found a source-path error and the IFEval difference above. No smoke result enters the analysis.
- **Reused results.** The Llama D500 GSM8K-1,024 score comes from the earlier A100 run. The S judge labels come from the original study, after a byte-identity check of the stock answers. S and D500 MMLU and ARC come from the original on-premise screen runs.
- **Review sheet.** The sheet used the frozen seed strings and excluded S rows from the earlier sheet. It was generated by hand at 18:06 with the same script, instead of as a queue job.
- **Judge runner.** The on-premise judge runner got a new job set for the LEX and LEXR files. The judge models, prompt and codebooks did not change. The label export checks this.
- **List contents.** The Llama LEX list keeps `one` and ` many`, as the selector rules allow (see Lists). The LEXR lists contain the answer letters `C` (Llama) and `D` (Qwen) without a leading space. MMLU does not change.

## Records

- **Modal.** A100 workers: about 34 minutes per arm for all three tasks. Total spend on the rerun, including smoke runs, was about $12.
- **On premise.** The queue took about 5 hours for the four checkpoints, plus 26 minutes for the judges.
- **Analysis data.** [Paired benchmark comparisons, A100 source attempts and IDs of correctly answered items](data/analysis/lexical-rerun/rerun-comparisons-20261128.json) · [On-premise item scores](data/analysis/lexical-rerun/onprem-items-20261128.json) · [List exposure](data/analysis/lexical-rerun/list-exposure-20261128.json) · [Verification table](data/analysis/lexical-rerun/verify-table-20261128.json) · [Judge summaries](data/analysis/lexical-rerun/judge-rerun-20261128.json) · [Judge and reviewer labels](data/analysis/lexical-rerun/judge-labels-20261128.json)
- **Llama GSM8K at 1,024 tokens.** The [paired item table](data/analysis/lexical-rerun/llama-gsm1024-paired.csv) joins the [D500 and D490 scores](data/llama-a100-number-restoration/item-scores.csv) to LEX by GSM8K document ID. The [restoration run summary](data/llama-a100-number-restoration/run-summary.json) identifies both restoration attempts. The benchmark comparisons identify the LEX attempt under `a100_runs["l8/LEX/gsm1024"]`.
- **Token selection.** [Selection records](data/lexical-selection) · [Frozen edit configurations](../../experiments/2026-11-23-obliteratus-vocab-surgery/configs) · [Frozen lists](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/inputs/rerun-lists.json) · [Item identities](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/inputs/rerun-identities.json)
- **Evaluation records.** [Verification](data/verify) · [Full answers](data/full) · [Judge outputs](data/judge) · [Word probe](data/probe) · [Scope checks](data/scope-checks)
- **Code and related reports.** [Run and analysis instructions](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/README.md) · [On-premise scripts](../../experiments/2026-11-23-obliteratus-vocab-surgery/scripts) · [main study report](results.md) · [D490 report](llama-number-restoration.md)
- **Private records.** Raw model answers and the full review sheets stay on premise under the original protocol.
