"""Load the frozen study inputs and reproduce output-row edits on a fresh checkpoint."""

import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile


HERE = Path(__file__).resolve().parent
INPUT_DIR = HERE / "inputs"
MANIFEST = INPUT_DIR / "manifest.json"
HEAD = "lm_head.weight"
ARMS = {"q7": ("S", "D500", "KR500"), "l8": ("S", "D500", "D490")}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_inputs():
    manifest = read_json(MANIFEST)
    for name, expected in manifest["files"].items():
        data = (INPUT_DIR / name).read_bytes()
        if len(data) != expected["bytes"] or hashlib.sha256(data).hexdigest() != expected["sha256"]:
            raise ValueError(f"Frozen input differs from the manifest: {name}")
    corpus = (HERE / "feasibility-pairs.jsonl").read_bytes()
    if hashlib.sha256(corpus).hexdigest() != manifest["feasibility_pairs_sha256"]:
        raise ValueError("Feasibility corpus differs from the frozen version")
    inventory = read_json(INPUT_DIR / "inventory.json")
    for model_key in ARMS:
        for arm in ("D500", "KR500"):
            if len(inventory[model_key][arm]) != 500:
                raise ValueError(f"Expected 500 rows in {model_key}/{arm}")
        if inventory[model_key]["D500"].keys() & inventory[model_key]["KR500"].keys():
            raise ValueError(f"Selected and random token lists overlap for {model_key}")
    numbers = sorted(int(idx) for idx, token in inventory["l8"]["D500"].items()
                     if token.strip().isascii() and token.strip().isdigit())
    if len(numbers) != 10 or numbers != manifest["restored_l8_token_ids"]:
        raise ValueError("Numeric-row restoration differs from the historical inventory")
    identities = read_json(INPUT_DIR / "gsm8k-identities.json")
    if [item["doc_id"] for item in identities] != list(range(400)):
        raise ValueError("Expected the first 400 GSM8K test item identities")
    with (INPUT_DIR / "quality-items.csv").open(newline="") as stream:
        scores = [row for row in csv.DictReader(stream) if row["model"] == "l8" and row["test"] == "gsm1024"]
    if sorted(int(row["doc_id"]) for row in scores) != list(range(400)):
        raise ValueError("Expected one historical score per matched GSM8K item")
    totals = tuple(sum(int(row[arm]) for row in scores) for arm in ("S", "D500"))
    if totals != (341, 292):
        raise ValueError(f"Unexpected historical GSM8K scores: {totals}")
    return manifest


def selected_ids(model_key, arm, manifest):
    if arm not in ARMS[model_key]:
        raise ValueError(f"Unsupported condition: {model_key}/{arm}")
    if arm == "S":
        return []
    source_arm = "D500" if arm == "D490" else arm
    rows = read_json(INPUT_DIR / "inventory.json")[model_key][source_arm]
    ids = set(map(int, rows))
    if arm == "D490":
        ids.difference_update(manifest["restored_l8_token_ids"])
    return sorted(ids)


def ensure_snapshot(model_key, cache_dir):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    model = validate_inputs()["models"][model_key]
    kwargs = dict(repo_id=model["repo_id"], revision=model["revision"],
                  cache_dir=str(Path(cache_dir) / "hub"),
                  allow_patterns=["*.safetensors", "*.json", "*.txt", "*.model", "*.jinja"],
                  token=os.environ.get("HF_TOKEN") or False)
    try:
        path = Path(snapshot_download(**kwargs, local_files_only=True))
        index = read_json(path / "model.safetensors.index.json")
        required = {"tokenizer_config.json", "tokenizer.json", "config.json", "generation_config.json"}
        required.update(index["weight_map"].values())
        if all((path / name).is_file() for name in required):
            return path
    except (LocalEntryNotFoundError, FileNotFoundError):
        pass
    return Path(snapshot_download(**kwargs))


def ensure_dataset(cache_dir):
    from datasets import load_dataset

    spec = validate_inputs()["datasets"]["gsm8k"]
    cache = Path(cache_dir) / "datasets"
    splits = load_dataset(spec["repo_id"], spec["config"], revision=spec["revision"],
                          cache_dir=str(cache))
    for name in ("train", "test"):
        if len(splits[name]) != spec[f"{name}_items"]:
            raise ValueError(f"Unexpected {name} split size for pinned GSM8K")
    return cache


