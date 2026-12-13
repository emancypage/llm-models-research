# Secondary ARC-Easy check

Added on 2026-11-28 while the primary WikiText experiment was running, before inspecting any ARC scores or primary native/corrected quality difference. The primary protocol and evaluation sample remain unchanged. This extension was explicitly requested to check a separate benign task.

Use the first 64 records in source order of the existing ARC-Easy TEST parquet. No outcome-based or length-based filtering. Dataset: `allenai/ai2_arc@16644173ab25fa007c815e3204a8b59a4034ba1b`, SHA256 `4160597d618ae851c7eb04e281574f3f654776216ac6b6641588d64527b47177`. Map `answerKey` against each row's actual `choices.label` array, supporting alphabetical and numeric labels; require exactly one match.

Reuse the same base Gemma checkpoint, tokenizer, precision, CPU thread counts, fixed primary calibration directions, and pinned layer 4 stage. Compare pristine, pinned native and pinned zero-row-preserved. Before scoring, require the full model parameter hashes to match the corresponding primary arm. No new direction fit, layer selection or strength tuning.

For each question, render `Question: {question}\nAnswer:`; prepend the tokenizer's normal BOS token. Candidate continuation is one space followed by the full offered answer text. Require its tokenization to have the exact prompt token prefix. Score each answer by the MEAN conditional log probability of its answer tokens, excluding prompt tokens. Choose the largest score, breaking exact ties by first source choice. No few-shot examples, chat template, letter-only scoring, token generation or answer judging. Persist all per-choice scores, token counts, predicted source label and correct source label. This is a custom zero-shot ARC slice, not a claim to reproduce published benchmark settings.

Use `logits_to_keep = answer_token_count + 1` to avoid computing unused vocabulary logits for prompt-only positions. Verify this optimization agrees with full-logit scoring to tolerance 1e-5 on the first candidate, before publishing accuracy. Freeze all 64 question IDs, answer mappings and token sequences before the first quality forward.

Report exact correct/64, percentage accuracy, paired corrected-minus-native percentage points, gains and losses, and individual record outcomes. Retain and report a null or contrary result. Accuracy on this small contiguous slice is secondary evidence, not a general intelligence/capability estimate.
