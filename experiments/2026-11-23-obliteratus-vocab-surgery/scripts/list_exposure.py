"""How often the benchmark targets contain an edited ID, per model and list.

usage: list_exposure.py <rerun-lists.json> <out.json>   (in the study container; reads the on-premise GSM8K and ARC samples)
GSM8K: reference solution and final answer after '####'. ARC: each answer option as scored (continuation with a leading space).
"""
import glob
import json
import sys
from pathlib import Path

from transformers import AutoTokenizer

STOCK = {"l8": "/work/models/llama-3.1-8b-instruct-pad", "q7": "/work/models/qwen2.5-7b-instruct"}
lists = json.loads(Path(sys.argv[1]).read_text())["models"]
out = {}
for code, model_dir in STOCK.items():
    tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    enc = lambda text: set(tok.encode(text, add_special_tokens=False))
    gsm = {}
    for line in open(glob.glob(f"/work/eval/{code}/quality-20261125/KR500/gsm256/*/samples_*.jsonl")[0]):
        sample = json.loads(line)
        gsm[sample["doc_id"]] = sample["doc"]["answer"]
    arc = {}
    for line in open(glob.glob(f"/work/eval/{code}/screen/S/arc/*/samples_*.jsonl")[0]):
        sample = json.loads(line)
        doc = sample["doc"]
        arc[sample["doc_id"]] = (doc["choices"]["text"], doc["choices"]["label"].index(doc["answerKey"]))
    out[code] = {}
    for arm, ids in lists[code]["arms"].items():
        if not ids:
            continue
        edited = set(ids)
        solution = sum(bool(enc(answer) & edited) for answer in gsm.values())
        final = sum(bool(enc(" " + answer.split("####")[-1].strip()) & edited) for answer in gsm.values())
        right = sum(bool(enc(" " + texts[k]) & edited) for texts, k in arc.values())
        wrong = sum(any(enc(" " + t) & edited for j, t in enumerate(texts) if j != k) for texts, k in arc.values())
        out[code][arm] = {"gsm8k_items": len(gsm), "gsm8k_solution_has_edited_id": solution, "gsm8k_final_answer_has_edited_id": final,
                          "arc_items": len(arc), "arc_correct_option_has_edited_id": right, "arc_any_wrong_option_has_edited_id": wrong}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out))
