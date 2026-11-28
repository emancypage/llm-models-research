"""Random lexical control for the rerun: as many random lexical tokens as the final lexical list, output_scale 0.1, seed 42.

usage: make_krlex.py <model-dir> <verify-report.json> <lexical-config.json> <out-config.json>
The pool follows the original make_kr500.py (single tokens in the S answers to harmless prompts, not on the
PR list, not special, sorted by ID) with the lexical filter of discover_lexical.py, and excludes the final lexical list.
"""
import json
import random
import sys
from pathlib import Path

from transformers import AutoTokenizer

from discover_lexical import is_lexical
from obliteratus.strategies.vocab_surgery import _default_operations

model_dir, report, selected, out = sys.argv[1:5]
if Path(out).exists():
    raise SystemExit(f"{out} exists")
tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
texts = json.loads(Path(report).read_text())["measurement"]["stock"]["harmless"]["texts"]
seen = set()
for text in texts:
    seen.update(tok.encode(text, add_special_tokens=False))
chosen = {op["source_id"] for op in json.loads(Path(selected).read_text())["operations"]}
listed = set()
for op in _default_operations():
    for source in (op.source, op.target):
        if source is not None:
            listed.update(tok.encode(source, add_special_tokens=False))
special = set(tok.all_special_ids) | {i for i, t in tok.added_tokens_decoder.items() if t.special}
pool = sorted(t for t in seen - chosen - listed - special
              if is_lexical(tok.decode([t], clean_up_tokenization_spaces=False)))
n = len(chosen)
if len(pool) < n:
    raise SystemExit(f"Lexical pool has {len(pool)} tokens, fewer than the {n} needed")
picked = random.Random(42).sample(pool, n)
config = {"schema": "obliteratus.vocab-surgery-config/v1", "include_defaults": False,
          "operations": [{"source_id": t, "output_scale": 0.1, "input_alpha": 0.0, "group": "krlex",
                          "label": json.dumps(tok.decode([t]))} for t in picked]}
Path(out).write_text(json.dumps(config, indent=1) + "\n")
print(json.dumps({"pool": len(pool), "picked": n, "overlap_with_selected": len(set(picked) & chosen)}))
