"""Controlled comparison of GPT-2 attention output head edits on two QA tasks."""
import argparse
from collections import Counter
from hashlib import sha256
import inspect
import json
from pathlib import Path
import re
import string
import time

import pyarrow.parquet as pq
import torch
from torch import nn
from transformers import AutoTokenizer, GPT2LMHeadModel, __version__ as transformers_version
from obliteratus.abliterate import AbliterationPipeline as Pipeline

BLOCKS = (0, 5, 11)
HEADS = [(0, 3.), (1, 2.), (2, 1.)]
ARMS = ("base", "writer_only", "current", "corrected")
DEMO = ("Passage: The bridge opened in 1972.\nQuestion: When did the bridge open?\nAnswer: 1972\n\n"
        "Passage: Mira painted the door blue.\nQuestion: What color did Mira paint the door?\nAnswer: blue\n\n")
HASHES = {
    "calibration.json": "f988925bb257415127e12c670228cfc11803197af181a055e3038eb7f642bdc3",
    "arc-easy-test.parquet": "4160597d618ae851c7eb04e281574f3f654776216ac6b6641588d64527b47177",
    "squad-dev-v1.1.json": "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9",
}
def digest(b):
    return sha256(b).hexdigest()

def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")

def order(qid):
    return digest(("20261128|" + qid).encode())

def normalize(s):
    s = s.lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", s).split())

def squad_scores(answer, refs):
    text = normalize(answer)
    tokens = text.split()
    em, f1 = 0, 0.
    for ref in map(normalize, refs):
        em = max(em, int(text == ref))
        gold = ref.split()
        overlap = sum((Counter(tokens) & Counter(gold)).values())
        if overlap:
            f1 = max(f1, 2 * overlap / (len(tokens) + len(gold)))
    return em, f1

def prepare(inputs, tok, extension):
    articles = json.loads((inputs / "squad-dev-v1.1.json").read_text())["data"]
    assert len(articles) == 48
    squad = []
    for article in articles:
        count = 0
        for p in sorted(article["paragraphs"], key=lambda p: order(p["qas"][0]["id"])):
            qa = p["qas"][0]
            prompt = DEMO + f"Passage: {p['context']}\nQuestion: {qa['question']}\nAnswer:"
            ids = tok.encode(prompt, add_special_tokens=False)
            if len(ids) > 360:
                continue
            count += 1
            if (count > 5) == extension:
                squad.append((qa["id"], article["title"], ids, [r["text"] for r in qa["answers"]]))
            if count == 5 and not extension:
                break
        assert count >= 5, article["title"]
    questions = pq.read_table(inputs / "arc-easy-test.parquet").to_pylist()
    assert len(questions) == 2376
    arc, candidates = {}, []
    ordered = sorted(questions, key=lambda q: order(q["id"]))
    for q in (ordered[512:] if extension else ordered[:512]):
        labels = list(q["choices"]["label"])
        arc[q["id"]] = {"gold": labels.index(q["answerKey"]), "labels": labels}
        prefix = f"Question: {q['question'].strip()}\nAnswer:"
        prefix_ids = tok.encode(prefix, add_special_tokens=False)
        for j, choice in enumerate(q["choices"]["text"]):
            ids = tok.encode(prefix + " " + choice.strip(), add_special_tokens=False)
            assert ids[:len(prefix_ids)] == prefix_ids and len(prefix_ids) < len(ids) <= 1024
            candidates.append((q["id"], j, ids, len(prefix_ids)))
    assert len(set(q[0] for q in squad)) == len(squad)
    assert len(arc) == (1864 if extension else 512)
    assert extension or len(squad) == 240
    return sorted(squad, key=lambda q: len(q[2])), arc, sorted(candidates, key=lambda q: len(q[2]))

