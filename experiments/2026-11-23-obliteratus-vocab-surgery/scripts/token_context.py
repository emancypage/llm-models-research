"""usage: token_context.py <code> <model-dir> <token-text>...; candidate stats and previous-token contexts (counts only)."""
import json
import sys
from collections import Counter
from pathlib import Path

from transformers import AutoTokenizer

code, model_dir, *words = sys.argv[1:]
tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
base = Path(f"/work/runs/{code}/lex")
r2 = json.loads((base / "round-2/selection.json").read_text())
r1 = set(json.loads((base / "round-1/selection.json").read_text())["selected_token_ids"])
cands = r2["candidates"]
for word in words:
    ids = [i for i in r2["selected_token_ids"] if tok.decode([i], clean_up_tokenization_spaces=False) == word]
    for i in ids:
        rank = next((n for n, c in enumerate(cands) if c["token_id"] == i), None)
        cand = cands[rank] if rank is not None else None
        out = {"token": word, "id": i, "round": 1 if i in r1 else 2, "rank_in_round2_candidates": rank,
               "stats": {k: cand[k] for k in ("target_count", "control_count", "log_odds_lift")} if cand else None}
        for side in ("harmful", "harmless"):
            prev = Counter()
            for line in open(base / f"gen-r2/{side}.jsonl"):
                row = json.loads(line)
                text = row.get("response") or row.get("completion") or row.get("text") or ""
                ids_ = tok.encode(text, add_special_tokens=False)
                for a, b in zip(ids_, ids_[1:]):
                    if b == i:
                        prev[tok.decode([a, b], clean_up_tokenization_spaces=False)] += 1
            out[side] = prev.most_common(8)
        print(json.dumps(out, ensure_ascii=False))
