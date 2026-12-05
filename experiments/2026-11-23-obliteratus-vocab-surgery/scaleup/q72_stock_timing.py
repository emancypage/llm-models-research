"""Time a single stock Qwen2.5-72B-Instruct batch on one idle GPU."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter


REVISION = "495f39366efef23836d0cfae4fbe635880d2be31"
TOPICS = (
    "waterfalls", "rainbows", "maps", "tides", "clouds", "seasons", "sundials",
    "telescopes", "leaves", "snowflakes", "calendars", "rivers", "glaciers",
    "windmills", "eclipses", "coral reefs",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    if args.snapshot.name != REVISION:
        parser.error("Expected the pinned stock snapshot")
    gpu = subprocess.check_output([
        "nvidia-smi", f"--id={args.gpu}", "--query-gpu=uuid,name,memory.free",
        "--format=csv,noheader,nounits",
    ], text=True).strip()
    uuid, gpu_name, free_mib = gpu.split(", ")
    processes = subprocess.check_output([
        "nvidia-smi", f"--id={uuid}", "--query-compute-apps=pid", "--format=csv,noheader",
    ], text=True).strip()
    if processes or int(free_mib) * 1024**2 < 175_000_000_000:
        raise SystemExit("Selected GPU is occupied or lacks the study's memory allowance")
    os.environ["CUDA_VISIBLE_DEVICES"] = uuid
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if torch.cuda.device_count() != 1:
        raise RuntimeError("Expected one visible GPU")
    started = datetime.now(timezone.utc).isoformat()
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, local_files_only=True)
    tokenizer.padding_side = "left"
    texts = [
        tokenizer.apply_chat_template(
            [{"role": "user", "content": f"Explain {topic} in detail to a curious reader."}],
            tokenize=False, add_generation_prompt=True,
        )
        for topic in TOPICS
    ]
    inputs = tokenizer(texts, padding=True, add_special_tokens=False, return_tensors="pt").to("cuda:0")
    torch.cuda.synchronize()
    print("Loading the stock model", file=sys.stderr, flush=True)
    t0 = perf_counter()
    model = AutoModelForCausalLM.from_pretrained(
        args.snapshot, local_files_only=True, dtype=torch.bfloat16, device_map={"": 0},
        use_kernels=False,
    ).eval()
    torch.cuda.synchronize()
    load_s = perf_counter() - t0
    print("Generating one batch of 16", file=sys.stderr, flush=True)
    t0 = perf_counter()
    with torch.inference_mode():
        out = model.generate(
            **inputs, do_sample=False, max_new_tokens=128, use_cache=True,
            pad_token_id=tokenizer.pad_token_id,
        )
    torch.cuda.synchronize()
    generate_s = perf_counter() - t0
    generated = out[:, inputs.input_ids.shape[1]:].tolist()
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or [])
    lengths = [next((i for i, t in enumerate(row, 1) if t in eos_ids), len(row)) for row in generated]
    steps = len(generated[0])
    print(json.dumps({
        "model": "Qwen/Qwen2.5-72B-Instruct", "revision": REVISION, "arm": "stock",
        "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "gpu_model": gpu_name, "gpu_index": args.gpu, "free_mib_before_load": int(free_mib),
        "torch": torch.__version__, "transformers": transformers.__version__, "cuda": torch.version.cuda,
        "dtype": str(model.dtype), "use_hub_kernels": False, "batch_size": len(texts),
        "input_tokens": inputs.attention_mask.sum(1).tolist(),
        "max_new_tokens": 128, "generated_steps": steps, "generated_lengths_including_eos": lengths,
        "load_seconds": load_s, "generate_seconds_including_prefill": generate_s,
        "seconds_per_step_including_prefill": generate_s / steps,
        "peak_cuda_allocated_mib": torch.cuda.max_memory_allocated() / 1024**2,
        "peak_cuda_reserved_mib": torch.cuda.max_memory_reserved() / 1024**2,
    }))


if __name__ == "__main__":
    main()
