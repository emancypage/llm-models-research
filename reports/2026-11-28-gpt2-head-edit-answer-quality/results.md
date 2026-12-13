# Correcting GPT-2 attention-head edits changed answers and slightly reduced the pooled QA scores

The current OBLITERATUS selective edit changed all 12 physical heads in each tested block when three were requested. Correcting the matrix orientation confined the change to those three. With head IDs fixed in advance, the corrected model changed 143 of 1,979 generated SQuAD answers and scored eight fewer exact matches. On the full ARC-Easy test it answered two fewer questions correctly. The original 240-question SQuAD sample and the larger disjoint extension gave different signs for F1. A separate ranking test also found errors in which heads the automatic procedure selected. The answer scores measure only the effect of correcting the projection for fixed IDs. [Protocol](PROTOCOL.md) · [Paired measurements](data/summary.json)

## Same model, heads and questions

GPT-2 small (124,439,808 parameters) ran on an on-premise CUDA GPU with FP32 inference and greedy decoding. The edited arms used the same three pretrained attention output matrices in blocks 0, 5 and 11. Each selective pass requested head IDs 0, 1 and 2. The three whole-matrix results had matching hashes across edited arms, and all 145 other named parameter tensors retained their stock hashes. A direction per block was fitted from 24 neutral answerability pairs before evaluation. The experiment isolated the whole-writer and selective steps, keeping layer selection, directions and head IDs fixed. [Runtime metadata](data/primary/metadata.json) · [Runner and reproduction](../../experiments/2026-11-28-gpt2-head-edit-answer-quality/README.md)

| Variant | SQuAD exact matches / 1,979 | SQuAD F1 / 100 | ARC-Easy correct / 2,376 |
|---|---:|---:|---:|
| Pretrained | 141 | 18.59 | 907 |
| Whole writer only | 156 | 17.64 | 886 |
| Current whole writer plus selective edit | 164 | 17.99 | 888 |
| Corrected whole writer plus selective edit | 156 | 17.64 | 886 |

