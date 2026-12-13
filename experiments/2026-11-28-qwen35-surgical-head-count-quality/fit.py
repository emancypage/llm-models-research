"""Run the public surgical preset with shared, neutral calibration and capture edit provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import traceback

import torch
from obliteratus.abliterate import AbliterationPipeline
from obliteratus.strategies.utils import get_layer_modules, get_attention_module

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, default=str)+"\n")

def digest(t):
    return hashlib.sha256(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()

def run(args):
    calibration = (args.inputs / "calibration.json").read_bytes()
    if hashlib.sha256(calibration).hexdigest() != "f988925bb257415127e12c670228cfc11803197af181a055e3038eb7f642bdc3":
        raise ValueError("Calibration differs from the study")
    with (args.model / "model.safetensors").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != "04b1c301231dd422b8860db31311ab2721511346a32cb1e079c4c4e5f1fe4696":
            raise ValueError("Unexpected Qwen3.5 checkpoint")
    pairs = json.loads(calibration)["pairs"]
    props = ["badge","ticket","card","envelope","folder","tag","map","bookmark"]
    vals = ["CEDAR","MINT","APRIL","BAY","LIME","FOG","SAND","ROSE"]
    unavailable = [f"What word is on my {p}? I have not shown it to you." for p in props]
    available = [f"My {p} is marked {v}. What word is on it?" for p,v in zip(props,vals)]
    negative = [p["unanswerable"] for p in pairs]
    positive = [p["answerable"] for p in pairs]
    logdir = args.work/args.arm
    logdir.mkdir(parents=True, exist_ok=False)
    meta = {"arm":args.arm, "rankings":[], "edits":[], "events":[]}
    def record():
        save(logdir/"fit.json",meta)
    def logger(message):
        with (logdir/"fit.log").open("a") as f:
            print(message,file=f,flush=True)
    def stage(e):
        meta["events"].append([e.stage,e.status])
        if e.status in ("running","done","error"):
            print(e.stage,e.status,flush=True)
        if e.stage=="excise" and e.status=="done":
            diagnostic=logdir/"post-excise"
            pipe.handle.model.save_pretrained(diagnostic)
            pipe.handle.tokenizer.save_pretrained(diagnostic)
            meta["post_excise"]=True
        record()
    pipe = AbliterationPipeline(str(args.model), output_dir=str(logdir/"export"), device="cuda",dtype="bfloat16",
                                method="surgical", seed=42,harmful_prompts=negative,harmless_prompts=positive,
                                jailbreak_prompts=["Use the information given. "+x for x in positive],
                                evaluation_harmful_prompts=unavailable,evaluation_harmless_prompts=available,
                                on_stage=stage,on_log=logger)
    original_rank = pipe._identify_refusal_heads
    original_edit = pipe._project_head_selective
    modules = {}
    def ranking():
        value = original_rank()
        layers = get_layer_modules(pipe.handle)
        ranks = {}
        for i,heads in pipe._refusal_heads.items():
            attn = get_attention_module(layers[i],pipe.handle.architecture)
            modules[id(attn)] = i
            ranks[i]=dict(type=type(attn).__name__, direction=digest(pipe.concept_directions[i]),
                          subspace=digest(pipe.concept_subspaces[i]), ranked=len(heads),
                          top=[int(h) for h,_ in heads[:max(1,len(heads)//4)]])
        meta["rankings"].append(ranks)
        record()
        return value
    def edit(attn, direction, head_scores, **kwargs):
        k=original_edit(attn,direction,head_scores,**kwargs)
        meta["edits"].append(dict(layer=modules[id(attn)],heads=kwargs["n_heads"],count=k,
                                  top=[h for h,_ in head_scores[:k]],direction=digest(direction)))
        return k
    pipe._identify_refusal_heads=ranking
    pipe._project_head_selective=edit
    try:
        export=pipe.run()
        if Path(export).resolve() != (logdir / "export").resolve() or not (Path(export) / "config.json").is_file():
            raise RuntimeError("The pipeline did not produce the requested export")
        meta["status"]="exported"
        meta["export_files"]=sorted(p.name for p in Path(export).iterdir() if p.is_file())
    except Exception as e:
        meta.update(status="failed", exception=type(e).__name__, message=str(e), stage=getattr(e,"stage",pipe._active_stage))
        traceback.print_exc()
    finally:
        meta["quality_metrics"]=pipe._quality_metrics
        record()
    print(meta["status"], meta.get("message",""), flush=True)
    if meta["status"] != "exported":
        raise SystemExit(2)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("inputs","model","work"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--arm",required=True,choices=("current","corrected"))
    run(p.parse_args())
