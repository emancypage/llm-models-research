"""Word probe counts per model, arm and word pair, with the number of probe tokens that are in each edit list.

usage: analyze_word_probe.py <probe-root> <out.json>
<probe-root> holds items.json and <model>/probe-<arm>.json as written by run_word_probe.sh.
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up"
LISTS = {"q32": "lex-20261203", "q72": "lex-20261203", "mx": "lex-mixtral-20261204"}
MODELS = {"q7": ("S", "LEX"), "q32": ("S", "LEX", "LEXR"), "q72": ("S", "LEX", "LEXR"), "mx": ("S", "LEX", "LEXR")}


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    items = json.loads((root / "items.json").read_bytes())
    lists = {model: json.loads((DATA / folder / f"{model}-lists.json").read_bytes())["arms"] for model, folder in LISTS.items()}
    lists["q7"] = json.loads((HERE.parent / "followup/inputs/rerun-lists.json").read_bytes())["models"]["q7"]["arms"]
    summary = {"models": {}}
    for model, arms in MODELS.items():
        results = {arm: json.loads((root / model / f"probe-{arm}.json").read_bytes()) for arm in arms}
        ids = results["S"]["token_ids"]
        if any(result["token_ids"] != ids or result["items_sha256"] != results["S"]["items_sha256"] for result in results.values()):
            raise ValueError(f"{model}: arms differ in items or token IDs")
        summary["items_sha256"] = results["S"]["items_sha256"]
        pairs = {}
        for pair in dict.fromkeys(item["pair"] for item in items):
            for part in "AB":
                rows = [index for index, item in enumerate(items) if (item["pair"], item["part"]) == (pair, part)]
                cell = {"n": len(rows), "correct": {arm: sum(results[arm]["correct"][index] for index in rows) for arm in arms}}
                for arm in arms[1:]:
                    listed = set(lists[model][arm])
                    cell[f"{arm}_correct_token_in_list"] = sum(ids[index][0] in listed for index in rows)
                    cell[f"{arm}_other_token_in_list"] = sum(ids[index][1] in listed for index in rows)
                pairs.setdefault(pair, {})[part] = cell
        totals = {arm: {part: sum(cells[part]["correct"][arm] for cells in pairs.values()) for part in "AB"} for arm in arms}
        summary["models"][model] = {"correct_of_120": totals, "by_pair": pairs}
        print(model, totals)
    out.write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
