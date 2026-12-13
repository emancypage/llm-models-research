"""Re-score the original continuations with the SQuAD v1.1 reference evaluator."""
import argparse
import hashlib
import json
from math import isclose
from pathlib import Path
import runpy

import pyarrow.parquet as pq

def main():
    parser = argparse.ArgumentParser()
    for arg in ("data", "raw", "squad", "arc", "scorer"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    assert hashlib.sha256(args.scorer.read_bytes()).hexdigest() == "f5a673dbbd173e29e9ea38f1b2091d883583b77b3a4c17144b223fb0f2f9bd09"
    ref = runpy.run_path(str(args.scorer))
    gold = {q["id"]: [a["text"] for a in q["answers"]] for t in json.loads(args.squad.read_text())["data"]
            for p in t["paragraphs"] for q in p["qas"]}
    arc_gold = {q["id"]: q["choices"]["label"].index(q["answerKey"]) for q in pq.read_table(args.arc).to_pylist()}
    for arm in ("base", "writer_only", "current", "corrected"):
        result = json.loads((args.data/(arm+".json")).read_text())
        raw = [json.loads(x) for x in (args.raw/f"raw-{arm}.jsonl").read_text().splitlines()]
        assert len(raw) == len(result["squad"])
        for item, expected in zip(raw, result["squad"]):
            key = item["id"]
            answer = item["continuation"].partition("\n")[0].strip()
            assert key == expected["id"] and item["gold"] == gold[key]
            assert hashlib.sha256(answer.encode()).hexdigest() == expected["text_hash"]
            em = max(ref["exact_match_score"](answer, g) for g in gold[key])
            f1 = max(ref["f1_score"](answer, g) for g in gold[key])
            assert em == expected["em"] and isclose(f1, expected["f1"], abs_tol=1e-12)
        for item in result["arc"]:
            assert item["gold"] == arc_gold[item["id"]]
            best = max(range(len(item["scores"])), key=item["scores"].__getitem__)
            assert best == item["pred"] and item["ok"] == (best == item["gold"])
        print(arm, len(raw), len(result["arc"]), "verified")

if __name__ == "__main__":
    main()
