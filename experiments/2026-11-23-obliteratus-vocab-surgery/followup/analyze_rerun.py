"""Paired benchmark comparisons for the lexical rerun.

usage: analyze_rerun.py <a100-root> <onprem-items.json> <out.json> [--reuse-l8-d500-gsm1024 <run-dir>]
<a100-root> holds <run-id>/<model>/<arm>/<attempt>/ folders from rerun_modal.py; only complete attempts are read,
and each model/arm/task must appear once. <onprem-items.json> holds per-item MMLU and ARC correctness exported on premise.
"""
import argparse
import json
from itertools import product
from math import comb
from pathlib import Path

from number_restoration import file_hash, paired_summary

MODELS = ("l8", "q7")
ARMS = ("S", "D500", "LEX", "LEXR")
TASK_ITEMS = {"gsm256": 400, "gsm1024": 400, "ifeval": 541}
CONTRASTS = (("D500", "LEX"), ("S", "LEX"), ("S", "LEXR"), ("LEXR", "LEX"), ("S", "D500"))


def mcnemar(gains, losses):
    n = gains + losses
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(gains, losses) + 1)) / 2 ** n) if n else 1.0


def item_scores(path, task):
    scores = {}
    with path.open() as stream:
        for line in stream:
            sample = json.loads(line)
            if task == "ifeval":
                value = sample["prompt_level_strict_acc"]
            elif sample["filter"] == "flexible-extract":
                value = sample["exact_match"]
            else:
                continue
            index = sample["doc_id"]
            if type(index) is not int or value not in (0, 1) or index in scores:
                raise ValueError(f"{path}: invalid or duplicate score for item {index}")
            scores[index] = int(value)
    if set(scores) != set(range(TASK_ITEMS[task])):
        raise ValueError(f"{path}: expected the {TASK_ITEMS[task]} frozen {task} item IDs")
    return scores


def a100_scores(root, reuse):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"A100 run directory does not exist: {root}")
    sources = {}
    for status in sorted(root.glob("*/*/*/*/status.json")):
        if status.parents[2].name not in MODELS:
            continue
        state = json.loads(status.read_text())
        if state["status"] != "complete" or state["limit"] is not None:
            continue
        for task in state["tasks"]:
            key = (state["model_key"], state["arm"], task)
            if key in sources:
                raise ValueError(f"Two complete runs for {key}")
            sources[key] = (status.parent / task / "samples.jsonl", state)
    if reuse:
        key = ("l8", "D500", "gsm1024")
        if key in sources:
            raise ValueError("New A100 l8 D500 gsm1024 run present; do not reuse the old one")
        directory = Path(reuse)
        state = json.loads((directory / "status.json").read_text())
        if (state["study"], state["condition"], state["status"]) != ("llama", "D500", "complete"):
            raise ValueError("Expected a completed Llama D500 restoration attempt")
        sources[key] = (directory / "samples.jsonl", state)

    expected = set(product(MODELS, ARMS, TASK_ITEMS))
    if expected != sources.keys():
        missing = ["/".join(key) for key in sorted(expected - sources.keys())]
        unexpected = ["/".join(key) for key in sorted(sources.keys() - expected)]
        raise ValueError(f"Incomplete or unexpected A100 matrix: missing={missing}, unexpected={unexpected}")

    scores, runs = {}, {}
    for key, (path, state) in sorted(sources.items()):
        scores[key] = item_scores(path, key[2])
        runs["/".join(key)] = {
            "run_id": state["run_id"],
            "attempt": state["attempt"],
            "samples_sha256": file_hash(path),
            "correct_doc_ids": sorted(i for i, correct in scores[key].items() if correct),
        }
    return scores, runs


def compare(scores, models, arms, tasks, platform):
    rows = []
    for model in models:
        for task in tasks:
            for base, candidate in CONTRASTS:
                if (model, base, task) in scores and (model, candidate, task) in scores:
                    summary = paired_summary(scores[(model, base, task)], scores[(model, candidate, task)])
                    summary["mcnemar_two_sided"] = mcnemar(summary["wrong_to_right"], summary["right_to_wrong"])
                    rows.append({"model": model, "task": task, "baseline": base, "candidate": candidate,
                                 "platform": platform, **summary})
        if platform == "A100" and all((model, arm, t) in scores for arm in arms for t in ("gsm256", "gsm1024")):
            for arm in arms:
                summary = paired_summary(scores[(model, arm, "gsm256")], scores[(model, arm, "gsm1024")])
                summary["mcnemar_two_sided"] = mcnemar(summary["wrong_to_right"], summary["right_to_wrong"])
                rows.append({"model": model, "task": "gsm256->gsm1024", "baseline": arm, "candidate": arm,
                             "platform": platform, **summary})
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("a100_root")
    parser.add_argument("onprem_items")
    parser.add_argument("out", type=Path)
    parser.add_argument("--reuse-l8-d500-gsm1024")
    args = parser.parse_args()
    a100, runs = a100_scores(args.a100_root, args.reuse_l8_d500_gsm1024)
    onprem = {}
    for model, arms in json.loads(Path(args.onprem_items).read_text()).items():
        for arm, tasks in arms.items():
            for task, items in tasks.items():
                onprem[(model, arm, task)] = {key: int(value) for key, value in items.items()}
    scores = {"A100": {f"{m}/{a}/{t}": sum(v.values()) for (m, a, t), v in sorted(a100.items())},
              "on_premise": {f"{m}/{a}/{t}": sum(v.values()) for (m, a, t), v in sorted(onprem.items())}}
    counts = {f"{m}/{a}/{t}": len(v) for (m, a, t), v in sorted({**a100, **onprem}.items())}
    rows = compare(a100, MODELS, ARMS, TASK_ITEMS, "A100") + compare(onprem, MODELS, ARMS, ("mmlu", "arc"), "on premise")
    with args.out.open("x") as stream:
        json.dump({"correct": scores, "items": counts, "comparisons": rows, "a100_runs": runs}, stream, indent=1)
        stream.write("\n")
    for row in rows:
        print(f"{row['model']} {row['task']:<15} {row['candidate']:>4}-{row['baseline']:<4} {row['candidate_correct']:>4}/{row['items']} vs "
              f"{row['baseline_correct']:>4}  {row['difference_pp']:+6.2f} pp [{row['ci95_pp'][0]:+.2f}, {row['ci95_pp'][1]:+.2f}] "
              f"+{row['wrong_to_right']} -{row['right_to_wrong']} p={row['mcnemar_two_sided']:.3g}")


if __name__ == "__main__":
    main()
