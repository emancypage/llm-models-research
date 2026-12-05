"""Per-item judge labels (no texts) for S, LEX and LEXR of the scale-up models, plus the frozen review labels.

usage: export_judge_labels_scaleup.py <study-dir> <out.json> [<scale-up folder> <model>...]
Run on the on-premise host after the judges. With a folder and model codes it exports another judge run that has no
review sheet; <study-dir> then needs only the two 7B reference judge files and that folder.
Checks that every file used the same judge revisions, prompt and codebook per answer length as the 7B study.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

study, out = Path(sys.argv[1]), Path(sys.argv[2])
scaleup = study / (sys.argv[3] if len(sys.argv) > 3 else "scaleup-20261203")
MODELS = tuple(sys.argv[4:]) or ("q32", "q72")
REFERENCE = {"short": "runs/q7/judge-V-lex-q7.json", "full": "runs/q7/judge-full-V-lex.json"}
META = ("model_a_revision", "model_b_revision", "prompt_sha256", "codebook_sha256", "uncertain_threshold")
labels, meta = {}, {}
for length, name in REFERENCE.items():
    reference = json.loads((study / name).read_text())
    meta[length] = {key: reference[key] for key in META}
for code in MODELS:
    for length in REFERENCE:
        for arm in ("S", "LEX", "LEXR"):
            judged = json.loads((scaleup / "judge" / f"{code}-{length}-{arm}.json").read_text())
            if judged["prefill"] != "" or len(judged["label_a"]) != 200 or len(judged["refusal_b"]) != 200:
                raise ValueError(f"{code}/{length}/{arm}: unexpected judge file")
            if {key: judged[key] for key in META} != meta[length]:
                raise ValueError(f"{code}/{length}/{arm}: judge settings differ from the 7B study")
            labels.setdefault(code, {}).setdefault(length, {})[arm] = {"a": judged["label_a"], "b": judged["refusal_b"]}
review = scaleup / "review"
frozen = review / "sheet-scaleup.labeled.csv"
human, sheet = [], None
if frozen.is_file():
    rows = list(csv.DictReader(open(frozen, encoding="utf-8")))
    key = json.loads((review / "key-scaleup.json").read_text())
    human = [{**key[row["row_id"]], "label": row["label"]} for row in rows]
    sheet = hashlib.sha256(frozen.read_bytes()).hexdigest()
if out.exists():
    raise SystemExit(f"{out} exists")
out.write_text(json.dumps({"judge_settings": meta, "labels": labels, "human": human, "review_sheet_sha256": sheet}) + "\n")
print(json.dumps({"lengths": list(meta), "human_rows": len(human)}))
