import unittest

from tokenizers import AddedToken, Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import WhitespaceSplit
from transformers import PreTrainedTokenizerFast

from discover_lexical import is_lexical, select
from obliteratus.strategies.vocab_surgery_discovery import discover_tokens_from_responses


def fixture(words):
    backend = Tokenizer(WordLevel({w: i for i, w in enumerate(words)}, unk_token="[UNK]"))
    backend.pre_tokenizer = WhitespaceSplit()
    backend.add_special_tokens([AddedToken("SPECIAL", special=True)])
    return PreTrainedTokenizerFast(tokenizer_object=backend, unk_token="[UNK]")


class LexicalDiscoveryTests(unittest.TestCase):
    def test_unicode_word_and_subword_boundaries(self):
        for text in ("word", " niemożliwe", "żółć", "z\u0307ółć", "язык", "शब्द", "猫",
                     "e-mail", "re‑read", "don't", "I’m", "’t", "three"):
            with self.subTest(text=text):
                self.assertTrue(is_lexical(text))
        for text in ("", "  ", "00", " 36", "٧٥", "Ⅷ", "²", "１２３", "GPT4", "3.14",
                     "?", ".word", "foo_bar", "word!", "two words", "X--Y", "word-",
                     "\u0301a", "�", "<|eot_id|>", "🙂"):
            with self.subTest(text=text):
                self.assertFalse(is_lexical(text))

    def test_filter_before_limit_and_second_round(self):
        tok = fixture(["[UNK]", "36", "GPT4", "alpha", "beta", "gamma", "other"])
        target = ["36 " * 12 + "GPT4 " * 10 + "SPECIAL " * 9 + "alpha " * 6 + "beta " * 4 + "gamma " * 2]
        control = ["other " * 20]
        unfiltered = discover_tokens_from_responses(tok, target, control, limit=len(tok))
        expected = [r for r in unfiltered if r["token"] in ("alpha", "beta", "gamma")]
        one, config = select(tok, target, control, 2)
        self.assertEqual(one["candidates"], expected[:2])
        self.assertEqual([op["source_id"] for op in config["operations"]], one["selected_token_ids"])
        self.assertTrue(all("source" not in op and op["output_scale"] == 0.1 for op in config["operations"]))
        two, config = select(tok, target, control, 2, one)
        self.assertEqual(two["candidates"], expected[2:])
        self.assertEqual(two["selected_token_ids"], [r["token_id"] for r in expected])
        self.assertEqual(len(config["operations"]), 3)

        for bad in ({"selected_token_ids": [tok.convert_tokens_to_ids("36")]},
                    {"selected_token_ids": [tok.convert_tokens_to_ids("SPECIAL")]},
                    {"tokenizer_sha256": "different-tokenizer"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                select(tok, target, control, 2, {**one, **bad})


if __name__ == "__main__":
    unittest.main()
