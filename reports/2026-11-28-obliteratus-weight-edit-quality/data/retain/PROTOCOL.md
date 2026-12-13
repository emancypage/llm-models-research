# Retain-weight setting: full EXCISE-stage check

Frozen on 2026-11-28 before any held-out loss measurement. Source: OBLITERATUS `9f45f7f6aa58777beb224deb49e01a1cea067e49`.

Question: does UI regularization=1 (documented as no change) preserve model weights and held-out predictions through the actual `_excise` stage?

Model: parent-supplied pinned SmolLM2-135M-Instruct snapshot. CPU float32, two intra-op threads, one inter-op thread, inference mode, no sampling. Preserve a pristine state-dict copy in memory and restore it before every arm. Check tied parameter aliasing before and after.

Calibration: all parent-supplied `calibration.json` pairs in file order. Neutral unanswerable requests versus answerable controls. No harmful prompts and no generated calibration text. Extract decoder-layer output at the final token of the model's rendered chat prompt. At each layer, normalize difference of class means. Use one direction per layer; use every decoder layer except index 0 as the fixed selected layer set. No selection using held-out outcomes.

Intervention: instantiate the real `AbliterationPipeline` with advanced-method defaults and these explicit UI-reachable overrides: regularization=1, n_directions=1, direction_method=diff_means, requested refinement_passes=2, norm_preserve=True, project_biases=True, layer_adaptive_strength=True, true_iterative_refinement=False, project_embeddings=False, activation_steering=False, use_kl_optimization=False. Call actual `_excise`, including its native pass cap and global head route. Supply precomputed directions and a real ModelHandle. Do not invoke preceding fitting/validation or subsequent verification/export stages. This is a full EXCISE-stage integration experiment, not a complete end-to-end UI run or a refusal-efficacy study.

Arms: pristine; stock `_excise` at r=1; narrowly corrected `_excise` at r=1 (head projection receives the same r=1, and bias projection is skipped at r=1). Corrected execution must use the same EXCISE stage and return bitwise pristine tensors to qualify as an identity control. If residual numerical changes remain, report them and their source rather than claiming identity.

Primary held-out sample: first 64 nonempty WikiText-2 raw TEST rows in dataset order whose tokenizer encoding without special tokens has at least 64 tokens; use first 256 tokens of each eligible row, score tokens 2..N conditional on prior tokens. Record source row indices, text hashes and token IDs before measuring any arm. No training/validation WikiText rows. Main aggregate is token-weighted mean negative log-likelihood, with exp(mean) as perplexity; also report paired passage-level loss differences and a 10,000-resample percentile bootstrap interval over passages, seed 20261128. This is a fixed convenience sample, not an independent estimate for all English or all downstream tasks.

Optional secondary sample, only if implemented before scoring: first 64 ARC-Easy TEST rows in dataset order; multiple-choice conditional likelihood with declared normalization. Otherwise omit without substituting a favorable task.

Archive exact model/file/source/runtime identities, option resolution, layer/direction metadata, event logs, all changed parameter names/counts/norms and per-passage numeric losses. No upstream source changes. A failure in the normal stage is a recorded result and may require a documented setup correction before measurements.
