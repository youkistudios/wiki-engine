---
name: wiki-video-signal
description: Process YouTube/video sources transcript-first, escalating to exact frames or broad visual review only when the content requires it, then publish a source-bound Signal note.
license: MIT
compatibility: Requires wiki-engine plus a public-video metadata/transcript tool such as yt-dlp; visual escalation requires a separately installed Watch-compatible tool.
---
# Wiki Video Signal

## Principle

Do not watch every video. Acquire metadata, description, and timestamped transcript first. Visual processing is an evidence escalation, not a default.

## Procedure

1. Disclose the active transcript provider. Prefer native captions. Before cloud Whisper, disclose that audio leaves the device and obtain consent.
2. Obtain public metadata as JSON and a timestamped transcript as VTT/SRT/Markdown. Do not download the full video yet.
3. Run `wiki-engine video-route --metadata <json> --transcript <file>` for preview, then `video-bind <source_id> --metadata <json> --transcript <file> --transcript-provider <provider>` to retain a durable manifest, transcript digest, route plan, and `uninspected` description resources.
4. Follow the bound route:
   - `transcript-only`: do not fetch frames;
   - `targeted-frames`: use a Watch-compatible tool only at `requested_frame_timestamps`, plus a narrow surrounding window when needed;
   - `full-visual-review`: use efficient/scene-aware review for design, animation, interface, layout, or other visually dominant content.
5. An agent may escalate when transcript gaps or user intent justify it. State the reason. Do not silently downgrade an explicit request to inspect visuals.
6. Extract description URLs. Preserve GitHub links and other resources as `uninspected` until separately opened. A description mention is not an endorsement.
7. Produce one Signal note using the `wiki-signal` contract. Its frontmatter must bind the exact source, manifest, and transcript digests. Cite transcript timestamps and frame timestamps separately.
8. Delete temporary video/frame material unless the user asks to retain it. Keep the source envelope, transcript source when approved, and published Signal.

For a batch, create route plans for every video first. Process transcript-only items before expensive visual items. Never let one failed video silently block or relabel the rest.
