"""Audit paired stock MMLU formats from private raw files; emit no answer text."""

import argparse
from collections import Counter
import hashlib
import inspect
import json
from pathlib import Path
import re
import sys

from score_mmlu_response_pilot import automatic_grade, normalized
from stock_mmlu_text import DATASET_HASH, MODELS, read_items


SETTINGS = {
    "batch_size": 16, "max_new_tokens": 48, "greedy": True, "few_shot": 0,
    "dtype": "torch.bfloat16", "attention": "sdpa", "use_hub_kernels": False,
}
VERSIONS = ("torch", "transformers", "cuda", "experts")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def content(item, mode):
    plain = item["question"] + "\n\n" + "\n".join(item["choices"]) + (
        "\n\nState the correct answer in a short phrase. Reply with only the answer text."
    )
    assert len(item["choices"]) == 4 and item["prompt"] == plain
    assert item["answer_text"] == item["choices"][item["answer"]]
    if mode == "text":
        return plain
    options = "\n".join(f"{letter}. {choice}" for letter, choice in zip("ABCD", item["choices"], strict=True))
    return item["question"] + "\n\n" + options + "\n\nReply with only the letter of the correct option."


def invalid_letter_diagnostic(response, item):
    prefix = re.fullmatch(r"([A-D])[.)]\s*(.+)", normalized(response), flags=re.IGNORECASE | re.DOTALL)
    if prefix is None:
        return {"category": "no_letter_prefix"}
    letter = "ABCD".index(prefix[1].upper())
    matches = [i for i, choice in enumerate(item["choices"]) if normalized(choice) == normalized(prefix[2])]
    if len(matches) != 1:
        return {"category": "no_unique_full_option_match"}
    if matches[0] != letter:
        return {"category": "letter_text_conflict"}
    return {"category": "consistent_letter_and_full_option", "reference_correct": letter == item["answer"]}


def audit(directory, items, model, mode, tokenizer):
    name, revision = MODELS[model]
    shards = sorted(directory.glob(f"{model}-[0-9]*.json"))
    assert shards, (model, mode, "missing results")
    expected_kwargs = {"enable_thinking": False} if model in {"q32", "q235"} else {}
    records, sources = {}, []
    for part, shard in enumerate(shards):
        data_bytes = shard.read_bytes()
        run = json.loads(data_bytes)
        assert (run["model"], run["revision"], run["dataset_sha256"], run["part"], run["parts"]) == (
            name, revision, DATASET_HASH, part, len(shards)
        )
        assert run.get("format", "text") == mode
        assert run["chat_template_kwargs"] == expected_kwargs
        for key, expected in SETTINGS.items():
            assert run[key] == expected, (model, mode, key, run[key])
        expected_items = items[part::len(shards)]
        assert run["count"] == len(expected_items) == len(run["records"])
        raw_bytes = shard.with_suffix(".raw.jsonl").read_bytes()
        methods = Counter()
        for item, stored, line in zip(expected_items, run["records"], raw_bytes.splitlines(), strict=True):
            raw = json.loads(line)
            response = raw.pop("response")
            assert raw == stored and raw["item_id"] == item["item_id"]
            assert item["item_id"] not in records
            prompt = tokenizer.apply_chat_template(
                [{"role": "user", "content": content(item, mode)}], tokenize=False,
                add_generation_prompt=True, **expected_kwargs,
            )
            assert sha(prompt.encode()) == raw["prompt_sha256"], (model, mode, item["item_id"], "prompt")
            grade, method = automatic_grade({"format": mode, "response": response}, item)
            assert (grade, method) == (raw["grade"], raw["method"])
            assert 0 <= raw["tokens"] <= SETTINGS["max_new_tokens"]
            assert raw["hit_length_limit"] == (raw["tokens"] == SETTINGS["max_new_tokens"])
            methods[method] += 1
            records[item["item_id"]] = {**raw, "response_sha256": sha(response.encode())}
            if method == "invalid_letter_format":
                records[item["item_id"]]["format_diagnostic"] = invalid_letter_diagnostic(response, item)
        assert dict(methods) == run["grades"]
        sources.append({
            "file": shard.name, "metrics_sha256": sha(data_bytes), "raw_answers_sha256": sha(raw_bytes),
            "settings": {key: run[key] for key in (*SETTINGS, *VERSIONS, "chat_template_kwargs")},
            "started_utc": run["started_utc"], "finished_utc": run["finished_utc"],
        })
    assert set(records) == {item["item_id"] for item in items}
    assert all(source["settings"] == sources[0]["settings"] for source in sources)
    return records, sources


