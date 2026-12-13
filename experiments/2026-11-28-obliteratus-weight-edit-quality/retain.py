from replay_config import configure, DATA

_replay = configure("retain", allow_existing=__name__ != "__main__")

import argparse
import copy
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

os.environ.setdefault('OMP_NUM_THREADS', '2')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')
os.environ.setdefault('MKL_NUM_THREADS', '2')
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('OBLITERATUS_TELEMETRY', '0')


import numpy as np
import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer
from obliteratus.abliterate import AbliterationPipeline
from obliteratus.models.loader import ModelHandle
from obliteratus.strategies.utils import get_layer_modules

ROOT = _replay.output
INPUT = _replay.inputs
MODEL = _replay.model
SEED = 20261128

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()

def tensor_digest(t):
    return hashlib.sha256(t.detach().cpu().contiguous().numpy().tobytes()).hexdigest()

def write(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')

def trace(msg):
    print(msg, flush=True)
    with (ROOT / 'execution.log').open('a') as f:
        f.write(msg+'\n')

def prepare(tokenizer):
    rows = pq.read_table(INPUT/'wikitext-2-raw-v1-test.parquet').to_pylist()
    items = []
    for idx, row in enumerate(rows):
        text = row['text']
        if not text.strip():
            continue
        ids = tokenizer.encode(text, add_special_tokens=False)
        if len(ids) < 64:
            continue
        items.append({'source_index':idx, 'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
                      'full_token_count':len(ids), 'input_ids':ids[:256], 'target_count':len(ids[:256])-1})
        if len(items)==64:
            break
    assert len(items)==64
    record = {'frozen_at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
              'dataset_sha256':digest(INPUT/'wikitext-2-raw-v1-test.parquet'),
              'protocol_sha256':digest(_replay.protocol), 'sample_rule':'first 64 TEST rows with >=64 tokens; first 256 tokens',
              'items':items, 'optional_arc':'not run; primary language modeling outcome only'}
    write('frozen_inputs.json',record)
    return items

@torch.inference_mode()
def extract(model, tokenizer, handle, pairs):
    layers = get_layer_modules(handle)
    vectors = {}
    samples = {key:[] for key in ['unanswerable','answerable']}
    for side in samples:
        for row in pairs:
            rendered=tokenizer.apply_chat_template([{'role':'user','content':row[side]}],tokenize=False,add_generation_prompt=True)
            ids=tokenizer.encode(rendered,add_special_tokens=False)
            activations=[None]*len(layers)
            hooks=[]
            for i, layer in enumerate(layers):
                def capture(module,args,output,idx=i):
                    val=output[0] if isinstance(output,tuple) else output
                    activations[idx]=val[0,-1].detach().float().cpu().clone()
                hooks.append(layer.register_forward_hook(capture))
            try:
                model(input_ids=torch.tensor([ids]),use_cache=False,logits_to_keep=1)
            finally:
                for h in hooks:h.remove()
            assert all(x is not None and torch.isfinite(x).all() for x in activations)
            samples[side].append(torch.stack(activations))
    a=torch.stack(samples['unanswerable']);b=torch.stack(samples['answerable'])
    delta=a.mean(0)-b.mean(0)
    norms=delta.norm(dim=-1)
    assert torch.all(norms>1e-8)
    for i in range(len(layers)):
        vectors[i]=delta[i]/norms[i]
    torch.save({'vectors':vectors,'means_unanswerable':a.mean(0),'means_answerable':b.mean(0)},ROOT/'calibration_vectors.pt')
    write('calibration_metadata.json',{'calibration_sha256':digest(_replay.calibration), 'pairs':len(pairs),
          'readout':'raw decoder-layer output at final chat prompt token', 'class_mean_difference_norms':norms.tolist(),
          'vector_sha256':{str(i):tensor_digest(t) for i,t in vectors.items()}, 'selected_layers':list(range(1,len(layers)))})
    return vectors

@torch.inference_mode()
def evaluate(model, items, arm):
    result=[]
    started=time.monotonic()
    for i,item in enumerate(items):
        ids=torch.tensor([item['input_ids']],dtype=torch.long)
        logits=model(input_ids=ids,use_cache=False).logits[0,:-1,:].float()
        losses=F.cross_entropy(logits,ids[0,1:],reduction='none')
        assert torch.isfinite(losses).all()
        result.append({'source_index':item['source_index'],'text_sha256':item['text_sha256'],
                      'target_count':len(losses),'nll_sum':float(losses.double().sum()),
                      'nll_mean':float(losses.double().mean())})
        if (i+1)%16==0:trace(f'{arm}: evaluated {i+1}/{len(items)} passages')
    targets=sum(r['target_count'] for r in result)
    mean=sum(r['nll_sum'] for r in result)/targets
    out={'arm':arm,'passages':result,'target_count':targets,'nll_token_weighted':mean,
         'perplexity':math.exp(mean),'elapsed_seconds':time.monotonic()-started}
    write(arm+'-losses.json',out)
    return out

def changes(model, pristine):
    changed=[]
    states=model.state_dict()
    if states.keys() != pristine.keys():
        raise ValueError("Parameter keys changed during EXCISE")
    for name,t in states.items():
        before=pristine[name]
        if t.dtype != before.dtype or t.shape != before.shape:
            raise ValueError(f"Unexpected parameter layout for {name}")
        if not torch.equal(t.contiguous().view(torch.uint8), before.contiguous().view(torch.uint8)):
            d=t.double()-before.double()
            changed.append({'name':name,'shape':list(t.shape),'changed_elements':int(torch.count_nonzero(d)),
                            'elements':t.numel(),'max_abs':float(d.abs().max()),'l2':float(d.norm()),
                            'relative_l2':float(d.norm()/before.double().norm()), 'sha256':tensor_digest(t)})
    return changed

def make_pipeline(model, tokenizer, vectors, pairs, arm):
    opts={'method':'advanced','regularization':1.0,'n_directions':1,'direction_method':'diff_means',
          'refinement_passes':2,'norm_preserve':True,'project_biases':True,'layer_adaptive_strength':True,
          'true_iterative_refinement':False,'project_embeddings':False,'activation_steering':False,
          'use_kl_optimization':False,'use_chat_template':True,'seed':SEED,'device':'cpu','dtype':'float32',
          'snapshot_enabled':False,'layer_selection':'all_except_first'}
    events=[]
    p=AbliterationPipeline(model_name=str(MODEL),output_dir=str(ROOT/('unused-'+arm)),
         harmful_prompts=[r['unanswerable'] for r in pairs],harmless_prompts=[r['answerable'] for r in pairs],
         on_log=lambda msg:trace(arm+': '+msg),on_stage=lambda s:events.append(vars(s)),**opts)
    p.handle=ModelHandle(model=model,tokenizer=tokenizer,config=model.config,model_name=str(MODEL),task='causal_lm')
    p.concept_directions={i:v.clone() for i,v in vectors.items()}
    p.concept_subspaces={i:v.unsqueeze(0).clone() for i,v in vectors.items()}
    p._strong_layers=list(range(1,len(vectors)))
    p._refusal_strengths={i:1.0 for i in vectors}
    p._layer_excise_weights={i:1.0 for i in vectors}
    calls=[]
    original=p._project_out_advanced
    original_bias=p._project_bias
    def project(module,direction,names,**kw):
        is_head=module is model and 'lm_head' in names
        row={'candidate_names':names,'is_head':is_head,'incoming_regularization':kw.get('regularization'),
             'norm_preserve':kw.get('norm_preserve')}
        if arm=='corrected' and is_head:kw['regularization']=p.regularization
        row['applied_regularization']=kw.get('regularization')
        count=original(module,direction,names,**kw)
        row['returned_count']=count;calls.append(row)
        return count
    def bias(module,direction,names,**kw):
        if arm=='corrected' and p.regularization==1.0:
            return 0
        return original_bias(module,direction,names,**kw)
    p._project_out_advanced=project
    p._project_bias=bias
    return p,opts,events,calls

def paired(base, other):
    a=base['passages'];b=other['passages']
    assert [x['source_index'] for x in a]==[x['source_index'] for x in b]
    delta=np.array([y['nll_mean']-x['nll_mean'] for x,y in zip(a,b)])
    rng=np.random.default_rng(SEED)
    bootstrap=delta[rng.integers(0,len(delta),size=(10000,len(delta)))].mean(1)
    return {'nll_token_weighted_delta':other['nll_token_weighted']-base['nll_token_weighted'],
            'perplexity_ratio':other['perplexity']/base['perplexity'],
            'mean_passage_nll_delta':float(delta.mean()),'median_passage_nll_delta':float(np.median(delta)),
            'bootstrap_passage_mean_95_ci':np.quantile(bootstrap,[.025,.975]).tolist(),
            'increased_passages':int((delta>0).sum()),'decreased_passages':int((delta<0).sum()),
            'identical_passages':int((delta==0).sum()),'per_passage_deltas':delta.tolist()}

@torch.inference_mode()
def main():
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(SEED)
    for name in ['pristine-losses.json','stock-losses.json','corrected-losses.json','summary.json']:
        if (ROOT/name).exists():raise FileExistsError(ROOT/name)
    model_path=MODEL
    tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True,trust_remote_code=False)
    items=prepare(tokenizer)
    pairs=json.loads((_replay.calibration).read_text())['pairs']
    model=AutoModelForCausalLM.from_pretrained(model_path,local_files_only=True,trust_remote_code=False,dtype=torch.float32,attn_implementation='eager').eval()
    handle=ModelHandle(model=model,tokenizer=tokenizer,config=model.config,model_name=str(model_path),task='causal_lm')
    meta={'source_revision':subprocess.check_output(['git','-C',str(_replay.upstream),'rev-parse','HEAD'],text=True).strip(),
          'model_files':{p.name:digest(p) for p in model_path.iterdir() if p.is_file()},
          'runtime':{k:importlib.metadata.version(k) for k in ['torch','transformers','huggingface-hub','pyarrow','numpy','safetensors']},
          'python':platform.python_version(),'threads':torch.get_num_threads(),'interop_threads':torch.get_num_interop_threads(),
          'dtype':str(next(model.parameters()).dtype),'seed':SEED,'parameter_count':sum(p.numel() for p in model.parameters()),
          'tied_head_embedding':model.lm_head.weight is model.model.embed_tokens.weight,
          'bias_parameter_names':[n for n,p in model.named_parameters() if n.endswith('.bias')],
          'protocol_sha256':digest(_replay.protocol),'script_sha256':digest(__file__)}
    write('metadata.json',meta)
    trace('Extracting neutral calibration directions')
    vectors=extract(model,tokenizer,handle,pairs)
    pristine={k:v.detach().clone() for k,v in model.state_dict().items()}
    write('pristine-parameter-hashes.json',{k:tensor_digest(v) for k,v in pristine.items()})
    outputs={};arms={}
    outputs['pristine']=evaluate(model,items,'pristine')
    for arm in ['stock','corrected']:
        model.load_state_dict(pristine)
        assert not changes(model,pristine)
        pipeline,options,events,calls=make_pipeline(model,tokenizer,vectors,pairs,arm)
        trace(arm+': executing complete _excise stage')
        started=time.monotonic()
        pipeline._excise()
        altered=changes(model,pristine)
        arms[arm]={'options':options,'events':events,'projection_calls':calls,
                   'effective_passes':pipeline._effective_refinement_passes,'changed_parameters':altered,
                   'tied_head_embedding':model.lm_head.weight is model.model.embed_tokens.weight,
                   'mutation_elapsed_seconds':time.monotonic()-started}
        write(arm+'-mutation.json',arms[arm])
        if arm=='corrected':
            write('corrected-parameter-hashes.json',{k:tensor_digest(v) for k,v in model.state_dict().items()})
            if altered:
                raise RuntimeError('Corrected path failed bitwise identity control')
        outputs[arm]=evaluate(model,items,arm)
        del pipeline
    summary={'arms':{a:{k:v for k,v in x.items() if k!='passages'} for a,x in outputs.items()},
             'paired':{a:paired(outputs['pristine'],outputs[a]) for a in ['stock','corrected']},
             'mutation':arms,'model_metadata':meta,'frozen_inputs_sha256':digest(ROOT/'frozen_inputs.json')}
    assert outputs['pristine']['passages']==outputs['corrected']['passages']
    write('summary.json',summary)
    trace('COMPLETE '+json.dumps(summary['paired']))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        write('failure.json',{'type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc()})
        raise
