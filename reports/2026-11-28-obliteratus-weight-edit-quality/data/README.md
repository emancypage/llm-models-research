# Numeric evidence

[inputs.json](inputs.json) identifies the immutable external datasets, model files, source revision, and shared calibration. [archive-manifest.json](archive-manifest.json) maps retained files to their original hashes, records transformations, and identifies the portable replay drivers. [interval-provenance.json](interval-provenance.json) records resampling units, estimands, seeds and timing. All four primary arms and their completed supplements are archived. The [peer-review ledger](peer-review.md) records challenges and limits; the [statistical review](statistical-review/review.md) retains an independent recalculation of these same observations.

The arm directories use these conventions:

| Directory | Record conventions |
| --- | --- |
| `retain/` | `*-losses.json` stores each passage's source index, text hash, target count, summed NLL and mean NLL. `summary.json` contains token-weighted aggregates and paired passage analyses. `arc-*.json` stores choice log likelihoods and correctness. The corrected reload record contains hashes and logit-comparison diagnostics, not logits or model weights. |
| `axis/` | `*-items.json` contains WikiText rows with summed NLL and 95 next-token targets, plus ARC choice scores. `*-weights.json` records parameter hashes and projection diagnostics. `summary.json` aggregates matched arms; article sensitivity is a separate analysis. |
| `gemma/` | `*-quality.json` stores passage-level losses, next-token top-1 hits, target counts and norm diagnostics. `*-mutation.json` records changed parameters. Calibration, default layer selection, zero-scale sites and isolation checks are retained separately. |
| `moe/isolation/` | In `per-document.json`, each row is `[target_count, summed_nll, top1_hits]`, in the unchanged order for that dataset and arm. `results.json` contains aggregates, component controls and paired document-bootstrap intervals. Ranks 1 and 4 remain separate. |
| `moe/natural/` | Separately documented public-pipeline follow-up. `results.json` and `per-document.json` retain all three dataset slices, including reversed effects. Two pipeline metadata files retain the native diagnostics and export provenance. `readout.json` is explicitly post-outcome. |
| `statistical-review/` | `recalculation.txt` preserves the reviewer's original numerical output. `cluster-results.json` retains full-precision grouped sums, group membership and intervals reconstructed by the portable review script, whose text output matched the original byte for byte. These are supplementary statistics on the original observations. |

NLL uses natural logarithms. Lower NLL or perplexity is better. Top-1 values and accuracy fields may be proportions; a percentage-point difference is a different unit. Signs in each named comparison follow that record's `from`/`to` fields or explicit `A_minus_B` name. Original keys such as `stock`, `native`, `buggy`, and `corrected` are retained; their meaning is defined by each arm's protocol.

Frozen-input manifests retain row identity, content hashes and counts. Redundant token arrays are omitted, with their compact-JSON SHA-256 and element count stored under `omitted_<field>_sha256` and `omitted_<field>_count`. The source record SHA-256 is retained separately. Numeric outcome values are not altered by this transformation.

## Interpreting the original checks

On 13 December 2026 we audited the original comparisons and [updated the replay checks](../../../experiments/2026-11-28-obliteratus-weight-edit-quality/README.md#checks-added-on-13-december-2026). The November measurements remain unchanged. TinyMoE scores used the in-memory post-EXCISE states. The retention reload test used the corrected model as its reference. In the TinyMoE equality flags, retention checks and Gemma witness, the original `torch.equal` calls compared values and could miss differences in the sign of zero. Only hashes computed over tensor bytes establish byte-level agreement here.

The original runtime files remain local. Large tensors, checkpoints, source passage text and console logs are not copied here. Paths in metadata and protocols are replaced with role-based references where necessary. Historical hashes still refer to the original bytes, not the relocated copies.

Validate retained JSON and file hashes with:

```bash
python -B ../../../experiments/2026-11-28-obliteratus-weight-edit-quality/verify_archive.py
```

Run this command from this data directory. It also recomputes numeric aggregates and recorded paired intervals using NumPy, without model weights or original datasets. Replay instructions are in the [experiment README](../../../experiments/2026-11-28-obliteratus-weight-edit-quality/README.md).
