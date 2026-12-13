"""Check upstream head ranking and edits against the checkpoint module's input-output map."""
import argparse
from copy import copy
from hashlib import sha256
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import torch
from torch import nn
import transformers
from obliteratus.abliterate import AbliterationPipeline as Pipeline
from obliteratus.models.loader import ModelHandle
from obliteratus.models.qwen35_contracts import validate_qwen35_projection_contract
from obliteratus.strategies.utils import get_attention_module, get_layer_modules

SEEDS = (17, 43, 101)
DTYPES = {"BF16": torch.bfloat16, "F32": torch.float32, "F16": torch.float16}

def materialize(path, meta):
    raw = (path/(meta["name"]+".bin")).read_bytes()
    assert sha256(raw).hexdigest() == meta["sha256"] and len(raw) == meta["bytes"]
    return torch.frombuffer(bytearray(raw), dtype=DTYPES[meta["dtype"]]).view(meta["shape"]).to(device="cuda",dtype=torch.float32)

def effective_map(writer, basis):
    width = basis.shape[1]
    return (writer(basis) - writer(torch.zeros(1,width,device=basis.device))).double()

def projected_response(response, d, target, n, preserve):
    expected = response.clone()
    blocks = expected.view(n, -1, len(d))
    for h in target:
        before = blocks[h].clone()
        v = before @ d
        blocks[h] -= v[:,None]*d
        if preserve:
            blocks[h] *= min(1.10, float(before.norm()/blocks[h].norm()))
    return expected

