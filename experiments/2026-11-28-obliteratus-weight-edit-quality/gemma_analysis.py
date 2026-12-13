import argparse
from pathlib import Path

_parser = argparse.ArgumentParser(description="Recompute Gemma summaries and diagnostic checks from a completed replay.")
_parser.add_argument("--results", type=Path, required=True)
_parser.add_argument("--protocol", type=Path, default=Path(__file__).resolve().parents[2] / "reports/2026-11-28-obliteratus-weight-edit-quality/data/gemma/PROTOCOL.md")
_args = _parser.parse_args()

import hashlib,json,math,pathlib
import numpy as np
ROOT=_args.results
load=lambda n:json.loads((ROOT/n).read_text())
summary=load('summary.json');frozen=load('frozen_inputs.json');ids=[x['source_index'] for x in frozen['items']]
all_out={};checks={};rng=np.random.default_rng(20261128)
for arm in summary['arms']:
 r=load(arm+'-quality.json');p=r['passages'];assert [x['source_index'] for x in p]==ids
 n=sum(x['target_count'] for x in p);nll=sum(x['nll_sum'] for x in p)/n;c=sum(x['correct_top1'] for x in p)
 assert n==r['target_count'] and math.isclose(nll,r['nll_token_weighted'],abs_tol=1e-12)
 assert c==r['correct_top1'] and math.isclose(c/n,r['top1_accuracy'],abs_tol=1e-12)
 diags={}
 for name in p[0]['norm_diagnostics']:
  diags[name]={}
  for kind in ('pre','post'):
   ss=sum(x['norm_diagnostics'][name][kind+'_sum_squares'] for x in p)
   count=sum(x['norm_diagnostics'][name][kind+'_elements'] for x in p)
   diags[name][kind+'_rms']=math.sqrt(ss/count)
 all_out[arm]={'nll':nll,'perplexity':math.exp(nll),'correct_top1':c,'target_count':n,'top1_accuracy':c/n,'norm_rms':diags}
checks['all_quality_totals_recomputed']=True
for mode in ('pinned','default'):
 a=load(mode+'_native-mutation.json');b=load(mode+'_zero_rows_preserved-mutation.json')
 differences=[name for name,h in a['parameter_hashes'].items() if b['parameter_hashes'][name]!=h]
 allowed=summary['isolation_checks'][mode]['changed_sites'];assert set(differences).issubset(set(allowed))
 checks[mode+'_parameter_differences']=differences
 assert all(summary['isolation_checks'][mode][k] for k in ('all_other_parameters_bit_equal','all_nonzero_rows_bit_equal','zero_rows_match_pristine'))
 a=load(mode+'_native-quality.json')['passages'];b=load(mode+'_zero_rows_preserved-quality.json')['passages']
 idx=rng.integers(0,len(a),(10000,len(a)));den=np.array([x['target_count'] for x in a]);delta=np.array([y['correct_top1']-x['correct_top1'] for x,y in zip(a,b)])
 boot=(delta[idx].sum(1)/den[idx].sum(1))*100
 checks[mode+'_paired_accuracy_pp_95ci_descriptive']=np.quantile(boot,[.025,.975]).tolist()
 groups={}
 for x,y in zip(a,b):
  g=groups.setdefault(str(x['article_ordinal']),{'targets':0,'nll_change_sum':0.0,'correct_change':0,'passages':0})
  g['targets']+=x['target_count'];g['nll_change_sum']+=y['nll_sum']-x['nll_sum'];g['correct_change']+=y['correct_top1']-x['correct_top1'];g['passages']+=1
 for g in groups.values():
  g['nll_delta']=g['nll_change_sum']/g['targets'];g['accuracy_pp']=100*g['correct_change']/g['targets']
 checks[mode+'_per_article_changes']=groups
checks['protocol_sha256_unchanged']=hashlib.sha256(_args.protocol.read_bytes()).hexdigest()==frozen['protocol_sha256'];assert checks['protocol_sha256_unchanged']
output={'arms':all_out,'checks':checks};(ROOT/'verified-analysis.json').write_text(json.dumps(output,indent=2)+'\n')
print(json.dumps(output,indent=2))
