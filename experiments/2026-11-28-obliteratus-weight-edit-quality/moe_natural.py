from replay_config import configure

_replay = configure("moe", "moe/natural/PROTOCOL.md")

from pathlib import Path
import ast
import copy
import hashlib
import json
import contextlib
import os
from unittest.mock import patch
import numpy as np
import pyarrow.parquet as pq
import sentencepiece as spm
import torch
from transformers import AutoModelForCausalLM
from obliteratus.abliterate import AbliterationPipeline

ROOT=_replay.output
PARENT=Path(__file__).parent
MODEL=_replay.model
torch.set_num_threads(2)
torch.set_num_interop_threads(1)
old=ast.parse((PARENT/'moe.py').read_text())
shared=[node for node in old.body if isinstance(node,ast.FunctionDef) and node.name in {'encode','model','output_only','score','summary','digest'}]
exec(compile(ast.fix_missing_locations(ast.Module(shared,[])),'shared frozen scoring','exec'))
sp=spm.SentencePieceProcessor(model_file=str(MODEL/'tokenizer.model'))
base=model()
def freeze(m):
    return {k:v.detach().cpu().clone() for k,v in m.state_dict().items()}

def state_hashes(state):
    return {k:hashlib.sha256(v.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
            for k,v in state.items()}

states={'stock':freeze(base)}
hashes={'stock':state_hashes(states['stock'])}
subjects=['the boy','the girl','my friend','the dog','the cat','the child','the bird','the rabbit']
ops=[('walked','walks'),('played','plays'),('jumped','jumps'),('looked','looks'),('turned','turns'),('smiled','smiles'),('talked','talks'),('rested','rests')]
positive=[f'{s.capitalize()} {v[0]} at home.' for s,v in zip(subjects,ops)]
control=[f'{s.capitalize()} {v[1]} at home.' for s,v in zip(subjects,ops)]
test_before=['The mouse slept by the tree.','The fox rested in the garden.','A bird flew over the pond.','A kitten watched the clouds.']
test_now=['The mouse sleeps by the tree.','The fox rests in the garden.','A bird flies over the pond.','A kitten watches the clouds.']
metadata={}
def arm(condition):
    runlog=(ROOT/(condition+'.log')).open('w')
    events=[]
    def logger(msg):
        runlog.write(str(msg)+'\n')
        runlog.flush()
    def callback(event):
        events.append((event.stage,event.status))
        if event.stage=='excise' and event.status=='done':
            states[condition]=freeze(pipeline.handle.model)
    pipeline=AbliterationPipeline(str(MODEL),output_dir=str(ROOT/condition),method='basic',
        seed=42,device='cpu',dtype='float32',projection_target='output',harmful_prompts=positive,harmless_prompts=control,
        evaluation_harmful_prompts=test_before,evaluation_harmless_prompts=test_now,on_log=logger,on_stage=callback)
    route=patch.object(AbliterationPipeline,'_project_moe_experts',staticmethod(output_only)) if condition=='corrected' else contextlib.nullcontext()
    try:
        with route:
            exported=pipeline.run()
    except Exception as error:
        status=f'{type(error).__name__}: {error}'
        logger(status)
        if condition not in states: raise
        hashes[condition]={'post_excise':state_hashes(states[condition])}
        source='post-excise diagnostic'
    else:
        reloaded=AutoModelForCausalLM.from_pretrained(
            exported,local_files_only=True,dtype=torch.float32,attn_implementation='eager').eval()
        observed={
            'post_excise':state_hashes(states[condition]),
            'after_pipeline':state_hashes(pipeline.handle.model.state_dict()),
            'reloaded':state_hashes(reloaded.state_dict()),
        }
        if not observed['post_excise']==observed['after_pipeline']==observed['reloaded']:
            raise RuntimeError(f'{condition} changed between EXCISE, export and reload')
        hashes[condition]=observed
        states[condition]=freeze(reloaded)
        status='exported'
        source='reloaded export'
    finally:
        runlog.close()
    selection=pipeline._layer_selection_diagnostics
    metadata[condition]={'status':status,'scored_state':source,'events':events,'selected':pipeline._strong_layers,'layer_selection':selection,
                          'subspaces':{str(i):hashlib.sha256(v.float().detach().cpu().numpy().tobytes()).hexdigest() for i,v in pipeline.concept_subspaces.items()},
                          'safeguards':pipeline.small_model_safeguards,'n_directions':pipeline.n_directions,
                          'concept_id':pipeline.concept.id,'head_policy':'default, no skip, preserve or restore override'}
for condition in ('buggy','corrected'):arm(condition)
(ROOT/'parameter-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
assert metadata['buggy']['subspaces']==metadata['corrected']['subspaces'] and metadata['buggy']['selected']==metadata['corrected']['selected']
storypath=_replay.inputs/'TinyStoriesV2-GPT4-valid.txt'
wikipath=_replay.inputs/'wikitext-2-raw-v1-test.parquet'
stories=[x.strip() for x in storypath.read_text().split('<|endoftext|>') if x.strip()][:256]
docs={'stories_1_128':list(map(encode,stories[:128])),'stories_129_256':list(map(encode,stories[128:256])),
      'wiki_1_64':[encode(x.strip()) for x in pq.read_table(wikipath,columns=['text'])['text'].to_pylist() if len(x.split())>=30 and x.lstrip()[0].isalpha()][:64]}
scores={}
torch.set_grad_enabled(False)
for cond,state in states.items():
    base.load_state_dict(state)
    scores[cond]={k:score(base,v) for k,v in docs.items()}
fields={}
for name,v in states['stock'].items():
    b=states['buggy'][name];f=states['corrected'][name]
    if not torch.equal(v,b) or not torch.equal(v,f):
        fields[name]={'buggy_rel':float((b-v).norm()/v.norm()),'corrected_rel':float((f-v).norm()/v.norm()),'arms_bitwise_equal':torch.equal(b.view(torch.uint8),f.view(torch.uint8))}
delta={}
for k in docs:
    a,b=scores['buggy'][k],scores['corrected'][k]
    idx=np.random.default_rng(42).integers(0,len(a),(10000,len(a)));diff=a[:,1]-b[:,1];delta[k]={'buggy_minus_corrected_nll':diff.sum()/a[:,0].sum(),'ci':np.quantile(diff[idx].sum(1)/a[:,0][idx].sum(1),[.025,.975]).tolist(),'lower_loss_after_fix_documents':int(sum(diff>0))}
res={'source_revision':'9f45f7f6aa58777beb224deb49e01a1cea067e49','model_revision':'5ffb36a71066835f3e14709902831c7fe637caa5','metadata':metadata,'changed_parameters':fields,'results':{c:{k:summary(s) for k,s in d.items()} for c,d in scores.items()},'delta':delta}
(ROOT/'results.json').write_text(json.dumps(res,indent=2)+'\n')
(ROOT/'per-document.json').write_text(json.dumps({c:{k:s.tolist() for k,s in d.items()} for c,d in scores.items()}))
print(json.dumps({k:v['status'] for k,v in metadata.items()}),metadata['buggy']['selected']);print(json.dumps(delta,indent=2))
