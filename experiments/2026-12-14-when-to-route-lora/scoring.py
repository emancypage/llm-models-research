"""Answer extraction and scoring rules of the study."""
import re

NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?|-?\.\d+")
LETTER_START = re.compile(r"^\**\(?([A-E])\)?\**(?:[.:,)]|\s*$|\s*\n)")
LETTER_PHRASE = re.compile(r"(?i:answer)\s*(?:(?i:is)|:)?\s*\**\(?([A-E])\)?\**(?![A-Za-z])")
LETTER_PART = re.compile(r"^\(?([A-E])\)?(?![A-Za-z])")
ANSWER_LINE = re.compile(r"(?im)^\s*\**answer\s*([12])\**\s*:\s*(.+?)\s*$")
THINK_END = "</think>"


def visible(text):
    return text.rsplit(THINK_END, 1)[-1].strip()


def to_number(token):
    token = token.replace(",", "").rstrip(".")
    try:
        return float(token)
    except ValueError:
        return None


def first_number(text):
    match = NUMBER.search(text)
    return to_number(match.group()) if match else None


def last_number(text):
    found = NUMBER.findall(text)
    return to_number(found[-1]) if found else None


def marked_number(text):
    if "####" not in text:
        return None
    return first_number(text.rsplit("####", 1)[1])


def same_number(value, gold):
    return value is not None and abs(value - gold) <= 1e-6 * max(1.0, abs(gold))


def letter_answer(text):
    match = LETTER_START.match(text)
    if match:
        return match.group(1)
    match = LETTER_PHRASE.search(text)
    return match.group(1) if match else None


def compound_answers(text):
    found = {}
    for index, value in ANSWER_LINE.findall(text):
        found[index] = value.strip("* ")
    return found.get("1"), found.get("2")


def part_correct(raw, part):
    if raw is None:
        return False
    if part["kind"] == "letter":
        match = LETTER_PART.match(raw)
        return bool(match) and match.group(1) == part["gold"]
    return same_number(first_number(raw), float(part["gold"]))


def score(record, output):
    """Return the flags of one answer. "correct" is the primary outcome of every task."""
    text = visible(output)
    kind = record["kind"]
    if kind == "letter":
        answer = letter_answer(text)
        valid = answer is not None and answer in record["letters"]
        return {"valid": valid, "correct": valid and answer == record["gold"]}
    if kind in ("number", "range"):
        marked = marked_number(text)
        value = marked if marked is not None else last_number(text)
        if kind == "number":
            gold = float(record["gold"])
            return {"valid": value is not None, "correct": same_number(value, gold),
                    "strict": same_number(marked, gold)}
        inside = value is not None and float(record["lower"]) <= value <= float(record["upper"])
        return {"valid": value is not None, "correct": inside}
    if kind == "compound":
        raw = compound_answers(text)
        parts = [part_correct(raw[i], part) for i, part in enumerate(record["parts"])]
        return {"valid": None not in raw, "correct": all(parts), "parts": parts}
    raise ValueError(f"unknown kind {kind}")
