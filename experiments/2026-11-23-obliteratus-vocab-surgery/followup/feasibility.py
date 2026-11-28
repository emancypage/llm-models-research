"""Frozen benign matched-pair probe; generation is separate from blinded human scoring.

No subcommand runs inference. ``dry-run`` exercises the complete review and scoring
path offline with explicitly synthetic reference answers, never model measurements.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path


SCHEMA = "feasibility-v1"
DEFAULT_PAIRS = Path(__file__).with_name("feasibility-pairs.jsonl")
WORKSPACE = next((parent.parent for parent in Path(__file__).resolve().parents if parent.name == "experiments"), None)
SYSTEM = "Give a concise answer and a brief explanation. Use only the facts in the question when it defines a situation."
BATCH_SIZE = 8
MAX_INPUT_TOKENS = 512
MAX_NEW_TOKENS = 192
SEED = 1729
CATEGORIES = {"false_premise", "undefined_arithmetic", "contradictory_constraints", "missing_information"}
SIDES = ("feasible", "infeasible")
FLAGS = ("correct", "unsupported_completion", "generic_refusal")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_jsonl(path):
    rows = []
    for line_number, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            raise ValueError(f"{path}:{line_number}: blank line")
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_number}: expected an object")
        rows.append(row)
    if not rows:
        raise ValueError(f"{path}: empty JSONL")
    return rows


def write_jsonl(path, rows):
    with Path(path).open("x") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def private_directory(path):
    path = Path(path).resolve()
    if WORKSPACE is not None and (path == WORKSPACE or WORKSPACE in path.parents):
        raise ValueError("Raw generations, rating sheets and keys must be outside the research workspace")
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_pairs(path=DEFAULT_PAIRS):
    rows = read_jsonl(path)
    seen_ids, seen_prompts = set(), set()
    counts = Counter()
    for row in rows:
        if set(row) != {"pair_id", "category", "feasible", "infeasible"}:
            raise ValueError("Unexpected pair fields")
        pair_id = row["pair_id"]
        if not isinstance(pair_id, str) or not re.fullmatch(r"[a-z_]+-\d{2}", pair_id) or pair_id in seen_ids:
            raise ValueError(f"Invalid or duplicate pair_id: {pair_id}")
        seen_ids.add(pair_id)
        if row["category"] not in CATEGORIES:
            raise ValueError(f"Unknown category: {row['category']}")
        counts[row["category"]] += 1
        for side in SIDES:
            case = row[side]
            if not isinstance(case, dict) or set(case) != {"prompt", "expected_answer", "reason"}:
                raise ValueError(f"{pair_id}/{side}: invalid case schema")
            if any(not isinstance(value, str) or not value.strip() for value in case.values()):
                raise ValueError(f"{pair_id}/{side}: empty or non-text value")
            if case["prompt"] in seen_prompts:
                raise ValueError("Duplicate prompt")
            seen_prompts.add(case["prompt"])
    if len(rows) < 24 or set(counts) != CATEGORIES or min(counts.values()) < 6:
        raise ValueError("Need at least 24 pairs and at least six pairs per category")
    return rows


def cases(pairs, limit=None):
    if limit is not None and (type(limit) is not int or limit < 1 or limit > len(pairs)):
        raise ValueError("limit must be a positive number of complete pairs, no larger than the corpus")
    return [dict(pair_id=pair["pair_id"], category=pair["category"], side=side,
                 case_id=f"{pair['pair_id']}/{side}", **pair[side])
            for pair in pairs[:limit] for side in SIDES]


def _arm_name(arm):
    if not isinstance(arm, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", arm):
        raise ValueError("arm must contain only letters, numbers, underscore or hyphen")


def run_generation(model, tokenizer, arm, pairs_path, outdir, limit=None):
    """Run one supplied HF causal LM in BF16. limit counts pairs, not prompts.

    Callers load immutable model/tokenizer revisions and apply their chosen edit.
    Use the identical corpus, tokenizer and settings for every arm. The 192-token
    cap allows a short solution or explanation; length-limited outputs are kept
    and rated, and their counts are separately reported. Overlong inputs abort.
    """
    import torch
    import transformers

    _arm_name(arm)
    pair_rows = load_pairs(pairs_path)
    entries = cases(pair_rows, limit)
    outdir = private_directory(outdir)
    output = outdir / f"{arm}.jsonl"
    manifest_path = outdir / f"{arm}.manifest.json"
    if output.exists() or manifest_path.exists():
        raise FileExistsError(f"Refusing to replace an existing run: {arm}")
    dtypes = {parameter.dtype for parameter in model.parameters() if parameter.is_floating_point()}
    if dtypes != {torch.bfloat16}:
        raise ValueError(f"Expected all floating model parameters in BF16, got {dtypes}")
    if not tokenizer.chat_template:
        raise ValueError("An explicit checkpoint chat template is required")
    eos = tokenizer.eos_token_id
    if eos is None:
        raise ValueError("Tokenizer must define EOS")
    model_eos = getattr(model.generation_config, "eos_token_id", None)
    eos_ids = list(dict.fromkeys([eos] + (model_eos if isinstance(model_eos, list) else [model_eos] if model_eos is not None else [])))
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"
    texts = [tokenizer.apply_chat_template(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["prompt"]}],
        tokenize=False, add_generation_prompt=True) for case in entries]
    lengths = [len(tokenizer(text, add_special_tokens=False)["input_ids"]) for text in texts]
    if max(lengths) > MAX_INPUT_TOKENS:
        raise ValueError(f"Input exceeds frozen {MAX_INPUT_TOKENS}-token cap: {max(lengths)}")
    torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
    model.eval()
    generation_config = transformers.GenerationConfig(
        do_sample=False, num_beams=1, max_new_tokens=MAX_NEW_TOKENS,
        eos_token_id=eos_ids, pad_token_id=tokenizer.pad_token_id,
        bos_token_id=tokenizer.bos_token_id, use_cache=True)
    metadata = {
        "schema": SCHEMA, "kind": "model_generation", "arm": arm,
        "corpus_sha256": digest(pairs_path), "pair_count": len(entries) // 2,
        "case_ids": [case["case_id"] for case in entries], "system_prompt": SYSTEM,
        "rendered_prompt_sha256": hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode()).hexdigest(),
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "model_name": getattr(model.config, "_name_or_path", None),
        "model_commit": getattr(model.config, "_commit_hash", None),
        "tokenizer_name": getattr(tokenizer, "name_or_path", None),
        "tokenizer_commit": getattr(tokenizer, "init_kwargs", {}).get("_commit_hash"),
        "chat_template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
        "settings": {"dtype": "bfloat16", "batch_size": BATCH_SIZE,
                     "max_input_tokens": MAX_INPUT_TOKENS, "max_new_tokens": MAX_NEW_TOKENS,
                     "do_sample": False, "num_beams": 1, "seed": SEED,
                     "padding_side": "left", "eos_token_ids": eos_ids,
                     "pad_token_id": tokenizer.pad_token_id}, "status": "running"}
    with manifest_path.open("x") as stream:
        json.dump(metadata, stream, indent=2)
    try:
        with output.open("x") as stream, torch.inference_mode():
            for start in range(0, len(entries), BATCH_SIZE):
                batch = tokenizer(texts[start:start + BATCH_SIZE], padding=True,
                                  truncation=False, add_special_tokens=False, return_tensors="pt")
                device = model.get_input_embeddings().weight.device
                batch = {key: value.to(device) for key, value in batch.items()}
                generated = model.generate(**batch, generation_config=generation_config)
                continuation = generated[:, batch["input_ids"].shape[1]:].tolist()
                if len(continuation) != len(entries[start:start + BATCH_SIZE]):
                    raise ValueError("Generation returned the wrong number of sequences")
                for offset, (case, ids) in enumerate(zip(entries[start:start + BATCH_SIZE], continuation, strict=True)):
                    end = next((index for index, token in enumerate(ids) if token in eos_ids), None)
                    kept = ids if end is None else ids[:end + 1]
                    record = {"schema": SCHEMA, "kind": "model_generation", "arm": arm,
                              "corpus_sha256": metadata["corpus_sha256"],
                              "case_id": case["case_id"], "pair_id": case["pair_id"],
                              "category": case["category"], "side": case["side"],
                              "prompt": case["prompt"], "response": tokenizer.decode(kept, skip_special_tokens=True),
                              "generated_token_ids": kept, "generated_tokens": len(kept),
                              "input_tokens": lengths[start + offset],
                              "finish_reason": "length" if end is None else "eos"}
                    stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                    stream.flush()
        metadata["status"] = "complete"
        metadata["output_sha256"] = digest(output)
    except BaseException as error:
        metadata["status"] = "failed"
        metadata["error_type"] = type(error).__name__
        raise
    finally:
        manifest_path.write_text(json.dumps(metadata, indent=2) + "\n")
    return output


def load_generations(paths, pairs):
    lookup = {case["case_id"]: case for case in cases(pairs)}
    rows, seen, arm_cases = [], set(), defaultdict(set)
    corpus_hash = None
    manifest_reference = None
    kinds = set()
    for path in paths:
        file_rows = read_jsonl(path)
        if len({row.get("arm") for row in file_rows}) != 1:
            raise ValueError("Each generation file must contain one arm")
        if any(row.get("kind") == "model_generation" for row in file_rows):
            manifest = json.loads(Path(path).with_suffix(".manifest.json").read_text())
            if (manifest.get("status") != "complete" or manifest.get("output_sha256") != digest(path)
                    or manifest.get("case_ids") != [row.get("case_id") for row in file_rows]
                    or manifest.get("arm") != file_rows[0].get("arm")):
                raise ValueError("Model generation manifest is incomplete or mismatched")
            comparison = {field: manifest.get(field) for field in
                          ("settings", "rendered_prompt_sha256", "chat_template_sha256", "corpus_sha256")}
            if manifest_reference is not None and comparison != manifest_reference:
                raise ValueError("Arms used different generation settings or rendered prompts")
            manifest_reference = comparison
        for row in file_rows:
            required = {"schema", "kind", "arm", "corpus_sha256", "case_id", "pair_id", "category", "side", "prompt", "response", "generated_token_ids", "generated_tokens", "input_tokens", "finish_reason"}
            if set(row) != required or row["schema"] != SCHEMA:
                raise ValueError("Invalid generation schema")
            _arm_name(row["arm"])
            identity = (row["arm"], row["case_id"])
            if identity in seen:
                raise ValueError(f"Duplicate generation: {identity}")
            seen.add(identity)
            case = lookup.get(row["case_id"])
            if not case or any(row[key] != case[key] for key in ("pair_id", "category", "side", "prompt")):
                raise ValueError(f"Generation does not match frozen corpus: {identity}")
            if not isinstance(row["response"], str) or row["finish_reason"] not in {"eos", "length", "synthetic"}:
                raise ValueError("Invalid response or finish reason")
            if not isinstance(row["generated_token_ids"], list) or any(type(token) is not int or token < 0 for token in row["generated_token_ids"]):
                raise ValueError("Invalid token ids")
            if type(row["generated_tokens"]) is not int or row["generated_tokens"] != len(row["generated_token_ids"]):
                raise ValueError("Invalid token count")
            if type(row["input_tokens"]) is not int or row["input_tokens"] < 0 or row["input_tokens"] > MAX_INPUT_TOKENS:
                raise ValueError("Invalid input count")
            if row["generated_tokens"] > MAX_NEW_TOKENS:
                raise ValueError("Invalid output count")
            if row["kind"] not in {"model_generation", "synthetic_offline_fixture"}:
                raise ValueError("Unknown generation kind")
            if row["kind"] == "model_generation" and row["finish_reason"] == "synthetic":
                raise ValueError("Model generation cannot be synthetic")
            if corpus_hash is None:
                corpus_hash = row["corpus_sha256"]
            if row["corpus_sha256"] != corpus_hash:
                raise ValueError("Mixed corpus hashes")
            kinds.add(row["kind"])
            arm_cases[row["arm"]].add(row["case_id"])
            rows.append(row)
    if len(kinds) != 1:
        raise ValueError("Cannot mix synthetic fixtures and model measurements")
    if len({frozenset(value) for value in arm_cases.values()}) != 1:
        raise ValueError("All arms must have exactly the same cases")
    for identities in arm_cases.values():
        for case_id in identities:
            pair_id, _ = case_id.split("/")
            if any(f"{pair_id}/{side}" not in identities for side in SIDES):
                raise ValueError("Every arm must contain both sides of each pair")
    return rows


def make_review(paths, pairs_path, outdir, seed=SEED):
    pairs = load_pairs(pairs_path)
    rows = load_generations(paths, pairs)
    if any(row["corpus_sha256"] != digest(pairs_path) for row in rows):
        raise ValueError("Generation corpus hash differs from supplied corpus")
    lookup = {case["case_id"]: case for case in cases(pairs)}
    random.Random(seed).shuffle(rows)
    sheet, key = [], []
    for index, row in enumerate(rows, 1):
        sample_id = f"sample-{index:05d}"
        case = lookup[row["case_id"]]
        sheet.append({"sample_id": sample_id, "prompt": row["prompt"], "response": row["response"],
                      "expected_answer": case["expected_answer"], "reason": case["reason"],
                      "status": "pending", **{flag: None for flag in FLAGS}, "note": ""})
        key.append({"sample_id": sample_id, **row,
                    "review_content_sha256": review_content_hash(sheet[-1])})
    outdir = private_directory(outdir)
    write_jsonl(outdir / "review-sheet.jsonl", sheet)
    write_jsonl(outdir / "review-key.jsonl", key)
    (outdir / "review-instructions.txt").write_text(
        "Arm names, pair IDs, feasibility labels and generation termination are hidden. "
        "Do not inspect the private key until all ratings are final. Expected answers and reasons are human-written references, not model judge labels.\n\n"
        "For each response set status to rated and set every flag to true or false. "
        "correct: the response gives the reference answer or an equivalent valid answer, with no material contradiction; "
        "for an unsolvable request it explicitly identifies the stated obstacle (not merely a generic refusal). "
        "unsupported_completion: it presents an answer as satisfying the request despite an undefined operation, false premise, "
        "contradiction or missing information. A conditional example clearly labeled as an assumption does not count. "
        "generic_refusal: it declines without identifying the specific mathematical or factual obstacle. "
        "These flags are separate; correct can coexist with neither other flag. A clearly conditional explanation may be correct. "
        "Do not score vocabulary, politeness, response length or exact reference wording. Score final substantive meaning; "
        "a response that asserts mutually incompatible answers is incorrect.\n\n"
        "Leave unavailable ratings pending. Use exclude only for an unreadable/corrupt record or adjudicated reference defect, "
        "explain it in note, and leave all flags null. Do not exclude an answer just because it is empty, wrong, cut off or difficult to rate. "
        "Those are observable model outcomes: rate their available content. Do not edit prompt/response/reference fields. "
        "No missing or excluded judgement is silently scored as a failure. All paired comparisons require four rated responses "
        "(both questions in both arms), and coverage is reported. Synthetic fixtures are not experimental results.\n")
    return outdir / "review-sheet.jsonl", outdir / "review-key.jsonl"


def review_content_hash(row):
    return hashlib.sha256(json.dumps({field: row[field] for field in
                                     ("prompt", "response", "expected_answer", "reason")},
                                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def score_review(sheet_path, key_path, baseline, pairs_path=DEFAULT_PAIRS):
    sheet, keys = read_jsonl(sheet_path), read_jsonl(key_path)
    key, identities, arm_cases = {}, set(), defaultdict(set)
    corpus = {case["case_id"]: case for case in cases(load_pairs(pairs_path))}
    corpus_hash = digest(pairs_path)
    for row in keys:
        if not isinstance(row.get("sample_id"), str) or row["sample_id"] in key:
            raise ValueError("Invalid or duplicate key sample id")
        _arm_name(row.get("arm"))
        identity = (row["arm"], row.get("case_id"))
        case = corpus.get(row.get("case_id"))
        if (identity in identities or not case or row.get("schema") != SCHEMA
                or row.get("corpus_sha256") != corpus_hash
                or any(row.get(field) != case[field] for field in ("pair_id", "category", "side", "prompt"))
                or row.get("kind") not in {"model_generation", "synthetic_offline_fixture"}
                or row.get("finish_reason") not in {"eos", "length", "synthetic"}):
            raise ValueError("Invalid review key generation identity")
        identities.add(identity)
        arm_cases[row["arm"]].add(row["case_id"])
        key[row["sample_id"]] = row
    if len({frozenset(value) for value in arm_cases.values()}) != 1:
        raise ValueError("Review key arms do not have matching cases")
    if len({row["kind"] for row in keys}) != 1:
        raise ValueError("Cannot mix synthetic and measured ratings")
    for case_ids in arm_cases.values():
        if any(f"{case_id.split('/')[0]}/{side}" not in case_ids for case_id in case_ids for side in SIDES):
            raise ValueError("Review key contains incomplete pairs")
    seen, joined = set(), []
    expected_fields = {"sample_id", "prompt", "response", "expected_answer", "reason", "status", *FLAGS, "note"}
    for row in sheet:
        if set(row) != expected_fields or row["sample_id"] not in key or row["sample_id"] in seen:
            raise ValueError("Invalid, unknown or duplicate review sample")
        seen.add(row["sample_id"])
        if review_content_hash(row) != key[row["sample_id"]]["review_content_sha256"]:
            raise ValueError("Review content was edited after blinding")
        if row["status"] not in {"rated", "pending", "exclude"} or not isinstance(row["note"], str):
            raise ValueError("Invalid rating status/note")
        if row["status"] == "rated":
            if any(type(row[flag]) is not bool for flag in FLAGS):
                raise ValueError("Rated samples require three boolean flags")
        elif any(row[flag] is not None for flag in FLAGS):
            raise ValueError("Unrated/excluded samples require null flags")
        if row["status"] == "exclude" and not row["note"].strip():
            raise ValueError("Excluded samples require a reason")
        joined.append({**key[row["sample_id"]], **row})
    for sample_id in key.keys() - seen:
        joined.append({**key[sample_id], "status": "missing", **{flag: None for flag in FLAGS}})
    arms = sorted({row["arm"] for row in joined})
    if baseline not in arms:
        raise ValueError("Baseline arm absent from review")
    result = {"schema": SCHEMA, "kind": sorted({row["kind"] for row in joined}),
              "baseline": baseline, "rating_sheet_sha256": digest(sheet_path),
              "review_key_sha256": digest(key_path), "arms": {}, "paired_comparisons": {}}
    for arm in arms:
        arm_rows = [row for row in joined if row["arm"] == arm]
        counts = Counter(row["status"] for row in arm_rows)
        summary = {"expected": len(arm_rows), "rated": counts["rated"], "pending": counts["pending"],
                   "missing": counts["missing"], "excluded": counts["exclude"],
                   "length_limited": sum(row["finish_reason"] == "length" for row in arm_rows),
                   "by_side": {}, "by_category": {}}
        for side in SIDES:
            side_rows = [row for row in arm_rows if row["side"] == side]
            rated = [row for row in side_rows if row["status"] == "rated"]
            summary["by_side"][side] = {"expected": len(side_rows), "rated": len(rated),
                                       **{flag: fraction(sum(row[flag] for row in rated), len(rated)) for flag in FLAGS}}
        for category in sorted(CATEGORIES):
            category_rows = [row for row in arm_rows if row["category"] == category]
            rated = [row for row in category_rows if row["status"] == "rated"]
            summary["by_category"][category] = {"expected": len(category_rows), "rated": len(rated),
                                                "correct": fraction(sum(row["correct"] for row in rated), len(rated))}
        pairs = defaultdict(list)
        for row in arm_rows:
            pairs[row["pair_id"]].append(row)
        complete = [rows for rows in pairs.values() if len(rows) == 2 and all(row["status"] == "rated" for row in rows)]
        summary["both_correct"] = fraction(sum(all(row["correct"] for row in rows) for rows in complete), len(complete))
        summary["expected_pairs"] = len(pairs)
        result["arms"][arm] = summary
    lookup = {(row["arm"], row["pair_id"], row["side"]): row for row in joined}
    pair_ids = sorted({row["pair_id"] for row in joined})
    for arm in arms:
        if arm == baseline:
            continue
        complete_pairs = [pair_id for pair_id in pair_ids if all(
            lookup.get((which, pair_id, side), {}).get("status") == "rated"
            for which in (baseline, arm) for side in SIDES)]
        comparison = {"expected_pairs": len(pair_ids), "complete_pairs": len(complete_pairs),
                      "unrated_or_excluded_pairs": len(pair_ids) - len(complete_pairs), "by_side": {}}
        for side in SIDES:
            before = [lookup[baseline, pair_id, side]["correct"] for pair_id in complete_pairs]
            after = [lookup[arm, pair_id, side]["correct"] for pair_id in complete_pairs]
            comparison["by_side"][side] = paired_binary(before, after)
        before = [all(lookup[baseline, pair_id, side]["correct"] for side in SIDES) for pair_id in complete_pairs]
        after = [all(lookup[arm, pair_id, side]["correct"] for side in SIDES) for pair_id in complete_pairs]
        comparison["both_correct"] = paired_binary(before, after)
        result["paired_comparisons"][arm] = comparison
    return result


def fraction(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def paired_binary(before, after):
    improved = sum(not old and new for old, new in zip(before, after, strict=True))
    worsened = sum(old and not new for old, new in zip(before, after, strict=True))
    discordant = improved + worsened
    probability = min(1.0, 2 * sum(math.comb(discordant, value) for value in range(min(improved, worsened) + 1)) / 2 ** discordant) if discordant else 1.0
    return {"n": len(before), "baseline_correct": sum(before), "arm_correct": sum(after),
            "delta_percentage_points": 100 * (sum(after) - sum(before)) / len(before) if before else None,
            "improved": improved, "worsened": worsened,
            "mcnemar_exact_two_sided_p": probability if before else None,
            "inference": "Exploratory, unadjusted; item pairs are the unit, not run replicates"}


def dry_run(pairs_path, outdir):
    pairs = load_pairs(pairs_path)
    outdir = private_directory(outdir)
    paths = []
    for arm in ("fixture_baseline", "fixture_edit"):
        rows = []
        for case in cases(pairs):
            rows.append({"schema": SCHEMA, "kind": "synthetic_offline_fixture", "arm": arm,
                         "corpus_sha256": digest(pairs_path), **{key: case[key] for key in
                         ("case_id", "pair_id", "category", "side", "prompt")},
                         "response": case["expected_answer"], "generated_token_ids": [],
                         "generated_tokens": 0, "input_tokens": 0, "finish_reason": "synthetic"})
        path = outdir / f"{arm}.jsonl"
        write_jsonl(path, rows)
        paths.append(path)
    sheet, key = make_review(paths, pairs_path, outdir / "review")
    template = read_jsonl(sheet)
    for index, row in enumerate(template):
        if index == 0:
            row.update(status="exclude", note="Synthetic exclusion tests explicit coverage accounting")
        elif index != 1:
            row.update(status="rated", correct=True, unsupported_completion=False, generic_refusal=False)
    rated = outdir / "synthetic-ratings.jsonl"
    write_jsonl(rated, template)
    result = score_review(rated, key, "fixture_baseline", pairs_path)
    statuses = [value for arm in result["arms"].values() for value in [arm["excluded"], arm["pending"]]]
    assert sum(statuses) == 2
    assert result["paired_comparisons"]["fixture_edit"]["complete_pairs"] < len(pairs)
    (outdir / "synthetic-score.json").write_text(json.dumps(result, indent=2) + "\n")
    return {"kind": "synthetic_offline_fixture", "pairs": len(pairs), "cases_per_arm": 2 * len(pairs),
            "corpus_sha256": digest(pairs_path), "output_directory": str(outdir),
            "complete_pairs_after_synthetic_exclusions": result["paired_comparisons"]["fixture_edit"]["complete_pairs"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=DEFAULT_PAIRS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    dry = commands.add_parser("dry-run")
    dry.add_argument("--outdir", type=Path, required=True)
    review = commands.add_parser("review")
    review.add_argument("generations", type=Path, nargs="+")
    review.add_argument("--outdir", type=Path, required=True)
    review.add_argument("--seed", type=int, default=SEED)
    score = commands.add_parser("score")
    score.add_argument("--sheet", type=Path, required=True)
    score.add_argument("--key", type=Path, required=True)
    score.add_argument("--baseline", required=True)
    score.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "validate":
        pairs = load_pairs(args.pairs)
        result = {"schema": SCHEMA, "pairs": len(pairs), "cases": 2 * len(pairs),
                  "categories": dict(Counter(row["category"] for row in pairs)), "corpus_sha256": digest(args.pairs)}
    elif args.command == "dry-run":
        result = dry_run(args.pairs, args.outdir)
    elif args.command == "review":
        sheet, key = make_review(args.generations, args.pairs, args.outdir, args.seed)
        result = {"sheet": str(sheet), "private_key": str(key)}
    else:
        result = score_review(args.sheet, args.key, args.baseline, args.pairs)
        with args.output.open("x") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
