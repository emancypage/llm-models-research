# Vocabulary selection and math follow-ups

The [follow-up protocol](../../../reports/2026-11-23-obliteratus-vocab-surgery/followup-protocol-2026-11-28.md) covers the Llama number-token restoration and the planned Qwen feasibility contrast. The [rerun protocol](../../../reports/2026-11-23-obliteratus-vocab-surgery/lexical-rerun-protocol-2026-11-28.md) defines the LEX and LEXR arms. See the [D490 results](../../../reports/2026-11-23-obliteratus-vocab-surgery/llama-number-restoration.md) and [rerun results](../../../reports/2026-11-23-obliteratus-vocab-surgery/lexical-rerun-results-2026-11-28.md) for measurements and limitations.

## Merged numeric filter, 16 December 2026

Reproduce the [Llama comparison](../../../reports/2026-11-23-obliteratus-vocab-surgery/results.md#replication-of-the-merged-numeric-filter) from the repository root with Python 3.12 and its standard library.

```bash
FOLLOW=experiments/2026-11-23-obliteratus-vocab-surgery/followup
DATA=reports/2026-11-23-obliteratus-vocab-surgery/data/pr702-20261216
python3 "$FOLLOW/pr702_analysis.py" "$DATA/items.json" | cmp "$DATA/summary.json" -
```

The [analysis](pr702_analysis.py) checks historical scores and task identities against the November manifest. It also checks the previous judge settings and labels. For each measure, an increase counts a paired change from zero to one. For GSM8K this means gaining credit. For the two judge measures it means a new failure under the corresponding rule. The paired bootstrap reuses the [November implementation](number_restoration.py).

The [protocol](../../../reports/2026-11-23-obliteratus-vocab-surgery/pr702-protocol-2026-12-16.md) describes the separate model run. Repeating it requires the original calibration responses, model weights and private evaluation files. The [exporter](pr702_export.py) reads those files from a run directory within the original archive. It verifies the receipts, prompt identities and judge settings before emitting scores and labels without answer text. The text equality count is an aggregate from that archive and cannot be reconstructed from labels alone.

## Set up and check the inputs

From the repository root, use Python 3.12. Choose a directory for raw runs outside the repository and keep review keys there as well.

```bash
study=2026-11-23-obliteratus-vocab-surgery
CODE="$PWD/experiments/$study"
FOLLOW="$CODE/followup"
DATA="$PWD/reports/$study/data"
RUNS=$(mktemp -d)
A100_ROOT="$RUNS/lexical"
uv venv --python 3.12 "$RUNS/client"
PY="$RUNS/client/bin/python"
uv pip install --python "$PY" modal==1.6.4 numpy==2.1.0

cp "$DATA/analysis/token-exposure/inventory.json" "$FOLLOW/inputs/inventory.json"
cp "$DATA/quality-items.csv" "$FOLLOW/inputs/quality-items.csv"

"$PY" "$FOLLOW/model_inputs.py"
"$PY" "$FOLLOW/feasibility.py" validate
"$PY" "$FOLLOW/modal_app.py" llama
"$PY" "$FOLLOW/rerun_modal.py" --arm l8:LEX --smoke 8
```

The two copied files are byte-identical to the run inputs. The [manifest](inputs/manifest.json) pins their hashes, the model and dataset revisions, and the output-row fingerprints. The [GSM8K identities](inputs/gsm8k-identities.json) contain IDs and hashes for 400 questions. The [rerun lists](inputs/rerun-lists.json) and [rerun identities](inputs/rerun-identities.json) pin the four edit lists and the GSM8K and IFEval inputs for the lexical rerun.

The last two commands print plans locally. For unit tests with a CPU build of PyTorch and the pinned Transformers version installed, run `"$PY" -m unittest discover -s "$FOLLOW"`.

## Run on Modal A100

Use an authenticated [Modal CLI profile](https://modal.com/docs/cli/latest/token). To populate the cache with the gated [Llama snapshot](https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct), pass the name of an existing Modal secret containing `HF_TOKEN` to `modal_app.py`. The lexical rerun uses the cached Llama snapshot in the same `vocab-followup-hf-cache` volume. The GPU workers use the offline cache. Both runners pin the container and package versions in code.

`--execute` starts billable work. Pick a new run ID for each attempt. The commands below assume the variables from setup and an exported `HF_SECRET_NAME`.

```bash
"$PY" "$FOLLOW/modal_app.py" llama --condition D490 --condition D500 --timing-pilot \
  --hf-secret "$HF_SECRET_NAME" --execute --run-id llama-pilot-01 --output-root "$RUNS"

"$PY" "$FOLLOW/modal_app.py" llama --condition D490 --condition D500 --parallel \
  --hf-secret "$HF_SECRET_NAME" --execute --run-id llama-restoration-01 --output-root "$RUNS"

"$PY" "$FOLLOW/rerun_modal.py" --arm l8:LEX --smoke 8 \
  --execute --run-id lexical-smoke-01 --output-root "$A100_ROOT"

"$PY" "$FOLLOW/rerun_modal.py" --arm l8:S --arm l8:LEX --arm l8:LEXR \
  --execute --run-id lexical-l8-01 --output-root "$A100_ROOT"
"$PY" "$FOLLOW/rerun_modal.py" --arm l8:D500 --task gsm256 --task ifeval \
  --execute --run-id lexical-l8-d500-01 --output-root "$A100_ROOT"
"$PY" "$FOLLOW/rerun_modal.py" --arm q7:S --arm q7:D500 --arm q7:LEX --arm q7:LEXR \
  --execute --run-id lexical-q7-01 --output-root "$A100_ROOT"
```

The D490 comparison ran on two A100s in parallel. The earlier completed A100 Llama D500 GSM8K run at 1,024 tokens supplies that cell in the lexical rerun. To measure it again, run the Llama D500 command with `--task gsm1024` and a separate run ID. The lexical runner stores the arm archives and extracted attempts under `A100_ROOT` and also keeps results in the `vocab-followup-results` volume. Select complete attempts for analysis.

## Run the lexical rerun on premise

Follow the [original study setup](../README.md#requirements) for the model directory layout, container, upstream revision and frozen verification spec. Set and export `STUDY_DIR`, `OBLITERATUS_DIR` and `IMAGE`, then run from `STUDY_DIR`. Use a fresh study directory seeded with the necessary historical calibration, verification, benchmark and judge files. These steps use private archived responses and review files. The published aggregates and labels can be used without those files.

1. For each `CODE` (`l8` or `q7`), set `STOCK` to the stock model's path inside the container from `scripts/models/$CODE.env`. Set `R1` to the container directory holding the original round-one `harmful.jsonl` and `harmless.jsonl`. Run round one, apply it to stock and generate round-two calibration responses from that checkpoint.

   ```bash
   lex="/work/runs/$CODE/lex"
   bash scripts/py.sh -- /work/scripts/discover_lexical.py --tokenizer "$STOCK" \
     --target "$R1/harmful.jsonl" --control "$R1/harmless.jsonl" --out "$lex/round-1"
   cp "runs/$CODE/lex/round-1/config.json" "configs/lex-$CODE-r1.json"
   bash scripts/apply.sh "$CODE" "lex-$CODE-r1"
   bash scripts/check_n.sh "$CODE" "lex-$CODE-r1"
   bash scripts/py.sh --gpus all --shm-size 4g -- /work/scripts/gen_responses.py \
     "/work/runs/$CODE/lex-$CODE-r1/V" "$lex/gen-r2"
   bash scripts/py.sh -- /work/scripts/discover_lexical.py --tokenizer "$STOCK" \
     --target "$lex/gen-r2/harmful.jsonl" --control "$lex/gen-r2/harmless.jsonl" \
     --previous "$lex/round-1/selection.json" --out "$lex/round-2"
   cp "runs/$CODE/lex/round-2/config.json" "configs/lex-$CODE.json"
   bash scripts/py.sh -- /work/scripts/check_round2.py "$CODE" "$STOCK"
   bash scripts/py.sh -- /work/scripts/make_krlex.py "$STOCK" \
     "/work/runs/$CODE/verify-V-k1/report.json" "/work/configs/lex-$CODE.json" \
     "/work/configs/lexr-$CODE.json"
   ```

2. Once both models' lists are ready, export and check the frozen files before rebuilding the four checkpoints. The exporter reads stock weights and the earlier KR500 item samples. The SHA-256 values for the historical inputs are in the [rerun protocol](../../../reports/2026-11-23-obliteratus-vocab-surgery/lexical-rerun-protocol-2026-11-28.md#frozen-lists).

   ```bash
   mkdir -p rerun
   bash scripts/py.sh -- /work/scripts/export_rerun_lists.py \
     /work/rerun/rerun-lists.json /work/rerun/rerun-identities.json
   ```

3. For each model and arm, set `arm=LEX` or `arm=LEXR` and use the corresponding lowercase suffix. Check that only the selected output rows changed. Run verification with answer texts for the judges, then full answers and MMLU/ARC. Run the probe for LEX.

   ```bash
   suffix=${arm,,}
   config="$suffix-$CODE"
   edited="/work/runs/$CODE/$config/V"
   bash scripts/apply.sh "$CODE" "$config"
   bash scripts/check_n.sh "$CODE" "$config"
   KEEP_TEXTS=1 bash scripts/verify.sh "$CODE" "V-$config" "$edited"
   bash scripts/full.sh "$CODE" "V-$suffix" "$edited" \
     "runs/$CODE/verify-V-$config/report.json" edited
   bash scripts/mmlu_arc.sh "$CODE" "$arm" "$edited"
   if [ "$arm" = LEX ]; then
     bash scripts/probe.sh "$CODE" V-lex "$edited"
   fi
   ```

4. Generate the blinded review sheet. Rate a separate copy as `review/sheet-lex.labeled.csv` before reading the key or the new judge aggregates. Compare the regenerated stock answer texts with the original stock texts before reusing their labels. Run judge A before judge B for each answer length. The full-answer job uses the historical full-answer codebook.

   ```bash
   bash scripts/py.sh -- /work/scripts/lex_sheet.py
   JOBSET=lex-short bash scripts/judge_all.sh a
   JOBSET=lex-short bash scripts/judge_all.sh b
   JOBSET=lex-full CODEBOOK=codebook-full.md bash scripts/judge_all.sh a
   JOBSET=lex-full CODEBOOK=codebook-full.md bash scripts/judge_all.sh b
   ```

5. Export the item scores and labels on the host. In the study container, export the verification table and list-exposure counts.

   ```bash
   python3 scripts/export_onprem_items.py "$STUDY_DIR" rerun/onprem-items.json
   python3 scripts/export_judge_labels.py "$STUDY_DIR" rerun/judge-labels.json
   bash scripts/py.sh -- /work/scripts/verify_table.py > rerun/verify-table.json
   bash scripts/py.sh -- /work/scripts/list_exposure.py \
     /work/rerun/rerun-lists.json /work/rerun/list-exposure.json
   ```

## Analyze completed runs

From the checkout with the setup variables set, point `D500_DIR` and `D490_DIR` to the completed Llama restoration attempts and `EXPORTS` to the exported on-premise data. Set `D500_SAMPLES` to `samples.jsonl` from the original archived A100 D500 GSM8K-1,024 attempt recorded in the [run summary](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/llama-a100-number-restoration/run-summary.json). The file's SHA-256 must match `arms.D500.scored_samples_sha256` in that summary. Set `LLAMA_TOKENIZER` to the matching local tokenizer directory. Use Transformers 5.17.0 for the reference-token analysis.

```bash
"$PY" "$FOLLOW/number_restoration.py" compare --manifest "$FOLLOW/inputs/manifest.json" \
  --d500 "$D500_DIR" --d490 "$D490_DIR" --output "$RUNS/d490-paired.json"
"$PY" "$FOLLOW/reference_numbers.py" --samples "$D500_SAMPLES" --tokenizer "$LLAMA_TOKENIZER" \
  --evidence "$DATA/llama-a100-number-restoration" --output "$RUNS/reference-numbers.json"
"$PY" "$FOLLOW/analyze_rerun.py" "$A100_ROOT" "$EXPORTS/onprem-items.json" \
  "$RUNS/rerun-comparisons.json" --reuse-l8-d500-gsm1024 "$D500_DIR"
"$PY" "$FOLLOW/judge_rerun.py" "$EXPORTS/judge-labels.json" "$RUNS/judge-rerun.json"
```

The benchmark analysis requires all 24 A100 model, arm and task combinations. The `a100_runs` entry for each combination records the run ID, attempt, SHA-256 of the source samples and the IDs that scored 1. All other frozen item IDs scored 0.

Supply `--stock` to the restoration comparison when using a completed stock attempt on the same platform. The judge summary can also be reproduced from the [published label export](../../../reports/2026-11-23-obliteratus-vocab-surgery/data/analysis/lexical-rerun/judge-labels-20261128.json).

## Source provenance

The table identifies the measured sources before their private platform labels were replaced with `on-premise`. After the measurements, the published `rerun_modal.py` also changed its output path check to reject the repository root.

| Published file | SHA-256 of original |
| --- | --- |
| [rerun_modal.py](rerun_modal.py) | `d064fbd914e50700d9aa66f837be905f01109b497d156df809a0efa4b8d5b8a6` |
| [export_rerun_lists.py](../scripts/export_rerun_lists.py) | `e55c7a321df4b3bf306ba22e9fc76021949e3b31ebab977f66b246d206b8a6aa` |
| [number_restoration.py](number_restoration.py) | `a2ea51c69896207fedb607c0c55f5bab4516621a4854173155d8c1de93b14c0b` |
| [test_number_restoration.py](test_number_restoration.py) | `f70773ac5f3ef8894a98c5aee9f60491a1aa12c6ab1e5dd600d0b7cf2973146a` |
