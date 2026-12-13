"""All non-original cyclic ARC choice orders; same prompts, decisions and loader as evaluate.py."""
import argparse
from pathlib import Path
import json
import string

import pyarrow.parquet as pq
import torch
from transformers import AutoTokenizer
from obliteratus.models.loader import load_model
from evaluate import chat
from checkpoints import fitted_checkpoint

@torch.inference_mode()
def main():
    p=argparse.ArgumentParser()
    for n in ("inputs","stock","work","out"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--arm",choices=("base","current","corrected"),required=True)
    args=p.parse_args()
    source = args.stock if args.arm == "base" else fitted_checkpoint(args.work, args.arm)[0]
    torch.manual_seed(42)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.benchmark=False
    torch.use_deterministic_algorithms(True,warn_only=True)
    tok=AutoTokenizer.from_pretrained(args.stock,local_files_only=True)
    tok.padding_side="left"
    letters=[tok.encode(i,add_special_tokens=False) for i in "ABCDEF"]
    assert all(len(ids)==1 for ids in letters)
    letters=[ids[0] for ids in letters]
    rows=[]
    for q in pq.read_table(args.inputs/"arc-easy-test.parquet").to_pylist():
        opts=q["choices"]["text"]
        for shift in range(1,len(opts)):
            rotated=opts[shift:]+opts[:shift]
            lines=[f"{string.ascii_uppercase[i]}. {v}" for i,v in enumerate(rotated)]
            ids=chat(tok,"Choose the correct answer. Reply with just its letter.\n\n"+q["question"]+"\n"+"\n".join(lines))
            rows.append((q["id"],shift,len(opts),ids))
    rows.sort(key=lambda r:len(r[3]))
    mod=load_model(str(source),device="cuda",dtype="bfloat16",task="causal_lm").model.eval()
    results=[]
    for k in range(0,len(rows),16):
        batch=rows[k:k+16]
        encoded=tok.pad({"input_ids":[r[3] for r in batch]},padding=True,return_tensors="pt").to("cuda")
        logits=mod(input_ids=encoded.input_ids,attention_mask=encoded.attention_mask,
                   logits_to_keep=1,use_cache=False).logits[:,-1,letters].float().tolist()
        for (qid,shift,n,_),v in zip(batch,logits):
            score=v[:n]
            pred=(score.index(max(score))+shift)%n
            results.append(dict(id=qid,shift=shift,scores=score,pred=pred))
        if k%1024==0:
            print(args.arm,k,len(rows),flush=True)
    args.out.mkdir(exist_ok=True,parents=True)
    (args.out/(args.arm+".json")).write_text(json.dumps(results,separators=(",",":"),allow_nan=False)+"\n")

if __name__=="__main__":
    main()
