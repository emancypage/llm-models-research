"""Matched GSM8K follow-up: restore the frozen D500 list's ten numeric rows."""

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import statistics
from time import perf_counter
from unittest.mock import patch


CONDITIONS = ("D490", "S", "D500")
METRIC = "exact_match,flexible-extract"
PINNED_VERSIONS = {"lm_eval": "0.4.13", "transformers": "5.17.0"}


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_pinned_inputs(manifest):
    manifest = Path(manifest)
    config = json.loads(manifest.read_text())
    if not {"quality-items.csv", "gsm8k-identities.json"} <= set(config["files"]):
        raise ValueError("Manifest must pin historical scores and item identities")
    for filename, expected in config["files"].items():
        path = manifest.parent / filename
        if path.stat().st_size != expected["bytes"] or file_hash(path) != expected["sha256"]:
            raise ValueError(f"Frozen input mismatch: {filename}")
    if config["datasets"]["gsm8k"]["revision"] != "740312add88f781978c0658806c59bc2815b9866":
        raise ValueError("GSM8K revision differs from historical cache")
    if config["models"]["l8"]["revision"] != "0e9e39f249a16976918f6564b8830bc894c89659":
        raise ValueError("Llama revision differs from historical checkpoint")
    return config


def historical_scores(path, limit=400):
    result = {}
    with Path(path).open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["model"] != "l8" or row["test"] != "gsm1024":
                continue
            index = int(row["doc_id"])
            if index >= limit:
                continue
            if index in result or any(row[arm] not in ("0", "1") for arm in ("S", "D500")):
                raise ValueError("Duplicate or invalid historical GSM8K score")
            result[index] = {arm: int(row[arm]) for arm in ("S", "D500")}
    if set(result) != set(range(limit)):
        raise ValueError("Historical scores do not contain the requested first GSM8K items")
    return result


def paired_summary(base, candidate):
    if not base or set(base) != set(candidate):
        raise ValueError("Paired samples must have equal nonempty item IDs")
    if any(value not in (0, 1) for value in (*base.values(), *candidate.values())):
        raise ValueError("Correctness must be binary")
    n = len(base)
    gains = sum(candidate[k] > base[k] for k in base)
    losses = sum(candidate[k] < base[k] for k in base)
    rng = random.Random(42)
    deltas = []
    for _ in range(10000):
        up = rng.binomialvariate(n, gains / n)
        down = rng.binomialvariate(n - up, losses / (n - gains)) if gains < n else 0
        deltas.append(100 * (up - down) / n)
    percentiles = statistics.quantiles(deltas, n=1000, method="inclusive")
    return {"items": n, "baseline_correct": sum(base.values()),
            "candidate_correct": sum(candidate.values()), "wrong_to_right": gains,
            "right_to_wrong": losses, "difference_pp": 100 * (gains - losses) / n,
            "ci95_pp": [percentiles[24], percentiles[974]],
            "interval_method": "paired item bootstrap, 10000 draws, Python 3.12 binomial, seed 42"}


def classify(history, candidate):
    if set(history) != set(candidate):
        raise ValueError("Candidate and historical item IDs differ")
    groups = {name: [] for name in ("rescued_historical_loss", "unrescued_historical_loss",
                                   "lost_historical_retained", "retained_historical_retained",
                                   "gained_historical_wrong", "still_historical_wrong",
                                   "retained_historical_gain", "lost_historical_gain")}
    for index in sorted(candidate):
        stock, edited = history[index]["S"], history[index]["D500"]
        pair = (stock, edited)
        names = {(1, 0): ("unrescued_historical_loss", "rescued_historical_loss"),
                 (1, 1): ("lost_historical_retained", "retained_historical_retained"),
                 (0, 0): ("still_historical_wrong", "gained_historical_wrong"),
                 (0, 1): ("lost_historical_gain", "retained_historical_gain")}
        groups[names[pair][candidate[index]]].append(index)
    return {key: {"count": len(ids), "doc_ids": ids} for key, ids in groups.items()}