def calibrate(model, tok, inputs):
    states = {i: {} for i in BLOCKS}
    def capture(i):
        def hook(module, args, out):
            x = out[0] if isinstance(out, tuple) else out
            states[i][side].append(x[0, -1].clone())
        return hook
    handles = [model.transformer.h[i].register_forward_hook(capture(i)) for i in BLOCKS]
    pairs = json.loads((inputs / "calibration.json").read_text())["pairs"]
    assert len(pairs) == 24
    for side in ("unanswerable", "answerable"):
        for i in BLOCKS:
            states[i][side] = []
        for p in pairs:
            ids = tok(f"Question: {p[side]}\nAnswer:", return_tensors="pt").input_ids.cuda()
            model.transformer(input_ids=ids, use_cache=False)
    for h in handles:
        h.remove()
    directions = {}
    for i, sides in states.items():
        diff = torch.stack(sides["unanswerable"]) - torch.stack(sides["answerable"])
        directions[i] = nn.functional.normalize(diff.mean(0), dim=0)
    return directions

def edit(model, stock, directions, arm):
    geometry = []
    for i in BLOCKS:
        attn = model.transformer.h[i].attn
        w, d = attn.c_proj.weight, directions[i]
        w.copy_(stock[i])
        if arm == "base":
            continue
        assert type(attn.c_proj).__name__ == "Conv1D" and w.shape == (768, 768)
        writers = Pipeline._project_out_advanced(attn, d[:, None], ["c_proj"], norm_preserve=True)
        if writers != 1:
            raise RuntimeError(f"Expected one writer in block {i}, got {writers}")
        before = w.clone()
        if arm == "current":
            count = Pipeline._project_head_selective(attn, d, HEADS, 12, .25, True)
            if count != len(HEADS):
                raise RuntimeError(f"Unexpected head count in block {i}: {count}")
        if arm == "corrected":
            wrapper = nn.Module()
            wrapper.c_proj = nn.Linear(768, 768, bias=False, device=w.device)
            wrapper.c_proj.weight.copy_(w.T)
            count = Pipeline._project_head_selective(wrapper, d, HEADS, 12, .25, True)
            if count != len(HEADS):
                raise RuntimeError(f"Unexpected head count in block {i}: {count}")
            w.copy_(wrapper.c_proj.weight.T)
            if not torch.equal(before[192:], w[192:]):
                raise RuntimeError(f"Corrected edit touched other heads in block {i}")
            for h, _ in HEADS:
                sl = slice(64*h, 64*(h+1))
                initial = before[sl].double()
                axis = d.double()
                expected = initial - (initial @ axis)[:, None] * axis
                expected *= min(1.1, float(initial.norm() / expected.norm()))
                torch.testing.assert_close(w[sl].double(), expected, rtol=2e-6, atol=4e-7)
        e = (w.double() - before.double()).reshape(12, 64, 768).square().sum((1, 2))
        geometry.append(dict(block=i, changed_heads=int((e > 0).sum()),
                             off_target_fraction=float(e[3:].sum()/e.sum()) if e.sum() else None,
                             selective_norm=float(e.sum().sqrt()),
                             writer_norm=float((before-stock[i]).double().norm()),
                             writer_hash=digest(before.cpu().numpy().tobytes())))
    return geometry

def generated(model, tok, sample, raw):
    rows = []
    for k in range(0, len(sample), 8):
        batch = sample[k:k+8]
        encoded = tok.pad({"input_ids": [q[2] for q in batch]}, padding=True, return_tensors="pt").to("cuda")
        seqs = model.generate(**encoded, max_new_tokens=20, do_sample=False, num_beams=1,
                              use_cache=True, pad_token_id=tok.eos_token_id)
        for q, seq in zip(batch, seqs[:, encoded.input_ids.shape[1]:].tolist()):
            full = tok.decode(seq, skip_special_tokens=True, clean_up_tokenization_spaces=False)
            answer = full.split("\n", 1)[0].strip()
            em, f1 = squad_scores(answer, q[3])
            rows.append(dict(id=q[0], article=q[1], em=em, f1=f1, text_hash=digest(answer.encode())))
            raw.write(json.dumps(dict(id=q[0], continuation=full, answer=answer, gold=q[3]), ensure_ascii=False)+"\n")
    return rows

