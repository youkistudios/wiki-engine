from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errors: list[str] = []
version = (ROOT / "VERSION").read_text().strip()
pyproject = (ROOT / "pyproject.toml").read_text()
if version.replace("-alpha.", "a") not in pyproject:
    errors.append("VERSION and pyproject version disagree")
for path in sorted((ROOT / "clipper").glob("*.json")):
    try:
        value = json.loads(path.read_text())
        if value.get("path") != "Inbox/Web":
            errors.append(f"{path.name} does not target Inbox/Web")
    except json.JSONDecodeError as exc:
        errors.append(f"invalid JSON {path}: {exc}")
manifest = ROOT / "MANIFEST.sha256"
if not manifest.is_file():
    errors.append("MANIFEST.sha256 missing")
else:
    for line in manifest.read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            errors.append(f"malformed manifest line: {line}")
            continue
        path = ROOT / match.group(2)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != match.group(1):
            errors.append(f"manifest mismatch: {match.group(2)}")
if errors:
    print("\n".join(f"ERROR: {item}" for item in errors), file=sys.stderr)
    raise SystemExit(1)
print("repository validation passed")
