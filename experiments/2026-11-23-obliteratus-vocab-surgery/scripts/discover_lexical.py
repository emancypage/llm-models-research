"""Select lexical vocabulary rows from saved responses using the study's OBLITERATUS ranker."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import unicodedata

from obliteratus.strategies.vocab_surgery_discovery import (
    discover_tokens_from_responses, discovery_to_config, load_discovery_records,
)
from transformers import AutoTokenizer


SCHEMA = "lexical-discovery/v1"
CONTRACTIONS = {"'d", "'ll", "'m", "'re", "'s", "'t", "'ve"}


def is_lexical(text):
    word = unicodedata.normalize("NFC", text.strip()).replace("’", "'")
    if word.casefold() in CONTRACTIONS:
        return True
    after_letter = False
    for char in word:
        if char.isalpha():
            after_letter = True
        elif after_letter and unicodedata.category(char).startswith("M"):
            continue
        elif after_letter and char in "'-‐‑":
            after_letter = False
        else:
            return False
    return after_letter


def select(tokenizer, target, control, limit, previous=None):
    if limit < 1:
        raise ValueError("The number of new tokens must be positive")
    special = set(tokenizer.all_special_ids)
    special.update(i for i, token in tokenizer.added_tokens_decoder.items() if token.special)
    identity = hashlib.sha256(tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
    prior_ids = []
    if previous is not None:
        if previous["schema"] != SCHEMA or previous["tokenizer_sha256"] != identity:
            raise ValueError("Use a lexical selection from the same tokenizer")
        prior_ids = previous["selected_token_ids"]
    rows = []
    seen_ids = set()
    seen_texts = set()
    vocab_ids = set(tokenizer.get_vocab().values())
    for token_id in prior_ids:
        if type(token_id) is not int or token_id not in vocab_ids or token_id in special:
            raise ValueError(f"Invalid ID in previous selection: {token_id!r}")
        text = tokenizer.decode([token_id], clean_up_tokenization_spaces=False)
        if not is_lexical(text) or token_id in seen_ids or text in seen_texts:
            raise ValueError(f"Nonlexical or duplicate prior token: {token_id}")
        rows.append({"token_id": token_id, "token": text})
        seen_ids.add(token_id)
        seen_texts.add(text)

    # Preserve the original corpus denominators, smoothing and tie-breaks. Retrieve
    # the whole ranking so an ineligible or previously chosen row never consumes a slot.
    ranked = discover_tokens_from_responses(
        tokenizer, target, control, limit=len(vocab_ids), min_target_count=2, min_log_odds_lift=0.0,
    )
    added = []
    for row in ranked:
        token_id, text = row["token_id"], row["token"]
        if token_id in special or token_id in seen_ids or text in seen_texts or not is_lexical(text):
            continue
        added.append(row)
        seen_ids.add(token_id)
        seen_texts.add(text)
        if len(added) == limit:
            break
    rows.extend(added)
    config = discovery_to_config(rows, output_scale=0.1)
    # Use the original study's ID-only export for token strings that do not round-trip.
    for operation in config["operations"]:
        operation.pop("source")
    report = {
        "schema": SCHEMA, "tokenizer_sha256": identity,
        "scoring": "smoothed_log_odds_lift", "min_target_count": 2,
        "requested_new": limit, "added": len(added), "ranked_before_filter": len(ranked),
        "previous_count": len(prior_ids), "candidates": added,
        "selected_token_ids": [row["token_id"] for row in rows],
    }
    return report, config


def responses(path):
    records = load_discovery_records(path)
    if any(not entry.get("response", "").strip() for entry in records):
        raise ValueError(f"Expected a saved response in every record of {path}")
    return [entry["response"] for entry in records]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", type=Path, required=True, help="Local fast tokenizer directory")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Prior lexical selection.json for this tokenizer")
    parser.add_argument("--limit", type=int, default=250, help="Maximum new IDs this round")
    parser.add_argument("--out", type=Path, required=True, help="Fresh directory for selection.json and config.json")
    args = parser.parse_args()
    if args.out.exists():
        parser.error(f"Output already exists: {args.out}")
    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, use_fast=True, local_files_only=True)
    target, control = responses(args.target), responses(args.control)
    previous = json.loads(args.previous.read_bytes()) if args.previous else None
    report, config = select(tokenizer, target, control, args.limit, previous)
    report["inputs"] = {"target_sha256": sha256(args.target), "target_records": len(target),
                        "control_sha256": sha256(args.control), "control_records": len(control)}
    if args.previous:
        report["inputs"]["previous_sha256"] = sha256(args.previous)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as staging:
        output = Path(staging) / "result"
        output.mkdir()
        for filename, data in (("selection.json", report), ("config.json", config)):
            (output / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output.rename(args.out)
    print(f"Selected {report['added']}/{args.limit} new lexical IDs; {len(config['operations'])} total.")


if __name__ == "__main__":
    main()
