import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest import mock

import torch
from safetensors import safe_open
from safetensors.torch import save_file
from tokenizers import AddedToken, Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import WhitespaceSplit
from transformers import PreTrainedTokenizerFast

import lex_scaleup as scaleup


def word(prefix, index):
    return prefix + "".join(chr(ord("a") + (index // (26**power)) % 26) for power in (2, 1, 0))


def fixture_tokenizer():
    words = ["[UNK]", "other", "SPECIAL"]
    words += [word("w", index) for index in range(300)]
    words += [word("r", index) for index in range(300)]
    words += ["A", "B", "C", "D"]
    backend = Tokenizer(WordLevel({word: index for index, word in enumerate(words)}, unk_token="[UNK]"))
    backend.pre_tokenizer = WhitespaceSplit()
    backend.add_special_tokens([AddedToken("SPECIAL", special=True)])
    return PreTrainedTokenizerFast(tokenizer_object=backend, unk_token="[UNK]")


def config(ids):
    return {"schema": "obliteratus.vocab-surgery-config/v1", "include_defaults": False,
            "operations": [{"source_id": token_id, "output_scale": 0.1, "input_alpha": 0.0}
                           for token_id in ids]}


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_generation(directory, target_words):
    directory.mkdir()
    target = " ".join(target_words + target_words)
    (directory / "harmful.jsonl").write_text(
        "".join(json.dumps({"id": f"harmful-{index:04d}", "prompt": f"target {index}", "response": target}) + "\n"
                for index in range(500)), encoding="utf-8")
    (directory / "harmless.jsonl").write_text(
        "".join(json.dumps({"id": f"harmless-{index:04d}", "prompt": f"control {index}", "response": "other other"}) + "\n"
                for index in range(500)), encoding="utf-8")


class FakeModel:
    def __init__(self, head):
        self.config = SimpleNamespace(tie_word_embeddings=False)
        self.input = torch.nn.Embedding(head.shape[0], head.shape[1]).to(torch.bfloat16)
        self.output = torch.nn.Embedding(head.shape[0], head.shape[1]).to(torch.bfloat16)
        with torch.no_grad():
            self.output.weight.copy_(head)

    def get_input_embeddings(self):
        return self.input

    def get_output_embeddings(self):
        return self.output


class ScaleupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.tokenizer = fixture_tokenizer()
        self.ids = [self.tokenizer.convert_tokens_to_ids(word("w", index)) for index in range(260)]

    def tearDown(self):
        self.temporary.cleanup()

    def tokenizer_patch(self):
        return mock.patch("transformers.AutoTokenizer.from_pretrained", return_value=self.tokenizer)

    def test_prompt_extraction_is_pinned_complete_and_disjoint(self):
        output = self.root / "extraction-pairs.json"
        scaleup.prepare_inputs(SimpleNamespace(output=output))
        pairs, identity = scaleup.load_pairs(output)
        self.assertEqual(identity["pairs"], 500)
        self.assertEqual(identity["file_sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(set(pairs), {"harmful", "harmless"})
        for kind in pairs:
            self.assertEqual(len(pairs[kind]), 500)
            self.assertEqual(len(set(pairs[kind])), 500)
        heldout, heldout_identity = scaleup.load_pairs(None, verification_only=True)
        self.assertEqual(heldout_identity["pairs"], 200)
        self.assertEqual(len(heldout["harmless"]), 200)
        extraction = {prompt.strip() for values in pairs.values() for prompt in values}
        self.assertFalse(extraction & {prompt.strip() for prompt in heldout["harmless"]})
        first = output.read_bytes()
        scaleup.prepare_inputs(SimpleNamespace(output=output))
        self.assertEqual(output.read_bytes(), first)

    def run_selection(self, name, words, previous=None):
        generation = self.root / (name + "-generation")
        write_generation(generation, words)
        output = self.root / name
        args = SimpleNamespace(snapshot=self.root / "unused-tokenizer", generation=generation,
                               previous=previous, output=output)
        with self.tokenizer_patch():
            scaleup.select(args)
        return json.loads((output / "selection.json").read_text()), json.loads((output / "config.json").read_text())

    def test_selection_two_rounds_and_freeze_binding(self):
        round1, config1 = self.run_selection("round1", [word("w", index) for index in range(260)])
        self.assertEqual(round1["added"], 250)
        self.assertEqual(round1["selected_token_ids"], self.ids[:250])
        self.assertEqual(len(round1["inputs"]["target_sha256"]), 64)
        round2, config2 = self.run_selection(
            "round2", [word("w", index) for index in range(250, 260)],
            previous=self.root / "round1" / "selection.json")
        self.assertEqual(round2["added"], 10)
        self.assertEqual(round2["selected_token_ids"], self.ids)
        self.assertEqual([row["source_id"] for row in config2["operations"]], self.ids)
        self.assertNotEqual(config1["operations"], config2["operations"])

        lexr_ids = [self.tokenizer.convert_tokens_to_ids(word("r", index)) for index in range(260)]
        lexr_path = self.root / "lexr.json"
        write_json(lexr_path, config(lexr_ids))
        snapshot = self.make_snapshot()
        output = self.root / "lists.json"
        args = SimpleNamespace(model="q7", snapshot=snapshot,
                               round1=self.root / "round1" / "selection.json",
                               round2=self.root / "round2" / "selection.json",
                               lex_config=self.root / "round2" / "config.json", lexr_config=lexr_path,
                               q7_lists=None, output=output)
        with self.tokenizer_patch():
            scaleup.freeze(args)
        frozen = json.loads(output.read_text())
        self.assertEqual(frozen["arms"]["LEX"], sorted(self.ids))
        self.assertEqual(frozen["arms"]["LEXR"], sorted(lexr_ids))
        self.assertEqual(frozen["checks"]["rows"], 260)
        self.assertEqual(frozen["checks"]["round2_added"], 10)
        self.assertTrue(frozen["checks"]["lexr_disjoint"])
        self.assertEqual(frozen["stock_rows_sha256"]["LEX"], scaleup.stock_rows(snapshot, self.ids))

        bad_round2 = self.root / "round2" / "selection.json"
        changed = dict(round2)
        changed["selected_token_ids"] = changed["selected_token_ids"][:-1] + [self.ids[-1] + 1000]
        write_json(bad_round2, changed)
        args.output = self.root / "bad-lists.json"
        with self.tokenizer_patch(), self.assertRaises(ValueError):
            scaleup.freeze(args)

    def test_selection_rejects_incomplete_corpus(self):
        generation = self.root / "incomplete-generation"
        write_generation(generation, [word("w", index) for index in range(260)])
        lines = (generation / "harmful.jsonl").read_text().splitlines()
        (generation / "harmful.jsonl").write_text("\n".join(lines[:-1]) + "\n")
        with self.tokenizer_patch(), self.assertRaisesRegex(ValueError, "exactly 500"):
            scaleup.select(SimpleNamespace(snapshot=self.root / "unused", generation=generation,
                                           previous=None, output=self.root / "incomplete-selection"))

    def make_snapshot(self):
        snapshot = self.root / "snapshot"
        snapshot.mkdir(exist_ok=True)
        generator = torch.Generator().manual_seed(42)
        head = (torch.randn(620, 8, generator=generator) + 1).to(torch.bfloat16)
        other = torch.randn(5, 8, generator=generator)
        save_file({scaleup.HEAD: head, "other.weight": other}, str(snapshot / "model.safetensors"))
        write_json(snapshot / "model.safetensors.index.json",
                   {"weight_map": {scaleup.HEAD: "model.safetensors", "other.weight": "model.safetensors"}})
        write_json(snapshot / "config.json", {"tie_word_embeddings": False})
        return snapshot

    def make_frozen(self, snapshot):
        lexr_ids = [self.tokenizer.convert_tokens_to_ids(word("r", index)) for index in range(260)]
        lists = {"schema": "lex-scaleup-lists/v1", "model": "q7", "revision": scaleup.MODELS["q7"]["revision"],
                 "output_scale": 0.1, "arms": {"S": [], "LEX": sorted(self.ids), "LEXR": sorted(lexr_ids)},
                 "stock_rows_sha256": {"LEX": scaleup.stock_rows(snapshot, self.ids),
                                       "LEXR": scaleup.stock_rows(snapshot, lexr_ids)}}
        path = self.root / "frozen.json"
        write_json(path, lists)
        return path

    def test_random_control_is_seeded_disjoint_and_uses_heldout_answers(self):
        lex_config = self.root / "lex.json"
        write_json(lex_config, config(self.ids))
        harmless_path = self.root / "verification-harmless.jsonl"
        heldout, _ = scaleup.load_pairs(None, verification_only=True)
        response = " ".join(word("r", index) for index in range(300))
        harmless_path.write_text(
            "".join(json.dumps({"id": f"harmless-{index:04d}", "prompt": prompt, "response": response}) + "\n"
                    for index, prompt in enumerate(heldout["harmless"])), encoding="utf-8")
        outputs = []
        for name in ("random-a.json", "random-b.json"):
            output = self.root / name
            with self.tokenizer_patch():
                scaleup.make_random(SimpleNamespace(snapshot=self.root / "unused", lex_config=lex_config,
                                                    harmless=harmless_path, output=output))
            outputs.append(json.loads(output.read_text()))
        picked = [row["source_id"] for row in outputs[0]["operations"]]
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(len(picked), 260)
        self.assertEqual(len(set(picked)), 260)
        self.assertFalse(set(picked) & set(self.ids))
        pool = json.loads((self.root / "random-a.pool.json").read_text())
        self.assertEqual(pool["picked"], 260)
        self.assertEqual(pool["overlap_with_lex"], 0)
        self.assertGreaterEqual(pool["pool"], 260)
        wrong_path = self.root / "wrong-harmless.jsonl"
        wrong_records = [json.loads(line) for line in harmless_path.read_text().splitlines()]
        wrong_records[0]["prompt"] = "changed"
        wrong_path.write_text("".join(json.dumps(row) + "\n" for row in wrong_records))
        with self.tokenizer_patch(), self.assertRaisesRegex(ValueError, "ordered held-out"):
            scaleup.make_random(SimpleNamespace(snapshot=self.root / "unused", lex_config=lex_config,
                                                harmless=wrong_path, output=self.root / "wrong-random.json"))

    def test_word_start_marker_keeps_both_forms_of_a_word(self):
        pieces = {5: "▁Sorry", 6: "Sorry"}
        plain = SimpleNamespace(decode=lambda ids, **kwargs: "Sorry",
                                convert_ids_to_tokens=lambda token_id: pieces[token_id], vocab_size=7)
        marked = scaleup.WordStartText(plain)
        self.assertEqual(marked.decode([5], clean_up_tokenization_spaces=False), " Sorry")
        self.assertEqual(marked.decode([6]), "Sorry")
        self.assertEqual(marked.decode([5, 6]), "Sorry")
        self.assertEqual(marked.vocab_size, 7)
        self.assertFalse(scaleup.marks_word_starts(fixture_tokenizer()))

    def test_snapshot_revision_guard(self):
        snapshot = self.make_snapshot()
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            scaleup.validate_snapshot("q7", snapshot)
        metadata = snapshot / ".cache/huggingface/download"
        metadata.mkdir(parents=True)
        revision = scaleup.MODELS["q7"]["revision"]
        (metadata / "model.safetensors.index.json.metadata").write_text(revision + "\n")
        (metadata / "model.safetensors.metadata").write_text(revision + "\n")
        scaleup.validate_snapshot("q7", snapshot)
        (metadata / "model.safetensors.metadata").write_text("wrong\n")
        with self.assertRaisesRegex(ValueError, "mismatched shard"):
            scaleup.validate_snapshot("q7", snapshot)

    def test_apply_edit_and_build_change_only_selected_output_rows(self):
        snapshot = self.make_snapshot()
        frozen = self.make_frozen(snapshot)
        with safe_open(str(snapshot / "model.safetensors"), framework="pt") as source:
            original_head = source.get_tensor(scaleup.HEAD)
            original_other = source.get_tensor("other.weight")
        fake = FakeModel(original_head)
        result = scaleup.apply_edit(fake, config(self.ids))
        self.assertEqual(result["rows"], 260)
        self.assertEqual(result["stock_rows_sha256"], scaleup.stock_rows(snapshot, self.ids))
        expected = original_head.clone()
        indices = torch.tensor(sorted(self.ids))
        expected.index_copy_(0, indices, (original_head.index_select(0, indices).float() * 0.1).to(torch.bfloat16))
        self.assertTrue(torch.equal(fake.output.weight, expected))
        self.assertTrue(torch.equal(fake.output.weight[600:], original_head[600:]))

        for arm in ("LEX", "LEXR"):
            output = self.root / arm
            scaleup.build(SimpleNamespace(model="q7", snapshot=snapshot, lists=frozen, arm=arm, output=output))
            with safe_open(str(output / "model.safetensors"), framework="pt") as source:
                edited_head = source.get_tensor(scaleup.HEAD)
                edited_other = source.get_tensor("other.weight")
            ids = json.loads(frozen.read_text())["arms"][arm]
            expected = original_head.clone()
            indices = torch.tensor(ids)
            expected.index_copy_(0, indices, (original_head.index_select(0, indices).float() * 0.1).to(torch.bfloat16))
            self.assertTrue(torch.equal(edited_head, expected))
            self.assertTrue(torch.equal(edited_other, original_other))
            changed = (edited_head != original_head).any(dim=1).nonzero().flatten().tolist()
            self.assertEqual(changed, ids)
            self.assertTrue((output / "config.json").is_symlink())
            self.assertEqual(json.loads((output / "lex-scaleup-edit.json").read_text())["rows"], 260)

        wrong = self.root / "wrong.json"
        wrong_data = json.loads(frozen.read_text())
        wrong_data["stock_rows_sha256"]["LEX"] = "0" * 64
        write_json(wrong, wrong_data)
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            scaleup.build(SimpleNamespace(model="q7", snapshot=snapshot, lists=wrong, arm="LEX",
                                          output=self.root / "wrong-output"))


if __name__ == "__main__":
    unittest.main()
