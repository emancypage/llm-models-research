import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import analyze_rerun as analysis
import rerun_modal


class AnalysisTests(unittest.TestCase):
    def test_mixed_runs_and_reused_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tasks = {"gsm256": 2, "gsm1024": 2, "ifeval": 2}
            for model in analysis.MODELS:
                for arm in analysis.ARMS:
                    run = root / "lexical" / model / arm / "attempt-1"
                    run.mkdir(parents=True)
                    measured = list(tasks)
                    if (model, arm) == ("l8", "D500"):
                        measured.remove("gsm1024")
                    state = {"status": "complete", "limit": None, "run_id": "lexical", "attempt": "attempt-1",
                             "model_key": model, "arm": arm, "tasks": measured}
                    (run / "status.json").write_text(json.dumps(state))
                    for task in measured:
                        (run / task).mkdir()
                        self.write_samples(run / task / "samples.jsonl")
            restored = root / "restoration" / "llama" / "D500" / "attempt-2"
            restored.mkdir(parents=True)
            (restored / "status.json").write_text(json.dumps({
                "status": "complete", "study": "llama", "condition": "D500", "run_id": "restoration",
                "attempt": "attempt-2"}))
            self.write_samples(restored / "samples.jsonl")
            with patch.object(analysis, "TASK_ITEMS", tasks):
                scores, runs = analysis.a100_scores(root, restored)
                self.assertEqual(len(scores), 24)
                self.assertEqual(runs["l8/D500/gsm1024"], {
                    "run_id": "restoration", "attempt": "attempt-2",
                    "samples_sha256": analysis.file_hash(restored / "samples.jsonl"), "correct_doc_ids": [1]})
                with self.assertRaisesRegex(ValueError, "missing=.*l8/D500/gsm1024"):
                    analysis.a100_scores(root, None)

    @staticmethod
    def write_samples(path):
        with path.open("w") as stream:
            for i in range(2):
                sample = {"doc_id": i, "filter": "flexible-extract", "exact_match": i, "prompt_level_strict_acc": bool(i)}
                stream.write(json.dumps(sample) + "\n")

    def test_absent_a100_data_cannot_write_a_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            onprem = root / "onprem.json"
            onprem.write_text("{}")
            out = root / "summary.json"
            for source, reason in ((root, "missing="), (root / "absent", "does not exist")):
                with self.subTest(source=source), patch.object(sys, "argv", ["analyze", str(source), str(onprem), str(out)]):
                    with self.assertRaisesRegex(ValueError, reason):
                        analysis.main()
                    self.assertFalse(out.exists())

    def test_published_lex_and_d490_match_on_every_item(self):
        followup = Path(__file__).resolve().parent
        data = followup.parents[2] / "reports" / followup.parent.name / "data"
        rerun = data / "analysis" / "lexical-rerun"
        measured = json.loads((rerun / "rerun-comparisons-20261128.json").read_text())
        lex = set(measured["a100_runs"]["l8/LEX/gsm1024"]["correct_doc_ids"])
        with (data / "llama-a100-number-restoration" / "item-scores.csv").open() as stream:
            historical = {int(row["gsm8k_doc_id"]): row for row in csv.DictReader(stream)}
        with (rerun / "llama-gsm1024-paired.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([int(row["gsm8k_doc_id"]) for row in rows], list(range(400)))
        for i, row in enumerate(rows):
            self.assertEqual(int(row["LEX_correct"]), int(i in lex))
            self.assertEqual(row["D490_correct"], row["LEX_correct"], f"GSM8K item {i}")
            for arm in ("D500_correct", "D490_correct"):
                self.assertEqual(row[arm], historical[i][arm])

    def test_output_root_must_be_outside_checkout(self):
        repo = rerun_modal.HERE.parents[2]
        for path in (repo, repo / "runs"):
            argv = ["rerun_modal.py", "--arm", "l8:S", "--execute", "--output-root", str(path)]
            with (
                self.subTest(path=path),
                patch.object(sys, "argv", argv),
                patch.object(rerun_modal, "source_files"),
                patch.object(rerun_modal, "build_app") as build,
                redirect_stderr(io.StringIO()) as err,
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as exit_status:
                    rerun_modal.main()
                self.assertEqual(exit_status.exception.code, 2)
                self.assertIn("outside the repository", err.getvalue())
                build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