def analyze_layer(pipe, layer, attn, writer, cfg, is_linear, heads, rank_heads):
    has_conv = type(writer).__name__ == "Conv1D"
    width = writer.weight.shape[0 if has_conv else 1]
    if is_linear:
        assert heads == attn.num_v_heads and width == heads*cfg.linear_value_head_dim
    else:
        assert heads == cfg.num_attention_heads and width == heads*attn.head_dim
    basis = torch.eye(width, device="cuda")
    pristine = writer.weight.detach().clone()
    f0 = effective_map(writer, basis)
    results = []
    for seed in SEEDS:
        writer.weight.copy_(pristine)
        rng = torch.Generator().manual_seed(seed)
        d = nn.functional.normalize(torch.randn(f0.shape[-1],generator=rng),dim=0).cuda()
        pipe._strong_layers = [layer]
        pipe.concept_directions = {layer:d}
        pipe._refusal_heads = {}
        pipe._identify_refusal_heads()
        native = pipe._refusal_heads[layer]
        native_scores = [s for _,s in sorted(native)]
        assert len(native) == rank_heads
        k = max(1,rank_heads//4)
        chosen = [i for i,_ in native[:k]]
        coeff = f0 @ d.double()
        physical_scores = coeff.reshape(heads,-1).norm(dim=1)
        physical_order = physical_scores.argsort(descending=True).tolist()
        target = physical_order[:max(1,heads//4)]
        # This second oracle tests whether the program grouped adjacent physical heads.
        group_scores = coeff.reshape(rank_heads,-1).norm(dim=1)
        group_error = float((torch.tensor(native_scores,device="cuda",dtype=torch.float64)-group_scores).abs().max()/group_scores.max())
        trials = []
        for preserve in (False,True):
            writer.weight.copy_(pristine)
            n = pipe._project_head_selective(attn,d[:,None],native,rank_heads,0.25,preserve,0.)
            assert n == k
            f1 = effective_map(writer,basis)
            diff = f1-f0
            energy = diff.reshape(heads,-1).square().sum(dim=1)
            assert energy.sum() > 0
            changed = torch.nonzero(energy, as_tuple=True)[0].tolist()
            reference = projected_response(f0, d.double(), target, heads, preserve)
            off = sum(energy[i] for i in range(heads) if i not in target)
            trials.append(dict(norm_preserve=preserve, changed=changed, same_physical_set=set(changed)==set(target),
                               off_target_energy_fraction=float(off/energy.sum()),
                               relative_error_vs_reference_update=float((f1-reference).norm()/(reference-f0).norm())))
        count_control = None
        if is_linear and heads != rank_heads:
            # Change only the head count read by ranking and passed to the selective operator.
            writer.weight.copy_(pristine)
            saved_handle = pipe.handle
            pipe.handle = copy(saved_handle)
            pipe.handle.config = SimpleNamespace(num_attention_heads=heads)
            try:
                pipe._refusal_heads = {}
                pipe._identify_refusal_heads()
                reranked = pipe._refusal_heads[layer]
            finally:
                pipe.handle = saved_handle
            assert [h for h,_ in reranked] == physical_order
            checks = []
            for preserve in (False, True):
                writer.weight.copy_(pristine)
                count = pipe._project_head_selective(attn,d[:,None],reranked,heads,.25,preserve,0.)
                if count != len(target):
                    raise RuntimeError(f"Expected {len(target)} heads in block {layer}, got {count}")
                f1 = effective_map(writer,basis)
                expected = projected_response(f0,d.double(),target,heads,preserve)
                magnitude = (f1-f0).reshape(heads,-1).square().sum(dim=1)
                changed = torch.nonzero(magnitude,as_tuple=True)[0].tolist()
                error = float((f1-expected).norm()/(expected-f0).norm())
                assert set(changed) == set(target) and error < 1.e-4
                checks.append(dict(norm_preserve=preserve,changed=changed,relative_error_vs_reference_update=error))
            count_control = dict(top=[h for h,_ in reranked[:len(target)]],edits=checks)
        results.append(dict(seed=seed, native_top=chosen, reference_top=target, native_ranked_heads=len(native),
                            physical_count_control=count_control,
                            native_scores_by_id=native_scores, physical_scores_by_id=physical_scores.tolist(),
                            full_physical_rank_matches=([h for h,_ in native]==physical_order),
                            max_relative_score_error_on_native_groups=group_error, edits=trials))
    writer.weight.copy_(pristine)
    return results

def model_run(path):
    m = json.loads((path/"manifest.json").read_text())
    assert sha256((path/"config.json").read_bytes()).hexdigest() == m["config_sha256"]
    cfg = transformers.AutoConfig.from_pretrained(path, local_files_only=True)
    cfg._attn_implementation = "eager"
    with torch.device("meta"):
        model = getattr(transformers,cfg.architectures[0])(cfg)
    handle = ModelHandle(model=model,tokenizer=None,config=cfg,model_name=m["repo"],task="causal_lm")
    pipe = Pipeline(model_name=m["repo"],method="surgical")
    pipe.handle = handle
    assert pipe.attention_head_surgery and not pipe.invert_refusal
    blocks = get_layer_modules(handle)
    tc = getattr(cfg,"text_config",None) or cfg
    rank_heads = getattr(cfg,"num_attention_heads",None) or getattr(cfg,"n_head",None) or tc.num_attention_heads
    # Check the production hybrid topology allowlist on the actual HF module tree.
    topology = None
    if cfg.model_type == "qwen3_5":
        contract = validate_qwen35_projection_contract(handle)
        topology = vars(contract.topology)
    layers = []
    for idx in sorted({x["layer"] for x in m["tensors"]}):
        attn = get_attention_module(blocks[idx],handle.architecture)
        params = [p for p in m["tensors"] if p["layer"]==idx]
        for param in params:
            module_name,attr = param["name"].split(".")[-2:]
            writer = getattr(attn,module_name)
            weight = materialize(path,param)
            assert getattr(writer,attr).shape == weight.shape
            setattr(writer,attr,nn.Parameter(weight,requires_grad=False))
        is_linear = ".linear_attn." in params[0]["name"]
        physical = tc.linear_num_value_heads if is_linear else tc.num_attention_heads
        tests = analyze_layer(pipe, idx, attn, writer, tc, is_linear, physical, rank_heads)
        layers.append(dict(block=idx,mixer=type(attn).__name__,writer=type(writer).__name__,name=module_name,
                           shape=list(writer.weight.shape),config_heads=rank_heads,physical_heads=physical,tests=tests))
    return dict(inputs=m, architecture=cfg.model_type, topology=topology,layers=layers,
                pipeline_sha256=sha256(Path(inspect.getfile(Pipeline)).read_bytes()).hexdigest())

@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs",type=Path)
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    for path in sorted(args.inputs.iterdir()):
        result = model_run(path)
        result["runtime"] = dict(torch=str(torch.__version__),transformers=transformers.__version__,cuda=torch.version.cuda)
        (args.out/(path.name+".json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
        print(path.name, [(b["block"],b["physical_heads"],len(b["tests"][0]["edits"][0]["changed"])) for b in result["layers"]],flush=True)

if __name__ == "__main__":
    main()
