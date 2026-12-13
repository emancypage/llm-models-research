import argparse
import json
import math
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def equal(actual, expected):
    if isinstance(expected, list):
        assert len(actual) == len(expected), (actual, expected)
        for a, b in zip(actual, expected):
            equal(a, b)
    else:
        assert math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9), (actual, expected)


def passage_interval(delta, seed=20261128):
    import numpy as np
    values = np.asarray(delta)
    draws = np.random.default_rng(seed).integers(0, len(values), (10000, len(values)))
    return np.quantile(values[draws].mean(1), [.025, .975]).tolist()


def weighted_interval(delta, counts, seed=42):
    import numpy as np
    values, counts = np.asarray(delta), np.asarray(counts)
    draws = np.random.default_rng(seed).integers(0, len(values), (10000, len(values)))
    return np.quantile(values[draws].sum(1) / counts[draws].sum(1), [.025, .975]).tolist()


def quality(path):
    record = load(path)
    rows = record["passages"]
    count = sum(r["target_count"] for r in rows)
    nll = sum(r["nll_sum"] for r in rows) / count
    equal(record["target_count"], count)
    equal(record["nll_token_weighted"], nll)
    equal(record["perplexity"], math.exp(nll))
    for row in rows:
        equal(row["nll_mean"], row["nll_sum"] / row["target_count"])
    if "correct_top1" in record:
        hits = sum(r["correct_top1"] for r in rows)
        equal(record["correct_top1"], hits)
        equal(record["top1_accuracy"], hits / count)
    return record


def verify_retain(folder):
    if not (folder / "summary.json").exists():
        return 0
    summary = load(folder / "summary.json")
    records = {name: quality(folder / (name + "-losses.json")) for name in summary["arms"]}
    base = records["pristine"]
    for name, comparison in summary["paired"].items():
        other = records[name]
        assert [r["source_index"] for r in base["passages"]] == [r["source_index"] for r in other["passages"]]
        delta = [b["nll_mean"] - a["nll_mean"] for a, b in zip(base["passages"], other["passages"])]
        equal(comparison["nll_token_weighted_delta"], other["nll_token_weighted"] - base["nll_token_weighted"])
        equal(comparison["perplexity_ratio"], other["perplexity"] / base["perplexity"])
        equal(comparison["per_passage_deltas"], delta)
        equal(comparison["bootstrap_passage_mean_95_ci"], passage_interval(delta))
    assert records["pristine"]["passages"] == records["corrected"]["passages"]
    supplemental = folder / "independent-verification.json"
    if supplemental.exists():
        record = load(supplemental)
        if "supplemental_token_weighted_passage_bootstrap_95_ci" in record:
            a, b = base["passages"], records["stock"]["passages"]
            equal(record["supplemental_token_weighted_passage_bootstrap_95_ci"],
                  weighted_interval([y["nll_sum"] - x["nll_sum"] for x, y in zip(a, b)],
                                    [x["target_count"] for x in a], 20261128))
    if (folder / "arc-summary.json").exists():
        arc = load(folder / "arc-summary.json")
        rows = {name: load(folder / ("arc-" + name + ".json"))["items"] for name in arc["counts"]}
        for name, items in rows.items():
            equal(arc["counts"][name]["n"], len(items))
            for item in items:
                for prefix, field in (("raw", "log_likelihood"), ("normalized", "log_likelihood_per_token")):
                    selected = max(item["choices"], key=lambda row: row[field])["label"]
                    assert item[prefix + "_prediction"] == selected
                    assert item[prefix + "_correct"] == (selected == item["answer_key"])
            for prefix in ("raw", "normalized"):
                equal(arc["counts"][name][prefix + "_correct"], sum(r[prefix + "_correct"] for r in items))
        for name, pairs in arc["paired"].items():
            for key, result in pairs.items():
                a, b = rows["pristine"], rows[name]
                losses = sum(x[key] and not y[key] for x, y in zip(a, b))
                gains = sum(not x[key] and y[key] for x, y in zip(a, b))
                equal(result["only_pristine_correct"], losses)
                equal(result["only_arm_correct"], gains)
                equal(result["delta_percentage_points"], 100 * (gains - losses) / len(a))
                total = losses + gains
                p = min(1., 2 * sum(math.comb(total, i) for i in range(min(losses, gains) + 1)) / 2**total)
                equal(result["two_sided_exact_mcnemar_p"], p)
    return len(records)


