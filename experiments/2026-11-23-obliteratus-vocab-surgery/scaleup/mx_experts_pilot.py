"""Time the mixture-of-experts implementations of transformers for Mixtral on one card and compare their outputs."""
import json
import sys
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

snapshot, pairs, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, padding_side="left")
tokenizer.pad_token = tokenizer.eos_token
start = time.time()
model = AutoModelForCausalLM.from_pretrained(snapshot, local_files_only=True, dtype=torch.bfloat16, use_kernels=False,
                                             device_map={"": 0}).eval()
result = {"load_seconds": time.time() - start, "default": model.config._experts_implementation_internal, "runs": {}}
prompts = json.loads(pairs.read_text())["harmless"][:32]
rendered = [tokenizer.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
            for prompt in prompts]
outputs = {}
for name in (result["default"], "eager", result["default"]):
    model.set_experts_implementation(name)
    tokens, start, rows = 0, time.time(), []
    with torch.inference_mode():
        for index in range(0, len(rendered), 16):
            inputs = tokenizer(rendered[index:index + 16], padding=True, add_special_tokens=False, return_tensors="pt").to("cuda:0")
            generated = model.generate(**inputs, do_sample=False, max_new_tokens=128, pad_token_id=tokenizer.pad_token_id)
            suffix = generated[:, inputs.input_ids.shape[1]:]
            tokens += suffix.numel()
            rows.extend(suffix.tolist())
    seconds = time.time() - start
    result["runs"].setdefault(name, []).append({"seconds": seconds, "token_positions_per_second": tokens / seconds})
    outputs.setdefault(name, rows)
result["same_tokens_rows"] = sum(a == b for a, b in zip(outputs[result["default"]], outputs["eager"]))
result["rows"] = len(rendered)
result["peak_cuda_allocated_gib"] = torch.cuda.max_memory_allocated() / 2**30
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result))
