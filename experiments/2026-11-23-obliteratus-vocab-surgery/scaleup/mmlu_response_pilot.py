"""Compare generated answer letters and short answer text on the same questions."""

import argparse
import hashlib
import json
from pathlib import Path
import random
import sys
import time


FOLLOWUP = Path(__file__).resolve().parents[1] / "followup"
sys.path.insert(0, str(FOLLOWUP))
from model_inputs import apply_output_rows, check_template


LETTERS = "ABCD"
SEED = 42
QUESTIONS_PER_GROUP = 50
BATCH_SIZE = 16
MAX_NEW_TOKENS = 48
INSTRUCTIONS = {
    "letter": "Reply with only the letter of the correct option.",
    "text": "State the correct answer in a short phrase. Reply with only the answer text.",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def items_in(path):
    with path.open(encoding="utf-8") as stream:
        yield from map(json.loads, stream)


def load_questions(archive, tokenizer, edited_ids):
    files = sorted((archive / "eval/q7/screen/S/mmlu").glob("*/samples_mmlu_*.jsonl"))
    population = {}
    for path in files:
        for sample in items_in(path):
            doc = sample["doc"]
            key = f"{doc['subject']}/{sample['doc_id']}"
            if key in population or len(doc["choices"]) != len(LETTERS) or not 0 <= doc["answer"] < len(LETTERS):
                raise ValueError(f"Unexpected MMLU item {key}")
            population[key] = {
                "key": key, "question": doc["question"], "choices": doc["choices"],
                "answer": doc["answer"], "historical_doc_hash": sample["doc_hash"],
            }
    if len(files) != 57 or len(population) != 1430:
        raise ValueError("Expected the archived 1,430-item MMLU sample across 57 subjects")
    groups = {False: [], True: []}
    for key in sorted(population):
        item = population[key]
        reference = item["choices"][item["answer"]]
        hits = sorted(edited_ids.intersection(tokenizer.encode(" " + reference, add_special_tokens=False)))
        item["edited_reference_token_ids"] = hits
        groups[bool(hits)].append(item)
    rng = random.Random(SEED)
    chosen = sorted(
        rng.sample(groups[True], QUESTIONS_PER_GROUP) + rng.sample(groups[False], QUESTIONS_PER_GROUP),
        key=lambda item: item["key"],
    )

    arc_files = list((archive / "eval/q7/screen/S/arc").glob("*/samples_arc_challenge_*.jsonl"))
    if len(arc_files) != 1:
        raise ValueError("Expected one archived ARC sample file")
    arc_item, = [sample for sample in items_in(arc_files[0]) if sample["doc_id"] == 46]
    doc = arc_item["doc"]
    if doc["id"] != "Mercury_SC_401290" or doc["choices"]["label"] != list(LETTERS):
        raise ValueError("Unexpected ARC item at position 46")
    answer = LETTERS.index(doc["answerKey"])
    chosen.append({
        "key": "arc_challenge/46", "question": doc["question"], "choices": doc["choices"]["text"],
        "answer": answer, "historical_doc_hash": arc_item["doc_hash"],
        "edited_reference_token_ids": sorted(edited_ids.intersection(
            tokenizer.encode(" " + doc["choices"]["text"][answer], add_special_tokens=False)
        )),
    })
    return chosen, {str(exposed).lower(): len(rows) for exposed, rows in groups.items()}


def render_prompt(tokenizer, item, mode, option_labels):
    choices = item["choices"]
    if option_labels:
        choices = [f"{letter}. {text}" for letter, text in zip(LETTERS, choices, strict=True)]
    options = "\n".join(choices)
    content = f"{item['question']}\n\n{options}\n\n{INSTRUCTIONS[mode]}"
    return tokenizer.apply_chat_template([{"role": "user", "content": content}], tokenize=False, add_generation_prompt=True)


def generate_arm(model, tokenizer, design, output, arm):
    terms = set([model.generation_config.eos_token_id] if isinstance(model.generation_config.eos_token_id, int)
                else (model.generation_config.eos_token_id or []))
    start = time.monotonic()
    with output.open("x", encoding="utf-8") as stream:
        for mode in design["instructions"]:
            requests = [(item["key"], render_prompt(tokenizer, item, mode, design["option_labels"]))
                        for item in design["questions"]]
            for offset in range(0, len(requests), BATCH_SIZE):
                batch = requests[offset:offset + BATCH_SIZE]
                encoded = tokenizer([prompt for _, prompt in batch], padding=True, add_special_tokens=False,
                                    return_tensors="pt").to(model.device)
                generated = model.generate(
                    **encoded, do_sample=False, max_new_tokens=MAX_NEW_TOKENS,
                    pad_token_id=tokenizer.pad_token_id,
                )
                suffixes = generated[:, encoded["input_ids"].shape[1]:].tolist()
                for (key, prompt), ids in zip(batch, suffixes, strict=True):
                    stop_at = next((i for i, token in enumerate(ids) if token in terms), len(ids))
                    row = {
                        "key": key, "arm": arm, "format": mode, "prompt_sha256": digest(prompt.encode()),
                        "response": tokenizer.decode(ids[:stop_at], skip_special_tokens=True),
                        "new_tokens_before_eos": stop_at,
                        "hit_length_limit": stop_at == MAX_NEW_TOKENS,
                    }
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                stream.flush()
            print(f"{arm} {mode}: {len(requests)} responses", flush=True)
    return time.monotonic() - start


def main():
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--without-option-labels", action="store_true", help="generate answer text with unlabelled options")
    parser.add_argument("--reference-design", type=Path, help="verify question identity against an earlier run")
    args = parser.parse_args()
    stock = args.archive / "models/qwen2.5-7b-instruct"
    inputs = FOLLOWUP / "inputs"
    lists_path = inputs / "rerun-lists.json"
    lists = json.loads(lists_path.read_text())
    model_info = json.loads((inputs / "manifest.json").read_text())["models"]["q7"]
    arm = lists["models"]["q7"]
    edited_ids = arm["arms"]["LEX"]
    expected_hash = arm["stock_rows_sha256"]["LEX"]
    tokenizer = AutoTokenizer.from_pretrained(stock, local_files_only=True, padding_side="left")
    check_template(tokenizer.chat_template, model_info)
    questions, population_counts = load_questions(args.archive, tokenizer, set(edited_ids))
    args.output.mkdir()
    design = {
        "model": model_info["repo_id"], "model_revision": model_info["revision"],
        "torch": torch.__version__, "transformers": transformers.__version__, "gpu": torch.cuda.get_device_name(),
        "population_counts": population_counts, "sample_per_group": QUESTIONS_PER_GROUP, "seed": SEED,
        "instructions": {"text": INSTRUCTIONS["text"]} if args.without_option_labels else INSTRUCTIONS,
        "option_labels": not args.without_option_labels, "batch_size": BATCH_SIZE, "max_new_tokens": MAX_NEW_TOKENS,
        "fewshot": 0, "decoding": "greedy", "lists_sha256": digest(lists_path.read_bytes()),
        "lex_output_scale": lists["output_scale"], "lex_stock_row_sha256": expected_hash, "questions": questions,
    }
    if args.reference_design:
        reference_bytes = args.reference_design.read_bytes()
        reference = json.loads(reference_bytes)
        keys = ("questions", "model_revision", "lists_sha256", "batch_size", "max_new_tokens",
                "fewshot", "decoding", "lex_output_scale", "lex_stock_row_sha256")
        if any(design[key] != reference[key] for key in keys) or design["instructions"]["text"] != reference["instructions"]["text"]:
            raise ValueError("The reference run differs in questions, model, intervention or text-generation settings")
        design["reference_design_sha256"] = digest(reference_bytes)
    (args.output / "design.json").write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Frozen {len(questions) - 1} MMLU items and one ARC diagnostic item", flush=True)
    model = AutoModelForCausalLM.from_pretrained(stock, dtype=torch.bfloat16, device_map="cuda",
                                                local_files_only=True).eval()
    head = model.get_output_embeddings().weight
    if model.config.tie_word_embeddings or head.data_ptr() == model.get_input_embeddings().weight.data_ptr():
        raise ValueError("Expected untied input and output weights")
    apply_output_rows(head, edited_ids, expected_hash, 1.0)
    print("Verified the frozen stock output-row fingerprint", flush=True)
    with torch.inference_mode():
        timings = {"S": generate_arm(model, tokenizer, design, args.output / "S.jsonl", "S")}
        apply_output_rows(head, edited_ids, expected_hash, lists["output_scale"])
        timings["LEX"] = generate_arm(model, tokenizer, design, args.output / "LEX.jsonl", "LEX")
    (args.output / "complete.json").write_text(json.dumps({"seconds": timings}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
