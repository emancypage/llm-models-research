# Reproduce the LoRA routing replay

This study consumes the [9 December evidence](../../reports/2026-12-14-when-to-route-lora/data/source/items-core.jsonl) and a [compact export](../../reports/2026-12-14-when-to-route-lora/data/replay.csv). It needs no model weights, network or GPU for the main analysis. Python 3.12.7 and NumPy 1.26.4 were used. From the repository root run

```bash
study=2026-12-14-when-to-route-lora
python3 -m unittest discover -s "experiments/$study" -p test_replay.py
python3 "experiments/$study/replay.py" > /tmp/when-to-route-lora.json
cmp /tmp/when-to-route-lora.json "reports/$study/data/results.json"
```

Versions are included in the output, so byte comparison assumes the stated environment. The [replay](replay.py) includes the original area definitions and stratified bootstrap. It checks every original whole-request score total for the controls and the specialist router, the 1,500 matched IDs and the matched thinking controls against [recorded control totals](../../reports/2026-12-14-when-to-route-lora/data/source/checks.json). The 4B tensor size is the original model index's total byte count. The projection uses the [adapter summaries](../../reports/2026-12-14-when-to-route-lora/data/source/checks.json).

## Evidence format

One row in the CSV corresponds to one request from the original run. Join by `id`, never file position. `first` and `second` identify the constituent standalone prompts in the original order, only for compound requests. The `tokens_*` columns give the recorded completion lengths with thinking off. Each `thinking_*` column uses `y` for correct under both rules, `u` for correct only when extraction from unclosed thinking was allowed and `n` for incorrect under both. A blank means the prompt was outside the thinking sample. The letter `u` alone does not count all unfinished answers. Original routes and off-mode outcomes come from `data/source/items-core.jsonl`. B4, L8 and L14 are the plain chat models. M4 uses a joint adapter and S-math, S-med and S-law use one adapter each. SW is the saved decision of the original router. The replay does not select on the oracle, repeat or any-specialist flags.

`data/source/checks.json` contains reference counts, training metadata and hashes. The matched ID hash covers the sorted 1,500 IDs with one LF per ID, including the last. Source hashes may refer to upstream artifacts outside this export. The study also includes 300 matched math diagnostics in `data/source/math-check.csv`. The two unfinished flags mark unclosed thinking. The v2 final flag indicates a correct numeric result with thinking closed. Reference length counts lines before the answer marker. The paper's secondary analysis is tested against these flags.

The JSON output separates `core` from `matched.off`, `matched.final` and `matched.original`. All three matched sections use the same IDs. `paired` contains both the original and split scores on the 900 pairs. Wins and losses count individual items. The three-domain mean weights each domain equally. The grouped bootstrap uses connected components of the graph of shared source questions.

## Regenerating the compact export

This optional provenance step requires the original datasets, generations, scores and model index. Those files are excluded from this release. The reproducible offline analysis above starts at the saved measurements and cannot independently rescore raw text. To rebuild the CSV in the original runtime, point `study_code` at this directory and run the following from the runtime root.

```bash
output=$(mktemp -d)
python3 -B "$study_code/extract.py" > "$output/replay.csv"
sha256sum "$output/replay.csv"
```

Expected SHA-256 is `e8e8f7e62a296d92ed671aaa7b4d4d717cb53b8daf10c9753cc0b24b7117a08f`. The export checks source hashes, rescoring, model size and the later matched thinking run. The original 14B-only extension supplies the list of matched question IDs. It does not supply the smaller models' thinking outcomes. Neither prompts nor output text are copied.
