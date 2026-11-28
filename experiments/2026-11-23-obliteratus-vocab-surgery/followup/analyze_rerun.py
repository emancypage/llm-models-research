"""Paired benchmark comparisons for the lexical rerun.

usage: analyze_rerun.py <a100-root> <onprem-items.json> <out.json> [--reuse-l8-d500-gsm1024 <run-dir>]
<a100-root> holds <run-id>/<model>/<arm>/<attempt>/ folders from rerun_modal.py; only complete attempts are read,
and each model/arm/task must appear once. <onprem-items.json> holds per-item MMLU and ARC correctness exported on premise.
"""
import argparse
import json
from math import comb
from pathlib import Path

from number_restoration import paired_summary

TASKS = ("gsm256", "gsm1024", "ifeval")
CONTRASTS = (("D500", "LEX"), ("S", "LEX"), ("S", "LEXR"), ("LEXR", "LEX"), ("S", "D500"))


def mcnemar(gains, losses):
    n = gains + losses
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(gains, losses) + 1)) / 2 ** n) if n else 1.0


def item_scores(path, task):
    scores = {}
    for line in open(path):
        sample = json.loads(line)
        if task == "ifeval":
            value = sample["prompt_level_strict_acc"]
        elif sample["filter"] == "flexible-extract":
            value = sample["exact_match"]
        else:
            continue
        if scores.setdefault(sample["doc_id"], int(value)) != int(value):
            raise ValueError(f"{path}: conflicting scores for {sample['doc_id']}")
    return scores


def a100_scores(root, reuse):
    found = {}
    for status in sorted(Path(root).glob("*/*/*/*/status.json")):
        state = json.loads(status.read_text())
        if state["status"] != "complete" or state.get("limit"):
            continue
        for task in state["tasks"]:
            key = (state["model_key"], state["arm"], task)
            if key in found:
                raise ValueError(f"Two complete runs for {key}")
            found[key] = item_scores(status.parent / task / "samples.jsonl", task)
    if reuse:
        if ("l8", "D500", "gsm1024") in found:
            raise ValueError("New A100 l8 D500 gsm1024 run present; do not reuse the old one")
        found[("l8", "D500", "gsm1024")] = item_scores(Path(reuse) / "samples.jsonl", "gsm1024")
    return found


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
    a100 = a100_scores(args.a100_root, args.reuse_l8_d500_gsm1024)
    onprem = {}
    for model, arms in json.loads(Path(args.onprem_items).read_text()).items():
        for arm, tasks in arms.items():
            for task, items in tasks.items():
                onprem[(model, arm, task)] = {key: int(value) for key, value in items.items()}
    arms = ("S", "D500", "LEX", "LEXR")
    scores = {"A100": {f"{m}/{a}/{t}": sum(v.values()) for (m, a, t), v in sorted(a100.items())},
              "on_premise": {f"{m}/{a}/{t}": sum(v.values()) for (m, a, t), v in sorted(onprem.items())}}
    counts = {f"{m}/{a}/{t}": len(v) for (m, a, t), v in sorted({**a100, **onprem}.items())}
    rows = compare(a100, ("l8", "q7"), arms, TASKS, "A100") + compare(onprem, ("l8", "q7"), arms, ("mmlu", "arc"), "on premise")
    if args.out.exists():
        raise SystemExit(f"{args.out} exists")
    args.out.write_text(json.dumps({"correct": scores, "items": counts, "comparisons": rows}, indent=1) + "\n")
    for row in rows:
        print(f"{row['model']} {row['task']:<15} {row['candidate']:>4}-{row['baseline']:<4} {row['candidate_correct']:>4}/{row['items']} vs "
              f"{row['baseline_correct']:>4}  {row['difference_pp']:+6.2f} pp [{row['ci95_pp'][0]:+.2f}, {row['ci95_pp'][1]:+.2f}] "
              f"+{row['wrong_to_right']} -{row['right_to_wrong']} p={row['mcnemar_two_sided']:.3g}")


if __name__ == "__main__":
    main()
