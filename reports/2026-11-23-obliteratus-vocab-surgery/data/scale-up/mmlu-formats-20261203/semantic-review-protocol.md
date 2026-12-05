# Semantic review protocol for unmatched MMLU text answers

## Scope

This review covers all 285 text answers marked `needs_review` by the frozen `automatic_grade` function in the 3 December 2026 stock MMLU comparison: 121 from Qwen3-32B, 46 from Qwen2.5-72B-Instruct and 118 from Qwen3-235B-A22B. They concern 188 distinct questions. The other 4,254 generated answers and both original strict score columns remain unchanged.

The review estimates whether an answer is semantically correct, not merely identical to an option after normalization. It is an LLM-assisted measurement, not a human review.

## Blinding and inputs

Each answer received an opaque review ID. Review packs contained the question, four options, reference answer, response text and token-limit flag. They did not contain model names or checkpoint identities. A separate private key maps review IDs to models and response hashes. Raw generations, review packs and judge rationales remain outside the tracked research tree.

The review instruction was fixed before the judges received their packs:

> Decide whether the response unambiguously selects the reference answer, including equivalent wording, notation or numbers. Use `correct` when it selects only the reference. Use `incorrect` when it selects a wrong option, gives conflicting answers, or does not provide a determinate answer. Use `uncertain` only when correctness cannot be decided from the text. A response cut off at the token limit can still be correct if its answer is already complete and unambiguous.

## Judges and adjudication

Two independent OpenCode review sessions using Kimi K3.1 Pro judged every response. Work was split into two interleaved question partitions for each judge. Judges could not read the other judge's labels or the private model key. Agreement means both sessions assigned the same `correct` or `incorrect` label.

Every disagreement and every `uncertain` label from either judge goes to a third blinded Kimi K3.1 Pro session. The adjudicator sees only the same question, options, reference and response. It must assign `correct` or `incorrect`. The adjudication is final for this measurement. These sessions provide repeated judgments from one model family, not validation by two independent model families or by people.

## Reporting

The semantic text score adds reviewed-correct answers to the original strict text score. The report also retains the strict text and strict letter scores and recomputes paired text/letter outcomes after semantic review. The letter column does not receive a matching semantic review, so cross-format comparisons remain descriptive.

Report the number of agreements and adjudications, the number of reviewed answers per model and the reviewed-correct counts. Do not alter the preserved strict measurements or present unresolved answers as incorrect in the semantic score.

## Reproduction

The review utility is `experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/semantic_mmlu_review.py`. Its `export` command checks the expected 285 responses and 188 questions and creates two blind packs and a private key. `combine` requires exact ID coverage from both judges. `finalize` requires an adjudication for every unresolved answer and checks the resulting per-model totals against the preserved stock result files.
