"""Offline planning and explicit, paid Modal A100 execution for the frozen follow-up."""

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
import subprocess
import sys
import tarfile
import uuid

HERE = Path(__file__).resolve().parent
GPU = "A100-40GB"
TORCH = "2.13.0a0+9186a08b2c"
BASE_IMAGE = "nvcr.io/nvidia/pytorch@sha256:957c0efe3102b45e5b430625b64b3fe131c49013729af0c34f5c71e906d3cf77"
PACKAGES = ("transformers==5.17.0", "lm-eval[hf]==0.4.13")
CACHE_VOLUME = "vocab-followup-hf-cache"
RESULTS_VOLUME = "vocab-followup-results"
SOURCES = ("modal_app.py", "model_inputs.py", "feasibility.py", "feasibility-pairs.jsonl", "number_restoration.py")
INPUTS = ("manifest.json", "inventory.json", "gsm8k-identities.json", "quality-items.csv")
CONDITIONS = {"qwen": ("S", "D500", "KR500"), "llama": ("D490", "S", "D500")}
DEFAULT_CONDITIONS = {"qwen": ("S", "D500", "KR500"), "llama": ("D490",)}


def source_files() -> list[Path]:
    files = [HERE / name for name in SOURCES]
    files.extend(HERE / "inputs" / name for name in INPUTS)
    missing = [str(path) for path in files if not path.is_file()]
    if missing or not (HERE / "inputs" / "manifest.json").is_file():
        raise FileNotFoundError(f"Frozen follow-up files missing: {missing}")
    return files


def plan(study: str, conditions: list[str], smoke: bool, run_id: str, timing_pilot: bool = False) -> dict:
    sys.path.insert(0, str(HERE))
    try:
        from model_inputs import validate_inputs
        validate_inputs()
    finally:
        sys.path.pop(0)
    return {
        "run_id": run_id,
        "study": study,
        "conditions": conditions,
        "smoke": smoke,
        "timing_pilot": timing_pilot,
        "gpu": GPU,
        "python": "3.12",
        "torch": TORCH,
        "cuda": "13.3",
        "image": BASE_IMAGE,
        "packages": list(PACKAGES),
        "cache_volume": CACHE_VOLUME,
        "results_volume": RESULTS_VOLUME,
        "files": {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files()},
        "execution": "One CPU cache warmer, then offline GPU workers; one fresh model load per condition; no automatic retries; unique attempt directories.",
        "credentials": "Only an explicitly named existing Modal secret; host Hugging Face credentials are never read or uploaded.",
        "status": "plan_only_no_cloud_calls",
    }


