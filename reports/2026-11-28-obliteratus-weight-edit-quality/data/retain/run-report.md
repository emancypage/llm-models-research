# The no-change setting changed a real tied model

The native OBLITERATUS EXCISE stage changed SmolLM2-135M-Instruct at `regularization=1`, although the advanced UI describes that endpoint as no change. The only changed tensor was the shared input-embedding/output-head weight. A narrow correction to the head's regularization restored exact tensor and evaluation identity.

| Measurement | Pristine | Stock r=1 | Corrected r=1 |
| --- | ---: | ---: | ---: |
| WikiText TEST mean token NLL | 3.490750009 | 3.507150807 | 3.490750009 |
| WikiText TEST perplexity | 32.81054668 | 33.35310286 | 32.81054668 |
| ARC-Easy TEST, token-normalized likelihood | 37/64 | 34/64 | 37/64 |
| ARC-Easy TEST, raw likelihood | 33/64 | 30/64 | 33/64 |
| Unique changed weight tensors | 0 | 1 | 0 |

The primary WikiText comparison used 64 fixed passages and 10,546 target tokens. Stock perplexity rose 1.6536%, with token NLL increasing 0.016400799 nats. Passage-mean loss increased in 52 cases and decreased in 12. The mean passage change was 0.016983066; the declared exploratory passage bootstrap gave a 95% interval of [0.012781143, 0.021331663]. These are fixed convenience-sample results; passages can share an article, so that interval should not be treated as an article-cluster-adjusted population claim. [Primary numeric results](summary.json) · [Item losses](stock-losses.json) · [Independent recount](independent-verification.json)

ARC-Easy was a separately declared secondary test using the first 64 TEST rows. Token-normalized choices lost four correct answers and gained one; raw-likelihood choices lost three and gained none. Both score changes are −4.6875 percentage points. Two-sided exact paired p-values are 0.375 and 0.25 respectively, so the small ARC sample does not establish a general accuracy decrease. Corrected and pristine per-choice scores and predictions were identical. This custom zero-shot continuation scoring is not claimed to equal an official harness score. [Secondary protocol](ARC-PROTOCOL.md) · [Secondary results](arc-summary.json)

## What was executed

Source revision: `9f45f7f6aa58777beb224deb49e01a1cea067e49`. Runtime: PyTorch `2.12.1+cpu`, Transformers `5.17.0`, CPU float32 with eager attention, two intra-op threads and one inter-op thread. The original supplied checkpoint files remained untouched; every model/tokenizer file was hashed. Model parameter count was 134,515,008. [Metadata](metadata.json)

All 24 predeclared neutral unanswerable/answerable calibration pairs supplied a final-chat-token difference-of-means direction at each decoder output. Every decoder layer except index 0 was selected before evaluation. The real `AbliterationPipeline` was instantiated with advanced-method settings and explicit UI-reachable overrides for one direction, difference of means and r=1. Its actual `_excise` method ran, including all selected layer calls and the global head route. Two requested refinement passes were natively capped to one because norm preservation was enabled without re-probing. The log's operation count was 204 projections; direct state-dict comparison, rather than that counter, established the number of changed tensors. [Frozen primary protocol](PROTOCOL.md) · [Runner](../../../../experiments/2026-11-28-obliteratus-weight-edit-quality/retain.py) · [Calibration metadata](calibration_metadata.json)

The stock head call used regularization 0 despite the pipeline's r=1. It altered 28,311,461 of 28,311,552 entries in the shared tensor, max absolute change 0.086596057 and relative L2 change 0.029476712. Both state-dict names, `model.embed_tokens.weight` and `lm_head.weight`, refer to this same tensor. Every decoder parameter stayed numerically equal under `torch.equal`. That comparison treats positive and negative zero as equal, so it cannot establish the bitwise identity specified by the protocol. `project_embeddings=False` therefore did not protect the tied input embedding from the head write. [Mutation record](stock-mutation.json)

The correction was confined to a runtime wrapper on the normal mutation call: supply pipeline r=1 to the head projection instead of its hardcoded zero, and skip bias projection at r=1. SmolLM2 has no bias parameters, so the latter guard is inactive in this experiment; the measured correction isolates the head branch. The corrected arm ran the same EXCISE stage and returned all tensors exactly to pristine values. No upstream source files were edited. [Corrected mutation](corrected-mutation.json)

This is a complete EXCISE-stage integration experiment with a real pretrained model and precomputed neutral directions. It does not execute the earlier native extraction/validation stages, the entire UI workflow or a safety-efficacy test. No harmful prompts or harmful generations were used. The initial system Python had an incompatible Transformers/Hub combination; all measurements used the separately recorded working environment, with no mixed-runtime scores.

## Serialization and verification

After the corrected secondary arm, its float32 model and tokenizer were saved and loaded again. All reloaded parameter hashes matched the corrected state, the head/embedding alias remained tied, and the maximum absolute logit difference on a 64-token neutral input was zero. The original runner obtained both reference logits and reference hashes from the corrected model in memory. It did not measure the pristine model's logits on this probe. [Reload verification](corrected-reload-verification.json)

Independent checks recomputed all primary counts/aggregates and secondary answer choices, matched the 64 ARC IDs and keys against the pinned source, checked script/protocol hashes, and confirmed the upstream worktree remained clean. [Final verification](final-verification.json)

The temporary directory retains the original token arrays, calibration tensors and corrected checkpoint privately. For research archival without copying dataset text, use [WikiText sample identities](sample-identities.json), [ARC sample identities](arc-sample-identities.json), numeric outcomes, protocols and runner code. Input datasets were the pinned TEST parquet files identified in the shared input manifest; no training or validation split was evaluated.
