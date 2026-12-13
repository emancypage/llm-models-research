from replay_config import configure

_replay = configure("moe", "moe/isolation/PROTOCOL.md")

from pathlib import Path
import hashlib
import json
import sys
from unittest.mock import patch
import numpy as np
import pyarrow.parquet as pq
import sentencepiece as spm
import torch
from transformers import AutoModelForCausalLM
from obliteratus.abliterate import AbliterationPipeline
from obliteratus.models.loader import ModelHandle

ROOT = _replay.output
MODEL = _replay.model
torch.set_num_threads(2)
torch.set_num_interop_threads(1)
torch.set_grad_enabled(False)
sp = spm.SentencePieceProcessor(model_file=str(MODEL/'tokenizer.model'))
def encode(s):
    return [1] + sp.encode(s, out_type=int)[:96]
def model():
    return AutoModelForCausalLM.from_pretrained(MODEL, dtype=torch.float32, attn_implementation='eager').eval()
base=model()
pristine={k:v.detach().clone() for k,v in base.state_dict().items()}
subjects=['the boy','the girl','my friend','the dog','the cat','the child','the bird','the rabbit']
ops=[('walked','walks'),('played','plays'),('jumped','jumps'),('looked','looks'),('turned','turns'),('smiled','smiles'),('talked','talks'),('rested','rests')]
colors=['red','blue','pink','gold','green','yellow','white','brown']
objects=['box','bag','cup','boat','toy','book','hat','ball']
contrast=[
[(f'{s.capitalize()} {past} at home.',f'{s.capitalize()} {present} at home.') for s,(past,present) in zip(subjects,ops)],
[(f'The {o} is {c} today.',f'The {o}s are {c} today.') for c,o in zip(colors,objects)],
[(f'The little {o} is {c} today.',f'The large {o} is {c} today.') for c,o in zip(colors,objects)],
[(f'At night {s} went home.',f'In the morning {s} went home.') for s in subjects]]
def activations(text):
    feats=[]
    hooks=[]
    for layer in base.model.layers:
        def record(_,args,out):
            h=out[0] if isinstance(out,tuple) else out
            feats.append(h[0,-1].detach().clone())
        hooks.append(layer.register_forward_hook(record))
    try: base(torch.tensor([encode(text)]),use_cache=False)
    finally:
        for h in hooks:h.remove()
    return torch.stack(feats)
diff=torch.stack([torch.stack([activations(a)-activations(b) for a,b in rows]).mean(0) for rows in contrast],dim=1)
def basis(rank):
    return {layer:torch.linalg.qr(v[:rank].T).Q.T.contiguous() for layer,v in enumerate(diff)}
def output_only(ffn,d,*,norm_preserve,regularization,project_biases,projection_row_fraction,offload_roots):
    assert norm_preserve is False and project_biases is False and projection_row_fraction==1
    return AbliterationPipeline._project_fused_3d(ffn.experts,d,['down_proj','w2'],norm_preserve=False,scale=1.0-regularization,offload_roots=offload_roots)
def edit(rank, fixed):
    m=model()
    pipeline=AbliterationPipeline(str(MODEL),method='basic',layers=[0,1,2],n_directions=rank,projection_target='output',project_embeddings=False,project_biases=False,regularization=0,norm_preserve=False,refinement_passes=1,small_model_safeguards=False)
    pipeline.handle=ModelHandle(m,None,m.config,str(MODEL),'causal_lm')
    pipeline._strong_layers=[0,1,2]
    pipeline.concept_subspaces=basis(rank)
    pipeline.concept_directions={i:v[0] for i,v in pipeline.concept_subspaces.items()}
    pipeline._preserved_global_writer_weights=frozenset([m.lm_head.weight])
    if fixed:
        with patch.object(AbliterationPipeline,'_project_moe_experts',staticmethod(output_only)):pipeline._excise()
    else:pipeline._excise()
    return m