def apply_output_rows(weight, ids, expected_sha, scale):
    import torch

    if weight.dtype != torch.bfloat16:
        raise ValueError(f"Expected BF16 output weights, got {weight.dtype}")
    with torch.no_grad():
        indices = torch.tensor(ids, dtype=torch.long, device=weight.device)
        original = weight.index_select(0, indices)
        digest = hashlib.sha256(original.contiguous().view(torch.uint8).cpu().numpy().tobytes()).hexdigest()
        if digest != expected_sha:
            raise ValueError("Stock output-row fingerprint differs from the historical checkpoint")
        if scale != 1.0:
            scaled = (original.float() * scale).to(weight.dtype)
            if not (scaled != original).any(dim=1).all().item():
                raise ValueError("At least one selected row would remain unchanged")
            weight.index_copy_(0, indices, scaled)


def apply_condition(weight, model_key, arm, manifest):
    ids = selected_ids(model_key, arm, manifest)
    check_arm = "D500" if arm == "S" else arm
    check_ids = selected_ids(model_key, check_arm, manifest)
    expected = manifest["models"][model_key]["stock_output_rows_sha256"][check_arm]
    apply_output_rows(weight, check_ids, expected, manifest["output_scale"] if ids else 1.0)
    return len(ids)


def check_template(template, spec):
    if not isinstance(template, str) or hashlib.sha256(template.encode()).hexdigest() != spec["chat_template_sha256"]:
        raise ValueError("Chat template differs from the original study")


def load_model(model_key, arm, cache_dir):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    manifest = validate_inputs()
    spec = manifest["models"][model_key]
    path = ensure_snapshot(model_key, cache_dir)
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    check_template(tokenizer.chat_template, spec)
    if "pad_token" in spec:
        tokenizer.pad_token = spec["pad_token"]
        if tokenizer.pad_token_id != spec["pad_token_id"]:
            raise ValueError("Historical pad token ID differs")
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16,
                                                  device_map="cuda", local_files_only=True).eval()
    head = model.get_output_embeddings().weight
    if model.config.tie_word_embeddings or head.data_ptr() == model.get_input_embeddings().weight.data_ptr():
        raise ValueError("Study requires separate input and output matrices")
    count = apply_condition(head, model_key, arm, manifest)
    metadata = {"model": spec["repo_id"], "revision": spec["revision"], "arm": arm,
                "output_rows_changed": count, "input_rows_changed": 0,
                "output_scale": manifest["output_scale"] if count else 1.0,
                "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest()}
    return model, tokenizer, metadata


def prepare_checkpoint(model_key, arm, stock_snapshot, output_dir):
    from safetensors import safe_open
    from safetensors.torch import save_file

    manifest = validate_inputs()
    ids = selected_ids(model_key, arm, manifest)
    spec = manifest["models"][model_key]
    stock = Path(stock_snapshot).resolve()
    output = Path(output_dir)
    if output.exists():
        raise FileExistsError(output)
    if read_json(stock / "config.json")["tie_word_embeddings"]:
        raise ValueError("Study requires an untied output matrix")
    index = read_json(stock / "model.safetensors.index.json")
    shard = index["weight_map"][HEAD]
    tok = read_json(stock / "tokenizer_config.json")
    template_file = stock / "chat_template.jinja"
    check_template(template_file.read_text() if template_file.is_file() else tok.get("chat_template"), spec)
    if "pad_token" in spec:
        if tok["added_tokens_decoder"][str(spec["pad_token_id"])]["content"] != spec["pad_token"]:
            raise ValueError("Historical pad token missing from the stock tokenizer")
        tok["pad_token"] = spec["pad_token"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        target = Path(staging) / "checkpoint"
        target.mkdir()
        for file in stock.iterdir():
            if file.is_file() and file.name != "tokenizer_config.json" and not (ids and file.name == shard):
                (target / file.name).symlink_to(file.resolve())
        (target / "tokenizer_config.json").write_text(json.dumps(tok, ensure_ascii=False) + "\n")
        with safe_open(str(stock / shard), framework="pt", device="cpu") as source:
            head = source.get_tensor(HEAD)
            if ids:
                # Cloning prevents writes through the stock file's memory mapping.
                head = head.clone()
            apply_condition(head, model_key, arm, manifest)
            if ids:
                tensors = {name: head if name == HEAD else source.get_tensor(name) for name in source.keys()}
                save_file(tensors, str(target / shard), metadata=source.metadata())
        target.rename(output)
    return output


if __name__ == "__main__":
    manifest = validate_inputs()
    print(json.dumps({"study": manifest["study"], "verified_files": list(manifest["files"]),
                      "rows": {key: {arm: len(selected_ids(key, arm, manifest)) for arm in arms}
                               for key, arms in ARMS.items()}}, indent=2))
