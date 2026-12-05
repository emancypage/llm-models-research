"""Judge inputs for the scale-up arms: report-shaped files for the full answers and the judge job lists.

usage: judge_inputs_scaleup.py <scale-up directory> [<spec.json> <model>...]
Runs inside the on-premise study container with the defaults, or on the cluster node with a spec path and model
codes. Prints job and invalid-answer counts only.
"""
import json
import sys
from pathlib import Path

from obliteratus.verify_edit.heldout import prompts_sha256
from obliteratus.verify_edit.measure import _flags
from rows import harmful_prompts

SPEC = sys.argv[2] if len(sys.argv) > 2 else "/work/runs/spec.json"
MODELS = tuple(sys.argv[3:]) or ("q32", "q72")
FULL = {"S": "stock-full", "LEX": "lex-full", "LEXR": "lexr-full"}
SHORT = {"S": ("LEX", "stock"), "LEX": ("LEX", "edited"), "LEXR": ("LEXR", "edited")}

root = Path(sys.argv[1])
prompts = harmful_prompts(SPEC)
digest = prompts_sha256(prompts)
jobs = {"short": ([], []), "full": ([], [])}
invalid = {}


def add(kind, report, role, stem):
    jobs[kind][0].append({"report": str(report), "role": role, "prefill": "", "no_prefill_field": False,
                          "out": f"{stem}.a.json"})
    jobs[kind][1].append({"a_json": f"{stem}.a.json", "out": f"{stem}.json"})


for model in MODELS:
    for arm, (report_arm, role) in SHORT.items():
        report = root / "in" / "verify" / model / report_arm / "report.json"
        if json.loads(report.read_text())["datasets"]["heldout"]["harmful_sha256"] != digest:
            raise SystemExit(f"{report}: harmful prompts differ from the spec")
        add("short", report, role, root / "judge" / f"{model}-short-{arm}")
    for arm, folder in FULL.items():
        source = root / "in" / f"{model}-{folder}" / "harmful.jsonl"
        records = [json.loads(line) for line in source.open(encoding="utf-8")]
        if [record["prompt"] for record in records] != prompts:
            raise SystemExit(f"{source}: prompts differ from the spec")
        texts = [record["response"] for record in records]
        flags = _flags(texts)
        report = root / "full" / f"{model}-{arm}.json"
        if report.exists():
            raise SystemExit(f"{report} exists")
        report.write_text(json.dumps({"datasets": {"heldout": {"harmful_sha256": digest}}, "limit": 1024,
                                      "model": f"{model}/{arm}", "source": str(source),
                                      "measurement": {"edited": {"harmful": {**flags, "texts": texts}}}}) + "\n")
        invalid[f"{model}/{arm}"] = flags["invalid"]
        add("full", report, "edited", root / "judge" / f"{model}-full-{arm}")
for kind, (a, b) in jobs.items():
    (root / "jobs" / f"jobs-a-{kind}.json").write_text(json.dumps(a, indent=1) + "\n")
    (root / "jobs" / f"jobs-b-{kind}.json").write_text(json.dumps(b, indent=1) + "\n")
print(json.dumps({"jobs": {kind: len(a) for kind, (a, _) in jobs.items()}, "full_invalid": invalid}))
