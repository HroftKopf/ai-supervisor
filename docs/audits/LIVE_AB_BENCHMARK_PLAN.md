# Minimal Live A/B Benchmark Plan

This plan is for a later, explicitly approved phase. No live request is executed now.

## Preconditions

- Owner approval and a hard per-run budget.
- Cap `max_task_kimi_requests`, `daily_request_limit` and `daily_token_limit` in a disposable
  profile; set provider pricing so cost status is `estimated`.
- Use a dedicated temporary SQLite and temporary Git repositories.
- Do not use production Telegram, production SQLite, or production worktrees.
- Record mode, provider/model, prompt version and usage rows; do not log raw prompts/secrets.

## Pair

- A: `strategy-driven`.
- B: `instruction-driven` with the same provider/model and prompt version.
- Same fixture commit, same task descriptions, same fake/local validation commands.
- Run each fixture in both modes; stop immediately on quota, auth or budget exhaustion.

## Fixtures

1. simple conversation;
2. ordinary one-file modification with tests;
3. bug fix requiring a test;
4. feature with two or three files;
5. long history/memory fixture;
6. large diff fixture;
7. Niri import → commit → validate → local bare remote publication.

## Metrics

- supervisor logical request count and actual provider attempts;
- input/output/reasoning/cached tokens by role and stage;
- serialized request size (captured mock or provider-independent serialization);
- reviewer payload size;
- context construction duration;
- task completion and validation outcome;
- recovery attempts and security-gate outcomes.

## Cost controls

- Predefine maximum requests and tokens per fixture.
- Use a disposable provider account/key with explicit expiry.
- Abort on unknown pricing or when projected cost exceeds the approved cap.
- Do not retry a failed paid call automatically beyond the existing bounded supervisor retry.
- Record actual vs estimated cost; never label zero/unavailable as free.

## Acceptance

Do not claim equal intelligence from offline mocks. A live result is acceptable only if
security/validation outcomes match or improve and the owner explicitly approves the measured
cost.