def verify_axis(folder):
    if not (folder / "summary.json").exists():
        return 0
    summary = load(folder / "summary.json")
    records = {name: load(folder / (name + "-items.json")) for name in summary["arms"]}
    for name, record in records.items():
        means = [r["nll_sum"] / r["count"] for r in record["wikitext2"]]
        equal(summary["arms"][name]["mean_nll"], sum(means) / len(means))
        equal(summary["arms"][name]["perplexity"], math.exp(sum(means) / len(means)))
        equal(summary["arms"][name]["arc_correct"], sum(r["prediction"] == r["gold"] for r in record["arc_easy"]))
    for name, comparison in summary["comparisons"].items():
        after, before = name.split("_minus_")
        a, b = records[before], records[after]
        assert [r["source_row"] for r in a["wikitext2"]] == [r["source_row"] for r in b["wikitext2"]]
        delta = [(y["nll_sum"] - x["nll_sum"]) / y["count"] for x, y in zip(a["wikitext2"], b["wikitext2"])]
        equal(comparison["nll_delta"], sum(delta) / len(delta))
        equal(comparison["paired_passage_bootstrap_95"], passage_interval(delta))
        gains = sum(x["prediction"] != x["gold"] and y["prediction"] == y["gold"] for x, y in zip(a["arc_easy"], b["arc_easy"]))
        losses = sum(x["prediction"] == x["gold"] and y["prediction"] != y["gold"] for x, y in zip(a["arc_easy"], b["arc_easy"]))
        equal(comparison["arc_gains_losses"], [gains, losses])
        validation = folder / "validation.json"
        if validation.exists():
            total = gains + losses
            p = min(1., 2 * sum(math.comb(total, i) for i in range(min(gains, losses) + 1)) / 2**total)
            equal(load(validation)["comparisons"][name]["descriptive_two_sided_exact_mcnemar"], p)
    sensitivity = folder / "article-sensitivity.json"
    if sensitivity.exists():
        for record in load(sensitivity).values():
            labels = sorted(record["article_passages"])
            counts = [record["article_passages"][name] for name in labels]
            totals = [record["per_article_mean_nll"][name] * n for name, n in zip(labels, counts)]
            equal(record["article_cluster_bootstrap_95"], weighted_interval(totals, counts, 20261128))
    return len(records)


