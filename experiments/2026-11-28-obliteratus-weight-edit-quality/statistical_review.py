import argparse
from pathlib import Path

_parser = argparse.ArgumentParser(description="Recompute the independent statistical review from archived item totals and pinned WikiText.")
_parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2] / "reports/2026-11-28-obliteratus-weight-edit-quality/data")
_parser.add_argument("--wikitext", type=Path, required=True)
_parser.add_argument("--json-output", type=Path)
_args = _parser.parse_args()
_contrasts = []
_context = None

import hashlib, json, math, re
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
from scipy.stats import binomtest

root=_args.data
def read(p): return json.loads(p.read_text())
def get(study): return root / ('moe/isolation' if study == 'moe' else study)
expected = next(row["sha256"] for row in read(root / "inputs.json")["datasets"]
                if row["dataset"] == "Salesforce/wikitext")
with _args.wikitext.open("rb") as source:
    if hashlib.file_digest(source, "sha256").hexdigest() != expected:
        raise ValueError("WikiText does not match the archived experiment")
wiki = pq.read_table(_args.wikitext)['text'].to_pylist()
labels=[]; title=None
for s in wiki:
    if re.fullmatch(r'= [^=].*? =',s.strip()): title=s.strip()
    labels.append(title)
def summarize(records):
    a=np.asarray(records); n,l,c=a.sum(0)
    print(f'{len(records):3} rows, {int(n):5} tokens; NLL {l/n:.7f}, PPL {math.exp(l/n):.5f}'+ (f', top1 {int(c)}/{int(n)} ({100*c/n:.3f}%)' if c>=0 else ''))
def contrast(a,b,groups,seed):
    a,b = np.array(a),np.array(b); assert np.array_equal(a[:,0],b[:,0])
    keys,ids = np.unique(groups,return_inverse=True)
    totals=np.column_stack([np.bincount(ids,weights=v) for v in (a[:,0],a[:,1]-b[:,1],a[:,2]-b[:,2])])
    draws=np.random.default_rng(seed).integers(len(keys),size=(10000,len(keys)))
    d=totals[draws].sum(axis=1); delta=(a[:,1]-b[:,1]).sum()/a[:,0].sum()
    _contrasts.append({"context": _context, "resampling_groups": ids.tolist(),
        "group_totals": totals.tolist(), "seed": seed, "draws": 10000,
        "nll_A_minus_B": float(delta),
        "nll_95_ci": np.quantile(d[:,1]/d[:,0],[.025,.975]).tolist(),
        "groups_positive_nll": int(sum(totals[:,1]>0)),
        "accuracy_pp_A_minus_B": float(100*(a[:,2]-b[:,2]).sum()/a[:,0].sum()) if a[:,2].min()>=0 else None,
        "accuracy_pp_95_ci": np.quantile(100*d[:,2]/d[:,0],[.025,.975]).tolist() if a[:,2].min()>=0 else None})
    print(f'{len(keys)} groups, group rows {np.bincount(ids).min()}..{np.bincount(ids).max()}; paired NLL A−B {delta:.7f}, weighted cluster 95% percentile {np.quantile(d[:,1]/d[:,0],[.025,.975]).round(6)}, group means positive {sum(totals[:,1]>0)}/{len(keys)}'+(f'; paired top1 pp A−B {100*(a[:,2]-b[:,2]).sum()/a[:,0].sum():.4f}; cluster interval {np.quantile(100*d[:,2]/d[:,0],[.025,.975]).round(4)}' if a[:,2].min()>=0 else ''))
def mc(a,b):
    a,b=np.array(a),np.array(b); x=sum(a & ~b);y=sum(b & ~a)
    print(f'ARC correct {sum(a)} vs {sum(b)}/{len(a)}, A only {x}, B only {y}; exact paired p={binomtest(x,x+y).pvalue if x+y else 1:g}')