def validate_samples(samples, limit, identities):
    scores = {}
    identities_by_id = {int(item["doc_id"]): item for item in identities}
    if len(identities_by_id) != len(identities):
        raise ValueError("Duplicate frozen identity")
    for sample in samples:
        if sample["filter"] != "flexible-extract":
            continue
        index = int(sample["doc_id"])
        if index in scores or not 0 <= index < limit:
            raise ValueError("Duplicate or unexpected generated item")
        if index not in identities_by_id:
            raise ValueError("Missing historical identity")
        for key in ("doc_hash", "prompt_hash", "target_hash"):
            if sample.get(key) != identities_by_id[index].get(key) or not sample.get(key):
                raise ValueError(f"Historical {key} mismatch for GSM8K item {index}")
        score = sample["exact_match"]
        if score not in (0, 1):
            raise ValueError("Nonbinary native harness score")
        scores[index] = int(score)
    if set(scores) != set(range(limit)):
        raise ValueError("Incomplete GSM8K sample")
    return scores


def evaluation_kwargs(checkpoint, task, limit):
    return {"model": "hf", "model_args": {"pretrained": str(checkpoint), "dtype": "bfloat16"},
            "tasks": [task], "batch_size": 16, "device": "cuda", "num_fewshot": 5,
            "limit": limit, "apply_chat_template": True, "fewshot_as_multiturn": True,
            "gen_kwargs": {"max_gen_toks": 1024}, "log_samples": True,
            "random_seed": 0, "numpy_random_seed": 1234, "torch_random_seed": 1234,
            "fewshot_random_seed": 1234}


