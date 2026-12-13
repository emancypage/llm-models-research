"""Count checkpoint tensor changes and check the provenance of paired edits on CPU."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path

import torch
from safetensors import safe_open

class Checkpoint:
    def __init__(self,root,stack):
        self.files={}
        for p in sorted(root.glob("*.safetensors")):
            reader=stack.enter_context(safe_open(p,framework="pt",device="cpu"))
            for key in reader.keys():
                assert key not in self.files
                self.files[key]=reader
        assert self.files

    def get(self,k):
        return self.files[k].get_tensor(k)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("stock",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    pathways={}
    states={}
    for arm in ("current","corrected"):
        s=json.loads((a.work/arm/"fit.json").read_text())
        assert s["edits"] and s["rankings"]
        states[arm]=s
        pathways[arm]=a.work/arm/("export" if s["status"]=="exported" else "post-excise")
    first=[s["rankings"][0] for s in states.values()]
    assert set(first[0])==set(first[1])
    for key,v in first[0].items():
        assert v["subspace"]==first[1][key]["subspace"] and v["direction"]==first[1][key]["direction"]
        linear="DeltaNet" in v["type"]
        assert (v["ranked"],first[1][key]["ranked"])==(8,16 if linear else 8)
    result={"initial_selected_layers":sorted(map(int,first[0])),
            "initial_fits_bitwise_equal":True,
            "distinct_edited_layers":{k:sorted({e["layer"] for e in s["edits"]}) for k,s in states.items()},
            "selective_call_counts":{k:dict(Counter(e["heads"] for e in s["edits"])) for k,s in states.items()}}
    with ExitStack() as stack:
        ck={k:Checkpoint(path,stack) for k,path in {"base":a.stock,**pathways}.items()}
        # The original multimodal file can additionally contain unused MTP tensors
        # and serialization may choose a different canonical name for tied weights.
        common=set.intersection(*(set(c.files) for c in ck.values()))
        result["key_differences"]={k:sorted(set(c.files)-common) for k,c in ck.items()}
        assert set(ck["current"].files)==set(ck["corrected"].files)
        counts=Counter()
        differing=[]
        for key in sorted(common):
            b,c,f=(ck[k].get(key) for k in ("base","current","corrected"))
            assert b.shape==c.shape==f.shape
            counts["current_vs_base"]+=int(not torch.equal(b,c))
            counts["corrected_vs_base"]+=int(not torch.equal(b,f))
            if not torch.equal(c,f):
                differing.append(key)
        result.update(common_tensors=len(common),changed_from_stock=dict(counts),different_between_edits=differing)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(result["initial_selected_layers"],result["selective_call_counts"],len(differing),flush=True)

if __name__=="__main__":
    torch.set_num_threads(4)
    main()