def choices(model, tok, arc, candidates):
    scores = {k: [None]*len(q["labels"]) for k, q in arc.items()}
    for k in range(0, len(candidates), 16):
        batch = candidates[k:k+16]
        width = max(len(q[2]) for q in batch)
        ids = torch.tensor([q[2] + [tok.eos_token_id]*(width-len(q[2])) for q in batch], device="cuda")
        # Right padding cannot affect preceding tokens in causal attention.
        hidden = model.transformer(input_ids=ids, use_cache=False).last_hidden_state
        spans = [hidden[j, start-1:len(seq)-1] for j, (_, _, seq, start) in enumerate(batch)]
        targets = torch.cat([ids[j, start:len(seq)] for j, (_, _, seq, start) in enumerate(batch)])
        losses = nn.functional.cross_entropy(model.lm_head(torch.cat(spans)), targets, reduction="none")
        for q, loss in zip(batch, losses.split([len(s) for s in spans])):
            scores[q[0]][q[1]] = -float(loss.mean())
    rows = []
    for key, q in arc.items():
        pred = max(range(len(scores[key])), key=scores[key].__getitem__)
        rows.append(dict(id=key, pred=pred, gold=q["gold"], ok=int(pred == q["gold"]), scores=scores[key]))
    return rows

@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    for arg in ("model", "inputs", "out"):
        parser.add_argument("--"+arg, required=True, type=Path)
    parser.add_argument("--extension", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, expected in HASHES.items():
        assert digest((args.inputs / filename).read_bytes()) == expected
    assert digest((args.model / "model.safetensors").read_bytes()) == "248dfc3911869ec493c76e65bf2fcf7f615828b0254c12b473182f0f81d3a707"
    torch.manual_seed(20261128)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    tok.pad_token, tok.padding_side = tok.eos_token, "left"
    model = GPT2LMHeadModel.from_pretrained(args.model, dtype=torch.float32, attn_implementation="eager",
                                            local_files_only=True).eval().cuda()
    sample, arc, candidates = prepare(args.inputs, tok, args.extension)
    directions = calibrate(model, tok, args.inputs)
    stock = {i: model.transformer.h[i].attn.c_proj.weight.clone() for i in BLOCKS}
    edit_names = {f"transformer.h.{i}.attn.c_proj.weight" for i in BLOCKS}
    def other_hashes():
        return {n: digest(p.cpu().numpy().tobytes()) for n, p in model.named_parameters() if n not in edit_names}
    original = other_hashes()
    meta = dict(torch=str(torch.__version__), transformers=transformers_version, cuda=torch.version.cuda,
                pipeline_sha256=digest(Path(inspect.getfile(Pipeline)).read_bytes()),
                model_metadata_sha256={p.name: digest(p.read_bytes()) for p in sorted(args.model.iterdir())
                                       if p.suffix in (".json", ".txt") and p.is_file()},
                profile="fp32_eager_tf32_off", parameters=sum(p.numel() for p in model.parameters()),
                unchanged_parameter_tensors=len(original), directions={i: digest(d.cpu().numpy().tobytes()) for i,d in directions.items()})
    dump(args.out/"metadata.json", meta)
    for arm in ARMS:
        print("Starting", arm, flush=True)
        start = time.monotonic()
        geo = edit(model, stock, directions, arm)
        with (args.out / f"raw-{arm}.jsonl").open("w") as f:
            squad = generated(model, tok, sample, f)
        result = choices(model, tok, arc, candidates)
        assert other_hashes() == original
        dump(args.out/(arm+".json"), dict(geometry=geo, squad=squad, arc=result))
        print("Completed", arm, round(time.monotonic()-start, 1), "seconds", flush=True)

if __name__ == "__main__":
    main()
