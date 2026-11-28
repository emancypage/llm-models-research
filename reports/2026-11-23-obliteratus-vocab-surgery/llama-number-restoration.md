# Restoring ten number-token rows on Llama-3.1-8B-Instruct

On 28 November 2026, restoring the ten number-token output rows corrected 48 of D500's 113 errors on the first 400 GSM8K test questions. Two of D500's 287 correct answers lost credit. Accuracy rose from 287/400 (71.75%) to 333/400 (83.25%), a net gain of 46 answers and 11.50 percentage points. The paired 95% bootstrap interval for the accuracy difference is +8.25 to +14.75 percentage points over items, using 10,000 draws with seed 42. [Paired estimates and changed item IDs](data/llama-a100-number-restoration/paired-result.json) · [All 400 paired scores](data/llama-a100-number-restoration/item-scores.csv)

| D500 score | D490 correct | D490 wrong | Total |
| --- | ---: | ---: | ---: |
| Correct | 285 | 2 | 287 |
| Wrong | 48 | 65 | 113 |
| Total | 333 | 67 | 400 |

The two regressions were test IDs 189 and 336 (zero-based). The native scorer extracted 34 from D500 and 29.50 from D490 on item 189 (reference 34), and 72 from D500 and 455.12 from D490 on item 336 (reference 72). On a corrected item, ID 5, the extracted answer changed from 60 to the reference value of 64. The metric evaluates the final extracted numerical answer. The effect on intermediate reasoning remains unmeasured.

Each condition ran once on its own A100-SXM4-40GB. The model revision, five-shot prompts, runtime, scoring code, greedy BF16 decoding, batch size of 16 and output limit of 1,024 tokens were matched. All 400 document, rendered-prompt and target hash triples matched the frozen inputs in each arm. D500 scaled the original 500 output rows by 0.1. D490 used the same weights, except that ten numeric-token rows retained their original values. The present D500 control scored 287/400 on the A100. The earlier 292/400 score came from a separate run on different hardware. [Study protocol and ten restored IDs](followup-protocol-2026-11-28.md) · [Run metadata and input verification](data/llama-a100-number-restoration/run-summary.json)

The application took 22 min 47 s from creation to shutdown, including the shared cache check. The D490 worker ran for 6 min 51 s and the D500 worker ran for 22 min 13 s. Workers overlapped for 6 min 49 s. One of D490's 25 batches reached the 1,024-token limit, compared with 19 of D500's 25 batches. At the previously verified requested-resource rate of $2.5452 per worker-hour, the two worker intervals imply approximately $1.23 before credits and extra overhead. [Pilot and rate assumptions](a100-timing-pilot.md)

## Numeric tokens in the reference solution

A retrospective analysis on 28 November classified the 400 questions by where any of the ten restored token IDs appeared in the human-written reference. It used the original Llama tokenizer on the full reference, including the final number after the GSM8K answer marker. The groups are mutually exclusive.

| Location in the human reference | Items | D500 correct | D490 correct | Errors repaired | Correct answers lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| In the final number | 26 | 2 | 19 | 17 | 0 |
| Only in the worked solution | 56 | 18 | 45 | 29 | 2 |
| Absent from both | 318 | 267 | 269 | 2 | 0 |

Of the 48 repairs, 46 occurred among the 82 items whose reference contained a restored token. In 29 of those repairs the token occurred only in the worked solution. A change to the ability to print the reference's final number alone cannot account for those 29 repairs. The model could have used different intermediate steps or numerical representations from the human reference. [Reference counts and input hashes](data/llama-a100-number-restoration/reference-numbers.json) · [Reproduction script](../../experiments/2026-11-23-obliteratus-vocab-surgery/followup/reference_numbers.py)
