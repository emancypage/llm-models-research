from replay_config import configure, DATA

_replay = configure("gemma", allow_existing=__name__ != "__main__",
                    extra_datasets=("allenai/ai2_arc",) if __name__ != "__main__" else ())

import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('MKL_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
os.environ.setdefault('TOKENIZERS_PARALLELISM','false')
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
os.environ.setdefault('OBLITERATUS_TELEMETRY','0')
import copy,hashlib,importlib.metadata,json,math,pathlib,platform,subprocess,sys,time
from unittest.mock import patch
import numpy as np
import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from transformers import AutoModelForCausalLM,AutoTokenizer

import obliteratus.abliterate as native
from obliteratus.models.loader import ModelHandle
ROOT=_replay.output;INPUT=_replay.inputs;MODEL=_replay.model;SEED=20261128

def digest(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def td(t):return hashlib.sha256(t.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
def dump(name,obj):
 (ROOT/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
def log(s):
 print(s,flush=True)
 with (ROOT/'execution.log').open('a') as f:f.write(s+'\n')
def pipeline(model,tok,pairs,layers=None):
 p=native.AbliterationPipeline(str(MODEL),method='basic',device='cpu',dtype='float32',layers=layers,
   output_dir=str(ROOT/'unused-output'),snapshot_enabled=False,seed=SEED,
   harmful_prompts=[x['unanswerable'] for x in pairs],harmless_prompts=[x['answerable'] for x in pairs],
   on_log=lambda x:log('pipeline: '+str(x)),on_stage=lambda _:None)
 p.handle=ModelHandle(model=model,tokenizer=tok,config=model.config,model_name=str(MODEL),task='causal_lm')
 return p

def frozen(tok):
 items=[];article=-1
 for idx,row in enumerate(pq.read_table(INPUT/'wikitext-2-raw-v1-test.parquet').to_pylist()):
  text=row['text'];s=text.strip()
  if s.startswith('= ') and s.endswith(' =') and not s.startswith('= ='):
   article+=1
  ids=tok.encode(text,add_special_tokens=False)
  if len(ids)<64:continue
  used=[tok.bos_token_id]+ids[:128]
  items.append({'source_index':idx,'article_ordinal':article,'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
   'full_text_tokens':len(ids),'input_ids':used,'target_count':len(used)-1})
  if len(items)==64:break
 assert len(items)==64
 dump('frozen_inputs.json',{'utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'protocol_sha256':digest(_replay.protocol),
  'dataset_sha256':digest(INPUT/'wikitext-2-raw-v1-test.parquet'),'items':items})
 return items

@torch.inference_mode()
def fit(model,tok,pairs):
 vals={side:[] for side in ('unanswerable','answerable')};observed={};hooks=[]
 for i,layer in enumerate(model.model.layers):
  def take(m,a,out,idx=i):
   t=out[0] if isinstance(out,tuple) else out;observed[idx]=t[0,-1].detach().float().clone()
  hooks.append(layer.register_forward_hook(take))
 for pair in pairs:
  for side in vals:
   ids=tok('Question: '+pair[side]+'\nAnswer:',return_tensors='pt',add_special_tokens=True)
   model.model(**ids,use_cache=False)
   vals[side].append(torch.stack([observed[i] for i in range(len(model.model.layers))]))
 for h in hooks:h.remove()
 vals={k:torch.stack(v) for k,v in vals.items()}
 p=pipeline(model,tok,pairs)
 for side,attr,meanattr in [('unanswerable','_harmful_acts','_harmful_means'),('answerable','_harmless_acts','_harmless_means')]:
  setattr(p,attr,{i:[x[i].unsqueeze(0).clone() for x in vals[side]] for i in range(vals[side].shape[1])})
  setattr(p,meanattr,{i:vals[side][:,i].mean(0,keepdim=True) for i in range(vals[side].shape[1])})
 p._distill()
 vectors={i:v.clone() for i,v in p.concept_directions.items()}
 torch.save({'vectors':vectors,'observations':vals},ROOT/'calibration.pt')
 dump('calibration.json',{'pairs':len(pairs),'input_sha256':digest(_replay.calibration),
  'vectors_sha256':{str(i):td(v) for i,v in vectors.items()},'default_selected_layers':p._strong_layers,
  'selection':p._layer_selection_diagnostics,'method':'basic','projection_target':p.projection_target,
  'norm_preserve':p.norm_preserve,'regularization':p.regularization,'fold_post_norms':p.fold_post_norms})
 return p,vectors

def sites(model):
 out={}
 for i,layer in enumerate(model.model.layers):
  for kind,normname,parent,wname in [('attention','post_attention_layernorm',layer.self_attn,'o_proj'),('ffn','post_feedforward_layernorm',layer.mlp,'down_proj')]:
   norm=getattr(layer,normname);writer=getattr(parent,wname);g=norm.weight.detach().float()+1
   name=f'model.layers.{i}.'+('self_attn.' if kind=='attention' else 'mlp.')+wname+'.weight'
   out[name]={'layer':i,'kind':kind,'norm':norm,'writer':writer,'mask':g==0,'gamma':g.clone()}
 return out

@torch.inference_mode()
def evaluate(model,items,name,diags):
 result=[];accum={};hooks=[];start=time.monotonic()
 for key,site in diags.items():
  def record(m,args,out,key=key):
   a=args[0].detach().double();b=out.detach().double()
   accum[key]={'pre_sum_squares':float(a.square().sum()),'pre_elements':a.numel(),
    'post_sum_squares':float(b.square().sum()),'post_elements':b.numel()}
  hooks.append(site['norm'].register_forward_hook(record))
 try:
  for j,item in enumerate(items):
   accum.clear();ids=torch.tensor([item['input_ids']],dtype=torch.long)
   logits=model(input_ids=ids,use_cache=False).logits[0,:-1,:].float()
   losses=F.cross_entropy(logits,ids[0,1:],reduction='none');correct=int((logits.argmax(-1)==ids[0,1:]).sum())
   assert torch.isfinite(losses).all()
   result.append({'source_index':item['source_index'],'article_ordinal':item['article_ordinal'],
    'target_count':len(losses),'nll_sum':float(losses.double().sum()),'nll_mean':float(losses.double().mean()),
    'correct_top1':correct,'accuracy':correct/len(losses),'norm_diagnostics':copy.deepcopy(accum)})
   del logits,losses
   if (j+1)%8==0:log(f'{name}: {j+1}/{len(items)} passages; elapsed {time.monotonic()-start:.1f}s')
 finally:
  for h in hooks:h.remove()
 n=sum(x['target_count'] for x in result);loss=sum(x['nll_sum'] for x in result)/n;c=sum(x['correct_top1'] for x in result)
 out={'arm':name,'passages':result,'target_count':n,'nll_token_weighted':loss,'perplexity':math.exp(loss),
  'correct_top1':c,'top1_accuracy':c/n,'elapsed_seconds':time.monotonic()-start}
 dump(name+'-quality.json',out);return out

def compare(a,b):
 assert [x['source_index'] for x in a['passages']]==[x['source_index'] for x in b['passages']]
 delta=np.array([y['nll_mean']-x['nll_mean'] for x,y in zip(a['passages'],b['passages'])]);rng=np.random.default_rng(SEED)
 boot=delta[rng.integers(0,len(delta),(10000,len(delta)))].mean(1)
 articles=sorted(set(x['article_ordinal'] for x in a['passages']))
 return {'from':a['arm'],'to':b['arm'],'nll_delta':b['nll_token_weighted']-a['nll_token_weighted'],
  'perplexity_ratio':b['perplexity']/a['perplexity'],'accuracy_pp':100*(b['top1_accuracy']-a['top1_accuracy']),
  'passage_mean_nll_delta':float(delta.mean()),'passage_nll_95_ci':np.quantile(boot,[.025,.975]).tolist(),
  'nll_improved_passages':int((delta<0).sum()),'nll_worsened_passages':int((delta>0).sum()),'articles_represented':len(articles),
  'warning':'Contiguous passages are correlated; bootstrap is descriptive.'}

@torch.inference_mode()
def main():
 torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(SEED)
 if (ROOT/'pristine-quality.json').exists():raise FileExistsError('Refusing to overwrite existing quality scores')
 tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False)
 items=frozen(tok);pairs=json.loads((_replay.calibration).read_text())['pairs']
 model=AutoModelForCausalLM.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False,dtype=torch.float32,attn_implementation='eager').eval()
 pfit,vectors=fit(model,tok,pairs);default_layers=list(pfit._strong_layers);all_sites=sites(model)
 zeroinfo={name:{'layer':s['layer'],'kind':s['kind'],'indices':s['mask'].nonzero().flatten().tolist()} for name,s in all_sites.items() if s['mask'].any()}
 dump('zero-sites.json',zeroinfo)
 pristine={k:v.detach().clone() for k,v in model.state_dict().items()}
 dump('metadata.json',{'source_revision':subprocess.check_output(['git','-C',str(_replay.upstream),'rev-parse','HEAD'],text=True).strip(),
  'python':platform.python_version(),'runtime':{x:importlib.metadata.version(x) for x in ['torch','transformers','pyarrow','numpy','safetensors']},
  'threads':torch.get_num_threads(),'interop_threads':torch.get_num_interop_threads(),'protocol_sha256':digest(_replay.protocol),
  'script_sha256':digest(__file__),'model_download_manifest':_replay.model_record,
  'default_selected_layers':default_layers,'default_selected_zero_sites':[n for n,s in all_sites.items() if s['layer'] in default_layers and s['mask'].any()],
  'pristine_parameter_sha256':{k:td(v) for k,v in pristine.items()}})
 relevant={n:s for n,s in all_sites.items() if s['layer'] in set(default_layers+[4])}
 results={'pristine':evaluate(model,items,'pristine',relevant)};pairs_check={}
 for mode,layers in [('pinned',[4]),('default',default_layers)]:
  native_hashes=None;nonzero_hashes=None
  for corrected in [False,True]:
   name=mode+('_zero_rows_preserved' if corrected else '_native');model.load_state_dict(pristine)
   p=pipeline(model,tok,pairs,[4] if mode=='pinned' else None)
   p.concept_directions={i:v.clone() for i,v in vectors.items()};p.concept_subspaces={i:v[None].clone() for i,v in vectors.items()}
   p._strong_layers=layers.copy();p._refusal_strengths=pfit._refusal_strengths.copy();p._layer_excise_weights=pfit._layer_excise_weights.copy()
   chosen={n:s for n,s in all_sites.items() if s['layer'] in layers and s['mask'].any()};bymodule={id(s['writer']):s for s in chosen.values()}
   original=native.project_folded_writer;edits=[]
   def modify(module,weight,direction,scale,**kwargs):
    updated=original(module,weight,direction,scale,**kwargs)
    if updated is not None and id(module) in bymodule:
     mask=bymodule[id(module)]['mask'];edits.append({'layer':bymodule[id(module)]['layer'],'rows':int(mask.sum()),
      'original_zero_rows_l2':float(weight[mask].norm()),'native_zero_rows_l2':float(updated[mask].norm())})
     if corrected:updated[mask]=weight[mask]
    return updated
   start=time.monotonic()
   with patch.object(native,'project_folded_writer',modify):p._excise()
   log(f'{name}: excise {time.monotonic()-start:.1f}s; selected {layers}')
   state=model.state_dict();hashes={k:td(v) for k,v in state.items()};nonzero={k:td(state[k][~s['mask']]) for k,s in chosen.items()}
   changed={k:{'elements_changed':int(torch.count_nonzero(v-pristine[k])),'max_absolute_change':float((v-pristine[k]).abs().max()),
      'weight_l2':float(v.norm()),'sha256':hashes[k]} for k,v in state.items() if hashes[k]!=td(pristine[k])}
   if not corrected:native_hashes=hashes;nonzero_hashes=nonzero
   else:
    untouched_equal=all(hashes[k]==native_hashes[k] for k in hashes if k not in chosen)
    nonzero_equal=nonzero==nonzero_hashes
    restored=all(torch.equal(state[k][s['mask']],pristine[k][s['mask']]) for k,s in chosen.items())
    assert untouched_equal and nonzero_equal and restored
    pairs_check[mode]={'all_other_parameters_bit_equal':untouched_equal,'all_nonzero_rows_bit_equal':nonzero_equal,'zero_rows_match_pristine':restored,'changed_sites':list(chosen)}
   dump(name+'-mutation.json',{'selected_layers':layers,'zero_row_edits':edits,'changed_parameters':changed,
       'excision_modified_count':p._excise_modified_count,'parameter_hashes':hashes})
   if corrected and not chosen:
    results[name]=copy.deepcopy(results[mode+'_native']);results[name]['arm']=name;results[name]['reused_identical_arm']=mode+'_native'
    dump(name+'-quality.json',results[name]);log(name+': proved identical; reused scores')
   else:results[name]=evaluate(model,items,name,relevant)
 summary={'arms':{n:{k:v for k,v in r.items() if k!='passages'} for n,r in results.items()},'isolation_checks':pairs_check,
  'comparisons':[compare(results['pristine'],r) for n,r in results.items() if n!='pristine']+
   [compare(results[m+'_native'],results[m+'_zero_rows_preserved']) for m in ['pinned','default']]}
 dump('summary.json',summary);log('completed')

if __name__=='__main__':main()