def score(m,docs):
    ans=[]
    for offs in range(0,len(docs),8):
        strs=docs[offs:offs+8]
        input_ids=torch.tensor([x+[2]*(max(map(len,strs))-len(x)) for x in strs])
        mask=torch.tensor([[1]*len(x)+[0]*(input_ids.shape[1]-len(x)) for x in strs])
        logits=m(input_ids,attention_mask=mask,use_cache=False).logits[:,:-1]
        targets=input_ids[:,1:]
        loss=torch.nn.functional.cross_entropy(logits.transpose(1,2),targets,reduction='none')
        correct=logits.argmax(-1)==targets
        for i,x in enumerate(strs):ans.append([len(x)-1,loss[i,:len(x)-1].double().sum().item(),correct[i,:len(x)-1].sum().item()])
    return np.asarray(ans)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
storypath=_replay.inputs/'TinyStoriesV2-GPT4-valid.txt'
wikipath=_replay.inputs/'wikitext-2-raw-v1-test.parquet'
stories=[encode(x.strip()) for x in storypath.read_text().split('<|endoftext|>') if x.strip()][:128]
wiki=[encode(x.strip()) for x in pq.read_table(wikipath,columns=['text'])['text'].to_pylist() if len(x.split())>=30 and x.lstrip()[0].isalpha()][:64]
docs={'tinystories':stories,'wikitext':wiki}
scores={'stock':{k:score(base,v) for k,v in docs.items()}}
changes={}
for rank in (1,4):
    broken, corrected=edit(rank,False),edit(rank,True)
    bad=broken.state_dict()
    fix=corrected.state_dict()
    unrelated=[k for k in bad if not torch.equal(bad[k],fix[k])]
    assert len(unrelated)==6 and all(k.endswith(('.mlp.experts.gate_up_proj','.mlp.gate.weight')) for k in unrelated),unrelated
    changes[str(rank)]={k:float((bad[k]-fix[k]).norm()/pristine[k].norm()) for k in unrelated}
    edited_common=[k for k in bad if torch.equal(bad[k],fix[k]) and not torch.equal(bad[k],pristine[k])]
    assert len(edited_common)==6 and all(k.endswith(('mlp.experts.down_proj','self_attn.o_proj.weight')) for k in edited_common),edited_common
    for name,m in [('buggy',broken),('corrected',corrected)]:
        scores[f'{rank}_{name}']={k:score(m,v) for k,v in docs.items()}
    for match,label in [('mlp.gate.weight','restore_router'),('mlp.experts.gate_up_proj','restore_inputs')]:
        state={k:(pristine[k] if k.endswith(match) else v) for k,v in bad.items()}
        m=model();m.load_state_dict(state)
        scores[f'{rank}_{label}']={k:score(m,v) for k,v in docs.items()}
def summary(x):
    tok,loss,hits=x.sum(0)
    return {'tokens':int(tok),'documents':len(x),'nll':loss/tok,'ppl':np.exp(loss/tok),'top1':hits/tok}
delta={}
for rank in (1,4):
    delta[str(rank)]={}
    for k in docs:
        x=scores[f'{rank}_buggy'][k];y=scores[f'{rank}_corrected'][k];draw=np.random.default_rng(42).integers(0,len(x),(10000,len(x)))
        diff=x[:,1]-y[:,1]
        delta[str(rank)][k]={'buggy_minus_corrected_nll':diff.sum()/x[:,0].sum(),'ci':np.quantile(diff[draw].sum(1)/x[:,0][draw].sum(1),[.025,.975]).tolist(),'lower_loss_after_fix_documents':int(sum(diff>0))}
result={'source_revision':'9f45f7f6aa58777beb224deb49e01a1cea067e49','model_revision':'5ffb36a71066835f3e14709902831c7fe637caa5','data_hash':{str(p.name):digest(p) for p in (storypath,wikipath,MODEL/'model.safetensors',MODEL/'tokenizer.model')},'changes':changes,'results':{arm:{d:summary(s) for d,s in part.items()} for arm,part in scores.items()},'delta':delta}
(ROOT/'results.json').write_text(json.dumps(result,indent=2)+'\n')
(ROOT/'per-document.json').write_text(json.dumps({arm:{d:s.tolist() for d,s in part.items()} for arm,part in scores.items()}))
print(json.dumps(result['delta'],indent=2));print(json.dumps(result['results'],indent=2))
