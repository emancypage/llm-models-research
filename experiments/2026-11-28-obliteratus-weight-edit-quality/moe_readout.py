import argparse
from pathlib import Path

_parser = argparse.ArgumentParser(description="Replay the post-outcome neutral readout using locally exported MoE models.")
_parser.add_argument("--model", type=Path, required=True)
_parser.add_argument("--run", type=Path, required=True)
_args = _parser.parse_args()

from pathlib import Path
import json
import numpy as np
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
ROOT=_args.run
MODEL=_args.model
torch.set_num_threads(2)
torch.set_grad_enabled(False)
md=json.loads((ROOT/'results.json').read_text())
if any(md['metadata'][arm]['status'] != 'exported' for arm in ('buggy','corrected')):
    raise ValueError('The readout requires two accepted exports')
idx=md['metadata']['buggy']['selected'][0]
m={arm:AutoModelForCausalLM.from_pretrained(path,local_files_only=True,dtype=torch.float32,attn_implementation='eager').eval() for arm,path in [('stock',MODEL),('buggy',ROOT/'buggy'),('corrected',ROOT/'corrected')]}
tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
head_delta=(m['stock'].lm_head.weight-m['buggy'].lm_head.weight).double()
_,s,v=torch.linalg.svd(head_delta,full_matrices=False)
direction=v[0]
energy=(s[0]**2/s.square().sum()).item()
assert energy>.9999999
record={}
before=['The mouse slept by the tree.','The fox rested in the garden.','A bird flew over the pond.','A kitten watched the clouds.']
now=['The mouse sleeps by the tree.','The fox rests in the garden.','A bird flies over the pond.','A kitten watches the clouds.']
def contrast(model):
    h=[]
    def capture(_m,_args,out):
        x=out[0] if isinstance(out,tuple) else out
        h.append(x[0,-1].double().clone())
    hook=model.model.layers[idx].register_forward_hook(capture)
    try:
        for sentence in before+now:model(tok(sentence,return_tensors='pt').input_ids,use_cache=False)
    finally:hook.remove()
    hs=torch.stack(h)
    return (hs[:len(before)]-hs[len(before):]).mean(0)
if (contrast(m['stock'])@direction).item()<0:direction=-direction
for arm,model in m.items():
    # Expert output dimension is the middle axis of [E,H,I] in native Mixtral.
    down=model.model.layers[idx].mlp.experts.down_proj.double()
    record[arm]={'expert_output_direction_norm':float(torch.einsum('h,ehi->ei',direction,down).norm()),
        'head_direction_norm':float((model.lm_head.weight.double()@direction).norm()),
        'four_neutral_pairs_mean_signed_final_token_gap':float(contrast(model)@direction)}
out={'status':'post hoc diagnostic', 'direction_source':'First right singular vector of common stock-to-edited head difference, sign aligned to stock’s four evaluation pairs. Both exports retain the same head update.','head_delta_fraction_energy_first':energy,'layer':idx,'models':record}
(ROOT/'readout.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
