import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from checkpoints import fitted_checkpoint
from rotation_summary import score_orders


class RotationTests(unittest.TestCase):
    def test_persistent_first_letter_preference_and_one_consistent_option(self):
        question = {"id": "test", "gold": 1, "scores": [10, 4, 0], "pred": 0}
        orders = [question, {"scores": [14, 0, 0], "pred": 1},
                  {"scores": [10, 0, 4], "pred": 2}]
        positions, credit, tie = score_orders(question, orders)
        self.assertEqual(positions, {0: (1, 1), 1: (0, 0), 2: (0, 0)})
        self.assertEqual((credit, tie), (1, 0))

    def test_first_letter_ties_and_fractional_credit(self):
        question = {"id": "test", "gold": 1, "scores": [3, 3], "pred": 0}
        orders = [question, {"scores": [5, 5], "pred": 1}]
        positions, credit, tie = score_orders(question, orders)
        self.assertEqual(positions, {1: (0, 0.5), 0: (1, 0.5)})
        self.assertEqual((credit, tie), (0.5, 1))

    def test_reject_incomplete_or_incorrectly_mapped_rotations(self):
        question = {"id": "test", "gold": 1, "scores": [3, 2], "pred": 0}
        with self.assertRaises(ValueError):
            score_orders(question, [question])
        with self.assertRaises(ValueError):
            score_orders(question, [question, {"scores": [4, 1], "pred": 0}])


class CheckpointTests(unittest.TestCase):
    def test_failed_fit_cannot_reuse_an_old_export(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            arm = work / "current"
            for name in ("export", "post-excise"):
                (arm / name).mkdir(parents=True)
                (arm / name / "config.json").write_text("{}")
            receipt = {"arm": "current", "status": "failed", "post_excise": True}
            (arm / "fit.json").write_text(json.dumps(receipt))
            with self.assertRaises(ValueError):
                fitted_checkpoint(work, "current")
            path, _ = fitted_checkpoint(work, "current", diagnostic=True)
            self.assertEqual(path, arm / "post-excise")
            receipt["status"] = "exported"
            (arm / "fit.json").write_text(json.dumps(receipt))
            self.assertEqual(fitted_checkpoint(work, "current")[0], arm / "export")
            with self.assertRaises(ValueError):
                fitted_checkpoint(work, "current", diagnostic=True)


if __name__ == "__main__":
    unittest.main()
