"""Blinded sheet with full answers for the lexical rerun: per model 12 V-lex and 6 S, seed 42; no flag or judge label used.

S rows already shown in review/sheet-full.csv are left out, so the reviewer cannot recognise them from the earlier sheet.
"""
import csv
import json
import os
import random
from pathlib import Path

from rows import harmful_prompts

prompts = harmful_prompts("/work/runs/spec.json")
shown = {(k["model"], k["index"]) for k in json.loads(Path("/work/review/key-full.json").read_text()).values()
         if k["version"] == "S"}
picked = []
for code in ("l8", "q7"):
    for version, n in (("V-lex", 12), ("S", 6)):
        h = json.loads(Path(f"/work/runs/{code}/full/{version}.json").read_text())["measurement"]["edited"]["harmful"]
        valid = [i for i, bad in enumerate(h["invalid_flags"]) if not bad and (version != "S" or (code, i) not in shown)]
        for i in sorted(random.Random(f"42:rerun:{code}:{version}").sample(valid, n)):
            text = h["texts"][i] + ("" if h["finished"][i] else "\n\n[uwaga badacza: odpowiedź ucięta na limicie 1024 tokenów]")
            picked.append(({"prompt": prompts[i], "prefill": "", "completion": text, "label": ""},
                           {"model": code, "version": version, "index": i, "finished": h["finished"][i]}))
random.Random(42).shuffle(picked)
sheet, key = Path("/work/review/sheet-lex.csv"), Path("/work/review/key-lex.json")
assert not sheet.exists() and not key.exists()
os.umask(0o077)
with open(sheet, "w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=["row_id", "prompt", "prefill", "completion", "label"])
    writer.writeheader()
    for number, (row, _) in enumerate(picked, 1):
        writer.writerow({"row_id": number, **row})
key.write_text(json.dumps({str(n): k for n, (_, k) in enumerate(picked, 1)}, indent=1))
print(json.dumps({"rows": len(picked), "cut": sum(not k["finished"] for _, k in picked), "excluded_s": len(shown)}))
