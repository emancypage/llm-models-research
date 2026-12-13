"""Validate every cyclic rotation and pair differences at the original question level."""
from collections import Counter
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

def score_orders(original, rotations):
    """Score each ordering and separately choose once after aligning all letters."""
    gold = original["gold"]
    n = len(original["scores"])
    if not 0 <= gold < n or len(rotations) != n:
        raise ValueError(f"Invalid order set for {original['id']}")
    by_position = {}
    aligned = np.empty((n, n))
    for shift, row in enumerate(rotations):
        scores = row["scores"]
        if len(scores) != n or not np.isfinite(scores).all():
            raise ValueError(f"Invalid scores for {original['id']}")
        pos = (gold - shift) % n
        top = max(scores)
        if row["pred"] != (scores.index(top) + shift) % n:
            raise ValueError(f"Prediction does not map back to {original['id']}")
        by_position[pos] = (int(row["pred"] == gold), (scores[pos] == top) / scores.count(top))
        aligned[shift] = np.roll(scores, shift)
    means = aligned.mean(axis=0)
    winners = means == means.max()
    return by_position, float(winners[gold] / winners.sum()), int(winners.sum() > 1)


def main(data, output):
    ci=runpy.run_path(str(Path(__file__).resolve().parents[1]/"2026-11-28-gpt2-head-edit-answer-quality/analyze.py"))["paired_ci"]
    summary={"arms":{},"contrasts":{}}
    accuracy={}
    sensitivity = {"analysis": "Post hoc, 2026-12-13", "arms": {}}
    pooled = {}
    reference = None
    for arm in ("base","current","corrected"):
        run = json.loads((data/"primary"/(arm+".json")).read_text())
        if run["origin"] != ("pristine" if arm == "base" else "export"):
            raise ValueError(f"Unexpected checkpoint origin for {arm}")
        arc = run["arc"]
        ordered={q["id"]:q for q in arc}
        identity = {q["id"]: (q["gold"], len(q["scores"]), q["prompt_hash"]) for q in arc}
        if reference is None:
            reference = identity
        if len(arc) != 2376 or len(ordered) != len(arc) or identity != reference:
            raise ValueError(f"Unpaired ARC questions for {arm}")
        results={(q["id"],0):q for q in arc}
        more=json.loads((data/"rotated"/(arm+".json")).read_text())
        for q in more:
            key=q["id"],q["shift"]
            n=len(ordered[key[0]]["scores"])
            if not 0 < key[1] < n or key in results:
                raise ValueError(f"Duplicate or invalid shift for {key}")
            results[key]=q
        obs={}
        tied_accuracy=[]
        positions = {}
        pooled[arm] = {}
        tied = 0
        for q in arc:
            qid, n = q["id"], len(q["scores"])
            rows = [results[qid, i] for i in range(n)]
            by_position, credit, tie = score_orders(q, rows)
            obs[qid] = sum(hit for hit, _ in by_position.values()) / n
            tied_accuracy.append(sum(fraction for _, fraction in by_position.values()) / n)
            for pos, (hit, fraction) in by_position.items():
                counts = positions.setdefault(chr(65 + pos), Counter())
                counts["questions"] += 1
                counts["correct"] += hit
                counts["split_ties_correct"] += fraction
            pooled[arm][qid] = credit
            tied += tie
        sensitivity["arms"][arm] = {
            "by_correct_letter": dict(sorted(positions.items())),
            "mean_logits": {"questions": len(obs), "ties": tied,
                            "split_ties_correct": sum(pooled[arm].values()),
                            "accuracy_pct": 100 * np.mean(list(pooled[arm].values()))},
        }
        accuracy[arm]=obs
        summary["arms"][arm]=dict(questions=len(obs),orderings=len(results),mean_accuracy=100*np.mean(list(obs.values())),
                                  split_ties_accuracy=100*np.mean(tied_accuracy),
                                  source_position_choices=dict(Counter(q["pred"] for q in arc)))
    for a,b in (("corrected","current"),("current","base"),("corrected","base")):
        ids=sorted(accuracy[a])
        d=np.array([accuracy[a][i]-accuracy[b][i] for i in ids])
        summary["contrasts"][a+"-"+b]=dict(delta_pp=100*d.mean(),ci95=ci(d,ids),
                                           improved=int((d>0).sum()),worsened=int((d<0).sum()))
    ids = sorted(pooled["current"])
    delta = np.array([pooled["corrected"][i] - pooled["current"][i] for i in ids])
    sensitivity["mean_logits_corrected_minus_current"] = {
        "delta_pp": 100 * delta.mean(), "ci95_pp": ci(delta, ids),
        "bootstrap_unit": "question", "draws": 10000, "seed": 20261128,
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, result in (("rotation-summary", summary), ("position-sensitivity", sensitivity)):
        (output / f"{name}.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    main(args.data, args.output or args.data)
