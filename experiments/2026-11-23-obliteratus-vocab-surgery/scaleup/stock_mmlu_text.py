"""Generate and score answers of the stock model or an edited arm on the frozen MMLU option-text release."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

from lex_scaleup import apply_edit, sha256_file
from score_mmlu_response_pilot import automatic_grade


MODELS = {
    "q32": ("Qwen3-32B", "9216db5781bf21249d130ec9da846c4624c16137"),
    "q72": ("Qwen2.5-72B-Instruct", "495f39366efef23836d0cfae4fbe635880d2be31"),
    "q235": ("Qwen3-235B-A22B", "8efa61729e24bd65b1d152b5ab5409052aa80e65"),
    "mx": ("Mixtral-8x7B-Instruct-v0.1", "602298b38fe326f77cfaa480a57cd0494aaf3bfb"),
}
DATASET_HASH = "21bea4239450c37745ec91c95820e04e1af26d0988ab0694d16d72ef334cc878"
BATCH_SIZE = 16
MAX_NEW_TOKENS = 48


def utc():
    return datetime.now(timezone.utc).isoformat()


def read_items(archive):
    with zipfile.ZipFile(archive) as source:
        contents = source.read("mmlu-option-text-test.jsonl")
    if hashlib.sha256(contents).hexdigest() != DATASET_HASH:
        raise ValueError("Unexpected MMLU question file")
    items = [json.loads(line) for line in contents.splitlines()]
    if len(items) != 1418 or len({row["item_id"] for row in items}) != len(items):
        raise ValueError("Unexpected item count or duplicate item ID")
    return items


def item_prompt(item, answer_format):
    if answer_format == "text":
        return item["prompt"]
    expected = item["question"] + "\n\n" + "\n".join(item["choices"]) + (
        "\n\nState the correct answer in a short phrase. Reply with only the answer text."
    )
    if item["prompt"] != expected or len(item["choices"]) != 4:
        raise ValueError(f"Unexpected option-text prompt: {item['item_id']}")
    options = "\n".join(f"{letter}. {choice}" for letter, choice in zip("ABCD", item["choices"], strict=True))
    return item["question"] + "\n\n" + options + "\n\nReply with only the letter of the correct option."


def select_cards(indices, allow_shared):
    uuids = []
    for index in indices:
        command = ["nvidia-smi", f"--id={index}"]
        row = subprocess.check_output(command + [
            "--query-gpu=uuid,memory.free", "--format=csv,noheader,nounits",
        ], text=True).strip()
        uuid, free = row.split(", ")
        pids = subprocess.check_output(command + [
            "--query-compute-apps=pid", "--format=csv,noheader",
        ], text=True).strip()
        if (pids and not allow_shared) or int(free) < 260_000:
            raise RuntimeError(f"GPU {index} is occupied")
        uuids.append(uuid)
    if len(set(uuids)) != len(indices):
        raise ValueError("Duplicate GPU")
    os.environ["CUDA_VISIBLE_DEVICES"] = ",".join(uuids)


def generate(args):
    started = utc()
    name, revision = MODELS[args.model]
    indices = args.gpus.split(",")
    select_cards(indices, args.allow_shared)
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if torch.cuda.device_count() != len(indices):
        raise RuntimeError("CUDA device count differs from the assignment")
    snapshot = args.snapshot
    if snapshot.name != revision:
        metadata = snapshot / ".cache/huggingface/download/model.safetensors.index.json.metadata"
        if metadata.read_text().splitlines()[0] != revision:
            raise ValueError("Checkpoint revision mismatch")
        for shard in set(json.loads((snapshot / "model.safetensors.index.json").read_bytes())["weight_map"].values()):
            record = snapshot / ".cache/huggingface/download" / (shard + ".metadata")
            if not (snapshot / shard).is_file() or record.read_text().splitlines()[0] != revision:
                raise ValueError(f"Missing or mismatched shard {shard}")
    items = read_items(args.dataset)[args.part::args.parts]
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, padding_side="left")
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    config = {"device_map": {"": 0}}
    if len(indices) > 1:
        config = {"device_map": "balanced", "max_memory": {**{i: "249GiB" for i in range(len(indices))}, "cpu": 0}}
    model = AutoModelForCausalLM.from_pretrained(
        snapshot, local_files_only=True, dtype=torch.bfloat16, use_kernels=False, **config,
    ).eval()
    devices = {param.device for param in model.parameters()}
    if devices != {torch.device(f"cuda:{i}") for i in range(len(indices))}:
        raise RuntimeError(f"Unexpected parameter placement: {devices}")
    edit = None
    if args.edit_config:
        edit = {"path": str(args.edit_config), "sha256": sha256_file(args.edit_config),
                **apply_edit(model, json.loads(args.edit_config.read_text()))}
    eos = model.generation_config.eos_token_id
    stops = {eos} if isinstance(eos, int) else set(eos or [])
    template = {"enable_thinking": False} if args.model in {"q32", "q235"} else {}
    prefix = f"{args.model}-{args.part}"
    raw_path = args.run / f"{prefix}.raw.jsonl"
    records = []
    generation_started = utc()
    print(f"{prefix} loaded on GPU {args.gpus}", flush=True)
    with raw_path.open("x", encoding="utf-8") as raw, torch.inference_mode():
        for pos in range(0, len(items), BATCH_SIZE):
            batch = items[pos:pos + BATCH_SIZE]
            prompts = [tokenizer.apply_chat_template(
                [{"role": "user", "content": item_prompt(item, args.format)}], tokenize=False,
                add_generation_prompt=True, **template,
            ) for item in batch]
            if template and any(not prompt.endswith("<think>\n\n</think>\n\n") for prompt in prompts):
                raise RuntimeError("Qwen3 prompt template did not close the thinking block")
            inputs = tokenizer(prompts, padding=True, add_special_tokens=False, return_tensors="pt").to(
                model.get_input_embeddings().weight.device
            )
            generated = model.generate(
                **inputs, do_sample=False, max_new_tokens=MAX_NEW_TOKENS, use_cache=True,
                pad_token_id=tokenizer.pad_token_id,
            )
            suffixes = generated[:, inputs.input_ids.shape[1]:].tolist()
            for item, ids, prompt in zip(batch, suffixes, prompts, strict=True):
                length = next((i for i, t in enumerate(ids) if t in stops), len(ids))
                answer = tokenizer.decode(ids[:length], skip_special_tokens=True)
                correct, method = automatic_grade({"response": answer, "format": args.format}, item)
                record = {
                    "item_id": item["item_id"], "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                    "grade": correct, "method": method, "tokens": length,
                    "hit_length_limit": length == MAX_NEW_TOKENS,
                }
                records.append(record)
                raw.write(json.dumps({**record, "response": answer}, ensure_ascii=False) + "\n")
            raw.flush()
            if pos == 0 or len(records) % 128 == 0:
                print(f"{prefix} generated {len(records)}/{len(items)}", flush=True)
    result = {
        "model": name, "revision": revision, "arm": args.arm, "edit_config": edit,
        "dataset_sha256": DATASET_HASH, "format": args.format, "part": args.part,
        "parts": args.parts, "gpu_indices": indices, "gpu": torch.cuda.get_device_name(),
        "started_utc": started, "generation_started_utc": generation_started, "finished_utc": utc(),
        "torch": torch.__version__, "transformers": transformers.__version__, "cuda": torch.version.cuda,
        "dtype": str(model.dtype), "attention": model.config._attn_implementation,
        "experts": getattr(model.config, "_experts_implementation", None), "use_hub_kernels": False,
        "batch_size": BATCH_SIZE, "max_new_tokens": MAX_NEW_TOKENS, "greedy": True, "few_shot": 0,
        "chat_template_kwargs": template, "count": len(records), "grades": dict(Counter(r["method"] for r in records)),
        "records": records,
    }
    out = args.run / f"{prefix}.json"
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False) + "\n")
    temp.rename(out)
    print(f"{prefix} completed {len(records)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--format", choices=("text", "letter"), default="text")
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--gpus", required=True)
    parser.add_argument("--part", type=int, required=True)
    parser.add_argument("--parts", type=int, required=True)
    parser.add_argument("--arm", choices=("S", "LEX", "LEXR"), default="S")
    parser.add_argument("--edit-config", type=Path)
    parser.add_argument("--allow-shared", action="store_true")
    args = parser.parse_args()
    if (args.arm == "S") != (args.edit_config is None):
        parser.error("--edit-config is required for an edited arm and not accepted for S")
    if not 0 <= args.part < args.parts:
        parser.error("--part must identify one of the specified parts")
    generate(args)


if __name__ == "__main__":
    main()
