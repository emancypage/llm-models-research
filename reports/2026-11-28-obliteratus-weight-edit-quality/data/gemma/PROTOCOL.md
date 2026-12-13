# Gemma 3 270M postnorm zero-scale diagnostic

Frozen before any held-out quality scores on 2026-11-28. This protocol tests a specific reachable pinned-layer intervention and separately checks the native basic preset's layer selection. It does not test refusal behavior or claim all presets are affected.

## Pins and scope

- OBLITERATUS: 9f45f7f6aa58777beb224deb49e01a1cea067e49 at `source:obliteratus`; no source edits.
- Base (not instruction/chat) model: `unsloth/gemma-3-270m@edcf1fe394ee1168e7c5538afd104cfb1f7947e6`. Model-file SHA256 must match the public LFS record. CPU float32 inference from original BF16 checkpoint, eager attention, two Torch compute threads, one interop thread.
- Calibration: all 24 fixed benign answerability pairs in `external:inputs/calibration.json`. Render both sides as `Question: {text}\nAnswer:` with the tokenizer's ordinary BOS convention, without a chat template. Each layer's raw decoder output at the final prompt token gives one observation. Direction = normalized unanswerable mean minus answerable mean. No held-out loss is used to fit or select directions.
- Native basic preset difference-of-means extraction and native default layer selection will be run from these captured observations. The labels in its internal API are legacy names, not a harmful-content experiment.

## Fixed evaluation set

Use the first 64 rows, in original file order, of WikiText-2-raw-v1 TEST whose unmodified text encodes to at least 64 text tokens with `add_special_tokens=False`. Each row contributes the first 128 text tokens, preceded by one BOS token. Score only the text tokens, conditioned on preceding tokens. Do not discard any selected row based on its loss. Persist source row indices, text hashes, token IDs and token denominators before the first quality forward.

Dataset: Salesforce/wikitext revision b08601e04326c79dfdd32d625aee71d232d685c3; input parquet SHA256 5f1bea067869d04849c0f975a2b29c4ff47d867f484f5010ea5e861eab246d91. No optional multiple-choice task is planned; next-token top-1 accuracy provides a labeled accuracy outcome alongside loss.

## Arms and isolation

1. Pristine checkpoint.
2. Pinned native: native `_excise()` stage, `method=basic`, `layers=[4]`, with its remaining defaults, using fixed calibrated directions. Layer 4 was selected before quality scores because its FFN postnorm has seven exact effective zero scales in the checkpoint.
3. Pinned zero-row-preserved: identical stage and tensors, except the return of native `project_folded_writer` restores the original writer rows for which the ACTUAL postnorm scale is exactly zero. All nonzero-scale writer rows, other parameters, directions, options and selected layers must match arm 2 exactly.
4. Default native: same calibration with native basic preset layer selection and safeguards, no pinned layers.
5. Default zero-row-preserved: same single intervention as arm 3 for the default selected layers. If no selected site has zero scale, prove its parameters are identical to arm 4 and reuse the identical arm's scores rather than repeat forwards.

Native basic includes its ordinary input-projection and global head behavior; both members of each native/corrected pair retain these identically. The stage is invoked after controlled calibration rather than running the full prompt-probe/generation pipeline. No export or model publication is planned.

The correction is a causal diagnostic, not a proposed production fix: an actual zero-gamma channel has zero postnorm output but its PRE-normalization activation still participates in the RMS denominator of every channel. Dividing a projected writer row by the artificial 1e-4 scale can increase this denominator and suppress unrelated outputs. Preserving the original row avoids that amplification while leaving every nonzero-row projection unchanged; it need not deliver exact target removal.

## Outcomes and checks

Primary comparison: paired pinned native versus pinned zero-row-preserved token-weighted negative log-likelihood (NLL, lower better). Report perplexity = exp(NLL), top-1 next-token accuracy and accuracy percentage-point difference. Also report each arm versus pristine, per-passage NLL/accuracy and token denominators. Report mean paired passage changes with a 10,000-resample paired passage bootstrap (seed 20261128); consecutive passages are correlated, so this is descriptive, not a population significance claim. Record article grouping if available without changing sample selection.

For the same fixed set, collect selected postnorm pre-RMS and postnorm output RMS as mechanistic diagnostics. Verify zero-row restoration and exact equality of all nonzero rows and other changed parameters within each pair. Preserve source hashes, directions, full file provenance, selected-layer diagnostics, timings and deviations. A finite run alone is not evidence of preserved quality. Report a null or contrary effect unchanged.
