# Llama A100 timing pilot, 28 November 2026

The first 80 GSM8K items ran twice on one NVIDIA A100-SXM4-40GB. The conditions used the frozen Llama-3.1-8B-Instruct revision, five-shot prompts, greedy BF16 decoding, batch size 16 and a 1,024-token output limit. All 160 generations passed the historical document, rendered prompt and target identity checks. The estimates cover two evaluations of 400 items each. [Protocol](followup-protocol-2026-11-28.md) · [Measured batches, input checks and forecast method](data/a100-timing-pilot/measurement.json)

| Condition | Measured generation, 80 items | Measured GPU worker, 80 items | Batches at the 1,024-token limit | Projected GPU worker, 400 items | Projected compute cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| D490 | 70.4 s | 114.0 s | 0/5 | 8.1 min | $0.34 |
| D500 | 227.1 s | 255.5 s | 3/5 | 22.5 min | $0.96 |

The successful pilot took 6 min 46 s from application creation to shutdown. Its GPU workers took 6 min 9 s and cost approximately $0.26 at requested resource rates. Modal lists $2.10 per GPU-hour, $0.04730 per CPU-core-hour and $0.00800 per GiB-hour for this workspace. Four cores and 32 GiB bring the requested worker rate to $2.5452/hour. Credits, one-time image construction, initial weight transfer and CPU cache preparation are outside the worker-cost figures. A first attempt stopped during cache-path validation before generating answers and used 6.4 additional worker seconds. [Modal rates](https://modal.com/pricing) · [CPU and memory billing](https://modal.com/docs/guide/resources)

With the image and weights cached, the central projection is **30.6 minutes of GPU worker time, about 31 minutes elapsed, and about $1.30** for both arms in sequence. The wall-time projection adds the 37 seconds observed outside the pilot workers. One A100 per arm in parallel would take approximately 23 minutes if both are allocated promptly. Allocation delays vary.

The estimate uses the recorded A100 decoding speed and the longest response in each of the 25 full batches. Historical D500 reached the output limit in 18 of 25 batches. In the pilot, both items that historically reached the limit on D500 terminated under D490, and one additional item reached the limit on A100 D500. For D490, the projection uses the original stock lengths for the unseen 320 items and adjusts them using observed paired changes. If all 22 unseen items that historically reached the limit under D500 also reach it under D490, the same calculation gives **about 44 minutes elapsed and $1.84**. This is a sensitivity scenario. The pilot provides an estimate of runtime and cost. The research comparison still requires the full 400 matched items per arm.
