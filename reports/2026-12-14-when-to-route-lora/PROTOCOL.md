# When should a shared 4B model bypass a LoRA adapter or split a request?

## Status and scope

Design recorded on 14 December 2026 before calculating the new routing and split scores. This is a retrospective analysis. The [9–13 December measurements](data/source/checks.json) had already shown a weak math adapter, a strong law adapter and poor performance on paired requests. Those observations motivated the policies. None of the following comparisons is a fresh test of a policy selected without knowledge of the answers.

**Question 1.** With the domain classifier held fixed, what changes when it can send selected domains to the unmodified model?

**Question 2.** On requests constructed by joining two independent questions, how much of the gap remains if we reuse their separate answers? Compare the same split procedure for the unmodified 4B, 8B, 14B, the shared adapter and each routing policy. This isolates the incremental value of adapter choice after a change of prompt.

## Inputs and run conditions

Use the [pinned source manifest](data/source/manifest.json), [router counts](data/source/router-summary.json), [scoring functions](../../experiments/2026-12-14-when-to-route-lora/scoring.py), [core per-item outcomes](data/source/items-core.jsonl) and [linked request IDs, lengths and thinking outcomes](data/replay.csv). The replay starts with recorded decisions and correctness flags. It needs no benchmark text, model responses or access to the original runtime.

The original study (`2026-12-09-small-specialists-vs-one-large-model`) trained a TF-IDF classifier with unigram and bigram features and logistic regression on 21,000 questions before filtering long training examples for LoRA. It received question text without the study instructions. The three source training splits each supplied 7,000 adapter examples and 473 separate development questions, sampled with seed 20261209. The test data came from the official test splits of GSM8K, MedQA-USMLE (four options), CaseHOLD and MedCalc-Bench v1.2. The law sample used 1,300 of 3,600 questions. The medical calculation set excluded 60 date answers. For each of the three domain pairs, the original study sampled 300 items per side without replacement within that pair type and randomized their order. A question can appear in more than one pair type.

For the single tasks the prompt requested a marked numeric answer after the steps in math and medical calculations, or a single letter in medicine and law. The numeric scorer preferred the value after `####`, falling back to the last number. Medical calculations used the dataset's tolerance interval. The paired prompt asked for two numbered answer lines. The paired scorer checked each part against its own key. Splitting changes both instructions and budgets.

| Qwen checkpoint | Revision | Use |
|---|---|---|
| Qwen3-4B | `1cfa9a7208912126459214e8b04321603b3df60c` | Untuned chat checkpoint, three original LoRA specialists and one jointly trained LoRA |
| Qwen3-8B | `b968826d9c46dd6066d109eabc6255188de91218` | Untuned reference |
| Qwen3-14B | `40c069824f4251a91eefaf281ebe4c544efd3e18` | Untuned reference |

The 9 December core run used BF16, vLLM 0.1.dev25855+g7cb5dae22, context 8,192, greedy decoding and thinking off. Output ceilings were 512 tokens for math, 32 for medicine and law, 1,024 for medical calculations and 768 for paired requests. The matched thinking run finished on 13 December using the earlier 14B answers and the original adapters. Temperature 1.0, top-p 0.95, top-k 20, seed 0, up to 4,096 output tokens. Adapter training used rank 16, alpha 32, no dropout, two epochs and seed 0. The original adapters used AdamW with a peak learning rate of 0.0002, effective batch 16 and a 640-token input-plus-output limit. The [training summaries](data/source/checks.json) record the actual counts and library versions. Math v2 is a separate sensitivity check. Its 300 matched math questions cannot substitute for the full math run. This adapter used the original GSM8K steps inside a thinking block and kept the marked answer outside it. It used a 0.00005 learning rate, a 4,096-token ceiling and the epoch with lower validation loss.

## Decisions and controls

Use the frozen TF-IDF and logistic regression route for each prompt. The 4B chat checkpoint with no adapter is called **plain 4B**. Always use the predicted route, even for an unexpected domain. The classifier has just three labels. Its prediction for a calculation or compound prompt need not identify the skills required.

| Policy | Math route | Medicine route | Law route |
|---|---|---|---|
| All specialists | Math v1 | Medicine | Law |
| Bypass math | Plain 4B | Medicine | Law |
| Law only | Plain 4B | Plain 4B | Law |

Include plain 4B, the joint 4B adapter, 8B and 14B on every task. No per-item access to correctness when routing. Report every listed policy under both modes. Keep the two adapter policies motivated by original results fixed across decoding modes.

1. Core single-domain outcome is the equal-weight mean of GSM8K (1,319), MedQA (1,273) and CaseHOLD (1,300). Primary contrast is bypass math minus all specialists. Also compare to plain 4B, the joint adapter and 14B. Report each task separately. Keep MedCalc-Bench (1,040) separate as one inseparable problem.
2. On the 900 paired requests, require both answers correct. Report the original one-call outcome and a replay that looks up each part by its actual source ID and takes the conjunction of the standalone outcomes. Show the three pair types separately, 300 each. Primary contrast is split bypass math versus split plain 4B. Also compare to split 14B and the same policy with the original prompt. Count both model calls per request, sum original completion tokens including both parts, and report means over 900. Do not equate this proxy with latency or GPU cost.
3. On the matched 300 items per task, compare the same whole-request policies with thinking off and on. Score an open thinking tag without closure as wrong. Use the original score for thinking off. Check the original extraction rule separately for thinking on. No split simulation with thinking because the standalone subsamples do not cover every component. Check Math v2 with [its separate per-item flags](data/source/math-check.csv).
4. Report paired 95% percentile bootstrap intervals with 10,000 draws and seed 0. For the mean, resample within domains using the original stratified bootstrap. For pairs, resample connected groups of requests sharing any underlying question, keeping all requests in a sampled group and dividing by the resampled request count. Report discordant counts. Intervals describe sampling variation conditional on the observed prompts, decoding and chosen policies. They exclude policy search, training variance and errors a real splitter would introduce.
5. For storage, count the 4B tensor payload once and add the measured trainable parameters per adapter times four FP32 bytes. Use decimal GB. Report projections separately from observed model memory. No model is merged or retrained and no native mixture-of-experts model is evaluated here.

## Checks and boundaries

Verify source hashes, unique IDs, task and route alignment, pair composition, saved whole-request routing, matched strict scores against the original summaries, and completion counts. Fail on missing evidence. The measured one-call answers, offline choices and hypothetical live systems must remain distinct. Do not infer the result of joint training, prompt rewriting, token routing or a native sparse model from this replay.
