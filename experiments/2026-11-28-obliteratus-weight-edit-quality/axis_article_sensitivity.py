import argparse
from pathlib import Path

_parser = argparse.ArgumentParser(description="Recompute the axis arm article-cluster sensitivity from saved numeric records.")
_parser.add_argument("--results", type=Path, required=True)
_parser.add_argument("--wikitext", type=Path, required=True)
_parser.add_argument("--output", type=Path)
_args = _parser.parse_args()

from collections import Counter
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

folder = _args.results
expected = json.loads((folder / "fit.json").read_text())["wikitext_sha256"]
with _args.wikitext.open("rb") as source:
    if hashlib.file_digest(source, "sha256").hexdigest() != expected:
        raise ValueError("WikiText does not match the scored rows")
rows = pq.read_table(_args.wikitext).to_pylist()
titles = []
article = None
for row in rows:
    stripped = row["text"].strip()
    if re.fullmatch(r"= ([^=].*?) =", stripped):
        article = stripped[2:-2]
    titles.append(article)

report = {}
for ref, comp in [("stock", "isolated_native"), ("stock", "isolated_output_axis"),
                  ("isolated_native", "isolated_output_axis"), ("stage_native", "stage_output_axis")]:
    a = json.loads((folder/(ref + "-items.json")).read_text())["wikitext2"]
    b = json.loads((folder/(comp + "-items.json")).read_text())["wikitext2"]
    assert [r["source_row"] for r in a] == [r["source_row"] for r in b]
    labels = [titles[r["source_row"]] for r in a]
    ordered = sorted(set(labels))
    n_by_article = np.array([labels.count(x) for x in ordered])
    diff = np.array([(v["nll_sum"]-u["nll_sum"])/95 for u,v in zip(a,b)])
    sum_by_article = np.array([sum(d for d,z in zip(diff, labels) if z == x) for x in ordered])
    boot = np.random.default_rng(20261128).integers(0, len(ordered), size=(10000, len(ordered)))
    replicates = sum_by_article[boot].sum(1) / n_by_article[boot].sum(1)
    report[comp + "_minus_" + ref] = {"n_articles": len(ordered), "n_passages": len(a),
        "mean_nll_difference": float(diff.mean()), "article_cluster_bootstrap_95": np.quantile(replicates,[.025,.975]).tolist(),
        "per_article_mean_nll": dict(zip(ordered,(sum_by_article / n_by_article).tolist())), "article_passages": dict(Counter(labels))}
(_args.output or folder/"article-sensitivity.json").write_text(json.dumps(report,indent=2)+"\n")
