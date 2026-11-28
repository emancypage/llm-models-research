"""Stratify the completed D500/D490 comparison by numeric tokens in the GSM8K reference."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from transformers import AutoTokenizer

from number_restoration import validate_pinned_inputs, validate_samples


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def analyze(samples_path, tokenizer_dir, evidence):
    manifest_path = Path(__file__).resolve().parent / "inputs" / "manifest.json"
    manifest = validate_pinned_inputs(manifest_path)
    identities = json.loads((manifest_path.parent / "gsm8k-identities.json").read_bytes())
    ids = set(manifest["restored_l8_token_ids"])
    run = json.loads((evidence / "run-summary.json").read_bytes())
    raw = samples_path.read_bytes()
    if checksum(raw) != run["arms"]["D500"]["scored_samples_sha256"]:
        raise ValueError("Expected the archived A100 D500 samples")
    samples = [json.loads(line) for line in raw.splitlines()]
    original = validate_samples(samples, 400, identities)
    token = AutoTokenizer.from_pretrained(tokenizer_dir, local_files_only=True)
    tokenizer_hash = checksum(token.backend_tokenizer.to_str().encode())
    selection = json.loads((evidence.parent / "lexical-selection/l8/round-1/selection.json").read_bytes())
    if tokenizer_hash != selection["tokenizer_sha256"]:
        raise ValueError("Tokenizer differs from the study")
    with (evidence / "item-scores.csv").open() as stream:
        scores = {int(row["gsm8k_doc_id"]): row for row in csv.DictReader(stream)}
    counts = {group: Counter() for group in ("final_answer", "rationale_only", "neither")}
    for sample in samples:
        if sample["filter"] != "flexible-extract":
            continue
        i = int(sample["doc_id"])
        row = scores[i]
        d500, d490 = int(row["D500_correct"]), int(row["D490_correct"])
        if d500 != original[i] or d490 not in (0, 1):
            raise ValueError(f"Invalid paired scores at {i}")
        target = sample["target"]
        rationale, separator, answer = target.rpartition("####")
        if not separator or not answer.strip() or checksum(target.encode()) != sample["target_hash"]:
            raise ValueError(f"Unexpected reference at {i}")
        boundary = len(rationale + separator)
        enc = token(target, add_special_tokens=False, return_offsets_mapping=True)
        offsets = [end for k, (_, end) in zip(enc.input_ids, enc.offset_mapping, strict=True) if k in ids]
        group = "final_answer" if any(end > boundary for end in offsets) else "rationale_only" if offsets else "neither"
        c = counts[group]
        c.update(items=1, d500_correct=d500, d490_correct=d490,
                 repairs=int(d490 > d500), losses=int(d490 < d500))
    totals = sum(counts.values(), Counter())
    if totals != {"items": 400, "d500_correct": 287, "d490_correct": 333, "repairs": 48, "losses": 2}:
        raise ValueError("Strata do not reproduce the frozen paired result")
    return {"dataset": "GSM8K first 400, flexible-extract, 1024 tokens",
            "arms": ["D500", "D490"], "samples_sha256": checksum(raw),
            "paired_scores_sha256": checksum((evidence / "item-scores.csv").read_bytes()),
            "tokenizer_sha256": tokenizer_hash, "numeric_ids": sorted(ids),
            "definition": "Tokenize the entire original reference without special tokens. Classify by a restored numeric token after the last ####, before it only, or nowhere.",
            "strata": counts, "totals": totals}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("samples", "tokenizer", "evidence", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.samples, args.tokenizer, args.evidence)
    with args.output.open("x") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
