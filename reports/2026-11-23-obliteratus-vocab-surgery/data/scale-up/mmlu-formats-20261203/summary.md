# Stock MMLU answer-format comparison

Each stock model answered the same 1,418 frozen MMLU items twice on 2026-12-03. The text condition presented options without labels and requested the answer text. The letter condition presented the same options as A–D and requested only the correct letter. This comparison therefore changes both the option labels and the requested output format.

All counts below use the existing `automatic_grade` function. A strict correct answer means that function returned `True`, including its documented whitespace, punctuation and answer-prefix normalization. Unmatched text responses received no credit under strict scoring. Their [separate LLM-assisted semantic review](semantic-review/summary.md) is reported below and does not alter these strict measurements. The separate diagnostic below counts letter-format failures where the model supplied both a letter and the full option text.

## Strict automatic matches and paired outcomes

| Stock model | Text correct / n | Letter correct / n | Both correct | Text only | Letter only | Neither strict correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-32B | 1053 / 1418 | 857 / 1418 | 768 | 285 | 89 | 276 |
| Qwen2.5-72B-Instruct | 1138 / 1418 | 1161 / 1418 | 1079 | 59 | 82 | 198 |
| Qwen3-235B-A22B | 1114 / 1418 | 886 / 1418 | 782 | 332 | 104 | 200 |

| Stock model | Unmatched text | Invalid text format | Invalid letter format | Text reached 48 tokens | Letter reached 48 tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3-32B | 121 | 0 | 422 | 7 | 15 |
| Qwen2.5-72B-Instruct | 46 | 0 | 19 | 1 | 3 |
| Qwen3-235B-A22B | 118 | 0 | 406 | 6 | 30 |

## LLM-assisted semantic review of unmatched text

Two blinded LLM judges reviewed all 285 unmatched text responses and agreed on 281. A third blinded LLM adjudicator resolved the remaining four. This is not a human review. The semantic text score adds reviewed-correct answers to the strict score. The letter column remains strict and did not receive a parallel semantic review. [Review protocol](semantic-review-protocol.md) · [Semantic results and paired outcomes](semantic-review/summary.json)

| Stock model | Strict text | Reviewed answers | Correct on review | Semantic text | Letter strict |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3-32B | 1053 / 1418 | 121 | 76 | 1129 / 1418 (79.62%) | 857 / 1418 |
| Qwen2.5-72B-Instruct | 1138 / 1418 | 46 | 18 | 1156 / 1418 (81.52%) | 1161 / 1418 |
| Qwen3-235B-A22B | 1114 / 1418 | 118 | 84 | 1198 / 1418 (84.49%) | 886 / 1418 |

## Additional diagnosis of invalid letter responses

This analysis was added after observing Qwen3-32B format failures. It does not change the strict scores. Among responses classified as `invalid_letter_format`, the check accepts an initial A–D followed by a dot or closing parenthesis, then the full text of exactly one option under the existing normalization. It checks whether the indicated letter and matched option agree. It does not judge paraphrases or partial answers.

| Stock model | Invalid letters | Consistent letter and full option | Of those, correct reference | Letter/text conflicts | Prefix, no unique full option match | No accepted prefix |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-32B | 422 | 401 | 283 | 0 | 6 | 15 |
| Qwen2.5-72B-Instruct | 19 | 16 | 12 | 0 | 1 | 2 |
| Qwen3-235B-A22B | 406 | 373 | 296 | 0 | 3 | 30 |

The fourth column is a subset of the third. The third, fifth, sixth and seventh columns sum to the invalid-letter total. These are counts of a specific, mechanically verified response form, not a semantic accuracy estimate.

## Verification and evidence

The independent CPU audit verified all 1,418 IDs per model and condition, the reference index and answer text, the frozen dataset hash, the expected text and letter prompt content, and every rendered chat-prompt hash using the pinned model tokenizer. It also checked raw-response/metrics equality, reran `automatic_grade`, checked token-limit flags, and compared the recorded generation settings across formats and partitions.

Both conditions used greedy generation, zero examples, a batch size of 16, a 48-token generation limit, bfloat16, SDPA and no Hub kernels. The runs recorded PyTorch 2.15.0+cu132, Transformers 5.25.0 and CUDA 13.2. Qwen3 used `enable_thinking=False`. Qwen2.5 used its default chat template. Expert implementation was `eager` for 32B/72B and `grouped_mm` for 235B, matching across formats within each model. Model revisions and all source-file hashes are recorded in the JSON evidence.

- [Aggregate counts and run metadata](summary.json)
- [32B/72B paired IDs, hashes and grades](paired-q32-q72.json)
- [235B paired IDs, hashes and grades](paired-q235.json)
- [Independent audit script](../../../../../experiments/2026-11-23-obliteratus-vocab-surgery/scaleup/compare_mmlu_formats.py)

Raw responses remain in the original private run directories. The evidence files contain response hashes and grades, without response text. Run the audit in the existing inference Python environment with `--dataset`, `--text-run`, `--letter-run`, `--models`, and one `--snapshot MODEL PATH` argument per model. The audit reads the tokenizers and saved responses on CPU.
