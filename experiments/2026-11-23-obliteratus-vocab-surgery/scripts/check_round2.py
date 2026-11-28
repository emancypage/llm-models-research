"""usage: check_round2.py <code> <model-dir>; decodes the round-2 list and counts digits, non-lexical tokens and word numerals."""
import json
import re
import sys
from pathlib import Path

from transformers import AutoTokenizer

from discover_lexical import is_lexical

code, model_dir = sys.argv[1:3]
base = Path(f"/work/runs/{code}/lex")
r1 = set(json.loads((base / "round-1/selection.json").read_text())["selected_token_ids"])
r2 = json.loads((base / "round-2/selection.json").read_text())
ids = sorted({op["source_id"] for op in json.loads((base / "round-2/config.json").read_text())["operations"]})
tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
texts = {i: tok.decode([i], clean_up_tokenization_spaces=False) for i in ids}
NUM = re.compile(r"^\s*(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
                 r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|"
                 r"billion|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|once|twice|half|dozen|single|double|"
                 r"triple|several|few|many)s?\s*$", re.I)
print(json.dumps({"rows": len(ids), "round1": len(r1), "added": r2["added"], "superset_of_round1": r1 <= set(ids),
                  "config_equals_selection": set(ids) == set(r2["selected_token_ids"]),
                  "with_digit": sum(bool(re.search(r"\d", t)) for t in texts.values()),
                  "nonlexical": sum(not is_lexical(t) for t in texts.values()),
                  "special": len(set(ids) & set(tok.all_special_ids)),
                  "word_numerals": sorted(repr(t) for t in texts.values() if NUM.match(t))}, ensure_ascii=False))
