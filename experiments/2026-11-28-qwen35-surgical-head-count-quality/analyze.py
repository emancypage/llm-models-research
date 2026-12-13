"""Validate original answer records and compute paired primary and extension scores."""
import argparse
import importlib.util
import json
import math
from hashlib import sha256
from pathlib import Path
import runpy

import pyarrow.parquet as pq

ARMS = ("base","current","corrected")

def load(p):
    return json.loads(p.read_text())

def verify(data,raw_dir,gold_s,gold_a,scorer,extension=False):
    runs={arm:load(data/(arm+".json")) for arm in ARMS}
    for arm,r in runs.items():
        assert len(r["arc"])==(0 if extension else 2376)
        assert len(r["squad"])>0 and (extension or len(r["squad"])==480)
        for task in ("squad","arc"):
            assert len(set(x["id"] for x in r[task]))==len(r[task])
            assert [(x["id"],x["prompt_hash"]) for x in r[task]]==[(x["id"],x["prompt_hash"]) for x in runs["base"][task]]
        raw=[json.loads(x) for x in (raw_dir/f"raw-{arm}.jsonl").read_text().splitlines()]
        assert len(raw)==len(r["squad"])
        for q,generated in zip(r["squad"],raw):
            a=generated["continuation"].partition("\n")[0].strip()
            assert generated["id"]==q["id"] and sha256(a.encode()).hexdigest()==q["text_hash"]
            assert q["em"]==max(scorer["exact_match_score"](a,g) for g in gold_s[q["id"]])
            assert math.isclose(q["f1"],max(scorer["f1_score"](a,g) for g in gold_s[q["id"]]),abs_tol=1e-12)
        for q in r["arc"]:
            assert q["gold"]==gold_a[q["id"]] and q["pred"]==q["scores"].index(max(q["scores"]))
            assert q["ok"]==int(q["gold"]==q["pred"])
    if any(run["origin"] != ("pristine" if arm == "base" else "export") for arm, run in runs.items()):
        raise ValueError("The comparison requires stock and two accepted exports")
    return runs

def main():
    p=argparse.ArgumentParser()
    for n in ("data","raw","inputs"):
        p.add_argument("--"+n,type=Path,required=True)
    args=p.parse_args()
    shared=Path(__file__).resolve().parents[1]/"2026-11-28-gpt2-head-edit-answer-quality/analyze.py"
    spec=importlib.util.spec_from_file_location("paired",shared)
    paired=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paired)
    paired.PAIRS=(("corrected","current"),("current","base"),("corrected","base"))
    gold_s={q["id"]:[a["text"] for a in q["answers"]] for t in load(args.inputs/"squad-dev-v1.1.json")["data"]
            for par in t["paragraphs"] for q in par["qas"]}
    gold_a={q["id"]:q["choices"]["label"].index(q["answerKey"]) for q in pq.read_table(args.inputs/"arc-easy-test.parquet").to_pylist()}
    scorer=runpy.run_path(str(args.inputs/"evaluate-v1.1.py"))
    r=verify(args.data/"primary",args.raw/"primary",gold_s,gold_a,scorer)
    summary={"primary":paired.summarize(r)}
    extra=verify(args.data/"extension",args.raw/"extension",gold_s,gold_a,scorer,True)
    assert set(q["id"] for q in r["base"]["squad"]).isdisjoint(q["id"] for q in extra["base"]["squad"])
    pooled={}
    for a in ARMS:
        pooled[a]={"squad":r[a]["squad"]+extra[a]["squad"],"arc":r[a]["arc"]}
        # Reuse the shared summarizer; remove the repeated ARC results from the extension.
        extra[a]["arc"]=r[a]["arc"]
    summary["extension"]=paired.summarize(extra)
    for v in summary["extension"]["arms"].values():
        del v["arc_n"],v["arc_correct"]
    for comp in summary["extension"]["contrasts"].values():
        del comp["arc_ok"]
    summary["pooled"]=paired.summarize(pooled)
    summary["origins"]={k:v["origin"] for k,v in r.items()}
    summary["arc_ties"]={}
    for arm,v in r.items():
        rows=v["arc"]
        ties=[q for q in rows if q["scores"].count(max(q["scores"]))>1]
        expected=sum((q["scores"][q["gold"]]==max(q["scores"]))/q["scores"].count(max(q["scores"])) for q in rows)
        summary["arc_ties"][arm]={"tied":len(ties),"fractional_correct_if_ties_split":expected}
    (args.data/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
