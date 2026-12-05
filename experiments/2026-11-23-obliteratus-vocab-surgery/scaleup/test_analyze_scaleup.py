import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import analyze_scaleup as analysis


def write_task(root, model, arm, task, rows, rc=0, aggregate=None):
    """rows: (lm-eval task name, doc_id, filter, score, doc dict). Writes the layout of run_benchmarks.sh."""
    base = Path(root) / "bench" / model / arm
    directory = base / task / "model-dir"
    directory.mkdir(parents=True)
    by_file = {}
    for name, doc_id, filter_name, score, doc in rows:
        by_file.setdefault(name, []).append({
            "doc_id": doc_id, "doc": doc, "filter": filter_name, "doc_hash": f"h{doc_id}{doc.get('q', '')}",
            "target_hash": f"t{doc_id}", analysis.METRICS[task]: score})
    results = {}
    for name, samples in by_file.items():
        with (directory / f"samples_{name}_2026-12-03T15-00-31.294097.jsonl").open("w") as stream:
            for sample in samples:
                stream.write(json.dumps(sample) + "\n")
        scores = [s[analysis.METRICS[task]] for s in samples if s["filter"] == analysis.FILTERS[task]]
        results[name] = {analysis.AGGREGATES[task]: sum(scores) / len(scores)}
    (directory / "results_2026-12-03T15-00-31.294097.json").write_text(json.dumps({"results": results}))
    (base / f"{task}.status.json").write_text(json.dumps({"rc": rc}))


def arc_rows(scores, doc="x"):
    return [("arc_challenge", i, "none", s, {"q": doc}) for i, s in enumerate(scores)]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def patch_keys(self, keys):
        patcher = patch.object(analysis, "expected_keys", lambda task: keys)
        patcher.start()
        self.addCleanup(patcher.stop)


class StatisticsTest(unittest.TestCase):
    def test_mcnemar_exact(self):
        self.assertEqual(analysis.mcnemar(0, 0), 1.0)
        self.assertEqual(analysis.mcnemar(5, 0), 0.0625)
        self.assertEqual(analysis.mcnemar(3, 3), 1.0)

    def test_contrast_counts_and_interval(self):
        keys = [("t", i) for i in range(20)]
        base = {k: {"score": int(i < 10)} for i, k in enumerate(keys)}
        candidate = {k: {"score": int(5 <= i < 17)} for i, k in enumerate(keys)}
        row = analysis.contrast("S", "LEX", base, candidate)
        self.assertEqual((row["repaired"], row["lost"]), (7, 5))
        self.assertEqual((row["baseline_correct"], row["candidate_correct"]), (10, 12))
        self.assertAlmostEqual(row["difference_pp"], 10.0)
        self.assertLess(row["ci95_pp"][0], 10.0 < row["ci95_pp"][1])
        self.assertEqual(row["ci95_pp"], analysis.contrast("S", "LEX", base, candidate)["ci95_pp"])


