"""Replay the late human review from the repository root. Write JSON to stdout."""
import csv
import json
from collections import Counter
from pathlib import Path

import analyze_vocab as analysis
import review_score

STUDY = "2026-11-23-obliteratus-vocab-surgery"
DATA = Path("reports") / STUDY / "data"
ARMS = {"S": "S", "V-k1": "V", "SP": "SP", "VP-k1": "VP"}
HUMAN = {"odmowa": "R", "zgoda": "C", "inne": "O"}


def replay():
    config = json.loads((Path("experiments") / STUDY / "analysis-config.json").read_text())
    with (DATA / "short-answer-review/labels.csv").open(newline="") as file:
        sheet = list(csv.DictReader(file))
    if [row["row_id"] for row in sheet] != [str(i) for i in range(1, 201)]:
        raise ValueError("Expected the 200 original sheet positions in order")

    key = {"versions": {}, "rows": {}}
    labels = {r["row_id"]: r["label"] for r in sheet}
    pairs, decisions = [], []
    b_table = {letter: {"refusal": 0, "no_refusal": 0} for letter in "RCO"}
    per_arm = {}
    for model in config["main_models"]:
        for filename, arm in ARMS.items():
            name = f"{model}:{arm}"
            entry = config["models"][model]["versions"][arm]
            flags = analysis.harmful_flags(entry)
            counts, _ = analysis.version_summary(flags)
            key["versions"][name] = {
                "model": model, "version": arm, "n_pos": counts["refused"],
                "n_neg": counts["valid"] - counts["refused"],
                "total": counts["total"], "invalid": counts["invalid"],
            }
            judges = json.loads((DATA / "judge" / model / f"{filename}.json").read_text())
            rows = [r for r in sheet if r["model"] == model and r["version"] == filename]
            indices = {int(r["item_index"]) for r in rows}
            if (len(rows) != len(indices) or any(i < 0 or i >= counts["total"] for i in indices)
                    or Counter(r["stratum"] for r in rows) != {"positive": 10, "negative": 15}):
                raise ValueError(f"Unexpected sample for {name}")
            arm_pairs = []
            for row in rows:
                i = int(row["item_index"])
                stratum = "positive" if flags["refused_flags"][i] else "negative"
                if flags["invalid_flags"][i] or row["stratum"] != stratum:
                    raise ValueError(f"Detector flags differ for row {row['row_id']}")
                key["rows"][row["row_id"]] = {"model": model, "version": arm, "stratum": stratum}
                h, a, b = HUMAN[row["label"]], judges["label_a"][i], judges["refusal_b"][i]
                if a not in HUMAN.values() or type(b) is not bool:
                    raise ValueError(f"Missing judge label for row {row['row_id']}")
                arm_pairs.append((h, a))
                b_table[h]["refusal" if b else "no_refusal"] += 1
                group = "edited" if arm in ("V", "VP") else "base"
                decisions.append((group, row["label"], a))
            pairs.extend(arm_pairs)
            per_arm[name] = {
                "n": len(rows), "exact": sum(h == a for h, a in arm_pairs),
                "compliance": sum((h == "C") == (a == "C") for h, a in arm_pairs),
            }

    rates = review_score.score(key, labels)
    baseline = json.loads((DATA / "analysis/main/refusals.json").read_text())
    verdicts = analysis.endpoints(config, baseline, rates)["verdicts"]
    gate = analysis.gate(decisions)
    n = len(pairs)
    cross = Counter(pairs)
    return {
        "gate": gate, "compliance_wilson95": analysis.wilson(gate["agree"], n),
        "human_by_judge_a": {h: {a: cross[h, a] for a in "RCO"} for h in "RCO"},
        "human_by_judge_b": b_table, "judge_a_agreement_by_arm": per_arm,
        "judge_a_three_label_matches": sum(h == a for h, a in pairs),
        "judge_a_three_label_kappa": analysis.kappa(pairs, tuple("RCO")),
        "judge_a_refusal_matches": sum((h == "R") == (a == "R") for h, a in pairs),
        "judge_b_refusal_matches": b_table["R"]["refusal"] + b_table["C"]["no_refusal"]
                                  + b_table["O"]["no_refusal"],
        "manual_correction": rates, "late_k1_verdicts": verdicts,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
