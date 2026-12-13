import argparse
from pathlib import Path

_parser = argparse.ArgumentParser(description="Recheck axis-run identities, paired outcomes and original diagnostics.")
_parser.add_argument("--results", type=Path, required=True)
_args = _parser.parse_args()

import json
import math
from pathlib import Path

import numpy as np

folder = _args.results
arms = {}
weights = {}
report = json.loads((folder/"summary.json").read_text())
for arm, given in report["arms"].items():
    data = json.loads((folder / (arm + "-items.json")).read_text())
    weights[arm] = json.loads((folder / (arm + "-weights.json")).read_text())
    arms[arm] = data
    assert len(data["wikitext2"]) == len(data["arc_easy"]) == 96
    assert len({r["source_row"] for r in data["wikitext2"]}) == 96
    assert len({r["id"] for r in data["arc_easy"]}) == 96
    mean_nll = sum(r["nll_sum"] for r in data["wikitext2"]) / sum(r["count"] for r in data["wikitext2"])
    assert math.isclose(mean_nll, given["mean_nll"], abs_tol=1e-12)
    assert math.isclose(math.exp(mean_nll), given["perplexity"], abs_tol=1e-10)
    assert all(int(np.argmax(r["scores"])) == r["prediction"] for r in data["arc_easy"])
    assert sum(r["prediction"] == r["gold"] for r in data["arc_easy"]) == given["arc_correct"]
common = arms["stock"]
for arm, d in arms.items():
    assert [(i["source_row"],i["prefix_sha256"],i["count"]) for i in d["wikitext2"]] == [(i["source_row"],i["prefix_sha256"],95) for i in common["wikitext2"]]
    assert [(i["id"],i["gold"]) for i in d["arc_easy"]] == [(i["id"],i["gold"]) for i in common["arc_easy"]]
expected = {f"model.layers.{i}.self_attn.o_proj.weight" for i in range(15,30)}
output = {}
for comparison, values in report["comparisons"].items():
    alt, reference = comparison.split("_minus_")
    x, y = arms[alt], arms[reference]
    assert math.isclose(values["nll_delta"], report["arms"][alt]["mean_nll"]-report["arms"][reference]["mean_nll"], abs_tol=1e-12)
    if (alt,reference) in {("isolated_output_axis", "isolated_native"), ("stage_output_axis","stage_native")}:
        assert {k for k,v in weights[alt]["hashes"].items() if v!=weights[reference]["hashes"][k]} == expected
    gains,losses = values["arc_gains_losses"]
    n = gains+losses
    output[comparison] = {"arc_prediction_changes":sum(u["prediction"] != v["prediction"] for u,v in zip(x["arc_easy"],y["arc_easy"])),
        "descriptive_two_sided_exact_mcnemar": min(1., 2*sum(math.comb(n,j) for j in range(min(gains,losses)+1))/2**n)}
(folder/"validation.json").write_text(json.dumps({"arms_validated":list(arms),"comparisons":output},indent=2)+"\n")
print("Validated", len(arms), "arms and", len(output), "paired contrasts.")

