import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


SOURCE_REVISION = "9f45f7f6aa58777beb224deb49e01a1cea067e49"
STUDY = "2026-11-28-obliteratus-weight-edit-quality"
DATA = Path(__file__).resolve().parents[2] / "reports" / STUDY / "data"


def configure(arm, protocol=None, allow_existing=False, extra_datasets=()):
    parser = argparse.ArgumentParser(
        description=f"Replay the {arm} weight-quality experiment on local pinned inputs."
    )
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calibration", type=Path,
                        default=Path(__file__).with_name("calibration.json"))
    parser.add_argument("--protocol", type=Path,
                        default=DATA / (protocol or f"{arm}/PROTOCOL.md"))
    args = parser.parse_args()
    for name in ("upstream", "model", "inputs", "calibration", "protocol"):
        value = getattr(args, name).resolve()
        if not value.exists():
            parser.error(f"--{name} does not exist: {value}")
        setattr(args, name, value)
    revision = subprocess.check_output(
        ["git", "-C", str(args.upstream), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != SOURCE_REVISION:
        parser.error(f"upstream revision must be {SOURCE_REVISION}; got {revision}")
    if subprocess.run(["git", "-C", str(args.upstream), "diff", "--quiet", "HEAD"]).returncode:
        parser.error("upstream tracked files differ from the pinned revision")
    manifest = json.loads((DATA / "inputs.json").read_text())
    model_name = {"retain": "smollm2-135m-instruct", "axis": "smollm2-135m-instruct",
                  "gemma": "gemma-3-270m", "moe": "tinymoe2m"}[arm]
    args.model_record = next(row for row in manifest["models"] if row["name"] == model_name)
    checks = [(args.model / row["name"], row["sha256"]) for row in args.model_record["files"]]
    selected = {"Salesforce/wikitext"}
    selected.update(extra_datasets)
    if arm in ("retain", "axis"):
        selected.add("allenai/ai2_arc")
    if arm == "moe":
        selected.add("roneneldan/TinyStories")
    checks += [(args.inputs / row["filename"], row["sha256"])
               for row in manifest["datasets"] if row["dataset"] in selected]
    if arm != "moe":
        checks.append((args.calibration, manifest["calibration"]["sha256"]))
    for path, expected in checks:
        if not path.is_file():
            parser.error(f"missing input: {path}")
        with path.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != expected:
            parser.error(f"input hash differs from the recorded experiment: {path.name}")
    args.output = args.output.resolve()
    if not allow_existing and args.output.exists() and any(args.output.iterdir()):
        parser.error("--output must be a new or empty directory")
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["OBLITERATUS_TELEMETRY"] = "0"
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    sys.path.insert(0, str(args.upstream))
    return args