def verify_gemma(folder):
    if not (folder / "summary.json").exists():
        return 0
    summary = load(folder / "summary.json")
    records = {name: quality(folder / (name + "-quality.json")) for name in summary["arms"]}
    for comparison in summary["comparisons"]:
        a, b = records[comparison["from"]], records[comparison["to"]]
        assert [r["source_index"] for r in a["passages"]] == [r["source_index"] for r in b["passages"]]
        delta = [y["nll_mean"] - x["nll_mean"] for x, y in zip(a["passages"], b["passages"])]
        equal(comparison["nll_delta"], b["nll_token_weighted"] - a["nll_token_weighted"])
        equal(comparison["accuracy_pp"], 100 * (b["top1_accuracy"] - a["top1_accuracy"]))
        equal(comparison["passage_nll_95_ci"], passage_interval(delta))
    analysis_path = folder / "verified-analysis.json"
    if analysis_path.exists():
        analysis = load(analysis_path)
        for name, calculated in analysis["arms"].items():
            measured = records[name]
            equal(calculated["nll"], measured["nll_token_weighted"])
            equal(calculated["top1_accuracy"], measured["top1_accuracy"])
            for site, values in calculated["norm_rms"].items():
                for kind in ("pre", "post"):
                    sums = sum(r["norm_diagnostics"][site][kind + "_sum_squares"] for r in measured["passages"])
                    count = sum(r["norm_diagnostics"][site][kind + "_elements"] for r in measured["passages"])
                    equal(values[kind + "_rms"], math.sqrt(sums / count))
        for mode in ("pinned", "default"):
            a, b = records[mode + "_native"]["passages"], records[mode + "_zero_rows_preserved"]["passages"]
            delta = [100 * (y["correct_top1"] - x["correct_top1"]) for x, y in zip(a, b)]
            equal(analysis["checks"][mode + "_paired_accuracy_pp_95ci_descriptive"],
                  weighted_interval(delta, [x["target_count"] for x in a], 20261128))
            for article, values in analysis["checks"][mode + "_per_article_changes"].items():
                pairs = [(x, y) for x, y in zip(a, b) if str(x["article_ordinal"]) == article]
                count = sum(x["target_count"] for x, y in pairs)
                equal(values["targets"], count)
                equal(values["nll_delta"], sum(y["nll_sum"] - x["nll_sum"] for x, y in pairs) / count)
                equal(values["accuracy_pp"], 100 * sum(y["correct_top1"] - x["correct_top1"] for x, y in pairs) / count)
    if (folder / "arc-summary.json").exists():
        arc = load(folder / "arc-summary.json")
        observations = {name: load(folder / ("arc-" + name + ".json"))["rows"] for name in arc["arms"]}
        frozen = {row["id"]: row for row in load(folder / "arc-frozen.json")["items"]}
        for name, rows in observations.items():
            equal(arc["arms"][name]["correct"], sum(r["correct"] for r in rows))
            equal(arc["arms"][name]["accuracy"], sum(r["correct"] for r in rows) / len(rows))
            for row in rows:
                index = max(range(len(row["mean_log_probability"])), key=lambda i: row["mean_log_probability"][i])
                assert frozen[row["id"]]["labels"][index] == row["predicted_label"]
                assert row["correct"] == (row["predicted_label"] == row["correct_label"])
        a, b = observations["pinned_native"], observations["pinned_zero_rows_preserved"]
        gains = sum(not x["correct"] and y["correct"] for x, y in zip(a, b))
        losses = sum(x["correct"] and not y["correct"] for x, y in zip(a, b))
        equal(arc["paired_corrected_minus_native"]["gains"], gains)
        equal(arc["paired_corrected_minus_native"]["losses"], losses)
        equal(arc["paired_corrected_minus_native"]["accuracy_pp"], 100 * (gains - losses) / len(a))
    witness_path = folder / "same-input-witness.json"
    if witness_path.exists():
        witness = load(witness_path)
        assert witness["all_nonzero_pre_norm_coordinates_bit_equal"]
        assert witness["all_post_scale_numerators_bit_equal"] and witness["all_finite"]
        for native, restored, ratio in zip(witness["native_denominators"], witness["restored_denominators"], witness["native_over_restored_denominator_ratios"]):
            assert math.isclose(native / restored, ratio, rel_tol=1e-6)
        for native, restored, ratio in zip(witness["native_postnorm_rms_by_token"], witness["restored_postnorm_rms_by_token"], witness["native_over_restored_denominator_ratios"]):
            assert math.isclose(native * ratio, restored, rel_tol=1e-5, abs_tol=1e-5)
    return len(records)


