# Repository Instructions

These rules guide contributors/agents working in this repository. They are not the runtime
supervisor prompt and do not change application behavior.

## Source of truth

Use current source, schemas, CLI/Telegram handlers and tests. Historical phase reports and
audits may describe older behavior; do not treat them as current specifications.

## Safety invariants

- Never weaken bwrap, allowed roots, owner checks, ApprovalService, redaction, GitAuthManager,
  egress, revision/evidence/acceptance guards.
- Never add automatic fallback between paid providers.
- Never log or commit credentials, `.env` values, raw confidential prompts or user logs.
- No production SQLite/Telegram modification without explicit owner instruction.
- No force push, history rewrite or automatic push unless explicitly requested.

## Changes

- Keep changes scoped; do not refactor unrelated code.
- Schema changes require migration/backup tests and legacy compatibility.
- Prompt changes require manifest/baseline versioning and evaluation; do not silently edit active
  prompts.
- Provider changes must preserve measured/estimated/unavailable usage semantics and capability
  distinctions.
- Documentation changes must verify commands against `telegram/handlers.py` and `cli.py`;
  distinguish implemented, experimental and planned features.

## Verification

```bash
ruff check .
pytest -q
python scripts/audit_secrets.py
ai-supervisor config-audit
```

Integration requires explicit opt-in and no paid APIs. Report unavailable checks honestly.
