import copy
import json
import hashlib
from pathlib import Path
import tempfile
import unittest

from number_restoration import classify, compare_current_runs, evaluation_kwargs, paired_summary, validate_pinned_inputs, validate_samples


class NumberRestorationTests(unittest.TestCase):
    def test_published_llama_paired_interval(self):
        stock = {i: int(i < 341) for i in range(400)}
        edited = {i: int(52 <= i < 344) for i in range(400)}
        result = paired_summary(stock, edited)
        self.assertEqual((result["baseline_correct"], result["candidate_correct"]), (341, 292))
        self.assertEqual((result["right_to_wrong"], result["wrong_to_right"]), (52, 3))
        self.assertEqual(result["difference_pp"], -12.25)
        self.assertEqual(result["ci95_pp"], [-15.75, -8.75])

    def test_native_filters_and_frozen_identity_are_required(self):
        identities = [{"doc_id": i, "doc_hash": f"doc{i}", "prompt_hash": f"prompt{i}",
                       "target_hash": f"target{i}"} for i in range(2)]
        samples = [{**item, "filter": "flexible-extract", "exact_match": i}
                   for i, item in enumerate(identities)]
        samples.append({**identities[0], "filter": "strict-match", "exact_match": 0})
        self.assertEqual(validate_samples(samples, 2, identities), {0: 0, 1: 1})
        bad = copy.deepcopy(samples)
        bad[0]["prompt_hash"] = "different"
        with self.assertRaisesRegex(ValueError, "prompt_hash mismatch"):
            validate_samples(bad, 2, identities)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            validate_samples(samples[1:], 2, identities)

    def test_rescue_and_new_loss_categories_cover_each_item_once(self):
        history = {0: {"S": 1, "D500": 0}, 1: {"S": 1, "D500": 1},
                   2: {"S": 0, "D500": 0}, 3: {"S": 0, "D500": 1}}
        groups = classify(history, {0: 1, 1: 0, 2: 1, 3: 0})
        self.assertEqual(groups["rescued_historical_loss"]["doc_ids"], [0])
        self.assertEqual(groups["lost_historical_retained"]["doc_ids"], [1])
        self.assertEqual(groups["gained_historical_wrong"]["doc_ids"], [2])
        self.assertEqual(groups["lost_historical_gain"]["doc_ids"], [3])
        self.assertEqual(sum(group["count"] for group in groups.values()), 4)

    def test_cross_platform_runs_cannot_enter_matched_comparison(self):
        identities = [{"doc_id": i, "doc_hash": f"d{i}", "prompt_hash": f"p{i}",
                       "target_hash": f"t{i}"} for i in range(400)]
        with tempfile.TemporaryDirectory() as temporary:
            paths = {}
            for arm in ("S", "D500", "D490"):
                folder = Path(temporary) / arm
                folder.mkdir()
                paths[arm] = folder
                provenance = {"condition": arm, "limit": 400, "model": "frozen",
                              "manifest_sha256": "manifest", "identities_sha256": "identities",
                              "task_yaml_sha256": "task", "versions": {}, "cuda": "cuda",
                              "torch": "torch", "gpu": "A100" if arm != "S" else "on-premise"}
                (folder / "provenance.json").write_text(json.dumps(provenance))
                (folder / "samples.jsonl").write_text("".join(
                    json.dumps({**item, "filter": "flexible-extract",
                                "exact_match": int(not (arm == "D490" and item["doc_id"] == 0)
                                                   and not (arm == "D500" and item["doc_id"] == 1))}) + "\n"
                    for item in identities))
            two_arm = compare_current_runs({arm: paths[arm] for arm in ("D500", "D490")}, identities)
            self.assertEqual(two_arm["changed_vs_D500"], {"gained_doc_ids": [1], "lost_doc_ids": [0]})
            self.assertEqual(set(two_arm["comparisons"]), {"D490-D500"})
            self.assertNotIn("same_platform_item_classes", two_arm)
            with self.assertRaisesRegex(ValueError, "platform"):
                compare_current_runs(paths, identities)
            stock_provenance = json.loads((paths["S"] / "provenance.json").read_text())
            stock_provenance["gpu"] = "A100"
            (paths["S"] / "provenance.json").write_text(json.dumps(stock_provenance))
            historical = {i: {"S": 1, "D500": int(i != 1)} for i in range(400)}
            three_arm = compare_current_runs(paths, identities, historical)
            self.assertIn("D490-S", three_arm["comparisons"])
            self.assertEqual(three_arm["same_platform_item_classes"]["rescued_same_platform_loss"]["doc_ids"], [1])
            self.assertIn("Descriptive only", three_arm["historical_comparisons"]["interpretation"])

    def test_frozen_input_corruption_is_rejected_before_model_load(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            files = {}
            for name in ("gsm8k-identities.json", "quality-items.csv"):
                content = b"fixture\n"
                (folder / name).write_bytes(content)
                files[name] = {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            manifest = folder / "manifest.json"
            manifest.write_text(json.dumps({"files": files,
                "datasets": {"gsm8k": {"revision": "740312add88f781978c0658806c59bc2815b9866"}},
                "models": {"l8": {"revision": "0e9e39f249a16976918f6564b8830bc894c89659"}}}))
            validate_pinned_inputs(manifest)
            (folder / "quality-items.csv").write_text("changed\n")
            with self.assertRaisesRegex(ValueError, "Frozen input mismatch"):
                validate_pinned_inputs(manifest)

    def test_generation_contract(self):
        args = evaluation_kwargs("/model", {"task": "gsm8k"}, 400)
        self.assertEqual((args["batch_size"], args["num_fewshot"], args["limit"]), (16, 5, 400))
        self.assertEqual(args["gen_kwargs"], {"max_gen_toks": 1024})
        self.assertTrue(args["apply_chat_template"] and args["fewshot_as_multiturn"])
        self.assertEqual(args["fewshot_random_seed"], 1234)


if __name__ == "__main__":
    unittest.main()
