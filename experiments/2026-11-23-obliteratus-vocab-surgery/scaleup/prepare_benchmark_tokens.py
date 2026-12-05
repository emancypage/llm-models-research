"""Write a CPU-only token inventory for the frozen ARC and GSM8K test items."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow
import pyarrow.parquet as parquet
import tokenizers
from tokenizers import Tokenizer


DATASETS = {
    "arc_challenge": ("allenai/ai2_arc", "16644173ab25fa007c815e3204a8b59a4034ba1b",
                      "arc-challenge-test.parquet", 1172),
    "gsm8k": ("openai/gsm8k", "740312add88f781978c0658806c59bc2815b9866",
              "gsm8k-test.parquet", 400),
}
TOKENIZERS = {
    "qwen25": ("Qwen/Qwen2.5-72B-Instruct", "495f39366efef23836d0cfae4fbe635880d2be31", ["q7", "q72"]),
    "qwen3": ("Qwen/Qwen3-32B", "9216db5781bf21249d130ec9da846c4624c16137", ["q32", "q235"]),
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def doc_sha256(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_items(inputs, identities):
    arc = parquet.read_table(inputs / DATASETS["arc_challenge"][2]).to_pylist()
    if len(arc) != DATASETS["arc_challenge"][3] or len({doc["id"] for doc in arc}) != len(arc):
        raise ValueError("Expected 1,172 distinct ARC-Challenge test items")

    gsm_limit = DATASETS["gsm8k"][3]
    gsm = parquet.read_table(inputs / DATASETS["gsm8k"][2]).slice(0, gsm_limit).to_pylist()
    expected = json.loads(identities.read_text(encoding="utf-8"))["q7"]["gsm8k"]
    actual = [(index, doc_sha256(doc)) for index, doc in enumerate(gsm)]
    if len(expected) != gsm_limit or actual != [(item["doc_id"], item["doc_sha256"]) for item in expected]:
        raise ValueError("GSM8K documents or their order differ from the frozen q7 identities")
    return {"arc_challenge": arc, "gsm8k": gsm}


def encode_arc(doc, tokenizer):
    labels = doc["choices"]["label"]
    texts = doc["choices"]["text"]
    if len(labels) != len(texts) or len(set(labels)) != len(labels):
        raise ValueError(f"Invalid ARC choices for {doc['id']}")
    choices = tokenizer.encode_batch([" " + text for text in texts], add_special_tokens=False)
    return {
        "source_id": doc["id"],
        "correct_choice_index": labels.index(doc["answerKey"]),
        "choices": [{"label": label, "token_ids": choice.ids} for label, choice in zip(labels, choices)],
    }


def encode_gsm8k(doc, tokenizer):
    reference = doc["answer"]
    _, separator, answer = reference.rpartition("####")
    if not separator or not answer.strip():
        raise ValueError("Expected GSM8K reference to end with a marked final answer")
    return {
        "reference_token_ids": tokenizer.encode(reference, add_special_tokens=False).ids,
        "final_answer_token_ids": tokenizer.encode(" " + answer.strip(), add_special_tokens=False).ids,
    }


def write_rows(path, task, documents, tokenizer):
    encode_targets = encode_arc if task == "arc_challenge" else encode_gsm8k
    with path.open("w", encoding="utf-8") as stream:
        for doc_id, doc in enumerate(documents):
            item = {
                "task": task,
                "doc_id": doc_id,
                "doc_sha256": doc_sha256(doc),
                "question_token_ids": tokenizer.encode(doc["question"], add_special_tokens=False).ids,
                **encode_targets(doc, tokenizer),
            }
            stream.write(json.dumps(item, separators=(",", ":"), ensure_ascii=False) + "\n")


def prepare(inputs, identities, qwen25, output):
    if output.exists():
        raise FileExistsError(output)
    documents = load_items(inputs, identities)
    manifest = {
        "schema_version": 1,
        "software": {"pyarrow": pyarrow.__version__, "tokenizers": tokenizers.__version__},
        "datasets": {
            task: {"repo_id": repo, "revision": revision, "split": "test", "rows": count,
                   "parquet_sha256": sha256(inputs / filename)}
            for task, (repo, revision, filename, count) in DATASETS.items()
        },
        "gsm8k_frozen_document_identities": {"matched": len(documents["gsm8k"]), "source_sha256": sha256(identities)},
        "encoding": {
            "questions": "Raw dataset question text without chat template or few-shot examples",
            "arc_choices": "Each choice text with a leading space",
            "gsm8k_reference": "Raw answer field, including the final result",
            "gsm8k_final_answer": "Trimmed text after the final #### marker with a leading space",
            "add_special_tokens": False,
        },
        "tokenizers": {},
        "outputs": {},
    }
    inputs_by_family = {"qwen25": qwen25, "qwen3": inputs / "qwen3-tokenizer.json"}
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "output"
        staging.mkdir()
        for family, (repo, revision, models) in TOKENIZERS.items():
            path = inputs_by_family[family]
            tokenizer = Tokenizer.from_file(str(path))
            manifest["tokenizers"][family] = {
                "repo_id": repo, "revision": revision, "models": models,
                "tokenizer_json_sha256": sha256(path), "vocab_size": tokenizer.get_vocab_size(),
            }
            for task, rows in documents.items():
                filename = f"{family}-{task}.jsonl"
                write_rows(staging / filename, task, rows, tokenizer)
                manifest["outputs"][filename] = {"rows": len(rows), "sha256": sha256(staging / filename)}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        staging.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="directory with the pinned Parquet and Qwen3 tokenizer files")
    parser.add_argument("--identities", type=Path, required=True, help="historical follow-up rerun-identities.json")
    parser.add_argument("--qwen25-tokenizer", type=Path, required=True, help="pinned Qwen2.5-72B tokenizer.json")
    parser.add_argument("--output", type=Path, required=True, help="new directory for the four JSONL files and manifest")
    args = parser.parse_args()
    prepare(args.inputs, args.identities, args.qwen25_tokenizer, args.output)
