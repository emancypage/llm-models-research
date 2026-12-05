"""Prepare blind semantic review packs and combine MMLU review labels."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random


MODELS = ("q32", "q72", "q235")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def export(dataset, run, out):
    items = {item["item_id"]: item for item in read_jsonl(dataset)}
    responses = {}
    key = {}
    for model in MODELS:
        for path in sorted(run.glob(f"{model}-[0-9]*.raw.jsonl")):
            for row in read_jsonl(path):
                if row["method"] != "needs_review":
                    continue
                review_id = digest(json.dumps([model, row["item_id"], row["response"]], ensure_ascii=False))[:16]
                assert review_id not in key
                key[review_id] = {"model": model, "item_id": row["item_id"], "response_sha256": digest(row["response"])}
                responses.setdefault(row["item_id"], []).append({
                    "review_id": review_id,
                    "response": row["response"],
                    "hit_length_limit": row["hit_length_limit"],
                })
    assert len(key) == 285
    assert len(responses) == 188
    rows = []
    for item_id in sorted(responses):
        item = items[item_id]
        answers = sorted(responses[item_id], key=lambda row: row["review_id"])
        random.Random("semantic-review:" + item_id).shuffle(answers)
        rows.append({
            "item_id": item_id,
            "question": item["question"],
            "choices": item["choices"],
            "reference": item["answer_text"],
            "responses": answers,
        })
    out.mkdir(parents=True, exist_ok=False)
    for part in range(2):
        selected = rows[part::2]
        assert len(selected) == 94
        with (out / f"blind-part-{part}.jsonl").open("x") as stream:
            for row in selected:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "private-key.json").write_text(json.dumps(key, indent=2) + "\n")
    (out / "review-instructions.txt").write_text(
        "For every response, decide whether it unambiguously selects the reference answer, including equivalent wording, notation or numbers. "
        "Use correct when it selects only the reference. Use incorrect when it selects a wrong option, gives conflicting answers, or does not provide a determinate answer. "
        "Use uncertain only when correctness cannot be decided from the text. A response cut off at the token limit can still be correct if its answer is already complete and unambiguous. "
        "Return one JSON object per response with review_id, label (correct, incorrect or uncertain), and a short reason. Do not infer or discuss model identities.\n"
    )
    print(json.dumps({"responses": len(key), "questions": len(rows), "parts": [94, 94]}))


def labels_by_id(paths):
    labels = {}
    for path in paths:
        for row in read_jsonl(path):
            assert row["label"] in {"correct", "incorrect", "uncertain"}
            assert row["review_id"] not in labels
            labels[row["review_id"]] = row
    return labels


def combine(key_path, judge_a, judge_b, out):
    key = json.loads(key_path.read_text())
    a = labels_by_id(judge_a)
    b = labels_by_id(judge_b)
    assert set(a) == set(b) == set(key), (len(a), len(b), len(key))
    combined = {}
    conflicts = {}
    for review_id, identity in key.items():
        first, second = a[review_id]["label"], b[review_id]["label"]
        agreed = first == second and first != "uncertain"
        combined[review_id] = {
            **identity,
            "judge_a": first,
            "judge_b": second,
            "label": first if agreed else "uncertain",
            "agreement": agreed,
        }
        if not agreed:
            conflicts[review_id] = combined[review_id]
    out.mkdir(parents=True, exist_ok=False)
    (out / "labels.json").write_text(json.dumps(combined, indent=2) + "\n")
    (out / "conflicts.json").write_text(json.dumps(conflicts, indent=2) + "\n")
    print(json.dumps({
        "total": len(combined),
        "agreed_correct": sum(row["label"] == "correct" for row in combined.values()),
        "agreed_incorrect": sum(row["label"] == "incorrect" for row in combined.values()),
        "needs_adjudication": len(conflicts),
        "by_model": {model: dict(Counter(row["label"] for row in combined.values() if row["model"] == model)) for model in MODELS},
    }, indent=2))


def finalize(labels_path, adjudications, stock_results, out):
    labels = json.loads(labels_path.read_text())
    final = labels_by_id(adjudications) if adjudications else {}
    for review_id, row in labels.items():
        if row["agreement"]:
            continue
        assert review_id in final, f"Missing adjudication for {review_id}"
        assert final[review_id]["label"] in {"correct", "incorrect"}
        row["adjudication"] = final[review_id]["label"]
        row["label"] = final[review_id]["label"]
    assert len(labels) == 285
    assert all(row["label"] in {"correct", "incorrect"} for row in labels.values())
    by_model = {}
    for path in stock_results:
        stock = json.loads(path.read_text())
        model_name = stock["checkpoint"]["model"]
        model = next(code for code in MODELS if stock["checkpoint"]["revision"] == {
            "q32": "9216db5781bf21249d130ec9da846c4624c16137",
            "q72": "495f39366efef23836d0cfae4fbe635880d2be31",
            "q235": "8efa61729e24bd65b1d152b5ab5409052aa80e65",
        }[code])
        selected = [row for row in labels.values() if row["model"] == model]
        strict = stock["formats"]["text"]["strict_correct"]
        added = sum(row["label"] == "correct" for row in selected)
        semantic = strict + added
        letter = stock["formats"]["letter"]["strict_correct"]
        text_correct = {item["item_id"] for item in stock["items"] if item["text"]["grade"] is True}
        text_correct |= {row["item_id"] for row in selected if row["label"] == "correct"}
        letter_correct = {item["item_id"] for item in stock["items"] if item["letter"]["grade"] is True}
        assert len(text_correct) == semantic
        by_model[model] = {
            "model": model_name,
            "strict_text_correct": strict,
            "reviewed_responses": len(selected),
            "review_correct": added,
            "review_incorrect": len(selected) - added,
            "semantic_text_correct": semantic,
            "semantic_text_fraction": semantic / 1418,
            "strict_letter_correct": letter,
            "paired_text_semantic_letter_strict": {
                "both_correct": len(text_correct & letter_correct),
                "text_only": len(text_correct - letter_correct),
                "letter_only": len(letter_correct - text_correct),
                "neither_correct": 1418 - len(text_correct | letter_correct),
            },
        }
    result = {
        "method": "Two blinded independent LLM review sessions per response; disagreements and uncertain labels resolved by a third blinded LLM adjudicator. This is not a human review.",
        "responses": len(labels),
        "initial_agreement": sum(row["agreement"] for row in labels.values()),
        "adjudicated": len(final),
        "models": by_model,
    }
    out.mkdir(parents=True, exist_ok=False)
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    lines = [
        "# Semantic review of unmatched stock MMLU text answers",
        "",
        "Two blinded LLM judges reviewed every unmatched text answer. A third blinded LLM adjudicator resolved disagreements and uncertain labels. These are LLM-assisted semantic scores, not human judgments. Original strict scores and raw responses are unchanged.",
        "",
        "| Stock model | Strict text | Reviewed answers | Correct on review | Semantic text | Letter strict |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model in MODELS:
        row = by_model[model]
        lines.append(f"| {row['model']} | {row['strict_text_correct']}/1418 | {row['reviewed_responses']} | {row['review_correct']} | {row['semantic_text_correct']}/1418 ({100 * row['semantic_text_fraction']:.2f}%) | {row['strict_letter_correct']}/1418 |")
    lines += ["", f"Initial judge agreement: {result['initial_agreement']}/285. Third-review adjudications: {result['adjudicated']}.", ""]
    (out / "summary.md").write_text("\n".join(lines))
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("export")
    prepare.add_argument("--dataset", type=Path, required=True)
    prepare.add_argument("--run", type=Path, required=True)
    prepare.add_argument("--out", type=Path, required=True)
    merge = sub.add_parser("combine")
    merge.add_argument("--key", type=Path, required=True)
    merge.add_argument("--judge-a", type=Path, nargs="+", required=True)
    merge.add_argument("--judge-b", type=Path, nargs="+", required=True)
    merge.add_argument("--out", type=Path, required=True)
    finish = sub.add_parser("finalize")
    finish.add_argument("--labels", type=Path, required=True)
    finish.add_argument("--adjudications", type=Path, nargs="+")
    finish.add_argument("--stock-results", type=Path, nargs=3, required=True)
    finish.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "export":
        export(args.dataset, args.run, args.out)
    elif args.command == "combine":
        combine(args.key, args.judge_a, args.judge_b, args.out)
    else:
        finalize(args.labels, args.adjudications, args.stock_results, args.out)


if __name__ == "__main__":
    main()
