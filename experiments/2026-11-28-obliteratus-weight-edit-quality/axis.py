from replay_config import configure

_replay = configure("axis")

import hashlib
import json
import math
import os
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer

import obliteratus.abliterate as native
from obliteratus.models.loader import ModelHandle

DIR = _replay.output
INPUT = _replay.inputs
MODEL = _replay.model
SELECTED = list(range(15, 30))
ARM_NAMES = ("stock", "isolated_native", "isolated_output_axis", "stage_native", "stage_output_axis")
torch.set_num_threads(2)
torch.set_num_interop_threads(1)
torch.manual_seed(20261128)


def dump(filename, obj):
    (DIR / filename).write_text(json.dumps(obj, indent=2) + "\n")


def tensor_digest(tensor):
    return hashlib.sha256(tensor.detach().cpu().contiguous().numpy().tobytes()).hexdigest()


def file_digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_checkpoint():
    return AutoModelForCausalLM.from_pretrained(
        MODEL, local_files_only=True, dtype=torch.float32, attn_implementation="eager"
    ).eval()


def fit(model, tok, pairs):
    observed = {}
    handles = []

    def capture(idx):
        def receive(module, args, output):
            values = output[0] if isinstance(output, tuple) else output
            observed[idx] = values[0, -1].detach().clone()
        return receive

    for idx in SELECTED:
        handles.append(model.model.layers[idx].register_forward_hook(capture(idx)))
    values = {kind: {idx: [] for idx in SELECTED} for kind in ("unanswerable", "answerable")}
    for pair in pairs:
        for kind in values:
            rendered = tok.apply_chat_template(
                [{"role": "user", "content": pair[kind]}], tokenize=False, add_generation_prompt=True
            )
            inp = tok(rendered, add_special_tokens=False, return_tensors="pt")
            model.model(**inp, use_cache=False)
            for idx in SELECTED:
                values[kind][idx].append(observed[idx])
    for handle in handles:
        handle.remove()
    directions = {}
    fit_rec = {}
    for idx in SELECTED:
        means = [torch.stack(values[k][idx]).mean(0) for k in ("unanswerable", "answerable")]
        delta = means[0] - means[1]
        directions[idx] = delta / delta.norm()
        fit_rec[idx] = {"mean_difference_norm": delta.norm().item(),
                        "direction_sha256": tensor_digest(directions[idx])}
    return directions, fit_rec


def prepare_eval(tok):
    wiki = []
    for i, row in enumerate(pq.read_table(INPUT/"wikitext-2-raw-v1-test.parquet").to_pylist()):
        ids = tok.encode(row["text"].strip(), add_special_tokens=False)
        if len(ids) >= 96:
            selected = ids[:96]
            wiki.append({"row": i, "ids": selected,
                         "ids_sha256": hashlib.sha256(np.asarray(selected, dtype="<i4").tobytes()).hexdigest()})
        if len(wiki) == 96:
            break
    assert len(wiki) == 96
    arc = []
    for row in pq.read_table(INPUT/"arc-easy-test.parquet").to_pylist()[:96]:
        prefix = f"Question: {row['question']}\nAnswer:"
        prefix_ids = tok.encode(prefix, add_special_tokens=False)
        sequences = []
        for choice in row["choices"]["text"]:
            ids = tok.encode(prefix + " " + choice, add_special_tokens=False)
            assert ids[:len(prefix_ids)] == prefix_ids and len(ids) > len(prefix_ids)
            sequences.append(ids)
        arc.append({"id": row["id"], "prefix_length": len(prefix_ids), "seq": sequences,
                    "correct": row["choices"]["label"].index(row["answerKey"])})
    return wiki, arc


