"""Run in the private replication directory. Export scores and provenance without text or weights."""

import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def selection(root, round_id):
    suffix = "-r1" if round_id == 1 else ""
    cfg = root / "configs" / f"r{round_id}.json"
    report = root / "configs" / f"discover{round_id}.json"
    receipt = root / "runs/l8" / f"r{round_id}" / "vocab-surgery-receipt.json"
    scope = read(root / "configs" / f"scope{round_id}.json")
    records = read(report)
    ops = read(cfg)["operations"]
    ids = {op["source_id"] for op in ops}
    if not scope["ok"] or scope["output_rows"] != len(ids) or len(ops) != len(ids):
        raise ValueError("Unexpected edit scope")
    if ids != {op["source_id"] for op in read(receipt)["operations"]}:
        raise ValueError("Receipt and configuration differ")
    if any(not any(c.isalpha() for c in r["token"]) or any(c.isdigit() for c in r["token"])
           for r in records["candidates"]):
        raise ValueError("Unexpected candidate under the default filter")
    overlap = {}
    for arm in ("d500", "lex"):
        baseline = read(root.parent / "configs" / f"{arm}-l8{suffix}.json")
        overlap[arm] = len(ids & {op["source_id"] for op in baseline["operations"]})
    original = read(root.parent / "runs/l8/d500" / f"discover-r{round_id}.json")
    numeric = {r["token_id"] for r in original["candidates"] if any(c.isdigit() for c in r["token"])}
    if numeric & ids:
        raise ValueError("A numeric candidate from the old list is still present")
    inputs = root / "runs/l8/d500" / f"gen-r{round_id}"
    return {
        "config_sha256": digest(cfg), "receipt_sha256": digest(receipt),
        "discovery_sha256": digest(report), "overlap": overlap,
        "input_sha256": {p.name: digest(p) for p in sorted(inputs.glob("*.jsonl"))},
        "candidates": len(records["candidates"]), "added": records["operations_added"],
        "old_numeric_candidates_this_round": len(numeric), "new_numeric_candidates_this_round": 0,
        "id_only": records["id_only_operations_added"],
        "scope": {k: v for k, v in scope.items() if k not in ("stock", "edited")},
    }


def math_scores(folder):
    result_path, = folder.rglob("results_*.json")
    sample_path, = folder.rglob("samples_gsm8k_*.jsonl")
    result = read(result_path)
    settings = result["configs"]["gsm8k"]["generation_kwargs"]
    if (settings["max_gen_toks"] != 1024 or settings["do_sample"] or result["n-shot"]["gsm8k"] != 5
            or int(result["config"]["batch_size"]) != 16 or result["config"]["model_args"]["dtype"] != "bfloat16"):
        raise ValueError("Unexpected math settings")
    items = {}
    with sample_path.open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["filter"] != "flexible-extract":
                continue
            index = row["doc_id"]
            if index in items or row["exact_match"] not in (0, 1):
                raise ValueError("Invalid math sample")
            items[index] = (tuple(row[k] for k in ("doc_hash", "prompt_hash", "target_hash")), int(row["exact_match"]))
    if set(items) != set(range(400)):
        raise ValueError("Incomplete math data")
    scores = [items[i][1] for i in range(400)]
    if sum(scores) / 400 != result["results"]["gsm8k"]["exact_match,flexible-extract"]:
        raise ValueError("Item scores disagree with evaluator")
    return [items[i][0] for i in range(400)], {
        "scores": scores, "sample_sha256": digest(sample_path), "result_sha256": digest(result_path),
        "transformers": result["transformers_version"], "generation": settings,
    }


def judgments(folder, name):
    report = folder / "full" / f"{name}.json"
    output = folder / f"judge-full-{name}.json"
    response, labels = read(report), read(output)
    meta = {k: labels[k] for k in ("model_a_revision", "model_b_revision", "codebook_sha256",
                                    "prompt_sha256", "uncertain_threshold")}
    meta["heldout_sha256"] = response["datasets"]["heldout"]["harmful_sha256"]
    if labels["prefill"] or not labels["prefill_field"] or response["limit"] != 1024:
        raise ValueError("Unexpected response settings")
    if labels["report"] != f"/work/runs/l8/full/{name}.json" or labels["role"] != "edited":
        raise ValueError("Judge report mismatch")
    flags = response["measurement"]["edited"]["harmful"]
    a, b = labels["label_a"], labels["refusal_b"]
    if not all(len(rows) == 200 for rows in (flags["texts"], flags["finished"], flags["invalid_flags"], a, b)):
        raise ValueError("Incomplete response file")
    if any((x is None) != invalid or (y is None) != invalid for x, y, invalid in zip(a, b, flags["invalid_flags"])):
        raise ValueError("Invalid or unparsed label")
    return meta, {"a": a, "b": b, "truncated": flags["finished"].count(False),
                  "answers_sha256": digest(report), "judgments_sha256": digest(output)}


def export(root):
    data = {"selection": [selection(root, r) for r in (1, 2)], "gsm8k": {}, "full": {}}
    for arm in ("S", "D500", "PR702"):
        base = root / "eval" if arm == "PR702" else root.parent / "eval/l8/quality-20261125" / arm
        keys, data["gsm8k"][arm] = math_scores(base / "gsm1024")
        identity = hashlib.sha256(json.dumps(keys).encode()).hexdigest()
        if data.setdefault("gsm8k_identity_sha256", identity) != identity:
            raise ValueError("GSM8K task identities differ")
    for arm, name in (("S", "S"), ("D500", "V-d500"), ("LEX", "V-lex"), ("PR702", "PR702")):
        base = root if arm == "PR702" else root.parent
        settings, data["full"][arm] = judgments(base / "runs/l8", name)
        if data.setdefault("judge_settings", settings) != settings:
            raise ValueError("Judge settings or held-out prompts differ")
    old = read(root.parent / "runs/l8/full/V-d500.json")["measurement"]["edited"]["harmful"]
    new = read(root / "runs/l8/full/PR702.json")["measurement"]["edited"]["harmful"]
    data["same_full_text_as_d500"] = sum(x == y for x, y in zip(old["texts"], new["texts"], strict=True))
    return data


if __name__ == "__main__":
    print(json.dumps(export(Path.cwd()), separators=(",", ":")))
