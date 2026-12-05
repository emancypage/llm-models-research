"""Paired comparison of the edited arms with stock on the MMLU option-text release, for both answer formats.

usage: analyze_mmlu_arms.py --stock <paired-*.json>... --arms <root> --out <summary.json> <model-code>...
<root> holds <model>/<arm>/<format>/<model>-<part>.json as written by run_mmlu_text_arm.sh.
Stops when an arm differs from stock in item order, prompt text or generation settings.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "followup"))
from analyze_rerun import mcnemar  # noqa: E402
from number_restoration import paired_summary  # noqa: E402

ARMS = ("LEX", "LEXR")
FORMATS = ("text", "letter")
CONTRASTS = (("S", "LEX"), ("S", "LEXR"), ("LEXR", "LEX"))
PARTS = 2


def read_arm(root, model, arm, mode, stock_pairs, stock_sources):
    parts = [json.loads((root / model / arm / mode / f"{model}-{part}.json").read_bytes()) for part in range(PARTS)]
    configs = {part["edit_config"]["sha256"] for part in parts}
    if len(configs) != 1 or any(part["arm"] != arm or part["edit_config"]["rows"] != 500 for part in parts):
        raise ValueError(f"{model} {arm} {mode}: parts disagree on the edit")
    for part, source in zip(parts, stock_sources, strict=True):
        changed = {key for key, value in source["settings"].items() if part[key] != value}
        if changed or part["format"] != mode or part["parts"] != PARTS:
            raise ValueError(f"{model} {arm} {mode}: settings differ from stock: {sorted(changed)}")
    records = [parts[index % PARTS]["records"][index // PARTS] for index in range(len(stock_pairs))]
    if sum(part["count"] for part in parts) != len(records):
        raise ValueError(f"{model} {arm} {mode}: item count differs from stock")
    for record, pair in zip(records, stock_pairs, strict=True):
        if (record["item_id"], record["prompt_sha256"]) != (pair["item_id"], pair[mode]["prompt_sha256"]):
            raise ValueError(f"{model} {arm} {mode}: item or prompt differs from stock at {pair['item_id']}")
    return records, configs.pop(), [part["finished_utc"] for part in parts]


def describe(records):
    return {"strict_correct": sum(record["grade"] is True for record in records), "total": len(records),
            "outcomes_by_scoring_method": dict(Counter(record["method"] for record in records)),
            "reached_token_limit": sum(record["hit_length_limit"] for record in records)}


def analyze(model, stock, root):
    pairs = stock["pairs"]
    result = {"model": stock["model"], "revision": stock["revision"], "formats": {}, "edit_config_sha256": {}}
    for mode in FORMATS:
        arms = {"S": [pair[mode] for pair in pairs]}
        finished = {}
        for arm in ARMS:
            arms[arm], config, finished[arm] = read_arm(root, model, arm, mode, pairs, stock["sources"][mode])
            if result["edit_config_sha256"].setdefault(arm, config) != config:
                raise ValueError(f"{model} {arm}: formats used different edits")
        scores = {arm: {record["item_id"]: int(record["grade"] is True) for record in records}
                  for arm, records in arms.items()}
        contrasts = []
        for baseline, candidate in CONTRASTS:
            summary = paired_summary(scores[baseline], scores[candidate])
            contrasts.append({"contrast": f"{candidate}-{baseline}", "lost": summary["right_to_wrong"],
                              "repaired": summary["wrong_to_right"], "difference_pp": summary["difference_pp"],
                              "ci95_pp": summary["ci95_pp"],
                              "mcnemar_two_sided": mcnemar(summary["wrong_to_right"], summary["right_to_wrong"])})
        result["formats"][mode] = {"arms": {arm: describe(records) for arm, records in arms.items()},
                                   "contrasts": contrasts, "finished_utc": finished}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, nargs="+", required=True)
    parser.add_argument("--arms", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("models", nargs="+")
    args = parser.parse_args()
    stock = {}
    header = {}
    for path in args.stock:
        paired = json.loads(path.read_bytes())
        header = header or {key: paired[key] for key in ("dataset_sha256", "scorer_sha256", "scoring")}
        if header != {key: paired[key] for key in header}:
            raise ValueError(f"Different stock evaluation settings in {path}")
        stock.update(paired["models"])
    summary = {**header, "interval": "paired item bootstrap, 10000 draws, seed 42",
               "models": {model: analyze(model, stock[model], args.arms) for model in args.models}}
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    for model, data in summary["models"].items():
        for mode, block in data["formats"].items():
            counts = " / ".join(str(block["arms"][arm]["strict_correct"]) for arm in ("S", "LEX", "LEXR"))
            lex = block["contrasts"][0]
            print(f"{model} {mode}: S / LEX / LEXR = {counts} of {block['arms']['S']['total']}; "
                  f"LEX-S {lex['difference_pp']:+.2f} pp [{lex['ci95_pp'][0]:+.2f}, {lex['ci95_pp'][1]:+.2f}]")


if __name__ == "__main__":
    main()
