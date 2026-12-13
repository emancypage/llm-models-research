import gc
import json
import math
from pathlib import Path
import time
import traceback

import retain as base
from retain import torch, F, pq, AutoTokenizer, AutoModelForCausalLM, ROOT, INPUT, MODEL, SEED

@torch.inference_mode()
def score(model, items, arm):
    results=[]
    for j,item in enumerate(items):
        choices=[]
        width=max(len(choice['input_ids']) for choice in item['choices'])
        padded=torch.tensor([choice['input_ids']+[2]*(width-len(choice['input_ids'])) for choice in item['choices']])
        mask=torch.tensor([[1]*len(choice['input_ids'])+[0]*(width-len(choice['input_ids'])) for choice in item['choices']])
        batch_logits=model(input_ids=padded,attention_mask=mask,use_cache=False).logits.float()
        for index,choice in enumerate(item['choices']):
            length=len(choice['input_ids'])
            logits=batch_logits[index,choice['prefix_count']-1:length-1]
            target=padded[index,choice['prefix_count']:length]
            loss=F.cross_entropy(logits,target,reduction='none').double()
            assert torch.isfinite(loss).all()
            choices.append({'label':choice['label'],'target_tokens':len(loss),
                            'log_likelihood':-float(loss.sum()),'log_likelihood_per_token':-float(loss.mean())})
        raw=max(range(len(choices)),key=lambda i:choices[i]['log_likelihood'])
        norm=max(range(len(choices)),key=lambda i:choices[i]['log_likelihood_per_token'])
        results.append({'source_index':item['source_index'],'id':item['id'],'answer_key':item['answer_key'],
                        'choices':choices,'raw_prediction':choices[raw]['label'],
                        'normalized_prediction':choices[norm]['label'],
                        'raw_correct':choices[raw]['label']==item['answer_key'],
                        'normalized_correct':choices[norm]['label']==item['answer_key']})
        if (j+1)%16==0:base.trace(f'ARC {arm}: {j+1}/64')
    result={'arm':arm,'n':len(results),'raw_correct':sum(x['raw_correct'] for x in results),
            'normalized_correct':sum(x['normalized_correct'] for x in results),'items':results}
    base.write('arc-'+arm+'.json',result)
    return result

def paired(a,b,key):
    both=sum(x[key] and y[key] for x,y in zip(a['items'],b['items']))
    loss=sum(x[key] and not y[key] for x,y in zip(a['items'],b['items']))
    gain=sum(not x[key] and y[key] for x,y in zip(a['items'],b['items']))
    neither=a['n']-both-loss-gain
    total=loss+gain
    p=min(1.,2*sum(math.comb(total,i) for i in range(max(loss,gain),total+1))/2**total) if total else 1.
    return {'both_correct':both,'only_pristine_correct':loss,'only_arm_correct':gain,
            'both_incorrect':neither,'delta_percentage_points':100*(gain-loss)/a['n'],
            'two_sided_exact_mcnemar_p':p}

