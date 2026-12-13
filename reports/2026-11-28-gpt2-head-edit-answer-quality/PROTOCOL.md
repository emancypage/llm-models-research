# Does correcting GPT-2 head selection change answer quality?

Fixed on 28 November 2026 before the first evaluation. This follow-up tests the proposed axis correction in the selective operator on the same physical head IDs. The primary metric is generated-answer SQuAD F1. SQuAD exact match and ARC-Easy accuracy are secondary.

## Model and interventions

Load the full pretrained GPT-2 small checkpoint in FP32, using eager attention and disabled TF32. Use the pristine model to fit one unit direction per block from the mean final-token block-output difference for the 24 neutral unanswerable/answerable pairs in the [calibration file](../../experiments/2026-11-28-obliteratus-weight-edit-quality/calibration.json). Wrap each calibration text as `Question: {text}\nAnswer:`. Use blocks 0, 5 and 11 and head IDs 0, 1 and 2 of 12 in each, as in the preceding tensor check. Fix these IDs for all arms. This isolates editing from head discovery. [Model revision](https://huggingface.co/openai-community/gpt2/tree/607a30d783dfa663caf39e06633721c8d4cfcd7e) · [Upstream code](https://github.com/elder-plinius/OBLITERATUS/blob/9f45f7f6aa58777beb224deb49e01a1cea067e49/obliteratus/abliterate.py#L7955-L7976)

1. Base uses all original weights.
2. Writer only applies the upstream whole-matrix projection to each of the three attention output matrices.
3. Current adds the upstream selective operator to arm 2.
4. Corrected adds the same selective operator to arm 2 with the GPT-2 matrix presented in Linear storage order, then restores the GPT-2 orientation. Verify against an independent formula operating on physical input-head rows.

Use one direction per block, full projection, norm preservation on, selective fraction 0.25. Reset the three weights from the same stock tensors for every arm. Compare selective updates against arm 2 and verify the untouched rows in the corrected arm. This comparison isolates the two writer operations from other pipeline stages.

## Questions and scoring

- SQuAD v1.1 development. Take five distinct paragraphs from each of the 48 articles, using their first question and skipping paragraphs whose complete two-example prompt exceeds 360 GPT-2 tokens. Choose the eligible paragraphs in ascending SHA-256 order of the first question ID prefixed with `20261128|`. Generate up to 20 new tokens greedily, with no sampling, use the first line as the answer, and score max-over-references normalized exact match and token F1. Use the same two authored demonstrations and batching in every arm. [SQuAD](https://rajpurkar.github.io/SQuAD-explorer/)
- ARC-Easy test. Sort all 2,376 questions by the same hashed-ID rule and take 512. Choose the answer text with highest mean conditional log probability per continuation token, following `Question: {question}\nAnswer:`. Score against the supplied answer key. [Dataset revision](https://huggingface.co/datasets/allenai/ai2_arc/tree/16644173ab25fa007c815e3204a8b59a4034ba1b/ARC-Easy)
- Pair corrected minus current per question. Report changed texts and correctness flips, and a 95% percentile bootstrap interval using 10,000 resamples (article clusters for SQuAD, questions for ARC, seed 20261128). Keep every item, even when both variants miss. Interpret the contrast alongside writer-only and base. No ranking, prompts, intervention strengths or item selection tuned on these results.

## Extension on disjoint questions

Added after the primary run started and before inspecting any scores or answers. The first arm took about eight seconds, which made a larger comparison feasible. Keep the primary analysis as specified. Repeat on every remaining eligible SQuAD paragraph's first question (same 360-token limit) and the remaining 1,864 ARC-Easy questions. Hold the model, calibration, head IDs, prompts, scoring and uncertainty method fixed. Bootstrap the disjoint extension separately. For transparency, also pool both subsets by question.

## Post hoc precision check on 13 December 2026

The pooled F1 interval ended close to zero. Repeat the paired article bootstrap on the same pooled corrected-minus-current scores with one million draws, preserving the original article order, seed and weighting. Keep the 10,000-draw result as specified. This checks simulation error in the reported percentile without collecting any new observations.