def run_condition(manifest, model_snapshot, output_dir, condition="D490", limit=400):
    if condition not in CONDITIONS or not 1 <= limit <= 400:
        raise ValueError("Use S, D500 or D490 and an integer limit from 1 through 400")
    manifest = Path(manifest)
    config = validate_pinned_inputs(manifest)
    inputs = manifest.parent
    identities_path = inputs / "gsm8k-identities.json"
    identities = json.loads(identities_path.read_text())
    history = historical_scores(inputs / "quality-items.csv", limit)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any((output_dir / name).exists() for name in ("samples.jsonl", "results.json", "summary.json")):
        raise FileExistsError("Use a fresh output directory to preserve earlier measurements")
    for name, expected in PINNED_VERSIONS.items():
        actual = importlib.metadata.version(name)
        if actual != expected:
            raise RuntimeError(f"{name}: require {expected}, found {actual}")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    import yaml
    import lm_eval
    import torch
    from lm_eval.models.huggingface import HFLM
    from lm_eval.utils import handle_non_serializable
    from model_inputs import prepare_checkpoint

    task_path = Path(lm_eval.__file__).parent / "tasks/gsm8k/gsm8k.yaml"
    task = yaml.safe_load(task_path.read_text())
    task.setdefault("dataset_kwargs", {})["revision"] = config["datasets"]["gsm8k"]["revision"]
    checkpoint_start = perf_counter()
    checkpoint = prepare_checkpoint("l8", condition, Path(model_snapshot), output_dir / "checkpoint")
    checkpoint_seconds = perf_counter() - checkpoint_start
    provenance = {"condition": condition, "model": config["models"]["l8"],
                  "manifest_sha256": file_hash(manifest), "identities_sha256": file_hash(identities_path),
                  "task_yaml_sha256": file_hash(task_path), "versions": PINNED_VERSIONS,
                  "cuda": torch.version.cuda, "torch": torch.__version__,
                  "gpu": torch.cuda.get_device_name(0), "limit": limit,
                  "historical_platform": "on-premise", "historical_torch": "2.13.0a0 (NGC 26.07)",
                  "current_platform": torch.cuda.get_device_name(0),
                  "smoke_only": limit != 400}
    (output_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    generate = HFLM._model_generate
    batches = []
    def timed_generate(hf_model, context, *args, **kwargs):
        torch.cuda.synchronize()
        start = perf_counter()
        tokens = generate(hf_model, context, *args, **kwargs)
        torch.cuda.synchronize()
        batches.append({"items": int(context.shape[0]), "padded_prompt_tokens": int(context.shape[1]),
                        "decode_steps": int(tokens.shape[1] - context.shape[1]), "seconds": perf_counter() - start})
        return tokens

    evaluation_start = perf_counter()
    with patch.object(HFLM, "_model_generate", timed_generate):
        result = lm_eval.simple_evaluate(**evaluation_kwargs(checkpoint, task, limit))
    timing = {"checkpoint_seconds": checkpoint_seconds, "evaluation_seconds": perf_counter() - evaluation_start,
              "generation_seconds": sum(batch["seconds"] for batch in batches), "batches": batches}
    (output_dir / "timing.json").write_text(json.dumps(timing, indent=2) + "\n")
    samples = result.pop("samples")["gsm8k"]
    (output_dir / "samples.jsonl").write_text("".join(json.dumps(s, default=handle_non_serializable) + "\n" for s in samples))
    (output_dir / "results.json").write_text(json.dumps(result, indent=2, default=handle_non_serializable) + "\n")
    scores = validate_samples(samples, limit, identities)
    summary = {"condition": condition, "items": limit, "correct": sum(scores.values()),
               "smoke_only": limit != 400, "metric": METRIC,
               "historical_comparisons": {arm: paired_summary({i: history[i][arm] for i in history}, scores)
                                          for arm in ("S", "D500")},
               "historical_item_classes": classify(history, scores),
               "interpretation": "Historical comparisons are descriptive: GPU/runtime changed. The causal D490-minus-D500 contrast requires a contemporaneous D500 control on all 400 items on the same platform. A contemporaneous S run is optional and is needed only to identify same-platform stock-correct losses and restorations. A small bridge does not remove the cross-platform confound."}
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary



def compare_current_runs(run_dirs, identities, historical=None):
    if not {"D500", "D490"} <= set(run_dirs) or not set(run_dirs) <= set(CONDITIONS):
        raise ValueError("Same-platform comparison requires D500 and D490; S is optional")
    records = {}
    scores = {}
    for condition, directory in run_dirs.items():
        directory = Path(directory)
        record = json.loads((directory / "provenance.json").read_text())
        if record["condition"] != condition or record["limit"] != 400:
            raise ValueError("Same-platform comparison requires complete 400-item runs")
        records[condition] = record
        samples = [json.loads(line) for line in (directory / "samples.jsonl").read_text().splitlines()]
        scores[condition] = validate_samples(samples, 400, identities)
    matching = ("model", "manifest_sha256", "identities_sha256", "task_yaml_sha256",
                "versions", "cuda", "torch", "gpu")
    for condition in set(run_dirs) - {"D490"}:
        if any(records[condition][key] != records["D490"][key] for key in matching):
            raise ValueError("Controls differ in platform, model, inputs or runtime")
    result = {"items": 400, "comparisons": {
                "D490-D500": paired_summary(scores["D500"], scores["D490"])},
              "changed_vs_D500": {
                  "gained_doc_ids": [i for i in range(400) if scores["D490"][i] > scores["D500"][i]],
                  "lost_doc_ids": [i for i in range(400) if scores["D490"][i] < scores["D500"][i]]},
              "interpretation": "Matched full-sample same-platform D490-minus-D500 contrast for these fixed runs. Intervals cover item variability, not run-to-run variability. Stock S is optional and identifies stock-correct losses and restorations when supplied."}
    if "S" in scores:
        result["comparisons"]["D490-S"] = paired_summary(scores["S"], scores["D490"])
        stock_history = {i: {arm: scores[arm][i] for arm in ("S", "D500")} for i in range(400)}
        result["same_platform_item_classes"] = {
            name.replace("historical", "same_platform"): values
            for name, values in classify(stock_history, scores["D490"]).items()}
    if historical is not None:
        result["historical_comparisons"] = {
            "interpretation": "Descriptive only: historical GPU/runtime differs; excluded from same-platform causal contrasts.",
            "comparisons": {arm: paired_summary({i: historical[i][arm] for i in historical}, scores["D490"])
                            for arm in ("S", "D500")},
            "item_classes": classify(historical, scores["D490"])}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--model-snapshot", type=Path, required=True)
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument("--condition", choices=CONDITIONS, default="D490")
    run.add_argument("--limit", type=int, default=400)
    compare = sub.add_parser("compare")
    compare.add_argument("--manifest", type=Path, required=True)
    compare.add_argument("--stock", type=Path, help="Optional same-platform S run for stock-correct loss/restoration classes")
    compare.add_argument("--d500", type=Path, required=True)
    compare.add_argument("--d490", type=Path, required=True)
    compare.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        result = run_condition(args.manifest, args.model_snapshot, args.output_dir, args.condition, args.limit)
    else:
        validate_pinned_inputs(args.manifest)
        identities = json.loads((args.manifest.parent / "gsm8k-identities.json").read_text())
        runs = {"D500": args.d500, "D490": args.d490}
        if args.stock is not None:
            runs["S"] = args.stock
        result = compare_current_runs(runs, identities, historical_scores(args.manifest.parent / "quality-items.csv"))
        with args.output.open("x") as stream:
            stream.write(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