def verify_moe(folder):
    if not (folder / "results.json").exists():
        return 0
    summary, records = load(folder / "results.json"), load(folder / "per-document.json")
    for arm, datasets in records.items():
        for dataset, rows in datasets.items():
            counts, losses, hits = [sum(row[column] for row in rows) for column in range(3)]
            result = summary["results"][arm][dataset]
            equal(result["documents"], len(rows))
            equal(result["tokens"], counts)
            equal(result["nll"], losses / counts)
            equal(result["ppl"], math.exp(losses / counts))
            equal(result["top1"], hits / counts)
    comparisons = []
    if "buggy" in records:
        comparisons = [("buggy", "corrected", dataset, record) for dataset, record in summary["delta"].items()]
    else:
        comparisons = [(rank + "_buggy", rank + "_corrected", dataset, record)
                       for rank, datasets in summary["delta"].items() for dataset, record in datasets.items()]
    for before, after, dataset, record in comparisons:
        a, b = records[before][dataset], records[after][dataset]
        assert [x[0] for x in a] == [x[0] for x in b]
        delta, counts = [x[1] - y[1] for x, y in zip(a, b)], [x[0] for x in a]
        equal(record["buggy_minus_corrected_nll"], sum(delta) / sum(counts))
        equal(record["ci"], weighted_interval(delta, counts))
        equal(record["lower_loss_after_fix_documents"], sum(x > 0 for x in delta))
    for path in folder.glob("*-pipeline-metadata.json"):
        quality = load(path)["quality_metrics"]
        equal(quality["perplexity_increase"], quality["perplexity"] / quality["baseline_perplexity"])
        equal(quality["capability_score"], sum(quality["capability_results"].values()) / quality["capability_total_count"])
    return len(records)


def verify(data):
    checked = verify_retain(data / "retain") + verify_axis(data / "axis") + verify_gemma(data / "gemma")
    checked += verify_moe(data / "moe/isolation") + verify_moe(data / "moe/natural")
    print(f"Recomputed numeric totals and recorded paired intervals for {checked} available arms.")
    review_path = data / "statistical-review/cluster-results.json"
    if review_path.exists():
        import numpy as np
        review = load(review_path)
        for comparison in review["contrasts"]:
            parts = comparison["context"].split("/")
            if parts[0] == "moe":
                records = load(data / "/".join(parts[:2]) / "per-document.json")
                if parts[1] == "isolation":
                    before, after, dataset = parts[2] + "_buggy", parts[2] + "_corrected", parts[3]
                else:
                    before, after, dataset = "buggy", "corrected", parts[2]
                a, b = np.asarray(records[before][dataset]), np.asarray(records[after][dataset])
            else:
                arm, names = parts
                before, after = names.split("_minus_")
                suffix = {"axis": "items", "gemma": "quality", "retain": "losses"}[arm]
                def rows(name):
                    record = load(data / arm / f"{name}-{suffix}.json")
                    if arm == "axis":
                        return [(r["count"], r["nll_sum"], -1) for r in record["wikitext2"]]
                    return [(r["target_count"], r["nll_sum"], r.get("correct_top1", -1)) for r in record["passages"]]
                a, b = np.asarray(rows(before)), np.asarray(rows(after))
            assert np.array_equal(a[:, 0], b[:, 0])
            groups = np.asarray(comparison["resampling_groups"])
            assert len(groups) == len(a)
            totals = np.column_stack([np.bincount(groups, weights=v)
                                      for v in (a[:, 0], a[:, 1] - b[:, 1], a[:, 2] - b[:, 2])])
            equal(totals.tolist(), comparison["group_totals"])
            equal(comparison["nll_A_minus_B"], totals[:, 1].sum() / totals[:, 0].sum())
            equal(comparison["nll_95_ci"], weighted_interval(totals[:, 1], totals[:, 0], comparison["seed"]))
            equal(comparison["groups_positive_nll"], sum(totals[:, 1] > 0))
            if comparison["accuracy_pp_A_minus_B"] is not None:
                equal(comparison["accuracy_pp_A_minus_B"], 100 * totals[:, 2].sum() / totals[:, 0].sum())
                equal(comparison["accuracy_pp_95_ci"], weighted_interval(100 * totals[:, 2], totals[:, 0], comparison["seed"]))
        print(f"Recomputed {len(review['contrasts'])} supplementary grouped contrasts from item totals.")


def main():
    parser = argparse.ArgumentParser(description="Recompute archived quality scores without model weights or raw datasets.")
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2]
                        / "reports/2026-11-28-obliteratus-weight-edit-quality/data")
    args = parser.parse_args()
    verify(args.data)


if __name__ == "__main__":
    main()