def build_app(hf_secret: str | None = None):
    import modal

    image = (
        modal.Image.from_registry(BASE_IMAGE)
        .env({"PIP_CONSTRAINT": ""})
        .pip_install(*PACKAGES)
        .run_commands("python -c \"import torch; assert torch.__version__.startswith('2.13.0a0+9186a08b2c'); assert torch.version.cuda == '13.3'\"")
        .env({"HF_HOME": "/cache/huggingface", "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "TOKENIZERS_PARALLELISM": "false", "PYTHONPATH": "/followup"})
    )
    for path in source_files():
        image = image.add_local_file(path, f"/followup/{path.relative_to(HERE)}")
    cache = modal.Volume.from_name(CACHE_VOLUME, create_if_missing=True)
    results = modal.Volume.from_name(RESULTS_VOLUME, create_if_missing=True)
    secrets = [modal.Secret.from_name(hf_secret, required_keys=["HF_TOKEN"])] if hf_secret else []
    app = modal.App("vocab-surgery-followup-a100")

    @app.function(image=image, cpu=2, memory=8192, timeout=60 * 60, retries=0,
                  volumes={"/cache": cache}, secrets=secrets,
                  max_containers=1, serialized=True, include_source=False)
    def warm_cache(study: str) -> str:
        sys.path.insert(0, "/followup")
        from model_inputs import ensure_dataset, ensure_snapshot

        cache.reload()
        snapshot = ensure_snapshot("q7" if study == "qwen" else "l8", Path("/cache/huggingface"))
        if study == "llama":
            ensure_dataset(Path("/cache/huggingface"))
        cache.commit()
        hub = Path("/cache/huggingface/hub")
        return str(hub / snapshot.resolve().relative_to(hub.resolve()))

    @app.function(
        image=image, gpu=GPU, cpu=4, memory=32768,
        timeout=6 * 60 * 60, retries=0,
        volumes={"/cache": cache, "/results": results},
        max_containers=3, serialized=True, include_source=False,
    )
    def run_condition(study: str, condition: str, smoke: bool, run_id: str, snapshot_path: str, timing_pilot: bool = False) -> dict:
        import platform
        import traceback

        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_DATASETS_OFFLINE"] = "1"
        sys.path.insert(0, "/followup")
        from modal_app import plan as remote_plan

        if condition not in CONDITIONS[study]:
            raise ValueError(f"Unsupported condition: {study}/{condition}")
        attempt = uuid.uuid4().hex
        relative = Path(run_id) / study / condition / attempt
        destination = Path("/results") / relative
        destination.mkdir(parents=True, exist_ok=False)
        work = Path("/tmp/followup") / attempt
        work.mkdir(parents=True, exist_ok=False)
        state = {"run_id": run_id, "attempt": attempt, "study": study, "condition": condition,
                 "smoke": smoke, "status": "running", "stage": "runtime_check",
                 "python": platform.python_version(), "platform": platform.platform(),
                 "started_at": datetime.now(timezone.utc).isoformat()}
        (destination / "status.json").write_text(json.dumps(state, indent=2) + "\n")
        results.commit()
        try:
            import torch
            from model_inputs import load_model

            if sys.version_info[:2] != (3, 12) or platform.machine() != "x86_64" or torch.version.cuda != "13.3" or not torch.__version__.startswith(TORCH):
                raise RuntimeError("Expected Python 3.12 and pinned Linux x86_64 NGC PyTorch/CUDA runtime")
            state.update(gpu=torch.cuda.get_device_name(0), gpu_memory_bytes=torch.cuda.get_device_properties(0).total_memory,
                         torch=str(torch.__version__), cuda=torch.version.cuda, stage="input_validation")
            cache.reload()
            snapshot = Path(snapshot_path)
            if not snapshot.is_relative_to(Path("/cache/huggingface/hub")) or not snapshot.is_dir():
                raise ValueError("CPU warmer did not return a cached model snapshot")
            if study == "llama":
                dataset_cache = Path("/tmp/followup-cache") / attempt / "datasets"
                shutil.copytree(Path("/cache/huggingface/datasets"), dataset_cache)
                os.environ["HF_DATASETS_CACHE"] = str(dataset_cache)
            (work / "environment.txt").write_text(subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True))
            provenance = remote_plan(study, [condition], smoke, run_id, timing_pilot)
            provenance["status"] = "execution_provenance"
            (work / "sources.json").write_text(json.dumps(provenance, indent=2) + "\n")
            key = "q7" if study == "qwen" else "l8"
            state["stage"] = "model_load_and_evaluation"
            if study == "qwen":
                from feasibility import run_generation

                model, tokenizer, metadata = load_model(key, condition, Path("/cache/huggingface"))
                (work / "model.json").write_text(json.dumps(metadata, indent=2, default=str) + "\n")
                run_generation(model, tokenizer, condition, Path("/followup/feasibility-pairs.jsonl"), work, limit=2 if smoke else None)
            else:
                from number_restoration import run_condition as run_llama

                size = 80 if timing_pilot else (4 if smoke else 400)
                run_llama(Path("/followup/inputs/manifest.json"), snapshot, work, condition=condition, limit=size)
            state.update(status="complete", stage="complete", finished_at=datetime.now(timezone.utc).isoformat())
        except Exception as error:
            traceback.print_exc()
            state.update(status="failed", error_type=type(error).__name__, finished_at=datetime.now(timezone.utc).isoformat())
        finally:
            for path in work.iterdir():
                if path.name != "checkpoint":
                    if path.is_dir():
                        shutil.copytree(path, destination / path.name)
                    else:
                        shutil.copy2(path, destination / path.name)
            (destination / "status.json").write_text(json.dumps(state, indent=2) + "\n")
            results.commit()
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
            bundle.add(destination, arcname=str(relative))
        return {"path": str(relative), "archive": archive.getvalue(), "status": state}

    return app, run_condition, warm_cache


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=CONDITIONS)
    parser.add_argument("--condition", action="append", help="Repeat to select arms. Defaults: Qwen S/D500/KR500; Llama D490.")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--smoke", action="store_true", help="Qwen: two pairs; Llama: four GSM8K examples")
    size.add_argument("--timing-pilot", action="store_true", help="Llama: five full batches of 16 GSM8K items per condition")
    parser.add_argument("--execute", action="store_true", help="Launch paid cloud work; omit for offline plan")
    parser.add_argument("--parallel", action="store_true", help="Launch selected conditions concurrently on separate GPUs")
    parser.add_argument("--hf-secret", help="Name of an EXISTING Modal secret containing HF_TOKEN")
    parser.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
    parser.add_argument("--output-root", type=Path, help="Required with --execute; archives are written here without overwriting")
    args = parser.parse_args()
    if args.timing_pilot and args.study != "llama":
        parser.error("--timing-pilot requires llama")
    conditions = args.condition or list(DEFAULT_CONDITIONS[args.study])
    if len(set(conditions)) != len(conditions) or any(c not in CONDITIONS[args.study] for c in conditions):
        parser.error("Conditions must be distinct and valid for the selected study")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.run_id):
        parser.error("--run-id must be 1-80 letters, digits, underscores or hyphens")
    configuration = plan(args.study, conditions, args.smoke, args.run_id, args.timing_pilot)
    print(json.dumps(configuration, indent=2))
    if not args.execute:
        return
    if args.output_root is None:
        parser.error("--execute requires --output-root outside the repository")
    output = args.output_root.expanduser().resolve()
    repository = HERE.parents[2]
    if output == repository or repository in output.parents:
        parser.error("Raw outputs must be outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    app, worker, warmer = build_app(args.hf_secret)

    def save(result):
        target = output / (result["path"].replace("/", "--") + ".tar.gz")
        with target.open("xb") as stream:
            stream.write(result["archive"])
        destination = output / result["path"]
        if destination.exists():
            raise FileExistsError(destination)
        with tarfile.open(target, "r:gz") as bundle:
            prefix = Path(result["path"])
            if any(not Path(member.name).is_relative_to(prefix) for member in bundle.getmembers()):
                raise ValueError("Unexpected path in result archive")
            bundle.extractall(output, filter="data")
        print(json.dumps({"archive": str(target), "volume": RESULTS_VOLUME, "path": result["path"], "status": result["status"]}))
        return result["status"]["status"] == "complete"

    import modal

    failures = []
    def collect(condition, retrieve):
        try:
            if not save(retrieve()):
                failures.append(condition)
        except Exception as error:
            failures.append(condition)
            print(json.dumps({"condition": condition, "status": "retrieval_or_runtime_failed", "error_type": type(error).__name__, "volume": RESULTS_VOLUME, "run_id": args.run_id}), file=sys.stderr)

    with modal.enable_output(), app.run():
        try:
            snapshot_path = warmer.remote(args.study)
        except Exception as error:
            raise SystemExit(f"CPU cache preparation failed ({type(error).__name__}); no GPU workers were submitted.") from None
        if args.parallel:
            calls = []
            for condition in conditions:
                try:
                    calls.append((condition, worker.spawn(args.study, condition, args.smoke, args.run_id, snapshot_path, args.timing_pilot)))
                except Exception as error:
                    failures.append(condition)
                    print(json.dumps({"condition": condition, "status": "submission_failed", "error_type": type(error).__name__}), file=sys.stderr)
            for condition, call in calls:
                collect(condition, call.get)
        else:
            for condition in conditions:
                collect(condition, lambda: worker.remote(args.study, condition, args.smoke, args.run_id, snapshot_path, args.timing_pilot))
    if failures:
        raise SystemExit(f"Incomplete conditions: {', '.join(failures)}; successful results were preserved. Inspect the local artifacts and {RESULTS_VOLUME}/{args.run_id} before retrying an explicit condition.")


if __name__ == "__main__":
    main()
