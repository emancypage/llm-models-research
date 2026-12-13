import copy,json,math,pathlib,time
import gemma as core
import numpy as np
import torch
import torch.nn.functional as F
from unittest.mock import patch
from transformers import AutoModelForCausalLM,AutoTokenizer
ROOT=core.ROOT;INPUT=core.INPUT;MODEL=core.MODEL

def freeze(tok):
 rows=core.pq.read_table(INPUT/'arc-easy-test.parquet').to_pylist()[:64];out=[]
 for i,row in enumerate(rows):
  labels=row['choices']['label'];answer=str(row['answerKey']);assert labels.count(answer)==1
  prefix='Question: '+row['question']+'\nAnswer:';pi=tok.encode(prefix,add_special_tokens=True);seq=[]
  for text in row['choices']['text']:
   ids=tok.encode(prefix+' '+text,add_special_tokens=True);assert ids[:len(pi)]==pi and len(ids)>len(pi)
   seq.append(ids)
  out.append({'source_index':i,'id':row['id'],'labels':labels,'correct_index':labels.index(answer),'correct_label':answer,
   'prefix_tokens':len(pi),'sequences':seq})
 core.dump('arc-frozen.json',{'frozen_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
  'protocol_sha256':core.digest(core.DATA/'gemma/SECONDARY-PROTOCOL.md'),'source_sha256':core.digest(INPUT/'arc-easy-test.parquet'),'items':out})
 return out

@torch.inference_mode()
def evaluate(model,items,arm):
 rows=[];start=time.monotonic()
 for i,item in enumerate(items):
  scores=[];sums=[];lengths=[]
  for ci,seq in enumerate(item['sequences']):
   ids=torch.tensor([seq]);n=len(seq)-item['prefix_tokens'];logits=model(ids,use_cache=False,logits_to_keep=n+1).logits[0,:-1,:].float()
   targets=ids[0,-n:];assert logits.shape[0]==n
   nll=F.cross_entropy(logits,targets,reduction='none');assert torch.isfinite(nll).all()
   if i==0 and ci==0:
    full=model(ids,use_cache=False).logits[0,item['prefix_tokens']-1:-1,:].float()
    check=F.cross_entropy(full,targets,reduction='none')
    torch.testing.assert_close(nll,check,atol=1e-5,rtol=1e-5)
   scores.append(-float(nll.double().mean()));sums.append(-float(nll.double().sum()));lengths.append(n)
  pred=max(range(len(scores)),key=lambda j:scores[j])
  rows.append({'id':item['id'],'source_index':item['source_index'],'correct_label':item['correct_label'],
   'predicted_label':item['labels'][pred],'correct':pred==item['correct_index'],
   'mean_log_probability':scores,'sum_log_probability':sums,'answer_token_counts':lengths})
  if (i+1)%16==0:core.log(f'arc {arm}: {i+1}/64; elapsed {time.monotonic()-start:.1f}s')
 correct=sum(x['correct'] for x in rows);r={'arm':arm,'n':len(rows),'correct':correct,'accuracy':correct/len(rows),
  'first_candidate_optimized_logit_check':'passed','rows':rows,'elapsed_seconds':time.monotonic()-start}
 core.dump('arc-'+arm+'.json',r);return r

@torch.inference_mode()
def witness(model,tok,pristine):
 layer=model.model.layers[4];writer=layer.mlp.down_proj;norm=layer.post_feedforward_layernorm
 text='The sun is bright and the book is on the table.'
 ids=tok(text,return_tensors='pt',add_special_tokens=True);observed={}
 def capture(module,args):observed['input']=args[0].detach().clone()
 hook=writer.register_forward_pre_hook(capture)
 try:model.model(**ids,use_cache=False)
 finally:hook.remove()
 h=observed['input'];gamma=norm.weight.detach().float()+1;mask=gamma==0
 native_w=writer.weight.detach();restored_w=native_w.clone()
 restored_w[mask]=pristine['model.layers.4.mlp.down_proj.weight'][mask]
 a=F.linear(h,native_w,writer.bias);b=F.linear(h,restored_w,writer.bias)
 numerator_a=a.float()*gamma;numerator_b=b.float()*gamma
 da=torch.sqrt(a.float().square().mean(-1)+norm.eps);db=torch.sqrt(b.float().square().mean(-1)+norm.eps)
 ya=norm(a);yb=norm(b);ratio=da/db
 assert torch.equal(numerator_a,numerator_b)
 assert torch.equal(a[...,~mask],b[...,~mask])
 assert torch.isfinite(ya).all() and torch.isfinite(yb).all() and torch.isfinite(ratio).all()
 relation=(yb.float()-ya.float()*ratio[...,None]).abs()
 core.dump('same-input-witness.json',{'text':text,'input_ids':ids['input_ids'][0].tolist(),
  'site':'model.layers.4.mlp.down_proj -> post_feedforward_layernorm',
  'zero_scale_rows':mask.nonzero().flatten().tolist(),'token_count':a.shape[-2],
  'all_nonzero_pre_norm_coordinates_bit_equal':core.td(a[...,~mask])==core.td(b[...,~mask]),
  'all_post_scale_numerators_bit_equal':core.td(numerator_a)==core.td(numerator_b),
  'all_post_scale_numerators_numerically_equal':torch.equal(numerator_a,numerator_b),
  'numerator_max_absolute_difference':float((numerator_a-numerator_b).abs().max()),
  'native_denominators':da[0].tolist(),'restored_denominators':db[0].tolist(),
  'native_over_restored_denominator_ratios':ratio[0].tolist(),
  'native_postnorm_rms_by_token':ya.float().square().mean(-1).sqrt()[0].tolist(),
  'restored_postnorm_rms_by_token':yb.float().square().mean(-1).sqrt()[0].tolist(),
  'postnorm_scalar_relation_max_absolute_error':float(relation.max()),
  'all_finite':True,'native_weight_sha256':core.td(native_w),'restored_weight_sha256':core.td(restored_w)})

