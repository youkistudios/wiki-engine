from __future__ import annotations

import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS_ROOT = (ROOT / "docs").resolve()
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


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.assets: list[str] = []
        self.h1_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        item_id = values.get("id")
        if item_id:
            if item_id in self.ids:
                errors.append(f"duplicate HTML id: {item_id}")
            self.ids.add(item_id)
        if tag == "h1":
            self.h1_count += 1
        if tag == "a" and values.get("href"):
            self.links.append(str(values["href"]))
        if tag in {"script", "link", "img"}:
            ref = values.get("src") or values.get("href")
            if ref:
                self.assets.append(str(ref))


required_site = [
    ROOT / "docs" / "index.html",
    ROOT / "docs" / "styles.css",
    ROOT / "docs" / "site.js",
    ROOT / "docs" / "BRAND.md",
    ROOT / "docs" / "assets" / "wiki-engine-header.svg",
    ROOT / "docs" / "assets" / "social-preview.svg",
    ROOT / "docs" / "assets" / "social-preview.png",
    ROOT / "docs" / "assets" / "favicon.svg",
]
for required in required_site:
    if not required.is_file():
        errors.append(f"required site asset missing: {required.relative_to(ROOT)}")

for html_path in sorted((ROOT / "docs").rglob("*.html")):
    parser = SiteParser()
    try:
        parser.feed(html_path.read_text())
        parser.close()
    except Exception as exc:
        errors.append(f"invalid HTML parse {html_path.relative_to(ROOT)}: {exc}")
        continue
    if parser.h1_count != 1:
        errors.append(f"{html_path.relative_to(ROOT)} must contain exactly one h1")
    for ref in parser.links + parser.assets:
        split = urlsplit(ref)
        if split.scheme or split.netloc or ref.startswith(("mailto:", "tel:")):
            continue
        if split.path:
            target = (html_path.parent / split.path).resolve()
            try:
                target.relative_to(DOCS_ROOT)
            except ValueError:
                errors.append(f"site reference escapes deployed docs artifact: {ref}")
                continue
            if not target.is_file():
                errors.append(f"broken site reference in {html_path.relative_to(ROOT)}: {ref}")
        if split.fragment and not split.path and split.fragment not in parser.ids:
            errors.append(f"broken fragment in {html_path.relative_to(ROOT)}: #{split.fragment}")

index_text = (ROOT / "docs" / "index.html").read_text() if (ROOT / "docs" / "index.html").is_file() else ""
for claim in ["From saved sources to traceable signal", "Public alpha", "repository-authored evidence", "second brain"]:
    if claim.lower() not in index_text.lower():
        errors.append(f"site claim boundary missing: {claim}")
remote_runtime_asset = re.search(
    r"<(?:script|img)[^>]+src=[\"']https?://|<link[^>]+rel=[\"'](?:stylesheet|icon)[\"'][^>]+href=[\"']https?://",
    index_text,
    re.IGNORECASE,
)
if remote_runtime_asset:
    errors.append("site loads an unexpected remote runtime asset")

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
