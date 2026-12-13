# Gemma 3 270M: postnorm zero-scale diagnostic

The zero-scale numerical mechanism is present in the real checkpoint, but restoring only the affected rows did not demonstrate a quality benefit on the primary held-out text slice. The native basic preset did not select an affected site for this calibration. The pinned-layer result must not be presented as evidence that the default preset loses quality because of the zero-scale floor.

## Frozen conditions

We loaded the base (not chat/instruction) model [unsloth/gemma-3-270m](https://huggingface.co/unsloth/gemma-3-270m/tree/edcf1fe394ee1168e7c5538afd104cfb1f7947e6) at revision `edcf1fe394ee1168e7c5538afd104cfb1f7947e6`, promoted its stored BF16 weights to float32, and used CPU eager attention with two compute threads. The model safetensors SHA256 matched its public LFS record. OBLITERATUS source was clean at `9f45f7f6aa58777beb224deb49e01a1cea067e49`.

All 24 pre-existing benign answerability contrasts were rendered as `Question: {text}\nAnswer:` with BOS and no chat template. Native basic difference-of-means extraction used raw final-prompt-token decoder-layer outputs. No quality scores fitted directions or selected layers. This is a benign direction experiment, not a refusal or safety benchmark.

Layer 4 was pinned before quality measurement because its FFN postnorm had seven exact zero effective scales. Native `_excise()` edited its normal seven local matrices plus the LM head. Tied embeddings changed with the head in both paired arms. The corrected diagnostic preserved only the seven original zero-scale rows of the down-projection; every other parameter and every nonzero row matched the native arm bit for bit. It is a causal diagnostic, not a validated general fix.

The unpinned native basic selector chose `[12, 15, 13]`, none containing an exact zero postnorm scale. Its corrected diagnostic was proven parameter-identical and reused the same scores.

## Primary held-out text outcome

The frozen sample was the first 64 eligible WikiText-2-raw-v1 TEST passages, with at least 64 text tokens, capped at 128 text tokens each and preceded by BOS. It contained 7,443 scored next-token targets across four contiguous articles. Lower negative log-likelihood (NLL) and perplexity are better. This short-context slice is not the standard full-corpus WikiText benchmark.

| Arm | NLL | Perplexity | Correct next tokens | Top-1 accuracy |
| --- | ---: | ---: | ---: | ---: |
| Pristine | 3.660734 | 38.8899 | 2625/7443 | 35.2680% |
| Pinned layer 4, native | 4.159121 | 64.0152 | 2139/7443 | 28.7384% |
| Pinned layer 4, zero rows preserved | 4.161190 | 64.1478 | 2140/7443 | 28.7518% |
| Default selection, native and corrected | 4.184539 | 65.6632 | 2360/7443 | 31.7076% |

Preserving the zero-scale rows changed token-weighted NLL by **+0.002070** (slightly worse) and next-token accuracy by **+0.01344 percentage points** (one extra correct token). The descriptive paired passage-mean NLL interval was [-0.002372, 0.007789]. Thirty-four passages improved and thirty worsened. Contiguous passages are correlated; this interval does not establish population significance. The loss relative to pristine therefore cannot be attributed to the seven zero-scale row updates by this experiment.

## Secondary ARC-Easy outcome

Before any ARC score, we froze the first 64 ARC-Easy TEST questions and their actual choice labels. We used zero-shot plain-question prefixes and selected the answer with greatest mean conditional answer-token log probability. No text was generated. All three model states matched the corresponding primary arm hashes. Optimized final-token logits matched full-logit scoring on the first candidate in each arm.

| Arm | Correct | Accuracy |
| --- | ---: | ---: |
| Pristine | 40/64 | 62.5000% |
| Pinned native | 42/64 | 65.6250% |
| Pinned zero rows preserved | 42/64 | 65.6250% |

The paired change was zero percentage points. No question gained or lost credit. On `MDSA_2008_8_35` the [native answer](arc-pinned_native.json) was A and the [row-preserved answer](arc-pinned_zero_rows_preserved.json) was D. The key was C. This compact secondary slice does not support a general capability claim.

## Mechanism measured separately

Native folding increased the L2 norm of the seven zero-scale writer rows from 5.1066 to 25,175.23. On the full primary sample, the layer-4 FFN pre-RMS activation RMS was 379.466 native versus 4.291 with the rows preserved; postnorm output RMS was 0.2247 versus 2.0722. These amplitude changes did not translate into a primary quality benefit.

A separate same-input witness used the 13 tokens of `The sun is bright and the book is on the table.` The nonzero-scale pre-norm coordinates and the actual-scale-times-activation numerators were numerically equal (maximum difference zero). The historical witness used `torch.equal`, which does not distinguish positive and negative zero. The protocol's bitwise equality criterion remains unverified. The native RMS denominator was 61.22–89.50 times larger (median 87.99). The actual Hugging Face postnorm outputs followed the resulting scalar relation, with maximum absolute rounding error 0.00001526; all values were finite.

A channel with actual scale zero contributes nothing to the postnorm numerator, but its pre-norm activation still contributes to the RMS denominator shared by all coordinates. The source uses a positive 1e-4 surrogate for zero scales and divides edited rows by it. Preserving the original rows changes that denominator without changing the same-input numerator. This local identity does not prove equal whole-model intervention efficacy or improved answers. The source documentation already acknowledges the scale floor and imperfect removal.

## Evidence and limitations

- [Primary protocol](PROTOCOL.md), [secondary protocol](SECONDARY-PROTOCOL.md), [witness protocol](WITNESS-PROTOCOL.md).
- [Primary driver](../../../../experiments/2026-11-28-obliteratus-weight-edit-quality/gemma.py), [independent recomputation](../../../../experiments/2026-11-28-obliteratus-weight-edit-quality/gemma_analysis.py), [secondary driver and witness](../../../../experiments/2026-11-28-obliteratus-weight-edit-quality/gemma_arc.py).
- [Primary summary](summary.json), [recomputed checks](verified-analysis.json), [secondary summary](arc-summary.json), [same-input witness](same-input-witness.json).
- [Frozen primary inputs](frozen_inputs.json), [frozen ARC inputs](arc-frozen.json), [calibration and selection](calibration.json), [model/runtime metadata](metadata.json).
- Per-passage primary results are in each `*-quality.json`; secondary per-question scores are in `arc-*.json`. Mutation files record exact parameter hashes and the row-isolation checks.
- The stage was invoked after controlled activation capture, not through a full stock prompt-probe/generation run. Only one model, one neutral direction set and one pinned affected layer were tested. Native default selection avoided the affected layer. No model export, publication, harmful prompts or refusal-performance evaluation was performed.
- No protocol change depended on observed ARC scores. The ARC extension was requested while the primary run was in progress; it is explicitly secondary. No primary score was used to change the intervention.
