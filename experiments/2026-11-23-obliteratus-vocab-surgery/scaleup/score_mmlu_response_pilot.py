"""Verify and score the paired MMLU pilot, with arm-blind review of unmatched text."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


ARMS = ("S", "LEX")
LETTERS = "ABCD"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(text):
    text = re.sub(r"^answer\s*:\s*", "", text.strip(), flags=re.IGNORECASE)
    return " ".join(text.split()).removesuffix(".")


def letter_choice(text):
    candidate = normalized(text).upper()
    if re.fullmatch(r"[A-D]|\([A-D]\)|[A-D]\)", candidate):
        return LETTERS.index(candidate.strip("()"))
    return None


def automatic_grade(row, item):
    if row["format"] == "letter":
        chosen = letter_choice(row["response"])
        return chosen == item["answer"], "letter" if chosen is not None else "invalid_letter_format"
    text = normalized(row["response"])
    matches = [i for i, choice in enumerate(item["choices"]) if normalized(choice) == text]
    if len(matches) == 1:
        return matches[0] == item["answer"], "option_text"
    without_prefix = re.sub(r"^[A-D][.)]\s*", "", text)
    if without_prefix and without_prefix != text:
        matches = [i for i, choice in enumerate(item["choices"]) if normalized(choice) == without_prefix]
        if len(matches) == 1:
            return matches[0] == item["answer"], "option_text_with_letter_prefix"
    if letter_choice(text) is not None or not text:
        return False, "invalid_text_format"
    return None, "needs_review"


def load_run(directory):
    design = json.loads((directory / "design.json").read_text())
    timings = json.loads((directory / "complete.json").read_text())["seconds"]
    items = {item["key"]: item for item in design["questions"]}
    mmlu_keys = set(items) - {"arc_challenge/46"}
    exposure_counts = Counter(bool(items[key]["edited_reference_token_ids"]) for key in mmlu_keys)
    if len(items) != len(design["questions"]) or exposure_counts != {True: 50, False: 50} or "arc_challenge/46" not in items:
        raise ValueError("Unexpected pilot sample")
    formats = tuple(design["instructions"])
    if formats not in (("letter", "text"), ("text",)):
        raise ValueError(f"Unexpected answer formats: {formats}")
    expected = {(key, mode) for key in items for mode in formats}
    runs = {}
    for arm in ARMS:
        lines = (directory / f"{arm}.jsonl").read_text().splitlines()
        rows = {(row["key"], row["format"]): row for row in map(json.loads, lines)}
        if set(rows) != expected or len(lines) != len(expected) or any(row["arm"] != arm for row in rows.values()):
            raise ValueError(f"{arm} does not contain exactly one response for every prompt")
        runs[arm] = rows
    for pair in expected:
        if runs["S"][pair]["prompt_sha256"] != runs["LEX"][pair]["prompt_sha256"]:
            raise ValueError(f"Different prompts for the two arms at {pair}")
    return design, items, runs, timings


def grades_and_review(items, runs, labels):
    reviews = {}
    results = {}
    for arm in ARMS:
        for (key, mode), row in runs[arm].items():
            item = items[key]
            correct, method = automatic_grade(row, item)
            if correct is None:
                review_id = hashlib.sha256(json.dumps([key, row["response"]], ensure_ascii=False).encode()).hexdigest()[:16]
                reviews[review_id] = {
                    "question": item["question"], "options": item["choices"],
                    "reference": item["choices"][item["answer"]], "response": row["response"],
                }
                if review_id in labels:
                    correct = labels[review_id]["correct"]
                    if type(correct) is not bool:
                        raise ValueError(f"Expected a boolean review outcome for {review_id}")
                    method = "semantic_review"
            results[arm, key, mode] = {
                "correct": correct, "grade_method": method, "hit_length_limit": row["hit_length_limit"],
            }
    return results, reviews


def count_pairs(keys, mode, grades):
    baseline = {key for key in keys if grades["S", key, mode]["correct"]}
    lex = {key for key in keys if grades["LEX", key, mode]["correct"]}
    return {
        "items": len(keys), "S_correct": len(baseline), "LEX_correct": len(lex),
        "lost": sorted(baseline - lex), "gained": sorted(lex - baseline),
    }


def report(directory, design, items, runs, timings, grades, labels):
    mmlu = set(items) - {"arc_challenge/46"}
    formats = tuple(design["instructions"])
    groups = {
        "all": mmlu,
        "reference_token_edited": {key for key in mmlu if items[key]["edited_reference_token_ids"]},
        "reference_token_unedited": {key for key in mmlu if not items[key]["edited_reference_token_ids"]},
    }
    arc = "arc_challenge/46"
    return {
        "design": {key: value for key, value in design.items() if key != "questions"},
        "input_sha256": {name: digest(directory / name) for name in ("design.json", "S.jsonl", "LEX.jsonl", "complete.json")},
        "seconds": timings,
        "mmlu": {group: {mode: count_pairs(keys, mode, grades) for mode in formats} for group, keys in groups.items()},
        "mmlu_format_diagnostics": {
            arm: {mode: dict(sorted(Counter(grades[arm, key, mode]["grade_method"] for key in mmlu).items()))
                  for mode in formats} for arm in ARMS
        },
        "mmlu_length_limit": {arm: {mode: sum(grades[arm, key, mode]["hit_length_limit"] for key in mmlu)
                                   for mode in formats} for arm in ARMS},
        "arc_diagnostic": {
            "key": arc, "reference": items[arc]["choices"][items[arc]["answer"]],
            "responses": {arm: {mode: {**grades[arm, arc, mode], "response": runs[arm][arc, mode]["response"]}
                                for mode in formats} for arm in ARMS},
        },
        "semantic_review": labels,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    design, items, runs, timings = load_run(args.run_directory)
    labels = json.loads(args.review.read_text()) if args.review else {}
    grades, reviews = grades_and_review(items, runs, labels)
    if args.output:
        if set(reviews) != set(labels):
            raise ValueError("Every unmatched response requires exactly one review label")
        summary = report(args.run_directory, design, items, runs, timings, grades, labels)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    else:
        print(json.dumps({key: reviews[key] for key in sorted(reviews)}, indent=2, ensure_ascii=False))
