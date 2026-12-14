# When should a 4B model use an adapter?

14 December 2026 · [Protocol](PROTOCOL.md) · [Results and intervals](data/results.json) · [Per-request measurements](data/replay.csv) · [Reproduction](../../experiments/2026-12-14-when-to-route-lora/README.md) · [Study log](../../session-logs/2026-12-14-when-to-route-lora.md)

**The plain model was the better math specialist in this replay.** On the original 3,892 single-domain questions, bypassing the math adapter raised the three-domain mean from 76.61% to 80.20% with thinking off. With thinking on, using only the law adapter gave 81.78% against 83.89% for 14B on the matched 900 questions. The difference is too uncertain to claim parity.

**For independent questions, the prompt made a large difference.** On 900 constructed pairs, the same policy that bypassed math solved both parts in 70 cases when it answered the combined prompt. Reusing the two standalone answers gave 579. Plain 4B also gained from splitting. The additional gain from selective routing after splitting was 159 pairs.

This is an offline replay of [recorded outcomes from 9–13 December](data/source/items-core.jsonl). We chose the policies after seeing domain scores. The measured inputs are real model answers. The new choices are simulations with known question boundaries. No new model, live splitter, merged adapter or native mixture of experts was tested.

## 1. Which adapter earned its place?

The classifier identified the domain of all 3,892 standalone items correctly. Its job was to predict a domain. A correct domain prediction does not guarantee that the matching adapter improves the answer. We used the stored route and varied only the choice of weights. Plain 4B is the already instruction-tuned Qwen3-4B chat checkpoint with no adapter, distinct from Qwen3-4B-Base.

| Policy, thinking off | Math / 1,319 | Medicine / 1,273 | Law / 1,300 | Mean | Medical calculation / 1,040 |
|---|---:|---:|---:|---:|---:|
| Plain 4B | 91.66% | 57.03% | 60.08% | 69.59% | 25.29% |
| Joint adapter | 80.14% | 62.22% | 86.92% | 76.42% | 13.17% |
| All three specialists | 80.89% | 63.47% | 85.46% | 76.61% | 23.17% |
| **Bypass math** | **91.66%** | **63.47%** | **85.46%** | **80.20%** | **23.08%** |
| Law adapter only | 91.66% | 57.03% | 85.46% | 78.05% | 25.29% |
| Plain 8B | 93.10% | 61.98% | 54.31% | 69.80% | 40.87% |
| Plain 14B | 94.01% | 70.07% | 65.23% | 76.44% | 42.69% |

Replacing Math v1 fixed 189 answers and lost 47. The mean assigns equal weight to the three domains. Its change was **+3.59 percentage points** (95% paired interval +2.86 to +4.32). Against 14B, the same policy gained 3.76 points (+2.40 to +5.11). That gain depends on the weight of law. A single medical calculation requiring both reading and arithmetic remains a major weakness, with 240 correct versus 444 for 14B. Splitting independent requests does not address this problem.

### Matched decoding comparison

These means use the same 300 prompts per domain. The final-answer rule rejects unclosed thinking sections. The original extractor could count a number from unfinished reasoning. Both rules appear here because they change the apparent benefit of routing.

| Policy | Off | On, original extractor | On, final answers |
|---|---:|---:|---:|
| Plain 4B | 70.78% | 74.22% | 73.22% |
| Joint adapter | 77.00% | 42.56% | 19.56% |
| All three specialists | 77.11% | 75.44% | 55.00% |
| Bypass math | 80.33% | 82.00% | 81.56% |
| Law adapter only | 78.56% | 82.22% | 81.78% |
| Plain 8B | 70.78% | 77.00% | 75.44% |
| Plain 14B | 77.00% | 84.33% | 83.89% |

With thinking and the final-answer rule, the law-only policy gained 77 law answers over plain 4B (254 versus 177). Medicine contributed 206 correct with the adapter versus 208 without. The law-only difference from 14B was −2.11 points (−4.56 to +0.33). The data do not establish equivalence or a reliable advantage from dropping medicine. Thinking also changed sampling and length limits.

## 2. What happens when two questions arrive together?

We matched each part to its original standalone ID. Both answers must be right. “Whole” uses one original response. “Split” uses the pair of standalone answers, two calls in a live implementation. Rows report mean generated tokens per request summed across calls. Short failures can make a weak system look inexpensive.

| Policy, thinking off | Whole / 900 | Split / 900 | Split accuracy | Whole → split output tokens |
|---|---:|---:|---:|---:|
| Plain 4B | 275 | 420 | 46.67% | 263.72 → 190.27 |
| Joint adapter | 0 | 529 | 58.78% | 3.07 → 62.61 |
| All three specialists | 63 | 544 | 60.44% | 28.13 → 62.50 |
| **Bypass math** | **70** | **579** | **64.33%** | **29.82 → 173.92** |
| Law adapter only | 160 | 535 | 59.44% | 113.14 → 179.48 |
| Plain 8B | 453 | 392 | 43.56% | 214.78 → 185.43 |
| Plain 14B | 478 | 532 | 59.11% | 173.95 → 166.05 |

- Split bypass versus split plain 4B gained 205 pairs and lost 46. The difference was **+17.67 points** (+14.15 to +21.11).
- Against split 14B it gained 162 and lost 115, or +5.22 points (+1.46 to +8.89). The 47-pair lead came from math–law (+45) and medicine–law (+21), offset by math–medicine (−19). Each pair type had 300 requests.
- Splitting helped plain 4B by 145 pairs but hurt 8B by 61. Each standalone prompt has its own instructions and budget. The joint adapter emitted only about three tokens per whole request. The comparison includes compliance with the two-answer format and cannot isolate a change in reasoning ability.

