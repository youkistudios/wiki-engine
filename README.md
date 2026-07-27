# Wiki Engine

**Turn capture overload into source-faithful signal, then compile durable knowledge.**

Wiki Engine is a local-first, agent-assisted pipeline for Obsidian, Claude Code, and Codex. It is designed for people who save more videos, repositories, articles, and threads than they can consume.

```text
Capture → Source → Signal → Wiki → Review
```

- **Capture** is an untrusted inbox.
- **Source** stores exact captured bytes in a hidden content-addressed payload lane and exposes a safe human-readable receipt.
- **Signal** is the fast human reading layer: bottom line, useful insights, actions, resources, evidence, and uncertainty.
- **Wiki** combines multiple sources into provisional durable pages.
- **Review** reports organization debt without silently moving files or promoting claims.

Wiki Engine does not claim that an AI summary is true. It keeps synthesis downstream from exact source identity.

## Why Signal exists

Most LLM wiki implementations jump from raw material directly to a graph of concept pages. That is useful for long-term synthesis but poor for the daily question: **“I saved ten videos—what was actually worth my attention?”**

`Signal/` is the primary reading surface. One source normally produces zero or one signal note. Wiki pages are created only when a concept deserves cross-source life.

## Video routing

Wiki Engine is transcript-first, not frame-first:

```text
metadata + description + transcript
                ↓
       deterministic route plan
       ├── transcript-only       default
       ├── targeted-frames       exact cue timestamps
       └── full-visual-review    design/visual-dominant material
```

The router detects speaker-directed visual cues such as “look at the screen,” demo/interface language, and design-dominant subject matter. It also extracts links from video descriptions and labels GitHub links as **uninspected** until another step actually opens them.

This keeps visual processing exceptional and bounded rather than downloading and watching every frame.

## Quick start

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .

wiki-engine --vault ~/Desktop/My-Wiki init
wiki-engine --vault ~/Desktop/My-Wiki scan
wiki-engine --vault ~/Desktop/My-Wiki ingest \
  ~/Desktop/My-Wiki/Inbox/Web/example.md \
  --url https://example.com --kind article
wiki-engine --vault ~/Desktop/My-Wiki review
wiki-engine --vault ~/Desktop/My-Wiki lint
```

Import the templates in [`clipper/`](clipper/) into the official Obsidian Web Clipper. They use deterministic page variables and do not require Web Clipper Interpreter.

## Vault layout

Standalone default:

```text
Vault/
├── Inbox/Web/       Web Clipper landing zone
├── Sources/Web/     safe receipts for source-owned captures
├── Signal/          one-source reading notes
├── Wiki/            cross-source provisional knowledge
└── .wiki-engine/    envelopes, receipts, revisions, locks
```

BIOS integration maps the same lanes directly into its approved layout. Session Save remains a separate source authority under `Sources/Sessions`; Wiki Engine never rewrites it.

## Core commands

| Command | Purpose | Mutates source truth? |
|---|---|---:|
| `init` | Create missing engine folders/config | No existing notes |
| `scan` | Bounded, no-follow inbox inventory | No |
| `ingest` | Copy one regular file into immutable Sources | Creates a source |
| `source` / `source-content` | Show an envelope or read one selected bounded payload | No |
| `video-route` / `video-bind` | Plan treatment and bind transcript evidence | Adds evidence only |
| `signal-publish` / `signal-state` | Publish a bound signal or mark reading state | No source mutation |
| `wiki-publish` | Publish a provisional cross-source page | No source mutation |
| `acknowledge-inbox` | Archive and remove one exact registered Inbox duplicate | No source mutation |
| `review` | List missing Signal/Wiki work | No |
| `lint` | Cross-check registry, envelopes, and payload bytes | No |

## Agent skills

- `wiki-intake` — deterministic inbox registration
- `wiki-signal` — source-faithful signal extraction
- `wiki-video-signal` — transcript-first adaptive video analysis
- `wiki-review` — daily batch and organization review

The kernel owns paths, hashes, bounds, receipts, and collision behavior. Agents own semantic drafts but cannot bypass kernel publication checks.

## Safety posture

- plain Markdown and JSON;
- one user-selected local vault;
- no daemon, telemetry, embeddings, or vector database;
- manual invocation by default;
- SHA-256 source identities and kernel-write-once receipts under a cooperative local-writer threat model;
- exact raw captures quarantined under `.wiki-engine/payloads/`, away from rendered Obsidian pages;
- descriptor no-follow regular-file reads with 8 MiB/source and 5,000-file inbox bounds;
- signal/wiki frontmatter must bind exact source IDs and source hashes;
- video Signals additionally bind the transcript and video-manifest digests;
- journaled multi-file writes recover on the next mutating command;
- replacement is explicit and preserves the prior record/revision;
- description links are references, not inspected evidence;
- generated Wiki pages remain provisional.

See [Safety Model](docs/SAFETY-MODEL.md) and [Architecture](docs/ARCHITECTURE.md).

## Status

`0.1.0-alpha.1` is repository-authored implementation work prepared as a public alpha; the authorship statement and observed donor revisions are recorded in `provenance/BUILD-PROVENANCE.json` and are not presented as independent forensic proof. Offline tests cover initialization, deduplication, strict lineage, video manifests, control-plane/path tampering, source tamper detection, transaction recovery, bounded routing, Inbox acknowledgement, and read-only Review. Runtime behavior with every Obsidian/browser/client combination is not yet proven. A same-user attacker who can coherently replace payloads and all control metadata is outside the alpha threat model.

## Research report

Read **[From Compounding Wiki to Traceable Signal](docs/essays/from-llm-wiki-to-traceable-signal.html)**, the master illustrated report on Andrej Karpathy’s original LLM Wiki insight, Wiki Engine’s evidence-aware extension, its honest maturity limits, and the next bridge into a second brain.

## Prior art

Wiki Engine was informed by Andrej Karpathy’s LLM Wiki idea, Obsidian Web Clipper documentation, and several public implementations. The repository contains an author declaration that no donor code was intentionally copied; this is not an independent forensic finding. See [Prior Art and Provenance](docs/PRIOR-ART.md).

## License

MIT. See [LICENSE](LICENSE).
