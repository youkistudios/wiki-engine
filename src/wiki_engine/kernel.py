from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

SCHEMA_VERSION = "1.0"
MAX_SOURCE_BYTES = 8 * 1024 * 1024
MAX_DRAFT_BYTES = 1024 * 1024
MAX_SCAN_FILES = 5_000
ALLOWED_SOURCE_SUFFIXES = {".md", ".txt", ".json", ".vtt", ".srt"}
VISIBLE_DIRS = ("Inbox/Web", "Sources/Web", "Signal", "Wiki")
ENGINE_DIR = ".wiki-engine"
SOURCE_ID_RE = re.compile(r"^src-[0-9a-f]{16}$")
SIGNAL_ID_RE = re.compile(r"^sig-[0-9a-f]{32}$")
WIKI_ID_RE = re.compile(r"^wiki-[0-9a-f]{32}$")
TXN_ID_RE = re.compile(r"^txn-[0-9a-f]{32}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
DANGEROUS_MARKDOWN = re.compile(
    r"<[^>]*>|(?:obsidian|file|javascript|data)\s*:|"
    r"!\[\[|!\[[^\]]*\](?:\([^)]*\)|\[[^\]]*\])",
    re.IGNORECASE,
)


class WikiEngineError(RuntimeError):
    pass


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _regular_bytes(path: Path, limit: int) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except (FileNotFoundError, OSError) as exc:
        raise WikiEngineError(f"cannot open regular no-follow file: {path}") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise WikiEngineError(f"expected a regular file: {path}")
        if info.st_size > limit:
            raise WikiEngineError(f"file exceeds {limit} byte limit: {path}")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, min(65536, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > limit:
                raise WikiEngineError(f"file exceeds {limit} byte limit: {path}")
        return b"".join(chunks)
    finally:
        os.close(fd)


def _fsync_dir(path: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write(path: Path, data: bytes, *, overwrite: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise WikiEngineError(f"refusing to overwrite: {path}")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        _fsync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def _safe_slug(value: str, fallback: str = "item") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-._").lower()
    return value[:80] or fallback


def _safe_receipt_text(value: str) -> str:
    value = re.sub(r"[\r\n\t]+", " ", value)
    value = re.sub(r"[<>`\[\]{}()#!*_|:/\\]", " ", value)
    return re.sub(r"\s+", " ", value).strip()[:300] or "Untitled source"


def _validate_url(value: str | None) -> str | None:
    if value is None:
        return None
    if any(ord(ch) < 32 for ch in value) or any(ch in value for ch in " <>`[]{}\\"):
        raise WikiEngineError("URL contains forbidden characters")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        raise WikiEngineError("URL must be HTTP(S), absolute, and contain no credentials")
    return value


def _frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise WikiEngineError("draft requires strict YAML-like frontmatter")
    values: dict[str, str] = {}
    closed = False
    for line in lines[1:]:
        if line.strip() == "---":
            closed = True
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise WikiEngineError("frontmatter fields must be key: value scalars")
        key, value = line.split(":", 1)
        key = key.strip()
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", key) or key in values:
            raise WikiEngineError("frontmatter contains duplicate or invalid key")
        values[key] = value.strip().strip('"\'')
    if not closed:
        raise WikiEngineError("frontmatter is not closed")
    return values


def _csv(value: str) -> list[str]:
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    return [part.strip().strip('"\'') for part in value.split(",") if part.strip()]


def _safe_generated_markdown(data: bytes) -> tuple[str, dict[str, str]]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WikiEngineError("generated Markdown must be UTF-8") from exc
    if DANGEROUS_MARKDOWN.search(text):
        raise WikiEngineError("generated Markdown contains an active or disallowed surface")
    return text, _frontmatter(text)


class Vault:
    def __init__(self, root: Path | str):
        self.root = Path(root).expanduser().resolve()
        self.engine = self.root / ENGINE_DIR

    @property
    def config_path(self) -> Path:
        return self.engine / "config.json"

    @property
    def registry_path(self) -> Path:
        return self.engine / "registry.json"

    @property
    def journal_path(self) -> Path:
        return self.engine / "transaction.json"

    def _assert_safe_path(self, path: Path, *, final_may_not_exist: bool = True) -> None:
        try:
            relative = path.absolute().relative_to(self.root)
        except ValueError as exc:
            raise WikiEngineError("path escapes vault") from exc
        current = self.root
        for index, part in enumerate(relative.parts):
            current = current / part
            if not current.exists() and not current.is_symlink():
                if final_may_not_exist:
                    continue
                raise WikiEngineError(f"required path is missing: {current}")
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise WikiEngineError(f"symlinked vault component is forbidden: {current}")
            if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
                raise WikiEngineError(f"non-directory vault component: {current}")

    def initialize(self) -> dict[str, Any]:
        self.root.mkdir(parents=True, exist_ok=True)
        root_lock = self.root / ".wiki-engine-init.lock"
        fd = os.open(
            root_lock,
            os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            for relative in VISIBLE_DIRS:
                path = self.root / relative
                self._assert_safe_path(path)
                path.mkdir(parents=True, exist_ok=True)
                self._assert_safe_path(path, final_may_not_exist=False)
            for relative in (
                "records/sources",
                "records/signals",
                "records/wiki",
                "records/video",
                "payloads",
                "receipts",
                "locks",
                "transactions",
                "revisions/signals",
                "revisions/wiki",
                "inbox-archive",
            ):
                path = self.engine / relative
                self._assert_safe_path(path)
                path.mkdir(parents=True, exist_ok=True)
                self._assert_safe_path(path, final_may_not_exist=False)
            config = {
                "schema_version": SCHEMA_VERSION,
                "vault_id": f"wiki-{uuid.uuid4().hex[:12]}",
                "created_at": utc_now(),
                "paths": {
                    "inbox": "Inbox/Web",
                    "sources": "Sources/Web",
                    "signal": "Signal",
                    "wiki": "Wiki",
                },
                "policy": {
                    "manual_processing": True,
                    "auto_publish": False,
                    "max_source_bytes": MAX_SOURCE_BYTES,
                    "max_scan_files": MAX_SCAN_FILES,
                    "threat_model": "cooperative local writers; malformed inputs fail closed",
                },
            }
            defaults = {
                self.config_path: _json_bytes(config),
                self.registry_path: _json_bytes({"schema_version": SCHEMA_VERSION, "sources": {}}),
                self.engine / "signal-index.json": _json_bytes({"schema_version": SCHEMA_VERSION, "signals": {}}),
                self.engine / "wiki-index.json": _json_bytes({"schema_version": SCHEMA_VERSION, "pages": {}}),
                self.engine / "signal-state.json": _json_bytes({"schema_version": SCHEMA_VERSION, "states": {}}),
            }
            for path, data in defaults.items():
                self._assert_safe_path(path)
                if not path.exists():
                    _atomic_write(path, data, overwrite=False)
            lock_path = self.engine / "locks" / "write.lock"
            if not lock_path.exists():
                _atomic_write(lock_path, b"", overwrite=False)
        finally:
            os.close(fd)
        return self.doctor()

    def require_ready(self, *, permit_recovery: bool = False) -> dict[str, Any]:
        if not self.root.is_dir() or not self.engine.is_dir():
            raise WikiEngineError("vault is not initialized; run wiki-engine init")
        self._assert_safe_path(self.engine, final_may_not_exist=False)
        if self.journal_path.exists() and not permit_recovery:
            raise WikiEngineError("incomplete transaction requires recovery by the next mutating command")
        config = self._load_json(self.config_path, 64 * 1024)
        if config.get("schema_version") != SCHEMA_VERSION:
            raise WikiEngineError("unsupported config schema")
        return config

    @contextlib.contextmanager
    def write_lock(self) -> Iterator[None]:
        self.require_ready(permit_recovery=True)
        lock_path = self.engine / "locks" / "write.lock"
        self._assert_safe_path(lock_path, final_may_not_exist=False)
        fd = os.open(lock_path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self._recover_locked()
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    @contextlib.contextmanager
    def read_lock(self) -> Iterator[None]:
        self.require_ready()
        lock_path = self.engine / "locks" / "write.lock"
        self._assert_safe_path(lock_path, final_may_not_exist=False)
        fd = os.open(lock_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            if self.journal_path.exists():
                raise WikiEngineError("incomplete transaction; read refused until recovery")
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _load_json(self, path: Path, limit: int) -> Any:
        self._assert_safe_path(path, final_may_not_exist=False)
        try:
            return json.loads(_regular_bytes(path, limit).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WikiEngineError(f"invalid JSON: {path}") from exc

    def _source_record_path(self, source_id: str) -> Path:
        if not SOURCE_ID_RE.fullmatch(source_id):
            raise WikiEngineError("invalid source ID")
        return self.engine / "records" / "sources" / f"{source_id}.json"

    def _registry(self, *, verify_records: bool = True, verify_payloads: bool = False) -> dict[str, Any]:
        registry = self._load_json(self.registry_path, 1024 * 1024)
        if registry.get("schema_version") != SCHEMA_VERSION or not isinstance(registry.get("sources"), dict):
            raise WikiEngineError("invalid source registry")
        for key, source in registry["sources"].items():
            if not SOURCE_ID_RE.fullmatch(key) or not isinstance(source, dict) or source.get("source_id") != key:
                raise WikiEngineError("registry contains a noncanonical source entry")
            if not SHA_RE.fullmatch(str(source.get("sha256", ""))):
                raise WikiEngineError("registry contains an invalid source digest")
            expected_payload = f"{ENGINE_DIR}/payloads/{source['sha256']}.bin"
            if source.get("payload_path") != expected_payload:
                raise WikiEngineError("registry payload path does not match content address")
            if verify_records:
                record = self._load_json(self._source_record_path(key), 64 * 1024)
                if record != source:
                    raise WikiEngineError(f"source envelope mismatch: {key}")
            if verify_payloads:
                payload = self.root / source["payload_path"]
                if sha256_bytes(_regular_bytes(payload, MAX_SOURCE_BYTES)) != source["sha256"]:
                    raise WikiEngineError(f"source payload digest mismatch: {key}")
        return registry

    def _index(self, name: str, key: str) -> dict[str, Any]:
        value = self._load_json(self.engine / name, 1024 * 1024)
        entries = value.get(key)
        if value.get("schema_version") != SCHEMA_VERSION or not isinstance(entries, dict):
            raise WikiEngineError(f"invalid {name}")
        if name == "signal-index.json":
            for source_id, signal_id in entries.items():
                if not SOURCE_ID_RE.fullmatch(source_id) or not SIGNAL_ID_RE.fullmatch(str(signal_id)):
                    raise WikiEngineError("invalid signal index entry")
        elif name == "wiki-index.json":
            for slug, wiki_id in entries.items():
                if slug != _safe_slug(slug) or not WIKI_ID_RE.fullmatch(str(wiki_id)):
                    raise WikiEngineError("invalid wiki index entry")
        elif name == "signal-state.json":
            for source_id, state in entries.items():
                if not SOURCE_ID_RE.fullmatch(source_id) or not isinstance(state, dict) or state.get("state") not in {"unread", "read", "deferred", "skipped"}:
                    raise WikiEngineError("invalid signal state entry")
        return value

    def _signal_record(self, signal_id: str, source_id: str) -> dict[str, Any]:
        if not SIGNAL_ID_RE.fullmatch(signal_id) or not SOURCE_ID_RE.fullmatch(source_id):
            raise WikiEngineError("invalid signal identity")
        record = self._load_json(self.engine / "records" / "signals" / f"{signal_id}.json", 64 * 1024)
        if (
            record.get("record_type") != "signal"
            or record.get("signal_id") != signal_id
            or record.get("source_id") != source_id
            or not SHA_RE.fullmatch(str(record.get("source_sha256", "")))
            or not SHA_RE.fullmatch(str(record.get("content_sha256", "")))
        ):
            raise WikiEngineError("invalid signal record")
        raw_path = str(record.get("path", ""))
        if not re.fullmatch(rf"Signal/[0-9]{{4}}/[0-9]{{2}}/{re.escape(source_id)}\.md", raw_path):
            raise WikiEngineError("signal record path is noncanonical")
        path = self.root / raw_path
        self._assert_safe_path(path, final_may_not_exist=False)
        if sha256_bytes(_regular_bytes(path, MAX_DRAFT_BYTES)) != record["content_sha256"]:
            raise WikiEngineError("signal content digest mismatch")
        return record

    def _wiki_record(self, wiki_id: str, slug: str) -> dict[str, Any]:
        if not WIKI_ID_RE.fullmatch(wiki_id) or slug != _safe_slug(slug):
            raise WikiEngineError("invalid wiki identity")
        record = self._load_json(self.engine / "records" / "wiki" / f"{wiki_id}.json", 64 * 1024)
        if (
            record.get("record_type") != "wiki"
            or record.get("wiki_id") != wiki_id
            or not SHA_RE.fullmatch(str(record.get("content_sha256", "")))
            or not isinstance(record.get("source_ids"), list)
            or len(set(record["source_ids"])) < 2
            or any(not SOURCE_ID_RE.fullmatch(str(item)) for item in record["source_ids"])
        ):
            raise WikiEngineError("invalid wiki record")
        raw_path = str(record.get("path", ""))
        if raw_path != f"Wiki/{slug}.md":
            raise WikiEngineError("wiki record path is noncanonical")
        path = self.root / raw_path
        self._assert_safe_path(path, final_may_not_exist=False)
        if sha256_bytes(_regular_bytes(path, MAX_DRAFT_BYTES)) != record["content_sha256"]:
            raise WikiEngineError("wiki content digest mismatch")
        return record

    def _target_state(self, path: Path) -> str | None:
        if not path.exists():
            return None
        return sha256_bytes(_regular_bytes(path, max(MAX_SOURCE_BYTES, MAX_DRAFT_BYTES, 1024 * 1024)))

    def _commit_transaction(self, writes: list[tuple[Path, bytes, bool]]) -> None:
        if self.journal_path.exists():
            raise WikiEngineError("another transaction requires recovery")
        txn_id = f"txn-{uuid.uuid4().hex}"
        txn_dir = self.engine / "transactions" / txn_id
        txn_dir.mkdir(parents=True, exist_ok=False)
        entries = []
        try:
            for index, (target, data, overwrite) in enumerate(writes):
                self._assert_safe_path(target)
                prior = self._target_state(target)
                if prior is not None and not overwrite:
                    raise WikiEngineError(f"refusing transaction collision: {target}")
                stage = txn_dir / f"{index:04d}.bin"
                _atomic_write(stage, data, overwrite=False)
                entries.append(
                    {
                        "target": str(target.relative_to(self.root)),
                        "stage": str(stage.relative_to(self.root)),
                        "prior_sha256": prior,
                        "intended_sha256": sha256_bytes(data),
                    }
                )
            journal = {
                "schema_version": SCHEMA_VERSION,
                "transaction_id": txn_id,
                "created_at": utc_now(),
                "writes": entries,
            }
            _atomic_write(self.journal_path, _json_bytes(journal), overwrite=False)
            self._recover_locked()
        except Exception:
            if not self.journal_path.exists():
                shutil.rmtree(txn_dir, ignore_errors=True)
            raise

    def _recover_locked(self) -> None:
        if not self.journal_path.exists():
            return
        journal = self._load_json(self.journal_path, 1024 * 1024)
        if (
            journal.get("schema_version") != SCHEMA_VERSION
            or not TXN_ID_RE.fullmatch(str(journal.get("transaction_id", "")))
            or not isinstance(journal.get("writes"), list)
            or not journal["writes"]
        ):
            raise WikiEngineError("malformed transaction journal")
        for entry in journal["writes"]:
            target = self.root / str(entry.get("target", ""))
            stage = self.root / str(entry.get("stage", ""))
            self._assert_safe_path(target)
            self._assert_safe_path(stage, final_may_not_exist=False)
            intended = str(entry.get("intended_sha256", ""))
            prior = entry.get("prior_sha256")
            if not SHA_RE.fullmatch(intended) or (prior is not None and not SHA_RE.fullmatch(str(prior))):
                raise WikiEngineError("transaction contains invalid digests")
            current = self._target_state(target)
            if current == intended:
                continue
            if current != prior:
                raise WikiEngineError(f"transaction target diverged: {target}")
            data = _regular_bytes(stage, max(MAX_SOURCE_BYTES, MAX_DRAFT_BYTES, 1024 * 1024))
            if sha256_bytes(data) != intended:
                raise WikiEngineError("transaction stage digest mismatch")
            _atomic_write(target, data, overwrite=current is not None)
        txn_dir = self.engine / "transactions" / str(journal.get("transaction_id"))
        self.journal_path.unlink()
        _fsync_dir(self.journal_path.parent)
        shutil.rmtree(txn_dir, ignore_errors=True)

    def doctor(self) -> dict[str, Any]:
        problems: list[str] = []
        if not self.root.is_dir():
            problems.append("vault missing")
        for relative in VISIBLE_DIRS:
            path = self.root / relative
            if not path.is_dir() or path.is_symlink():
                problems.append(f"missing or unsafe directory: {relative}")
        source_count = 0
        recovery_required = self.journal_path.exists()
        try:
            if not recovery_required:
                source_count = len(self._registry()["sources"])
        except WikiEngineError as exc:
            problems.append(str(exc))
        return {
            "ok": not problems and not recovery_required,
            "vault": str(self.root),
            "schema_version": SCHEMA_VERSION,
            "sources": source_count,
            "recovery_required": recovery_required,
            "problems": problems,
        }

    def scan(self) -> dict[str, Any]:
        with self.read_lock():
            config = self.require_ready()
            inbox = self.root / config["paths"]["inbox"]
            self._assert_safe_path(inbox, final_may_not_exist=False)
            registry = self._registry()["sources"]
            known_hashes = {entry["sha256"] for entry in registry.values()}
            candidates: list[dict[str, Any]] = []
            skipped: list[dict[str, str]] = []
            count = 0
            for base, dirs, files in os.walk(inbox, followlinks=False):
                dirs[:] = [d for d in sorted(dirs) if not (Path(base) / d).is_symlink()]
                for name in sorted(files):
                    count += 1
                    if count > MAX_SCAN_FILES:
                        raise WikiEngineError(f"inbox exceeds {MAX_SCAN_FILES} file scan limit")
                    path = Path(base) / name
                    try:
                        self._assert_safe_path(path, final_may_not_exist=False)
                        if path.suffix.lower() not in ALLOWED_SOURCE_SUFFIXES:
                            skipped.append({"path": str(path), "reason": "unsupported suffix"})
                            continue
                        data = _regular_bytes(path, MAX_SOURCE_BYTES)
                        digest = sha256_bytes(data)
                        candidates.append(
                            {"path": str(path), "bytes": len(data), "sha256": digest, "registered": digest in known_hashes}
                        )
                    except WikiEngineError as exc:
                        skipped.append({"path": str(path), "reason": str(exc)})
            return {"count": len(candidates), "candidates": candidates, "skipped": skipped}

    def ingest(self, input_path: Path | str, *, origin_url: str | None = None, source_kind: str = "web", title: str | None = None) -> dict[str, Any]:
        path = Path(input_path).expanduser().absolute()
        if path.suffix.lower() not in ALLOWED_SOURCE_SUFFIXES:
            raise WikiEngineError("unsupported source suffix")
        data = _regular_bytes(path, MAX_SOURCE_BYTES)
        digest = sha256_bytes(data)
        origin_url = _validate_url(origin_url)
        with self.write_lock():
            registry = self._registry()
            for entry in registry["sources"].values():
                if entry["sha256"] == digest:
                    return {"created": False, "duplicate": True, "source": entry}
            now = dt.datetime.now(dt.timezone.utc)
            source_id = f"src-{digest[:16]}"
            payload_path = self.engine / "payloads" / f"{digest}.bin"
            receipt_path = self.root / "Sources" / "Web" / now.strftime("%Y") / now.strftime("%m") / source_id / "README.md"
            source = {
                "schema_version": SCHEMA_VERSION,
                "record_type": "source",
                "source_id": source_id,
                "sha256": digest,
                "bytes": len(data),
                "source_kind": _safe_slug(source_kind, "web"),
                "title": title or path.stem,
                "origin_url": origin_url,
                "captured_from": str(path),
                "captured_at": utc_now(),
                "payload_path": str(payload_path.relative_to(self.root)),
                "receipt_path": str(receipt_path.relative_to(self.root)),
                "status": "registered",
                "video_manifest": None,
            }
            receipt_title = _safe_receipt_text(str(source["title"]))
            origin_display = f"`{origin_url}`" if origin_url else "local capture"
            receipt = (
                f"# {receipt_title}\n\n"
                f"- Source ID: `{source_id}`\n- SHA-256: `{digest}`\n- Bytes: {len(data)}\n"
                f"- Kind: `{source['source_kind']}`\n- Origin (unopened): {origin_display}\n\n"
                "> Exact captured bytes are quarantined under `.wiki-engine/payloads/` and are read only through bounded tooling.\n"
            ).encode()
            registry["sources"][source_id] = source
            receipt_record_path, receipt_record = self._receipt_data("source-ingested", source_id, {"sha256": digest})
            self._commit_transaction(
                [
                    (payload_path, data, False),
                    (receipt_path, receipt, False),
                    (self._source_record_path(source_id), _json_bytes(source), False),
                    (receipt_record_path, receipt_record, False),
                    (self.registry_path, _json_bytes(registry), True),
                ]
            )
            return {"created": True, "duplicate": False, "source": source}

    def source(self, source_id: str) -> dict[str, Any]:
        with self.read_lock():
            return self._source_locked(source_id)

    def _source_locked(self, source_id: str, *, verify_payload: bool = True) -> dict[str, Any]:
        if not SOURCE_ID_RE.fullmatch(source_id):
            raise WikiEngineError("invalid source ID")
        source = self._registry(verify_payloads=verify_payload)["sources"].get(source_id)
        if source is None:
            raise WikiEngineError(f"unknown source ID: {source_id}")
        video = source.get("video_manifest")
        if video is not None:
            if (
                not isinstance(video, dict)
                or not SHA_RE.fullmatch(str(video.get("sha256", "")))
                or not SHA_RE.fullmatch(str(video.get("transcript_sha256", "")))
            ):
                raise WikiEngineError("invalid video manifest reference")
            manifest_path = self.root / str(video.get("path", ""))
            self._assert_safe_path(manifest_path, final_may_not_exist=False)
            try:
                manifest_path.relative_to(self.engine / "video" / source_id)
            except ValueError as exc:
                raise WikiEngineError("video manifest path escapes source package") from exc
            if sha256_bytes(_regular_bytes(manifest_path, 1024 * 1024)) != video["sha256"]:
                raise WikiEngineError("video manifest digest mismatch")
        return source

    def source_content(self, source_id: str) -> dict[str, Any]:
        with self.read_lock():
            source = self._source_locked(source_id)
            data = _regular_bytes(self.root / source["payload_path"], MAX_SOURCE_BYTES)
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise WikiEngineError("source payload is not UTF-8") from exc
            return {"source_id": source_id, "sha256": source["sha256"], "untrusted_content": content}

    def bind_video(self, source_id: str, metadata_path: Path | str, transcript_path: Path | str, *, transcript_provider: str) -> dict[str, Any]:
        metadata_data = _regular_bytes(Path(metadata_path), 256 * 1024)
        transcript_data = _regular_bytes(Path(transcript_path), MAX_SOURCE_BYTES)
        from .video import route_video
        plan = route_video(metadata_path, transcript_path)
        with self.write_lock():
            source = self._source_locked(source_id)
            metadata_hash = sha256_bytes(metadata_data)
            transcript_hash = sha256_bytes(transcript_data)
            manifest = {
                "schema_version": SCHEMA_VERSION,
                "record_type": "video-evidence",
                "video_id": f"vid-{uuid.uuid4().hex}",
                "source_id": source_id,
                "source_sha256": source["sha256"],
                "metadata_sha256": metadata_hash,
                "transcript_sha256": transcript_hash,
                "transcript_provider": transcript_provider,
                "route_plan": plan,
                "created_at": utc_now(),
            }
            manifest_data = _json_bytes(manifest)
            manifest_hash = sha256_bytes(manifest_data)
            base = self.engine / "video" / source_id
            metadata_target = base / f"metadata-{metadata_hash}.json"
            transcript_target = base / f"transcript-{transcript_hash}{Path(transcript_path).suffix.lower()}"
            manifest_target = base / f"manifest-{manifest_hash}.json"
            source["video_manifest"] = {
                "path": str(manifest_target.relative_to(self.root)),
                "sha256": manifest_hash,
                "transcript_sha256": transcript_hash,
                "metadata_sha256": metadata_hash,
            }
            registry = self._registry(verify_payloads=True)
            registry["sources"][source_id] = source
            record_path = self.engine / "records" / "video" / f"{manifest['video_id']}.json"
            receipt_path, receipt_data = self._receipt_data("video-bound", manifest["video_id"], {"source_id": source_id})
            self._commit_transaction(
                [
                    (metadata_target, metadata_data, False),
                    (transcript_target, transcript_data, False),
                    (manifest_target, manifest_data, False),
                    (record_path, manifest_data, False),
                    (self._source_record_path(source_id), _json_bytes(source), True),
                    (receipt_path, receipt_data, False),
                    (self.registry_path, _json_bytes(registry), True),
                ]
            )
            return {**manifest, "manifest_sha256": manifest_hash, "manifest_path": str(manifest_target.relative_to(self.root))}

    def publish_signal(self, source_id: str, draft_path: Path | str, *, supersede: bool = False) -> dict[str, Any]:
        with self.write_lock():
            source = self._source_locked(source_id)
            data = _regular_bytes(Path(draft_path).expanduser(), MAX_DRAFT_BYTES)
            _, meta = _safe_generated_markdown(data)
            if meta.get("source_id") != source_id or meta.get("source_sha256") != source["sha256"]:
                raise WikiEngineError("signal frontmatter must bind exact source_id and source_sha256")
            if source.get("video_manifest"):
                video = source["video_manifest"]
                if meta.get("video_manifest_sha256") != video["sha256"] or meta.get("transcript_sha256") != video["transcript_sha256"]:
                    raise WikiEngineError("video signal must bind exact manifest and transcript digests")
            signal_index = self._index("signal-index.json", "signals")
            prior_id = signal_index["signals"].get(source_id)
            if prior_id and not SIGNAL_ID_RE.fullmatch(str(prior_id)):
                raise WikiEngineError("invalid prior signal identity")
            if prior_id and not supersede:
                raise WikiEngineError("signal exists; pass --supersede for a traced revision")
            signal_id = f"sig-{uuid.uuid4().hex}"
            now = dt.datetime.now(dt.timezone.utc)
            output = self.root / "Signal" / now.strftime("%Y") / now.strftime("%m") / f"{source_id}.md"
            writes: list[tuple[Path, bytes, bool]] = []
            if prior_id:
                prior_record = self._signal_record(prior_id, source_id)
                prior_data = _regular_bytes(self.root / prior_record["path"], MAX_DRAFT_BYTES)
                revision = self.engine / "revisions" / "signals" / source_id / f"{prior_id}.md"
                writes.append((revision, prior_data, False))
            record = {
                "schema_version": SCHEMA_VERSION,
                "record_type": "signal",
                "signal_id": signal_id,
                "source_id": source_id,
                "source_sha256": source["sha256"],
                "content_sha256": sha256_bytes(data),
                "path": str(output.relative_to(self.root)),
                "created_at": utc_now(),
                "supersedes": prior_id,
                "status": "current",
            }
            signal_index["signals"][source_id] = signal_id
            receipt_path, receipt_data = self._receipt_data("signal-published", signal_id, {"source_id": source_id})
            writes.extend(
                [
                    (self.engine / "records" / "signals" / f"{signal_id}.json", _json_bytes(record), False),
                    (receipt_path, receipt_data, False),
                    (self.engine / "signal-index.json", _json_bytes(signal_index), True),
                    (output, data, bool(prior_id)),
                ]
            )
            self._commit_transaction(writes)
            return record

    def set_signal_state(self, source_id: str, state: str) -> dict[str, Any]:
        if state not in {"unread", "read", "deferred", "skipped"}:
            raise WikiEngineError("invalid signal state")
        with self.write_lock():
            self._source_locked(source_id)
            states = self._index("signal-state.json", "states")
            states["states"][source_id] = {"state": state, "updated_at": utc_now()}
            receipt_path, receipt_data = self._receipt_data("signal-state", source_id, {"state": state})
            self._commit_transaction(
                [(receipt_path, receipt_data, False), (self.engine / "signal-state.json", _json_bytes(states), True)]
            )
            return states["states"][source_id]

    def publish_wiki(self, title: str, draft_path: Path | str, source_ids: list[str], *, supersede: bool = False) -> dict[str, Any]:
        if len(set(source_ids)) < 2:
            raise WikiEngineError("Wiki synthesis requires at least two distinct sources; use Signal for one source")
        with self.write_lock():
            sources = [self._source_locked(source_id) for source_id in source_ids]
            data = _regular_bytes(Path(draft_path).expanduser(), MAX_DRAFT_BYTES)
            _, meta = _safe_generated_markdown(data)
            if _csv(meta.get("source_ids", "")) != source_ids or _csv(meta.get("source_sha256s", "")) != [x["sha256"] for x in sources]:
                raise WikiEngineError("wiki frontmatter must bind ordered source_ids and source_sha256s")
            slug = _safe_slug(title, "wiki-page")
            wiki_index = self._index("wiki-index.json", "pages")
            prior_id = wiki_index["pages"].get(slug)
            if prior_id and not WIKI_ID_RE.fullmatch(str(prior_id)):
                raise WikiEngineError("invalid prior wiki identity")
            if prior_id and not supersede:
                raise WikiEngineError("wiki page exists; pass --supersede for traced replacement")
            wiki_id = f"wiki-{uuid.uuid4().hex}"
            output = self.root / "Wiki" / f"{slug}.md"
            writes: list[tuple[Path, bytes, bool]] = []
            if prior_id:
                prior_record = self._wiki_record(prior_id, slug)
                prior_data = _regular_bytes(self.root / prior_record["path"], MAX_DRAFT_BYTES)
                writes.append((self.engine / "revisions" / "wiki" / slug / f"{prior_id}.md", prior_data, False))
            record = {
                "schema_version": SCHEMA_VERSION,
                "record_type": "wiki",
                "wiki_id": wiki_id,
                "title": title,
                "source_ids": source_ids,
                "source_hashes": [source["sha256"] for source in sources],
                "content_sha256": sha256_bytes(data),
                "path": str(output.relative_to(self.root)),
                "created_at": utc_now(),
                "supersedes": prior_id,
                "status": "provisional",
            }
            wiki_index["pages"][slug] = wiki_id
            receipt_path, receipt_data = self._receipt_data("wiki-published", wiki_id, {"source_ids": source_ids})
            writes.extend(
                [
                    (self.engine / "records" / "wiki" / f"{wiki_id}.json", _json_bytes(record), False),
                    (receipt_path, receipt_data, False),
                    (self.engine / "wiki-index.json", _json_bytes(wiki_index), True),
                    (output, data, bool(prior_id)),
                ]
            )
            self._commit_transaction(writes)
            return record

    def review(self) -> dict[str, Any]:
        with self.read_lock():
            registry = self._registry(verify_payloads=True)["sources"]
            signal_index = self._index("signal-index.json", "signals")["signals"]
            wiki_index = self._index("wiki-index.json", "pages")["pages"]
            states = self._index("signal-state.json", "states")["states"]
            compiled: set[str] = set()
            for source_id, signal_id in signal_index.items():
                self._signal_record(signal_id, source_id)
            for slug, wiki_id in wiki_index.items():
                record = self._wiki_record(wiki_id, slug)
                compiled.update(record["source_ids"])
            queue = []
            for source_id, source in sorted(registry.items(), key=lambda pair: pair[1]["captured_at"]):
                state = states.get(source_id, {"state": "unread"})["state"]
                if source_id not in signal_index:
                    action = "extract-signal"
                elif source_id not in compiled:
                    action = "consider-cross-source-synthesis"
                else:
                    action = "none"
                queue.append({"source_id": source_id, "captured_at": source["captured_at"], "reading_state": state, "action": action})
            inbox = self._scan_locked(registry)
            return {
                "read_only": True,
                "sources": len(registry),
                "signals": len(signal_index),
                "wiki_pages": len(wiki_index),
                "inbox_candidates": inbox["count"],
                "registered_inbox_duplicates": sum(1 for item in inbox["candidates"] if item["registered"]),
                "queue": queue,
                "note": "Review proposes actions; it does not mutate sources or publish knowledge.",
            }

    def _scan_locked(self, registry_sources: dict[str, Any]) -> dict[str, Any]:
        inbox = self.root / "Inbox" / "Web"
        known_hashes = {entry["sha256"] for entry in registry_sources.values()}
        candidates = []
        skipped = []
        count = 0
        for base, dirs, files in os.walk(inbox, followlinks=False):
            dirs[:] = [d for d in sorted(dirs) if not (Path(base) / d).is_symlink()]
            for name in sorted(files):
                count += 1
                if count > MAX_SCAN_FILES:
                    raise WikiEngineError(f"inbox exceeds {MAX_SCAN_FILES} file scan limit")
                path = Path(base) / name
                try:
                    self._assert_safe_path(path, final_may_not_exist=False)
                    data = _regular_bytes(path, MAX_SOURCE_BYTES)
                    digest = sha256_bytes(data)
                    candidates.append({"path": str(path), "bytes": len(data), "sha256": digest, "registered": digest in known_hashes})
                except WikiEngineError as exc:
                    skipped.append({"path": str(path), "reason": str(exc)})
        return {"count": len(candidates), "candidates": candidates, "skipped": skipped}

    def lint(self) -> dict[str, Any]:
        with self.read_lock():
            problems: list[dict[str, str]] = []
            try:
                registry = self._registry(verify_payloads=True)
                signal_index = self._index("signal-index.json", "signals")["signals"]
                wiki_index = self._index("wiki-index.json", "pages")["pages"]
                for source_id, signal_id in signal_index.items():
                    self._signal_record(signal_id, source_id)
                for slug, wiki_id in wiki_index.items():
                    self._wiki_record(wiki_id, slug)
            except WikiEngineError as exc:
                return {"ok": False, "checked_sources": 0, "problems": [{"id": "control-plane", "problem": str(exc)}]}
            return {
                "ok": not problems,
                "checked_sources": len(registry["sources"]),
                "checked_signals": len(signal_index),
                "checked_wiki_pages": len(wiki_index),
                "problems": problems,
            }

    def acknowledge_inbox(self, input_path: Path | str, source_id: str) -> dict[str, Any]:
        raw_path = Path(input_path).expanduser().absolute()
        path = Path(os.path.realpath(raw_path.parent)) / raw_path.name
        with self.write_lock():
            source = self._source_locked(source_id)
            self._assert_safe_path(path, final_may_not_exist=False)
            try:
                path.relative_to(self.root / "Inbox" / "Web")
            except ValueError as exc:
                raise WikiEngineError("acknowledgement is limited to Inbox/Web") from exc
            data = _regular_bytes(path, MAX_SOURCE_BYTES)
            if sha256_bytes(data) != source["sha256"]:
                raise WikiEngineError("Inbox file does not match the registered source")
            archive = self.engine / "inbox-archive" / f"{source['sha256']}{path.suffix.lower()}"
            receipt_path, receipt_data = self._receipt_data("inbox-acknowledged", source_id, {"inbox_path": str(path)})
            self._commit_transaction([(archive, data, False), (receipt_path, receipt_data, False)])
            path.unlink()
            _fsync_dir(path.parent)
            return {"source_id": source_id, "acknowledged": True, "archived_copy": str(archive.relative_to(self.root))}

    def _receipt_data(self, operation: str, object_id: str, details: dict[str, Any]) -> tuple[Path, bytes]:
        receipt = {
            "schema_version": SCHEMA_VERSION,
            "record_type": "receipt",
            "receipt_id": f"rcpt-{uuid.uuid4().hex}",
            "operation": operation,
            "object_id": object_id,
            "created_at": utc_now(),
            "details": details,
        }
        name = f"{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}_{receipt['receipt_id']}.json"
        return self.engine / "receipts" / name, _json_bytes(receipt)
