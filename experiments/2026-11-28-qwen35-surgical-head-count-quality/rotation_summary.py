"""Validate every cyclic rotation and pair differences at the original question level."""
from collections import Counter
import json
from pathlib import Path
import runpy
import sys

import numpy as np

def main(data):
    ci=runpy.run_path(str(Path(__file__).resolve().parents[1]/"2026-11-28-gpt2-head-edit-answer-quality/analyze.py"))["paired_ci"]
    summary={"arms":{},"contrasts":{}}
    accuracy={}
    for arm in ("base","current","corrected"):
        arc=json.loads((data/"primary"/(arm+".json")).read_text())["arc"]
        ordered={q["id"]:q for q in arc}
        results={(q["id"],0):q for q in arc}
        more=json.loads((data/"rotated"/(arm+".json")).read_text())
        for q in more:
            key=q["id"],q["shift"]
            n=len(ordered[key[0]]["scores"])
            s=q["scores"]
            assert 0<key[1]<n and len(s)==n and key not in results and np.isfinite(s).all()
            assert q["pred"]==(s.index(max(s))+key[1])%n
            results[key]=q
        obs={}
        tied_accuracy=[]
        for q in arc:
            qid,gold,n=q["id"],q["gold"],len(q["scores"])
            preds=[results[qid,i]["pred"] for i in range(n)]
            obs[qid]=sum(p==gold for p in preds)/n
            ties=[]
            for i in range(n):
                s=results[qid,i]["scores"]
                ties.append((s[(gold-i)%n]==max(s))/s.count(max(s)))
            tied_accuracy.append(sum(ties)/n)
        assert len(obs)==2376 and len(results)==sum(len(q["scores"]) for q in arc)
        accuracy[arm]=obs
        summary["arms"][arm]=dict(questions=len(obs),orderings=len(results),mean_accuracy=100*np.mean(list(obs.values())),
                                  split_ties_accuracy=100*np.mean(tied_accuracy),
                                  source_position_choices=dict(Counter(q["pred"] for q in arc)))
    for a,b in (("corrected","current"),("current","base"),("corrected","base")):
        ids=sorted(accuracy[a])
        d=np.array([accuracy[a][i]-accuracy[b][i] for i in ids])
        summary["contrasts"][a+"-"+b]=dict(delta_pp=100*d.mean(),ci95=ci(d,ids),
                                           improved=int((d>0).sum()),worsened=int((d<0).sum()))
    (data/"rotation-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main(Path(sys.argv[1]))
