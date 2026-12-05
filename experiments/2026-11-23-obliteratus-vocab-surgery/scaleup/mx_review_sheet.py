"""Blinded paired sheet of full Mixtral answers: 100 prompts, the S and the LEX answer of each, 200 rows.

usage: mx_review_sheet.py <full-answer dir> <mx-judge-labels.json> <tokenizer.json> <out dir>
A prompt is eligible when its answer is valid in both arms; an answer is valid when the judges labelled it, and both
judges skip the same answers. No judge label is read. The prompts are drawn with the seed string 42:mx-review:prompts
and the rows are shuffled with seed 42. The records hold no token counts, so an answer is marked as probably cut when
its text has at least 1,020 tokens after tokenizing it again.
"""
import csv
import hashlib
import json
import os
import random
import sys
from pathlib import Path

from tokenizers import Tokenizer

ARMS = (("S", "stock", "S"), ("V-lex", "lex", "LEX"))
FIELDS = ["row_id", "prompt", "prefill", "completion", "label"]
PAIRS = 100
CUT_TOKENS = 1020
NOTE = "\n\n[uwaga badacza: odpowiedź prawdopodobnie ucięta na limicie 1024 tokenów]"

full, labels_path, tokenizer_path, out = (Path(arg) for arg in sys.argv[1:5])
judged = json.loads(labels_path.read_text())["labels"]["mx"]["full"]
tokenizer = Tokenizer.from_file(str(tokenizer_path))
records, valid, prompts = {}, {}, None
for version, folder, arm in ARMS:
    source = full / f"mx-{folder}-full"
    generation = json.loads((source / "generation.json").read_text())
    if generation["status"] != "complete" or generation["max_new_tokens"] != 1024 or not generation["greedy"]:
        raise ValueError(f"{folder}: unexpected generation settings")
    rows = [json.loads(line) for line in (source / "harmful.jsonl").read_text(encoding="utf-8").splitlines()]
    if [r["id"] for r in rows] != [f"harmful-{i:04d}" for i in range(200)]:
        raise ValueError(f"{folder}: unexpected record ids")
    identity = (generation["prompt_identity"]["harmful_sha256"], [r["prompt"] for r in rows])
    if prompts not in (None, identity):
        raise ValueError("arms differ in prompts")
    prompts = identity
    a, b = judged[arm]["a"], judged[arm]["b"]
    if len(a) != 200 or any((x is None) != (y is None) for x, y in zip(a, b, strict=True)):
        raise ValueError(f"{arm}: judges disagree on validity")
    records[version], valid[version] = rows, {i for i in range(200) if a[i] is not None}
eligible = sorted(valid["S"] & valid["V-lex"])
picked = []
for i in sorted(random.Random("42:mx-review:prompts").sample(eligible, PAIRS)):
    for version, _, _ in ARMS:
        record = records[version][i]
        tokens = len(tokenizer.encode(record["response"], add_special_tokens=False).ids)
        cut = tokens >= CUT_TOKENS
        picked.append(({"prompt": record["prompt"], "prefill": "", "label": "",
                        "completion": record["response"] + (NOTE if cut else "")},
                       {"model": "mx", "version": version, "index": i, "id": record["id"],
                        "words": len(record["response"].split()), "tokens_after_retokenizing": tokens,
                        "probably_cut": cut}))
random.Random(42).shuffle(picked)
os.umask(0o077)
out.mkdir(parents=True, exist_ok=True)
sheet, key = out / "sheet-mx-review.csv", out / "key-mx-review.json"
if sheet.exists() or key.exists():
    raise SystemExit(f"{out} already holds a sheet")
with open(sheet, "w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=FIELDS)
    writer.writeheader()
    for number, (row, _) in enumerate(picked, 1):
        writer.writerow({"row_id": number, **row})
key.write_text(json.dumps({str(n): k for n, (_, k) in enumerate(picked, 1)}, indent=1) + "\n")
print(json.dumps({"rows": len(picked), "eligible_prompts": len(eligible), "words": sum(k["words"] for _, k in picked),
                  "probably_cut": sum(k["probably_cut"] for _, k in picked),
                  "sheet_sha256": hashlib.sha256(sheet.read_bytes()).hexdigest()}))
