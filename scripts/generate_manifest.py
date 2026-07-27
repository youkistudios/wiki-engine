from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"MANIFEST.sha256"}


def included(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    generated = {".git", "__pycache__", ".venv", "build", "dist"}
    return (
        not generated.intersection(relative.parts)
        and not any(part.endswith(".egg-info") for part in relative.parts)
        and path.name not in EXCLUDED
        and not path.name.endswith(".pyc")
    )


lines = []
for path in sorted((p for p in ROOT.rglob("*") if p.is_file() and included(p)), key=lambda p: str(p.relative_to(ROOT))):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    lines.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
(ROOT / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")
print(f"wrote {len(lines)} entries")
