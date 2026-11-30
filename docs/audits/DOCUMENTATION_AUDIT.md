# Documentation Audit — Phase 2.9.3-D

## Scope

Reviewed all Markdown under the repository (excluding `.venv`, `.git`, `var`, caches), including
README, install/configuration/testing/security docs, architecture notes, audits, historical phase
reports, prompt README, strategy files, learning chapters, AGENTS/project instructions.

Source of truth used for verification:

- `src/ai_supervisor/config.py` and `config.example.toml`;
- `src/ai_supervisor/cli.py`;
- `src/ai_supervisor/telegram/handlers.py` command registration;
- `src/ai_supervisor/core/context_engine.py`, `review_context.py`, `usage.py`;
- tests and current git status.

## Corrected or replaced

- README rewritten as a security-first provider-agnostic autonomous engineering project, not a
  Telegram wrapper or fixed strategy pipeline.
- Removed stale Phase 2.5 positioning and unverified “current live” claims.
- Added actual two-mode orchestration description; default strategy-driven, instruction-driven
  experimental with offline-only validation.
- Documented C.0–C.4 current state, schema v14, usage/cost semantics and Context Engine.
- Corrected command references:
  - `/project` without subcommand shows project info; removed nonexistent `/project info`;
  - `/github info <owner> <repo>` (two arguments, matching handler);
  - `/report <id>` or `/report full`, not `/report <id> full`;
  - added `/chat`, `/auto`, `/amend`, `/revisions`, `/accept`, `/request retry`, `/provider recover`.
- Added architecture diagrams and actual control/data boundaries.
- Replaced stale Security doc with current threat model/controls/limitations.
- Replaced malformed/stale Testing table; documented no live Telegram/paid claims.
- Added Quick Start, User Guide, Architecture, Orchestration, Providers, Token Efficiency,
  Troubleshooting, Development, Roadmap, Historical index and AGENTS.md.
- Updated Configuration for `[orchestration]`, reviewer context limits, supervisor role and
  usage cost/attempt fields.
- Updated architecture notes for C.2 context, C.3 review, provider lifecycle, task recovery and
  budget limitations.
- Added audit/provider/live-plan index in `docs/audits/README.md`.
- Labeled historical phase/audit reports with a snapshot banner; findings not rewritten.

## Preserved

- Historical phase reports/audits, including old measurements and known failures.
- `PHASE3_ARCHITECTURE.md` remains a design proposal, not implemented behavior.
- Learning chapters/API notes/Kimi fix/incident remain historical/tutorial material and may lag.
- No active supervisor prompt or application behavior changed.

## Verification results

| Check | Result |
|---|---|
| Internal Markdown links (relative paths) | 0 broken |
| `config.example.toml` normalize | OK; 18 sections; orchestration default `strategy-driven` |
| Telegram commands | checked against handler registrations; corrected mismatches |
| CLI commands | checked against `cli.py` (`run`, `doctor`, `config-audit`, `--version`) |
| `ruff check .` | passed |
| `pytest -q` | 251 passed, 4 skipped with isolated test config; local config was not modified |
| Secret audit | `findings=0` |
| Config audit | no secrets printed |
| Mermaid CLI | `mmdc` not installed; syntax reviewed manually, not rendered |

The local user `config.toml` selects `instruction-driven`; it was preserved and not read by
automated tests. `tests/conftest.py` now builds an isolated temporary config/env with synthetic
credentials and explicit `strategy-driven` mode; instruction-driven tests override mode locally.
The full suite was run with the user's local `instruction-driven` config still present and passed.

## Remaining documentation limitations

- Live behavior/provider/cache/cost claims are not verified and are labeled as such.
- Historical reports may contain contradictions; they are explicitly marked historical.
- Mermaid diagrams not rendered by a CLI in this environment.
- Tutorial/learning docs are not fully rewritten; they may lag current implementation.
- No independent security audit is claimed.
