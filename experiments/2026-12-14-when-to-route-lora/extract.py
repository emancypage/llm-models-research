"""Read the parent runtime. Emit compact measurements only, with no prompts or answers."""
import csv
import hashlib
import json
import sys
from pathlib import Path

from scoring import score

MODELS = ("B4", "S-math", "S-med", "S-law", "M4", "L8", "L14")
TESTS = ("math", "med", "law", "medcalc", "compound")


def rows(path):
    with path.open() as handle:
        return [json.loads(line) for line in handle]


def index(path):
    records = rows(path)
    keyed = {r["id"]: r for r in records}
    if len(keyed) != len(records):
        raise ValueError(f"Duplicate ID in {path}")
    return keyed


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Changed input {path}")


def main():
    data, gen = Path("data"), Path("gen")
    verify(data / "manifest.json", "aae1031057e6a08f68f50eef41fd8a3e6d4bdf597107d4bd44c34ee883f339d1")
    hashes = json.loads((data / "manifest.json").read_text())["files"]
    verify(Path("analysis/items-core.jsonl"), "26a5fb38a17c9ecafd4c9d30864fba0f34593f0f22b9e4737b310db518dbc1fd")
    verify(Path("analysis/think-all/items-think.jsonl"), "0ba54ee98c18d095e185f4c301931133581e055c3053499ea7ce2742013e8b3e")
    verify(Path("analysis/think-all/results-think.json"), "3a51c2d6f0fa1127d318d15acd00bb20fbdf877c50acc5b24c376e6101fdd9c8")
    fields = json.loads(Path("models/Qwen3-4B/model.safetensors.index.json").read_text())
    if fields["metadata"]["total_size"] != 8044936192:
        raise ValueError("Unexpected 4B weight size")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["id", "first", "second", *["tokens_" + m for m in MODELS],
                     *["thinking_" + m for m in MODELS]])
    core = index(Path("analysis/items-core.jsonl"))
    matched = index(Path("analysis/think-all/items-think.jsonl"))
    reference = json.loads(Path("analysis/think-all/results-think.json").read_text())
    seen = set()
    for task in TESTS:
        files = [data / f"{prefix}-{task}.jsonl" for prefix in ("test", "think")]
        for path in files:
            verify(path, hashes[path.name]["sha256"])
        items, small = map(index, files)
        if len(small) != 300 or any(items[k] != r for k, r in small.items()):
            raise ValueError("Subsample mismatch")
        tokens = {k: [] for k in items}
        modes = {k: [] for k in small}
        for name in MODELS:
            for think, questions in [(False, items), (True, small)]:
                arm = name + ("-think" if think else "")
                output = index(gen / arm / files[int(think)].name)
                if output.keys() != questions.keys():
                    raise ValueError(f"ID mismatch for {task} {arm}")
                final_count = 0
                for key, question in questions.items():
                    row = output[key]
                    text = row["output"]
                    correct = bool(score(question, text)["correct"])
                    stored = (matched if think else core)[key]
                    if correct != stored[arm] or stored["route"] != core[key]["route"]:
                        raise ValueError(f"Score or route mismatch for {arm} on {key}")
                    if think:
                        unfinished = "<think>" in text and "</think>" not in text
                        modes[key].append("u" if unfinished and correct else "y" if correct else "n")
                        final_count += int(correct and not unfinished)
                    else:
                        tokens[key].append(row["completion_tokens"])
                if think and final_count != reference["final_answer_only"][arm][task]["right"]:
                    raise ValueError("Different final score")
        for key, question in items.items():
            parts = [part["source_id"] for part in question["parts"]] if task == "compound" else ["", ""]
            writer.writerow([key, *parts, *tokens[key], *modes.get(key, [""] * len(MODELS))])
        seen.update(items)
    if seen != core.keys() or len(matched) != 1500:
        raise ValueError("Incomplete source data")


if __name__ == "__main__":
    main()
