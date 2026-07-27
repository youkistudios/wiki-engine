# Comprehensive v1 execution receipt

Status: IN PROGRESS  
Branch: `feature/comprehensive-public-v1`  
Frozen baseline: `b124b10d2a5b07663dc8de5c31e0b2c082e5531f`  
Harness snapshot: `56e815b9bb5e588bd79d6aaccc5977a64c391a454cedfd2b148fd3a60f9ee771`  
Forge plan: `~/.local/state/harness-axis/plans/wiki-engine-comprehensive-public-v1`  
Plan scope: 174 exact repository paths; plan-only; external inbound unknown.

## Human authorization

The founder explicitly instructed the agent to begin Phase 0 and continue through the comprehensive plan. This receipt does not convert Harness Forge into an apply tool; implementation remains manual, path-bounded, tested and reversible.

## Phase cycle

Every phase follows:

```text
BUILD → DETERMINISTIC TEST → HONEST JUDGMENT
      → MAXIMUM TWO REPAIR PUSHES → RETEST
      → FRESH-CONTEXT VERIFICATION → PHASE RECEIPT
```

A score cannot waive a data-loss, credential, consent, source-rights, silent-lineage, critical/high security, migration, uninstall or recovery blocker.

## Phases

| Phase | Scope | Exit condition |
|---|---|---|
| 0 | Authority, freeze, branch, provisional name | Exact baseline and rollback; current tests pass; unresolved human naming study remains visible |
| 1 | Six-contract stable kernel | Closed schemas, strict lineage, append-only receipts and v1 candidate migration tests pass |
| 2 | Security, reliability and recovery | Bounds, locks, transactions, Unicode, network, backup/restore, egress and adversarial tests pass |
| 3 | Signal and semantic evaluation | Typed Signal, deterministic batch report, producer receipts and held-out evaluator work |
| 4 | Signal Watch | Rights classes, doctor/probe/transcript/route/frame/cleanup contract and bounded fixtures pass |
| 5 | Public UX and adapters | One CLI authority; manual, Claude and Codex candidate/publication paths pass |
| 6 | Distribution lifecycle | Built artifact install/upgrade/uninstall, ownership, recovery, SBOM and provenance pass |
| 7 | Repository, documentation and site | Practical public shell, real demo, compact accessible site and claims ledger pass |
| 8 | Controlled alpha | Offline/live sandbox, both-client and artifact witnesses pass; public alpha may release |
| 9 | Field beta | External users, Linux diversity, consent/usability/accessibility and field correction pass |
| 10 | Release candidate | Stable surface freezes; final-beta migration and second-person release rehearsal pass |
| 11 | Stable v1 | RC upgrade, minimum soak, support ownership and all release blockers clear |

## Phase 0 baseline witness

- Repository was clean at the exact public baseline.
- Branch was created directly from `origin/main`.
- Witness environment: Python `3.14.6`; `macOS-26.5.2-arm64-arm-64bit-Mach-O`.
- `PYTHONPATH=src python3 -m unittest discover -s tests -v` passed 19/19 tests in 0.413 seconds.
- `python3 scripts/validate_repo.py` returned `repository validation passed`.
- `git diff --check` passed.
- Combined test/validation log SHA-256: `f740647f5aab6924fa730d1ae3ac248b121c6693cdc4cfd19a039402d314bc91`.
- An isolated temporary virtual environment installed `build`; `python -m build --wheel --sdist` succeeded.
- Build log SHA-256: `49472e6eb91a77c0219639c54a6fa408556c045e7909d98eb3d692727bea6a7f`.
- Wheel: `youki_wiki_engine-0.1.0a1-py3-none-any.whl`; SHA-256 `b7106653b738442ac82e943b5782363c00efec3d690d238ac49676099a31634c`.
- Source distribution: `youki_wiki_engine-0.1.0a1.tar.gz`; SHA-256 `409d1d597610db67cc105c2e9bc69b5a433368a6c28071ac2354bc5a53d19140`.
- Build artifacts and full logs remain temporary Phase 0 witnesses; hashes and exact commands are retained here. Release artifacts are a later distribution-phase gate.

## Exact rollback procedure

Phase 0 does not migrate user data or alter an installed system. Repository rollback is:

```bash
git switch main
git reset --hard b124b10d2a5b07663dc8de5c31e0b2c082e5531f
git clean -fdx
git status --short
git rev-parse HEAD
python3 scripts/validate_repo.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

`git clean -fdx` is permitted only in a disposable clone or after separately preserving all untracked work; it must not be run against a user vault or an unreviewed working tree. The immutable public tag `v0.1.0-alpha.1` and GitHub release remain the external rollback anchors.

## Provisional decisions

- Repository/product name remains **Wiki Engine** during controlled engineering.
- Public line is provisional: **From saved sources to traceable signal.**
- Package registry name, final social preview and stable name remain blocked on human comprehension and trademark review.
- Generalized YouTube downloading remains experimental and source-rights constrained. Creator-owned, user-owned, explicitly licensed or permission-granted media are the only admissible public-demo sources.

## External gates that cannot be simulated

- qualified source-rights/platform-terms advice;
- human naming study;
- independent field users;
- real Linux and assistive-technology witnesses;
- second-person release rehearsal;
- stable soak period.

Engineering continues without marking these gates complete.
