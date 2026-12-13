import argparse
import hashlib
import json
from pathlib import Path


def reject_constant(value):
    raise ValueError(f"Nonfinite JSON number: {value}")


def main():
    parser = argparse.ArgumentParser(description="Verify archived numeric records and replay-driver hashes.")
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2]
                        / "reports/2026-11-28-obliteratus-weight-edit-quality/data")
    args = parser.parse_args()
    data = args.data.resolve()
    manifest = json.loads((data / "archive-manifest.json").read_text(), parse_constant=reject_constant)
    entries = manifest["records"] + manifest["drivers"] + manifest.get("support_files", [])
    archived_paths = {(data / entry["path"]).resolve() for entry in entries}
    if len(archived_paths) != len(entries):
        raise ValueError("Duplicate manifest entry")
    required_paths = {path.resolve() for path in data.rglob("*") if path.is_file()
                      and path.name != "archive-manifest.json"}
    experiment = Path(__file__).resolve().parent
    required_paths.update(path.resolve() for path in experiment.rglob("*")
                          if path.is_file() and not (path.parent.name == "__pycache__" and path.suffix == ".pyc"))
    if archived_paths != required_paths:
        raise ValueError(f"Manifest coverage mismatch: {required_paths ^ archived_paths}")
    for record in entries:
        path = (data / record["path"]).resolve()
        payload = path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != record["archived_sha256"]:
            raise ValueError(f"Hash mismatch: {record['path']}")
        if path.suffix == ".json":
            json.loads(payload, parse_constant=reject_constant)
        elif path.suffix == ".jsonl":
            for line in payload.decode().splitlines():
                json.loads(line, parse_constant=reject_constant)
        if any(marker in payload for marker in (b"/" + b"home/", b"/" + b"tmp/pliny-")):
            raise ValueError(f"Private runtime path in archive: {record['path']}")
    inputs = json.loads((data / "inputs.json").read_text(), parse_constant=reject_constant)
    calibration = data / inputs["calibration"]["path"]
    if hashlib.sha256(calibration.read_bytes()).hexdigest() != inputs["calibration"]["sha256"]:
        raise ValueError("Calibration hash mismatch")
    print(f"Verified {len(manifest['records'])} records, {len(manifest['drivers'])} Python files, "
          f"{len(manifest.get('support_files', []))} support files, and calibration.")
    print(f"Archive status: {manifest['status']}")
    from verify_numeric import verify
    verify(data)


if __name__ == "__main__":
    main()
