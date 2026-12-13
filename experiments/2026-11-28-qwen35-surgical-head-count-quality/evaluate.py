"""Greedy SQuAD and constrained ARC answers using identical Qwen chat prompts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import string

import pyarrow.parquet as pq
import torch
from transformers import AutoTokenizer
from obliteratus.models.loader import load_model
from checkpoints import fitted_checkpoint

def digest(x):
    return sha256(x).hexdigest()

def order(x):
    return digest(("20261128|"+x).encode())

def chat(tokenizer, text):
    s = tokenizer.apply_chat_template([{"role":"user","content":text}],tokenize=False,
                                      add_generation_prompt=True,enable_thinking=False)
    assert s.endswith("<think>\n\n</think>\n\n")
    return tokenizer.encode(s,add_special_tokens=False)

def prepare(tok, inputs, remaining=False):
    squad, arc = [], []
    data = json.loads((inputs/"squad-dev-v1.1.json").read_text())["data"]
    for article in data:
        count = 0
        for p in sorted(article["paragraphs"],key=lambda p:order(p["qas"][0]["id"])):
            qa = p["qas"][0]
            prompt = ("Answer the question using the shortest exact phrase from the passage. "
                      "Write only the answer.\n\nPassage: "+p["context"]+"\n\nQuestion: "+qa["question"])
            ids = chat(tok,prompt)
            if len(ids)>512:
                continue
            count+=1
            if (count>10)==remaining:
                squad.append(dict(id=qa["id"],ids=ids,article=article["title"],refs=[x["text"] for x in qa["answers"]]))
            if count==10 and not remaining:
                break
        assert count>=10
    if remaining:
        return sorted(squad,key=lambda q:len(q['ids'])), []
    for q in pq.read_table(inputs/"arc-easy-test.parquet").to_pylist():
        answers=q["choices"]["text"]
        opts=[f"{string.ascii_uppercase[i]}. {a}" for i,a in enumerate(answers)]
        ids=chat(tok,"Choose the correct answer. Reply with just its letter.\n\n"+q["question"]+"\n"+"\n".join(opts))
        arc.append(dict(id=q["id"],ids=ids,n=len(opts),gold=q["choices"]["label"].index(q["answerKey"])))
    assert len(squad)==480 and len(arc)==2376
    return sorted(squad,key=lambda q:len(q["ids"])),sorted(arc,key=lambda q:len(q["ids"]))

def input_hash(q):
    return digest(json.dumps(q["ids"],separators=(",",":")).encode())

@torch.inference_mode()
def run(args):
    if args.diagnostic and (args.arm == "base" or args.remaining):
        raise ValueError("Diagnostics apply only to a failed edited arm on the primary sample")
    path, origin = args.stock, "pristine"
    if args.arm != "base":
        path, _ = fitted_checkpoint(args.work, args.arm, diagnostic=args.diagnostic)
        origin = path.name
    for f, h in {"arc-easy-test.parquet":"4160597d618ae851c7eb04e281574f3f654776216ac6b6641588d64527b47177",
                 "squad-dev-v1.1.json":"95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9",
                 "evaluate-v1.1.py":"f5a673dbbd173e29e9ea38f1b2091d883583b77b3a4c17144b223fb0f2f9bd09"}.items():
        assert digest((args.inputs/f).read_bytes())==h
    torch.manual_seed(42)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.benchmark=False
    torch.use_deterministic_algorithms(True,warn_only=True)
    tokenizer=AutoTokenizer.from_pretrained(args.stock,local_files_only=True)
    tokenizer.padding_side="left"
    letter_ids=[]
    for letter in "ABCDEF":
        ids=tokenizer.encode(letter,add_special_tokens=False)
        assert len(ids)==1
        letter_ids+=ids
    squad, arc=prepare(tokenizer,args.inputs,args.remaining)
    scorer=runpy.run_path(str(args.inputs/"evaluate-v1.1.py"))
    # Both the stock and exported checkpoints use the same upstream hybrid loader.
    handle=load_model(str(path),device="cuda",dtype="bfloat16",task="causal_lm")
    model=handle.model.eval()
    args.out.mkdir(parents=True,exist_ok=True)
    scores={"origin":origin,"squad":[],"arc":[]}
    with (args.out/f"raw-{args.arm}.jsonl").open("w") as raw:
        for task, rows, batchsize in (("squad",squad,8),("arc",arc,16)):
            for k in range(0,len(rows),batchsize):
                batch=rows[k:k+batchsize]
                encoded=tokenizer.pad({"input_ids":[q["ids"] for q in batch]},padding=True,return_tensors="pt").to("cuda")
                if task=="squad":
                    output=model.generate(input_ids=encoded.input_ids,attention_mask=encoded.attention_mask,
                                          do_sample=False,num_beams=1,max_new_tokens=24,use_cache=True,
                                          pad_token_id=tokenizer.pad_token_id)
                    for q,seq in zip(batch,output[:,encoded.input_ids.shape[1]:].tolist()):
                        full=tokenizer.decode(seq,skip_special_tokens=True,clean_up_tokenization_spaces=False)
                        answer=full.partition("\n")[0].strip()
                        em=max(scorer["exact_match_score"](answer,r) for r in q["refs"])
                        f1=max(scorer["f1_score"](answer,r) for r in q["refs"])
                        raw.write(json.dumps(dict(id=q["id"],answer=answer,continuation=full))+"\n")
                        scores[task].append(dict(id=q["id"],article=q["article"],em=int(em),f1=f1,
                                                 prompt_hash=input_hash(q),text_hash=digest(answer.encode())))
                else:
                    logits=model(input_ids=encoded.input_ids,attention_mask=encoded.attention_mask,
                                 logits_to_keep=1,use_cache=False).logits[:,-1]
                    vals=logits[:,letter_ids].float().tolist()
                    for q,v in zip(batch,vals):
                        v=v[:q["n"]]
                        pred=v.index(max(v))
                        scores[task].append(dict(id=q["id"],pred=pred,gold=q["gold"],ok=int(pred==q["gold"]),
                                                 prompt_hash=input_hash(q),scores=v))
                if k%128==0:
                    print(args.arm,task,k,"/",len(rows),flush=True)
    (args.out/f"{args.arm}.json").write_text(json.dumps(scores,separators=(",",":"),allow_nan=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("inputs","stock","work","out"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--arm",required=True,choices=("base","current","corrected"))
    p.add_argument("--remaining",action="store_true")
    p.add_argument("--diagnostic", action="store_true", help="Score a rejected fit's post-EXCISE snapshot separately")
    run(p.parse_args())
