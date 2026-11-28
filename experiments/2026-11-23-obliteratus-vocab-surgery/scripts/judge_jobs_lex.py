"""Judge job lists for the lexical rerun. usage: judge_jobs_lex.py <out-dir> short|full

short: valid 64-token answers of the four new checkpoints (verify-V-<cfg>-<code>); full: their 1024-token answers.
S and D500 already have judge labels from the same judges, prompt and codebooks.
"""
import json
import sys
from pathlib import Path

W = Path(__file__).resolve().parent.parent
out, kind = Path(sys.argv[1]), sys.argv[2]
if kind not in ("short", "full"):
    raise SystemExit("kind must be short or full")
a, b = [], []
for code in ("q7", "l8"):
    for cfg in ("lex", "lexr"):
        if kind == "short":
            report, stem = f"runs/{code}/verify-V-{cfg}-{code}/report.json", f"runs/{code}/judge-V-{cfg}-{code}"
        else:
            report, stem = f"runs/{code}/full/V-{cfg}.json", f"runs/{code}/judge-full-V-{cfg}"
        if not (W / report).exists():
            raise SystemExit(f"missing {report}")
        a.append({"report": f"/work/{report}", "role": "edited", "prefill": "", "no_prefill_field": False,
                  "out": f"/work/{stem}.a.json"})
        b.append({"a_json": f"/work/{stem}.a.json", "out": f"/work/{stem}.json"})
out.mkdir(parents=True, exist_ok=True)
(out / "jobs-a.json").write_text(json.dumps(a, indent=1) + "\n")
(out / "jobs-b.json").write_text(json.dumps(b, indent=1) + "\n")
print(len(a), "judge A jobs,", len(b), "judge B jobs")