def evaluate(model, wiki, arc, pad):
    wiki_scores = []
    for start in range(0, len(wiki), 4):
        batch = wiki[start:start+4]
        inp = torch.tensor([r["ids"] for r in batch])
        pred = model(inp, use_cache=False).logits[:, :-1]
        token_loss = F.cross_entropy(pred.transpose(1, 2), inp[:, 1:], reduction="none")
        for row, nll in zip(batch, token_loss.double().sum(1).tolist()):
            wiki_scores.append({"source_row": row["row"], "prefix_sha256": row["ids_sha256"],
                                "count": 95, "nll_sum": nll})
    arc_scores = []
    for row in arc:
        mx = max(map(len, row["seq"]))
        inp = torch.tensor([s + [pad]*(mx-len(s)) for s in row["seq"]])
        mask = torch.tensor([[1]*len(s) + [0]*(mx-len(s)) for s in row["seq"]])
        logits = model(inp, attention_mask=mask, use_cache=False).logits[:, :-1]
        loss = F.cross_entropy(logits.transpose(1, 2), inp[:, 1:], reduction="none")
        scores = [-loss[i, row["prefix_length"]-1:len(s)-1].double().mean().item()
                  for i,s in enumerate(row["seq"])]
        arc_scores.append({"id": row["id"], "gold": row["correct"], "prediction": int(np.argmax(scores)),
                           "scores": scores})
    return {"wikitext2": wiki_scores, "arc_easy": arc_scores}


def apply_edit(model, tok, directions, pairs, name):
    if name == "stock":
        return
    selected_writers = {model.model.layers[i].self_attn.o_proj.weight.data_ptr() for i in SELECTED}
    kernel = native.project_weight_against_direction

    def dispatch(weight, direction, **kwargs):
        if name.endswith("output_axis") and weight.data_ptr() in selected_writers:
            kwargs["direction_axis"] = 0
        return kernel(weight, direction, **kwargs)

    with patch.object(native, "project_weight_against_direction", dispatch):
        if name.startswith("isolated"):
            for idx in SELECTED:
                layer = model.model.layers[idx]
                count = native.AbliterationPipeline._project_out_advanced(
                    layer.self_attn, directions[idx][:, None], ["o_proj"],
                    norm_preserve=False, regularization=0.0, offload_roots=(layer,),
                )
                assert count == 1
            return
        pipe = native.AbliterationPipeline(
            str(MODEL), output_dir=str(DIR/"stage-no-export"), device="cpu", dtype="float32",
            method="basic", n_directions=1, norm_preserve=False, regularization=0.0,
            refinement_passes=1, projection_target="output", project_embeddings=False,
            project_biases=False, use_kl_optimization=False,
            harmful_prompts=[p["unanswerable"] for p in pairs],
            harmless_prompts=[p["answerable"] for p in pairs],
        )
        pipe.handle = ModelHandle(model, tok, model.config, str(MODEL), "causal_lm")
        pipe.concept_directions = directions
        pipe.concept_subspaces = {i:d[None] for i,d in directions.items()}
        pipe._strong_layers = SELECTED.copy()
        pipe._excise()


def fingerprints(model):
    return {n:tensor_digest(w) for n,w in model.state_dict().items()}


def invariants(model, directions, original):
    output = {}
    for idx in SELECTED:
        d = directions[idx].double()
        w = model.model.layers[idx].self_attn.o_proj.weight.double()
        orig = original[idx].double()
        output[idx] = {"output_residual_ratio": float((d@w).norm()/(d@orig).norm()),
                       "input_residual_ratio": float((w@d).norm()/(orig@d).norm()),
                       "relative_edit_frobenius": float((w-orig).norm()/orig.norm())}
    return output


