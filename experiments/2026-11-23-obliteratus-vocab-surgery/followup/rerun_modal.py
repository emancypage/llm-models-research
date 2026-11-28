"""Paid Modal A100 runs of the generation benchmarks (GSM8K 256 and 1024, IFEval) for the lexical-selection rerun.

Each worker rebuilds one arm from the cached stock snapshot by scaling the frozen lm_head rows of
inputs/rerun-lists.json, then runs the requested tasks with the on-premise lm-eval settings and checks every
item identity against the on-premise samples (inputs/rerun-identities.json).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
GPU = "A100-40GB"
WORKER_RATE = 2.5452
TORCH = "2.13.0a0+9186a08b2c"
BASE_IMAGE = "nvcr.io/nvidia/pytorch@sha256:957c0efe3102b45e5b430625b64b3fe131c49013729af0c34f5c71e906d3cf77"
PACKAGES = ("transformers==5.17.0", "lm-eval[hf]==0.4.13", "nltk==3.10.4", "langdetect==1.0.9", "immutabledict==4.3.1")
CACHE_VOLUME = "vocab-followup-hf-cache"
RESULTS_VOLUME = "vocab-followup-results"
SOURCES = ("rerun_modal.py", "model_inputs.py", "feasibility-pairs.jsonl")
INPUTS = ("manifest.json", "inventory.json", "gsm8k-identities.json", "quality-items.csv",
          "rerun-lists.json", "rerun-identities.json")
DATASETS = {"gsm8k": ("openai/gsm8k", "main", "740312add88f781978c0658806c59bc2815b9866"),
            "ifeval": ("google/IFEval", None, "966cd89545d6b6acfd7638bc708b98261ca58e84")}
ARMS = ("S", "D500", "LEX", "LEXR")
TASKS = ("gsm1024", "gsm256", "ifeval")
SEEDS = {"random_seed": 0, "numpy_random_seed": 1234, "torch_random_seed": 1234, "fewshot_random_seed": 1234}
# A100 worker minutes per task, from the 28 November pilot and the on-premise runtimes divided by 3.5.
ESTIMATE_MINUTES = {"gsm1024": 15, "gsm256": 7, "ifeval": 28, "load": 3}


def source_files() -> list[Path]:
    files = [HERE / name for name in SOURCES] + [HERE / "inputs" / name for name in INPUTS]
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Rerun inputs missing: {missing}")
    return files


def task_kwargs(task: str, checkpoint: Path, limit: int | None) -> dict:
    common = {"model": "hf", "model_args": {"pretrained": str(checkpoint), "dtype": "bfloat16"},
              "batch_size": 16, "device": "cuda", "apply_chat_template": True, "log_samples": True, **SEEDS}
    if task == "ifeval":
        return {**common, "tasks": ["ifeval"], "limit": limit}
    kwargs = {**common, "tasks": ["gsm8k"], "num_fewshot": 5, "fewshot_as_multiturn": True, "limit": limit or 400}
    if task == "gsm1024":
        kwargs["gen_kwargs"] = {"max_gen_toks": 1024}
    return kwargs


def prepare(model_key: str, arm: str, stock: Path, output: Path) -> dict:
    """Mirror model_inputs.prepare_checkpoint for the rerun lists."""
    from safetensors import safe_open
    from safetensors.torch import save_file
    from model_inputs import HEAD, apply_output_rows, check_template, read_json, validate_inputs

    spec = validate_inputs()["models"][model_key]
    lists = read_json(HERE / "inputs" / "rerun-lists.json")
    model = lists["models"][model_key]
    ids = model["arms"][arm]
    check_arm = "D500" if arm == "S" else arm
    if read_json(stock / "config.json")["tie_word_embeddings"]:
        raise ValueError("Study requires an untied output matrix")
    shard = read_json(stock / "model.safetensors.index.json")["weight_map"][HEAD]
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
                head = head.clone()
                apply_output_rows(head, ids, model["stock_rows_sha256"][arm], lists["output_scale"])
                tensors = {name: head if name == HEAD else source.get_tensor(name) for name in source.keys()}
                save_file(tensors, str(target / shard), metadata=source.metadata())
            else:
                apply_output_rows(head, model["arms"][check_arm], model["stock_rows_sha256"][check_arm], 1.0)
        target.rename(output)
    return {"model": spec["repo_id"], "revision": spec["revision"], "arm": arm, "output_rows_changed": len(ids),
            "output_scale": lists["output_scale"] if ids else 1.0, "list_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest()}


def doc_sha256(doc: dict) -> str:
    # Same normalisation as export_rerun_lists.py: on-premise stores unused IFEval kwargs as null, this loader omits them.
    if "kwargs" in doc:
        doc = {**doc, "kwargs": [{k: v for k, v in kw.items() if v is not None} for kw in doc["kwargs"]]}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def check_identities(samples: list[dict], expected: list[dict], limit: int | None) -> dict:
    wanted = expected[:limit] if limit else expected
    by_id = {item["doc_id"]: item for item in wanted}
    seen, raw_doc_hash_equal = set(), 0
    for sample in samples:
        item = by_id.get(sample["doc_id"])
        if item is None:
            raise ValueError(f"Unexpected item {sample['doc_id']}")
        for key in ("prompt_hash", "target_hash"):
            if sample[key] != item[key]:
                raise ValueError(f"{key} differs from on-premise for item {sample['doc_id']}")
        if doc_sha256(sample["doc"]) != item["doc_sha256"]:
            raise ValueError(f"Document differs from on-premise for item {sample['doc_id']}")
        raw_doc_hash_equal += sample["doc_hash"] == item["doc_hash"]
        seen.add(sample["doc_id"])
    if seen != set(by_id):
        raise ValueError(f"Expected {len(by_id)} items, found {len(seen)}")
    return {"items": len(seen), "raw_doc_hash_equal": raw_doc_hash_equal}


def run_tasks(model_key: str, arm: str, tasks: list[str], snapshot: Path, work: Path, limit: int | None) -> dict:
    import lm_eval
    import torch
    from lm_eval.utils import handle_non_serializable
    from time import perf_counter

    start = perf_counter()
    model = prepare(model_key, arm, snapshot, work / "checkpoint")
    (work / "model.json").write_text(json.dumps(model, indent=2) + "\n")
    expected = json.loads((HERE / "inputs" / "rerun-identities.json").read_text())[model_key]
    summary = {"model_key": model_key, "arm": arm, "gpu": torch.cuda.get_device_name(0),
               "checkpoint_seconds": perf_counter() - start, "tasks": {}}
    for task in tasks:
        task_start = perf_counter()
        result = lm_eval.simple_evaluate(**task_kwargs(task, work / "checkpoint", limit))
        name = "ifeval" if task == "ifeval" else "gsm8k"
        samples = result.pop("samples")[name]
        out = work / task
        out.mkdir()
        (out / "samples.jsonl").write_text("".join(json.dumps(s, default=handle_non_serializable) + "\n" for s in samples))
        (out / "results.json").write_text(json.dumps(result, indent=2, default=handle_non_serializable) + "\n")
        identity = check_identities(samples, expected[name], limit)
        summary["tasks"][task] = {**identity, "metrics": result["results"][name],
                                  "seconds": perf_counter() - task_start}
        (work / "summary.json").write_text(json.dumps(summary, indent=2, default=handle_non_serializable) + "\n")
    return summary


def build_app():
    import modal

    image = (
        modal.Image.from_registry(BASE_IMAGE)
        .env({"PIP_CONSTRAINT": ""})
        .pip_install(*PACKAGES)
        .run_commands("python -c \"import torch; assert torch.__version__.startswith('2.13.0a0+9186a08b2c'); assert torch.version.cuda == '13.3'\"",
                      "python -c \"import nltk; nltk.download('punkt_tab', download_dir='/usr/share/nltk_data')\"")
        .env({"HF_HOME": "/cache/huggingface", "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "TOKENIZERS_PARALLELISM": "false",
              "PYTHONPATH": "/followup"})
    )
    for path in source_files():
        image = image.add_local_file(path, f"/followup/{path.relative_to(HERE)}")
    cache = modal.Volume.from_name(CACHE_VOLUME, create_if_missing=True)
    results = modal.Volume.from_name(RESULTS_VOLUME, create_if_missing=True)
    app = modal.App("vocab-lexical-rerun-a100")

    @app.function(image=image, cpu=2, memory=8192, timeout=60 * 60, retries=0, volumes={"/cache": cache},
                  max_containers=1, serialized=True, include_source=False)
    def warm_cache(model_keys: list[str]) -> dict:
        sys.path.insert(0, "/followup")
        from datasets import load_dataset
        from model_inputs import ensure_snapshot

        cache.reload()
        hub = Path("/cache/huggingface/hub")
        paths = {key: str(hub / ensure_snapshot(key, Path("/cache/huggingface")).resolve().relative_to(hub.resolve()))
                 for key in model_keys}
        for repo, config, revision in DATASETS.values():
            load_dataset(repo, config, revision=revision, cache_dir="/cache/huggingface/datasets")
        cache.commit()
        return paths

    @app.function(image=image, gpu=GPU, cpu=4, memory=32768, timeout=4 * 60 * 60, retries=0,
                  volumes={"/cache": cache, "/results": results}, max_containers=4, serialized=True, include_source=False)
    def run_arm(model_key: str, arm: str, tasks: list[str], run_id: str, snapshot_path: str, limit: int | None) -> dict:
        import platform
        import traceback

        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_DATASETS_OFFLINE"] = "1"
        sys.path.insert(0, "/followup")
        import rerun_modal as remote

        attempt = uuid.uuid4().hex
        relative = Path(run_id) / model_key / arm / attempt
        destination = Path("/results") / relative
        destination.mkdir(parents=True, exist_ok=False)
        work = Path("/tmp/rerun") / attempt
        work.mkdir(parents=True)
        state = {"run_id": run_id, "attempt": attempt, "model_key": model_key, "arm": arm, "tasks": tasks,
                 "limit": limit, "status": "running", "started_at": datetime.now(timezone.utc).isoformat(),
                 "files": {str(p.relative_to(remote.HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in remote.source_files()}}
        try:
            import torch

            if sys.version_info[:2] != (3, 12) or platform.machine() != "x86_64" or torch.version.cuda != "13.3" or not torch.__version__.startswith(TORCH):
                raise RuntimeError("Expected Python 3.12 and the pinned NGC PyTorch/CUDA runtime")
            cache.reload()
            snapshot = Path(snapshot_path)
            if not snapshot.is_relative_to(Path("/cache/huggingface/hub")) or not snapshot.is_dir():
                raise ValueError("The CPU warmer did not return a cached snapshot")
            datasets_cache = Path("/tmp/rerun-datasets") / attempt
            shutil.copytree(Path("/cache/huggingface/datasets"), datasets_cache)
            os.environ["HF_DATASETS_CACHE"] = str(datasets_cache)
            (work / "environment.txt").write_text(os.popen(f"{sys.executable} -m pip freeze").read())
            remote.run_tasks(model_key, arm, tasks, snapshot, work, limit)
            state["status"] = "complete"
        except Exception as error:
            traceback.print_exc()
            state.update(status="failed", error_type=type(error).__name__, error=str(error)[:500])
        finally:
            state["finished_at"] = datetime.now(timezone.utc).isoformat()
            for path in work.iterdir():
                if path.name != "checkpoint":
                    (shutil.copytree if path.is_dir() else shutil.copy2)(path, destination / path.name)
            (destination / "status.json").write_text(json.dumps(state, indent=2) + "\n")
            results.commit()
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
            bundle.add(destination, arcname=str(relative))
        return {"path": str(relative), "archive": archive.getvalue(), "status": state}

    return app, run_arm, warm_cache


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", action="append", required=True, help="model:arm, for example l8:LEX; repeat")
    parser.add_argument("--task", action="append", choices=TASKS, help="Repeat; default all three")
    parser.add_argument("--smoke", type=int, help="Evaluate only the first N items of each task")
    parser.add_argument("--execute", action="store_true", help="Launch paid cloud work; omit for the cost plan")
    parser.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    tasks = args.task or list(TASKS)
    pairs = [tuple(value.split(":")) for value in args.arm]
    if any(len(p) != 2 or p[0] not in ("l8", "q7") or p[1] not in ARMS for p in pairs) or len(set(pairs)) != len(pairs):
        parser.error("Use distinct model:arm values with model l8 or q7 and arm S, D500, LEX or LEXR")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.run_id):
        parser.error("--run-id must be 1-80 letters, digits, underscores or hyphens")
    source_files()
    minutes = len(pairs) * (ESTIMATE_MINUTES["load"] + sum(ESTIMATE_MINUTES[t] for t in tasks))
    if args.smoke:
        minutes = len(pairs) * (ESTIMATE_MINUTES["load"] + 2 * len(tasks))
    print(json.dumps({"run_id": args.run_id, "arms": args.arm, "tasks": tasks, "smoke": args.smoke,
                      "estimated_worker_minutes": minutes, "estimated_cost_usd": round(minutes / 60 * WORKER_RATE, 2)}, indent=2))
    if not args.execute:
        return
    if args.output_root is None:
        parser.error("--execute requires --output-root outside the repository")
    output = args.output_root.expanduser().resolve()
    if output.is_relative_to(HERE.parents[2]):
        parser.error("Raw outputs must be outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    app, worker, warmer = build_app()

    import modal

    failures = []
    with modal.enable_output(), app.run():
        snapshots = warmer.remote(sorted({key for key, _ in pairs}))
        calls = [(pair, worker.spawn(pair[0], pair[1], tasks, args.run_id, snapshots[pair[0]], args.smoke)) for pair in pairs]
        for pair, call in calls:
            try:
                result = call.get()
                target = output / (result["path"].replace("/", "--") + ".tar.gz")
                with target.open("xb") as stream:
                    stream.write(result["archive"])
                with tarfile.open(target, "r:gz") as bundle:
                    bundle.extractall(output, filter="data")
                print(json.dumps({"arm": ":".join(pair), "path": result["path"], "status": result["status"]["status"],
                                  "started_at": result["status"]["started_at"], "finished_at": result["status"]["finished_at"]}))
                if result["status"]["status"] != "complete":
                    failures.append(":".join(pair))
            except Exception as error:
                failures.append(":".join(pair))
                print(json.dumps({"arm": ":".join(pair), "status": "failed", "error_type": type(error).__name__}), file=sys.stderr)
    if failures:
        raise SystemExit(f"Incomplete arms: {', '.join(failures)}; inspect {RESULTS_VOLUME}/{args.run_id}")


if __name__ == "__main__":
    main()