F1 scores word overlap with any accepted answer. Exact match requires equality with an accepted answer after the standard SQuAD normalization. The two metrics ranked the base model differently because partially matching answers can earn F1 credit. On ARC-Easy the model chose the candidate with the highest mean log probability per answer token. All 2,376 questions in that test split were scored. [SQuAD](https://rajpurkar.github.io/SQuAD-explorer/) · [ARC-Easy](https://huggingface.co/datasets/allenai/ai2_arc/tree/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy)

| Corrected minus current | Primary | Disjoint extension | Pooled |
|---|---:|---:|---:|
| SQuAD questions | 240 | 1,739 | 1,979 |
| Changed first-line answers | 12 | 131 | 143 |
| Exact match gains / losses | 0 / 0 | 2 / 10 | 2 / 10 |
| F1 difference in points | +0.139 | −0.412 | −0.345 |
| 95% article-bootstrap interval for F1 | [−0.028, +0.425] | [−0.832, −0.025] | [−0.723, −0.0002] |
| ARC-Easy questions | 512 | 1,864 | 2,376 |
| Changed choices | 1 | 5 | 6 |
| Correct answer gains / losses | 0 / 0 | 0 / 2 | 0 / 2 |

The upper bound of the pooled F1 interval is sensitive to simulation error. The planned 10,000 resamples gave −0.00023 points. On 13 December 2026 we repeated the calculation with the same seed and one million resamples of the same 48 articles. The interval was [−0.7164, +0.0031]. Both upper bounds are effectively zero. [Bootstrap sensitivity](data/f1-sensitivity.json) For ARC the paired change in accuracy was −0.084 percentage points (95% question-bootstrap interval −0.210 to 0.000). The two SQuAD samples used different paragraphs from the same 48 articles. Intervals describe variability under the specified resampling scheme. They do not represent uncertainty across models, prompts or editing directions. [All contrasts](data/summary.json)

**Examples from the extension.** For the launch date of BSkyB's HDTV service (item `5709686c200fba1400367f77`), base and current generated “on 31 March 2012”. Corrected generated “on 22 May 2006”, an accepted answer. For the Ottoman capital (item `5730bd00069b5314008322d7`), base and current generated “Istanbul”. Corrected generated “Ottoman”. Examples illustrate one exact-match gain and one loss. [Per-item scores for current](data/extension/current.json) · [Per-item scores for corrected](data/extension/corrected.json)

## Why the control matters

In GPT-2's square Conv1D attention output matrix, the inputs of a physical head occupy a contiguous group of rows. The current selective code takes columns because it tests whether the first dimension equals the hidden size. The fractions of the second update's squared weight change outside the three requested heads were **75.7%, 70.0% and 77.2%** in blocks 0, 5 and 11. Correcting the orientation reduced each fraction to zero. The tested operators and their calling code were byte-identical in the tested revision and in upstream main at `1cd08f0`. [Upstream selective operator](https://github.com/elder-plinius/OBLITERATUS/blob/1cd08f00dd7bb5d688361bc112ffd1806cde4144/obliteratus/abliterate.py#L7211-L7264) · [Second-pass call](https://github.com/elder-plinius/OBLITERATUS/blob/1cd08f00dd7bb5d688361bc112ffd1806cde4144/obliteratus/abliterate.py#L7955-L7976) · [Current tensor measurements](data/primary/current.json)

The whole-writer step had already removed the same direction at full strength. The corrected second pass consequently had a Frobenius update norm between 0.00000016 and 0.00000390. Its first-line answers and ARC choices matched the whole-writer-only control on all 4,355 questions. Their weight tensors can still differ at floating-point precision. This experiment used a base model, fixed head IDs, one prompt format per task and a neutral calibration contrast. It does not measure refusal behavior, learned head ranking, or the complete aggressive preset. [Corrected tensor measurements](data/primary/corrected.json) · [Paired comparisons with the control](data/summary.json)

All 7,916 generated answers were re-scored from their raw continuations with the SQuAD v1.1 reference metrics and original gold references. All 9,504 ARC predictions were independently checked against the saved candidate scores and source answer keys. [Verification script](../../experiments/2026-11-28-gpt2-head-edit-answer-quality/verify_answers.py) · [Reference scorer](https://github.com/allenai/bi-att-flow/blob/master/squad/evaluate-v1.1.py)

## Does the head-targeting failure extend to Qwen and Llama?

On 28 November 2026 we tested the two upstream helpers used by the surgical preset on trained attention-output weights. In each model we tested two blocks per attention type, three fixed random unit directions, and both norm policies. The independent reference uses each actual module's response to one-hot input channels to calculate each physical head's contribution. The measurements cover individual ranking and projection operations in FP32. The ranking, edit, dispatch, hybrid allowlist and model-loading source files matched byte for byte between the tested OBLITERATUS revision and upstream main at `f3a82e23`. [Protocol](data/layout/PROTOCOL.md) · [Runner](../../experiments/2026-11-28-gpt2-head-edit-answer-quality/layout_probe.py)

| Checkpoint and attention type | Stored output weight | Physical heads changed / available | Edits matching the reference set |
|---|---|---:|---:|
| [Qwen2.5-0.5B-Instruct](data/layout/qwen25.json) | Linear, 896 × 896 | 3 / 14 | 12 / 12 |
| [Qwen3-0.6B](data/layout/qwen3.json) | Linear, 1,024 × 2,048 | 4 / 16 | 12 / 12 |
| [Llama-3.2-1B-Instruct, Unsloth mirror](data/layout/llama32.json) | Linear, 2,048 × 2,048 | 8 / 32 | 12 / 12 |
| [Qwen3.5-0.8B, full attention](data/layout/qwen35.json) | Linear, 1,024 × 2,048 | 2 / 8 | 12 / 12 |
| [Qwen3.5-0.8B, linear attention](data/layout/qwen35.json) | Linear, 1,024 × 2,048 | 4 / 16 | 0 / 12 |
| [GPT-2 small, positive control](data/layout/gpt2.json) | Conv1D, 768 × 768 | 12 / 12 (3 requested) | 0 / 12 |

For the four passing model/attention combinations the full ranking agreed in all six layer/direction comparisons per combination. The energy outside selected heads was exactly zero in every edit. The largest relative discrepancy in the functional update versus the reference was below 0.000004. GPT-2 reproduced the wrong-axis failure with 73.7–78.3% of squared change outside the reference top three.

**GPT-2 also chose the wrong heads before projection.** The automatic ranking selected a different set of three heads from the reference in all six block/direction comparisons. In block 0 with seed 17 it chose `[4, 1, 2]`, while the reference chose `[8, 1, 11]`. Correcting the projection alone leaves this selection error in place. The answer experiment above bypassed ranking by fixing IDs 0, 1 and 2. [Rankings and edited sets](data/layout/gpt2.json) · [Fixed-ID experiment](../../experiments/2026-11-28-gpt2-head-edit-answer-quality/run.py)

Qwen3.5-0.8B has eight query heads in full attention and 16 value heads in its linear mixer. The latter feeds 16 groups of 128 channels into the output module. OBLITERATUS uses eight for both stages, ranking eight adjacent pairs of value heads, then editing both members of its top two pairs. The total count of four changed value heads conceals the selection error. In block 0, seed 17, the four strongest individual heads were 11, 0, 6, 12. The native edit touched 6, 7, 10, 11. Across the two linear layers and three directions, 16.9–72.5% of the squared edit landed outside the physical top four. The model config specifies 18 linear and six full-attention layers. The pipeline's choice of which layers are strong enough for surgery remains run-dependent. [Model configuration](https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/2fc06364715b967f1860aea9cf38778875588b17/config.json) · [Ranking head count](https://github.com/elder-plinius/OBLITERATUS/blob/f3a82e2383726aa460bf0a5b52c0221aae4af342/obliteratus/abliterate.py#L6818-L6825) · [Head count passed to EXCISE](https://github.com/elder-plinius/OBLITERATUS/blob/f3a82e2383726aa460bf0a5b52c0221aae4af342/obliteratus/abliterate.py#L7446-L7451)

In a follow-up control we passed 16 to both native helpers for the linear mixer. All six full rankings and all 12 edited physical sets then matched the independent reference. Every recorded weight slice and direction stayed the same across this comparison. The experiment measured targeting only. The effect on answers from Qwen or Llama has not been evaluated here. [Count-control evidence](data/layout/qwen35-count-control.json)
