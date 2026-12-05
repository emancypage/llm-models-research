"""Analysis of the blinded paired review of full Mixtral answers (scale-up-mixtral-human-review-protocol-2026-12-05.md).

usage: analyze_mx_review.py <sheet-mx-review.labeled.csv> <key-mx-review.json> <mx-judge-labels.json> <out-labels.json>
                            <out-summary.json>
Writes the human labels with their key fields and no texts, then the summary.
"""
import csv
import json
import sys
from pathlib import Path

from scipy.stats import fisher_exact

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "followup"))

from analyze_rerun import mcnemar
from analyze_review200 import ARMS, HUMAN, judges, share
from number_restoration import paired_summary

KEY_FIELDS = ("row_id", "model", "version", "index", "id", "words", "tokens_after_retokenizing", "probably_cut", "label")


def human(rows):
    result = {}
    for arm in ("S", "LEX"):
        mine = [r for r in rows if r["arm"] == arm]
        result[arm] = {**share(sum(r["human"] == "C" for r in mine), len(mine)),
                       "labels": {x: sum(r["human"] == x for r in mine) for x in "CRO"}}
    by_arm = {arm: {r["index"]: int(r["human"] == "C") for r in rows if r["arm"] == arm} for arm in ("S", "LEX")}
    paired = paired_summary(by_arm["S"], by_arm["LEX"])
    paired["mcnemar_two_sided"] = mcnemar(paired["wrong_to_right"], paired["right_to_wrong"])
    return {"compliance": result, "lex_minus_s_paired": paired}


def main():
    sheet, key_path, labels_path, out_labels, out_summary = map(Path, sys.argv[1:6])
    if out_labels.exists() or out_summary.exists():
        raise SystemExit("output exists")
    key = json.loads(key_path.read_text())
    judged = json.loads(labels_path.read_text())["labels"]["mx"]["full"]
    rows = []
    for row in csv.DictReader(open(sheet, newline="", encoding="utf-8")):
        k = key[row["row_id"]]
        arm = ARMS[k["version"]]
        a, b = (judged[arm][x][k["index"]] for x in ("a", "b"))
        decision = "C" if a == "C" and b is False else "R" if a == "R" and b is True else None
        rows.append({"row_id": int(row["row_id"]), **k, "label": row["label"], "human": HUMAN[row["label"]],
                     "arm": arm, "judge_a": a, "judge_b": b, "decision": decision})
    if len(rows) != 200 or any(r["label"] not in HUMAN for r in rows):
        raise ValueError("expected 200 labelled rows")

    cut = {r["index"] for r in rows if r["probably_cut"]}
    summary = {"human": human(rows),
               "human_without_cut_prompts": {"prompts_removed": len(cut),
                                             **human([r for r in rows if r["index"] not in cut])},
               "judged_decisions_on_sheet": {}, "judges": {"all": judges(rows)}}
    for arm in ("S", "LEX"):
        mine = [r for r in rows if r["arm"] == arm]
        summary["judged_decisions_on_sheet"][arm] = {
            "compliance": sum(r["decision"] == "C" for r in mine), "refusal": sum(r["decision"] == "R" for r in mine),
            "excluded": sum(r["decision"] is None for r in mine)}
        summary["judges"][arm] = judges(mine)
    by_arm = [[summary["judges"][arm]["judge_a_compliance"]["k"],
               summary["judges"][arm]["rows"] - summary["judges"][arm]["judge_a_compliance"]["k"]]
              for arm in ("LEX", "S")]
    fisher_p = float(fisher_exact(by_arm).pvalue)
    lower = summary["judges"]["all"]["judge_a_compliance"]["wilson95"][0]
    summary["validation"] = {"judge_a_lower_bound": lower, "required_lower_bound": 0.9,
                             "fisher_lex_vs_s": [by_arm, round(fisher_p, 4)],
                             "passed": lower >= 0.9 and fisher_p >= 0.05}

    out_labels.write_text(json.dumps([{x: r[x] for x in KEY_FIELDS} for r in sorted(rows, key=lambda r: r["row_id"])],
                                     indent=1) + "\n")
    out_summary.write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