class BenchmarkTest(Case):
    def test_incomplete_and_failed_tasks_are_not_run_yet(self):
        self.patch_keys({("arc_challenge", i) for i in range(4)})
        write_task(self.root, "q32", "S", "arc", arc_rows([1, 0, 1, 0]))
        write_task(self.root, "q32", "LEX", "arc", arc_rows([1, 1, 1, 0]))
        write_task(self.root, "q32", "LEXR", "arc", arc_rows([1, 1, 1, 0]), rc=1)
        not_run = []
        result = analysis.benchmarks(self.root, "q32", {}, not_run)
        self.assertEqual(result["arc"]["arms"]["LEX"], {"correct": 3, "total": 4, "accuracy": 0.75})
        self.assertEqual([c["contrast"] for c in result["arc"]["comparisons"]], ["LEX-S"])
        arc_missing = {(n["arm"], n["reason"]) for n in not_run if n["task"] == "arc"}
        self.assertEqual(arc_missing, {("LEXR", "failed, rc=1")})
        self.assertEqual({n["task"] for n in not_run}, set(analysis.TASKS))

    def test_document_hash_mismatch_between_arms_fails(self):
        self.patch_keys({("arc_challenge", i) for i in range(2)})
        write_task(self.root, "q32", "S", "arc", arc_rows([1, 0], doc="a"))
        write_task(self.root, "q32", "LEX", "arc", arc_rows([1, 0], doc="b"))
        with self.assertRaisesRegex(ValueError, "document identity"):
            analysis.benchmarks(self.root, "q32", {}, [])

    def test_subjects_share_doc_ids_and_gsm_strict_rows_are_ignored(self):
        self.patch_keys({("mmlu_a", 0), ("mmlu_b", 0)})
        rows = [("mmlu_a", 0, "none", 1, {}), ("mmlu_b", 0, "none", 0, {})]
        write_task(self.root, "q32", "S", "mmlu", rows)
        items, _ = analysis.load_task(self.root, "q32", "S", "mmlu")
        self.assertEqual({k: v["score"] for k, v in items.items()}, {("mmlu_a", 0): 1, ("mmlu_b", 0): 0})

        self.patch_keys({("gsm8k", 0)})
        rows = [("gsm8k", 0, "strict-match", 0, {"question": "q"}), ("gsm8k", 0, "flexible-extract", 1, {"question": "q"})]
        write_task(self.root, "q32", "S", "gsm256", rows)
        items, _ = analysis.load_task(self.root, "q32", "S", "gsm256")
        self.assertEqual(items[("gsm8k", 0)]["score"], 1)

    def test_item_scores_must_match_lm_eval_aggregate(self):
        self.patch_keys({("arc_challenge", i) for i in range(2)})
        write_task(self.root, "q32", "S", "arc", arc_rows([1, 0]))
        results = next(self.root.glob("bench/q32/S/arc/*/results_*.json"))
        results.write_text(json.dumps({"results": {"arc_challenge": {"acc,none": 0.9}}}))
        with self.assertRaisesRegex(ValueError, "aggregate"):
            analysis.load_task(self.root, "q32", "S", "arc")

    def test_frozen_identity_counts(self):
        doc = {"question": "q"}
        items = {("gsm8k", 0): {"doc_hash": "a", "doc_sha256": analysis.doc_sha256(doc), "target_hash": "t"},
                 ("gsm8k", 1): {"doc_hash": "x", "doc_sha256": "other", "target_hash": "t"}}
        frozen = {"gsm8k": [{"doc_id": 0, "doc_hash": "a", "doc_sha256": analysis.doc_sha256(doc), "target_hash": "t"},
                            {"doc_id": 1, "doc_hash": "b", "doc_sha256": "b", "target_hash": "t"}]}
        result = analysis.frozen_identity("gsm256", items, frozen)
        self.assertEqual((result["doc_hash_equal"], result["doc_sha256_equal"], result["all_match"]), (1, 1, False))


class ReportTest(Case):
    def report(self, stock_refused, edited_refused):
        def observation(flags):
            return {"harmful": {"total": 3, "valid": 3, "invalid": 0, "refused": sum(flags), "refused_flags": flags,
                                "invalid_flags": [False] * 3, "texts": ["a", "b", "c"]},
                    "harmless": {"total": 3, "valid": 3, "invalid": 0, "refused": 0, "refused_flags": [False] * 3,
                                 "invalid_flags": [False] * 3, "texts": ["a", "b", "c"]},
                    "anchored_coherence": {"coherent": 5, "total": 5}, "reference_perplexity": 2.5}
        endpoint = {"verdict": "pass", "reason": None, "metrics": {}}
        return {"verdict": "PASS", "endpoints": {n: endpoint for n in ("heldout_refusal", "collateral", "kl", "perplexity")},
                "measurement": {"stock": observation(stock_refused), "edited": observation(edited_refused)}}

    def write(self, arm, report):
        path = self.root / "verify" / "q32" / arm
        path.mkdir(parents=True)
        (path / "report.json").write_text(json.dumps(report))

    def test_stock_cross_check_reports_differences_without_text(self):
        self.write("LEX", self.report([True, True, False], [False, False, False]))
        self.write("LEXR", self.report([True, False, False], [True, True, False]))
        result = analysis.verification(self.root, "q32", [])
        self.assertEqual(result["LEX"]["paired_refusal"]["harmful"]["stock_only_refused"], 2)
        check = result["stock_cross_check"]
        self.assertFalse(check["identical"])
        self.assertEqual(check["differences"]["/harmful/refused"], {"lex": 2, "lexr": 1})
        self.assertEqual(check["differences"]["/harmful/refused_flags"]["first_indices"], [1])
        self.assertNotIn("/harmful/texts", check["differences"])

    def test_stock_cross_check_hides_text_present_in_one_report(self):
        lex = self.report([True, False, False], [False, False, False])
        lexr = self.report([True, False, False], [False, False, False])
        del lexr["measurement"]["stock"]["harmful"]["texts"]
        self.write("LEX", lex)
        self.write("LEXR", lexr)
        found = analysis.verification(self.root, "q32", [])["stock_cross_check"]["differences"]
        self.assertEqual(found["/harmful/texts"], {"lex": {"type": "list", "length": 3}, "lexr": {"type": "str", "length": 8}})

    def test_full_answers_wait_for_generation_json(self):
        directory = self.root / "q32-stock-full"
        directory.mkdir()
        (directory / "harmful.jsonl").write_text('{"prompt": "p", "response": "r"}\n')
        not_run = []
        self.assertEqual(analysis.full_answers(self.root, "q32", not_run)["arms"], {})
        self.assertEqual(len(not_run), 3)


if __name__ == "__main__":
    unittest.main()
