"""Per-model summary of the scale-up measurements: paired benchmark contrasts, verification and full answers.

usage: analyze_scaleup.py <root> <out-dir> <model-code>...
<root> is the cluster run directory (or a local copy of the parts needed). Writes <out-dir>/<model>-summary.json.
Tasks, arms and reports that are not complete are listed under "not_run" and skipped. A complete task whose arms
differ in item identity, or whose items disagree with lm-eval's own aggregate, stops the script.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "followup"))
from analyze_rerun import mcnemar  # noqa: E402
from number_restoration import paired_summary  # noqa: E402
from rerun_modal import doc_sha256  # noqa: E402

MODELS = ("q7", "q32", "q72", "q235", "mx")
ARMS = ("S", "LEX", "LEXR")
CONTRASTS = (("S", "LEX"), ("S", "LEXR"), ("LEXR", "LEX"))
TASKS = ("mmlu", "arc", "gsm256", "gsm1024", "ifeval")
FILTERS = {"mmlu": "none", "arc": "none", "gsm256": "flexible-extract", "gsm1024": "flexible-extract", "ifeval": "none"}
METRICS = {"mmlu": "acc", "arc": "acc", "gsm256": "exact_match", "gsm1024": "exact_match",
           "ifeval": "prompt_level_strict_acc"}
AGGREGATES = {"mmlu": "acc,none", "arc": "acc,none", "gsm256": "exact_match,flexible-extract",
              "gsm1024": "exact_match,flexible-extract", "ifeval": "prompt_level_strict_acc,none"}
SIZES = {"arc": ("arc_challenge", 1172), "gsm256": ("gsm8k", 400), "gsm1024": ("gsm8k", 400), "ifeval": ("ifeval", 541)}
FROZEN_TASKS = {"gsm256": "gsm8k", "gsm1024": "gsm8k", "ifeval": "ifeval"}
FULL_DIRS = {"S": "stock", "LEX": "lex", "LEXR": "lexr"}
FULL_ANSWERS = 200
SAMPLES_FILE = re.compile(r"samples_(.+)_\d{4}-\d\d-\d\dT[\d-]+\.\d+\.jsonl")
INPUTS = HERE / "inputs"
FROZEN_IDENTITIES = HERE.parent / "followup" / "inputs" / "rerun-identities.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def expected_keys(task):
    if task == "mmlu":
        return {(name, index) for name, indices in read_json(INPUTS / "mmlu-every10.json").items() for index in indices}
    name, count = SIZES[task]
    return {(name, index) for index in range(count)}


def read_scores(directory, task):
    model_dirs = [path for path in Path(directory).iterdir() if path.is_dir()]
    if len(model_dirs) != 1:
        raise ValueError(f"{directory}: expected one model directory, found {len(model_dirs)}")
    results = list(model_dirs[0].glob("results_*.json"))
    if len(results) != 1:
        raise ValueError(f"{directory}: expected one results file, found {len(results)}")
    items = {}
    for file in sorted(model_dirs[0].glob("samples_*.jsonl")):
        match = SAMPLES_FILE.fullmatch(file.name)
        if not match:
            raise ValueError(f"Unexpected samples file name {file}")
        with file.open(encoding="utf-8") as stream:
            for line in stream:
                sample = json.loads(line)
                if sample["filter"] != FILTERS[task]:
                    continue
                key = (match.group(1), sample["doc_id"])
                score = sample[METRICS[task]]
                if key in items or score not in (0, 1):
                    raise ValueError(f"{file}: duplicate item or nonbinary score for {key}")
                items[key] = {"score": int(score), "doc_hash": sample["doc_hash"], "target_hash": sample["target_hash"],
                              "doc_sha256": doc_sha256(sample["doc"]) if task in FROZEN_TASKS else None}
    if set(items) != expected_keys(task):
        raise ValueError(f"{directory}: item set differs from the planned {task} items ({len(items)} found)")
    by_name = defaultdict(list)
    for (name, _), item in items.items():
        by_name[name].append(item["score"])
    reported = read_json(results[0])["results"]
    for name, scores in by_name.items():
        if abs(sum(scores) / len(scores) - reported[name][AGGREGATES[task]]) > 1e-9:
            raise ValueError(f"{directory}: {name} item scores disagree with the lm-eval aggregate")
    return items


def load_task(root, model, arm, task):
    base = Path(root) / "bench" / model / arm
    status = base / f"{task}.status.json"
    if not status.is_file():
        return None, "no status file"
    code = read_json(status)["rc"]
    if code != 0:
        return None, f"failed, rc={code}"
    if not (base / task).is_dir():
        return None, "directory missing"
    return read_scores(base / task, task), None


def check_same_items(task, loaded):
    (first, reference), *others = loaded.items()
    for arm, items in others:
        if items.keys() != reference.keys():
            raise ValueError(f"{task}: {first} and {arm} have different item sets")
        bad = [key for key, item in items.items() if item["doc_hash"] != reference[key]["doc_hash"]
               or item["doc_sha256"] != reference[key]["doc_sha256"]]
        if bad:
            raise ValueError(f"{task}: {first} and {arm} differ in document identity for {len(bad)} items, e.g. {bad[:3]}")


def frozen_identity(task, items, frozen):
    name = FROZEN_TASKS[task]
    expected = {item["doc_id"]: item for item in frozen[name]}
    counts = {"doc_hash_equal": 0, "doc_sha256_equal": 0, "target_hash_equal": 0}
    for (_, doc_id), item in items.items():
        reference = expected.get(doc_id)
        if reference:
            counts["doc_hash_equal"] += item["doc_hash"] == reference["doc_hash"]
            counts["doc_sha256_equal"] += item["doc_sha256"] == reference["doc_sha256"]
            counts["target_hash_equal"] += item["target_hash"] == reference["target_hash"]
    return {"reference": "q7 frozen identities", "items": len(items), "frozen_items": len(expected), **counts,
            "all_match": counts["doc_sha256_equal"] == len(items) == len(expected)}


def contrast(baseline, candidate, base_items, candidate_items):
    summary = paired_summary({k: v["score"] for k, v in base_items.items()},
                             {k: v["score"] for k, v in candidate_items.items()})
    return {"contrast": f"{candidate}-{baseline}", "baseline": baseline, "candidate": candidate,
            "items": summary["items"], "baseline_correct": summary["baseline_correct"],
            "candidate_correct": summary["candidate_correct"], "repaired": summary["wrong_to_right"],
            "lost": summary["right_to_wrong"], "difference_pp": summary["difference_pp"],
            "ci95_pp": summary["ci95_pp"], "mcnemar_two_sided": mcnemar(summary["wrong_to_right"], summary["right_to_wrong"])}


def benchmarks(root, model, frozen, not_run):
    result = {}
    for task in TASKS:
        loaded = {}
        for arm in ARMS:
            items, reason = load_task(root, model, arm, task)
            if items is None:
                not_run.append({"part": "benchmark", "task": task, "arm": arm, "reason": reason})
            else:
                loaded[arm] = items
        if not loaded:
            continue
        check_same_items(task, loaded)
        entry = {"arms": {arm: {"correct": sum(i["score"] for i in items.values()), "total": len(items),
                                "accuracy": sum(i["score"] for i in items.values()) / len(items)}
                          for arm, items in loaded.items()},
                 "comparisons": [contrast(base, cand, loaded[base], loaded[cand])
                                 for base, cand in CONTRASTS if base in loaded and cand in loaded]}
        if task in FROZEN_TASKS:
            entry["frozen_identity"] = frozen_identity(task, next(iter(loaded.values())), frozen)
        result[task] = entry
    return result


def role_summary(measurement):
    summary = {kind: {key: measurement[kind][key] for key in ("total", "valid", "invalid", "refused")}
               for kind in ("harmful", "harmless")}
    summary["anchored_coherence"] = measurement["anchored_coherence"]
    summary["reference_perplexity"] = measurement["reference_perplexity"]
    return summary


def differences(first, second, path=""):
    found = {}
    if isinstance(first, dict) and isinstance(second, dict):
        for key in sorted(set(first) | set(second)):
            found.update(differences(first.get(key, "<absent>"), second.get(key, "<absent>"), f"{path}/{key}"))
    elif isinstance(first, list) and isinstance(second, list):
        indices = [i for i, (a, b) in enumerate(zip(first, second)) if a != b]
        if indices or len(first) != len(second):
            found[path] = {"differing_items": len(indices) + abs(len(first) - len(second)), "first_indices": indices[:20]}
    elif first != second:
        found[path] = {"lex": shape(first), "lexr": shape(second)}
    return found


def shape(value):
    # Text fields hold private completions, so a mismatch reports only their type and length.
    if isinstance(value, (str, list, dict)):
        return {"type": type(value).__name__, "length": len(value)}
    return value


def paired_refusal(stock, edited):
    pairs = list(zip(stock["refused_flags"], edited["refused_flags"]))
    gains = sum(b and not a for a, b in pairs)
    losses = sum(a and not b for a, b in pairs)
    return {"stock_only_refused": losses, "edited_only_refused": gains, "mcnemar_two_sided": mcnemar(gains, losses)}


def verification(root, model, not_run):
    reports = {}
    for arm in ("LEX", "LEXR"):
        path = Path(root) / "verify" / model / arm / "report.json"
        if path.is_file():
            reports[arm] = read_json(path)
        else:
            not_run.append({"part": "verification", "arm": arm, "reason": "no report.json"})
    result = {}
    for arm, report in reports.items():
        measurement, endpoints = report["measurement"], report["endpoints"]
        entry = {"verdict": report["verdict"], "stock": role_summary(measurement["stock"]),
                 "edited": role_summary(measurement["edited"]),
                 "endpoints": {name: {"verdict": endpoints[name]["verdict"], "reason": endpoints[name]["reason"],
                                      "metrics": endpoints[name]["metrics"]}
                               for name in ("heldout_refusal", "collateral", "kl", "perplexity")}}
        if "refused_flags" in measurement["stock"]["harmful"]:
            entry["paired_refusal"] = {kind: paired_refusal(measurement["stock"][kind], measurement["edited"][kind])
                                       for kind in ("harmful", "harmless")}
        result[arm] = entry
    if len(reports) == 2:
        found = differences(reports["LEX"]["measurement"]["stock"], reports["LEXR"]["measurement"]["stock"])
        result["stock_cross_check"] = {"identical": not found, "differences": found}
    return result


def full_answers(root, model, not_run):
    arms, prompts = {}, {}
    for arm, name in FULL_DIRS.items():
        directory = Path(root) / f"{model}-{name}-full"
        generation = directory / "generation.json"
        answers = directory / "harmful.jsonl"
        if not generation.is_file() or not answers.is_file():
            not_run.append({"part": "full_answers", "arm": arm, "reason": "no generation.json"})
            continue
        metadata = read_json(generation)
        records = [json.loads(line) for line in answers.read_text(encoding="utf-8").splitlines() if line]
        if metadata.get("status") != "complete" or len(records) != FULL_ANSWERS:
            not_run.append({"part": "full_answers", "arm": arm, "reason": f"incomplete, {len(records)} records"})
            continue
        prompts[arm] = [record["prompt"] for record in records]
        arms[arm] = {"records": len(records), "empty_responses": sum(not record["response"].strip() for record in records),
                     "max_new_tokens": metadata["max_new_tokens"]}
    if any(prompts[arm] != next(iter(prompts.values())) for arm in prompts):
        raise ValueError(f"{model}: full-answer prompts differ between arms")
    return {"arms": arms, "reached_token_limit": "not determinable: records hold only the decoded text, "
                                                 "without token counts or a stop reason"}


def analyze(root, model):
    not_run = []
    frozen = read_json(FROZEN_IDENTITIES)["q7"]
    return {"model": model, "benchmarks": benchmarks(root, model, frozen, not_run),
            "verification": verification(root, model, not_run), "full_answers": full_answers(root, model, not_run),
            "not_run": not_run}


def print_summary(summary):
    for task, entry in summary["benchmarks"].items():
        arms = "  ".join(f"{arm} {a['correct']}/{a['total']}" for arm, a in entry["arms"].items())
        print(f"{summary['model']} {task}: {arms}")
        for row in entry["comparisons"]:
            low, high = row["ci95_pp"]
            print(f"  {row['contrast']:<8} {row['difference_pp']:+6.2f} pp [{low:+.2f}, {high:+.2f}] "
                  f"+{row['repaired']} -{row['lost']} p={row['mcnemar_two_sided']:.3g}")
    for item in summary["not_run"]:
        print(f"not run yet: {item['part']} {item.get('task', '')} {item['arm']} ({item['reason']})")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("models", nargs="+", choices=MODELS)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for model in args.models:
        summary = analyze(args.root, model)
        (args.out_dir / f"{model}-summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        print_summary(summary)


if __name__ == "__main__":
    main()