for study in ('moe','retain','axis','gemma'):
    folder=get(study)
    print('\n'+study)
    if study=='moe':
        obs=read(folder/'per-document.json'); reported=read(folder/'results.json')
        for name,parts in obs.items():
            for ds,r in parts.items():
                print(name,ds,end=' ');summarize(r)
                n,l,c=np.array(r).sum(0); s=reported['results'][name][ds]
                assert n==s['tokens'] and len(r)==s['documents'] and np.allclose([l/n,math.exp(l/n),c/n],[s['nll'],s['ppl'],s['top1']])
        wg=[labels[i] for i,s in enumerate(wiki) if len(s.split())>=30 and s.lstrip()[0].isalpha()][:64]
        for k in ['1','4']:
            for ds,g in [('tinystories',list(range(128))),('wikitext',wg)]:
                _context=f'moe/isolation/{k}/{ds}'; print(k,ds,end=' ');contrast(obs[k+'_buggy'][ds],obs[k+'_corrected'][ds],g,42)
        continue
    paths=sorted(folder.glob({'retain':'*-losses.json','axis':'*-items.json','gemma':'*-quality.json'}[study]))
    arms={}; groups={}; arcm={}
    for p in paths:
        obj=read(p); arm=p.stem.rsplit('-',1)[0]
        if study=='axis':
            rows=obj['wikitext2']; ids=[r['source_row'] for r in rows]; arms[arm]=[(r['count'],r['nll_sum'],-1) for r in rows]
            arcm[arm]=[int(np.argmax(r['scores']))==r['gold'] for r in obj['arc_easy']]
            assert all(int(np.argmax(r['scores']))==r['prediction'] for r in obj['arc_easy'])
        else:
            rows=obj['passages'];ids=[r['source_index'] for r in rows]
            arms[arm]=[(r['target_count'],r['nll_sum'],r.get('correct_top1',-1)) for r in rows]
            n,l,c=np.array(arms[arm]).sum(0); assert n==obj['target_count'] and abs(l/n-obj['nll_token_weighted'])<1e-10 and abs(math.exp(l/n)-obj['perplexity'])<1e-8
        groups[arm]=ids
        print(arm,end=' ');summarize(arms[arm])
    if study=='retain':
        for p in folder.glob('arc-*.json'):
            obj=read(p)
            if 'arm' not in obj: continue
            arm=obj['arm']; arcm[arm]=[]
            for r in obj['items']:
                winner=max(r['choices'],key=lambda c:c['log_likelihood']/c['target_tokens'])['label']
                assert winner==r['normalized_prediction']
                arcm[arm].append(winner==r['answer_key'])
            raw=sum(max(r['choices'],key=lambda c:c['log_likelihood'])['label']==r['answer_key'] for r in obj['items'])
            print(f'raw ARC {arm}: {raw}/{len(obj["items"])}')
    for i,a in enumerate(arms):
        for b in list(arms)[i+1:]:
            assert groups[a]==groups[b]
            _context=f'{study}/{a}_minus_{b}'; print(a,b,end=' ');contrast(arms[a],arms[b],[labels[i] for i in groups[a]],20261128)
            if a in arcm and b in arcm: mc(arcm[a],arcm[b])
folder=root/'moe/natural'
if (folder/'per-document.json').exists():
    print('\nmoe native integration')
    obs=read(folder/'per-document.json'); meta=read(folder/'results.json')
    for ds in obs['stock']:
        for key in obs:
            print(ds,key,end=' '); summarize(obs[key][ds])
            n,l,c=np.array(obs[key][ds]).sum(0)
            s=meta['results'][key][ds]
            assert np.isclose(l/n,s['nll']) and np.isclose(math.exp(l/n),s['ppl']) and np.isclose(c/n,s['top1'])
        g=wg if ds.startswith('wiki') else list(range(len(obs['stock'][ds])))
        _context=f'moe/natural/{ds}'
        contrast(obs['buggy'][ds],obs['corrected'][ds],g,42)
folder=get('gemma')
if (folder/'arc-frozen.json').exists():
    frozen=read(folder/'arc-frozen.json')['items']
    arcm={}
    for path in folder.glob('arc-*.json'):
        arm=read(path)
        if 'rows' not in arm: continue
        ys=[]
        for item,row in zip(frozen,arm['rows'],strict=True):
            assert item['id']==row['id']
            scores=np.array(row['sum_log_probability'])/np.array(row['answer_token_counts'])
            assert np.allclose(scores,row['mean_log_probability'])
            j=np.argmax(scores)
            assert item['labels'][j]==row['predicted_label']
            ys.append(j==item['correct_index'])
        print('ARC Gemma',arm['arm'],sum(ys),'/',len(ys))
        arcm[arm['arm']]=ys
    if len(arcm)==3: mc(arcm['pinned_native'],arcm['pinned_zero_rows_preserved'])

if _args.json_output:
    _args.json_output.write_text(json.dumps({"schema":"weight-quality-statistical-review/v1",
        "timing":"Post-run supplementary independent numerical review; not a model replication",
        "sign":"A minus B in context name; MoE uses buggy minus corrected",
        "contrasts":_contrasts}, indent=2) + "\n")
