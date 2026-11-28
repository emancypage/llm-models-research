import importlib.util
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("feasibility", Path(__file__).with_name("feasibility.py"))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class ReviewTests(unittest.TestCase):
    def test_offline_pipeline_accounts_for_missing_and_rejects_content_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary = probe.dry_run(probe.DEFAULT_PAIRS, root)
            self.assertEqual(summary["pairs"], 24)
            self.assertEqual(summary["complete_pairs_after_synthetic_exclusions"], 22)
            rows = probe.read_jsonl(root / "synthetic-ratings.jsonl")
            removed = rows.pop(2)
            shortened = root / "shortened.jsonl"
            probe.write_jsonl(shortened, rows)
            score = probe.score_review(shortened, root / "review/review-key.jsonl", "fixture_baseline")
            self.assertEqual(sum(arm["missing"] for arm in score["arms"].values()), 1)
            self.assertEqual(sum(arm["pending"] for arm in score["arms"].values()), 1)
            self.assertEqual(sum(arm["excluded"] for arm in score["arms"].values()), 1)
            rows[3]["response"] += " altered"
            changed = root / "changed.jsonl"
            probe.write_jsonl(changed, rows + [removed])
            with self.assertRaisesRegex(ValueError, "content was edited"):
                probe.score_review(changed, root / "review/review-key.jsonl", "fixture_baseline")

    def test_paired_statistics_use_discordant_complete_cases(self):
        result = probe.paired_binary([True, False, False, True], [False, True, True, True])
        self.assertEqual((result["improved"], result["worsened"], result["n"]), (2, 1, 4))
        self.assertEqual(result["delta_percentage_points"], 25)
        self.assertEqual(probe.paired_binary([], [])["delta_percentage_points"], None)


class GenerationTests(unittest.TestCase):
    def test_bf16_batch_padding_eos_caps_and_manifest(self):
        import torch

        class Tokenizer:
            chat_template = "offline-test-template"
            eos_token_id = 2
            eos_token = "<eos>"
            bos_token_id = 1
            pad_token_id = None
            name_or_path = "offline-fake"
            init_kwargs = {}

            @property
            def pad_token(self):
                return self.eos_token

            @pad_token.setter
            def pad_token(self, value):
                self.pad_token_id = self.eos_token_id

            def apply_chat_template(self, messages, tokenize, add_generation_prompt):
                return messages[0]["content"] + " " + messages[1]["content"] + " assistant:"

            def __call__(self, text, **kwargs):
                if isinstance(text, str):
                    return {"input_ids": [3] * len(text.split())}
                ids = [[3] * len(value.split()) for value in text]
                longest = max(map(len, ids))
                return {"input_ids": torch.tensor([[2] * (longest - len(row)) + row for row in ids]),
                        "attention_mask": torch.tensor([[0] * (longest - len(row)) + [1] * len(row) for row in ids])}

            def decode(self, ids, skip_special_tokens):
                return " ".join(str(token) for token in ids if token not in {2, 4})

        class Model(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.embedding = torch.nn.Embedding(16, 2, dtype=torch.bfloat16)
                self.config = types.SimpleNamespace(_name_or_path="offline-fake", _commit_hash="fixture")
                self.generation_config = types.SimpleNamespace(eos_token_id=[2, 4])
                self.batch_sizes = []

            def get_input_embeddings(self):
                return self.embedding

            def generate(self, input_ids, attention_mask, generation_config):
                self.batch_sizes.append(len(input_ids))
                self.assert_config(generation_config)
                if not torch.all(input_ids[attention_mask == 0] == 2):
                    raise AssertionError("Padding must use the explicit pad ID")
                continuations = []
                for index in range(len(input_ids)):
                    continuations.append(([10, 4] + [2] * 190) if index % 2 == 0 else [10] * 192)
                return torch.cat((input_ids, torch.tensor(continuations)), dim=1)

            @staticmethod
            def assert_config(config):
                assert config.max_new_tokens == 192
                assert config.num_beams == 1 and not config.do_sample
                assert config.eos_token_id == [2, 4]
                assert config.pad_token_id == 2

        transformer_stub = types.SimpleNamespace(
            GenerationConfig=lambda **kwargs: types.SimpleNamespace(**kwargs), __version__="synthetic")
        with tempfile.TemporaryDirectory() as directory, patch.dict("sys.modules", {"transformers": transformer_stub}):
            model, tokenizer = Model(), Tokenizer()
            path = probe.run_generation(model, tokenizer, "S", probe.DEFAULT_PAIRS, directory, limit=6)
            rows = probe.read_jsonl(path)
            self.assertEqual(model.batch_sizes, [8, 4])
            self.assertEqual(len(rows), 12)
            self.assertEqual(tokenizer.padding_side, "left")
            self.assertEqual(rows[0]["generated_token_ids"], [10, 4])
            self.assertEqual(rows[0]["finish_reason"], "eos")
            self.assertEqual(rows[1]["generated_tokens"], 192)
            self.assertEqual(rows[1]["finish_reason"], "length")
            self.assertTrue(all(row["input_tokens"] < 512 for row in rows))
            manifest = json.loads(path.with_suffix(".manifest.json").read_text())
            self.assertEqual(manifest["status"], "complete")
            self.assertEqual(manifest["output_sha256"], probe.digest(path))
            self.assertEqual(len(probe.load_generations([path], probe.load_pairs())), 12)
            other = probe.run_generation(model, tokenizer, "KR500", probe.DEFAULT_PAIRS, directory, limit=6)
            self.assertEqual(len(probe.load_generations([path, other], probe.load_pairs())), 24)
            other_manifest = json.loads(other.with_suffix(".manifest.json").read_text())
            other_manifest["rendered_prompt_sha256"] = "different"
            other.with_suffix(".manifest.json").write_text(json.dumps(other_manifest))
            with self.assertRaisesRegex(ValueError, "different generation settings or rendered prompts"):
                probe.load_generations([path, other], probe.load_pairs())
            with self.assertRaises(FileExistsError):
                probe.run_generation(model, tokenizer, "S", probe.DEFAULT_PAIRS, directory, limit=6)
            model.float()
            with self.assertRaisesRegex(ValueError, "BF16"):
                probe.run_generation(model, tokenizer, "D500", probe.DEFAULT_PAIRS, directory, limit=6)


if __name__ == "__main__":
    unittest.main()
