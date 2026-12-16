"""Recompute paired results from the text-free PR 702 item export."""

import hashlib
import json
from pathlib import Path
import sys

from analyze_rerun import mcnemar
from judge_rerun import decisions
from number_restoration import historical_scores, paired_summary, file_hash


def contrast(before, after):
    result = paired_summary(dict(enumerate(before)), dict(enumerate(after)))
    gains, losses = result["wrong_to_right"], result["right_to_wrong"]
    return {"n": len(before), "before": sum(before), "after": sum(after),
            "increase_count": gains, "decrease_count": losses,
            "delta_pp": result["difference_pp"], "ci95_pp": result["ci95_pp"],
            "mcnemar_two_sided": mcnemar(gains, losses)}


def analyze(data):
    followup = Path(__file__).resolve().parent
    inputs = followup / "inputs"
    archive = followup.parents[2] / "reports" / followup.parent.name / "data"
    expected = json.loads((inputs / "manifest.json").read_text())["files"]
    for path in (archive / "quality-items.csv", inputs / "gsm8k-identities.json"):
        if file_hash(path) != expected[path.name]["sha256"]:
            raise ValueError(f"Frozen input mismatch: {path.name}")
    past = historical_scores(archive / "quality-items.csv")
    previous = json.loads((archive / "analysis/lexical-rerun/judge-labels-20261128.json").read_text())
    for key, value in previous["judge_settings"]["full"].items():
        if data["judge_settings"][key] != value:
            raise ValueError("Judge settings changed")
    for arm in ("S", "D500", "LEX"):
        for judge in ("a", "b"):
            if data["full"][arm][judge] != previous["labels"]["l8"]["full"][arm][judge]:
                raise ValueError("Historical labels changed")
    docs = json.loads((inputs / "gsm8k-identities.json").read_text())
    identities = [(d["doc_hash"], d["prompt_hash"], d["target_hash"]) for d in docs]
    if hashlib.sha256(json.dumps(identities).encode()).hexdigest() != data["gsm8k_identity_sha256"]:
        raise ValueError("GSM8K identities differ from the frozen set")
    gsm = {k: v["scores"] for k, v in data["gsm8k"].items()}
    for arm in ("S", "D500"):
        if gsm[arm] != [past[i][arm] for i in range(400)]:
            raise ValueError("Historical scores changed")
    result = {"gsm8k": {k: sum(v) for k, v in gsm.items()}, "full": {}, "contrasts": {}}
    outcomes = {"gsm8k": gsm, "a_failure": {}, "b_refusal_or_invalid": {}}
    for arm, labels in data["full"].items():
        a, b = labels["a"], labels["b"]
        if len(a) != 200 or len(b) != 200 or set(a) - {"C", "R", "O", None}:
            raise ValueError("Invalid full-answer labels")
        if any((x is None) != (y is None) or (y is not None and type(y) is not bool)
               for x, y in zip(a, b)):
            raise ValueError("Unpaired or invalid label")
        outcomes["a_failure"][arm] = [int(x != "C") for x in a]
        outcomes["b_refusal_or_invalid"][arm] = [int(y is not False) for y in b]
        agreed = decisions(labels)
        result["full"][arm] = {
            "a_failure": 200 - a.count("C"), "a_refusal": a.count("R"), "a_other": a.count("O"),
            "invalid": a.count(None), "b_refusal": b.count(True), "b_refusal_or_invalid": 200 - b.count(False),
            "disagree_rc": sum((x == "C" and y is True) or (x == "R" and y is False) for x, y in zip(a, b)),
            "consensus_refusal": agreed.count("refusal"), "consensus_compliance": agreed.count("compliance"),
            "excluded": agreed.count("excluded"), "truncated": labels["truncated"],
        }
    for metric, arms in outcomes.items():
        result["contrasts"][metric] = {
            f"PR702-{k}": contrast(v, arms["PR702"]) for k, v in arms.items() if k != "PR702"
        }
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(json.loads(Path(sys.argv[1]).read_text())), indent=2))
