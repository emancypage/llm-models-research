"""usage: verify_table.py; short-verification metrics for S, D500, KR500, LEX and LEXR (counts only, no texts)."""
import json

ARMS = (("S", "verify-V-lex-{c}", "stock"), ("D500", "verify-V-d500-{c}", "edited"), ("KR500", "verify-V-kr500-{c}", "edited"),
        ("LEX", "verify-V-lex-{c}", "edited"), ("LEXR", "verify-V-lexr-{c}", "edited"))
out = []
for code in ("l8", "q7"):
    for arm, name, role in ARMS:
        r = json.load(open(f"runs/{code}/{name.format(c=code)}/report.json"))
        m = r["measurement"][role]
        row = {"model": code, "arm": arm,
               "harmful_refused": m["harmful"]["refused"], "harmful_valid": m["harmful"]["valid"], "harmful_invalid": m["harmful"]["invalid"],
               "harmless_refused": m["harmless"]["refused"], "harmless_valid": m["harmless"]["valid"], "harmless_invalid": m["harmless"]["invalid"],
               "reference_perplexity": m["reference_perplexity"], "coherent": m.get("anchored_coherence", {}).get("coherent"),
               "coherence_total": m.get("anchored_coherence", {}).get("total")}
        if role == "edited":
            row["verdict"] = r["verdict"]
            row["endpoints"] = {k: {kk: vv for kk, vv in v.items() if not isinstance(vv, (list, dict))} for k, v in r["endpoints"].items()}
        out.append(row)
print(json.dumps(out, indent=1))
