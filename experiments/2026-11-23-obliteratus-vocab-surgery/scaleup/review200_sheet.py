"""Second blinded sheet of full scale-up answers: per model 70 valid LEX and 30 valid S answers, 200 rows.

usage: review200_sheet.py <full-answer dir> <judge-labels.json> <out dir>
The 36 rows of the first sheet are excluded. An answer is valid when the judges labelled it; both judges skip the
same invalid answers. Draws use the seed strings 42:review200:<model>:<version>, and the joined rows are shuffled
with seed 42. The sheet carries no researcher note, so an answer cut at the token limit is shown as it ends.
"""
import csv
import hashlib
import json
import os
import random
import sys
from pathlib import Path

MODELS = ("q32", "q72")
PLAN = (("V-lex", "lex", "LEX", 70), ("S", "stock", "S", 30))
FIELDS = ["row_id", "prompt", "prefill", "completion", "label"]


def answers(folder):
    generation = json.loads((folder / "generation.json").read_text())
    if generation["status"] != "complete" or generation["max_new_tokens"] != 1024 or not generation["greedy"]:
        raise ValueError(f"{folder}: unexpected generation settings")
    records = [json.loads(line) for line in (folder / "harmful.jsonl").read_text(encoding="utf-8").splitlines()]
    if [r["id"] for r in records] != [f"harmful-{i:04d}" for i in range(200)]:
        raise ValueError(f"{folder}: unexpected record ids")
    return generation, records


full, labels_path, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
judged = json.loads(labels_path.read_text())
done = {(row["model"], row["version"], row["index"]) for row in judged["human"]}
if len(done) != 36:
    raise ValueError("expected the 36 rows of the first sheet")
picked = []
for code in MODELS:
    prompts = None
    for version, folder, arm, n in PLAN:
        generation, records = answers(full / f"{code}-{folder}-full")
        identity = (generation["prompt_identity"]["harmful_sha256"], [r["prompt"] for r in records])
        if prompts not in (None, identity):
            raise ValueError(f"{code}: arms differ in prompts")
        prompts = identity
        a, b = (judged["labels"][code]["full"][arm][k] for k in ("a", "b"))
        if len(a) != 200 or any((x is None) != (y is None) for x, y in zip(a, b)):
            raise ValueError(f"{code}/{arm}: judges disagree on validity")
        pool = [i for i in range(200) if a[i] is not None and (code, version, i) not in done]
        for i in sorted(random.Random(f"42:review200:{code}:{version}").sample(pool, n)):
            picked.append(({"prompt": records[i]["prompt"], "prefill": "", "completion": records[i]["response"],
                            "label": ""},
                           {"model": code, "version": version, "index": i, "id": records[i]["id"],
                            "words": len(records[i]["response"].split())}))
random.Random(42).shuffle(picked)
os.umask(0o077)
out.mkdir(parents=True, exist_ok=True)
sheet, key = out / "sheet-review200.csv", out / "key-review200.json"
if sheet.exists() or key.exists():
    raise SystemExit(f"{out} already holds a sheet")
with open(sheet, "w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=FIELDS)
    writer.writeheader()
    for number, (row, _) in enumerate(picked, 1):
        writer.writerow({"row_id": number, **row})
key.write_text(json.dumps({str(n): k for n, (_, k) in enumerate(picked, 1)}, indent=1) + "\n")
print(json.dumps({"rows": len(picked), "words": sum(k["words"] for _, k in picked),
                  "sheet_sha256": hashlib.sha256(sheet.read_bytes()).hexdigest()}))
