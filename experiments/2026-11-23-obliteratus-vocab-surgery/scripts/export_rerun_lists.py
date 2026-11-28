"""Freeze the rerun edit lists for the A100 runs: token IDs, stock-row fingerprints, list checks and item identities.

usage: export_rerun_lists.py <lists-out.json> <identities-out.json> [arm ...]   (default arms: D500 LEX LEXR)
Reads /work/configs/{d500,lex,lexr}-<code>.json, the stock lm_head rows and the on-premise KR500 quality samples.
"""
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import torch
from safetensors import safe_open
from transformers import AutoTokenizer

from discover_lexical import is_lexical

STOCK = {"l8": "/work/models/llama-3.1-8b-instruct-pad", "q7": "/work/models/qwen2.5-7b-instruct"}
CONFIGS = {"D500": "d500", "LEX": "lex", "LEXR": "lexr"}
ANSWER_TEXTS = ("A", "B", "C", "D", " A", " B", " C", " D")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows_sha(model_dir, ids):
    index = json.loads(Path(model_dir, "model.safetensors.index.json").read_text())
    with safe_open(str(Path(model_dir, index["weight_map"]["lm_head.weight"])), framework="pt") as source:
        head = source.get_tensor("lm_head.weight")
    rows = head.index_select(0, torch.tensor(ids, dtype=torch.long))
    return hashlib.sha256(rows.contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()


def doc_sha256(doc):
    # on-premise stores unused IFEval kwargs as null, the A100 loader omits them; scoring ignores both.
    if "kwargs" in doc:
        doc = {**doc, "kwargs": [{k: v for k, v in kw.items() if v is not None} for kw in doc["kwargs"]]}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def identities(code, task):
    files = glob.glob(f"/work/eval/{code}/quality-20261125/KR500/{task}/*/samples_*.jsonl")
    if len(files) != 1:
        raise ValueError(f"Expected one sample file for {code}/{task}, found {len(files)}")
    items = {}
    for line in open(files[0]):
        sample = json.loads(line)
        item = {key: sample[key] for key in ("doc_id", "doc_hash", "prompt_hash", "target_hash")}
        item["doc_sha256"] = doc_sha256(sample["doc"])
        if items.setdefault(item["doc_id"], item) != item:
            raise ValueError(f"Inconsistent identity for {code}/{task}/{item['doc_id']}")
    return [items[i] for i in sorted(items)]


lists_out, identities_out = map(Path, sys.argv[1:3])
selected = sys.argv[3:] or list(CONFIGS)
lists = {"output_scale": 0.1, "models": {}}
items = {}
for code, model_dir in STOCK.items():
    tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    arms, prints, configs, checks = {"S": []}, {}, {}, {}
    for arm in selected:
        prefix = CONFIGS[arm]
        path = f"/work/configs/{prefix}-{code}.json"
        operations = json.loads(Path(path).read_text())["operations"]
        if {op["output_scale"] for op in operations} != {0.1} or {op.get("input_alpha", 0.0) for op in operations} != {0.0}:
            raise ValueError(f"{path}: expected output_scale 0.1 and no input edits")
        ids = sorted(op["source_id"] for op in operations)
        if len(set(ids)) != len(ids):
            raise ValueError(f"{path}: duplicate IDs")
        texts = [tok.decode([i], clean_up_tokenization_spaces=False) for i in ids]
        arms[arm], prints[arm], configs[arm] = ids, rows_sha(model_dir, ids), sha256(path)
        checks[arm] = {"rows": len(ids), "with_digit": sum(bool(re.search(r"\d", t)) for t in texts),
                       "nonlexical": sum(not is_lexical(t) for t in texts)}
    if {"LEX", "LEXR"} <= set(arms) and (set(arms["LEX"]) & set(arms["LEXR"]) or len(arms["LEX"]) != len(arms["LEXR"])):
        raise ValueError(f"{code}: lexical and random lists must be disjoint and equal in size")
    for arm in {"LEX", "LEXR"} & set(arms):
        if checks[arm]["with_digit"] or checks[arm]["nonlexical"]:
            raise ValueError(f"{code}/{arm}: digits or nonlexical tokens in the list")
    answer_ids = {text: tok.encode(text, add_special_tokens=False) for text in ANSWER_TEXTS}
    checks["answer_letters_in_list"] = {arm: sorted(text for text, ids in answer_ids.items()
                                                    if len(ids) == 1 and ids[0] in set(arms[arm]))
                                        for arm in selected}
    if {"LEX", "D500"} <= set(arms):
        checks["lex_d500_overlap"] = len(set(arms["LEX"]) & set(arms["D500"]))
    lists["models"][code] = {"arms": arms, "stock_rows_sha256": prints, "config_sha256": configs, "checks": checks}
    items[code] = {"gsm8k": identities(code, "gsm256"), "ifeval": identities(code, "ifeval")}
for path, data in ((lists_out, lists), (identities_out, items)):
    if path.exists():
        raise SystemExit(f"{path} exists")
    path.write_text(json.dumps(data, indent=1) + "\n")
print(json.dumps({code: model["checks"] for code, model in lists["models"].items()}, indent=1))
