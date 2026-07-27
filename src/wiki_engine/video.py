from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .kernel import MAX_DRAFT_BYTES, WikiEngineError, _regular_bytes

DEICTIC = re.compile(
    r"\b(?:look at|as you can see|on (?:the )?screen|shown here|notice (?:this|that)|"
    r"watch (?:this|what)|over here|this diagram|this slide|this interface|this layout)\b",
    re.IGNORECASE,
)
VISUAL = re.compile(
    r"\b(?:demo|demonstrat|screen ?share|walkthrough|dashboard|interface|ui|ux|"
    r"animation|diagram|chart|graph|code on screen|terminal|figma|prototype)\w*\b",
    re.IGNORECASE,
)
DESIGN = re.compile(
    r"\b(?:graphic design|web design|product design|ui design|ux design|typography|"
    r"layout|motion design|animation|visual identity|branding|figma|wireframe|prototype)\b",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://[^\s<>()\[\]{}\"']+")
TIMESTAMP_RE = re.compile(r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})(?:[.,]\d+)?")
SHORT_TIMESTAMP_RE = re.compile(r"(?<!\d)(?P<m>\d{1,2}):(?P<s>\d{2})(?:[.,]\d+)?")


def _seconds(match: re.Match[str]) -> int:
    groups = match.groupdict()
    return int(groups.get("h") or 0) * 3600 + int(groups["m"]) * 60 + int(groups["s"])


def _format_seconds(value: int) -> str:
    hours, remainder = divmod(max(0, value), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def timestamped_lines(text: str) -> list[tuple[int, str]]:
    lines = text.splitlines()
    result: list[tuple[int, str]] = []
    pending: int | None = None
    for line in lines:
        full = TIMESTAMP_RE.search(line)
        short = SHORT_TIMESTAMP_RE.search(line) if full is None else None
        match = full or short
        if match:
            pending = _seconds(match)
            remainder = line[match.end() :].strip(" -—>]\t")
            if remainder:
                result.append((pending, remainder))
                pending = None
            continue
        stripped = line.strip()
        if pending is not None and stripped and "-->" not in stripped and not stripped.isdigit():
            result.append((pending, stripped))
            pending = None
    return result


def extract_links(text: str) -> list[dict[str, str]]:
    seen: set[str] = set()
    links: list[dict[str, str]] = []
    for raw in URL_RE.findall(text):
        url = raw.rstrip(".,;:!?)")
        if url in seen:
            continue
        seen.add(url)
        host = (urlparse(url).hostname or "").lower()
        kind = "github" if host in {"github.com", "www.github.com"} else "web"
        links.append({"url": url, "kind": kind, "status": "uninspected"})
    return links


def route_video(metadata_path: Path | str, transcript_path: Path | str) -> dict[str, Any]:
    try:
        metadata = json.loads(_regular_bytes(Path(metadata_path), 256 * 1024).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WikiEngineError("invalid metadata JSON") from exc
    transcript = _regular_bytes(Path(transcript_path), MAX_DRAFT_BYTES).decode("utf-8")
    title = str(metadata.get("title") or "")
    description = str(metadata.get("description") or "")
    categories = " ".join(str(x) for x in metadata.get("categories", []))
    metadata_text = f"{title}\n{description}\n{categories}"
    cues: list[dict[str, Any]] = []
    for seconds, line in timestamped_lines(transcript):
        reasons = []
        if DEICTIC.search(line):
            reasons.append("speaker-directed visual cue")
        if VISUAL.search(line):
            reasons.append("visual/demo language")
        if reasons:
            cues.append(
                {
                    "timestamp": _format_seconds(seconds),
                    "seconds": seconds,
                    "reasons": reasons,
                    "transcript_excerpt": line[:240],
                }
            )
    design_dominant = bool(DESIGN.search(metadata_text))
    transcript_visual_mentions = len(VISUAL.findall(transcript))
    if design_dominant:
        route = "full-visual-review"
        rationale = "Design/visual subject matter makes composition and on-screen evidence material."
    elif cues or transcript_visual_mentions >= 4:
        route = "targeted-frames"
        rationale = "Transcript contains bounded moments where on-screen context may change meaning."
    else:
        route = "transcript-only"
        rationale = "No material visual dependency was detected; transcript is the lowest-cost sufficient path."
    cue_times = []
    for cue in cues:
        if cue["timestamp"] not in cue_times:
            cue_times.append(cue["timestamp"])
    return {
        "route": route,
        "rationale": rationale,
        "title": title,
        "visual_cues": cues[:24],
        "requested_frame_timestamps": cue_times[:24],
        "description_links": extract_links(description),
        "github_links": [x for x in extract_links(description) if x["kind"] == "github"],
        "limits": {
            "cue_cap": 24,
            "description_links_are_uninspected": True,
            "route_is_a_reviewable_plan_not_proof": True,
        },
    }
