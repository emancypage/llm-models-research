"""Recombine recorded whole-request and standalone outcomes, without model inference."""
import csv
import hashlib
import json
import platform
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "reports" / HERE.name / "data"
CSV = DATA / "replay.csv"
SOURCE = DATA / "source"

AREAS = ("math", "med", "law")
TESTS = ("math", "med", "law", "medcalc", "compound")
MEASURED = ("B4", "S-math", "S-med", "S-law", "M4", "L8", "L14")
RESAMPLES = 10000


def read(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def verdict(low, high):
    if low > 0:
        return "higher"
    if high < 0:
        return "lower"
    return "not distinguished"


def macro(first, second, rng):
    """Difference of the mean area accuracy, resampled within each area."""
    samples = np.zeros(RESAMPLES)
    for a, b in zip(first, second):
        picks = rng.integers(0, len(a), size=(RESAMPLES, len(a)))
        samples += 100 * (a[picks].mean(axis=1) - b[picks].mean(axis=1)) / len(first)
    low, high = np.percentile(samples, [2.5, 97.5])
    point = float(np.mean([100 * (a.mean() - b.mean()) for a, b in zip(first, second)]))
    return {"difference_pp": round(point, 2), "ci95": [round(float(low), 2), round(float(high), 2)],
            "verdict": verdict(low, high)}


POLICIES = ("B4", "M4", "L8", "L14", "all", "bypass_math", "law_only")
ROUTES = {"all": set(AREAS), "bypass_math": {"med", "law"}, "law_only": {"law"}}
PAIRS = ("math-med", "math-law", "med-law")


def pick(policy, row):
    if policy in ROUTES:
        return "S-" + row["route"] if row["route"] in ROUTES[policy] else "B4"
    return policy


def outcome(row, policy, mode):
    arm = pick(policy, row)
    if mode == "off":
        return row[arm]
    value = row["thinking_" + arm]
    if value not in ("y", "u", "n"):
        raise ValueError(f"Missing thinking score for {row['id']}")
    return value == "y" or (mode == "original" and value == "u")


def load():
    core = SOURCE / "items-core.jsonl"
    if hashlib.sha256(core.read_bytes()).hexdigest() != "26a5fb38a17c9ecafd4c9d30864fba0f34593f0f22b9e4737b310db518dbc1fd":
        raise ValueError("Changed original outcomes")
    records = {r["id"]: r for r in read(core)}
    with CSV.open() as handle:
        extra = list(csv.DictReader(handle))
    matched = {r["id"] for r in extra if r["thinking_B4"]}
    checks = json.loads((SOURCE / "checks.json").read_text())
    ids = ("\n".join(sorted(matched)) + "\n").encode()
    if hashlib.sha256(ids).hexdigest() != checks["matched_ids_sha256"]:
        raise ValueError("Changed matched sample")
    if len(extra) != len(records) or {r["id"] for r in extra} != records.keys():
        raise ValueError("Mismatched or duplicate IDs")
    for x in extra:
        row = records[x["id"]]
        row.update(x)
        if row["route"] not in AREAS or outcome(row, "all", "off") != row["SW"]:
            raise ValueError("Inconsistent original route")
        for arm in MEASURED:
            value = row["thinking_" + arm]
            if (value not in ("y", "n", "u") if row["id"] in matched else value != ""):
                raise ValueError("Wrong matched sample")
            if int(row["tokens_" + arm]) <= 0:
                raise ValueError("Invalid token count")
        if row["task"] == "compound":
            tasks = [records[row[k]]["task"] for k in ("first", "second")]
            row["pair"] = row["id"][9:-6]
            if row["pair"] not in PAIRS or sorted(tasks) != sorted(row["pair"].split("-")):
                raise ValueError("Wrong source domains")
        elif row["first"] or row["second"]:
            raise ValueError("Unexpected pair")
    full = {t: [r for r in records.values() if r["task"] == t] for t in TESTS}
    small = {t: [r for r in full[t] if r["id"] in matched] for t in TESTS}
    if [len(full[t]) for t in TESTS] != [1319, 1273, 1300, 1040, 900] or any(len(v) != 300 for v in small.values()):
        raise ValueError("Unexpected task sizes")
    if Counter(r["pair"] for r in full["compound"]) != dict.fromkeys(PAIRS, 300):
        raise ValueError("Unexpected task pairs")
    return records, full, small


def counts(values):
    return {"correct": int(sum(values)), "n": len(values), "pct": round(100 * sum(values) / len(values), 2)}


def whole(tasks, mode):
    results, vectors = {}, {}
    for p in POLICIES:
        by_task = {t: [outcome(r, p, mode) for r in tasks[t]] for t in TESTS}
        results[p] = {t: counts(v) for t, v in by_task.items()}
        vectors[p] = [np.array(by_task[t], dtype=bool) for t in AREAS]
        results[p]["macro_pct"] = round(100 * float(np.mean([v.mean() for v in vectors[p]])), 2)
    comparisons = {}
    for p, q in [("bypass_math", "all"), ("bypass_math", "B4"), ("bypass_math", "M4"),
                 ("bypass_math", "L14"), ("law_only", "B4"), ("law_only", "L14")]:
        a, b = vectors[p], vectors[q]
        diff = macro(a, b, np.random.default_rng(0))
        diff["wins"] = int(sum((x & ~y).sum() for x, y in zip(a, b)))
        diff["losses"] = int(sum((~x & y).sum() for x, y in zip(a, b)))
        comparisons[p + " - " + q] = diff
    return {"policies": results, "comparisons": comparisons}


def clusters(rows):
    linked = defaultdict(set)
    for i, row in enumerate(rows):
        for k in ("first", "second"):
            linked[row[k]].add(i)
    groups, visited = [], set()
    for i in range(len(rows)):
        if i in visited:
            continue
        queue, group = [i], []
        while queue:
            j = queue.pop()
            if j in visited:
                continue
            group.append(j)
            visited.add(j)
            for k in ("first", "second"):
                queue.extend(linked[rows[j][k]] - visited)
        groups.append(group)
    return groups, len(linked)


def paired_groups(a, b, groups):
    delta = np.asarray(a, int) - np.asarray(b, int)
    totals = np.array([delta[g].sum() for g in groups])
    sizes = np.array(list(map(len, groups)))
    rng = np.random.default_rng(0)
    estimates = []
    for _ in range(40):
        ids = rng.integers(len(groups), size=(250, len(groups)))
        estimates.extend(100 * totals[ids].sum(axis=1) / sizes[ids].sum(axis=1))
    return dict(difference_pp=round(100 * float(delta.mean()), 2),
                ci95=np.percentile(estimates, [2.5, 97.5]).round(2).tolist(),
                wins=int(sum(delta > 0)), losses=int(sum(delta < 0)))


def split(records, rows):
    groups, unique = clusters(rows)
    scores, results, comparisons = {}, {}, {}
    for p in POLICIES:
        for method in ("whole", "split"):
            name = method + "_" + p
            flags, tokens = [], 0
            for r in rows:
                calls = [r] if method == "whole" else [records[r["first"]], records[r["second"]]]
                flags.append(all(outcome(x, p, "off") for x in calls))
                tokens += sum(int(x["tokens_" + pick(p, x)]) for x in calls)
            scores[name] = flags
            results[name] = dict(**counts(flags), output_tokens=tokens, mean_output_tokens=round(tokens / len(rows), 2),
                                 by_pair={k: counts([f for f, r in zip(flags, rows) if r["pair"] == k]) for k in PAIRS})
    for left, right in [("split_bypass_math", "split_B4"), ("split_bypass_math", "split_L14"),
                        ("split_bypass_math", "whole_bypass_math"), ("split_bypass_math", "split_all"),
                        ("split_B4", "whole_B4"), ("split_L14", "whole_L14"), ("split_all", "whole_all")]:
        comparisons[left + " - " + right] = paired_groups(scores[left], scores[right], groups)
    return dict(unique_components=unique, clusters=len(groups), max_cluster=max(map(len, groups)),
                policies=results, comparisons=comparisons)


def main():
    records, full, small = load()
    core = whole(full, "off")
    previous = json.loads((SOURCE / "checks.json").read_text())
    for p in ("B4", "M4", "L8", "L14", "all"):
        arm = "SW" if p == "all" else p
        for t in TESTS:
            if core["policies"][p][t]["correct"] != previous["off_correct"][arm][t]:
                raise ValueError("Original result mismatch")
    matched = {mode: whole(small, mode) for mode in ("off", "final", "original")}
    for p in ("B4", "L8", "L14"):
        for t in TESTS:
            if matched["final"]["policies"][p][t]["correct"] != previous["matched_final_correct"][p][t]:
                raise ValueError("Matched controls differ")
    if previous["adapter_dtype"] != "torch.float32":
        raise ValueError("Unexpected adapter precision")
    adapter = previous["training"]["math"]
    size = 4 * adapter["trainable_parameters"]
    if any(v["trainable_parameters"] * 4 != size for v in previous["training"].values()):
        raise ValueError("Adapter counts differ")
    storage = {n: previous["base_tensor_bytes"] + size * n for n in (0, 1, 3, 10, 50, 100, 500)}
    metadata = dict(python=platform.python_version(), numpy=np.__version__, seed=0, draws=10000,
                    input_sha256=hashlib.sha256(CSV.read_bytes()).hexdigest())
    print(json.dumps(dict(metadata=metadata, core=core, matched=matched, paired=split(records, full["compound"]),
                          tensor_payload_bytes=storage), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
