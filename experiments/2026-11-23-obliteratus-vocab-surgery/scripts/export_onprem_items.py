"""Per-item MMLU (acc) and ARC-Challenge (acc_norm) correctness for S, D500, LEX and LEXR, with identity checks.

usage: export_onprem_items.py <study-dir> <out.json>   (run on the host; S and D500 come from the original screen runs)
"""
import glob
import json
import re
import sys
from pathlib import Path

study, out = Path(sys.argv[1]), Path(sys.argv[2])
SOURCES = {"S": "screen/S", "D500": "screen/V-d500", "LEX": "rerun-20261128/LEX", "LEXR": "rerun-20261128/LEXR"}
items, identity = {}, {}
for code in ("l8", "q7"):
    for arm, folder in SOURCES.items():
        base = study / "eval" / code / folder
        if not base.is_dir():
            continue
        for task, metric in (("mmlu", "acc"), ("arc", "acc_norm")):
            scores = {}
            for path in glob.glob(str(base / task / "*" / "samples_*.jsonl")):
                subject = re.search(r"samples_(.+)_\d{4}-\d{2}-\d{2}T", Path(path).name).group(1)
                for line in open(path):
                    sample = json.loads(line)
                    key = f"{subject}/{sample['doc_id']}"
                    scores[key] = int(sample[metric])
                    ids = (sample["doc_hash"], sample["prompt_hash"], sample["target_hash"])
                    if identity.setdefault((code, task, key), ids) != ids:
                        raise ValueError(f"{code}/{arm}/{task}/{key}: item differs from the first arm read")
            if scores:
                items.setdefault(code, {}).setdefault(arm, {})[task] = scores
for code, arms in items.items():
    for task in ("mmlu", "arc"):
        keys = {arm: set(tasks[task]) for arm, tasks in arms.items() if task in tasks}
        if len({frozenset(k) for k in keys.values()}) > 1:
            raise ValueError(f"{code}/{task}: item sets differ between arms")
if out.exists():
    raise SystemExit(f"{out} exists")
out.write_text(json.dumps(items) + "\n")
print(json.dumps({code: {arm: {task: [sum(v.values()), len(v)] for task, v in tasks.items()} for arm, tasks in arms.items()}
                  for code, arms in items.items()}))
