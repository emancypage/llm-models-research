import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import torch
from safetensors.torch import load_file, save_file

import model_inputs as inputs


class CheckpointTests(unittest.TestCase):
    def test_restored_digits_and_other_tensors_match_stock(self):
        manifest = copy.deepcopy(inputs.validate_inputs())
        spec = manifest["models"]["l8"]
        template = "{{ messages }}"
        spec["chat_template_sha256"] = hashlib.sha256(template.encode()).hexdigest()
        head = torch.arange(1, 128257 * 2 + 1, dtype=torch.float32).reshape(-1, 2).bfloat16()
        original = {inputs.HEAD: head, "other.weight": torch.arange(16)}
        for arm in ("D500", "D490"):
            ids = inputs.selected_ids("l8", arm, manifest)
            spec["stock_output_rows_sha256"][arm] = hashlib.sha256(head[ids].view(torch.uint8).numpy().tobytes()).hexdigest()
        with tempfile.TemporaryDirectory() as directory, patch.object(inputs, "validate_inputs", return_value=manifest):
            base = Path(directory) / "stock"
            base.mkdir()
            shard = "weights.safetensors"
            save_file(original, str(base / shard), metadata={"format": "pt"})
            (base / "config.json").write_text('{"tie_word_embeddings":false}')
            (base / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {inputs.HEAD: shard}}))
            (base / "tokenizer_config.json").write_text(json.dumps({
                "chat_template": template, "added_tokens_decoder": {"128004": {"content": spec["pad_token"]}}
            }))
            results = {}
            for arm in ("S", "D500", "D490"):
                root = inputs.prepare_checkpoint("l8", arm, base, Path(directory) / arm)
                results[arm] = load_file(root / shard)
                self.assertEqual(inputs.read_json(root / "tokenizer_config.json")["pad_token"], spec["pad_token"])
                self.assertTrue(torch.equal(results[arm]["other.weight"], original["other.weight"]))
            self.assertTrue(torch.equal(load_file(base / shard)[inputs.HEAD], head))
            self.assertTrue(torch.equal(results["S"][inputs.HEAD], head))
            for arm, expected_count in (("D500", 500), ("D490", 490)):
                observed = (results[arm][inputs.HEAD] != head).any(dim=1).nonzero().flatten().tolist()
                self.assertEqual(len(observed), expected_count)
                self.assertEqual(observed, inputs.selected_ids("l8", arm, manifest))
                self.assertTrue(torch.equal(results[arm][inputs.HEAD][observed], (head[observed].float() * 0.1).bfloat16()))
            changed = (results["D500"][inputs.HEAD] != results["D490"][inputs.HEAD]).any(dim=1).nonzero().flatten().tolist()
            self.assertEqual(changed, manifest["restored_l8_token_ids"])
            with self.assertRaises(FileExistsError):
                inputs.prepare_checkpoint("l8", "S", base, Path(directory) / "S")

    def test_fingerprint_failure_leaves_row_untouched(self):
        head = torch.ones((4, 2), dtype=torch.bfloat16)
        original = head.clone()
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            inputs.apply_output_rows(head, [1, 3], "incorrect", 0.1)
        self.assertTrue(torch.equal(head, original))


if __name__ == "__main__":
    unittest.main()
