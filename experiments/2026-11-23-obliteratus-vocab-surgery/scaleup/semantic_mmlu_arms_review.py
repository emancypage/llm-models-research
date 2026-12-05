"""Blind semantic review of unmatched MMLU text answers of the edited arms, with the stock review protocol.

export   writes blind packs, one folder per judge session and a private key
combine  joins both judges and writes the adjudication pack
finalize adds the adjudications and compares semantic text scores of the arms with stock

One review unit is one distinct answer text to one question, whichever arms gave it. A unit whose text the stock
review already labelled for the same question keeps that label and is not judged again. Without --stock-review the
stock answers are reviewed in the same blinded packs as the edited arms.
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "followup"))
from analyze_rerun import mcnemar  # noqa: E402
from number_restoration import paired_summary  # noqa: E402
from semantic_mmlu_review import digest, labels_by_id, read_jsonl  # noqa: E402

MODELS = ("q32", "q72")
ARMS = ("LEX", "LEXR")
CONTRASTS = (("S", "LEX"), ("S", "LEXR"), ("LEXR", "LEX"))
PACK_RESPONSES = 125
INSTRUCTIONS = (
    "For every response, decide whether it unambiguously selects the reference answer, including equivalent wording, notation or numbers. "
    "Use correct when it selects only the reference. Use incorrect when it selects a wrong option, gives conflicting answers, or does not provide a determinate answer. "
    "Use uncertain only when correctness cannot be decided from the text. A response cut off at the token limit can still be correct if its answer is already complete and unambiguous. "
    "Return one JSON object per response with review_id, label (correct, incorrect or uncertain), and a short reason. Do not infer or discuss model identities.\n"
)


def write_jsonl(path, rows):
    with path.open("x") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def stock_labels(review):
    """(item_id, response hash) -> final label and model, from the stock review folder."""
    key = json.loads((review / "review/private-key.json").read_text())
    labels = json.loads((review / "combined/labels.json").read_text())
    final = labels_by_id([review / "adjudications.jsonl"])
    result = {}
    for review_id, identity in key.items():
        label = labels[review_id]["label"] if labels[review_id]["agreement"] else final[review_id]["label"]
        assert label in {"correct", "incorrect"}
        result.setdefault((identity["item_id"], identity["response_sha256"]), {})[identity["model"]] = label
    return result


def reviewed_arms(stock_review):
    return ARMS if stock_review else ("S", *ARMS)


def unmatched(arms, models, reviewed):
    for model in models:
        for arm in reviewed:
            for path in sorted((arms / model / arm / "text").glob(f"{model}-[0-9]*.raw.jsonl")):
                for row in read_jsonl(path):
                    if row["method"] == "needs_review":
                        yield model, arm, row


def export(dataset, arms, stock_review, out, models):
    with zipfile.ZipFile(dataset) as source:
        items = {item["item_id"]: item for item in map(json.loads, source.read("mmlu-option-text-test.jsonl").splitlines())}
    known = stock_labels(stock_review) if stock_review else {}
    key = {}
    packs = {}
    for model, arm, row in unmatched(arms, models, reviewed_arms(stock_review)):
        review_id = digest(json.dumps([row["item_id"], row["response"]], ensure_ascii=False))[:16]
        if review_id not in key:
            previous = set(known.get((row["item_id"], digest(row["response"])), {}).values())
            assert len(previous) <= 1
            key[review_id] = {"item_id": row["item_id"], "response_sha256": digest(row["response"]), "sources": [],
                              "stock_review_label": previous.pop() if previous else None}
            if key[review_id]["stock_review_label"] is None:
                packs.setdefault(row["item_id"], []).append(
                    {"review_id": review_id, "response": row["response"], "hit_length_limit": row["hit_length_limit"]})
        assert key[review_id]["response_sha256"] == digest(row["response"])
        key[review_id]["sources"].append([model, arm])
    rows = [{"item_id": item_id, "question": items[item_id]["question"], "choices": items[item_id]["choices"],
             "reference": items[item_id]["answer_text"],
             "responses": sorted(packs[item_id], key=lambda response: response["review_id"])} for item_id in sorted(packs)]
    judged = sum(len(row["responses"]) for row in rows)
    parts = math.ceil(judged / PACK_RESPONSES)
    out.mkdir(parents=True, exist_ok=False)
    (out / "private-key.json").write_text(json.dumps(key, indent=2) + "\n")
    for part in range(parts):
        selected = rows[part::parts]
        for judge in "ab":
            session = out / "sessions" / f"judge-{judge}-part-{part:02d}"
            session.mkdir(parents=True)
            (session / "review-instructions.txt").write_text(INSTRUCTIONS)
            write_jsonl(session / "pack.jsonl", selected)
    print(json.dumps({"answers": sum(len(row["sources"]) for row in key.values()), "units": len(key),
                      "reused_stock_labels": len(key) - judged, "judged_units": judged, "questions": len(rows),
                      "parts": parts}))


def combine(review):
    key = json.loads((review / "private-key.json").read_text())
    judged = {review_id for review_id, row in key.items() if row["stock_review_label"] is None}
    judges = {judge: labels_by_id(sorted((review / "sessions").glob(f"judge-{judge}-part-*/labels.jsonl"))) for judge in "ab"}
    assert set(judges["a"]) == set(judges["b"]) == judged, (len(judges["a"]), len(judges["b"]), len(judged))
    contexts = {response["review_id"]: {**{name: row[name] for name in ("item_id", "question", "choices", "reference")}, **response}
                for path in sorted((review / "sessions").glob("judge-a-part-*/pack.jsonl"))
                for row in read_jsonl(path) for response in row["responses"]}
    labels = {}
    for review_id in sorted(judged):
        first, second = judges["a"][review_id]["label"], judges["b"][review_id]["label"]
        agreed = first == second and first != "uncertain"
        labels[review_id] = {"judge_a": first, "judge_b": second, "agreement": agreed, "label": first if agreed else "uncertain"}
    (review / "labels.json").write_text(json.dumps(labels, indent=2) + "\n")
    conflicts = [review_id for review_id, row in labels.items() if not row["agreement"]]
    session = review / "sessions" / "adjudicator"
    session.mkdir()
    (session / "review-instructions.txt").write_text(INSTRUCTIONS)
    write_jsonl(session / "pack.jsonl", [contexts[review_id] for review_id in conflicts])
    print(json.dumps({"judged": len(labels), "agreed": dict(Counter(row["label"] for row in labels.values() if row["agreement"])),
                      "needs_adjudication": len(conflicts)}))


def finalize(review, arms, stock_review, stock_paired, out, models):
    key = json.loads((review / "private-key.json").read_text())
    labels = json.loads((review / "labels.json").read_text())
    final = labels_by_id([review / "sessions/adjudicator/labels.jsonl"])
    conflicts = {review_id for review_id, row in labels.items() if not row["agreement"]}
    assert set(final) == conflicts and all(row["label"] in {"correct", "incorrect"} for row in final.values())
    unit = {review_id: row["stock_review_label"] or (final[review_id]["label"] if review_id in conflicts else labels[review_id]["label"])
            for review_id, row in key.items()}
    assert set(unit.values()) <= {"correct", "incorrect"}
    reviewed_correct = {(model, arm): set() for model in models for arm in reviewed_arms(stock_review)}
    reviewed = Counter()
    for review_id, row in key.items():
        for model, arm in row["sources"]:
            reviewed[model, arm] += 1
            if unit[review_id] == "correct":
                reviewed_correct[model, arm].add(row["item_id"])
    known = stock_labels(stock_review) if stock_review else {}
    stock = json.loads(stock_paired.read_bytes())["models"]
    summaries = {}
    for model in models:
        pairs = stock[model]["pairs"]
        strict_stock = {pair["item_id"] for pair in pairs if pair["text"]["grade"] is True}
        correct = {"S": strict_stock | reviewed_correct.get((model, "S"), set())
                   | {item_id for (item_id, _), by_model in known.items() if by_model.get(model) == "correct"}}
        strict = {"S": stock[model]["counts"]["text_strict_correct"]}
        assert len(strict_stock) == strict["S"] and not strict_stock & reviewed_correct.get((model, "S"), set())
        for arm in ARMS:
            records = [record for part in sorted((arms / model / arm / "text").glob(f"{model}-[0-9].json"))
                       for record in json.loads(part.read_bytes())["records"]]
            assert len(records) == len(pairs)
            strict_ids = {record["item_id"] for record in records if record["grade"] is True}
            strict[arm] = len(strict_ids)
            correct[arm] = strict_ids | reviewed_correct[model, arm]
            assert len(correct[arm]) == strict[arm] + len(reviewed_correct[model, arm])
        scores = {arm: {pair["item_id"]: int(pair["item_id"] in ids) for pair in pairs} for arm, ids in correct.items()}
        contrasts = []
        for baseline, candidate in CONTRASTS:
            summary = paired_summary(scores[baseline], scores[candidate])
            contrasts.append({"contrast": f"{candidate}-{baseline}", "lost": summary["right_to_wrong"],
                              "repaired": summary["wrong_to_right"], "difference_pp": summary["difference_pp"],
                              "ci95_pp": summary["ci95_pp"],
                              "mcnemar_two_sided": mcnemar(summary["wrong_to_right"], summary["right_to_wrong"])})
        summaries[model] = {
            "arms": {arm: {"strict_text_correct": strict[arm], "semantic_text_correct": len(correct[arm]), "total": len(pairs),
                           **({"reviewed_answers": reviewed[model, arm], "review_correct": len(reviewed_correct[model, arm])}
                              if (model, arm) in reviewed_correct else {})} for arm in ("S", *ARMS)},
            "contrasts_semantic_text": contrasts,
        }
    result = {
        "method": "Two blinded independent LLM review sessions per distinct answer text (Kimi K3.1 Pro through OpenCode, the stock "
                  "review protocol); disagreements and uncertain labels resolved by a third blinded session. Not a human review. "
                  + ("Stock uses its review of 3 December; an edited-arm answer with the same text as a reviewed stock answer to "
                     "the same question keeps the stock label." if stock_review else
                     "Stock answers were reviewed in the same packs as the edited arms."),
        "units": len(key), "reused_stock_labels": sum(row["stock_review_label"] is not None for row in key.values()),
        "judged_units": len(labels), "initial_agreement": sum(row["agreement"] for row in labels.values()),
        "adjudicated": len(final), "interval": "paired item bootstrap, 10000 draws, seed 42", "models": summaries,
    }
    out.write_text(json.dumps(result, indent=2) + "\n")
    for model, data in summaries.items():
        counts = " / ".join(f"{data['arms'][arm]['semantic_text_correct']}" for arm in ("S", *ARMS))
        lex = data["contrasts_semantic_text"][0]
        print(f"{model} semantic text S / LEX / LEXR = {counts}; LEX-S {lex['difference_pp']:+.2f} pp "
              f"[{lex['ci95_pp'][0]:+.2f}, {lex['ci95_pp'][1]:+.2f}]")
    print(json.dumps({name: result[name] for name in ("units", "reused_stock_labels", "judged_units", "initial_agreement", "adjudicated")}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("export")
    prepare.add_argument("--dataset", type=Path, required=True)
    prepare.add_argument("--arms", type=Path, required=True)
    prepare.add_argument("--stock-review", type=Path)
    prepare.add_argument("--out", type=Path, required=True)
    merge = sub.add_parser("combine")
    merge.add_argument("--review", type=Path, required=True)
    finish = sub.add_parser("finalize")
    finish.add_argument("--review", type=Path, required=True)
    finish.add_argument("--arms", type=Path, required=True)
    finish.add_argument("--stock-review", type=Path)
    finish.add_argument("--stock-paired", type=Path, required=True)
    finish.add_argument("--out", type=Path, required=True)
    for command in (prepare, finish):
        command.add_argument("--models", nargs="+", default=list(MODELS))
    args = parser.parse_args()
    if args.command == "export":
        export(args.dataset, args.arms, args.stock_review, args.out, args.models)
    elif args.command == "combine":
        combine(args.review)
    else:
        finalize(args.review, args.arms, args.stock_review, args.stock_paired, args.out, args.models)


if __name__ == "__main__":
    main()