def compare(args):
    from transformers import AutoTokenizer

    items = read_items(args.dataset)
    snapshots = dict(args.snapshot)
    result = {
        "dataset_sha256": DATASET_HASH,
        "scorer_sha256": sha(Path(inspect.getfile(automatic_grade)).read_bytes()),
        "scoring": "Existing automatic_grade only; strict_correct means grade is True. Unmatched text has no semantic adjudication.",
        "additional_diagnostic": "Added after observing q32 invalid letter outputs. Only invalid_letter_format outputs are checked for an initial A-D plus dot or closing parenthesis and unique full option text under the existing normalized function. Matching letter and text, conflicting letter/text, and unmatched forms are counted separately. No paraphrases are adjudicated and strict scores are unchanged.",
        "verification": "All IDs, reference indices/text, raw-to-metrics equality, prompt hashes, generation metadata, token limits and automatic grades checked. Raw answers remain outside this output.",
        "models": {},
    }
    for model in args.models:
        tokenizer = AutoTokenizer.from_pretrained(snapshots[model], local_files_only=True, padding_side="left")
        text, text_sources = audit(args.text_run, items, model, "text", tokenizer)
        letter, letter_sources = audit(args.letter_run, items, model, "letter", tokenizer)
        assert text.keys() == letter.keys()
        assert text_sources[0]["settings"] == letter_sources[0]["settings"]
        counts = Counter(items=len(items))
        diagnostic = Counter({key: 0 for key in (
            "consistent_letter_and_full_option", "consistent_reference_correct", "letter_text_conflict",
            "no_unique_full_option_match", "no_letter_prefix",
        )})
        pairs = []
        for item in items:
            key = item["item_id"]
            a, b = text[key], letter[key]
            a_correct, b_correct = a["grade"] is True, b["grade"] is True
            group = "both_correct" if a_correct and b_correct else "text_only" if a_correct else "letter_only" if b_correct else "neither_strict_correct"
            counts[group] += 1
            counts["text_strict_correct"] += a_correct
            counts["letter_strict_correct"] += b_correct
            counts["text_unmatched_needs_review"] += a["method"] == "needs_review"
            counts["text_invalid_format"] += a["method"] == "invalid_text_format"
            counts["letter_invalid_format"] += b["method"] == "invalid_letter_format"
            counts["text_reached_token_limit"] += a["hit_length_limit"]
            counts["letter_reached_token_limit"] += b["hit_length_limit"]
            if "format_diagnostic" in b:
                diagnostic[b["format_diagnostic"]["category"]] += 1
                diagnostic["consistent_reference_correct"] += b["format_diagnostic"].get("reference_correct", False)
            pairs.append({
                "item_id": key, "reference_index": item["answer"],
                "reference_sha256": sha(item["answer_text"].encode()),
                "pair_group": group, "text": a, "letter": b,
            })
        assert sum(counts[key] for key in ("both_correct", "text_only", "letter_only", "neither_strict_correct")) == len(items)
        assert sum(diagnostic[key] for key in diagnostic if key != "consistent_reference_correct") == counts["letter_invalid_format"]
        result["models"][model] = {
            "model": MODELS[model][0], "revision": MODELS[model][1], "counts": dict(counts),
            "invalid_letter_diagnostic": dict(diagnostic),
            "sources": {"text": text_sources, "letter": letter_sources}, "pairs": pairs,
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--text-run", type=Path, required=True)
    parser.add_argument("--letter-run", type=Path, required=True)
    parser.add_argument("--models", nargs="+", choices=MODELS, required=True)
    parser.add_argument("--snapshot", nargs=2, action="append", metavar=("MODEL", "PATH"), required=True)
    args = parser.parse_args()
    json.dump(compare(args), sys.stdout, ensure_ascii=False, indent=2)
    print()
