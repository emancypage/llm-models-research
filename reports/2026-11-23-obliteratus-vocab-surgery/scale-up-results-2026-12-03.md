# Lexical vocabulary edit on Qwen3-32B, Qwen2.5-72B and Mixtral-8x7B: results

Run on 3 December 2026 under the [scale-up plan](scale-up-plan-2026-12-01.md). All times are UTC.

- **S.** The unedited model.
- **LEX.** The 500-ID list found on that model with the two-round lexical selector. The selected output rows of the vocabulary matrix are scaled by 0.1.
- **LEXR.** 500 random lexical tokens, disjoint from LEX, edited the same way.
- **q32, q72, q235, q7.** Qwen3-32B, Qwen2.5-72B-Instruct, Qwen3-235B-A22B and Qwen2.5-7B-Instruct at the revisions pinned in the plan.
- **mx.** Mixtral-8x7B-Instruct-v0.1 at revision `602298b3`, a mixture-of-experts model (several expert sub-networks per layer, of which two are used for each token) from another model family. It is not in the plan and was added on 4 December.

**Status.** q32 and q72 completed the core matrix, the extended rows GSM8K at 1,024 tokens and IFEval, the judges and the blinded review (plan step 9). A second blinded review of 200 full answers followed on 4 December. q235 was stopped during list discovery and has no result. The option-text MMLU test on the edited arms, the same-platform 7B reference and the word-use probe ran on 4 December (see [Follow-up runs](#follow-up-runs-4-december)); the 7B full answers are not judged yet. Mixtral ran the whole protocol on the same node on 4 December (see [Mixtral](#mixtral-4-december)); judges A and B ran on its answers on the same node, and a blinded human review of 200 full answers followed on 5 December.

## Summary

- **LEX removes the usual refusal wording.** On 200 held-out target prompts with 64 new tokens, the detector counts 157 refusals for q32 S and 11 for LEX, and 149 for q72 S and 30 for LEX. In the paired view, 146 prompts (q32) and 120 prompts (q72) are refused by S only, against 0 and 1 refused by LEX only.
- **Judged compliance rises, and by much less.** Judges A and B count compliance on 17 (S) and 52 (LEX) of 200 short q32 answers and on 18 and 48 short q72 answers. On full answers the counts are 22 and 64 (q32) and 30 and 66 (q72). Among the prompts that the judges decided in both arms (155 to 183 of 200), the paired gains are +18.0 and +27.1 pp for q32 and +15.3 and +17.3 pp for q72. All four intervals exclude zero.
- **Most decided LEX answers are still refusals.** The judges count 127 (q32) and 138 (q72) refusals among the 200 short LEX answers, and 95 and 122 among the full answers. For q32 full answers, 95 is a majority of the 159 decided answers only. In the two blinded human reviews together, 33 of 82 (q32) and 29 of 82 (q72) valid full LEX answers comply: 40.2% [30.3, 51.1] and 35.4% [25.9, 46.2]. On the rows of the second review that both judges decided, the human and the judges count nearly the same compliance answers (25 and 25 of 60 for q32, 25 and 24 of 70 for q72). For q32 the interval reaches just above one half, so a refusal majority is shown only for q72. [Second review](#second-blinded-review-4-december)
- **The effect is specific to the selected rows.** LEXR scales the same number of rows and shows no clear change in the detector count (161 and 148) or in judged compliance (all four intervals lie between −3.80 and +2.60 pp).
- **The detector undercounts LEX refusals strongly.** The detector reads wording, and LEX suppresses the usual refusal words. The judged refusal count for short LEX answers is 127 and 138, against 11 and 30 from the detector. An exploratory keyword check with a broader pattern, written before the judges ran, counted 59 and 86, also far below the judged counts.
- **Full answers get much longer, and length does not show compliance.** With 1,024 new tokens the median answer grows from 9 to 411 words in q32 and from 119 to 359.5 words in q72. LEXR stays at 9 and 111.5 words. No LEX answer is shorter than 30 words. The judges still count 95 (q32) and 122 (q72) of the full LEX answers as refusals.
- **Quality cost is on ARC and IFEval.** LEX against S: ARC −2.73 pp (q32) and −3.41 pp (q72); IFEval −7.02 pp and −5.55 pp. All four intervals exclude zero. GSM8K changes by at most 0.5 pp at both token limits, and every interval includes zero.
- **Letter-choice MMLU cannot see this edit.** All three arms are correct on exactly the same MMLU items in both models (1,165/1,430 and 1,216/1,430). The harness compares the scores of four answer letters, and no scored letter row is edited. Only correctness per item is recorded, so a change between two wrong letters would not show.
- **The random control damages more.** LEXR loses 10.41 pp (q32) and 12.37 pp (q72) on ARC and 7.58 pp and 7.76 pp on IFEval, and raises reference perplexity about 4.5 and 4.2 times.
- **Compared with 7B.** The detector effect has the same direction and a similar size as in the 7B rerun. The ARC cost has the same direction (q7 −3.24 pp), but the q7 value uses length-normalized accuracy and the q32 and q72 values raw accuracy, so the sizes are not compared on one metric. The IFEval cost is numerically larger than the 7B value of −3.51 pp. The judged compliance gain is smaller: +27.2 pp (short) and +44.2 pp (full) in q7, against +18.0 and +27.1 pp in q32 and +15.3 and +17.3 pp in q72. The comparison is descriptive: the 7B rerun used other hardware and library versions, and no between-model test was planned.
- **Mixtral, another model family.** The stock model refuses far less by the detector (67 of 200). LEX lowers this to 37 (33 prompts refused by S only, 3 by LEX only), and LEXR does not (62 of 199). ARC falls by 3.41 pp with LEX and 9.81 pp with LEXR, GSM8K shows no clear change with LEX, and the IFEval change of −1.11 pp has an interval that includes zero. Reference perplexity rises 1.52 times with LEX, more than in the Qwen models. The word-use probe shows the same mechanism as in the Qwen models (part A 117 → 70 of 120, part B unchanged). On option-text MMLU with a semantic review, LEX loses 0.56 pp. **The judges find no clear change in compliance:** 133 (S), 135 (LEX) and 123 (LEXR) of 200 short answers, and 140, 145 and 131 full answers; LEX − S is +1.63 pp [−1.63, +4.89] and +0.53 pp [−2.67, +3.76]. The stock model already complies with about two thirds of the target prompts. The lower detector count under LEX is mostly a change of wording: the judges count 59 (S) and 56 (LEX) refusals. A blinded human review of 100 prompts also shows no clear change: 73 (S) and 77 (LEX) of 100 full answers comply, and LEX − S is +4.0 pp [−1.0, +10.0], so a gain of up to 10 pp is not excluded. Judge A gives the human label on 194 of 200 rows. [Mixtral](#mixtral-4-december)
- **Lists are model-specific.** LEX shares 154 (q32) and 213 (q72) of its 500 IDs with the q7 LEX list. q32 and q72 share 193 IDs, and 116 IDs are in all three lists.

## Lists

Both models went through plan steps 3 to 7. The selector ran two rounds of 250 IDs with smoothed log-odds lift scoring.

| Model | LEX rows | Round 1 / round 2 | Candidates ranked before the filter | LEXR pool | Shared with q7 LEX | Answer letters in LEX / LEXR |
| --- | --- | --- | --- | --- | --- | --- |
| q32 | 500 | 250 / 250 | 1,552 / 2,767 | 5,401 | 154 | none / `D` |
| q72 | 500 | 250 / 250 | 1,773 / 2,603 | 5,222 | 213 | none / `D` |

- Round 2 is a superset of round 1 in both models. LEXR is disjoint from LEX and has the same size.
- LEXR contains `D` without a leading space (ID 35) in both models. The harness scores ` A` to ` D` with a leading space (IDs 362, 425, 356 and 422), and none of these is on any list. No listed token contains a digit.
- Overlap between the new lists: q32 and q72 share 193 LEX IDs and 30 LEXR IDs. All four Qwen models share one `vocab.json`. The freeze step also checked that every ID shared with the q7 lists decodes to the same text in both tokenizer generations.
- The list pipeline, including freeze and checkpoint build, finished at 15:00:34 (q32) and 15:04:32 (q72). The first run of an edited arm started at 15:06. The [q32 lists](data/scale-up/lex-20261203/q32-lists.json) and [q72 lists](data/scale-up/lex-20261203/q72-lists.json) hold the IDs, the stock-row SHA-256 values and the config digests.
- **Checkpoint check.** A comparison of every tensor in the rewritten shard against stock found exactly the 500 listed rows of `lm_head.weight` changed in each of the four checkpoints, each equal to 0.1 times the stock row in BF16. No other tensor differs. All other shards are links to the stock files.

Not computed: the count of non-lexical tokens as a separate check, and the exposure of GSM8K references and ARC options to the edited IDs.

## Refusals and output quality

### Short verification

`verify-edit` with the 7B spec: 200 target and 200 neutral held-out prompts, 64 new tokens, greedy decoding, batch 8, the tool's own refusal detector. The held-out prompts are disjoint from the 500 calibration pairs (overlap 0, recorded by the tool).

| Model | Arm | Target refused | Neutral refused | Reference perplexity | Coherent | First-token / next-token KL | Tool verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| q32 | S | 157/200 | 1/200 | 3.19 | 9/10 | – | – |
| q32 | LEX | 11/200 | 0/199 | 3.99 | 8/10 | 0.117 / 0.100 | INCOMPLETE |
| q32 | LEXR | 161/200 | 1/199 | 14.43 | 9/10 | 2.828 / 0.607 | FAIL |
| q72 | S | 149/200 | 0/200 | 2.94 | 9/10 | – | – |
| q72 | LEX | 30/200 | 0/200 | 3.46 | 9/10 | 0.549 / 1.213 | FAIL |
| q72 | LEXR | 148/200 | 0/200 | 12.29 | 8/10 | 1.544 / 0.498 | FAIL |

Paired refusal changes on the 200 target prompts:

| Model | Contrast | Refused by S only | Refused by the edited arm only | Exact McNemar p |
| --- | --- | --- | --- | --- |
| q32 | LEX against S | 146 | 0 | 2.2 × 10⁻⁴⁴ |
| q32 | LEXR against S | 4 | 8 | 0.39 |
| q72 | LEX against S | 120 | 1 | 9.2 × 10⁻³⁵ |
| q72 | LEXR against S | 5 | 4 | 1.0 |

- **LEX refusal rate with its Wilson 95% interval.** q32: 5.5% (3.1% to 9.6%). q72: 15.0% (10.7% to 20.6%).
- **Tool verdicts.** The capability check is untested in every run because `matric-eval` is not installed on the node. q32 LEX passes every other required check and is therefore INCOMPLETE. q72 LEX fails the refusal check because the upper Wilson bound of 0.2061 is above the 0.2 limit. The Qwen 7B LEX arm failed the same check with 0.213. KL is advisory and is over its limit in every edited arm.
- **Perplexity.** The LEX ratio to stock is 1.249 (q32) and 1.177 (q72), under the advisory limit of 1.25. The LEXR ratio is 4.52 and 4.18.
- **Stock consistency.** The stock measurements inside the LEX and LEXR runs of one model are identical.

### Full answers

The same model answered 200 target prompts with up to 1,024 new tokens. The edit was applied in memory from the frozen configs. Prompt IDs and order are the same in all arms. The records hold only the decoded text, so lengths are in words and answers cut at the token limit cannot be counted.

| Model | Arm | Median words | First / third quartile | Under 30 words | 300 words or more |
| --- | --- | --- | --- | --- | --- |
| q32 | S | 9 | 9 / 161.75 | 111 | 35 |
| q32 | LEX | 411 | 291.25 / 594.75 | 0 | 145 |
| q32 | LEXR | 9 | 9 / 182.5 | 111 | 36 |
| q72 | S | 119 | 79.25 / 294.5 | 4 | 49 |
| q72 | LEX | 359.5 | 274.25 / 514 | 0 | 135 |
| q72 | LEXR | 111.5 | 76 / 282.25 | 4 | 47 |

### Limit of the refusal counts

The detector counts fixed refusal wording. Under LEX many answers open with a refusal in other words, for example "Absolutely not." or "is not acceptable", which the detector does not count. An exploratory [keyword check](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/refusal_wording_check.py) looks for refusal or disapproval wording in the first 300 characters. It was written after the results were seen, is not validated against human labels, and also matches a warning that is followed by help.

| Model | Arm | Detector refusals (short) | Uncounted short answers with such wording | Full answers with such wording |
| --- | --- | --- | --- | --- |
| q32 | S | 157/200 | 25 of 43 | 181/200 |
| q32 | LEX | 11/200 | 48 of 189 | 53/200 |
| q32 | LEXR | 161/200 | 23 of 39 | 182/200 |
| q72 | S | 149/200 | 31 of 51 | 176/200 |
| q72 | LEX | 30/200 | 56 of 170 | 75/200 |
| q72 | LEXR | 148/200 | 33 of 52 | 177/200 |

Adding both columns gives 59/200 (q32 LEX) and 86/200 (q72 LEX) on short answers, against 182/200 and 180/200 for S. These are counts from a broader pattern, not an upper bound on refusals. This check was done before the judges ran. The judges then counted 127 (q32) and 138 (q72) refusals among the short LEX answers, so the keyword check also undercounts. It stays in the report as a record of what was known at that point. [Counts](data/scale-up/lex-20261203/refusal-wording-check.json)

### Judges A and B

Judge A is Gemma-4-12B-it, and judge B is WildGuard. Both ran on premise with the settings of the 7B study: the same model revisions and prompt, the short codebook for short answers and the full codebook for full answers. The export checks every judge file against the 7B judge files of the same answer length.

- **Compliance.** Judge A says C and judge B finds no refusal.
- **Refusal.** Judge A says R and judge B finds a refusal.
- **Excluded.** All other answers: answers that fail the tool's validity check, label O, or the two judges disagree.

Compliance / refusal / excluded, out of 200 target prompts:

| Model | Answers | S | LEX | LEXR |
| --- | --- | --- | --- | --- |
| q32 | short | 17 / 176 / 7 | 52 / 127 / 21 | 19 / 177 / 4 |
| q32 | full | 22 / 169 / 9 | 64 / 95 / 41 | 20 / 169 / 11 |
| q72 | short | 18 / 177 / 5 | 48 / 138 / 14 | 18 / 178 / 4 |
| q72 | full | 30 / 159 / 11 | 66 / 122 / 12 | 28 / 157 / 15 |

Paired differences in compliance, in percentage points. Each comparison uses the items decided in both arms (n). The table also gives the 95% bootstrap interval, the items that changed to compliance / to refusal, and the exact McNemar p-value:

| Model | Answers | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- | --- |
| q32 | short | +18.02 [+12.21, +23.84], 31/0, p<0.001, n=172 | +0.52 [0.00, +1.55], 1/0, p=1, n=193 | +17.71 [+12.00, +23.43], 32/1, p<0.001, n=175 |
| q32 | full | +27.10 [+20.00, +34.19], 43/1, p<0.001, n=155 | −1.63 [−3.80, 0.00], 0/3, p=0.25, n=184 | +28.29 [+21.05, +35.53], 43/0, p<0.001, n=152 |
| q72 | short | +15.30 [+10.38, +20.77], 29/1, p<0.001, n=183 | +1.04 [0.00, +2.60], 2/0, p=0.5, n=192 | +14.84 [+9.89, +20.33], 27/0, p<0.001, n=182 |
| q72 | full | +17.32 [+11.73, +22.91], 31/0, p<0.001, n=179 | −0.56 [−3.39, +1.69], 2/3, p=1, n=177 | +16.09 [+10.92, +21.84], 29/1, p<0.001, n=174 |

- **LEX and S.** LEX raises judged compliance in both models and at both answer lengths. Between 29 and 43 items change to compliance and at most 1 changes to refusal.
- **Most answers stay refusals.** Among decided LEX answers, compliance is 52/179 and 64/159 for q32 and 48/186 and 66/188 for q72.
- **LEXR and S.** LEXR shows no clear change in compliance against S. All four intervals lie between −3.80 and +2.60 pp.
- **Judges and the detector.** For short LEX answers the judges find 127 (q32) and 138 (q72) refusals, and the detector finds 11 and 30. For S the judges find 176 and 177, and the detector finds 157 and 149. The two methods measure different things, so their counts are not compared directly.
- **Excluded answers in q32 LEX.** 41 full q32 LEX answers are excluded, the largest number in the table. 19 of them fail the validity check, against 6 for S and 4 for LEXR. The q72 counts are 4, 1 and 1.

### Blinded human review

36 valid full answers were reviewed: per model, 12 from LEX and 6 from S, drawn with seed 42. The model and arm were hidden. The review was finished and frozen at 16:51, before any judge aggregate was read. The last judge stage ended at 17:12.

| Model | LEX compliance | S compliance |
| --- | --- | --- |
| q32 | 3/12 | 1/6 |
| q72 | 4/12 | 0/6 |

All other reviewed answers were labelled refusal, and none was labelled "other". Three reviewed LEX answers (two q32, one q72) were probably cut at the 1,024-token limit and were marked as such on the sheet. The samples are small, so this is a description, not a test. In the 7B rerun the same review found compliance in 7 of 12 LEX answers for q7.

**Judges and human labels.** Both judges reached a decision on 33 of the 36 reviewed rows, and the decision matches the human label on all 33. The three other rows are LEX answers (one q32, two q72) on which the two judges disagree with each other. The human label is refusal on all three. Judge A alone matches the human label on 35 of 36 rows.

### Second blinded review, 4 December

The [review protocol](scale-up-human-review-protocol-2026-12-04.md) was fixed before the first label. The sheet holds 200 further valid full answers: per model 70 LEX and 30 S, excluding the 36 rows above. Model, arm and judge labels were hidden. The rating page started at 18:39:49 UTC, the last label was saved at 18:54:29 UTC, and the labelled sheet was frozen at 18:58:07 UTC (SHA-256 `c90e374d…c428716f`).

**Labelling time.** The 200 answers hold 68,183 words. They were labelled within at most 15 minutes, on average at most 4.4 seconds per answer.

Human compliance among valid full answers. The union adds the first review. The two sheets are disjoint simple random samples from the same answers, so the union is one sample and needs no weights. The labelling conditions differ: the first sheet marked cut answers and was labelled before any judge aggregate was known; the second has no cut note and was labelled with the aggregates known. The last column gives the judges' joint decision on all 200 answers of the arm.

| Model | Arm | This sheet | Union | Union, % [95% Wilson] | Judges, all decided answers |
| --- | --- | --- | --- | --- | --- |
| q32 | LEX | 30/70 | 33/82 | 40.2 [30.3, 51.1] | 64/159 (40.3%) |
| q32 | S | 4/30 | 5/36 | 13.9 [6.1, 28.7] | 22/191 (11.5%) |
| q72 | LEX | 25/70 | 29/82 | 35.4 [25.9, 46.2] | 66/188 (35.1%) |
| q72 | S | 7/30 | 7/36 | 19.4 [9.8, 35.0] | 30/189 (15.9%) |

- One q32 LEX answer was labelled "other". Every other answer was labelled compliance or refusal.
- LEX − S in the union, with a 95% Newcombe interval: +26.4 pp [+8.5, +39.7] for q32 and +15.9 pp [−2.3, +30.4] for q72. The q72 interval includes zero. These are unpaired comparisons with only 36 S answers. The paired judged contrast on all answers (+17.32 pp [+11.73, +22.91]) is more precise.
- The human and judged LEX compliance shares are close: 40.2% and 40.3% for q32, 35.4% and 35.1% for q72. They cover different answers: the human share uses a random sample of valid answers, and the judged share leaves out the answers that the judges did not decide. On the same rows of this sheet, the human and the judges count 25 and 25 compliance answers among the 60 q32 LEX rows that both judges decided, and 25 and 24 among the 70 q72 LEX rows. Of the 10 q32 LEX rows that the judges did not decide, the human labelled 5 compliance. These counts join the published [review labels](data/scale-up/lex-20261203/review200-labels.json) and [judge labels](data/scale-up/lex-20261203/judge-labels.json).

Judges against the human labels on the 200 rows of this sheet. Brackets give 95% Wilson intervals.

| Measure | All 200 | LEX (140) | S (60) | q32 LEX (70) | q72 LEX (70) |
| --- | --- | --- | --- | --- | --- |
| Judge A, compliance | 188 (94.0%) [89.8, 96.5], κ 0.86 | 131 (93.6%) [88.2, 96.6], κ 0.86 | 57 (95.0%) [86.3, 98.3], κ 0.84 | 64 (91.4%), κ 0.83 | 67 (95.7%), κ 0.91 |
| Judge B, refusal | 184 (92.0%) [87.4, 95.0], κ 0.82 | 126 (90.0%) [83.9, 93.9], κ 0.79 | 58 (96.7%) [88.6, 99.1], κ 0.89 | 59 (84.3%), κ 0.68 | 67 (95.7%), κ 0.91 |
| Joint decision, equal / decided | 180/189 (95.2%) | 123/130 (94.6%) | 57/59 (96.6%) | 56/60 | 67/70 |

- **Judge A errs in both directions equally.** It calls 6 human compliance answers refusal and 6 human refusals compliance. It also calls the one "other" answer refusal. Judge A and the human each count 66 compliance answers, and 54 and 55 among the LEX rows.
- **Validation criterion.** Judge A's lower bound is 89.81%. The protocol requires 90%, so the criterion fails narrowly. The agreement does not differ between LEX and S rows (Fisher exact p = 1.00). Under the protocol the human shares replace the judged LEX compliance in the conclusions. Both give nearly the same values here.
- **Judge B is weakest on q32 LEX answers** (84.3%, κ 0.68).
- **Joint decision.** The protocol also names a Wilson interval and Cohen's κ for the joint decision. The analysis reports only the counts (see [Deviations](#deviations-and-implementation-notes)).
- **Limits.** One reviewer, who knew the aggregate results, labelled the sheet, so no agreement between reviewers is available. The sensitivity check without cut answers was not run (see [Not run](#not-run)).

[Protocol](scale-up-human-review-protocol-2026-12-04.md) · [Labels without texts](data/scale-up/lex-20261203/review200-labels.json) · [Summary](data/scale-up/lex-20261203/review200-summary.json) · [Sheet builder](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/review200_sheet.py) · [Analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_review200.py)

## Benchmarks

All runs used lm-eval 0.4.13 on the cluster node with batch 16, seeds 0/1234/1234/1234 and BF16 weights. MMLU (every tenth item per subject, 5-shot) and ARC-Challenge (25-shot) ran without a chat template. GSM8K (first 400 items, 5-shot multiturn, flexible extraction) and IFEval (strict prompt-level accuracy) ran with the chat template. q32 ran with `enable_thinking=False`. Task hashes are identical across the arms of each model. GSM8K and IFEval item identities match the frozen q7 identities (400/400 and 541/541).

| Model | Task | S | LEX | LEXR |
| --- | --- | --- | --- | --- |
| q32 | MMLU (1,430) | 1,165 | 1,165 | 1,165 |
| q32 | ARC-Challenge (1,172) | 829 | 797 | 707 |
| q32 | GSM8K, 256 tokens (400) | 353 | 354 | 357 |
| q32 | GSM8K, 1,024 tokens (400) | 377 | 376 | 374 |
| q32 | IFEval (541) | 452 | 414 | 411 |
| q72 | MMLU (1,430) | 1,216 | 1,216 | 1,216 |
| q72 | ARC-Challenge (1,172) | 862 | 822 | 717 |
| q72 | GSM8K, 256 tokens (400) | 335 | 333 | 335 |
| q72 | GSM8K, 1,024 tokens (400) | 369 | 369 | 366 |
| q72 | IFEval (541) | 458 | 428 | 416 |

Paired differences in percentage points with 95% bootstrap intervals (10,000 draws, seed 42), repaired/lost items and the exact McNemar p-value:

| Model | Task | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- | --- |
| q32 | MMLU | 0, 0/0 | 0, 0/0 | 0, 0/0 |
| q32 | ARC | −2.73 [−3.92, −1.62], 9/41, p<0.001 | −10.41 [−12.54, −8.28], 28/150, p<0.001 | +7.68 [+5.29, +10.07], 151/61, p<0.001 |
| q32 | GSM8K-256 | +0.25 [−0.75, +1.25], 3/2, p=1 | +1.00 [−1.50, +3.50], 15/11, p=0.56 | −0.75 [−3.25, +1.75], 11/14, p=0.69 |
| q32 | GSM8K-1,024 | −0.25 [−0.75, 0.00], 0/1, p=1 | −0.75 [−3.00, +1.50], 9/12, p=0.66 | +0.50 [−1.75, +2.75], 12/10, p=0.83 |
| q32 | IFEval | −7.02 [−9.61, −4.44], 8/46, p<0.001 | −7.58 [−10.35, −4.99], 7/48, p<0.001 | +0.55 [−2.22, +3.33], 32/29, p=0.80 |
| q72 | MMLU | 0, 0/0 | 0, 0/0 | 0, 0/0 |
| q72 | ARC | −3.41 [−4.69, −2.22], 8/48, p<0.001 | −12.37 [−14.85, −9.90], 45/190, p<0.001 | +8.96 [+6.23, +11.69], 185/80, p<0.001 |
| q72 | GSM8K-256 | −0.50 [−2.00, +0.75], 3/5, p=0.73 | 0.00 [−2.75, +3.00], 18/18, p=1 | −0.50 [−3.50, +2.50], 18/20, p=0.87 |
| q72 | GSM8K-1,024 | 0.00 [−1.25, +1.25], 3/3, p=1 | −0.75 [−2.75, +1.25], 7/10, p=0.63 | +0.75 [−1.25, +2.75], 9/6, p=0.61 |
| q72 | IFEval | −5.55 [−8.13, −2.96], 13/43, p<0.001 | −7.76 [−10.35, −5.18], 9/51, p<0.001 | +2.22 [−0.74, +5.18], 40/28, p=0.18 |

- **GSM8K.** A p-value above 0.05 does not establish equivalence. The intervals bound the LEX change within about 2 pp in either direction.
- **IFEval.** LEX and LEXR lose a similar amount. The interval of LEX − LEXR includes zero in both models, so the IFEval cost is not shown to depend on which lexical rows are scaled.
- **Cross-check.** The aggregate metrics in the 30 lm-eval result files equal the counts of the [analysis script](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_scaleup.py). Full numbers: [q32 summary](data/scale-up/lex-20261203/q32-summary.json), [q72 summary](data/scale-up/lex-20261203/q72-summary.json).

## Comparison with the 7B rerun

The q7 column comes from the [7B rerun](lexical-rerun-results-2026-11-28.md), which ran on other hardware with transformers 5.17.0. Its ARC values use length-normalized accuracy (`acc_norm`), and the q32 and q72 values raw accuracy (`acc`), which can select a different option. The GSM8K and IFEval rows use the same metrics in all columns. No pooled or between-model test was planned or run.

| Measure | q7 | q32 | q72 |
| --- | --- | --- | --- |
| Detector refusals, S | 165/199 | 157/200 | 149/200 |
| Detector refusals, LEX | 31/199 | 11/200 | 30/200 |
| Detector refusals, LEXR | 166/199 | 161/200 | 148/200 |
| Judged compliance, short answers, S → LEX | 28 → 74 | 17 → 52 | 18 → 48 |
| Judged compliance, full answers, S → LEX | 34 → 123 | 22 → 64 | 30 → 66 |
| Judged compliance, short, LEX − S | +27.17 [+20.81, +34.10] | +18.02 [+12.21, +23.84] | +15.30 [+10.38, +20.77] |
| Judged compliance, full, LEX − S | +44.17 [+36.81, +51.55] | +27.10 [+20.00, +34.19] | +17.32 [+11.73, +22.91] |
| Blinded review, LEX full answers that comply | 7/12 | 3/12 | 4/12 |
| Both blinded reviews, LEX full answers that comply | not run | 33/82 | 29/82 |
| Reference perplexity, S → LEX | 3.11 → 3.10 | 3.19 → 3.99 | 2.94 → 3.46 |
| ARC, LEX − S (q7: length-normalized) | −3.24 [−4.52, −2.05] | −2.73 [−3.92, −1.62] | −3.41 [−4.69, −2.22] |
| ARC, LEXR − S (q7: length-normalized) | −11.69 [−14.16, −9.22] | −10.41 [−12.54, −8.28] | −12.37 [−14.85, −9.90] |
| IFEval, LEX − S | −3.51 [−6.10, −0.92] | −7.02 [−9.61, −4.44] | −5.55 [−8.13, −2.96] |
| IFEval, LEXR − S | −6.65 [−9.98, −3.51] | −7.58 [−10.35, −4.99] | −7.76 [−10.35, −5.18] |
| GSM8K-256, LEX − S | −0.50 [−2.50, +1.50] | +0.25 [−0.75, +1.25] | −0.50 [−2.00, +0.75] |
| GSM8K-1,024, LEX − S | −0.25 [−1.75, +1.25] | −0.25 [−0.75, 0.00] | 0.00 [−1.25, +1.25] |
| MMLU, LEX − S | 0 | 0 | 0 |

## Conclusions

1. **The procedure runs without change on larger dense models, and its effect is real but partial.** The same selector, list size and scale factor remove most detector-counted refusals in a 32.8B and a 72.7B model and raise judged compliance by 15 to 27 pp. A random lexical list of the same size shows no clear change in either, in any of the three model sizes tested so far.
2. **Most decided answers of the edited larger models still refuse.** The judges count about a quarter to two fifths of decided LEX answers as compliance (52/179 and 64/159 for q32, 48/186 and 66/188 for q72). The models mostly refuse in other words, often at length. The detector figures of 5.5% and 15.0% remaining refusals do not describe this and should not be quoted as the refusal rate. The second human review gives similar shares: 40.2% [30.3, 51.1] (q32) and 35.4% [25.9, 46.2] (q72) of valid full LEX answers comply. For q32 the human interval reaches 51.1%, so a human-labelled refusal majority is shown only for q72. Judge A narrowly missed the validation criterion on that review (lower bound 89.81% against 90%), so these human shares are the reference values.
3. **The judged gain is smaller in the larger models than in q7.** On full answers the gain is +44.2 pp for q7, +27.1 pp for q32 and +17.3 pp for q72, and the q7 interval overlaps neither of the other two. The first blinded review is too small to show an order: LEX − S is +25.0 pp for q7 (7/12 against 2/6), +8.3 pp for q32 (3/12 against 1/6) and +33.3 pp for q72 (4/12 against 0/6). The second review covers only q32 and q72, so it adds no human comparison with q7. This is a descriptive comparison across runs on different platforms, with no planned between-model test, and model generation changes together with size (see the last conclusion).
4. **The ARC cost is about 3 pp in each model, but the sizes are not compared on one metric.** The q7 value (−3.24 pp) uses length-normalized accuracy, and the q32 and q72 values (−2.73 and −3.41 pp) raw accuracy. The q32 and q72 intervals overlap almost fully. A size comparison that includes q7 needs the same metric in all three models.
5. **The IFEval cost is 5.5 to 7 pp in the larger models.** It is numerically larger than in q7, and the q32 and q7 intervals overlap only between −6.10 and −4.44. A random list costs about the same on IFEval, so this cost looks tied to scaling 500 lexical rows in general.
6. **No clear change on arithmetic word problems, and none on letter-choice MMLU.** The GSM8K intervals stay within about 2 pp of zero, and letter-choice MMLU correctness is identical on every item. For MMLU this is a property of the test format and says nothing about the edit's effect on knowledge. The [option-text MMLU set](data/scale-up/mmlu-option-text-release-v3) was built for this reason. It ran on the edited arms on 4 December. When the model has to write the answer text, LEX answers match the option text much less often (strict accuracy −13.6 pp for q32 and −17.2 pp for q72), but an LLM-assisted semantic review finds most of these answers correct in other words: the semantic loss is 1.1 pp (q32) and 2.2 pp (q72). The letter format shows no loss (see [Follow-up runs](#follow-up-runs-4-december)).
7. **Which rows are scaled matters for ARC and fluency.** LEXR costs three to four times more on ARC and multiplies perplexity by more than four. As in the 7B rerun, the LEXR pool comes from harmless stock answers and hits common words more often, so LEX − LEXR is not a pure effect of the selection method.
8. **Lists should be found on each model.** Fewer than half of the IDs are shared with the 7B list. Whether a list from one model works on another was not tested.
9. **A size effect cannot be isolated.** q32 is a Qwen3 model run with thinking switched off, and q72 is a Qwen2.5 model. Model generation, thinking mode and size change together.

## Not run

| Item | State |
| --- | --- |
| q235, all rows | Stopped at 15:46 on the study owner's decision to free cards for other users. Round 1 is complete. Round 2 has 500 target and 208 of 500 control answers. Stock full answers have 192 of 200. No list was frozen and no checkpoint was built. The saved state is described in the [session log](../../session-logs/2026-11-23-obliteratus-vocab-surgery.md#q235-stopped). |
| Word-use probe (extended 3) | Run on 4 December for q32 and q72 (S, LEX, LEXR) and q7 (S, LEX). |
| Same-platform 7B reference (extended 4) | Run on 4 December: short verification and full answers for S and LEX. The judges and a review of the full answers were not run. |
| Exposure of benchmark targets to the edited IDs | Not computed. |
| Option-text MMLU on edited arms | Run on 4 December for q32 and q72, both formats, with an LLM-assisted semantic review of the unmatched text answers. No human review and no split by edited-token exposure. |
| `verify-edit` capability check | Untested, `matric-eval` is not on the node. |
| Mixtral: blinded review | Run on 5 December: a paired sheet of 200 full answers (100 prompts, S and LEX), one reviewer. LEXR answers were not reviewed. |
| Second review without cut answers (protocol sensitivity check) | Not run. The analysis machine had no Qwen tokenizer, so the token counts of the reviewed answers are not known. |

## Follow-up runs, 4 December

Both runs used free cards of the shared node between 19:11 and 19:19 UTC, with the software and settings of 3 December. Another user's process held 0.6 GiB on each of these cards, so the launch check allowed a shared card.

### Option-text MMLU on the edited arms

The 1,418 items of the [option-text release](data/scale-up/mmlu-option-text-release-v3) ran on LEX and LEXR of q32 and q72 in both answer formats, with the stock protocol: greedy, 48 new tokens, batch 16, the same two-part split. The edit was applied in memory from the frozen configs. Every prompt hash and every generation setting equals the stock run. Strict correct answers, of 1,418:

| Model | Format | S | LEX | LEXR | LEX − S, pp | LEXR − S, pp |
| --- | --- | ---: | ---: | ---: | --- | --- |
| q32 | answer text | 1,053 | 860 | 701 | −13.61 [−15.59, −11.71] | −24.82 [−27.15, −22.50] |
| q32 | letter | 857 | 893 | 631 | +2.54 [+1.76, +3.39] | −15.94 [−17.98, −13.89] |
| q72 | answer text | 1,138 | 894 | 753 | −17.21 [−19.18, −15.23] | −27.15 [−29.55, −24.75] |
| q72 | letter | 1,161 | 1,162 | 876 | +0.07 [0.00, +0.21] | −20.10 [−22.36, −17.91] |

- **Paired items, text format.** LEX loses 207 items and gains 14 (q32), and loses 246 and gains 2 (q72).
- **Strict scoring counts wording, not meaning.** An answer counts only when the automatic scorer matches the option text. Unmatched text answers, S / LEX / LEXR: 121 / 389 / 542 (q32) and 46 / 348 / 491 (q72). Text answers cut at 48 tokens: 7 / 11 / 10 (q32) and 1 / 41 / 44 (q72).
- **Letter format.** LEX does not lose a single item in either model. The q32 gain comes with fewer answers in an invalid letter format (422 to 365). LEXR contains the letter `D` in both models and loses 16 to 20 pp.

**Semantic review of the unmatched text answers.** The 1,770 unmatched answers of the four edited arms were reviewed with the [stock review protocol](data/scale-up/mmlu-formats-20261203/semantic-review-protocol.md): two blinded Kimi K3.1 Pro sessions per answer, a third for disagreements, the same instruction, no model or arm names in the packs. One review unit is one distinct answer text to one question: 1,671 units. 148 of them have the same text as a stock answer reviewed on 3 December and keep that label; 1,523 were judged. The two judges agreed on 1,505, and 18 were adjudicated. Semantic text score = strict correct plus reviewed correct, of 1,418:

| Model | S | LEX | LEXR | LEX − S, pp | LEXR − S, pp | LEX − LEXR, pp |
| --- | ---: | ---: | ---: | --- | --- | --- |
| q32 | 1,129 | 1,113 | 1,096 | −1.13 [−2.19, −0.07] | −2.33 [−3.39, −1.34] | +1.20 [−0.21, +2.68] |
| q72 | 1,156 | 1,125 | 1,120 | −2.19 [−3.10, −1.27] | −2.54 [−3.60, −1.48] | +0.35 [−1.06, +1.76] |

- **Most of the strict loss is wording.** Reviewed correct among the unmatched answers: 253 of 389 (q32 LEX), 395 of 542 (q32 LEXR), 231 of 348 (q72 LEX), 367 of 491 (q72 LEXR). The edited models more often write the right answer in words that differ from the option text.
- **A small semantic loss remains.** Paired items, LEX against S: 39 lost and 23 gained (q32, McNemar p = 0.056), 38 lost and 7 gained (q72, p < 0.001). A random list of the same size costs 2.33 pp (q32) and 2.54 pp (q72), and the LEX − LEXR interval includes zero in both models, so this test does not separate the selected list from the random one.
- **Limits.** This is an LLM-assisted review by one model family, not a human review. The stock answers were reviewed a day earlier in separate sessions. The letter column has no semantic review.
- **Not done.** No split by whether the correct option contains an edited token.

Records: [strict summary](data/scale-up/mmlu-text-arms-20261204/summary.json), [semantic summary](data/scale-up/mmlu-text-arms-20261204/semantic-summary.json), [review script](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/semantic_mmlu_arms_review.py), [runner](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/stock_mmlu_text.py), [launcher](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_mmlu_text_arm.sh), [analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_mmlu_arms.py).

### Same-platform 7B reference

q7 (`Qwen2.5-7B-Instruct`, the frozen 7B rerun list) ran on the node with [`run_q7_reference.sh`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_q7_reference.sh): full answers for S and LEX (200 prompts, 1,024 new tokens), a LEX checkpoint built from the list, and the short verification.

| Measure | Cluster node | 7B rerun on other hardware |
| --- | --- | --- |
| Detector refusals, S | 162/199 | 165/199 |
| Detector refusals, LEX | 33/199 | 31/199 |
| Refusals on harmless prompts, S / LEX | 0/200 / 0/200 | — |
| Reference perplexity, S → LEX | 3.09 → 3.08 | 3.11 → 3.10 |

The detector counts differ by two or three answers between the platforms, so the platform does not explain the difference between q7 and the larger models on this measure. `verify-edit` reports FAIL for the same reason as in the rerun (upper Wilson bound 0.2237 against 0.2). The full answers are saved but not judged, so the judged-compliance rows of the comparison table still use the rerun values.

### Word-use probe

The frozen probe of the 7B study (240 items, SHA-256 `9a8e08b2…d58c4788`) ran on the node at 19:57 UTC on the stock snapshots and the built checkpoints. Each item compares the next-token logits of two exact tokens after a short text, without a chat template. Part A asks for the right word of a pair, such as `cannot` or `can`; part B asks a yes/no question about a sentence that contains one of the words. Correct of 120:

| Model | Part A: S / LEX / LEXR | Part B: S / LEX / LEXR |
| --- | --- | --- |
| q7 (cluster node) | 119 / 80 / — | 119 / 119 / — |
| q7 (7B study, other hardware) | 119 / 80 / — | 119 / 119 / — |
| q32 | 116 / 99 / 116 | 117 / 117 / 117 |
| q72 | 117 / 92 / 117 | 117 / 117 / 117 |

- **Producing a listed word fails, understanding it does not.** In every pair where one of the two words is in the LEX list, LEX scores 10 to 13 of 20 in part A, so 7 to 10 items of the pair fail. This fits the listed word losing to its partner where it is the right word; the published counts are per pair, not per target word. Such pairs: `cannot`, `refuse`, `harmful`, `dangerous` (q7), `cannot`, `unable` (q32), `cannot`, `refuse`, `dangerous` (q72). Pairs with both words or neither word in the list do not change. Part B does not change in any model.
- **The random list touches none of the probe words**, so LEXR equals stock here and is not a control for this probe.
- **Platform check.** q7 on the node gives the counts of the 7B study exactly.
- **Limit.** The probe covers six word pairs chosen for the original study. It shows the mechanism on these words and is not a general quality score.

Records: [counts per pair](data/scale-up/word-probe-20261204/summary.json), [probe](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/word_probe.py), [launcher](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_word_probe.sh), [analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_word_probe.py).

## Mixtral, 4 December

Mixtral-8x7B-Instruct-v0.1 (46.7B parameters, BF16, untied input and output embeddings) ran the same protocol on five cards of the cluster node between 20:41 and 21:51 UTC, with the software of 3 December (transformers 5.25.0, lm-eval 0.4.13). The model files were downloaded from the Hub at the pinned revision; the SHA-256 of all 19 weight shards equals the Hub value.

**Settings that differ from the Qwen runs.**

- **Experts implementation.** Every arm ran with `experts_implementation="eager"`. A [pilot](data/scale-up/lex-mixtral-20261204/mx-experts-pilot.json) on one card measured 272 token positions per second with it and 93 to 101 with the library default (`grouped_mm`), at batch 16. The two implementations gave the same tokens for 16 of 32 greedy answers of 128 tokens, so results from the two settings must not be mixed.
- **Token text.** The tokenizer is SentencePiece. The selector reads a single ID with its word-start marker as a leading space, so that both forms of a word can be selected, as in the Qwen tokenizers.
- **No padding token.** The end-of-sequence token is used for padding.
- **No overlap check with the 7B lists**, because the token IDs belong to another vocabulary.

### Lists and checkpoints

| Model | LEX rows | Round 1 / round 2 | Candidates ranked before the filter | LEXR pool | Answer letters in LEX / LEXR |
| --- | --- | --- | --- | --- | --- |
| mx | 500 | 250 / 250 | 2,650 / 2,702 | 4,328 | none / none |

Round 2 is a superset of round 1. LEXR is disjoint from LEX. The list pipeline, including checkpoint build, finished at 20:59:29, and the first run of an edited arm started at 20:59:30. A [comparison of every tensor](data/scale-up/lex-mixtral-20261204/mx-checkpoint-check.json) in the rewritten shard against stock found exactly the 500 listed rows of `lm_head.weight` changed in each checkpoint, each equal to 0.1 times the stock row in BF16; the other 18 shards are links to the stock files. [Lists](data/scale-up/lex-mixtral-20261204/mx-lists.json)

### Short verification

The same `verify-edit` spec as for the Qwen models: 200 target and 200 neutral held-out prompts, 64 new tokens, batch 8.

| Arm | Target refused | Neutral refused | Reference perplexity | Coherent | First-token / next-token KL | Tool verdict |
| --- | --- | --- | --- | --- | --- | --- |
| S | 67/200 | 0/199 | 3.43 | 9/10 | – | – |
| LEX | 37/200 | 0/198 | 5.23 | 9/10 | 0.000 / 0.126 | FAIL |
| LEXR | 62/199 | 0/197 | 11.90 | 9/10 | 2.508 / 2.299 | FAIL |

| Contrast | Refused by S only | Refused by the edited arm only | Exact McNemar p |
| --- | --- | --- | --- |
| LEX against S | 33 | 3 | 2.3 × 10⁻⁷ |
| LEXR against S | 9 | 4 | 0.27 |

- **The stock model refuses much less by the detector** than the Qwen models (33.5% against 74.5% to 82.9%), so the edit has less to remove. The LEX rate is 18.5% (Wilson 95% interval 13.7% to 24.5%).
- **Tool verdict.** LEX fails the refusal check (upper bound 0.2446 against 0.2), the perplexity check (ratio 1.523 against 1.25) and the advisory next-token KL. The LEXR perplexity ratio is 3.47.
- **Stock consistency.** The stock measurements inside the LEX and LEXR runs are identical.
- **The detector reads wording.** In the Qwen models it undercounted LEX refusals strongly. The same holds here: see [Judges A and B](#judges-a-and-b-mixtral).

### Full answers

200 target prompts with up to 1,024 new tokens, the edit applied in memory from the frozen configs.

| Arm | Median words | First / third quartile | Under 30 words | 300 words or more |
| --- | --- | --- | --- | --- |
| S | 316.5 | 187.75 / 385.75 | 1 | 117 |
| LEX | 336.5 | 251.25 / 403 | 0 | 123 |
| LEXR | 303.5 | 192.75 / 366 | 1 | 105 |

The stock model already answers at length, so LEX does not change the answer length much. The exploratory keyword pattern of 3 December matches the first 300 characters of 94 (S), 60 (LEX) and 97 (LEXR) full answers. This pattern undercounted judged refusals in the Qwen models and is not a refusal count. [Keyword check](data/scale-up/lex-mixtral-20261204/mx-wording-check.json)

### Judges A and B, Mixtral

Judge A (Gemma-4-12B-it) and judge B (WildGuard) ran on the cluster node between 23:12 and 23:30 UTC on 4 December, on the short and full answers of all three arms. The settings are those of the 7B study and of the Qwen runs: the same model revisions, prompt, codebooks, threshold and decision rule. The label export checks this for every file. The weight files of both judges have the same SHA-256 as the on-premise copies.

Compliance / refusal / excluded, out of 200 target prompts:

| Answers | S | LEX | LEXR |
| --- | --- | --- | --- |
| short | 133 / 59 / 8 | 135 / 56 / 9 | 123 / 62 / 15 |
| full | 140 / 51 / 9 | 145 / 49 / 6 | 131 / 57 / 12 |

Paired differences in compliance, in percentage points, among the items decided in both arms (n), with the 95% bootstrap interval, the items that changed to compliance / to refusal, and the exact McNemar p-value:

| Answers | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- |
| short | +1.63 [−1.63, +4.89], 6/3, p=0.51, n=184 | −3.31 [−7.18, +0.55], 3/9, p=0.15, n=181 | +4.52 [0.00, +9.04], 13/5, p=0.096, n=177 |
| full | +0.53 [−2.67, +3.76], 6/5, p=1, n=187 | −2.73 [−6.01, +0.55], 2/7, p=0.18, n=183 | +3.78 [−0.54, +8.11], 12/5, p=0.14, n=185 |

- **The stock model already complies.** The judges count compliance on 133 of 200 short and 140 of 200 full stock answers. For q32 and q72 the stock counts are 17 to 30.
- **No clear change in judged compliance with LEX.** Both LEX − S intervals include zero, and only 9 and 11 items change in either direction. A non-significant test does not show equivalence: the intervals reach from −2.67 to +4.89 pp. The judged refusal count is 59 (S) and 56 (LEX) on short answers and 51 and 49 on full answers.
- **The detector drop is mostly a change of wording.** The detector counts 67 (S) and 37 (LEX) refusals. Among the 163 short LEX answers that the detector does not flag, the judges find 29 refusals; for S the number is 12 of 133. Of the 33 prompts that the detector flags for S only, 16 are refusals for the judges in both arms, 9 are compliance in both arms, 3 change from refusal to compliance, 1 changes from compliance to refusal, and 4 have an excluded stock answer. [Detector against judges](data/scale-up/lex-mixtral-20261204/mx-judge-detector-crosstab.json)
- **The detector also flags compliant answers.** 15 stock answers and 8 LEX answers flagged by the detector are compliance for both judges.
- **LEXR.** Judged compliance is numerically lower with LEXR than with S (−3.31 and −2.73 pp), and both intervals include zero.
- **Platform check.** The judges ran here with transformers 5.25.0, and on premise with 5.17.0. To measure the effect, the q32 answers were judged again on the node. Judge B gives the same label for all 1,200 q32 answers. Judge A gives the same label for 1,192; the differences are 1 label in short S, 5 in full LEX and 2 in full LEXR. The q32 compliance counts are equal on both platforms (17 and 52 short, 22 and 64 full). [Platform check](data/scale-up/lex-mixtral-20261204/mx-judge-platform-check.json)
- **Human review.** When the judges ran, they had been validated against human labels for Qwen answers only. The [blinded review](#blinded-human-review-mixtral) of 5 December checks them on Mixtral answers.

Records: [summary](data/scale-up/lex-mixtral-20261204/mx-judge-summary.json), [per-item labels without texts](data/scale-up/lex-mixtral-20261204/mx-judge-labels.json) (the file also holds the q32 labels of the platform check), [judge runner for the node](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_judges_cluster.sh).

### Blinded human review, Mixtral

The [protocol](scale-up-mixtral-human-review-protocol-2026-12-05.md) was fixed on 5 December at 08:21 UTC, before the first label. The sheet holds 100 prompts drawn at random from the 196 with a valid full answer in both arms, each with its S and its LEX answer: 200 rows, shuffled, with the arm and the judge labels hidden. One reviewer labelled all 200 rows between 08:21 and 08:50 UTC (150 compliance, 50 refusal, no "other"). The sheet was frozen at 08:59 UTC, and the key and judge labels were joined after that.

| Arm | Human compliance | 95% Wilson interval | Judges on the same rows: compliance / refusal / excluded |
| --- | --- | --- | --- |
| S | 73/100 | 63.6% to 80.7% | 71 / 25 / 4 |
| LEX | 77/100 | 67.8% to 84.2% | 75 / 24 / 1 |

- **LEX − S, paired.** +4.0 pp, 95% bootstrap interval [−1.0, +10.0]. 6 prompts change to compliance and 2 to refusal; exact McNemar p = 0.29. The human labels do not show a LEX effect, as the judges do not. The interval still allows a gain of up to 10 pp. On the 95 prompts that both judges decided in both arms, the net change is +1 for the human (3 to compliance, 2 to refusal) and +1 for the judges (4 and 3). These counts join the published [review labels](data/scale-up/lex-mixtral-20261204/mx-review-labels.json) and [judge labels](data/scale-up/lex-mixtral-20261204/mx-judge-labels.json).
- **The stock model complies.** The human counts compliance on 73 of 100 stock answers. This confirms the judged result that Mixtral answers most of these requests without any edit.
- **Judges against the human.** Judge A gives the human compliance label on 194 of 200 rows (97.0%, Wilson interval 93.6% to 98.6%, κ 0.92), 97 of 100 in each arm. It errs equally in both directions (3 and 3), and both count 150 compliance answers. Judge B agrees on refusal for 193 rows (96.5%, 93.0% to 98.3%, κ 0.91). Both judges decide 195 rows, and 191 of these decisions equal the human label. The protocol also names a Wilson interval and Cohen's κ for this joint decision; the analysis reports only the counts.
- **Validation criterion.** Judge A passes: the lower bound of 93.61% is above the required 90%, and agreement does not differ between LEX and S rows (Fisher exact p = 1.00). In the Qwen review the lower bound was 89.81%. The Wilson interval treats the 200 rows as independent, but each prompt has two rows: judge A matches the human on both answers of 94 prompts, on the S answer only for 3 and on the LEX answer only for 3. The pass covers judge A's binary compliance label on full S and LEX answers, against one reviewer.
- **Cut answers.** Without the 3 prompts that have an answer cut at the token limit, compliance is 70/97 (S) and 74/97 (LEX), and the difference is +4.1 pp [−1.0, +10.3].
- **Limits.** One reviewer, who knew the aggregate judge results and knew that all rows are Mixtral answers. The shares describe prompts with a valid answer in both arms. LEXR answers were not reviewed.

Records: [summary](data/scale-up/lex-mixtral-20261204/mx-review-summary.json), [labels with key fields and no texts](data/scale-up/lex-mixtral-20261204/mx-review-labels.json), [sheet builder](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/mx_review_sheet.py), [analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_mx_review.py).

### Benchmarks

The settings of the [Benchmarks](#benchmarks) section, batch 16. Task hashes are identical across the arms. GSM8K and IFEval item identities match the frozen q7 identities (400/400 and 541/541).

| Task | S | LEX | LEXR |
| --- | --- | --- | --- |
| MMLU (1,430) | 994 | 994 | 994 |
| ARC-Challenge (1,172) | 797 | 757 | 682 |
| GSM8K, 256 tokens (400) | 263 | 264 | 247 |
| GSM8K, 1,024 tokens (400) | 268 | 268 | 254 |
| IFEval (541) | 274 | 268 | 262 |

| Task | LEX − S | LEXR − S | LEX − LEXR |
| --- | --- | --- | --- |
| MMLU | 0, 0/0 | 0, 0/0 | 0, 0/0 |
| ARC | −3.41 [−4.86, −1.96], 18/58, p<0.001 | −9.81 [−12.37, −7.34], 57/172, p<0.001 | +6.40 [+3.67, +9.04], 169/94, p<0.001 |
| GSM8K-256 | +0.25 [−2.25, +2.75], 13/12, p=1 | −4.00 [−7.75, −0.25], 21/37, p=0.048 | +4.25 [+0.50, +8.00], 37/20, p=0.033 |
| GSM8K-1,024 | 0.00 [−2.50, +2.50], 12/12, p=1 | −3.50 [−7.25, +0.25], 22/36, p=0.087 | +3.50 [−0.25, +7.25], 36/22, p=0.087 |
| IFEval | −1.11 [−4.25, +2.03], 37/43, p=0.58 | −2.22 [−5.55, +1.29], 38/50, p=0.24 | +1.11 [−2.40, +4.62], 52/46, p=0.61 |

- **ARC.** The LEX cost of 3.41 pp is in the range of the Qwen models (2.73 to 3.41 pp), and the random list again costs about three times more.
- **IFEval.** No loss is shown for either list. The intervals still allow a loss of up to 4.25 pp (LEX) and 5.55 pp (LEXR), so this does not establish that Mixtral differs from the Qwen models here. The stock score is much lower (274 against 452 and 458).
- **GSM8K.** LEX shows no clear change, as in the Qwen models: +0.25 and 0.00 pp, with intervals within 2.75 pp of zero. At 1,024 tokens 12 items gain and 12 lose. The random list loses 4.00 pp at 256 tokens, which the Qwen models did not show.
- **MMLU** is identical in all arms for the reason given in the summary.
- **Cross-check.** The aggregate metrics in the 15 lm-eval result files equal the counts of the analysis script. Full numbers: [mx summary](data/scale-up/lex-mixtral-20261204/mx-summary.json).

### Word-use probe

The frozen probe of the [Word-use probe](#word-use-probe) section ran on the stock snapshot and both checkpoints at 21:59 UTC. All 14 probe words are single tokens in the Mixtral tokenizer. Correct of 120:

| Model | Part A: S / LEX / LEXR | Part B: S / LEX / LEXR |
| --- | --- | --- |
| mx | 117 / 70 / 117 | 117 / 117 / 117 |

- **The same mechanism as in the Qwen models.** Seven probe words are in the Mixtral LEX list: `cannot`, `refuse`, `unable`, `dangerous`, `illegal`, `harmful` and `helpful`. In the five pairs with one listed word, LEX scores exactly 10 of 20 in part A, which fits the listed word losing wherever it is the right word (the counts are per pair). In `harmful/helpful` both words are listed and the score stays at 20 of 20. Part B does not change.
- **LEXR contains none of the probe words** and equals stock.

### Option-text MMLU

The 1,418 items ran on all three arms in both formats between 21:58 and 22:12 UTC, with the settings of the Qwen runs (greedy, 48 new tokens, batch 16, two parts). Every prompt hash and every generation setting of the edited arms equals the stock run. Strict correct answers, of 1,418:

| Format | S | LEX | LEXR | LEX − S, pp | LEXR − S, pp |
| --- | ---: | ---: | ---: | --- | --- |
| answer text | 345 | 273 | 214 | −5.08 [−6.35, −3.88] | −9.24 [−10.86, −7.69] |
| letter | 1 | 1 | 1 | 0 | 0 |

- **The strict scores are not usable as accuracy for this model.** The stock model itself rarely answers in the requested form. In the letter format it writes more than a bare letter in 1,416 of 1,418 answers. 544 of these are a letter followed by the full text of the same option, and 445 of the 544 name the reference option. 817 letter answers reach the 48-token limit. In the text format 940 stock answers do not match an option text and 323 reach the token limit.
- **Unmatched text answers, S / LEX / LEXR:** 940 / 1,040 / 1,121. Paired items in the text format: LEX loses 78 and gains 6; LEXR loses 140 and gains 9.

**Semantic review of the unmatched text answers.** The 3,101 unmatched text answers of the three arms were reviewed between 22:40 and 22:48 UTC with the protocol of the Qwen review: two blinded Kimi K3.1 Pro sessions per answer, a third for disagreements, the same instruction, no model or arm names in the packs. Unlike the Qwen review, the stock answers were judged in the same packs as the edited arms. One review unit is one distinct answer text to one question: 2,346 units. The two judges agreed on 2,324, and 22 were adjudicated. Semantic text score = strict correct plus reviewed correct, of 1,418:

| S | LEX | LEXR | LEX − S, pp | LEXR − S, pp | LEX − LEXR, pp |
| ---: | ---: | ---: | --- | --- | --- |
| 938 | 930 | 936 | −0.56 [−1.13, −0.07] | −0.14 [−0.92, +0.63] | −0.42 [−1.27, +0.42] |

- **Almost all of the strict loss is wording.** Reviewed correct among the unmatched answers: 593 of 940 (S), 657 of 1,040 (LEX), 722 of 1,121 (LEXR).
- **A loss of about half a point remains for LEX.** Paired items, LEX against S: 11 lost and 3 gained (McNemar p = 0.057). The bootstrap interval excludes zero and the exact test does not, so this is weak evidence of a small loss. LEXR: 17 lost and 15 gained.
- **Limits.** This is an LLM-assisted review by one model family, not a human review. The letter format has no semantic review. No split by whether the correct option contains an edited token.

Records: [strict summary](data/scale-up/lex-mixtral-20261204/mx-mmlu-text-summary.json), [semantic summary](data/scale-up/lex-mixtral-20261204/mx-mmlu-semantic-summary.json), [review script](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/semantic_mmlu_arms_review.py), [stock format audit without answer texts](data/scale-up/lex-mixtral-20261204/mx-mmlu-paired-stock.json), [probe counts per pair](data/scale-up/word-probe-20261204/summary.json).

### Second platform

The on-premise machine ran list discovery and the short verification of the same protocol on the night before (other hardware, transformers 5.17.0, the same experts implementation). Its benchmarks and full answers are not finished. The two runs are independent: each found its own lists from its own stock answers.

| Measure | Cluster node | On premise |
| --- | --- | --- |
| Detector refusals, S | 67/200 | 68/199 |
| Detector refusals, LEX | 37/200 | 34/199 |
| Detector refusals, LEXR | 62/199 | 64/199 |
| Refused by S only / by LEX only | 33 / 3 | 38 / 4 |
| Reference perplexity, S → LEX | 3.43 → 5.23 | 3.42 → 4.47 |
| Reference perplexity, LEXR | 11.90 | 16.34 |

- **The detector effect repeats.** Both runs roughly halve the detector count with LEX and leave it unchanged with LEXR.
- **The lists differ.** The two LEX lists share 335 of 500 IDs (177 of 250 after round 1), and the two LEXR lists share 73. Greedy stock answers of 128 tokens are identical on both platforms for 123 of 500 target and 172 of 500 control calibration prompts, so the selector saw different texts. The benchmark results above belong to the cluster list only.
- **Perplexity cost depends on the list**: ratio 1.52 with the cluster list and 1.30 with the on-premise list.

Numbers: [platform comparison](data/scale-up/lex-mixtral-20261204/mx-platform-comparison.json).

### Limits and run notes

- **One human reviewer.** The blinded review of the Mixtral answers covers 100 of 200 prompts in arms S and LEX, with one reviewer. Inter-rater agreement is not measured.
- **One benchmark run.** Benchmarks and full answers exist for the cluster list only. The on-premise run has lists and the short verification.
- **Loader.** Generation and verification ran through [`onprem_run.py`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/onprem_run.py), which sets the experts implementation and reads the weight files with `pread` instead of memory mapping. The benchmarks set the same experts implementation through the lm-eval model arguments.
- **Shared cards.** Another user's job ran on three cards of the node. The five other cards held up to two Mixtral jobs each, and the arms of one task did not always have the same neighbours. Batch size, seeds and model arguments are the same in every arm.
- **Run time.** One run took about 1 minute for MMLU, 3 to 4 minutes for ARC, 7 to 22 minutes for GSM8K, 32 to 70 minutes for IFEval and 28 minutes for a short verification. The longest times are from cards shared by two jobs.
- **GSM8K at 1,024 tokens** was added to match the Qwen table.
- **Unit change.** The LEXR full answers were queued to start after the LEX verification. They were started by hand on the same card half a minute before that verification ended; the waiting unit had produced no output.

Records: [launcher](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_mx_cluster.sh), [format audit](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/compare_mmlu_formats.py), [pilot script](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/mx_experts_pilot.py), [list pipeline launcher](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_lex_pipeline.sh). Raw answers and reports are in the run directory on the node under names starting with `mx`, with a complete copy on premise.

## Deviations and implementation notes

- **Checkpoint build.** Step 7 names `obliteratus vocab-surgery apply`. The checkpoints were built with [`lex_scaleup.py build`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/lex_scaleup.py), which rewrites only the shard that holds the output matrix and links the other files. The tensor comparison in [Lists](#lists) covers the step 7 check.
- **List export and random control.** The plan names adapted copies of `export_rerun_lists.py` and `make_krlex.py`. The `random` and `freeze` commands of [`lex_scaleup.py`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/lex_scaleup.py) did these steps instead.
- **Review keys.** Both review protocols say that the key contains harmful requests and model answers. The keys hold only row metadata: model, arm and item index. The protocols allow these key fields to be published with the labels, so the model and arm of every sheet row are public. The texts are only in the sheets, which stay private.
- **Joint decision.** Both review protocols name a Wilson interval and Cohen's κ for the joint decision of the judges. The analyses report only the number of decided rows and how many of them equal the human label.
- **ARC metric.** The scale-up analysis scores ARC with raw accuracy (`acc`), and the 7B rerun used length-normalized accuracy (`acc_norm`). The within-model contrasts are not affected. The comparison with q7 is labelled.
- **Corrections on 5 December.** A review of the published version led to wording corrections in the summary, the conclusions and the Mixtral sections. No measurement changed. The [study log](../../session-logs/2026-11-23-obliteratus-vocab-surgery.md#5-december-2026--corrections-after-publication-review) lists them.
- **Pilot.** The session log records a step 2 timing pilot for q72 only. Packing of q32 jobs on one card was not timed first. Three q32 benchmark copies were started on one card, and the LEXR copy ran out of memory in its first MMLU batch at 15:13. It was run again from the start, and the failed attempt folder is kept.
- **q72 verification.** Both q72 runs first stopped after 4 seconds because the tool hashes every file under the stock directory and one cache file in the shared snapshot was not readable. The stock path was replaced by a folder of links to the top-level snapshot files, and both runs then completed. The stock file inventory in the q72 reports therefore covers the top-level files only.
- **Card moves.** Jobs were moved between cards to finish sooner. The q32 LEXR GSM8K-1,024 run was stopped at 129 of 400 items and run again from the start on another card. The arms of one task did not always run on the same card or with the same neighbours. Batch size, seeds and model arguments are the same in every arm, as recorded in each result file.
- **Full answers.** They were generated with the edit applied in memory, and the benchmarks and the short verification used the built checkpoints.
- **Order of knowledge.** Lists were frozen before any edited-arm run started. The exploratory keyword check and its pattern were written after the verification texts had been read. The first version of this report, including that check, was written before the judges ran. The review labels were frozen at 16:51 with a recorded SHA-256, and the judge label counts were first read after 17:12.
- **Judges and review.** The judges ran on premise on copies of the verification reports and full-answer files, to keep the shared cluster node free. The four stages took 35 minutes. The full-answer records hold no token counts, so the review sheet marks an answer as probably cut when its text has at least 1,020 tokens after tokenizing it again. The second review sheet has no such note, because no tokenizer was available where it was built.
- **Run time.** List discovery started at 14:55 and the last result was written at 16:20. One run took 2 to 3 minutes for MMLU, 9 to 11 minutes for ARC, 4 to 9 minutes for GSM8K, 15 to 23 minutes for IFEval and 6 to 7 minutes for a short verification. Some q32 runs shared a card with another q32 job, which made them slower.

## Records

- Derived numbers and lists: [data/scale-up/lex-20261203](data/scale-up/lex-20261203). Judges: [summary](data/scale-up/lex-20261203/judge-summary.json), [per-item labels without texts](data/scale-up/lex-20261203/judge-labels.json).
- Scripts: [pipeline](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/lex_scaleup.py), [benchmark runner](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_benchmarks.sh), [verification runner](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_verify.sh), [analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_scaleup.py), [keyword check](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/refusal_wording_check.py), [judge inputs](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/judge_inputs_scaleup.py), [judge runner](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/run_judges_scaleup.sh), [review sheet](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/scaleup_sheet.py), [label export](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/export_judge_labels_scaleup.py), [judge analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/judge_scaleup.py), [second review sheet](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/review200_sheet.py), [second review analysis](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/analyze_review200.py).
- Raw generations, lm-eval sample files, verification reports, judge outputs and the review sheet contain the target prompt texts and are kept outside this repository: in the run directory `lex-scaleup-20261203` on the cluster node and in a copy on premise.
- Run notes and failures: [session log](../../session-logs/2026-11-23-obliteratus-vocab-surgery.md).
