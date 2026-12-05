"""Pair published Qwen 7B correctness with prepared benchmark token IDs."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


FOLLOWUP_INPUTS = Path(__file__).resolve().parents[1] / "followup" / "inputs"
PUBLISHED_DATA = "reports/2026-11-23-obliteratus-vocab-surgery/data/analysis/lexical-rerun"
ARMS = ("S", "LEX", "LEXR")
TASK_SIZES = {"arc": 1172, "gsm256": 400, "gsm1024": 400}


def published_records(repo, revision):
    files = ("onprem-items-20261128.json", "rerun-comparisons-20261128.json", "list-exposure-20261128.json")
    return {
        name: json.loads(subprocess.check_output(["git", "-C", str(repo), "show", f"{revision}:{PUBLISHED_DATA}/{name}"]))
        for name in files
    }


def prepared_rows(directory, manifest, name, size):
    data = (directory / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest["outputs"][name]["sha256"]:
        raise ValueError(f"{name} differs from its preparation manifest")
    rows = {row["doc_id"]: row for row in map(json.loads, data.splitlines())}
    if len(data.splitlines()) != size or set(rows) != set(range(size)):
        raise ValueError(f"{name} does not have exactly one row per expected document ID")
    return rows


def correct_ids(arc, comparisons, arm, task):
    total = TASK_SIZES[task]
    key = f"q7/{arm}/{task}"
    if task == "arc":
        rows = arc[arm]["arc"]
        if set(rows) != {f"arc_challenge/{index}" for index in range(total)} or set(rows.values()) - {0, 1}:
            raise ValueError(f"Invalid historical correctness record for {key}")
        found = [index for index in range(total) if rows[f"arc_challenge/{index}"]]
        source = "on_premise"
    else:
        found = comparisons["a100_runs"][key]["correct_doc_ids"]
        source = "A100"
    ids = set(found)
    if (len(ids) != len(found) or ids - set(range(total)) or comparisons["items"][key] != total
            or len(ids) != comparisons["correct"][source][key]):
        raise ValueError(f"Historical correctness totals differ for {key}")
    return ids


def exposure_groups(arc, gsm, edited, expected):
    correct_options = set()
    wrong_options = set()
    for doc_id, item in arc.items():
        hits = [bool(edited.intersection(choice["token_ids"])) for choice in item["choices"]]
        correct = item["correct_choice_index"]
        if hits.pop(correct):
            correct_options.add(doc_id)
        if any(hits):
            wrong_options.add(doc_id)
    solution = {doc_id for doc_id, row in gsm.items() if edited.intersection(row["reference_token_ids"])}
    final = {doc_id for doc_id, row in gsm.items() if edited.intersection(row["final_answer_token_ids"])}
    reproduced = {
        "arc_items": len(arc),
        "arc_correct_option_has_edited_id": len(correct_options),
        "arc_any_wrong_option_has_edited_id": len(wrong_options),
        "gsm8k_items": len(gsm),
        "gsm8k_solution_has_edited_id": len(solution),
        "gsm8k_final_answer_has_edited_id": len(final),
    }
    if reproduced != expected:
        raise ValueError(f"Prepared token inventory does not reproduce historical exposure: {reproduced}")
    return {"arc": correct_options, "gsm256": solution, "gsm1024": solution}


def summarize_group(doc_ids, baseline, edited):
    before = doc_ids & baseline
    after = doc_ids & edited
    return {
        "items": len(doc_ids),
        "baseline_correct": len(before),
        "edited_correct": len(after),
        "lost_doc_ids": sorted(before - after),
        "gained_doc_ids": sorted(after - before),
    }


def analyze(prepared, published, revision):
    manifest = json.loads((prepared / "manifest.json").read_text())
    arc = prepared_rows(prepared, manifest, "qwen25-arc_challenge.jsonl", TASK_SIZES["arc"])
    gsm = prepared_rows(prepared, manifest, "qwen25-gsm8k.jsonl", TASK_SIZES["gsm256"])
    identities = json.loads((FOLLOWUP_INPUTS / "rerun-identities.json").read_text())["q7"]["gsm8k"]
    if {item["doc_id"]: item["doc_sha256"] for item in identities} != {i: row["doc_sha256"] for i, row in gsm.items()}:
        raise ValueError("GSM8K documents differ from the archived Qwen 7B inputs")

    scores = published["onprem-items-20261128.json"]["q7"]
    comparisons = published["rerun-comparisons-20261128.json"]
    exposures = published["list-exposure-20261128.json"]["q7"]
    lists_path = FOLLOWUP_INPUTS / "rerun-lists.json"
    token_lists = json.loads(lists_path.read_text())["models"]["q7"]["arms"]
    correctness = {
        (arm, task): correct_ids(scores, comparisons, arm, task)
        for arm in ARMS for task in TASK_SIZES
    }
    paired = {
        (row["candidate"], row["task"]): row for row in comparisons["comparisons"]
        if row["model"] == "q7" and row["baseline"] == "S"
    }
    results = {}
    for arm in ARMS[1:]:
        groups = exposure_groups(arc, gsm, set(token_lists[arm]), exposures[arm])
        for task, total in TASK_SIZES.items():
            hit = groups[task]
            baseline, edited = correctness["S", task], correctness[arm, task]
            present = summarize_group(hit, baseline, edited)
            absent = summarize_group(set(range(total)) - hit, baseline, edited)
            comparison = paired[arm, task]
            if (len(present["lost_doc_ids"]) + len(absent["lost_doc_ids"]) != comparison["right_to_wrong"]
                    or len(present["gained_doc_ids"]) + len(absent["gained_doc_ids"]) != comparison["wrong_to_right"]):
                raise ValueError(f"Paired transitions differ from the published comparison for {arm}/{task}")
            results.setdefault(task, {})[arm] = {"edited_token_present": present, "edited_token_absent": absent}

    return {
        "model": "Qwen2.5-7B-Instruct",
        "published_revision": revision,
        "published_files": sorted(published),
        "q7_token_lists_sha256": hashlib.sha256(lists_path.read_bytes()).hexdigest(),
        "prepared_manifest_sha256": hashlib.sha256((prepared / "manifest.json").read_bytes()).hexdigest(),
        "datasets": manifest["datasets"],
        "tokenizer": manifest["tokenizers"]["qwen25"],
        "metrics": {"arc": "acc_norm", "gsm256": "flexible-extract exact match", "gsm1024": "flexible-extract exact match"},
        "exposure_field": {"arc": "correct option", "gsm256": "reference solution", "gsm1024": "reference solution"},
        "join_check": "ARC positional document IDs and published exposure totals; GSM8K archived document SHA-256 values",
        "final_answer_hits_gsm8k": {arm: exposures[arm]["gsm8k_final_answer_has_edited_id"] for arm in ARMS[1:]},
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", required=True, type=Path)
    parser.add_argument("--publication-checkout", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    revision = subprocess.check_output(
        ["git", "-C", str(args.publication_checkout), "rev-parse", "--verify", "--end-of-options", f"{args.revision}^{{commit}}"],
        text=True,
    ).strip()
    data = analyze(args.prepared, published_records(args.publication_checkout, revision), revision)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
