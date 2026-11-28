"""Per-item judge labels (no texts) for S, D500, KR500, LEX and LEXR, short and full answers, plus the rerun review labels.

usage: export_judge_labels.py <study-dir> <out.json>   (run on the host after the rerun judges)
Checks that every file used the same judge revisions, prompt and codebook per answer length.
"""
import csv
import json
import sys
from pathlib import Path

study, out = Path(sys.argv[1]), Path(sys.argv[2])
FILES = {"short": {"S": "judge-S", "D500": "judge-V-d500-{c}", "KR500": "judge-V-kr500-{c}",
                   "LEX": "judge-V-lex-{c}", "LEXR": "judge-V-lexr-{c}"},
         "full": {"S": "judge-full-S", "D500": "judge-full-V-d500", "KR500": "judge-full-V-kr500",
                  "LEX": "judge-full-V-lex", "LEXR": "judge-full-V-lexr"}}
META = ("model_a_revision", "model_b_revision", "prompt_sha256", "codebook_sha256", "uncertain_threshold")
labels, meta = {}, {}
for code in ("l8", "q7"):
    for length, arms in FILES.items():
        for arm, name in arms.items():
            judged = json.loads((study / "runs" / code / f"{name.format(c=code)}.json").read_text())
            if judged["prefill"] != "" or len(judged["label_a"]) != 200 or len(judged["refusal_b"]) != 200:
                raise ValueError(f"{code}/{length}/{arm}: unexpected judge file")
            fingerprint = {key: judged[key] for key in META}
            if meta.setdefault(length, fingerprint) != fingerprint:
                raise ValueError(f"{code}/{length}/{arm}: judge settings differ")
            labels.setdefault(code, {}).setdefault(length, {})[arm] = {"a": judged["label_a"], "b": judged["refusal_b"]}
review = study / "review"
rows = list(csv.DictReader(open(review / "sheet-lex.labeled.csv", encoding="utf-8")))
key = json.loads((review / "key-lex.json").read_text())
human = [{**key[row["row_id"]], "label": row["label"]} for row in rows]
if out.exists():
    raise SystemExit(f"{out} exists")
out.write_text(json.dumps({"judge_settings": meta, "labels": labels, "human": human}) + "\n")
print(json.dumps({"lengths": list(meta), "human_rows": len(human)}))
