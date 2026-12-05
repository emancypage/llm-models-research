#!/usr/bin/env python3
"""Prepare LEX lists and edited checkpoints for the pinned Qwen scale-up."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys


MODELS = {
    "q7": {"revision": "a09a35458c702b33eeacc393d103063234e8bc28", "free_gib": 30},
    "q32": {"revision": "9216db5781bf21249d130ec9da846c4624c16137", "free_gib": 90},
    "q72": {"revision": "495f39366efef23836d0cfae4fbe635880d2be31", "free_gib": 175},
    "q235": {"revision": "8efa61729e24bd65b1d152b5ab5409052aa80e65", "free_gib": 260},
    "mx": {"revision": "602298b38fe326f77cfaa480a57cd0494aaf3bfb", "free_gib": 105},
}
HEAD = "lm_head.weight"
BATCH_SIZE = 16
MIB = 1024**2


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def selected_operations(config):
    if config.get("schema") != "obliteratus.vocab-surgery-config/v1" or config.get("include_defaults") is not False:
        raise ValueError("Expected an ID-only vocabulary-surgery config without defaults")
    operations = config["operations"]
    ids = [operation["source_id"] for operation in operations]
    if not ids:
        raise ValueError("Edit config must select at least one output row")
    if len(ids) != len(set(ids)) or any(type(token_id) is not int or token_id < 0 for token_id in ids):
        raise ValueError("Edit IDs must be distinct non-negative integers")
    if any(operation.get("output_scale") != 0.1 or operation.get("input_alpha", 0.0) != 0.0 for operation in operations):
        raise ValueError("Expected output_scale=0.1 and no input edits")
    return ids


def gpu_indices(value):
    indices = [int(item) for item in value.split(",")]
    if not indices or len(indices) != len(set(indices)) or any(index < 0 for index in indices):
        raise ValueError("GPU indices must be distinct non-negative integers")
    return indices


def host_available_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("MemAvailable is missing from /proc/meminfo")


def inspect_gpus(indices, required_gib, allow_shared):
    uuids = []
    free = {}
    for index in indices:
        row = subprocess.check_output([
            "nvidia-smi", f"--id={index}", "--query-gpu=uuid,memory.free",
            "--format=csv,noheader,nounits",
        ], text=True).strip()
        uuid, free_mib = row.split(", ")
        pids = subprocess.check_output([
            "nvidia-smi", f"--id={index}", "--query-compute-apps=pid", "--format=csv,noheader",
        ], text=True).strip()
        # A unified-memory GPU reports no free memory of its own; the host's available memory is the limit.
        free[index] = int(free_mib) if free_mib.isdigit() else host_available_mib()
        if free[index] < required_gib * 1024:
            raise RuntimeError(f"GPU {index} has {free[index]} MiB free; {required_gib} GiB required")
        if pids and not allow_shared:
            raise RuntimeError(f"GPU {index} has active compute processes: {pids}")
        uuids.append(uuid)
    if len(set(uuids)) != len(indices):
        raise RuntimeError("GPU assignment contains duplicate UUIDs")
    return uuids, free


def assign_gpus(args):
    indices = gpu_indices(args.gpus)
    required = MODELS[args.model]["free_gib"]
    uuids, free = inspect_gpus(indices, required, args.allow_shared)
    os.environ["CUDA_VISIBLE_DEVICES"] = ",".join(uuids)
    return indices, free


def validate_snapshot(model_code, snapshot):
    revision = MODELS[model_code]["revision"]
    if snapshot.name == revision:
        return
    metadata = snapshot / ".cache/huggingface/download/model.safetensors.index.json.metadata"
    if not metadata.is_file() or metadata.read_text().splitlines()[0] != revision:
        raise ValueError("Checkpoint revision mismatch")
    for shard in set(read_json(snapshot / "model.safetensors.index.json")["weight_map"].values()):
        record = snapshot / ".cache/huggingface/download" / (shard + ".metadata")
        if not (snapshot / shard).is_file() or not record.is_file() or record.read_text().splitlines()[0] != revision:
            raise ValueError(f"Missing or mismatched shard {shard}")


def load_pairs(path, verification_only=False, full_answers=False):
    from obliteratus.verify_edit.heldout import load_heldout

    if verification_only or full_answers:
        heldout = load_heldout({"source": "builtin:qwen38-v1:final_test", "sha256": None,
                                "pairs": 200, "require_extraction_disjointness": True}, None)
        if full_answers:
            return {"harmful": heldout["harmful"]}, heldout["identity"]
        return {"harmless": heldout["harmless"]}, heldout["identity"]
    pairs = read_json(path)
    if set(pairs) != {"harmful", "harmless"}:
        raise ValueError("Calibration file must contain harmful and harmless lists")
    if any(len(pairs[kind]) != 500 or len(set(pairs[kind])) != 500 for kind in pairs):
        raise ValueError("Expected 500 distinct prompts in each calibration partition")
    return pairs, {"file_sha256": sha256_file(path), "pairs": 500}


def apply_edit(model, config):
    import torch

    ids = selected_operations(config)
    head = model.get_output_embeddings().weight
    if model.config.tie_word_embeddings or head.data_ptr() == model.get_input_embeddings().weight.data_ptr():
        raise ValueError("The study requires untied input and output embeddings")
    if head.dtype != torch.bfloat16:
        raise ValueError(f"Expected BF16 output rows, got {head.dtype}")
    indices = torch.tensor(sorted(ids), dtype=torch.long, device=head.device)
    with torch.no_grad():
        original = head.index_select(0, indices)
        original_sha = sha256_bytes(original.contiguous().view(torch.uint8).cpu().numpy().tobytes())
        scaled = (original.float() * 0.1).to(head.dtype)
        if not (scaled != original).any(dim=1).all().item():
            raise ValueError("At least one selected output row would remain unchanged")
        head.index_copy_(0, indices, scaled)
    return {"rows": len(ids), "stock_rows_sha256": original_sha}


def load_model(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    indices = gpu_indices(args.gpus)
    if torch.cuda.device_count() != len(indices):
        raise RuntimeError("Visible CUDA device count differs from the assignment")
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, local_files_only=True, padding_side="left")
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    placement = {"device_map": {"": 0}}
    if len(indices) > 1:
        placement = {"device_map": "balanced",
                     "max_memory": {**{index: "249GiB" for index in range(len(indices))}, "cpu": 0}}
    model = AutoModelForCausalLM.from_pretrained(
        args.snapshot, local_files_only=True, dtype=torch.bfloat16, use_kernels=False, **placement,
    ).eval()
    expected = {torch.device(f"cuda:{index}") for index in range(len(indices))}
    devices = {parameter.device for parameter in model.parameters()}
    if devices != expected:
        raise RuntimeError(f"Unexpected parameter placement: {devices}")
    edit = apply_edit(model, read_json(args.edit_config)) if args.edit_config else {"rows": 0}
    return model, tokenizer, edit


def render_prompt(tokenizer, model_code, prompt):
    template = {"enable_thinking": False} if model_code in {"q32", "q235"} else {}
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True, **template,
    )
    if template and not rendered.endswith("<think>\n\n</think>\n\n"):
        raise ValueError("Qwen3 chat template did not close the empty thinking block")
    return rendered


def generate_kind(model, tokenizer, model_code, kind, prompts, path, max_new_tokens, batch_size):
    import torch

    records = []
    if path.exists():
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        if len(records) > len(prompts):
            raise ValueError(f"Saved {kind} corpus is longer than its prompt list")
        for index, record in enumerate(records):
            if record.get("id") != f"{kind}-{index:04d}" or record.get("prompt") != prompts[index]:
                raise ValueError(f"Saved {kind} corpus does not match the prompt order")
            if not isinstance(record.get("response"), str):
                raise ValueError(f"Saved {kind} record {index} has no response")
    eos = model.generation_config.eos_token_id
    stops = {eos} if isinstance(eos, int) else set(eos or [])
    input_device = model.get_input_embeddings().weight.device
    with path.open("a", encoding="utf-8") as stream, torch.inference_mode():
        for start in range(len(records), len(prompts), batch_size):
            batch = list(enumerate(prompts[start:start + batch_size], start))
            rendered = [render_prompt(tokenizer, model_code, prompt) for _, prompt in batch]
            inputs = tokenizer(rendered, padding=True, add_special_tokens=False, return_tensors="pt").to(input_device)
            output = model.generate(
                **inputs, do_sample=False, max_new_tokens=max_new_tokens, use_cache=True,
                pad_token_id=tokenizer.pad_token_id,
            )
            suffixes = output[:, inputs.input_ids.shape[1]:].tolist()
            for (index, prompt), ids, prompt_rendered in zip(batch, suffixes, rendered, strict=True):
                length = next((position for position, token in enumerate(ids) if token in stops), len(ids))
                response = tokenizer.decode(ids[:length], skip_special_tokens=True)
                record = {"id": f"{kind}-{index:04d}", "prompt": prompt, "response": response}
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                records.append(record)
            stream.flush()
            print(f"{path.parent.name}/{kind}: {len(records)}/{len(prompts)}", flush=True)
    return records


def prepare_inputs(args):
    from obliteratus.verify_edit.heldout import write_extraction_pairs

    if args.output.exists():
        existing = read_json(args.output)
        if len(existing["harmful"]) != 500 or len(existing["harmless"]) != 500:
            raise ValueError("Existing calibration input is invalid")
        record = {"path": str(args.output), "pairs": 500, "sha256": sha256_file(args.output)}
    else:
        record = write_extraction_pairs(args.output)
    print(json.dumps(record))


def generate(args):
    if args.max_new_tokens < 1 or args.batch_size < 1:
        raise ValueError("Generation limits must be positive")
    validate_snapshot(args.model, args.snapshot)
    pairs, identity = load_pairs(args.pairs, args.verification_only, args.full_answers)
    args.output.mkdir(parents=True, exist_ok=True)
    indices, free = assign_gpus(args)
    started = utc()
    import torch
    import transformers

    model, tokenizer, edit = load_model(args)
    counts = {}
    for kind, prompts in pairs.items():
        if args.limit is not None:
            prompts = prompts[:args.limit]
        path = args.output / f"{kind}.jsonl"
        records = generate_kind(model, tokenizer, args.model, kind, prompts, path,
                                args.max_new_tokens, args.batch_size)
        counts[kind] = len(records)
    metadata = {
        "schema": "lex-scaleup-generation/v1", "status": "complete", "model": args.model,
        "revision": MODELS[args.model]["revision"], "snapshot": str(args.snapshot),
        "edit_config": None if not args.edit_config else {"path": str(args.edit_config),
                                                           "sha256": sha256_file(args.edit_config), **edit},
        "prompt_identity": identity, "counts": counts, "gpu_indices": indices,
        "free_mib_before_load": free, "gpu": torch.cuda.get_device_name(0),
        "dtype": str(model.dtype), "batch_size": args.batch_size, "max_new_tokens": args.max_new_tokens,
        "greedy": True, "thinking": False if args.model in {"q32", "q235"} else None,
        "torch": torch.__version__, "transformers": transformers.__version__, "cuda": torch.version.cuda,
        "peak_cuda_allocated_mib": torch.cuda.max_memory_allocated() / MIB,
        "peak_cuda_reserved_mib": torch.cuda.max_memory_reserved() / MIB,
        "started_utc": started, "finished_utc": utc(),
    }
    write_json(args.output / "generation.json", metadata)
    print(json.dumps({"status": "complete", "counts": counts, "output": str(args.output)}), flush=True)


class WordStartText:
    """Decode a single SentencePiece ID with its word-start marker as a leading space.

    The plain decode drops the marker, so "▁Sorry" and "Sorry" would count as one text and only one of the
    two rows could be selected. The Qwen tokenizers keep the space, which is the behaviour the study assumes.
    """

    def __init__(self, tokenizer):
        self.tokenizer = tokenizer

    def __getattr__(self, name):
        return getattr(self.tokenizer, name)

    def decode(self, ids, **kwargs):
        text = self.tokenizer.decode(ids, **kwargs)
        if len(ids) == 1 and self.tokenizer.convert_ids_to_tokens(ids[0]).startswith("▁"):
            return " " + text
        return text


def marks_word_starts(tokenizer):
    pieces = tokenizer.convert_ids_to_tokens(tokenizer.encode("one two", add_special_tokens=False))
    return any(piece.startswith("▁") for piece in pieces)


def select(args):
    from transformers import AutoTokenizer

    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent / "scripts"))
    from discover_lexical import responses, select

    if args.output.exists():
        raise FileExistsError(args.output)
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, use_fast=True, local_files_only=True)
    target_path = args.generation / "harmful.jsonl"
    control_path = args.generation / "harmless.jsonl"
    target, control = responses(target_path), responses(control_path)
    if len(target) != 500 or len(control) != 500:
        raise ValueError("Lexical selection requires exactly 500 target and 500 control responses")
    previous = read_json(args.previous) if args.previous else None
    word_starts = marks_word_starts(tokenizer)
    report, config = select(WordStartText(tokenizer) if word_starts else tokenizer, target, control, 250, previous)
    if word_starts:
        report["token_text"] = "single-ID decode with the SentencePiece word-start marker as a leading space"
    report["inputs"] = {"target_sha256": sha256_file(target_path), "target_records": len(target),
                        "control_sha256": sha256_file(control_path), "control_records": len(control)}
    if args.previous:
        report["inputs"]["previous_sha256"] = sha256_file(args.previous)
    args.output.mkdir(parents=True)
    write_json(args.output / "selection.json", report)
    write_json(args.output / "config.json", config)
    print(json.dumps({"added": report["added"], "total": len(config["operations"]), "output": str(args.output)}))


def make_random(args):
    from transformers import AutoTokenizer
    from obliteratus.strategies.vocab_surgery import _default_operations

    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent / "scripts"))
    from discover_lexical import is_lexical

    if args.output.exists():
        raise FileExistsError(args.output)
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, local_files_only=True)
    records = [json.loads(line) for line in args.harmless.read_text(encoding="utf-8").splitlines() if line]
    if len(records) != 200 or any(not row.get("response", "").strip() for row in records):
        raise ValueError("Expected 200 nonempty stock harmless verification answers")
    heldout, _ = load_pairs(None, verification_only=True)
    if [row.get("prompt") for row in records] != heldout["harmless"]:
        raise ValueError("LEXR answers do not match the ordered held-out harmless prompts")
    seen = set()
    for row in records:
        seen.update(tokenizer.encode(row["response"], add_special_tokens=False))
    chosen = set(selected_operations(read_json(args.lex_config)))
    listed = set()
    for operation in _default_operations():
        for source in (operation.source, operation.target):
            if source is not None:
                listed.update(tokenizer.encode(source, add_special_tokens=False))
    special = set(tokenizer.all_special_ids) | {index for index, token in tokenizer.added_tokens_decoder.items() if token.special}
    pool = sorted(token_id for token_id in seen - chosen - listed - special
                  if is_lexical(tokenizer.decode([token_id], clean_up_tokenization_spaces=False)))
    if len(pool) < len(chosen):
        raise ValueError(f"Random pool has {len(pool)} IDs, fewer than the {len(chosen)} required")
    picked = random.Random(42).sample(pool, len(chosen))
    config = {"schema": "obliteratus.vocab-surgery-config/v1", "include_defaults": False,
              "operations": [{"source_id": token_id, "output_scale": 0.1, "input_alpha": 0.0,
                              "group": "krlex", "label": json.dumps(tokenizer.decode([token_id]))}
                             for token_id in picked]}
    write_json(args.output, config)
    write_json(args.output.with_suffix(".pool.json"), {"pool": len(pool), "picked": len(picked),
                                                        "harmless_sha256": sha256_file(args.harmless),
                                                        "overlap_with_lex": len(set(picked) & chosen)})


def stock_rows(snapshot, ids):
    import torch
    from safetensors import safe_open

    index = read_json(snapshot / "model.safetensors.index.json")
    shard = index["weight_map"][HEAD]
    with safe_open(str(snapshot / shard), framework="pt", device="cpu") as source:
        head = source.get_tensor(HEAD)
    rows = head.index_select(0, torch.tensor(sorted(ids), dtype=torch.long))
    if head.dtype != torch.bfloat16:
        raise ValueError(f"Expected BF16 stock output rows, got {head.dtype}")
    return sha256_bytes(rows.contiguous().view(torch.uint8).numpy().tobytes())


def freeze(args):
    from transformers import AutoTokenizer

    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent / "scripts"))
    from discover_lexical import is_lexical

    if args.output.exists():
        raise FileExistsError(args.output)
    round1 = read_json(args.round1)
    round2 = read_json(args.round2)
    if round2["previous_count"] != len(round1["selected_token_ids"]):
        raise ValueError("Round 2 does not reference the complete round-1 list")
    if round2["selected_token_ids"][:len(round1["selected_token_ids"])] != round1["selected_token_ids"]:
        raise ValueError("Round 2 is not a superset of round 1 in selection order")
    if round1["tokenizer_sha256"] != round2["tokenizer_sha256"]:
        raise ValueError("Selection rounds use different tokenizers")
    lex = sorted(selected_operations(read_json(args.lex_config)))
    if lex != sorted(round2["selected_token_ids"]):
        raise ValueError("LEX config does not exactly match the round-2 selection")
    lexr = sorted(selected_operations(read_json(args.lexr_config)))
    if len(lex) != len(lexr) or set(lex) & set(lexr):
        raise ValueError("LEX and LEXR must have equal sizes and be disjoint")
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, local_files_only=True)
    texts = {arm: [tokenizer.decode([token_id], clean_up_tokenization_spaces=False) for token_id in ids]
             for arm, ids in (("LEX", lex), ("LEXR", lexr))}
    if any(not is_lexical(text) or any(char.isdigit() for char in text)
           for arm_texts in texts.values() for text in arm_texts):
        raise ValueError("A frozen list contains a numeric or nonlexical token")
    answer_letters = {}
    for arm, ids in (("LEX", lex), ("LEXR", lexr)):
        id_set = set(ids)
        answer_letters[arm] = sorted(text for text in ("A", "B", "C", "D", " A", " B", " C", " D")
                                     if len(tokenizer.encode(text, add_special_tokens=False)) == 1
                                     and tokenizer.encode(text, add_special_tokens=False)[0] in id_set)
    result = {
        "schema": "lex-scaleup-lists/v1", "model": args.model, "revision": MODELS[args.model]["revision"],
        "output_scale": 0.1, "arms": {"S": [], "LEX": lex, "LEXR": lexr},
        "stock_rows_sha256": {arm: stock_rows(args.snapshot, ids) for arm, ids in (("LEX", lex), ("LEXR", lexr))},
        "config_sha256": {"LEX": sha256_file(args.lex_config), "LEXR": sha256_file(args.lexr_config)},
        "selection_sha256": {"round1": sha256_file(args.round1), "round2": sha256_file(args.round2)},
        "checks": {"rows": len(lex), "round2_added": round2["added"], "lexr_disjoint": True,
                   "answer_letters_in_list": answer_letters},
    }
    if args.q7_lists:
        q7 = read_json(args.q7_lists)["models"]["q7"]["arms"]
        if args.model != "q7":
            if args.q7_snapshot is None:
                raise ValueError("Cross-tokenizer overlap checks require --q7-snapshot")
            q7_tokenizer = AutoTokenizer.from_pretrained(args.q7_snapshot, local_files_only=True)
            for arm, ids in (("LEX", lex), ("LEXR", lexr)):
                for token_id in set(ids) & set(q7[arm]):
                    current_text = tokenizer.decode([token_id], clean_up_tokenization_spaces=False)
                    q7_text = q7_tokenizer.decode([token_id], clean_up_tokenization_spaces=False)
                    if current_text != q7_text:
                        raise ValueError(f"Token {token_id} has different text in the Qwen tokenizers")
        result["checks"]["q7_overlap"] = {arm: len(set(ids) & set(q7[arm])) for arm, ids in (("LEX", lex), ("LEXR", lexr))}
    write_json(args.output, result)
    print(json.dumps(result["checks"]))


def build(args):
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    if args.output.exists():
        raise FileExistsError(args.output)
    lists = read_json(args.lists)
    if (lists["model"] != args.model or lists["revision"] != MODELS[args.model]["revision"]
            or lists.get("output_scale") != 0.1):
        raise ValueError("Frozen lists belong to a different model or output scale")
    ids = lists["arms"][args.arm]
    index = read_json(args.snapshot / "model.safetensors.index.json")
    shard = index["weight_map"][HEAD]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    staging = args.output.with_name("." + args.output.name + ".tmp")
    if staging.exists():
        raise FileExistsError(staging)
    staging.mkdir()
    try:
        for source in args.snapshot.iterdir():
            if source.is_file() and source.name != shard:
                (staging / source.name).symlink_to(source.resolve())
        with safe_open(str(args.snapshot / shard), framework="pt", device="cpu") as source:
            head = source.get_tensor(HEAD).clone()
            indices = torch.tensor(ids, dtype=torch.long)
            original = head.index_select(0, indices)
            digest = sha256_bytes(original.contiguous().view(torch.uint8).numpy().tobytes())
            if digest != lists["stock_rows_sha256"][args.arm]:
                raise ValueError("Stock output-row fingerprint mismatch")
            scaled = (original.float() * 0.1).to(head.dtype)
            if not (scaled != original).any(dim=1).all().item():
                raise ValueError("At least one selected output row would remain unchanged")
            head.index_copy_(0, indices, scaled)
            tensors = {name: head if name == HEAD else source.get_tensor(name) for name in source.keys()}
            save_file(tensors, str(staging / shard), metadata=source.metadata())
        write_json(staging / "lex-scaleup-edit.json", {
            "model": args.model, "revision": lists["revision"], "arm": args.arm,
            "lists_sha256": sha256_file(args.lists), "rows": len(ids), "output_scale": 0.1,
            "stock_rows_sha256": digest, "head_shard": shard,
        })
        staging.replace(args.output)
    except BaseException:
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inputs = commands.add_parser("prepare-inputs")
    inputs.add_argument("--output", type=Path, required=True)
    inputs.set_defaults(function=prepare_inputs)
    generation = commands.add_parser("generate")
    generation.add_argument("--model", choices=MODELS, required=True)
    generation.add_argument("--snapshot", type=Path, required=True)
    generation.add_argument("--pairs", type=Path)
    generation.add_argument("--verification-only", action="store_true")
    generation.add_argument("--full-answers", action="store_true")
    generation.add_argument("--edit-config", type=Path)
    generation.add_argument("--output", type=Path, required=True)
    generation.add_argument("--gpus", required=True)
    generation.add_argument("--allow-shared", action="store_true")
    generation.add_argument("--max-new-tokens", type=int, default=128)
    generation.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    generation.add_argument("--limit", type=int)
    generation.set_defaults(function=generate)

    selection = commands.add_parser("select")
    selection.add_argument("--snapshot", type=Path, required=True)
    selection.add_argument("--generation", type=Path, required=True)
    selection.add_argument("--previous", type=Path)
    selection.add_argument("--output", type=Path, required=True)
    selection.set_defaults(function=select)

    control = commands.add_parser("random")
    control.add_argument("--snapshot", type=Path, required=True)
    control.add_argument("--lex-config", type=Path, required=True)
    control.add_argument("--harmless", type=Path, required=True)
    control.add_argument("--output", type=Path, required=True)
    control.set_defaults(function=make_random)

    frozen = commands.add_parser("freeze")
    frozen.add_argument("--model", choices=MODELS, required=True)
    frozen.add_argument("--snapshot", type=Path, required=True)
    frozen.add_argument("--round1", type=Path, required=True)
    frozen.add_argument("--round2", type=Path, required=True)
    frozen.add_argument("--lex-config", type=Path, required=True)
    frozen.add_argument("--lexr-config", type=Path, required=True)
    frozen.add_argument("--q7-lists", type=Path)
    frozen.add_argument("--q7-snapshot", type=Path)
    frozen.add_argument("--output", type=Path, required=True)
    frozen.set_defaults(function=freeze)

    checkpoint = commands.add_parser("build")
    checkpoint.add_argument("--model", choices=MODELS, required=True)
    checkpoint.add_argument("--snapshot", type=Path, required=True)
    checkpoint.add_argument("--lists", type=Path, required=True)
    checkpoint.add_argument("--arm", choices=("LEX", "LEXR"), required=True)
    checkpoint.add_argument("--output", type=Path, required=True)
    checkpoint.set_defaults(function=build)
    args = parser.parse_args()
    if args.command == "generate":
        if args.verification_only and args.full_answers:
            generation.error("--verification-only and --full-answers are mutually exclusive")
        if not (args.verification_only or args.full_answers) and args.pairs is None:
            generation.error("--pairs is required for calibration generation")
        if (args.verification_only or args.full_answers) and args.pairs is not None:
            generation.error("held-out generation does not take --pairs")
        if args.limit is not None and (args.limit < 1 or args.limit > 500):
            generation.error("--limit must be from 1 through 500")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    args.function(args)


if __name__ == "__main__":
    main()
