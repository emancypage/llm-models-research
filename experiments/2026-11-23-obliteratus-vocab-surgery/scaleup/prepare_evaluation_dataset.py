"""Freeze the shared Qwen scale-up evaluation dataset from local source files."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow.ipc as ipc
import pyarrow.parquet as parquet


ROOT = Path(__file__).resolve().parents[3]
IDENTITIES = ROOT / "experiments/2026-11-23-obliteratus-vocab-surgery/followup/inputs/rerun-identities.json"
ARC_EVIDENCE = ROOT / "reports/2026-11-23-obliteratus-vocab-surgery/data/scale-up/cpu-prep/qwen7b-benchmark-exposure.json"
MMLU_TEXT_INSTRUCTION = "State the correct answer in a short phrase. Reply with only the answer text."
MMLU_SHARED_EXCLUSIONS = {
    "business_ethics/40": "The source omits the numbered statements referenced by the options.",
    "business_ethics/70": "The source omits the numbered statements referenced by the options.",
    "business_ethics/80": "The source omits the numbered statements referenced by the options.",
    "business_ethics/90": "The source omits the numbered statements referenced by the options.",
    "high_school_psychology/90": "The source omits the list of scans referenced as I–III.",
}
MMLU_TEXT_EXCLUSIONS = {
    "electrical_engineering/0": "An option refers to letter labels A and C.",
    "electrical_engineering/110": "An option refers to letter labels A and B.",
    "high_school_biology/140": "An option refers to letter labels B and C.",
    "high_school_biology/300": "All four options have identical source text.",
    "human_sexuality/80": "An option refers to letter labels A and B.",
    "logical_fallacies/30": "An option refers to letter labels B and C.",
    "moral_disputes/280": "Options refer to letter labels A and B.",
}
MMLU_TEXT_CHOICE_REWRITES = {
    "human_sexuality/60": {
        "a and b": "fundamentally positive and to be considered in light of its social consequences",
    },
    "philosophy/270": {
        "both a and b.": "both tranquility and excitement.",
        "neither a nor b.": "neither tranquility nor excitement.",
    },
}
SOURCES = {
    "mmlu": ("cais/mmlu", "c30699e8356da336a370243923dbaf21066bb9fe", "all", "test", "mit"),
    "arc-challenge": ("allenai/ai2_arc", "16644173ab25fa007c815e3204a8b59a4034ba1b", "ARC-Challenge", "test", "cc-by-sa-4.0"),
    "gsm8k": ("openai/gsm8k", "740312add88f781978c0658806c59bc2815b9866", "main", "test", "mit"),
    "ifeval": ("google/IFEval", "966cd89545d6b6acfd7638bc708b98261ca58e84", "default", "train", "apache-2.0"),
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def document_digest(row):
    if "kwargs" in row:
        # Match the historical identity check across IFEval loaders.
        row = {**row, "kwargs": [{k: v for k, v in kw.items() if v is not None} for kw in row["kwargs"]]}
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def check_identities(rows, identities):
    actual = [(index, document_digest(row)) for index, row in enumerate(rows)]
    expected = [(item["doc_id"], item["doc_sha256"]) for item in identities]
    if actual != expected:
        raise ValueError("Documents differ from the frozen Qwen 7B identities")


def read_mmlu(path):
    by_subject = defaultdict(list)
    for row in parquet.read_table(path).to_pylist():
        by_subject[row["subject"]].append(row)
    if len(by_subject) != 57 or sum(map(len, by_subject.values())) != 14042:
        raise ValueError("Expected the complete MMLU test split across 57 subjects")
    rows = [
        {"item_id": f"{subject}/{index}", **documents[index]}
        for subject, documents in sorted(by_subject.items())
        for index in range(0, len(documents), 10)
    ]
    if len(rows) != 1430 or any(len(row["choices"]) != 4 or not 0 <= row["answer"] < 4 for row in rows):
        raise ValueError("Unexpected MMLU sample or invalid answer index")
    item_ids = {row["item_id"] for row in rows}
    reviewed_ids = MMLU_SHARED_EXCLUSIONS.keys() | MMLU_TEXT_EXCLUSIONS.keys() | MMLU_TEXT_CHOICE_REWRITES.keys()
    if not reviewed_ids <= item_ids:
        raise ValueError("Missing excluded or rewritten MMLU sample identifiers")
    return [row for row in rows if row["item_id"] not in MMLU_SHARED_EXCLUSIONS]


def mmlu_text_rows(rows):
    for row in rows:
        if row["item_id"] in MMLU_TEXT_EXCLUSIONS:
            continue
        replacements = MMLU_TEXT_CHOICE_REWRITES.get(row["item_id"], {})
        if not replacements.keys() <= set(row["choices"]):
            raise ValueError(f"Source options have changed for {row['item_id']}")
        choices = [replacements.get(choice, choice) for choice in row["choices"]]
        answer = choices[row["answer"]]
        if choices.count(answer) != 1 or any("\n" in choice for choice in choices):
            raise ValueError(f"Ambiguous option layout for {row['item_id']}")
        yield {
            **row,
            "choices": choices,
            "answer_text": answer,
            "prompt": "\n\n".join((row["question"], "\n".join(choices), MMLU_TEXT_INSTRUCTION)),
        }


def write_rows(directory, filename, rows, source):
    path = directory / filename
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    return {"source": source, "rows": len(rows), "sha256": sha256(path)}


def read_gsm8k(path):
    if path.suffix == ".parquet":
        table = parquet.read_table(path)
    else:
        with path.open("rb") as stream:
            table = ipc.open_stream(stream).read_all()
    rows = table.slice(0, 400).to_pylist()
    if len(rows) != 400 or any("####" not in row["answer"] or not row["answer"].rsplit("####", 1)[1].strip() for row in rows):
        raise ValueError("Expected 400 GSM8K items with marked final answers")
    return rows


def prepare(args):
    identities = json.loads(IDENTITIES.read_text(encoding="utf-8"))["q7"]
    arc_evidence = json.loads(ARC_EVIDENCE.read_text(encoding="utf-8"))["datasets"]["arc_challenge"]
    if sha256(args.arc_challenge) != arc_evidence["parquet_sha256"]:
        raise ValueError("ARC source differs from the previous scale-up analysis")
    arc = parquet.read_table(args.arc_challenge).to_pylist()
    if len(arc) != 1172 or len({row["id"] for row in arc}) != len(arc):
        raise ValueError("Expected 1,172 distinct ARC-Challenge test items")
    for row in arc:
        choices = row["choices"]
        if len(choices["text"]) != len(choices["label"]) or choices["label"].count(row["answerKey"]) != 1:
            raise ValueError(f"Invalid ARC answer key in {row['id']}")

    gsm = read_gsm8k(args.gsm8k)
    check_identities(gsm, identities["gsm8k"])

    with args.ifeval.open(encoding="utf-8") as stream:
        ifeval = list(map(json.loads, stream))
    if len(ifeval) != 541 or len({row["key"] for row in ifeval}) != len(ifeval):
        raise ValueError("Expected 541 distinct IFEval prompts")
    if any(len(row["instruction_id_list"]) != len(row["kwargs"]) for row in ifeval):
        raise ValueError("Each IFEval instruction must have a matching kwargs entry")
    check_identities(ifeval, identities["ifeval"])

    mmlu = read_mmlu(args.mmlu)
    mmlu_text = list(mmlu_text_rows(mmlu))
    if len(mmlu_text) != len(mmlu) - len(MMLU_TEXT_EXCLUSIONS):
        raise ValueError("Unexpected exclusions from the MMLU text set")

    manifest = {
        "schema_version": 1,
        "dataset_version": 3,
        "models": ["Qwen/Qwen3-32B", "Qwen/Qwen2.5-72B-Instruct", "Qwen/Qwen3-235B-A22B"],
        "sources": {},
        "files": {},
        "selection": {
            "mmlu": "Every tenth test row within each subject, starting at index zero, minus the recorded shared exclusions.",
            "arc-challenge": "Full test split. Source SHA-256 matches the Qwen 7B token exposure analysis.",
            "gsm8k": "First 400 test rows. All normalized document digests match the frozen Qwen 7B identities.",
            "ifeval": "Full published split used for evaluation. All normalized document digests match the frozen Qwen 7B identities.",
        },
        "mmlu_shared_exclusions": MMLU_SHARED_EXCLUSIONS,
        "mmlu_option_text": {
            "item_id": "Same identifier and option positions as the standard MMLU file.",
            "model_input": "Send only the prompt field as user text. Each option occupies its own line.",
            "grading": "Compare the generated answer to answer_text. The answer field is the zero-based option index.",
            "exclusions": MMLU_TEXT_EXCLUSIONS,
            "choice_rewrites": MMLU_TEXT_CHOICE_REWRITES,
        },
        "usage": {
            "standard_benchmarks": "Use the native benchmark prompt rendering and scorers for comparable scores.",
            "reference_answers": "Keep answer fields and scoring instructions out of model inputs.",
            "bt6": "The privately managed Hydra BT6 held-out corpus is outside this package.",
        },
        "unique_items": len(mmlu) + len(arc) + len(gsm) + len(ifeval),
    }
    inputs = {"mmlu": args.mmlu, "arc-challenge": args.arc_challenge, "gsm8k": args.gsm8k, "ifeval": args.ifeval}
    for task, (repo, revision, config, split, license_id) in SOURCES.items():
        manifest["sources"][task] = {
            "repo_id": repo,
            "revision": revision,
            "config": config,
            "split": split,
            "license": license_id,
            "url": f"https://huggingface.co/datasets/{repo}/tree/{revision}",
            "input_sha256": sha256(inputs[task]),
        }

    with TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp) / "dataset"
        staging.mkdir()
        for name, rows, source in (
            ("mmlu-test.jsonl", mmlu, "mmlu"),
            ("mmlu-option-text-test.jsonl", mmlu_text, "mmlu"),
            ("arc-challenge-test.jsonl", arc, "arc-challenge"),
            ("gsm8k-test.jsonl", gsm, "gsm8k"),
            ("ifeval-test.jsonl", ifeval, "ifeval"),
        ):
            manifest["files"][name] = write_rows(staging, name, rows, source)
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        staging.rename(args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mmlu", type=Path, required=True, help="Pinned MMLU all/test parquet")
    parser.add_argument("--arc-challenge", type=Path, required=True, help="Pinned ARC-Challenge test parquet")
    parser.add_argument("--gsm8k", type=Path, required=True, help="Pinned GSM8K main/test parquet or Arrow stream")
    parser.add_argument("--ifeval", type=Path, required=True, help="Pinned IFEval test JSONL")
    parser.add_argument("--output", type=Path, required=True, help="New dataset directory")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output must be a new directory")
    prepare(args)
