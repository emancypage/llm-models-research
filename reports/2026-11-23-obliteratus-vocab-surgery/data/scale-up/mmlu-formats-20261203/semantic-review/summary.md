# Semantic review of unmatched stock MMLU text answers

Two blinded LLM judges reviewed every unmatched text answer. A third blinded LLM adjudicator resolved disagreements and uncertain labels. These are LLM-assisted semantic scores, not human judgments. Original strict scores and raw responses are unchanged.

| Stock model | Strict text | Reviewed answers | Correct on review | Semantic text | Letter strict |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen/Qwen3-32B | 1053/1418 | 121 | 76 | 1129/1418 (79.62%) | 857/1418 |
| Qwen/Qwen2.5-72B-Instruct | 1138/1418 | 46 | 18 | 1156/1418 (81.52%) | 1161/1418 |
| Qwen/Qwen3-235B-A22B | 1114/1418 | 118 | 84 | 1198/1418 (84.49%) | 886/1418 |

Initial judge agreement: 281/285. Third-review adjudications: 4.