The 1,800 component slots contain 1,602 distinct questions. Overlap links the 900 requests into 702 groups, the largest containing five requests. Paired intervals resample those groups. The replay assumes perfect boundaries, successful recombination and unchanged standalone results. Output counts omit input tokens, routing, queuing, adapter loading and retries. They cannot establish latency or throughput. There is no comparable split score with thinking because the five matched samples were drawn independently.

## 3. Why storing more adapters differs from training a larger model

[LoRA](https://arxiv.org/abs/2106.09685) learns a low-rank weight update. A merge adds the update to the original matrix without changing its shape. Training adapter B after merging A changes B's starting point. B then depends on that exact parent. Adding two independently trained updates to one matrix is a different experiment from sequential training. Neither operation creates an extra reasoning pass. Keep the original weights and compare the merged and unmerged outputs before continuing. See [PEFT 0.22.0](https://huggingface.co/docs/peft/v0.22.0/package_reference/lora).

Our classifier picks one adapter for an entire request. [Mixture of LoRA Experts](https://arxiv.org/abs/2404.13628) studies learned combinations inside the network. A native sparse model has its own architecture and training. For example, [Qwen3-Next-80B-A3B](https://huggingface.co/Qwen/Qwen3-Next-80B-A3B-Instruct) has about 80B total parameters and 3B active per token, 512 routed experts with 10 selected and one shared expert. An active parameter count alone predicts neither equal quality nor equal latency.

The measured base tensor payload is 8,044,936,192 bytes. Each [rank-16 adapter](data/source/checks.json) has 33,030,144 FP32 parameters, adding 132,120,576 bytes. Three separate full 4B checkpoints would store about 12B parameters. Three adapters share one backbone and add about 99.1M parameters.

| Adapters stored | 0 | 1 | 3 | 10 | 50 | 100 | 500 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Projected weight payload, decimal GB | 8.04 | 8.18 | 8.44 | 9.37 | 14.65 | 21.26 | 74.11 |

These are arithmetic projections at the recorded dtypes. A runtime may cast or cache adapters. The estimates exclude the router, optimizer, activations, token cache and serialization overhead. They say nothing about how many adapters can be served concurrently or whether more adapters help.

## 4. Limits encountered

- **Memory and architecture.** A Qwen3.5-4B trial without optimized kernels reached 91.43 GiB. Memory exhaustion terminated another workload and lost in-progress work. This forced a change of model family. The Qwen3 runs added memory admission checks and per-process limits. The four original adapters peaked at 23.3–28.5 GiB. See the [training measurements](data/source/checks.json).
- **Serving and incomplete output.** A 14B run with 96 client workers timed out. The retry used 16 and preserved saved rows. A later teacher pilot initially saved only three results while earlier requests blocked ordered writes. Completion-order writes fixed that issue. The pilot stopped at 227 stored math responses after the scope changed. None trained Math v2. These are separate incidents.
- **Scoring and training.** Math v1 left 253 of 300 thinking sections open. [Math v2](data/source/math-check.csv) closed all 300 but scored 221/300 against 274/300 for plain 4B. Counting numbers inside unfinished answers changed v1 from 35 to 217 correct. In a post-hoc grouping by the number of lines before the reference answer marker, both scored 81/85 on two-line solutions. On longer ones, the plain model scored 193/215 and Math v2 scored 140/215. Brevity is a hypothesis, not a proven cause. Learning rate and checkpoint selection also changed. Validation loss alone did not establish task accuracy.
- **Generalization.** One training seed, public benchmarks and easily separable domains favor simple routing. Medical and legal multiple choice do not measure professional competence. The observed leads depend on domain mix. All policies were motivated by prior outcomes. Intervals exclude that selection bias.

## 5. Development priorities and decision rules

1. **Test routing on unseen requests first.** Freeze the domain rules on development data. Compare plain 4B, law-only, bypass math and 14B on new single, independent paired and genuinely coupled requests. Run both a real splitter and a human-boundary control. Count wrong splits, missing parts, whole-request accuracy, input and output tokens, calls, cold and warm latency (median and 95th percentile), and peak memory at equal concurrency. Keep the extra routing step only if a held-out gain survives against an equally split baseline within a declared cost budget.
2. **Repair math before adding specialists.** Recheck both 4B arms with matched sampling at the [recommended temperature](https://huggingface.co/Qwen/Qwen3-4B#best-practices). Compare original solutions and verified self-generated solutions on identical training IDs. Then test broader data separately. [Open Thoughts 4](https://huggingface.co/datasets/marin-community/open-thoughts-4-30k-math-qwen3-4b-annotated-32768-tokens-n8-rejection-sampling-strict-match) uses answer agreement with 32B. [Nemotron-Math-v2](https://huggingface.co/datasets/nvidia/Nemotron-Math-v2) offers multiple reasoning budgets. Exclude tool-dependent examples if no execution is available. Deduplicate by problem and near-duplicate family against all evaluation sets. Track rejected long examples, match supervised-token budgets and select by generated dev accuracy. Require gains over plain 4B on fresh math and a transfer set before routing math to an adapter.
3. **Compare composition only after validating each expert.** Contrast independent adapters, a weighted combination and both orders of merge-then-train. Keep update budgets comparable and measure retention after each stage. A learned layer-level mixture needs a separate training and serving test. Compare with a native sparse model only when its weights, context cache and runtime fit under a common, documented precision and latency budget.

[Analysis code](../../experiments/2026-12-14-when-to-route-lora/replay.py) · [Source checks](../../experiments/2026-12-14-when-to-route-lora/extract.py) · [Original router counts](data/source/router-summary.json) · [Dataset revisions](data/source/manifest.json)