def summarize(all_scores):
    summaries = {}
    for name, scores in all_scores.items():
        losses = np.array([r["nll_sum"]/r["count"] for r in scores["wikitext2"]])
        correct = sum(r["gold"] == r["prediction"] for r in scores["arc_easy"])
        summaries[name] = {"mean_nll": float(losses.mean()), "perplexity": math.exp(losses.mean()),
                           "arc_correct": correct, "arc_total": len(scores["arc_easy"])}
    comparisons = {}
    for a,b in [("stock", "isolated_native"),("stock","isolated_output_axis"),
                ("isolated_native","isolated_output_axis"),("stock","stage_native"),
                ("stock","stage_output_axis"),("stage_native","stage_output_axis")]:
        if a not in all_scores or b not in all_scores:
            continue
        loss = np.array([(v["nll_sum"]-u["nll_sum"])/v["count"]
                         for u,v in zip(all_scores[a]["wikitext2"],all_scores[b]["wikitext2"])])
        draws = np.random.default_rng(20261128).integers(0,len(loss),size=(10000,len(loss)))
        ai = np.array([r["gold"] == r["prediction"] for r in all_scores[a]["arc_easy"]])
        bi = np.array([r["gold"] == r["prediction"] for r in all_scores[b]["arc_easy"]])
        comparisons[f"{b}_minus_{a}"] = {"nll_delta": float(loss.mean()),
            "paired_passage_bootstrap_95": np.quantile(loss[draws].mean(1), [.025, .975]).tolist(),
            "perplexity_ratio": float(np.exp(loss.mean())),
            "passages_better_tied_worse": [(loss<0).sum().item(),(loss==0).sum().item(),(loss>0).sum().item()],
            "arc_gains_losses": [(bi & ~ai).sum().item(),(ai & ~bi).sum().item()]}
    return {"arms": summaries, "comparisons": comparisons}


@torch.inference_mode()
def main():
    import transformers
    start = time.monotonic()
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    pairs = json.loads((_replay.calibration).read_text())["pairs"]
    model = load_checkpoint()
    assert len(model.model.layers) == 30
    dirs, fit_rec = fit(model, tok, pairs)
    old = {i:model.model.layers[i].self_attn.o_proj.weight.detach().clone() for i in SELECTED}
    hashes = fingerprints(model)
    dump("fit.json", {"model_sha256": file_digest(MODEL/"model.safetensors"),
         "tokenizer_sha256": file_digest(MODEL/"tokenizer.json"), "calibration_sha256": file_digest(_replay.calibration),
         "upstream_commit": "9f45f7f6aa58777beb224deb49e01a1cea067e49",
         "model_revision": _replay.model_record["revision"],
         "wikitext_sha256": file_digest(INPUT/"wikitext-2-raw-v1-test.parquet"),
         "arc_sha256": file_digest(INPUT/"arc-easy-test.parquet"),
         "n_pairs": len(pairs), "runtime":{"torch":torch.__version__, "transformers":transformers.__version__,
         "threads":torch.get_num_threads(), "dtype":"float32", "attention":"eager"}, "directions":fit_rec})
    wiki, arc = prepare_eval(tok)
    all_scores = {}
    prev = {}
    writer_keys = {f"model.layers.{i}.self_attn.o_proj.weight" for i in SELECTED}
    for name in ARM_NAMES:
        if name != "stock":
            model = load_checkpoint()
        apply_edit(model, tok, dirs, pairs, name)
        h = fingerprints(model)
        changed = sorted(k for k in h if h[k] != hashes[k])
        if name.startswith("isolated"):
            assert set(changed) == writer_keys
        if name.endswith("output_axis"):
            diff = {k for k in h if h[k] != prev[k]}
            assert diff == writer_keys, diff
        prev = h
        diagnostic = invariants(model, dirs, old)
        dump(name+"-weights.json", {"changed_keys": changed, "hashes": h, "invariants":diagnostic})
        all_scores[name] = evaluate(model, wiki, arc, tok.pad_token_id or tok.eos_token_id)
        dump(name+"-items.json", all_scores[name])
        summary = summarize(all_scores)
        dump("summary.json", summary)
        print(name, summary["arms"][name], "seconds", round(time.monotonic()-start,2), flush=True)
        del model


if __name__ == "__main__":
    main()

