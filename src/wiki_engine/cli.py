from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .kernel import Vault, WikiEngineError
from .video import route_video


def emit(value: Any) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wiki-engine",
        description="Local-first source → signal → wiki pipeline with exact provenance.",
    )
    parser.add_argument("--vault", default=".", help="Wiki Engine vault root")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="initialize a vault without touching existing notes")
    sub.add_parser("doctor", help="validate structure and schema")
    sub.add_parser("scan", help="scan the bounded Web Clipper inbox read-only")
    ingest = sub.add_parser("ingest", help="copy one source into the immutable source lane")
    ingest.add_argument("file")
    ingest.add_argument("--url")
    ingest.add_argument("--kind", default="web")
    ingest.add_argument("--title")
    source = sub.add_parser("source", help="show one source envelope")
    source.add_argument("source_id")
    source_content = sub.add_parser("source-content", help="read one selected payload through bounded tooling")
    source_content.add_argument("source_id")
    video_bind = sub.add_parser("video-bind", help="bind metadata, transcript, route plan, and links to one source")
    video_bind.add_argument("source_id")
    video_bind.add_argument("--metadata", required=True)
    video_bind.add_argument("--transcript", required=True)
    video_bind.add_argument("--transcript-provider", required=True)
    signal = sub.add_parser("signal-publish", help="publish a source-bound signal note")
    signal.add_argument("source_id")
    signal.add_argument("input")
    signal.add_argument("--supersede", action="store_true")
    wiki = sub.add_parser("wiki-publish", help="publish a provisional cross-source wiki page")
    wiki.add_argument("--title", required=True)
    wiki.add_argument("--input", required=True)
    wiki.add_argument("--source-id", action="append", required=True)
    wiki.add_argument("--supersede", action="store_true")
    signal_state = sub.add_parser("signal-state", help="set explicit reading state")
    signal_state.add_argument("source_id")
    signal_state.add_argument("state", choices=["unread", "read", "deferred", "skipped"])
    acknowledge = sub.add_parser("acknowledge-inbox", help="archive and remove an exact registered Inbox duplicate")
    acknowledge.add_argument("file")
    acknowledge.add_argument("source_id")
    sub.add_parser("review", help="return the read-only organization and signal queue")
    sub.add_parser("lint", help="verify immutable source digests")
    video = sub.add_parser("video-route", help="choose transcript-only, targeted frames, or visual review")
    video.add_argument("--metadata", required=True)
    video.add_argument("--transcript", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    vault = Vault(args.vault)
    try:
        if args.command == "init":
            result = vault.initialize()
        elif args.command == "doctor":
            result = vault.doctor()
        elif args.command == "scan":
            result = vault.scan()
        elif args.command == "ingest":
            result = vault.ingest(
                args.file, origin_url=args.url, source_kind=args.kind, title=args.title
            )
        elif args.command == "source":
            result = vault.source(args.source_id)
        elif args.command == "source-content":
            result = vault.source_content(args.source_id)
        elif args.command == "video-bind":
            result = vault.bind_video(
                args.source_id,
                args.metadata,
                args.transcript,
                transcript_provider=args.transcript_provider,
            )
        elif args.command == "signal-publish":
            result = vault.publish_signal(args.source_id, args.input, supersede=args.supersede)
        elif args.command == "wiki-publish":
            result = vault.publish_wiki(
                args.title, args.input, args.source_id, supersede=args.supersede
            )
        elif args.command == "signal-state":
            result = vault.set_signal_state(args.source_id, args.state)
        elif args.command == "acknowledge-inbox":
            result = vault.acknowledge_inbox(args.file, args.source_id)
        elif args.command == "review":
            result = vault.review()
        elif args.command == "lint":
            result = vault.lint()
        elif args.command == "video-route":
            result = route_video(Path(args.metadata), Path(args.transcript))
        else:
            raise WikiEngineError("unknown command")
        emit(result)
        return 0 if not isinstance(result, dict) or result.get("ok", True) else 1
    except WikiEngineError as exc:
        emit({"ok": False, "error": str(exc)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
