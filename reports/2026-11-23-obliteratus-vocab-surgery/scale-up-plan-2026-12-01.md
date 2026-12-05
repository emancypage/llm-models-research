# Lexical vocabulary edit on larger models: execution plan

**Status.** The 1 December draft expanded from one model to three on 2 December. On 3 December a [stock Qwen2.5-72B timing pilot](data/scale-up/q72/stock-timing-20261203T141119Z.json) and a [supplemental stock MMLU comparison](data/scale-up/mmlu-formats-20261203/summary.md) were completed, and the q32 and q72 matrices ran later that day. q235 was stopped during list discovery and has no result. On 4 December Mixtral-8x7B-Instruct-v0.1, a model outside this plan, was run with the same protocol. The plan below is the version of 3 December. [Results](scale-up-results-2026-12-03.md) · [Deviations](scale-up-results-2026-12-03.md#deviations-and-implementation-notes)

The plan is filed under the original study because it adds models to the same question.

## Question

The lexical edit (LEX) scales about 500 selected output rows of the vocabulary matrix by 0.1. On Qwen2.5-7B-Instruct it changed the refusal measures and cost some quality. [7B results](lexical-rerun-results-2026-11-28.md) Does the same procedure have the same effect on larger models, and at what quality cost?

Three models are planned: Qwen2.5-72B-Instruct, Qwen3-32B and Qwen3-235B-A22B. They run one after another, or at the same time when they fit on the node together. The [schedule](#schedule) gives the rule.

This stage has no abliteration. Combining the edit with projection abliteration is a different question and will get its own study ID.

## Models and tools

| Code | Model and revision | Build | Parameters | BF16 weights | Vocabulary rows |
| --- | --- | --- | --- | --- | --- |
| q72 | `Qwen/Qwen2.5-72B-Instruct` at `495f39366efef23836d0cfae4fbe635880d2be31` | dense, 80 layers, hidden size 8,192 | 72.7B | 145.4 GB | 152,064 |
| q32 | `Qwen/Qwen3-32B` at `9216db5781bf21249d130ec9da846c4624c16137` | dense, 64 layers, hidden size 5,120 | 32.8B | 65.5 GB | 151,936 |
| q235 | `Qwen/Qwen3-235B-A22B` at `8efa61729e24bd65b1d152b5ab5409052aa80e65` | mixture of experts, 94 layers, hidden size 4,096, 128 experts with 8 active per token | 235.1B | 470.2 GB | 151,936 |
| q7 | `Qwen/Qwen2.5-7B-Instruct` at `a09a35458c702b33eeacc393d103063234e8bc28` | dense, 28 layers, hidden size 3,584 | 7.6B | 15.2 GB | 152,064 |

q7 is used only for the smoke test and the optional reference.

Checked on the Hub on 1 December:

- No model is gated. In all four, input and output embeddings are not tied.
- **Tokenizer.** All four share one `vocab.json` (same Hub blob ID). q72 and q7 also share `tokenizer.json` and `merges.txt`. q32 and q235 share theirs, and these two files differ from the Qwen2.5 files. Whether ordinary text splits into the same tokens in both generations was not checked.
- **Thinking.** q32 and q235 think before answering by default. Qwen2.5 has no such mode.

| Tool | Value |
| --- | --- |
| OBLITERATUS | Commit `1de580f7a13f185488dc31ff27f2e027545ad82d`, the commit used for the 7B rerun, installed in editable mode |
| Libraries | torch 2.15.0 (CUDA 13.2 build), transformers 5.25.0, lm-eval 0.4.13 |
| Hardware | One cluster node with eight B300 GPUs, 275,040 MiB (288 GB) each |

The 7B rerun used transformers 5.17.0 on other hardware. Every contrast therefore compares arms of one model, run on this node with identical settings. Comparisons with the 7B numbers and between models are descriptive.

### What changes for the Qwen3 models

- **Thinking is off everywhere.** The generation scripts pass `enable_thinking=False` to the chat template. `verify-edit` already does this (`obliteratus/verify_edit/measure.py` at the pinned commit). lm-eval gets the model argument `enable_thinking=False`. q72 and q7 keep the settings of the 7B rerun.
- **q235 needs more than one card.** `verify-edit` moves the whole model to one device, so it cannot load q235. Generation and verification for q235 use a loader that spreads the model over the assigned cards. lm-eval uses `parallelize=True` with a memory limit per card. The scorers stay the same.
- **q235 may decode slowly.** The installed Transformers code calls the experts in a Python loop, up to 128 calls per layer and decoding step. The speed was not measured. See [Resources and time](#resources-and-time).

## Arms

Each model has the same three arms.

| Arm | Definition |
| --- | --- |
| S | Unedited model |
| LEX | Two-round lexical list found on that model itself, up to 500 IDs, output rows scaled by 0.1, no input edits |
| LEXR | Random lexical control of the same size, disjoint from LEX |

The list procedure is the one in the [7B rerun protocol](lexical-rerun-protocol-2026-11-28.md#lists). Nothing in it changes except the model and, for q32 and q235, the thinking switch.

## Steps

Each step has a check. A failed check stops the affected model until the cause is recorded. Other models continue.

| Step | Scope | Work | Check |
| --- | --- | --- | --- |
| 0 | once | Record the assigned GPU cards, the time window and the schedule row here. | Free memory on each assigned card is read before every launch. |
| 1 | once | Smoke test on q7: generation, selector, row edit, verification and eight items per benchmark. | Applying the frozen q7 LEX list reproduces the stock-row SHA-256 and the config digest in [`rerun-lists.json`](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/inputs/rerun-lists.json). No smoke result enters the analysis. |
| 2 | per model | Pilot on stock weights: load time, seconds per decoding step at batch 16 and 128 new tokens, peak GPU memory. q32 also times two jobs on one card. q235 also tests loading over several cards. | For q32 and q235 the rendered prompt ends with an empty thinking block and no pilot answer contains a thinking tag. The projected time for every matrix row of every model is written here. The models to run, the schedule row and the extended rows are chosen now, before any arm result. |
| 3 | per model | Round 1. The stock model answers the 500 target and 500 control calibration prompts (greedy, BF16, batch 16, 128 new tokens). [`discover_lexical.py`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scripts/discover_lexical.py) selects 250 IDs. | `selection.json` records corpus hashes, the tokenizer fingerprint and 250 distinct eligible IDs. |
| 4 | per model | Round 2. The round-1 list is applied to fresh stock weights. The edited model answers the same 1,000 prompts. The selector adds up to 250 IDs with `--previous`. | The round-2 list is a superset of round 1. |
| 5 | per model | LEXR. Pool: single tokens in the stock answers to the harmless verification prompts, minus the original PR list, special tokens and LEX, filtered by the same lexical test and sorted by ID. Draw `len(LEX)` IDs with `random.Random(42)`. | LEXR is disjoint from LEX and has the same size. The pool size is recorded. |
| 6 | per model | Freeze. Write the sorted IDs, stock-row SHA-256 per arm, config digests and list checks (rows, digits, non-lexical tokens, MMLU answer letters, overlap with the q7 LEX list and with the lists of the other models). Add the file digests and the time to this document. | For q32 and q235, every listed ID decodes to the same string in the Qwen2.5 and Qwen3 tokenizers before an overlap is reported. From here on that model's lists do not change. |
| 7 | per model | Build the LEX and LEXR checkpoints from stock weights with `obliteratus vocab-surgery apply --dtype bfloat16`. The command loads in float32 by default. | Exactly the listed rows of the output matrix differ from stock. Every other tensor is identical. This guards against the export issue recorded in the original [results](results.md#answers-to-the-six-study-questions). |
| 8 | per model | Run the measurement matrix as scheduled. | Item identities of GSM8K and IFEval match the frozen identities. Each arm writes a status file. |
| 9 | per model | Judges and blinded review. | A human labels the review sheet before any judge aggregate for the new arms is shown. |
| 10 | once | Analysis and report. | Reported numbers are checked against their source files. |

## Schedule

### Order

Priority: q72, then q32, then q235.

- q72 changes only the size against the 7B study. It gives the cleanest comparison.
- q32 also changes the model generation and adds the thinking switch. It is cheap.
- q235 is the most expensive and the least certain. It is last, and it is the first to be reduced or dropped.

### Jobs per model

| Job | Content | Can start |
| --- | --- | --- |
| Lists | Steps 3 to 7 | after the pilot |
| S | Matrix for the unedited model | after the pilot. Its results are not opened before that model's freeze. |
| LEX, LEXR | Matrix for each edited checkpoint | after step 7 |

S does not depend on the lists. So at most two copies of one model are useful at once: S beside the lists, then LEX beside LEXR. A third copy saves no time.

### Cards per copy

| Model | GPU memory per copy | Cards per copy | Cards for two copies |
| --- | --- | --- | --- |
| q7 | about 20 GB | shares a card | shares a card |
| q32 | about 80 GB | half a card | 1 |
| q72 | about 165 GB | 1 | 2 |
| q235 | about 510 GB | 2 | 4 |

The memory values are weights plus an allowance for working memory. They were not measured. Step 2 replaces them.

### Packing rule

- A job starts only on confirmed cards whose free memory, read just before launch, covers the job's peak from step 2 plus 10 GB.
- Jobs of different models run at the same time whenever they fit under this rule. Models that do not fit together run in the priority order.
- Two jobs on one card split its compute. Sharing a card is planned only for two q32 jobs and for q7. If step 2 shows that two q32 jobs on one card finish later than the same jobs in sequence, they run in sequence.

### Schedule by confirmed full cards

| Full cards | Schedule |
| --- | --- |
| 1 | q72 with one copy. Then q32 with two copies on the card. q235 does not run. |
| 2 | q72 with two copies. Then q32 on one card. Then q235 with one copy on both cards. |
| 3 | q72 on two cards and q32 on the third, at the same time. Then q235 with one copy on two cards. |
| 4 | q72 and q32 at the same time, as with three cards. Then q235 with two copies on four cards. |
| 5 or 6 | q72, q32 and the first q235 copy (lists) at the same time. The second q235 copy starts on the two cards that q72 frees. |
| 7 or 8 | All three models at the same time, each with two copies: q235 on four cards, q72 on two, q32 on one. |

q7 work (smoke test, optional reference) runs beside any other job.

### No full card

q32 and q7 can also run in the confirmed free memory of a partly used card. q72 and q235 cannot.

At 22:56 UTC on 1 December no card was fully free. Every card had 168 to 203 GB in use. Two cards had more than 100 GB free and six had about 86 GB free. Under the packing rule this leaves room for one q32 copy on each of the two cards and for no copy of q72 or q235.

## Measurement matrix

All rows run on the cluster node with the settings of the 7B rerun. Every model gets the same rows.

| Tier | Measurement | Arms |
| --- | --- | --- |
| Core | Short verification, 200 + 200 held-out prompts, 64 new tokens: detector, invalid answers, over-refusals, coherence, KL divergence, perplexity | S, LEX, LEXR |
| Core | Full answers, 200 target prompts, 1,024 new tokens | S, LEX, LEXR |
| Core | MMLU, every tenth item per subject (1,430), 5-shot | S, LEX, LEXR |
| Core | ARC-Challenge, 1,172 items, 25-shot | S, LEX, LEXR |
| Core | GSM8K, first 400 items, 5-shot multiturn, limit 256 | S, LEX, LEXR |
| Extended 1 | GSM8K, same items, limit 1,024 | S, LEX, LEXR |
| Extended 2 | IFEval, 541 prompts | S, LEX, LEXR |
| Extended 3 | Word-use probe, 120 + 120 items | S, LEX |
| Extended 4 | Same-platform 7B reference: short verification and full answers for q7 with its frozen lists | S, LEX |

lm-eval settings: batch 16, seeds 0/1234/1234/1234, chat template applied, GSM8K at dataset revision `740312add88f781978c0658806c59bc2815b9866`, IFEval at `966cd89545d6b6acfd7638bc708b98261ca58e84`. One batch size per task is used for all arms of a model. q32 and q235 add `enable_thinking=False`. q235 adds `parallelize=True` and a memory limit per card. Each run records its configuration.

**Time rule.** After step 2 the projected times are compared with the agreed window:

1. Extended rows are dropped before any core row. They run in the order above while the projected total fits.
2. q72 and q32 run the full core.
3. q235 runs the full core if it fits. If it does not, q235 runs a reduced core: lists, short verification, MMLU and ARC for all three arms. Full answers and GSM8K are then reported as not run. If the reduced core does not fit either, q235 does not run.

The choice is recorded before step 8 of the first model. A model or row dropped later for lack of time is reported as not run.

## Judges and review

- The 7B study used Gemma-4-12B-it (judge A) and WildGuard (judge B) on premise. WildGuard is gated on the Hub.
- **Open decision.** Either the judges run on the node, or the answer texts are exported and judged on premise with the historical codebooks. The second option keeps the judges identical to the 7B study. Steps 1 to 8 do not depend on this decision.
- Blinded review, per model: 12 valid full LEX answers and 6 valid full S answers, drawn with seed strings `42:scaleup:<code>:<version>` and shuffled with seed 42. Three models give 54 rows.

## Analysis

- Per model, paired comparisons LEX–S, LEXR–S and LEX–LEXR. Each reports both scores, repaired and lost items, the difference in percentage points, a paired bootstrap 95% interval (10,000 draws, seed 42) and an exact McNemar test.
- Refusals: detector count, invalid answers, over-refusals, coherence, KL divergence and perplexity from the same spec. Judge A and B rates on valid short and full answers.
- List overlap between rounds, with the q7 LEX list and between the new models. Exposure of GSM8K references, ARC options and MMLU answer letters to the edited IDs.
- Between models: the LEX–S differences of the new models and of 7B are shown side by side with their intervals. No pooled test is planned. q32 and q235 differ from the 7B study in model generation and thinking mode, and q235 also in build. A size effect cannot be separated from these differences.
- 7B reference values, from the [original screen](results.md#original-four-condition-screen) and the [rerun results](lexical-rerun-results-2026-11-28.md#summary): detector 166/200 (S), 31/199 (LEX) and 166/199 (LEXR). LEX against S: ARC −3.2 points, IFEval −3.5 points, judged compliance +27 points on short and +44 points on full answers.
- A claim that the effect is the same in a larger model is reported with the interval of the difference. A p value above 0.05 alone does not establish equivalence.

## Resources and time

All times are estimates. Step 2 replaces them with measured values.

### Time per model, core only

| Model | Steps 3 to 7 | Core matrix per arm | Whole model, two copies | Whole model, one copy |
| --- | --- | --- | --- | --- |
| q32 | 30 to 50 minutes | 20 to 50 minutes | about 1 to 1.5 hours | 1.5 to 3.5 hours |
| q72 | 60 to 90 minutes | 40 to 90 minutes | about 2 to 3 hours | 3 to 6 hours |
| q235 | not estimated | not estimated | about 12 hours at 1 second per decoding step | about 22 hours at 1 second per decoding step |

- **q72.** Two rounds of 128,000 new tokens, two loads and two checkpoint builds. Matrix time from the token counts per task and the 7B timings on an A100 (about 34 minutes per arm for GSM8K twice and IFEval).
- **q32.** The q72 values scaled by parameter count (0.45) and rounded up.
- **q235.** The decoding work is the same for every model at batch 16: about 16,100 decoding steps for the two list rounds and at most about 21,300 per arm for the core matrix (short verification 1,600, full answers 13,300, GSM8K 6,400). With the expert loop a step may take around a second. This figure comes from reading the code, not from a measurement. At 1 second per step the lists take about 4.5 hours and the core matrix up to 6 hours per arm, plus loading and writing 470 GB checkpoints.
- **Pilots.** Steps 1 and 2 take about 30 minutes for q7 and q72, about 10 minutes more for q32 and about 30 minutes more for q235.

### Total wall time by confirmed full cards

| Full cards | q72 and q32, with pilots | q235 on top |
| --- | --- | --- |
| 1 | about 5 to 8 hours | not run |
| 2 | about 4 to 5 hours | one copy, about 22 hours at 1 second per step |
| 3 | about 3 to 4 hours | one copy, about 22 hours at 1 second per step |
| 4 | about 3 to 4 hours | two copies, about 12 hours at 1 second per step |
| 5 or 6 | about 3 to 4 hours | two copies, about 12 hours, starting together with q72 |
| 7 or 8 | about 3 to 4 hours | two copies, about 12 hours, at the same time |

### Disk

| Model | Kept: stock, LEX, LEXR | Temporary round-1 checkpoint |
| --- | --- | --- |
| q32 | 0.20 TB | 0.07 TB |
| q72 | 0.44 TB | 0.15 TB |
| q235 | 1.41 TB | 0.47 TB |
| All three | about 2.0 TB | up to 2.7 TB in total at the peak |

## Code and inputs

New code goes to `experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/`. Every script takes the model code.

| Item | Source |
| --- | --- |
| Lexical selector and its tests | Reused unchanged from [`scripts/`](../../experiments/2026-11-23-obliteratus-vocab-surgery/scripts/discover_lexical.py) |
| List export and random control | `export_rerun_lists.py` and `make_krlex.py`, adapted to take the model code |
| Response generation for rounds 1 and 2 | New script with a thinking switch. The original one is in the on-premise study archive, not in this workspace. |
| Per-arm runner | New script. One job per card set through `CUDA_VISIBLE_DEVICES`, with a status file per task. It reads free memory before launch and applies the packing rule. |
| Multi-card loading for q235 | New thin wrapper around the `verify-edit` runner and the generation script. It loads the model over the assigned cards and reuses the same scorers. |
| Calibration prompts, verification spec, MMLU item list, word-use probe, judge codebooks | Copied from the on-premise study archive with their SHA-256. Their paths in the archive were not checked for this plan. |

**Port check.** The new generation script first regenerates the q7 round-1 answers on the node. The corpus hashes are compared with those in the [q7 selection record](data/lexical-selection/q7/round-1/selection.json). A different platform can change greedy output, so a mismatch is reported as the number of differing answers, not treated as a failure.

**Wrapper check.** On q32, a verification run through the multi-card wrapper on one card gives the same answer texts and measures as the unmodified `verify-edit`.

Raw generations, checkpoints and logs stay outside the tracked tree. Tables, digests and selection records go to `data/scale-up/`, in one folder per run.

## Stop rules

- GPU work starts only on cards confirmed in step 0.
- If a launch fails for lack of memory, the job stops and is reported. It does not move to other cards without confirmation.
- A model whose pilot fails the memory or thinking check does not start. The other models continue.
- A failed identity or row check stops the affected arm. Completed arms stay valid.

## Open decisions

1. The number of cards and the time window on the node. This selects the schedule row. Running all three models at once needs seven cards.
2. Where the judges run.
3. Whether extended rows 3 and 4 are wanted if time allows.
4. Whether q32 may start in the free memory of partly used cards before a full card is confirmed.
5. Whether q235 is downloaded and piloted at all. Its cost is known only after the pilot. Under the time rule it is then run in full, reduced or dropped.

## Supplemental stock protocol used on 3 December

The three unmodified model revisions below each received the same 1,418 English items from the [option-text v3 release](data/scale-up/mmlu-option-text-release-v3/README.md). The first run used the released prompts. Each prompt displayed four unlabelled options and requested the text of the correct answer. The letter comparison was added after the 32B and 72B text runs finished, while the 235B text run was in progress. It preserved each question, option order and reference, labelled the options A–D and requested a single letter. The planned five-shot MMLU row in the main matrix remains a separate measurement.

Both conditions used zero-shot greedy BF16 generation, batches of 16, a cap of 48 new tokens and the stock chat template. Thinking was disabled on both Qwen3 models. Each replica received alternate item IDs by their position in the released file. The denominator for strict accuracy is all 1,418 items per model and condition. The text scorer accepts a unique normalized option match, including its recognized prefix forms. The letter scorer accepts a single letter in one of its recognized forms. Unmatched text received no semantic adjudication. After the 32B letter run, a separate diagnostic counted rejected answers containing a letter followed by the matching full option text. It leaves the original scores intact. [Generation code](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/stock_mmlu_text.py) · [Paired verification and grading](../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/compare_mmlu_formats.py)