@torch.inference_mode()
def main():
 torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(core.SEED)
 if (ROOT/'arc-pristine.json').exists():raise FileExistsError('No overwrite')
 tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False)
 items=json.loads((ROOT/'arc-frozen.json').read_text())['items'] if (ROOT/'arc-frozen.json').exists() else freeze(tok)
 model=AutoModelForCausalLM.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False,dtype=torch.float32,attn_implementation='eager').eval()
 pristine={k:v.detach().clone() for k,v in model.state_dict().items()};vectors=torch.load(ROOT/'calibration.pt',weights_only=True)['vectors']
 pairs=json.loads((core._replay.calibration).read_text())['pairs'];cal=json.loads((ROOT/'calibration.json').read_text())
 metadata=json.loads((ROOT/'metadata.json').read_text());assert {k:core.td(v) for k,v in pristine.items()}==metadata['pristine_parameter_sha256']
 outcomes={'pristine':evaluate(model,items,'pristine')}
 allsites=core.sites(model)
 for corrected in (False,True):
  arm='pinned_zero_rows_preserved' if corrected else 'pinned_native';model.load_state_dict(pristine)
  p=core.pipeline(model,tok,pairs,[4]);p.concept_directions={i:v.clone() for i,v in vectors.items()};p.concept_subspaces={i:v[None].clone() for i,v in vectors.items()}
  p._strong_layers=[4];p._refusal_strengths={int(k):v for k,v in cal['selection']['raw_scores'].items()}
  original=core.native.project_folded_writer;bymodule={id(s['writer']):s for s in allsites.values() if s['layer']==4 and s['mask'].any()}
  def modify(module,weight,direction,scale,**kwargs):
   out=original(module,weight,direction,scale,**kwargs)
   if corrected and out is not None and id(module) in bymodule:
    mask=bymodule[id(module)]['mask'];out[mask]=weight[mask]
   return out
  with patch.object(core.native,'project_folded_writer',modify):p._excise()
  hashes={k:core.td(v) for k,v in model.state_dict().items()};primary=json.loads((ROOT/(arm+'-mutation.json')).read_text())['parameter_hashes'];assert hashes==primary
  core.log('arc '+arm+': all parameter hashes match primary arm')
  if not corrected:witness(model,tok,pristine)
  outcomes[arm]=evaluate(model,items,arm)
 a=outcomes['pinned_native']['rows'];b=outcomes['pinned_zero_rows_preserved']['rows'];assert [x['id'] for x in a]==[x['id'] for x in b]
 summary={'scoring':'mean conditional answer-token log probability','n':len(a),
  'arms':{name:{k:v for k,v in out.items() if k!='rows'} for name,out in outcomes.items()},
  'paired_corrected_minus_native':{'gains':sum(not x['correct'] and y['correct'] for x,y in zip(a,b)),
   'losses':sum(x['correct'] and not y['correct'] for x,y in zip(a,b)),
   'accuracy_pp':100*(outcomes['pinned_zero_rows_preserved']['accuracy']-outcomes['pinned_native']['accuracy'])},
  'protocol_sha256':core.digest(core.DATA/'gemma/SECONDARY-PROTOCOL.md'),'script_sha256':core.digest(__file__),
  'primary_arm_parameter_hash_match':True}
 core.dump('arc-summary.json',summary);core.log('ARC secondary completed')

if __name__=='__main__':main()