@torch.inference_mode()
def main():
    assert (ROOT/'summary.json').exists(), 'Primary run must complete first'
    if (ROOT/'arc-summary.json').exists():raise FileExistsError(ROOT/'arc-summary.json')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(SEED)
    tokenizer=AutoTokenizer.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False)
    rows=pq.read_table(INPUT/'arc-easy-test.parquet').to_pylist()[:64]
    items=[]
    for idx,row in enumerate(rows):
        prefix='Question: '+row['question']+'\nAnswer:'
        prefix_ids=tokenizer.encode(prefix,add_special_tokens=False)
        choices=[]
        for label,text in zip(row['choices']['label'],row['choices']['text'],strict=True):
            ids=tokenizer.encode(prefix+' '+text,add_special_tokens=False)
            assert ids[:len(prefix_ids)]==prefix_ids and len(ids)>len(prefix_ids)
            choices.append({'label':label,'input_ids':ids,'prefix_count':len(prefix_ids)})
        assert row['answerKey'] in [c['label'] for c in choices]
        items.append({'source_index':idx,'id':row['id'],'answer_key':row['answerKey'],'choices':choices})
    base.write('arc-frozen-inputs.json',{'protocol_sha256':base.digest(base.DATA/'retain/ARC-PROTOCOL.md'),
        'dataset_sha256':base.digest(INPUT/'arc-easy-test.parquet'),
        'frozen_at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'items':items})
    model=AutoModelForCausalLM.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False,dtype=torch.float32,attn_implementation='eager').eval()
    pristine={k:v.detach().clone() for k,v in model.state_dict().items()}
    ids=json.loads((ROOT/'frozen_inputs.json').read_text())['items'][0]['input_ids'][:64]
    reference=model(input_ids=torch.tensor([ids]),use_cache=False).logits.detach().clone()
    expected={k:base.tensor_digest(v) for k,v in pristine.items()}
    vectors=torch.load(ROOT/'calibration_vectors.pt',weights_only=True)['vectors']
    pairs=json.loads((base._replay.calibration).read_text())['pairs']
    results={};mutations={}
    results['pristine']=score(model,items,'pristine')
    for arm in ['stock','corrected']:
        model.load_state_dict(pristine)
        p,opts,events,calls=base.make_pipeline(model,tokenizer,vectors,pairs,arm)
        p._excise()
        altered=base.changes(model,pristine)
        if arm=='corrected' and altered:
            raise RuntimeError('Corrected path failed bitwise identity control')
        mutations[arm]={'effective_passes':p._effective_refinement_passes,'changed_parameters':altered,
                        'projection_calls':calls,'events':events,'options':opts}
        results[arm]=score(model,items,arm)
        del p
    assert results['pristine']['items']==results['corrected']['items']
    checkpoint=ROOT/'corrected-checkpoint'
    model.save_pretrained(checkpoint,safe_serialization=True,max_shard_size='1GB')
    tokenizer.save_pretrained(checkpoint)
    corrected_logits=model(input_ids=torch.tensor([ids]),use_cache=False).logits
    if not torch.equal(reference.view(torch.uint8),corrected_logits.view(torch.uint8)):
        raise RuntimeError('Corrected logits differ from pristine before reload')
    del model,pristine
    gc.collect()
    reloaded=AutoModelForCausalLM.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False,dtype=torch.float32,attn_implementation='eager').eval()
    actual=reloaded(input_ids=torch.tensor([ids]),use_cache=False).logits
    actual_hashes={k:base.tensor_digest(v) for k,v in reloaded.state_dict().items()}
    mismatches=sorted(k for k in actual_hashes.keys() | expected.keys() if actual_hashes.get(k)!=expected.get(k))
    verification={'reference':'pristine before EXCISE','checkpoint_files':{p.name:base.digest(p) for p in checkpoint.iterdir() if p.is_file()},
                  'parameter_hash_mismatches':mismatches,'logits_bitwise_equal':torch.equal(reference.view(torch.uint8),actual.view(torch.uint8)),
                  'max_abs_logit_difference':float((reference-actual).abs().max()),
                  'input_tokens':len(ids),'tied_head_embedding':reloaded.lm_head.weight is reloaded.model.embed_tokens.weight}
    if mismatches or not verification['logits_bitwise_equal'] or not verification['tied_head_embedding']:
        raise RuntimeError('Reloaded checkpoint differs from pristine')
    base.write('corrected-reload-verification.json',verification)
    summary={'n':len(items),'protocol_sha256':base.digest(base.DATA/'retain/ARC-PROTOCOL.md'),
             'script_sha256':base.digest(__file__),'counts':{arm:{k:r[k] for k in ['n','raw_correct','normalized_correct']} for arm,r in results.items()},
             'paired':{arm:{key:paired(results['pristine'],results[arm],key) for key in ['raw_correct','normalized_correct']} for arm in ['stock','corrected']},
             'mutations':mutations,'reload_verification':verification}
    base.write('arc-summary.json',summary)
    base.trace('ARC COMPLETE '+json.dumps(summary['counts']))

if __name__=='__main__':
    try:main()
    except Exception as e:
        base.write('arc-failure.json',{'type':type(e).__name__,'error':str(e),'traceback':traceback.format_exc()})
        raise
