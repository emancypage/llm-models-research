"""Fetch pinned configs and selected original tensors as verified byte ranges."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import time
import requests

MODELS = {
    "qwen25": ("Qwen/Qwen2.5-0.5B-Instruct", "7ae557604adf67be50417f59c2c2f167def9a775", "model.safetensors"),
    "qwen3": ("Qwen/Qwen3-0.6B", "c1899de289a04d12100db370d81485cdf75e47ca", "model.safetensors"),
    "llama32": ("unsloth/Llama-3.2-1B-Instruct", "5a8abab4a5d6f164389b1079fb721cfab8d7126c", "model.safetensors"),
    "qwen35": ("Qwen/Qwen3.5-0.8B", "2fc06364715b967f1860aea9cf38778875588b17", "model.safetensors-00001-of-00001.safetensors"),
    "gpt2": ("openai-community/gpt2", "607a30d783dfa663caf39e06633721c8d4cfcd7e", "model.safetensors"),
}

def fetch_range(url, lo, hi):
    for attempt in range(3):
        try:
            response = requests.get(url, params={"head_layout_range": f"{lo}-{hi}"},
                                    headers={"Range": f"bytes={lo}-{hi}", "Accept-Encoding": "identity"},
                                    timeout=45, stream=True)
            with response:
                response.raise_for_status()
                assert response.status_code == 206
                assert response.headers["Content-Range"].startswith(f"bytes {lo}-{hi}/")
                data = response.content
                assert len(data) == hi-lo+1
                return data
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(attempt+1)

def fetch(root, key):
    repo, rev, filename = MODELS[key]
    dest = root/key
    dest.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/{repo}/resolve/{rev}/"
    c = requests.get(base+"config.json", timeout=30)
    c.raise_for_status()
    (dest/"config.json").write_bytes(c.content)
    cfg = c.json().get("text_config", c.json())
    url = base + filename
    size = struct.unpack("<Q", fetch_range(url,0,7))[0]
    assert size < 32_000_000
    header = json.loads(fetch_range(url,8,7+size))
    n = cfg.get("num_hidden_layers", cfg.get("n_layer"))
    layers = [0,n-1] if key != "qwen35" else [0,3,n-4,n-1]
    items = []
    for layer in layers:
        regex = (rf"(?:^|\.)h\.{layer}\.attn\.c_proj\.(?:weight|bias)$" if key == "gpt2"
                 else rf"^model\.(?:language_model\.)?layers\.{layer}\.(?:self_attn\.o_proj|linear_attn\.out_proj)\.(?:weight|bias)$")
        keys = [k for k in header if re.search(regex,k)]
        assert len([k for k in keys if k.endswith(".weight")]) == 1, (repo,layer,keys)
        for name in keys:
            meta = header[name]
            lo,hi = meta["data_offsets"]
            data = fetch_range(url,8+size+lo,7+size+hi)
            (dest/(name+".bin")).write_bytes(data)
            items.append(dict(name=name, layer=layer, shape=meta["shape"], dtype=meta["dtype"],
                              sha256=sha256(data).hexdigest(), bytes=len(data)))
    manifest = dict(repo=repo,revision=rev,file=filename, config_sha256=sha256(c.content).hexdigest(), tensors=items)
    (dest/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(key,len(items), "tensors", flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    args = p.parse_args()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda k: fetch(args.root,k), MODELS))
