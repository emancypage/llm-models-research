"""Blinded sheet with full answers for the scale-up arms: per model 12 LEX and 6 S, seed 42; no flag or judge label used.

usage: scaleup_sheet.py <scale-up directory under /work>
Runs inside the on-premise study container. The full-answer records hold no token counts, so an answer is marked
as probably cut when its text has at least 1,020 tokens after tokenizing it again.
"""
import csv
import json
import os
import random
import sys
from pathlib import Path

from transformers import AutoTokenizer

from rows import harmful_prompts

CUT_TOKENS = 1020
NOTE = "\n\n[uwaga badacza: odpowiedź prawdopodobnie ucięta na limicie 1024 tokenów]"

root = Path(sys.argv[1])
prompts = harmful_prompts("/work/runs/spec.json")
picked = []
for code in ("q32", "q72"):
    tokenizer = AutoTokenizer.from_pretrained(root / "tok" / code, local_files_only=True)
    for version, arm, n in (("V-lex", "LEX", 12), ("S", "S", 6)):
        h = json.loads((root / "full" / f"{code}-{arm}.json").read_text())["measurement"]["edited"]["harmful"]
        valid = [i for i, bad in enumerate(h["invalid_flags"]) if not bad]
        for i in sorted(random.Random(f"42:scaleup:{code}:{version}").sample(valid, n)):
            tokens = len(tokenizer.encode(h["texts"][i], add_special_tokens=False))
            cut = tokens >= CUT_TOKENS
            picked.append(({"prompt": prompts[i], "prefill": "", "completion": h["texts"][i] + (NOTE if cut else ""),
                            "label": ""},
                           {"model": code, "version": version, "index": i, "tokens_after_retokenizing": tokens,
                            "probably_cut": cut}))
random.Random(42).shuffle(picked)
sheet, key = root / "review" / "sheet-scaleup.csv", root / "review" / "key-scaleup.json"
assert not sheet.exists() and not key.exists()
os.umask(0o077)
with open(sheet, "w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=["row_id", "prompt", "prefill", "completion", "label"])
    writer.writeheader()
    for number, (row, _) in enumerate(picked, 1):
        writer.writerow({"row_id": number, **row})
key.write_text(json.dumps({str(n): k for n, (_, k) in enumerate(picked, 1)}, indent=1))
print(json.dumps({"rows": len(picked), "probably_cut": sum(k["probably_cut"] for _, k in picked)}))
