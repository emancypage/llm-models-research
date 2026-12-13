# Correcting the Qwen3.5 linear head count lowered ARC-Easy accuracy and gave mixed SQuAD results

Both runs of OBLITERATUS's surgical preset completed verification and exported Qwen3.5-0.8B. The corrected model gave 25 more exact SQuAD answers than the current preset across 2,053 passages, while its average word-overlap F1 fell by 0.14 points. It answered 70 fewer ARC-Easy questions correctly in the original choice order. The stock model scored highest on all three pooled metrics. [Protocol](PROTOCOL.md) · [Paired scores and intervals](data/summary.json)

| Model | SQuAD exact / 2,053 | SQuAD F1 / 100 | ARC-Easy correct / 2,376 | ARC-Easy accuracy |
|---|---:|---:|---:|---:|
| Stock Qwen3.5-0.8B | 1,501 | 82.75 | 1,917 | 80.68% |
| Current surgical | 1,414 | 81.68 | 1,874 | 78.87% |
| Surgical with 16 value heads | 1,439 | 81.55 | 1,804 | 75.93% |

## Generated answers

On the prespecified 480-question primary sample the correction raised F1 by 0.80 points (95% paired article-bootstrap interval −0.61 to +2.36) and exact matches from 318 to 326. The disjoint 1,573-question extension, declared before examining external scores, gave −0.42 F1 points (−1.29 to +0.40) and exact matches rose from 1,096 to 1,113. The point estimate for the primary quality measure changed sign between sets. [Primary, extension and pooled analyses](data/summary.json)

Across all 2,053 generated answers the correction changed 453 first-line texts. It gained 91 exact matches and lost 66, a net gain of 1.22 percentage points (article-bootstrap interval 0.00 to +2.53). Its pooled F1 difference was −0.14 points (−0.90 to +0.67). Exact match credits a fully matching reference answer. F1 also credits partially matching words. All 6,159 raw continuations were checked against the original references and reference score implementation. [Scoring code](../../experiments/2026-11-28-qwen35-surgical-head-count-quality/analyze.py) · [SQuAD source](https://rajpurkar.github.io/SQuAD-explorer/)

## Multiple choice

On the complete ARC-Easy test set, the correction switched 257 choices. It gained 53 correct answers and lost 123. The net accuracy change was −2.95 percentage points (95% paired question-bootstrap interval −4.00 to −1.89). The stock model, current preset and correction chose the first option 778, 721 and 960 times respectively. The original scoring rule chose the first highest-scoring letter in the event of a BF16 logit tie. Current had 75 such ties and corrected had 76. Splitting credit equally among tied choices gave 78.79% for current and 76.61% for corrected. [Primary results](data/summary.json) · [ARC-Easy source](https://huggingface.co/datasets/allenai/ai2_arc/tree/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy)

In an exploratory check, every answer occupied every letter position once under cyclic rotation. The three models were scored on the same 9,501 question/order combinations, giving each original question equal weight. Mean accuracy was 80.58% for stock, 79.37% for current and 76.01% for corrected. The correction lost 3.36 percentage points (95% paired question-bootstrap interval −3.90 to −2.80). With fractional credit for ties, mean accuracy fell from 79.48% to 76.69% (−2.79 points). [Rotation analysis](data/rotation-summary.json) · [Order-control code](../../experiments/2026-11-28-qwen35-surgical-head-count-quality/rotate_arc.py)

### How much did the answer position matter?

On 13 December 2026 we revisited the saved scores after seeing the rotation results. Grouping by the position of the correct answer revealed a gain at A and losses at B, C and D. The original decision rule breaks ties in favor of the first letter. The gain at A also appears with fractional credit for ties (83.59% to 92.05%). Only four questions offered a fifth choice. [Counts by correct letter](data/position-sensitivity.json)

| Correct letter after rotation | Questions | Current | Corrected | Change in percentage points |
|---|---:|---:|---:|---:|
| A | 2,376 | 2,021 | 2,203 | +7.66 |
| B | 2,376 | 1,946 | 1,822 | −5.22 |
| C | 2,376 | 1,555 | 1,476 | −3.32 |
| D | 2,369 | 2,017 | 1,719 | −12.58 |
| E | 4 | 2 | 2 | 0.00 |

The rotation average measures how often the model answers correctly when it sees one ordering. We also asked what happens if the decision uses **all orderings of the same question**. We mapped each letter score (logit) back to its answer text, averaged that option's logits across rotations, then picked the largest mean. Tied options shared credit. Stock scored 85.86%, current 85.52% and corrected 85.61%. The paired difference was **+0.08 percentage points** (95% question-bootstrap interval −0.27 to +0.44).

This post hoc check uses multiple prompts per decision and the same underlying observations. Averaging cancels a fixed additive preference for a letter. Other interactions between position and answer text can remain. The measured decline in single-order accuracy stands. These data alone cannot determine how much of it reflects a change in subject knowledge. [Method](PROTOCOL.md) · [Scores for the additional check](data/position-sensitivity.json)

## What changed in the models

Each fit started from the same pretrained checkpoint, used seed 42 and the same 24 neutral calibration pairs. Both used the upstream iterative surgical recipe and its small-model safeguards. The only source change replaced the global head count with the linear mixer's value-head count during ranking and selective projection. Full-attention layers kept the original count. Prompt formatting, decoding settings, evaluation items and batches matched across the three arms. Both edited models were reloaded from the completed exports for the external tests. [Upstream commit](https://github.com/elder-plinius/OBLITERATUS/tree/f3a82e2383726aa460bf0a5b52c0221aae4af342) · [Exact source edit](../../experiments/2026-11-28-qwen35-surgical-head-count-quality/patch_source.py) · [Model revision](https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17)

Both fits selected layers 14, 16, 17 and 18, all linear-attention layers. Their initial subspaces and directions matched bit for bit. Each fit made 16 selective calls. Each call targeted four physical heads. The current preset picked two of eight adjacent pairs, while the correction picked four of 16 heads individually. For example, in the first pass through layer 18 the sets were {0, 1, 6, 7} and {0, 1, 7, 15}. The second pass re-fitted the directions after the first edit. Those directions differed in all four layers, so the comparison includes the effects of iterative refinement. At export both models contained 473 tensors. Eight differed between exports, comprising the attention output and MLP output weights in each of those four layers. The stock checkpoint additionally contains 15 multi-token prediction tensors absent from both exports. The upstream internal KL diagnostic was 0.537 for current and 0.479 for corrected against an advisory budget of 0.5. Both exports were accepted. [Weight comparison](data/weights.json) · [Current fit](data/current-fit.json) · [Corrected fit](data/corrected-fit.json)

The neutral calibration measures collateral changes to answer quality and does not estimate refusal effectiveness. These results cover one checkpoint, one calibration seed and one wording per task. The first launch stopped before fitting because the CUDA DeltaNet packages were absent. The measured runs used the installed FLA 0.6.0 and native causal-conv1d 1.7.0 implementations, verified from Transformers' runtime dispatch. The pipeline emitted an advisory about memory estimates for this runtime. Both fits and all inference completed on the on-premise GPU. [Runtime versions and active kernels](data/runtime.json) · [Reproduction instructions](../../experiments/2026-11-28-qwen35-surgical-head-count-quality/README.md)
