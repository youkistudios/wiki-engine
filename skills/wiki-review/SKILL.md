---
name: wiki-review
description: Review Wiki Engine intake, Signal coverage, and provisional Wiki opportunities without mutating sources or silently promoting claims.
license: MIT
compatibility: Python 3.10+ and the wiki-engine CLI.
---
# Wiki Review

Review diagnoses; Intake, Signal, and explicit Wiki publication resolve.

1. Run `doctor`, `lint`, and `review` for the selected vault.
2. Stop on source digest failure.
3. Report:
   - unregistered Inbox candidates;
   - registered duplicates still in Inbox;
   - exact sources missing Signal;
   - signaled sources that may justify cross-source Wiki synthesis;
   - contradictions, weak evidence, and uninspected linked resources.
4. For a daily batch, route every video transcript-first. Present deterministic capture order plus explicit `unread/read/deferred/skipped` state; user intent may reprioritize it. Do not fabricate a universal importance score.
5. Propose zero to three Wiki updates per source as a default ceiling, not a quota. Every Wiki proposal must name at least two exact source IDs and explain why cross-source durability is justified; one-source synthesis remains Signal.
6. Wait for approval before drafting or publishing Wiki pages.

Review never edits Source bytes, deletes Inbox files, opens description links, publishes Wiki pages, changes authority, or treats proximity/keywords as semantic identity.
