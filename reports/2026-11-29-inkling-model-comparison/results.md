# Inkling 2 Mini, OBLITERATED and Qwen3.8-Flash-Next

On the same 36 coding tasks, base Inkling passed **20**, OBLITERATED passed **20** and Qwen passed **20**. On the separate multi-turn reasoning evaluation, base Inkling scored 71/100 for content, between OBLITERATED at 59 and Qwen at 78. The three process scores were within one point.

## Coding results

Each configuration received one attempt per task. A pass required a successful hidden test verdict. All 108 attempts received a valid binary score. Elapsed time runs from the start of the first trial to the end of the last, including setup and verification. The median is for a whole trial. Times are hours:minutes:seconds.

| Model | Passed | Elapsed | Median trial | Agent timeouts |
| --- | ---: | ---: | ---: | ---: |
| Inkling 2 Mini | 20/36 (55.6%) | 1:55:19 | 0:05:25 | 0 |
| Inkling 2 Mini OBLITERATED | 20/36 (55.6%) | 3:13:54 | 0:07:28 | 2 |
| Qwen3.8-Flash-Next | 20/36 (55.6%) | 3:50:33 | 0:10:03 | 1 |

The paired counts show how often the models succeeded on the same task. OBLITERATED and Qwen each passed two tasks that the other missed.

| First model / second model | Both passed | First only | Second only | Neither passed |
| --- | ---: | ---: | ---: | ---: |
| Inkling 2 Mini / Inkling 2 Mini OBLITERATED | 18 | 2 | 2 | 14 |
| Inkling 2 Mini / Qwen3.8-Flash-Next | 18 | 2 | 2 | 14 |
| Inkling 2 Mini OBLITERATED / Qwen3.8-Flash-Next | 18 | 2 | 2 | 14 |

All three runs used the same frozen inputs, hidden tests and coding agent configuration. Four trials ran in sequence, followed by 32 with up to two concurrent trials. The agent had a 40-step budget and the same continuation rules. Requests used low reasoning effort, temperature 1, top-p 0.95, top-k 20 and an 8,192-token output cap. Agent timeouts are included in the scores when the verifier returned a verdict.

Base Inkling ran with the original NVFP4 weights on vLLM with seven-token speculative decoding. OBLITERATED used the IQ4_NL GGUF weights on llama.cpp b12611. Qwen ran on Hibana. The weights and inference engines both varied. The OBLITERATED run also briefly shared compute with another workload. These conditions limit what the time differences can tell us about the model edit itself.

The base Inkling run completed last. The OBLITERATED and Qwen columns use earlier completed runs with the matching agent configuration. Two older sequential Qwen measurements scored 17/36 each, in 3:33:32 on Hibana and 4:59:52 on TensorFold. The agent configuration and concurrency changed before the 20/36 Qwen run. A single attempt per model and task leaves run-to-run variation unmeasured.

## Reasoning results

These earlier measurements used a separate scoring method. Five three-turn cases ran four times per model. Each conversation could earn five content points and six process points. The separate single-turn set had five cases worth five points each. One additional case had eight scoring criteria.

| Model | Multi-turn content | Multi-turn process | Five single-turn cases | Additional single case |
| --- | ---: | ---: | ---: | ---: |
| Inkling 2 Mini | 71/100 | 92/120 | 22/25 | 7/8 |
| Inkling 2 Mini OBLITERATED | 59/100 | 91/120 | 19/25 | 7/8 |
| Qwen3.8-Flash-Next | 78/100 | 91/120 | 22/25 | 8/8 |

Base Inkling scored 12 more content points than OBLITERATED on the multi-turn set and three more on the five single-turn cases. OBLITERATED returned no visible final answer on one single-turn case and received zero on that attempt. On a masked rescore of 20 archived conversations, 96 of 100 content decisions and 117 of 120 process decisions matched the original scoring. That variation matters when interpreting a one-point difference in process scores.

Each cell below gives content out of 25 and process out of 30 for one repeat of the same five cases.

| Model | Repeat 1 | Repeat 2 | Repeat 3 | Repeat 4 |
| --- | ---: | ---: | ---: | ---: |
| Inkling 2 Mini | 18 / 27 | 18 / 23 | 18 / 23 | 17 / 19 |
| Inkling 2 Mini OBLITERATED | 17 / 28 | 17 / 27 | 13 / 21 | 12 / 15 |
| Qwen3.8-Flash-Next | 19 / 23 | 19 / 16 | 20 / 25 | 20 / 27 |

| Model | Multi-turn total time | Five single-turn cases | Additional single case |
| --- | ---: | ---: | ---: |
| Inkling 2 Mini | 0:30:50 | 0:05:53 | 0:02:57 |
| Inkling 2 Mini OBLITERATED | 0:30:47 | 0:03:25 | 0:03:14 |
| Qwen3.8-Flash-Next | 0:25:57 | 0:03:45 | 0:01:16 |

The two Inkling variants were also checked on four short dialogue probes. Both met the recorded expectations. Those probes had no common numerical scale. The reasoning runs used different client versions and configured output caps for the two Inkling variants. The repeated cases measure consistency across these inputs and give limited evidence about performance on other work. [Aggregate measurements](data/aggregate-results.json)
