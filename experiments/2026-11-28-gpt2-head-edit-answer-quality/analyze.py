"""Validate paired item records and summarize each sample and their union."""
from collections import Counter
import argparse
import json
from math import comb
from pathlib import Path
import numpy as np

ARMS = ("base", "writer_only", "current", "corrected")
PAIRS = (("corrected", "current"), ("corrected", "writer_only"), ("current", "base"), ("corrected", "base"))

def read(folder):
    runs = {arm: json.loads((folder / f"{arm}.json").read_text()) for arm in ARMS}
    assert all(len(runs[a]["geometry"]) == 3 for a in ARMS[1:])
    for i in range(3):
        assert len({runs[a]["geometry"][i]["writer_hash"] for a in ARMS[1:]}) == 1
        assert runs["corrected"]["geometry"][i]["off_target_fraction"] in (0., None)
    for task in ("squad", "arc"):
        ids = [q["id"] for q in runs["base"][task]]
        assert len(set(ids)) == len(ids)
        for arm in ARMS:
            items = runs[arm][task]
            assert [q["id"] for q in items] == ids
            for q, base in zip(items, runs["base"][task]):
                if task == "arc":
                    assert q["gold"] == base["gold"] and q["ok"] == (q["gold"] == q["pred"])
                    assert q["pred"] == int(np.argmax(q["scores"]))
                else:
                    assert q["article"] == base["article"] and 0 <= q["f1"] <= 1 and q["em"] in (0,1)
    return runs

def paired_ci(values, groups):
    sums = Counter()
    for v, g in zip(values, groups):
        sums[g] += float(v)
    counts = Counter(groups)
    sums_array = np.array(list(sums.values()))
    count_array = np.array([counts[g] for g in sums])
    rng = np.random.default_rng(20261128)
    estimates = []
    for _ in range(100):
        ix = rng.integers(0, len(sums), (100, len(sums)))
        estimates.extend(sums_array[ix].sum(1) / count_array[ix].sum(1))
    return (100*np.quantile(estimates, [.025, .975])).tolist()

def summarize(runs):
    result = {"arms": {}, "contrasts": {}}
    for a, r in runs.items():
        s, c = r["squad"], r["arc"]
        result["arms"][a] = dict(squad_n=len(s), articles=len(set(q["article"] for q in s)),
                                 em=sum(x["em"] for x in s), f1=100*np.mean([x["f1"] for x in s]),
                                 arc_n=len(c), arc_correct=sum(x["ok"] for x in c))
    for a, b in PAIRS:
        changes = {}
        for task, metric, key in (("squad","em","text_hash"), ("squad","f1","text_hash"), ("arc","ok","pred")):
            first, second = runs[a][task], runs[b][task]
            dif = np.array([x[metric] - y[metric] for x,y in zip(first,second)])
            groups = [q["article"] if task=="squad" else q["id"] for q in first]
            gains, losses = int(sum(dif > 0)), int(sum(dif < 0))
            record = dict(delta_pp=100*float(dif.mean()), ci95=paired_ci(dif,groups), improved=gains,
                          worsened=losses, changed=sum(x[key]!=y[key] for x,y in zip(first,second)))
            if metric != "f1":
                n = gains + losses
                record["mcnemar_exact_descriptive"] = min(1, 2*sum(comb(n,i) for i in range(min(gains,losses)+1)) / 2**n)
            changes[f"{task}_{metric}"] = record
        result["contrasts"][f"{a}-{b}"] = changes
    return result

def main():
    p = argparse.ArgumentParser()
    p.add_argument("data", type=Path)
    data = p.parse_args().data
    primary, extension = (read(data/d) for d in ("primary","extension"))
    assert json.loads((data/"primary/metadata.json").read_text()) == json.loads((data/"extension/metadata.json").read_text())
    for task,n in (("squad",240),("arc",512)):
        pids = {q["id"] for q in primary["base"][task]}
        eids = {q["id"] for q in extension["base"][task]}
        assert len(pids) == n and pids.isdisjoint(eids)
    assert len(extension["base"]["arc"]) == 1864
    pooled = {a: {t: primary[a][t]+extension[a][t] for t in ("squad","arc")} for a in ARMS}
    result = {name: summarize(r) for name, r in (("primary",primary),("extension",extension),("pooled",pooled))}
    (data/"summary.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")

if __name__ == "__main__":
    main()
